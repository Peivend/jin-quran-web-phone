from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_URLS = {
    "tiny.en": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en.bin",
    "base.en": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin",
    "base": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin",
    "small": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Download a local whisper.cpp ggml model for audio transcription.")
    parser.add_argument("--model", choices=sorted(MODEL_URLS), default="base.en")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "models" / "whisper")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    url = MODEL_URLS[args.model]
    target = args.output_dir / url.rsplit("/", 1)[-1]
    if target.exists() and target.stat().st_size > 1_000_000:
        print(target)
        return
    print(f"Downloading {url} -> {target}")
    urllib.request.urlretrieve(url, target)
    print(target)


if __name__ == "__main__":
    main()
