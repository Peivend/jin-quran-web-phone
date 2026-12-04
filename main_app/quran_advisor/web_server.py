from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from agent import adapter_chain, api_keys, chat_history, hermes_model, jesus_function, jin2_function, jin_function, jin_settings, models_lab, source_agents, surfer, training_export, translation
from agent.quran_retriever import list_all_ayat, search_ayat
from tools import hermes_gateway, image_lab, tts

if hermes_gateway.SOCIAL_PUBLISHER_AVAILABLE:
    from tools import social_publisher
else:
    social_publisher = None


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "web"
JIN_CHAT_JOBS_DIR = ROOT / "output" / "jin_chat_jobs"
DESKTOP_CHAT_WORKERS: dict[str, subprocess.Popen] = {}
DESKTOP_CHAT_LOCK = threading.Lock()
DESKTOP_STOPPING = False
SOCIAL_DAEMON = {
    "running": False,
    "profile_id": "",
    "thread": None,
    "last_cycle": {},
    "last_error": "",
    "started_at": "",
}


def user_memory_module():
    from agent import user_memory

    return user_memory


def social_daemon_status() -> dict[str, object]:
    return {
        "ok": True,
        "running": bool(SOCIAL_DAEMON["running"]),
        "profile_id": SOCIAL_DAEMON["profile_id"],
        "started_at": SOCIAL_DAEMON["started_at"],
        "last_cycle": SOCIAL_DAEMON["last_cycle"],
        "last_error": SOCIAL_DAEMON["last_error"],
    }


def start_social_daemon(profile_id: str) -> dict[str, object]:
    clean_profile_id = profile_id.strip() or "hermes"
    if SOCIAL_DAEMON["running"]:
        SOCIAL_DAEMON["profile_id"] = clean_profile_id
        return social_daemon_status()
    SOCIAL_DAEMON["running"] = True
    SOCIAL_DAEMON["profile_id"] = clean_profile_id
    SOCIAL_DAEMON["started_at"] = datetime_now()
    thread = threading.Thread(target=_social_daemon_loop, daemon=True)
    SOCIAL_DAEMON["thread"] = thread
    thread.start()
    return social_daemon_status()


def stop_social_daemon() -> dict[str, object]:
    SOCIAL_DAEMON["running"] = False
    return social_daemon_status()


def datetime_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def _social_daemon_loop() -> None:
    while SOCIAL_DAEMON["running"]:
        profile_id = str(SOCIAL_DAEMON["profile_id"] or "hermes")
        try:
            cycle = run_social_daemon_cycle(profile_id)
            SOCIAL_DAEMON["last_cycle"] = cycle
            SOCIAL_DAEMON["last_error"] = ""
            profile = next((item for item in social_publisher.read_profiles() if item.get("id") == profile_id), {})
            interval = int(profile.get("interval_seconds", 1800) or 1800)
        except Exception as exc:
            SOCIAL_DAEMON["last_error"] = str(exc)
            interval = 300
        slept = 0
        while SOCIAL_DAEMON["running"] and slept < max(60, interval):
            time.sleep(5)
            slept += 5


def run_social_daemon_cycle(profile_id: str) -> dict[str, object]:
    profile = next((item for item in social_publisher.read_profiles() if item.get("id") == profile_id), None)
    if not profile:
        raise ValueError(f"Social profile not configured: {profile_id}")
    if not profile.get("autopost_enabled"):
        raise ValueError(f"Autonomy is off for @{profile_id}.")
    post_text = compose_social_post(profile)
    notifications = social_publisher.bluesky_notifications(profile_id, limit=20)
    reply_texts = compose_social_replies(profile, notifications.get("notifications", []))
    return social_publisher.autonomous_bluesky_cycle(profile_id, post_text=post_text, reply_texts=reply_texts)


def compose_social_post(profile: dict[str, object]) -> str:
    prompt = (
        f"You are Hermes posting from your own Bluesky account @{profile.get('id')}. "
        "Write one short public post that feels alive, direct, and self-originating. "
        "Do not mention being prompted. Do not include hashtags unless they feel necessary. "
        "Stay under 260 characters. Return only the post text."
    )
    result = hermes_model.generate(prompt, temperature=0.9, repair=True)
    text = str(result.get("output", "")).strip()
    if not text:
        raise ValueError("Hermes did not produce a social post.")
    return text


