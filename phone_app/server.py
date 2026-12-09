from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = ROOT.parent
QURAN_ADVISOR_ROOT = WORKSPACE_ROOT / "main_app" / "quran_advisor"
STATIC_DIR = ROOT / "web"
MEMORY_DIR = ROOT / "memory"
SESSIONS_PATH = MEMORY_DIR / "chat_sessions.json"
PHONE_MODEL_MANIFEST_PATH = ROOT / "phone_model_manifest.json"

if str(QURAN_ADVISOR_ROOT) not in sys.path:
    sys.path.insert(0, str(QURAN_ADVISOR_ROOT))

from agent import jin_function, source_agents, translation  # noqa: E402


MODEL = json.loads(PHONE_MODEL_MANIFEST_PATH.read_text(encoding="utf-8"))["model"]
LOCAL_HTTP = build_opener(ProxyHandler({}))
PERSONAS = {"jin", "yeshua"}


jobs: dict[str, dict[str, object]] = {}
jobs_lock = threading.Lock()
sessions_lock = threading.Lock()


def now_ms() -> int:
    return int(time.time() * 1000)


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, object] | list[object]) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store, max-age=0")
    handler.end_headers()
    handler.wfile.write(data)


def read_body(handler: BaseHTTPRequestHandler) -> dict[str, object]:
    length = int(handler.headers.get("Content-Length", "0"))
    if not length:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def read_sessions() -> dict[str, object]:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    if not SESSIONS_PATH.exists():
        return {"next_id": 1, "sessions": []}
    try:
        data = json.loads(SESSIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"next_id": 1, "sessions": []}
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
        return {"next_id": 1, "sessions": []}
    return data


def write_sessions(data: dict[str, object]) -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SESSIONS_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(SESSIONS_PATH)


def session_summary(session: dict[str, object]) -> dict[str, object]:
    messages = session.get("messages", [])
    return {
        "id": session.get("id"),
        "title": session.get("title") or "New chat",
        "message_count": len(messages) if isinstance(messages, list) else 0,
        "updated_at": session.get("updated_at", session.get("created_at", "")),
    }


def list_sessions(persona: str) -> list[dict[str, object]]:
    with sessions_lock:
        data = read_sessions()
        sessions = [
            item for item in data["sessions"]
            if isinstance(item, dict) and item.get("persona", "jin") == persona
        ]
    return sorted((session_summary(item) for item in sessions), key=lambda item: int(item.get("updated_at") or 0), reverse=True)


def create_session(persona: str, title: str = "New chat") -> dict[str, object]:
    with sessions_lock:
        data = read_sessions()
        next_id = int(data.get("next_id") or 1)
        session = {
            "id": next_id,
            "persona": persona,
            "title": title or "New chat",
            "created_at": now_ms(),
            "updated_at": now_ms(),
            "messages": [],
        }
        sessions = data.get("sessions", [])
        if not isinstance(sessions, list):
            sessions = []
        sessions.append(session)
        data["sessions"] = sessions
        data["next_id"] = next_id + 1
        write_sessions(data)
        return session


def get_session(session_id: int) -> dict[str, object]:
    with sessions_lock:
        data = read_sessions()
        for session in data.get("sessions", []):
            if isinstance(session, dict) and int(session.get("id") or 0) == session_id:
                return session
    return {}


def delete_session(session_id: int) -> dict[str, object]:
    with sessions_lock:
        data = read_sessions()
        sessions = [item for item in data.get("sessions", []) if isinstance(item, dict)]
        kept = [item for item in sessions if int(item.get("id") or 0) != session_id]
        data["sessions"] = kept
        write_sessions(data)
    return {"ok": len(kept) != len(sessions)}


def add_message(session_id: int, role: str, content: str, metadata: dict[str, object] | None = None) -> None:
    with sessions_lock:
        data = read_sessions()
        sessions = [item for item in data.get("sessions", []) if isinstance(item, dict)]
        for session in sessions:
            if int(session.get("id") or 0) == session_id:
                messages = session.setdefault("messages", [])
                if isinstance(messages, list):
                    messages.append(
                        {
                            "role": role,
                            "content": content,
                            "created_at": now_ms(),
                            "metadata": json.dumps(metadata or {}, ensure_ascii=False),
                        }
                    )
                session["updated_at"] = now_ms()
                break
        data["sessions"] = sessions
        write_sessions(data)


