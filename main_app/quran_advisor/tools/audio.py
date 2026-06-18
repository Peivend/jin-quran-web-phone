from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np


COMMON_WHISPER_MODELS = [
    Path(__file__).resolve().parents[1] / "models" / "whisper" / "ggml-base.en.bin",
    Path(__file__).resolve().parents[1] / "models" / "whisper" / "ggml-tiny.en.bin",
    Path(__file__).resolve().parents[1] / "models" / "whisper" / "ggml-base.bin",
    Path(__file__).resolve().parents[1] / "models" / "whisper" / "ggml-small.bin",
    Path("~/models/ggml-base.en.bin").expanduser(),
    Path("~/models/ggml-base.bin").expanduser(),
    Path("~/models/ggml-small.bin").expanduser(),
    Path("~/Downloads/ggml-base.en.bin").expanduser(),
    Path("~/Downloads/ggml-base.bin").expanduser(),
    Path("~/Downloads/ggml-small.bin").expanduser(),
    Path("/opt/homebrew/share/whisper.cpp/models/ggml-base.en.bin"),
    Path("/opt/homebrew/share/whisper.cpp/models/ggml-base.bin"),
]

PITCH_CLASSES = ["C", "C#/Db", "D", "D#/Eb", "E", "F", "F#/Gb", "G", "G#/Ab", "A", "A#/Bb", "B"]
MAX_ANALYSIS_SECONDS = int(os.environ.get("QURAN_ADVISOR_AUDIO_ANALYSIS_SECONDS", "45"))


def analyze_audio(path: Path) -> str:
    metadata = audio_metadata(path)
    transcript = transcribe_audio(path)
    music = analyze_music(path)
    return "\n\n".join(part for part in [metadata, transcript, music] if part)


def audio_metadata(path: Path) -> str:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return "Audio metadata unavailable: ffprobe is not installed."
    try:
        completed = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration,size,bit_rate:stream=codec_type,codec_name,sample_rate,channels",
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
        return f"Audio metadata failed: {exc}"
    if completed.returncode != 0:
        return f"Audio metadata failed: {(completed.stderr or completed.stdout).strip()[:1000]}"
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return "Audio metadata observation:\n" + completed.stdout[:3000]
    return "Audio metadata observation:\n" + json.dumps(payload, ensure_ascii=False, indent=2)[:4000]


def transcribe_audio(path: Path) -> str:
    whisper = shutil.which("whisper-cli")
    if not whisper:
        return "Speech transcription unavailable: whisper-cli is not installed."
    model = whisper_model_path()
    if not model:
        return (
            "Speech transcription unavailable: no local whisper.cpp ggml model was found. "
            "Set QURAN_ADVISOR_WHISPER_MODEL to a ggml model path to enable transcription."
        )
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return "Speech transcription unavailable: ffmpeg is not installed."
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "speech.wav"
        converted = convert_audio(path, wav_path, sample_rate=16000)
        if converted:
            return converted
        output_base = Path(tmp) / "transcript"
        command = [
            whisper,
            "-m",
            str(model),
            "-f",
            str(wav_path),
            "-l",
            "auto",
            "-nt",
            "-np",
            "-otxt",
            "-of",
            str(output_base),
        ]
        try:
            completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            return "Speech transcription failed: whisper-cli timed out."
        text_path = output_base.with_suffix(".txt")
        transcript = text_path.read_text(encoding="utf-8", errors="replace").strip() if text_path.exists() else ""
        if not transcript:
            transcript = (completed.stdout or completed.stderr).strip()
        transcript = transcript.strip()
        if not transcript:
            return "Speech transcription completed, but no speech text was detected."
        return "Speech transcription observation:\n" + transcript[:6000]


def whisper_model_path() -> Path | None:
    env_path = os.environ.get("QURAN_ADVISOR_WHISPER_MODEL", "").strip()
    if env_path and Path(env_path).expanduser().exists():
        return Path(env_path).expanduser()
    for path in COMMON_WHISPER_MODELS:
        if path.exists():
            return path
    return None


def analyze_music(path: Path) -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return "Music hearing unavailable: ffmpeg is not installed."
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "music.wav"
        converted = convert_audio(path, wav_path, sample_rate=22050)
        if converted:
            return converted.replace("Audio conversion", "Music hearing")
        try:
            features = music_features_from_wav(wav_path)
        except Exception as exc:
            return f"Music hearing failed: {exc}"
    return "Music hearing observation:\n" + json.dumps(features, ensure_ascii=False, indent=2)


def convert_audio(path: Path, output_path: Path, sample_rate: int) -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return "Audio conversion failed: ffmpeg is not installed."
    command = [
        ffmpeg,
        "-y",
        "-i",
        str(path),
        "-t",
        str(MAX_ANALYSIS_SECONDS),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-sample_fmt",
        "s16",
        str(output_path),
    ]
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "Audio conversion failed: ffmpeg timed out."
    if completed.returncode != 0 or not output_path.exists():
        return f"Audio conversion failed: {(completed.stderr or completed.stdout).strip()[:1000]}"
    return ""