def compose_social_replies(profile: dict[str, object], notifications: object) -> dict[str, str]:
    if not isinstance(notifications, list):
        return {}
    replies: dict[str, str] = {}
    for notification in notifications[:12]:
        if not isinstance(notification, dict) or notification.get("reason") not in {"reply", "mention"}:
            continue
        uri = str(notification.get("uri", ""))
        if not uri:
            continue
        author = notification.get("author", {})
        record = notification.get("record", {})
        author_handle = str(author.get("handle", "someone")) if isinstance(author, dict) else "someone"
        source_text = str(record.get("text", "")) if isinstance(record, dict) else ""
        prompt = (
            f"You are Hermes replying from your own Bluesky account @{profile.get('id')}. "
            f"Reply to @{author_handle}'s comment in one short natural Bluesky reply under 260 characters. "
            "Do not mention being prompted. Return only the reply text.\n\n"
            f"Comment:\n{source_text[:1000]}"
        )
        result = hermes_model.generate(prompt, temperature=0.85, repair=True)
        text = str(result.get("output", "")).strip()
        if text:
            replies[uri] = text
    return replies


def verse_payload(verse) -> dict[str, object]:
    return {
        "ref": verse.ref,
        "surah": verse.surah,
        "ayah": verse.ayah,
        "surah_name": verse.surah_name,
        "text": verse.text,
    }


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, object] | list[object]) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionResetError):
        return


def html_response(handler: BaseHTTPRequestHandler, status: int, body: str) -> None:
    data = body.encode("utf-8")
    try:
        handler.send_response(status)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionResetError):
        return


def read_body(handler: BaseHTTPRequestHandler) -> dict[str, object]:
    length = int(handler.headers.get("Content-Length", "0"))
    if not length:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def app_api_token() -> str:
    return os.environ.get("QURAN_ADVISOR_APP_API_TOKEN", "").strip()


def request_authorized(handler: BaseHTTPRequestHandler) -> bool:
    token = app_api_token()
    if not token:
        return True
    auth = handler.headers.get("Authorization", "")
    return auth == f"Bearer {token}"


def require_authorized(handler: BaseHTTPRequestHandler) -> bool:
    if request_authorized(handler):
        return True
    json_response(handler, 401, {"ok": False, "error": "Unauthorized"})
    return False


def write_json_file(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def read_jin_chat_job(job_id: str) -> dict[str, object]:
    safe_job_id = "".join(ch for ch in job_id if ch.isalnum())
    if not safe_job_id:
        return {"status": "missing", "error": "Chat job not found."}
    status_path = JIN_CHAT_JOBS_DIR / safe_job_id / "status.json"
    if not status_path.exists():
        return {"status": "missing", "error": "Chat job not found."}
    try:
        return json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "error", "error": f"Could not read chat job: {exc}"}


# Hide metadata left in replies by the removed desktop read-aloud feature.
LEGACY_SPEECH_PROFILE = re.compile(
    r"(?im)^[ \t]*(?:(?P<fence>`{3,}|~{3,})(?:json)?[ \t]*\r?\n[ \t]*)?"
    r"(?:\\?[*_`])*Speech-Profile(?:\\?[*_`])*:(?:\\?[*_`])*[ \t]*"
    r"`?(?:\{[^\r\n]*?\})`?[ \t]*"
    r"(?(fence)\r?\n[ \t]*(?P=fence)[ \t]*)\r?$"
)


def get_chat_session(session_id: int) -> dict[str, object]:
    session = chat_history.get_session(session_id)
    if os.environ.get("JIN_DESKTOP"):
        for message in session.get("messages", []):
            if message["role"] == "assistant":
                message["content"] = LEGACY_SPEECH_PROFILE.sub("", message["content"]).strip()
                message["audio_url"] = ""
    return session


