"""Start the installed web app and its private local inference server."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import certifi

MODEL_SHA256 = "ea1858ef4dc4b648b8dbb44612962a0333e945060dd0545ac0f28d7c4416e4b3"
MODEL_SIZE = 5627045248
MODEL_URL = (
    "https://huggingface.co/mradermacher/Huihui-Qwen3.5-9B-abliterated-GGUF/"
    "resolve/419ca34f424adbd9276c09e0271cb6b718e8da1d/"
    "Huihui-Qwen3.5-9B-abliterated.Q4_K_M.gguf?download=true"
)
STOP = threading.Event()


def report(**message: object) -> None:
    print(json.dumps(message), flush=True)


def install_model(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{MODEL_SHA256}.gguf"
    if target.is_file() and target.stat().st_size == MODEL_SIZE:
        return target

    partial = target.with_suffix(".partial")
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > MODEL_SIZE:
        partial.unlink()
        offset = 0

    if offset < MODEL_SIZE:
        report(status="Downloading the local 9B model (5.6 GB)…", progress=offset / MODEL_SIZE)
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        download = urllib.request.Request(MODEL_URL, headers=headers)
        tls = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(download, timeout=20, context=tls) as response:
            if response.status != 206:
                offset = 0
            elif response.headers.get("Content-Range") != f"bytes {offset}-{MODEL_SIZE - 1}/{MODEL_SIZE}":
                raise RuntimeError("The model server returned an unexpected download range.")
            with partial.open("ab" if offset else "wb") as stream:
                last_update = 0.0
                while chunk := response.read(1024 * 1024):
                    if STOP.is_set():
                        return target
                    stream.write(chunk)
                    offset += len(chunk)
                    if offset > MODEL_SIZE:
                        raise RuntimeError("The model download exceeded its expected size.")
                    if time.monotonic() - last_update >= 0.5:
                        report(status="Downloading the local 9B model (5.6 GB)…", progress=offset / MODEL_SIZE)
                        last_update = time.monotonic()

    if offset != MODEL_SIZE:
        raise RuntimeError("The model download was interrupted. Reopen The Covenant Scroll to resume.")
    report(status="Verifying the model…")
    digest = hashlib.sha256()
    with partial.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if STOP.is_set():
                return target
            digest.update(chunk)
    if digest.hexdigest() != MODEL_SHA256:
        partial.unlink()
        raise RuntimeError("The model checksum did not match. Reopen The Covenant Scroll to download it again.")
    partial.replace(target)
    return target


def wait_for_model(process: subprocess.Popen, url: str) -> None:
    deadline = time.monotonic() + 300
    while not STOP.is_set():
        if process.poll() is not None:
            raise RuntimeError("The local model server stopped during startup. See model.log for details.")
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=1) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("The local model took too long to start. See model.log for details.")
        STOP.wait(0.5)


def stop_on_close() -> None:
    os.read(sys.stdin.fileno(), 1)
    STOP.set()


def main() -> None:
    resources, state = map(Path, sys.argv[1:3])
    development = len(sys.argv) > 3
    source = Path(sys.argv[3]) if development else Path(__file__).resolve().parent
    workspace = state / ("workspace-dev" if development else "workspace")
    workspace.mkdir(parents=True, exist_ok=True)
    for name in ("agent", "tools", "web", "data", "models", "scripts", "web_server.py"):
        item = source / name
        if item.is_dir():
            shutil.copytree(item, workspace / item.name, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__"))
        elif item.suffix == ".py":
            shutil.copy2(item, workspace / item.name)
    os.chdir(workspace)
    sys.path.insert(0, str(workspace))
    os.environ["JIN_DESKTOP"] = "1"
    os.environ["QURAN_ADVISOR_DYNAMIC_MEMORY_COMMENTS"] = "0"
    import web_server

    class DesktopHandler(web_server.QuranAdvisorHandler):
        def parse_request(self) -> bool:
            if not super().parse_request():
                return False
            if (self.headers.get("Sec-Fetch-Site") == "cross-site"
                    or not web_server.request_authorized(self)):
                self.send_error(403)
                return False
            return True

    threading.Thread(target=stop_on_close, daemon=True).start()
    weights = install_model(state / "models")
    if STOP.is_set():
        return

    report(status="Starting the local 9B model…")
    llama = resources / "llama"
    executable = llama / ("llama-server.exe" if os.name == "nt" else "llama-server")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    model_key = secrets.token_urlsafe(32)
    url = f"http://127.0.0.1:{port}"
    os.environ["QURAN_ADVISOR_HERMES_BRIDGE_URL"] = f"{url}/v1"
    os.environ["JIN_DESKTOP_MODEL_KEY"] = model_key
    os.environ["QURAN_ADVISOR_HERMES_MODEL"] = web_server.hermes_model.DEFAULT_LOCAL_MODEL

    with (state / "model.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [str(executable), "--model", str(weights), "--alias",
             web_server.hermes_model.DEFAULT_LOCAL_MODEL, "--host", "127.0.0.1",
             "--port", str(port), "--api-key", model_key, "--device", "none",
             "--n-gpu-layers", "0", "--no-op-offload", "--no-kv-offload", "--no-mmproj",
             "--ctx-size", "4096", "--parallel", "1", "--no-ui"],
            cwd=llama, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            wait_for_model(process, url)
            if STOP.is_set():
                return
            with ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler) as server:
                server.timeout = 0.25
                report(url=f"http://127.0.0.1:{server.server_port}")
                while not STOP.is_set():
                    if process.poll() is not None:
                        raise RuntimeError("The local model server stopped. See model.log for details.")
                    server.handle_request()
        finally:
            try:
                web_server.stop_desktop_chat_workers()
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if not STOP.is_set():
            report(error=str(exc))
            raise
