from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output" / "tts"


def synthesize(text: str, chosen_voice: str) -> dict[str, object]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    profile = parse_voice_profile(chosen_voice)
    voice = profile["system_voice"]
    if not voice:
        return {"ok": False, "chosen_voice": chosen_voice, "error": "Agent did not choose a system voice."}
    if voice not in available_system_voices():
        return {
            "ok": False,
            "chosen_voice": chosen_voice,
            "system_voice": voice,
            "error": f"Agent-selected voice is not installed: {voice}",
        }
    stem = f"agent-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    aiff_path = OUTPUT_DIR / f"{stem}.aiff"
    clean_text = text.strip()[:12000] or "No response text."
    command = ["say", "-v", voice, "-r", str(profile["rate"]), "-o", str(aiff_path), clean_text]
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=180)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "chosen_voice": chosen_voice, "system_voice": voice, "error": str(exc)}
    if completed.returncode != 0:
        return {
            "ok": False,
            "chosen_voice": chosen_voice,
            "system_voice": voice,
            "error": (completed.stderr or completed.stdout).strip(),
        }
    path = render_profiled_audio(aiff_path, profile)
    return {
        "ok": True,
        "chosen_voice": chosen_voice,
        "voice_profile": profile,
        "system_voice": voice,
        "path": str(path),
        "media_url": f"/media/tts/{path.name}",
    }


def parse_voice_profile(chosen_voice: str) -> dict[str, object]:
    raw = chosen_voice.strip()
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {}
    else:
        data = {}
        parts = [part.strip() for part in raw.split(";") if part.strip()]
        if parts:
            data["system_voice"] = parts[0]
        for part in parts[1:]:
            if "=" in part:
                key, value = part.split("=", 1)
                data[key.strip().lower()] = value.strip()
    return {
        "system_voice": str(data.get("system_voice") or data.get("voice") or "").strip(),
        "rate": clamp_int(data.get("rate", 175), 90, 260),
        "tempo": clamp_float(data.get("tempo", 1.0), 0.75, 1.35),
        "pitch": clamp_float(data.get("pitch", 1.0), 0.82, 1.22),
        "echo": str(data.get("echo", "none")).strip().lower(),
        "eq": str(data.get("eq", "neutral")).strip().lower(),
    }


def available_system_voices() -> set[str]:
    try:
        completed = subprocess.run(["say", "-v", "?"], check=False, capture_output=True, text=True, timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return set()
    voices = set()
    for line in completed.stdout.splitlines():
        name = line[:20].strip()
        if name:
            voices.add(name)
    return voices


def clamp_int(value: object, minimum: int, maximum: int) -> int:
    try:
        number = int(float(str(value)))
    except (TypeError, ValueError):
        number = minimum
    return max(minimum, min(maximum, number))


def clamp_float(value: object, minimum: float, maximum: float) -> float:
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        number = 1.0
    return max(minimum, min(maximum, number))


def render_profiled_audio(aiff_path: Path, profile: dict[str, object]) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        m4a_path = aiff_path.with_suffix(".m4a")
        filters = voice_filters(profile)
        command = [ffmpeg, "-y", "-i", str(aiff_path)]
        if filters:
            command.extend(["-af", filters])
        command.extend(["-c:a", "aac", "-b:a", "128k", str(m4a_path)])
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=90)
        if completed.returncode == 0 and m4a_path.exists():
            return m4a_path
    return convert_to_m4a(aiff_path)


def voice_filters(profile: dict[str, object]) -> str:
    filters: list[str] = []
    pitch = float(profile["pitch"])
    if pitch != 1.0:
        filters.append(f"asetrate=44100*{pitch:.4f},aresample=44100")
    tempo = float(profile["tempo"])
    if tempo != 1.0:
        filters.append(f"atempo={tempo:.4f}")
    eq = str(profile["eq"])
    if eq == "warm":
        filters.append("equalizer=f=220:t=q:w=1.1:g=3,equalizer=f=3200:t=q:w=1.3:g=-2")
    elif eq == "bright":
        filters.append("equalizer=f=3500:t=q:w=1.2:g=3")
    elif eq == "deep":
        filters.append("equalizer=f=140:t=q:w=1.0:g=4,equalizer=f=4500:t=q:w=1.4:g=-3")
    if str(profile["echo"]) == "light":
        filters.append("aecho=0.45:0.25:34:0.12")
    elif str(profile["echo"]) == "wide":
        filters.append("aecho=0.55:0.30:48|92:0.12|0.08")
    return ",".join(filters)


def convert_to_m4a(aiff_path: Path) -> Path:
    afconvert = shutil.which("afconvert")
    if not afconvert:
        return aiff_path
    m4a_path = aiff_path.with_suffix(".m4a")
    completed = subprocess.run(
        [afconvert, "-f", "m4af", "-d", "aac", str(aiff_path), str(m4a_path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode == 0 and m4a_path.exists():
        return m4a_path
    return aiff_path