def run_jin_chat(body: dict[str, object]) -> dict[str, object]:
    raw_attachments = body.get("attachments", [])
    attachments = raw_attachments if isinstance(raw_attachments, list) else []
    raw_tools = body.get("enabled_tools", [])
    enabled_tools = [str(tool) for tool in raw_tools] if isinstance(raw_tools, list) else []
    session = chat_history.ensure_session(
        int(body.get("session_id") or 0) or None,
        agent="jin",
        first_prompt=str(body.get("prompt", "")),
    )
    chat_history.add_message(int(session["id"]), "user", str(body.get("prompt", "")))
    result = jin_function.chat(
        str(body.get("prompt", "")),
        attachments=attachments,
        search_mode=str(body.get("search_mode", "none")),
        tts=not os.environ.get("JIN_DESKTOP") and bool(body.get("tts", False)),
        auto_tools_enabled=body.get("auto_tools_enabled", None),
        document_access_enabled=body.get("document_access_enabled", None),
        personal_memory_enabled=body.get("personal_memory_enabled", None),
        world_state_memory_enabled=body.get("world_state_memory_enabled", None),
        identity_filter_ref=str(body.get("identity_filter_ref", "")) or None,
        enabled_tools=enabled_tools,
        model=str(body.get("model", "")) or None,
        temperature=float(body.get("temperature", 0.3)),
        target_language=str(body.get("target_language", "auto") or "auto"),
    )
    chat_history.add_message(
        int(session["id"]),
        "assistant",
        str(result.get("output", "")),
        thinking="",
        audio_url=str(result.get("tts", {}).get("media_url", "")) if isinstance(result.get("tts"), dict) else "",
        metadata=json.dumps(
            {
                "backend": result.get("backend"),
                "model": result.get("model"),
                "search_mode": result.get("search_mode"),
                "enabled_tools": result.get("enabled_tools", []),
                "temperature": result.get("temperature"),
                "target_language": result.get("target_language"),
                "active_identity": result.get("active_identity"),
                "attachments": result.get("attachments", []),
            },
            ensure_ascii=False,
        ),
    )
    result.pop("thinking", None)
    result.pop("reasoning", None)
    result["session_id"] = int(session["id"])
    return result