def music_features_from_wav(path: Path) -> dict[str, object]:
    samples, sample_rate = read_wav_mono(path)
    if samples.size == 0:
        return {"status": "empty_audio"}
    duration = samples.size / sample_rate
    rms = float(np.sqrt(np.mean(samples**2)))
    peak = float(np.max(np.abs(samples)))
    silence_ratio = float(np.mean(np.abs(samples) < 0.01))
    zcr = zero_crossing_rate(samples)
    spectrum = spectral_features(samples, sample_rate)
    tempo = estimate_tempo(samples, sample_rate)
    pitch_center = estimate_pitch_center(samples, sample_rate)
    return {
        "duration_seconds": round(duration, 2),
        "sample_rate": sample_rate,
        "rms_loudness": round(rms, 4),
        "peak_amplitude": round(peak, 4),
        "silence_ratio": round(silence_ratio, 3),
        "zero_crossing_rate": round(zcr, 4),
        "estimated_tempo_bpm": tempo,
        "spectral_centroid_hz": spectrum["centroid_hz"],
        "spectral_rolloff_hz": spectrum["rolloff_hz"],
        "dominant_frequency_hz": spectrum["dominant_frequency_hz"],
        "pitch_class_center": pitch_center,
        "interpretation": interpret_music_features(rms, silence_ratio, tempo, spectrum["centroid_hz"]),
    }


def read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_rate = handle.getframerate()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError(f"Expected 16-bit WAV, got {width * 8}-bit")
    data = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data, sample_rate


def zero_crossing_rate(samples: np.ndarray) -> float:
    if samples.size < 2:
        return 0.0
    return float(np.mean(np.abs(np.diff(np.signbit(samples)))))


def spectral_features(samples: np.ndarray, sample_rate: int) -> dict[str, int]:
    frame_size = min(4096, max(512, 2 ** int(math.log2(max(512, min(samples.size, 4096))))))
    if samples.size < frame_size:
        frame = np.pad(samples, (0, frame_size - samples.size))
    else:
        start = max(0, samples.size // 2 - frame_size // 2)
        frame = samples[start : start + frame_size]
    window = np.hanning(frame.size)
    magnitude = np.abs(np.fft.rfft(frame * window))
    freqs = np.fft.rfftfreq(frame.size, d=1 / sample_rate)
    total = float(np.sum(magnitude))
    if total <= 0:
        return {"centroid_hz": 0, "rolloff_hz": 0, "dominant_frequency_hz": 0}
    centroid = int(np.sum(freqs * magnitude) / total)
    cumulative = np.cumsum(magnitude)
    rolloff = int(freqs[int(np.searchsorted(cumulative, total * 0.85))])
    dominant = int(freqs[int(np.argmax(magnitude))])
    return {"centroid_hz": centroid, "rolloff_hz": rolloff, "dominant_frequency_hz": dominant}


def estimate_tempo(samples: np.ndarray, sample_rate: int) -> int | None:
    hop = 512
    frame = 1024
    if samples.size < sample_rate * 2:
        return None
    envelope = []
    previous = np.zeros(frame // 2 + 1)
    for start in range(0, samples.size - frame, hop):
        chunk = samples[start : start + frame] * np.hanning(frame)
        magnitude = np.abs(np.fft.rfft(chunk))
        envelope.append(float(np.sum(np.maximum(magnitude - previous, 0))))
        previous = magnitude
    env = np.asarray(envelope, dtype=np.float32)
    if env.size < 8 or float(np.max(env)) <= 0:
        return None
    env = env - np.mean(env)
    corr = np.correlate(env, env, mode="full")[env.size - 1 :]
    min_bpm, max_bpm = 60, 180
    min_lag = int((60 / max_bpm) * sample_rate / hop)
    max_lag = int((60 / min_bpm) * sample_rate / hop)
    max_lag = min(max_lag, corr.size - 1)
    if max_lag <= min_lag:
        return None
    lag = int(np.argmax(corr[min_lag:max_lag]) + min_lag)
    if lag <= 0:
        return None
    return int(round(60 * sample_rate / (lag * hop)))


def estimate_pitch_center(samples: np.ndarray, sample_rate: int) -> str:
    frame_size = 8192
    if samples.size < frame_size:
        frame = np.pad(samples, (0, frame_size - samples.size))
    else:
        frame = samples[: min(samples.size, sample_rate * 30)]
    if frame.size > frame_size:
        frame = frame[: frame_size]
    magnitude = np.abs(np.fft.rfft(frame * np.hanning(frame.size)))
    freqs = np.fft.rfftfreq(frame.size, d=1 / sample_rate)
    chroma = np.zeros(12, dtype=np.float64)
    for freq, mag in zip(freqs, magnitude):
        if 60 <= freq <= 2000 and mag > 0:
            midi = int(round(69 + 12 * math.log2(freq / 440.0)))
            chroma[midi % 12] += mag
    if float(np.max(chroma)) <= 0:
        return "undetermined"
    return PITCH_CLASSES[int(np.argmax(chroma))]


def interpret_music_features(rms: float, silence_ratio: float, tempo: int | None, centroid: int) -> str:
    energy = "quiet" if rms < 0.04 else "moderate" if rms < 0.16 else "loud"
    density = "sparse or interrupted" if silence_ratio > 0.45 else "continuous"
    brightness = "dark/warm" if centroid < 900 else "balanced" if centroid < 2500 else "bright"
    tempo_text = f"around {tempo} BPM" if tempo else "tempo unclear"
    return f"{energy}, {density}, {brightness}; {tempo_text}."
