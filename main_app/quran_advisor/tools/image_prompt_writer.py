from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output" / "image_prompts"


def write_prompt(topic: str, ayah_refs: list[str]) -> str:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = OUTPUT_DIR / f"image-prompt-{stamp}.md"
    refs = ", ".join(ayah_refs) if ayah_refs else "No ayah references found"
    content = f"""# Qur'an-Grounded Image Prompt

Topic: {topic}

Ayat references shaping the concept: {refs}

Prompt:
Create a respectful, non-devotional visual concept inspired by the Qur'anic themes connected to the listed ayat. Avoid depicting Allah, prophets, angels as factual portraits, unseen realities as literal certainties, or any claim that the image represents the Qur'an itself. Focus on atmosphere, landscape, calligraphic abstraction, light, natural signs, moral contrast, and human-scale reflection.

Important boundary:
This is only a prompt-writing tool. No image generation has been performed.
"""
    path.write_text(content, encoding="utf-8")
    return f"Wrote {path}"