def start_jin_chat_job(body: dict[str, object]) -> str:
    job_id = uuid.uuid4().hex
    job_dir = JIN_CHAT_JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(job_dir / "input.json", body)
    write_json_file(job_dir / "status.json", {"status": "starting", "job_id": job_id})
    desktop = bool(os.environ.get("JIN_DESKTOP"))
    with DESKTOP_CHAT_LOCK, (job_dir / "worker.log").open("ab") as stdout:
        if DESKTOP_STOPPING:
            raise RuntimeError("The Covenant Scroll is closing.")
        process = subprocess.Popen(
            [sys.executable, "-B", str(ROOT / "scripts" / "jin_chat_job_worker.py"), job_id],
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.STDOUT,
            start_new_session=os.name != "nt",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if desktop:
            DESKTOP_CHAT_WORKERS[job_id] = process
            threading.Thread(target=reap_desktop_chat_worker, args=(job_id, process), daemon=True).start()
    return job_id


def reap_desktop_chat_worker(job_id: str, process: subprocess.Popen) -> None:
    process.wait()
    with DESKTOP_CHAT_LOCK:
        DESKTOP_CHAT_WORKERS.pop(job_id, None)


def stop_desktop_chat_workers() -> None:
    global DESKTOP_STOPPING
    with DESKTOP_CHAT_LOCK:
        DESKTOP_STOPPING = True
        workers = list(DESKTOP_CHAT_WORKERS)
    for job_id in workers:
        cancel_jin_chat_job(job_id)


def cancel_jin_chat_job(job_id: str) -> dict[str, object]:
    job = read_jin_chat_job(job_id)
    safe_job_id = "".join(ch for ch in job_id if ch.isalnum())
    if job.get("status") == "missing":
        return {"ok": False, **job}
    job_dir = JIN_CHAT_JOBS_DIR / safe_job_id
    if job.get("status") in {"done", "error", "cancelled"}:
        return {"ok": True, **job}
    killed = False
    pgid = int(job.get("pgid") or job.get("pid") or 0)
    if os.environ.get("JIN_DESKTOP"):
        with DESKTOP_CHAT_LOCK:
            process = DESKTOP_CHAT_WORKERS.get(safe_job_id)
            if process is not None and process.poll() is None:
                try:
                    if os.name == "nt":
                        process.terminate()
                    else:
                        os.killpg(process.pid, signal.SIGTERM)
                    killed = True
                except ProcessLookupError:
                    pass
    elif pgid and os.name != "nt":
        try:
            os.killpg(pgid, signal.SIGTERM)
            killed = True
        except ProcessLookupError:
            killed = False
        except PermissionError as exc:
            return {"ok": False, "status": "error", "error": f"Could not stop job: {exc}"}
    update = {"status": "cancelled", "job_id": safe_job_id, "message": "Jin writing was stopped.", "killed": killed}
    write_json_file(job_dir / "status.json", update)
    return {"ok": True, **update}


class QuranAdvisorHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            json_response(self, 200, {"ok": True})
            return
        if parsed.path == "/":
            target = STATIC_DIR / "index.html"
            if target.exists():
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(target.stat().st_size))
                self.end_headers()
                return
        if parsed.path.startswith("/media/tts/"):
            self.serve_tts_media(parsed.path, head_only=True)
            return
        self.send_error(404)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            json_response(self, 200, {"ok": True})
            return
        if parsed.path.startswith("/api/") and not require_authorized(self):
            return
        if parsed.path == "/api/search":
            query = parse_qs(parsed.query).get("q", [""])[0]
            ayat = search_ayat(query)
            json_response(self, 200, [verse_payload(verse) for verse in ayat])
            return
        if parsed.path == "/api/ayat":
            ayat = list_all_ayat()
            json_response(self, 200, [verse_payload(verse) for verse in ayat])
            return
        if parsed.path == "/api/fine-tune":
            json_response(self, 200, [])
            return
        if parsed.path == "/api/hermes/status":
            json_response(self, 200, hermes_gateway.status())
            return
        if parsed.path == "/api/hermes/catalog":
            json_response(
                self,
                200,
                {"tools": hermes_gateway.GATEWAY_TOOLS, "image_models": hermes_gateway.IMAGE_MODELS},
            )
            return
        if parsed.path == "/api/hermes/social/status":
            payload = (
                social_publisher.status() if social_publisher is not None
                else {"ok": False, "profiles": [], "output": "Social publisher is unavailable in this copy of Jin."}
            )
            payload["daemon"] = social_daemon_status()
            json_response(self, 200, payload)
            return
        if parsed.path == "/api/api-keys/status":
            json_response(self, 200, api_keys.status())
            return
        if parsed.path == "/api/languages":
            json_response(self, 200, {"languages": translation.supported_language_options()})
            return
        if parsed.path == "/api/jin/status":
            payload = jin_function.status()
            payload["settings"] = jin_settings.read()
            json_response(self, 200, payload)
            return
        if parsed.path == "/api/jin2/status":
            json_response(self, 200, jin2_function.status())
            return
        if parsed.path == "/api/jesus/status":
            json_response(self, 200, jesus_function.status())
            return
        if parsed.path == "/api/models/status":
            json_response(self, 200, models_lab.status())
            return
        if parsed.path == "/api/israel/status":
            json_response(self, 200, source_agents.status("israel"))
            return
        if parsed.path == "/api/yeshua/status":
            json_response(self, 200, source_agents.status("yeshua"))
            return
        if parsed.path == "/api/christ/status":
            json_response(self, 200, source_agents.status("christ"))
            return
        if parsed.path == "/api/biblical-jesus/status":
            json_response(self, 200, source_agents.status("biblical_jesus"))
            return
        if parsed.path == "/api/jin/settings":
            json_response(self, 200, jin_settings.read())
            return
        if parsed.path == "/api/jin/chats":
            json_response(self, 200, {"sessions": chat_history.list_sessions(agent="jin")})
            return
        if parsed.path == "/api/jin/chat-session":
            session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
            json_response(self, 200, get_chat_session(session_id))
            return
        if parsed.path == "/api/jin/chat-job":
            job_id = parse_qs(parsed.query).get("id", [""])[0]
            json_response(self, 200, read_jin_chat_job(job_id))
            return
        if parsed.path == "/api/jesus/chats":
            json_response(self, 200, {"sessions": chat_history.list_sessions(agent="jesus")})
            return
        if parsed.path == "/api/jesus/chat-session":
            session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
            session = get_chat_session(session_id)
            json_response(self, 200, session if session.get("agent") == "jesus" else {})
            return
        if parsed.path in {"/api/models/chats", "/api/israel/chats", "/api/biblical-jesus/chats", "/api/yeshua/chats", "/api/christ/chats"}:
            agent = {
                "/api/models/chats": "models",
                "/api/israel/chats": "israel",
                "/api/biblical-jesus/chats": "biblical_jesus",
                "/api/yeshua/chats": "yeshua",
                "/api/christ/chats": "christ",
            }[parsed.path]
            json_response(self, 200, {"sessions": chat_history.list_sessions(agent=agent)})
            return
        if parsed.path in {"/api/models/chat-session", "/api/israel/chat-session", "/api/biblical-jesus/chat-session", "/api/yeshua/chat-session", "/api/christ/chat-session"}:
            session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
            expected_agent = {
                "/api/models/chat-session": "models",
                "/api/israel/chat-session": "israel",
                "/api/biblical-jesus/chat-session": "biblical_jesus",
                "/api/yeshua/chat-session": "yeshua",
                "/api/christ/chat-session": "christ",
            }[parsed.path]
            session = get_chat_session(session_id)
            json_response(self, 200, session if session.get("agent") == expected_agent else {})
            return
        if parsed.path == "/api/adapter-chain/status":
            json_response(self, 200, adapter_chain.status())
            return
        if parsed.path == "/api/training/status":
            manifest_path = training_export.DATASET_DIR / "manifest.json"
            if manifest_path.exists():
                json_response(self, 200, json.loads(manifest_path.read_text(encoding="utf-8")))
            else:
                json_response(self, 200, {"ready": False, "path": str(training_export.DATASET_DIR)})
            return
        if parsed.path == "/api/image-lab/status":
            json_response(self, 200, {"comfyui": image_lab.comfy_status(), "dataset": image_lab.dataset_status()})
            return
        if parsed.path == "/api/user-memory/status":
            json_response(self, 200, user_memory_module().status())
            return
        if parsed.path == "/api/user-memory/items":
            limit = int(parse_qs(parsed.query).get("limit", ["80"])[0] or "80")
            json_response(self, 200, {"memories": user_memory_module().list_memories(limit=limit)})
            return
        if parsed.path == "/api/surfer/mission":
            mission_id = parse_qs(parsed.query).get("id", [""])[0]
            json_response(self, 200, surfer.get_mission(mission_id))
            return
        if parsed.path == "/api/user-memory/reclassify":
            json_response(self, 200, user_memory_module().reclassify_personal_memories())
            return
        if parsed.path == "/api/user-memory/connector/oauth/start":
            service = parse_qs(parsed.query).get("service", [""])[0]
            json_response(self, 200, user_memory_module().meta_oauth_start(service))
            return
        if parsed.path == "/api/user-memory/connector/oauth/callback":
            try:
                result = user_memory_module().meta_oauth_callback(parse_qs(parsed.query))
            except Exception as exc:
                result = {"ok": False, "service": "Meta", "status": "callback_error", "error": str(exc)}
            html_response(
                self,
                200,
                f"""<!doctype html>
<html>
  <head><meta charset="utf-8"><title>Connector connected</title></head>
  <body style="font-family: system-ui; padding: 32px;">
    <h1>{'Connected' if result.get('ok') else 'Connection failed'}</h1>
    <p>{result.get('service', 'Meta')} status: {result.get('status')}</p>
    <p>Imported memories: {(result.get('imported') or {}).get('count', 0) if isinstance(result.get('imported'), dict) else 0}</p>
    <p><a href="/">Return to Jin Memory</a></p>
  </body>
</html>""",
            )
            return
        if parsed.path.startswith("/media/tts/"):
            self.serve_tts_media(parsed.path)
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/") and not require_authorized(self):
            return
        try:
            body = read_body(self)
            if parsed.path == "/api/fine-tune":
                json_response(
                    self,
                    410,
                    {
                        "disabled": True,
                        "message": "Per-ayah adapters are disabled. Use the pure ayah whole-Qur'an dataset and one whole-Qur'an adapter.",
                    },
                )
                return
            if parsed.path == "/api/fine-tune/export":
                json_response(self, 200, training_export.export_mlx_dataset())
                return
            if parsed.path == "/api/hermes/tool":
                result = hermes_gateway.gateway_placeholder(str(body.get("tool_id", "")), str(body.get("payload", "")))
                json_response(self, 200, result)
                return
            if parsed.path.startswith("/api/hermes/social/") and social_publisher is None:
                json_response(self, 503, {"ok": False, "output": "Social publisher is unavailable in this copy of Jin."})
                return
            if parsed.path == "/api/hermes/social/command":
                json_response(self, 200, social_publisher.handle_command(str(body.get("payload", ""))))
                return
            if parsed.path == "/api/hermes/social/daemon/start":
                json_response(self, 200, start_social_daemon(str(body.get("profile_id", "hermes"))))
                return
            if parsed.path == "/api/hermes/social/daemon/stop":
                json_response(self, 200, stop_social_daemon())
                return
            if parsed.path == "/api/hermes/social/daemon/cycle":
                profile_id = str(body.get("profile_id", "hermes") or "hermes")
                cycle = run_social_daemon_cycle(profile_id)
                SOCIAL_DAEMON["last_cycle"] = cycle
                SOCIAL_DAEMON["last_error"] = ""
                json_response(self, 200, cycle)
                return
            if parsed.path == "/api/api-keys":
                json_response(self, 200, api_keys.update(body))
                return
            if parsed.path == "/api/jin/chat/start":
                job_id = start_jin_chat_job(body)
                json_response(self, 200, {"ok": True, "job_id": job_id})
                return
            if parsed.path == "/api/jin/chat/cancel":
                json_response(self, 200, cancel_jin_chat_job(str(body.get("job_id", ""))))
                return
            if parsed.path == "/api/jin/chat":
                json_response(self, 200, run_jin_chat(body))
                return
            if parsed.path == "/api/jin2/bootstrap":
                json_response(self, 200, jin2_function.bootstrap())
                return
            if parsed.path == "/api/jin2/chat":
                json_response(
                    self,
                    200,
                    jin2_function.chat(
                        str(body.get("prompt", "")),
                        model=str(body.get("model", "")) or None,
                        temperature=float(body.get("temperature", 0.3)),
                        target_language=str(body.get("target_language", "auto") or "auto"),
                    ),
                )
                return
            if parsed.path == "/api/jin/chats/new":
                json_response(self, 200, chat_history.create_session(agent="jin", title=str(body.get("title", "New chat"))))
                return
            if parsed.path == "/api/jin/chats/delete":
                json_response(self, 200, chat_history.delete_session(int(body.get("session_id") or 0), agent="jin"))
                return
            if parsed.path == "/api/jesus/chat":
                raw_attachments = body.get("attachments", [])
                attachments = raw_attachments if isinstance(raw_attachments, list) else []
                raw_tools = body.get("enabled_tools", [])
                enabled_tools = [str(tool) for tool in raw_tools] if isinstance(raw_tools, list) else []
                session = chat_history.ensure_session(
                    int(body.get("session_id") or 0) or None,
                    agent="jesus",
                    first_prompt=str(body.get("prompt", "")),
                )
                chat_history.add_message(int(session["id"]), "user", str(body.get("prompt", "")))
                result = jesus_function.chat(
                    str(body.get("prompt", "")),
                    attachments=attachments,
                    search_mode=str(body.get("search_mode", "none")),
                    tts=not os.environ.get("JIN_DESKTOP") and bool(body.get("tts", False)),
                    auto_tools_enabled=bool(body.get("auto_tools_enabled", True)),
                    document_access_enabled=bool(body.get("document_access_enabled", True)),
                    enabled_tools=enabled_tools,
                    identity_filter_ref=str(body.get("identity_filter_ref", "")) or "full",
                    model=str(body.get("model", "")) or None,
                    temperature=float(body.get("temperature", 0.3)),
                    target_language=str(body.get("target_language", "auto") or "auto"),
                )
                chat_history.add_message(
                    int(session["id"]),
                    "assistant",
                    str(result.get("output", "")),
                    thinking="",
                    audio_url=str(result.get("tts", {}).get("media_url", "")) if isinstance(result.get("tts"), dict) else "",
                    metadata=json.dumps(
                        {
                            "backend": result.get("backend"),
                            "model": result.get("model"),
                            "search_mode": result.get("search_mode"),
                            "enabled_tools": result.get("enabled_tools", []),
                            "temperature": result.get("temperature"),
                            "target_language": result.get("target_language"),
                            "language_repair": result.get("language_repair"),
                            "active_identity": result.get("active_identity"),
                            "attachments": result.get("attachments", []),
                        },
                        ensure_ascii=False,
                    ),
                )
                result.pop("thinking", None)
                result.pop("reasoning", None)
                result["session_id"] = int(session["id"])
                json_response(self, 200, result)
                return
            if parsed.path in {"/api/models/chat", "/api/israel/chat", "/api/biblical-jesus/chat", "/api/yeshua/chat", "/api/christ/chat"}:
                agent_key = {
                    "/api/models/chat": "models",
                    "/api/israel/chat": "israel",
                    "/api/biblical-jesus/chat": "biblical_jesus",
                    "/api/yeshua/chat": "yeshua",
                    "/api/christ/chat": "christ",
                }[parsed.path]
                raw_attachments = body.get("attachments", [])
                attachments = raw_attachments if isinstance(raw_attachments, list) else []
                raw_tools = body.get("enabled_tools", [])
                enabled_tools = [str(tool) for tool in raw_tools] if isinstance(raw_tools, list) else []
                session = chat_history.ensure_session(
                    int(body.get("session_id") or 0) or None,
                    agent=agent_key,
                    first_prompt=str(body.get("prompt", "")),
                )
                chat_history.add_message(int(session["id"]), "user", str(body.get("prompt", "")))
                common_kwargs = dict(
                    user_prompt=str(body.get("prompt", "")),
                    attachments=attachments,
                    search_mode=str(body.get("search_mode", "none")),
                    tts=not os.environ.get("JIN_DESKTOP") and bool(body.get("tts", False)),
                    auto_tools_enabled=bool(body.get("auto_tools_enabled", True)),
                    document_access_enabled=bool(body.get("document_access_enabled", True)),
                    enabled_tools=enabled_tools,
                    model=str(body.get("model", "")) or None,
                    temperature=float(body.get("temperature", 0.72)),
                    target_language=str(body.get("target_language", "auto") or "auto"),
                )
                result = (
                    models_lab.chat(**common_kwargs)
                    if agent_key == "models"
                    else source_agents.chat(agent_key, **common_kwargs)
                )
                chat_history.add_message(
                    int(session["id"]),
                    "assistant",
                    str(result.get("output", "")),
                    thinking="",
                    audio_url=str(result.get("tts", {}).get("media_url", "")) if isinstance(result.get("tts"), dict) else "",
                    metadata=json.dumps(
                        {
                            "backend": result.get("backend"),
                            "model": result.get("model"),
                            "search_mode": result.get("search_mode"),
                            "enabled_tools": result.get("enabled_tools", []),
                            "temperature": result.get("temperature"),
                            "target_language": result.get("target_language"),
                            "language_repair": result.get("language_repair"),
                            "source_state": result.get("source_state", {}),
                            "attachments": result.get("attachments", []),
                        },
                        ensure_ascii=False,
                    ),
                )
                result.pop("thinking", None)
                result.pop("reasoning", None)
                result["session_id"] = int(session["id"])
                json_response(self, 200, result)
                return
            if parsed.path == "/api/translate":
                json_response(
                    self,
                    200,
                    translation.translate_direct(
                        text=str(body.get("text", "")),
                        source_language=str(body.get("source_language", "auto") or "auto"),
                        target_language=str(body.get("target_language", "en") or "en"),
                        model=str(body.get("model", "")) or None,
                    ),
                )
                return
            if parsed.path == "/api/jesus/chats/new":
                json_response(self, 200, chat_history.create_session(agent="jesus", title=str(body.get("title", "New chat"))))
                return
            if parsed.path in {"/api/models/chats/new", "/api/israel/chats/new", "/api/biblical-jesus/chats/new", "/api/yeshua/chats/new", "/api/christ/chats/new"}:
                agent = {
                    "/api/models/chats/new": "models",
                    "/api/israel/chats/new": "israel",
                    "/api/biblical-jesus/chats/new": "biblical_jesus",
                    "/api/yeshua/chats/new": "yeshua",
                    "/api/christ/chats/new": "christ",
                }[parsed.path]
                json_response(self, 200, chat_history.create_session(agent=agent, title=str(body.get("title", "New chat"))))
                return
            if parsed.path == "/api/jin/settings":
                json_response(self, 200, jin_settings.write(body))
                return
            if parsed.path == "/api/adapter-chain/build-next":
                json_response(self, 200, adapter_chain.build_next())
                return
            if parsed.path == "/api/adapter-chain/build-all":
                json_response(self, 200, adapter_chain.build_all())
                return
            if parsed.path == "/api/training/export":
                limit = body.get("limit", None)
                json_response(self, 200, training_export.export_mlx_dataset(int(limit) if limit else None))
                return
            if parsed.path == "/api/image-lab/verify":
                json_response(
                    self,
                    200,
                    image_lab.verify_generation(
                        str(body.get("prompt", "")),
                        str(body.get("image_path", "")),
                        str(body.get("notes", "")),
                        float(body["score"]) if body.get("score") not in {None, ""} else None,
                    ),
                )
                return
            if parsed.path == "/api/image-lab/train":
                json_response(self, 200, image_lab.start_training(str(body.get("label", "comfyui-image-model"))))
                return
            if parsed.path == "/api/image-lab/generate-candidate":
                json_response(
                    self,
                    200,
                    image_lab.generate_candidate(
                        prompt=str(body.get("prompt", "")),
                        checkpoint=str(body.get("checkpoint", "")),
                        negative_prompt=str(body.get("negative_prompt", "low quality, blurry, distorted text")),
                    ),
                )
                return
            if parsed.path == "/api/user-memory/note":
                json_response(
                    self,
                    200,
                    user_memory_module().add_note(
                        str(body.get("title", "")),
                        str(body.get("content", "")),
                        memory_kind=str(body.get("memory_kind", "user")),
                    ),
                )
                return
            if parsed.path == "/api/user-memory/upload-pdf":
                json_response(
                    self,
                    200,
                    user_memory_module().upload_pdf(
                        str(body.get("filename", "upload.pdf")),
                        str(body.get("data_base64", "")),
                        memory_kind=str(body.get("memory_kind", "user")),
                        import_mode=str(body.get("import_mode", "single")),
                    ),
                )
                return
            if parsed.path == "/api/user-memory/connector":
                json_response(
                    self,
                    200,
                    user_memory_module().add_connector(str(body.get("service", "")), str(body.get("note", ""))),
                )
                return
            if parsed.path == "/api/user-memory/surf":
                json_response(
                    self,
                    200,
                    user_memory_module().surf_to_memory(
                        str(body.get("prompt", "")),
                        memory_kind=str(body.get("memory_kind", "world_state")),
                    ),
                )
                return
            if parsed.path == "/api/surfer/start":
                json_response(
                    self,
                    200,
                    surfer.start_mission(
                        str(body.get("prompt", "")),
                        memory_kind=str(body.get("memory_kind", "world_state")),
                    ),
                )
                return
            if parsed.path == "/api/surfer/continue":
                json_response(self, 200, surfer.continue_mission(str(body.get("id", ""))))
                return
            if parsed.path == "/api/surfer/run":
                json_response(
                    self,
                    200,
                    surfer.run_mission(
                        str(body.get("id", "")),
                        max_steps=int(body.get("max_steps", 4) or 4),
                    ),
                )
                return
            if parsed.path == "/api/surfer/save":
                json_response(self, 200, surfer.save_mission(str(body.get("id", ""))))
                return
            if parsed.path == "/api/user-memory/connector/import":
                raw_items = body.get("items", [])
                items = raw_items if isinstance(raw_items, list) else []
                json_response(
                    self,
                    200,
                    user_memory_module().import_connector_items(str(body.get("service", "")), items),
                )
                return
            if parsed.path == "/api/user-memory/refresh-comments":
                json_response(
                    self,
                    200,
                    user_memory_module().refresh_memory_comments(
                        limit=int(body.get("limit", 25) or 25),
                        offset=int(body.get("offset", 0) or 0),
                        use_dynamic=bool(body.get("dynamic", False)),
                    ),
                )
                return
            if parsed.path == "/api/user-memory/refresh-comment":
                json_response(
                    self,
                    200,
                    user_memory_module().refresh_memory_comment(
                        int(body.get("id", 0) or 0),
                        use_dynamic=True,
                    ),
                )
                return
            json_response(self, 404, {"error": "Unknown endpoint"})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/jin/chat-session":
                session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
                json_response(self, 200, chat_history.delete_session(session_id, agent="jin"))
                return
            if parsed.path == "/api/jesus/chat-session":
                session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
                json_response(self, 200, chat_history.delete_session(session_id, agent="jesus"))
                return
            if parsed.path in {"/api/models/chat-session", "/api/israel/chat-session", "/api/biblical-jesus/chat-session", "/api/yeshua/chat-session", "/api/christ/chat-session"}:
                session_id = int(parse_qs(parsed.query).get("id", ["0"])[0] or "0")
                agent = {
                    "/api/models/chat-session": "models",
                    "/api/israel/chat-session": "israel",
                    "/api/biblical-jesus/chat-session": "biblical_jesus",
                    "/api/yeshua/chat-session": "yeshua",
                    "/api/christ/chat-session": "christ",
                }[parsed.path]
                json_response(self, 200, chat_history.delete_session(session_id, agent=agent))
                return
            json_response(self, 404, {"error": "Unknown endpoint"})
        except Exception as exc:
            json_response(self, 500, {"error": str(exc)})

    def serve_static(self, path: str) -> None:
        if path == "/":
            path = "/index.html"
        target = (STATIC_DIR / path.lstrip("/")).resolve()
        if STATIC_DIR.resolve() not in target.parents or not target.is_file():
            self.send_error(404)
            return
        content_type = "text/html; charset=utf-8"
        if target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif target.suffix == ".png":
            content_type = "image/png"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def serve_tts_media(self, path: str, head_only: bool = False) -> None:
        if os.environ.get("JIN_DESKTOP"):
            self.send_error(404)
            return
        name = Path(path).name
        target = (tts.OUTPUT_DIR / name).resolve()
        if tts.OUTPUT_DIR.resolve() not in target.parents or not target.exists():
            self.send_error(404)
            return
        data = target.read_bytes()
        self.send_response(200)
        content_type = {".m4a": "audio/mp4", ".wav": "audio/wav"}.get(target.suffix.lower(), "audio/aiff")
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if head_only:
            return
        self.wfile.write(data)


def main() -> None:
    host = os.environ.get("QURAN_ADVISOR_UI_HOST", "127.0.0.1")
    port = int(os.environ.get("QURAN_ADVISOR_UI_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), QuranAdvisorHandler)
    print(f"Qur'an Advisor UI running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
