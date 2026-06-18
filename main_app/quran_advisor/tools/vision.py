from __future__ import annotations

import base64
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_VISION_MODEL = "huihui_ai/qwen3-vl-abliterated:8b"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"


def analyze_image(path: Path) -> str:
    model = os.environ.get("QURAN_ADVISOR_VISION_MODEL", DEFAULT_VISION_MODEL)
    base_url = os.environ.get("QURAN_ADVISOR_OLLAMA_URL", DEFAULT_OLLAMA_URL).rstrip("/")
    raw = path.read_bytes()
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": "Describe this image concretely for Jin as an observation. Do not infer identity or authority.",
                "images": [base64.b64encode(raw).decode("ascii")],
            }
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 500},
    }
    request = urllib.request.Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        return str(data.get("message", {}).get("content", "")).strip() or "Vision model returned no description."
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return f"Vision analysis failed: {exc}"


def analyze_video(path: Path) -> str:
    try:
        completed = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration,size:stream=codec_type,codec_name,width,height",
                "-of",
                "json",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return f"Video analysis failed: {exc}"
    if completed.returncode != 0:
        return f"Video analysis failed: {completed.stderr.strip()[:1000]}"
    return "Video metadata observation:\n" + completed.stdout[:4000]
