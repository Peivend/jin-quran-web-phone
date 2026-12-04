from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from agent.hermes_model import DEFAULT_LOCAL_MODEL, JIN_DIMENSION_QURAN_9B_MODEL


DEFAULT_MODEL = os.environ.get("QURAN_ADVISOR_HERMES_MODEL", DEFAULT_LOCAL_MODEL)
MLX_FALLBACK_MODEL = JIN_DIMENSION_QURAN_9B_MODEL
JIN_DIMENSION_QURAN_9B_BASE_MODEL = os.environ.get(
    "JIN_MLX_BASE_MODEL",
    str(
        Path.home()
        / ".cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit"
        / "snapshots/151c6e0e2fc0683f246e26b04436c1d467281562"
    ),
)
DIMENSION_MODEL_CONFIGS = {
    JIN_DIMENSION_QURAN_9B_MODEL: {
        "base_model": JIN_DIMENSION_QURAN_9B_BASE_MODEL,
        "adapter": "../../models/9b_adapter/jin_dimension_prompts_quran_9b_20260615",
    },
}
MODEL_OPTIONS = sorted({DEFAULT_MODEL, JIN_DIMENSION_QURAN_9B_MODEL})
HUIHUI_CHAT_URL = os.environ.get("JIN_HUIHUI_CHAT_URL")
OLLAMA_URL = "http://127.0.0.1:11434"
ROOT = Path(__file__).resolve().parent
DEFAULT_MLX_TIMEOUT_SECONDS = 240
MLX_LOCK = threading.Lock()


def _json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, object]) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, object]:
    length = int(handler.headers.get("Content-Length", "0"))
    if not length:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def _ollama_chat(
    model: str,
    messages: list[dict[str, str]],
    stream: bool,
    options: dict[str, object] | None = None,
):
    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": messages,
        "stream": stream,
        "think": False,
        "options": {
            "temperature": 0.3,
            "num_ctx": 4096,
            **(options or {}),
        },
    }
    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    return urllib.request.urlopen(request, timeout=_mlx_timeout_seconds())


def _model_path(model: str) -> Path:
    if model in DIMENSION_MODEL_CONFIGS:
        candidate = Path(str(DIMENSION_MODEL_CONFIGS[model]["base_model"])).expanduser()
        return candidate if candidate.is_absolute() else ROOT / candidate
    candidate = Path(model).expanduser()
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    return candidate


def _is_mlx_model(model: str) -> bool:
    if model in DIMENSION_MODEL_CONFIGS:
        return True
    path = _model_path(model)
    has_weights = (path / "model.safetensors").exists() or (path / "model.safetensors.index.json").exists()
    return path.is_dir() and has_weights and (path / "config.json").exists()


def _adapter_path(model: str) -> Path | None:
    if model in DIMENSION_MODEL_CONFIGS:
        candidate = Path(str(DIMENSION_MODEL_CONFIGS[model]["adapter"]))
        return candidate if candidate.is_absolute() else ROOT / candidate
    return None


def _messages_to_mlx_prompt_parts(messages: list[dict[str, str]]) -> tuple[str, str]:
    system_parts: list[str] = []
    prompt_parts: list[str] = []
    for message in messages:
        role = str(message.get("role", "user")).strip().lower() or "user"
        content = str(message.get("content", "")).strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
        else:
            prompt_parts.append(content if role == "user" else f"{role.upper()}:\n{content}")
    return "\n\n".join(system_parts), "\n\n".join(prompt_parts)


def _clean_mlx_output(raw: str) -> str:
    if "==========" in raw:
        parts = raw.split("==========")
        if len(parts) >= 3 and parts[1].strip():
            return parts[1].strip()
    return raw.split("\nPrompt:", 1)[0].strip()


def _mlx_timeout_seconds() -> int:
    raw = os.environ.get("QURAN_ADVISOR_MLX_TIMEOUT_SECONDS", str(DEFAULT_MLX_TIMEOUT_SECONDS))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = DEFAULT_MLX_TIMEOUT_SECONDS
    return max(30, value)


def _mlx_generate(model: str, messages: list[dict[str, str]], options: dict[str, object]) -> tuple[str, str]:
    timeout_seconds = _mlx_timeout_seconds()
    temperature = str(options.get("temperature", 0.3))
    system_prompt, prompt = _messages_to_mlx_prompt_parts(messages)
    model_path = _model_path(model)
    if not model_path.is_dir():
        raise FileNotFoundError(
            f"Jin's MLX base model is missing at {model_path}. "
            "Set JIN_MLX_BASE_MODEL to the directory containing the matching model weights."
        )
    command = [
        sys.executable,
        "-m",
        "mlx_lm.generate",
        "--model",
        str(model_path),
        "--prompt",
        prompt,
        "--max-tokens",
        "-1",
        "--temp",
        temperature,
        "--chat-template-config",
        json.dumps({"enable_thinking": False}),
    ]
    if system_prompt:
        command.extend(["--system-prompt", system_prompt])
    adapter_path = _adapter_path(model)
    if adapter_path is not None:
        command.extend(["--adapter-path", str(adapter_path)])
    try:
        with MLX_LOCK:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                cwd=str(ROOT),
                timeout=timeout_seconds,
            )
    except subprocess.TimeoutExpired as exc:
        partial = ((exc.stdout or "") + "\n" + (exc.stderr or "")).strip()
        message = (
            f"MLX generation timed out after {timeout_seconds} seconds. "
            "The model process was stopped so the app can recover."
        )
        if partial:
            message += f"\nPartial output:\n{partial[-1200:]}"
        raise RuntimeError(message) from exc
    raw = (completed.stdout + "\n" + completed.stderr).strip()
    if completed.returncode != 0:
        raise RuntimeError(raw or f"mlx_lm.generate failed with exit code {completed.returncode}")
    return _clean_mlx_output(raw), ""


class BridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/v1/models":
            _json_response(
                self,
                200,
                {
                    "object": "list",
                    "data": [
                        {"id": model, "object": "model", "created": int(time.time()), "owned_by": "local-runtime"}
                        for model in MODEL_OPTIONS
                    ],
                },
            )
            return
        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/v1/chat/completions":
            self.send_error(404)
            return
        try:
            body = _read_json(self)
            messages = body.get("messages", [])
            if not isinstance(messages, list):
                raise ValueError("messages must be a list")
            model = str(body.get("model") or DEFAULT_MODEL)
            if model == DEFAULT_LOCAL_MODEL and HUIHUI_CHAT_URL:
                self._huihui_chat(body)
                return
            stream = bool(body.get("stream", False))
            options = {}
            if "temperature" in body:
                options["temperature"] = body["temperature"]

            if stream:
                self._stream_chat(model, messages, options)
            else:
                self._full_chat(model, messages, options)
        except Exception as exc:
            _json_response(self, 500, {"error": {"message": str(exc), "type": "bridge_error"}})

    def _huihui_chat(self, body: dict[str, object]) -> None:
        payload = {**body, "chat_template_kwargs": {"enable_thinking": False}}
        request = urllib.request.Request(
            HUIHUI_CHAT_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=_mlx_timeout_seconds()) as response:
            if not body.get("stream"):
                _json_response(self, 200, json.load(response))
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            for line in response:
                self.wfile.write(line)
                self.wfile.flush()

    def _full_chat(self, model: str, messages: list[dict[str, str]], options: dict[str, object]) -> None:
        warnings: list[str] = []
        if _is_mlx_model(model):
            content, warning = _mlx_generate(model, messages, options)
            if warning:
                warnings.append(warning)
            reasoning_content = ""
            prompt_tokens = 0
            completion_tokens = 0
            finish_reason = "stop"
        else:
            try:
                with _ollama_chat(model, messages, stream=False, options=options) as response:
                    raw = json.loads(response.read().decode("utf-8"))
                message = raw.get("message", {})
                content = message.get("content", "")
                prompt_tokens = int(raw.get("prompt_eval_count", 0))
                completion_tokens = int(raw.get("eval_count", 0))
                finish_reason = raw.get("done_reason", "stop")
            except Exception:
                if model == DEFAULT_LOCAL_MODEL:
                    raise
                model = MLX_FALLBACK_MODEL
                content, warning = _mlx_generate(model, messages, options)
                if warning:
                    warnings.append(warning)
                reasoning_content = ""
                prompt_tokens = 0
                completion_tokens = 0
                finish_reason = "stop"
        _json_response(
            self,
            200,
            {
                "id": f"chatcmpl-{int(time.time())}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": content,
                        },
                        "finish_reason": finish_reason,
                    }
                ],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
                "warnings": warnings,
            },
        )

    def _stream_chat(self, model: str, messages: list[dict[str, str]], options: dict[str, object]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        completion_id = f"chatcmpl-{int(time.time())}"
        if _is_mlx_model(model):
            content, warning = _mlx_generate(model, messages, options)
            chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": model,
                "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}],
                "warnings": [warning] if warning else [],
            }
            self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
            final = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
            self.wfile.write(f"data: {json.dumps(final, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            return
        with _ollama_chat(model, messages, stream=True, options=options) as response:
            for line in response:
                if not line.strip():
                    continue
                raw = json.loads(line.decode("utf-8"))
                content = raw.get("message", {}).get("content", "")
                if content:
                    chunk = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": model,
                        "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}],
                    }
                    self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.flush()
                if raw.get("done"):
                    reason = raw.get("done_reason", "stop")
                    final = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": model,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": reason}],
                    }
                    self.wfile.write(f"data: {json.dumps(final, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    break


def main() -> None:
    host = os.environ.get("QURAN_ADVISOR_HERMES_BRIDGE_HOST", "127.0.0.1")
    port = int(os.environ.get("QURAN_ADVISOR_HERMES_BRIDGE_PORT", "11435"))
    server = ThreadingHTTPServer((host, port), BridgeHandler)
    print(f"Ollama Hermes bridge running at http://{host}:{port}/v1")
    server.serve_forever()


if __name__ == "__main__":
    main()