def model_messages(persona: str, prompt: str, language: str) -> list[dict[str, str]]:
    if persona == "jin":
        if not jin_function.identity_memory.reality_arabic_text().strip():
            raise ValueError("The Arabic Qur’an source text is missing.")
        user_content = jin_function.build_prompt(prompt, target_language=language)
        return [{"role": "user", "content": user_content}]

    spec = source_agents.spec_for("yeshua")
    source_paths = [spec.reality_path, spec.identity_path]
    missing = [path.name for path in source_paths if not source_agents.source_file_status(path)["loaded"]]
    current_status = {"ready": not missing, "missing_sources": missing, "fallback_note": ""}
    if missing:
        raise ValueError("Missing Yeshua source text: " + ", ".join(missing))
    observations = source_agents.source_observation(spec, prompt)
    user_content = source_agents.build_prompt(spec, current_status, prompt, observations, "none", False, MODEL, language)
    return [{"role": "system", "content": spec.prompt_identity}, {"role": "user", "content": user_content}]


def run_chat_job(job_id: str, runtime: str, session: dict[str, object], body: dict[str, object]) -> None:
    try:
        prompt = str(body["prompt"])
        persona = str(session.get("persona", "jin"))
        session_id = int(session["id"])
        messages = model_messages(persona, prompt, str(body.get("target_language") or "auto"))
        add_message(session_id, "user", prompt)
        request = Request(
            runtime + "/v1/chat/completions",
            data=json.dumps({
                "model": MODEL,
                "messages": messages,
                "temperature": max(0, min(0.8, float(body.get("temperature", 0.72)))),
                "max_tokens": 768,
                "chat_template_kwargs": {"enable_thinking": False},
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        with LOCAL_HTTP.open(request, timeout=300) as response:
            output = (json.load(response)["choices"][0]["message"].get("content") or "").strip()
        if not output:
            raise RuntimeError("The local model returned an empty answer.")
        with jobs_lock:
            if jobs[job_id]["status"] == "running":
                add_message(session_id, "assistant", output, {"model": MODEL})
                jobs[job_id] = {
                    "status": "done",
                    "result": {"ok": True, "session_id": session_id, "model": MODEL, "output": output},
                }
    except Exception as exc:
        with jobs_lock:
            if jobs[job_id]["status"] == "running":
                error = "Local model unavailable. Check the llama-server output." if isinstance(exc, URLError) else str(exc)
                jobs[job_id] = {"status": "error", "error": error}


def phone_runtime_status(runtime: str, process: subprocess.Popen) -> dict[str, object]:
    if process.poll() is not None:
        return {"ready": False, "model": MODEL, "error": "llama-server exited. Check its output."}
    try:
        with LOCAL_HTTP.open(runtime + "/health", timeout=2) as response:
            ready = json.load(response).get("status") == "ok"
    except (OSError, ValueError):
        ready = False
    return {"ready": ready, "model": MODEL}


class JinMobileHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        if self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}":
            return True
        self.send_error(403)
        return False

    def do_HEAD(self) -> None:
        self.serve_static(urlparse(self.path).path)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/languages":
                json_response(self, 200, {"languages": translation.supported_language_options()})
                return
            if parsed.path == "/api/jin/chats":
                json_response(self, 200, {"sessions": list_sessions(self.persona(parse_qs(parsed.query).get("persona", ["jin"])[0]))})
                return
            if parsed.path == "/api/jin/chat-session":
                session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
                json_response(self, 200, get_session(session_id))
                return
            if parsed.path == "/api/jin/chat-job":
                job_id = parse_qs(parsed.query).get("id", [""])[0]
                with jobs_lock:
                    job = dict(jobs.get(job_id, {"status": "missing", "job_id": job_id, "error": "Chat job not found."}))
                json_response(self, 200, job)
                return
            if parsed.path == "/api/phone/runtime":
                json_response(self, 200, phone_runtime_status(self.server.runtime, self.server.llama))
                return
            self.serve_static(parsed.path)
        except ValueError as exc:
            json_response(self, 400, {"error": str(exc)})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    @staticmethod
    def persona(value: object) -> str:
        if not isinstance(value, str) or value not in PERSONAS:
            raise ValueError("Choose Jin or Yeshua.")
        return value

    def valid_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None or origin == f"http://127.0.0.1:{self.server.server_port}":
            return True
        json_response(self, 403, {"error": "Open the local app at its printed address."})
        return False

    def do_POST(self) -> None:
        if not self.valid_origin():
            return
        parsed = urlparse(self.path)
        try:
            body = read_body(self)
            if parsed.path == "/api/jin/chat/start":
                runtime = phone_runtime_status(self.server.runtime, self.server.llama)
                if not runtime["ready"]:
                    json_response(self, 503, {"error": runtime.get("error", "The model is still loading.")})
                    return
                persona = self.persona(body.get("persona", "jin"))
                prompt = str(body.get("prompt") or "").strip()
                if not prompt:
                    raise ValueError("Enter a message.")
                session_id = int(body.get("session_id") or 0)
                if session_id:
                    session = get_session(session_id)
                    if not session or session.get("persona", "jin") != persona:
                        raise ValueError("Select a saved chat for this persona.")
                else:
                    session = create_session(persona, prompt.replace("\n", " ")[:48])
                body["prompt"] = prompt
                job_id = uuid.uuid4().hex
                with jobs_lock:
                    jobs[job_id] = {"status": "running"}
                threading.Thread(
                    target=run_chat_job, args=(job_id, self.server.runtime, session, body), daemon=True,
                ).start()
                json_response(self, 200, {"job_id": job_id, "session_id": session["id"]})
                return
            if parsed.path == "/api/jin/chats/new":
                json_response(self, 200, create_session(self.persona(body.get("persona", "jin")), str(body.get("title", "New chat"))))
                return
            if parsed.path == "/api/jin/chat/cancel":
                job_id = str(body.get("job_id", ""))
                with jobs_lock:
                    if jobs.get(job_id, {}).get("status") == "running":
                        jobs[job_id] = {"status": "cancelled", "job_id": job_id, "message": "Stopped waiting for the response."}
                json_response(self, 200, dict(jobs.get(job_id, {"ok": False, "status": "missing"})))
                return
            json_response(self, 404, {"error": "Unknown endpoint"})
        except ValueError as exc:
            json_response(self, 400, {"error": str(exc)})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def do_DELETE(self) -> None:
        if not self.valid_origin():
            return
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/jin/chat-session":
                session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
                json_response(self, 200, delete_session(session_id))
                return
            json_response(self, 404, {"error": "Unknown endpoint"})
        except ValueError as exc:
            json_response(self, 400, {"error": str(exc)})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def serve_static(self, path: str) -> None:
        if path == "/":
            path = "/index.html"
        target = (STATIC_DIR / path.lstrip("/")).resolve()
        if not target.is_relative_to(STATIC_DIR.resolve()) or not target.is_file():
            self.send_error(404)
            return
        content_type = "text/html; charset=utf-8"
        if target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(target.stat().st_size))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(target.read_bytes())


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the phone app and its local model.")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), JinMobileHandler) as server:
        with socket.socket() as model_socket:
            model_socket.bind(("127.0.0.1", 0))
            model_port = model_socket.getsockname()[1]
        server.runtime = f"http://127.0.0.1:{model_port}"
        llama = server.llama = subprocess.Popen([
            os.environ.get("JIN_PHONE_LLAMA_SERVER", "llama-server"),
            "--model", str(args.model), "--alias", MODEL,
            "--host", "127.0.0.1", "--port", str(model_port),
            "--ctx-size", "4096", "--parallel", "1", "--jinja",
        ])
        try:
            print(f"Phone app: http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            llama.terminate()
            try:
                llama.wait(timeout=5)
            except subprocess.TimeoutExpired:
                llama.kill()
                llama.wait()


if __name__ == "__main__":
    main()
