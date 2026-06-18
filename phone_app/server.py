from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = ROOT.parent
QURAN_ADVISOR_ROOT = WORKSPACE_ROOT / "main_app" / "quran_advisor"
STATIC_DIR = ROOT / "web"
MEMORY_DIR = ROOT / "memory"
SESSIONS_PATH = MEMORY_DIR / "chat_sessions.json"
PHONE_MODEL_MANIFEST_PATH = ROOT / "phone_model_manifest.json"

if str(QURAN_ADVISOR_ROOT) not in sys.path:
    sys.path.insert(0, str(QURAN_ADVISOR_ROOT))

from agent import jin_function, translation  # noqa: E402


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


def list_sessions() -> list[dict[str, object]]:
    with sessions_lock:
        data = read_sessions()
        sessions = [item for item in data.get("sessions", []) if isinstance(item, dict)]
    return sorted((session_summary(item) for item in sessions), key=lambda item: int(item.get("updated_at") or 0), reverse=True)


def create_session(title: str = "New chat") -> dict[str, object]:
    with sessions_lock:
        data = read_sessions()
        next_id = int(data.get("next_id") or 1)
        session = {
            "id": next_id,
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


def get_or_create_session(session_id: int | None, first_prompt: str = "") -> dict[str, object]:
    with sessions_lock:
        data = read_sessions()
        sessions = [item for item in data.get("sessions", []) if isinstance(item, dict)]
        for session in sessions:
            if int(session.get("id") or 0) == int(session_id or 0):
                return session
        next_id = int(data.get("next_id") or 1)
        title = first_prompt.strip().replace("\n", " ")[:48] or "New chat"
        session = {
            "id": next_id,
            "title": title,
            "created_at": now_ms(),
            "updated_at": now_ms(),
            "messages": [],
        }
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


def run_chat_job(job_id: str, body: dict[str, object]) -> None:
    try:
        prompt = str(body.get("prompt", ""))
        session = get_or_create_session(int(body.get("session_id") or 0) or None, prompt)
        session_id = int(session["id"])
        add_message(session_id, "user", prompt)
        result = jin_function.chat(
            prompt,
            attachments=[],
            search_mode="none",
            tts=False,
            auto_tools_enabled=False,
            document_access_enabled=False,
            personal_memory_enabled=False,
            world_state_memory_enabled=False,
            identity_filter_ref=str(body.get("identity_filter_ref", "full") or "full"),
            enabled_tools=[],
            model=str(body.get("model", "")) or None,
            temperature=float(body.get("temperature", 0.72)),
            target_language=str(body.get("target_language", "auto") or "auto"),
        )
        result.pop("thinking", None)
        result.pop("reasoning", None)
        result["session_id"] = session_id
        add_message(
            session_id,
            "assistant",
            str(result.get("output", "")),
            {
                "backend": result.get("backend"),
                "model": result.get("model"),
                "temperature": result.get("temperature"),
                "target_language": result.get("target_language"),
                "active_identity": result.get("active_identity"),
            },
        )
        with jobs_lock:
            jobs[job_id] = {"status": "done", "job_id": job_id, "result": result}
    except Exception as exc:
        with jobs_lock:
            jobs[job_id] = {"status": "error", "job_id": job_id, "error": str(exc)}


def start_chat_job(body: dict[str, object]) -> str:
    job_id = uuid.uuid4().hex
    with jobs_lock:
        jobs[job_id] = {"status": "running", "job_id": job_id, "started_at": now_ms()}
    thread = threading.Thread(target=run_chat_job, args=(job_id, body), daemon=True)
    thread.start()
    return job_id


def local_ip_addresses() -> list[str]:
    addresses = ["127.0.0.1"]
    try:
        host = socket.gethostname()
        for item in socket.getaddrinfo(host, None, socket.AF_INET):
            address = item[4][0]
            if address not in addresses and not address.startswith("127."):
                addresses.append(address)
    except OSError:
        pass
    return addresses


def phone_runtime_status() -> dict[str, object]:
    manifest = {}
    if PHONE_MODEL_MANIFEST_PATH.exists():
        try:
            manifest = json.loads(PHONE_MODEL_MANIFEST_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = {}
    model_path = Path(str(manifest.get("model_path", ""))) if manifest.get("model_path") else None
    model_ready = bool(model_path and model_path.exists())
    return {
        "runtime": "mac_bridge",
        "on_device_ready": model_ready,
        "current_note": "This standalone web app is reachable from the phone, but inference is still running on the Mac.",
        "on_device_note": "True phone-local inference needs a native iOS/Android runtime plus a quantized model bundle on the phone.",
        "model_manifest": manifest,
    }


class JinMobileHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            target = STATIC_DIR / "index.html"
        else:
            target = (STATIC_DIR / parsed.path.lstrip("/")).resolve()
        try:
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.exists():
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
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/jin/status":
                json_response(self, 200, jin_function.status())
                return
            if parsed.path == "/api/languages":
                json_response(self, 200, {"languages": translation.supported_language_options()})
                return
            if parsed.path == "/api/jin/chats":
                json_response(self, 200, {"sessions": list_sessions()})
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
                json_response(self, 200, phone_runtime_status())
                return
            self.serve_static(parsed.path)
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = read_body(self)
            if parsed.path == "/api/jin/chat/start":
                job_id = start_chat_job(body)
                json_response(self, 200, {"ok": True, "job_id": job_id})
                return
            if parsed.path == "/api/jin/chats/new":
                json_response(self, 200, create_session(str(body.get("title", "New chat"))))
                return
            if parsed.path == "/api/jin/chat/cancel":
                job_id = str(body.get("job_id", ""))
                with jobs_lock:
                    if jobs.get(job_id, {}).get("status") == "running":
                        jobs[job_id] = {"status": "cancelled", "job_id": job_id, "message": "Jin writing was stopped."}
                json_response(self, 200, dict(jobs.get(job_id, {"ok": False, "status": "missing"})))
                return
            json_response(self, 404, {"error": "Unknown endpoint"})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/jin/chat-session":
                session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
                json_response(self, 200, delete_session(session_id))
                return
            json_response(self, 404, {"error": "Unknown endpoint"})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def serve_static(self, path: str) -> None:
        if path == "/":
            path = "/index.html"
        target = (STATIC_DIR / path.lstrip("/")).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.exists():
            self.send_error(404)
            return
        content_type = "text/html; charset=utf-8"
        if target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the standalone Jin phone app.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), JinMobileHandler)
    print("Standalone Jin app running:")
    for address in local_ip_addresses():
        print(f"  http://{address}:{args.port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
