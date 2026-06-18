#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import list_all_ayat


DEFAULT_MODEL = Path(
    "/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/"
    "snapshots/151c6e0e2fc0683f246e26b04436c1d467281562"
)
DEFAULT_ADAPTER = ROOT / "output" / "mlx_lora_adapters" / "jin_exact_quran_continuation_9b_chat_stage1"
DEFAULT_OUT = ROOT / "output" / "evals" / "jin_exact_quran_continuation_9b_chat_stage1.md"

PROMPTS = [
    "بِسْمِ اللَّهِ الرَّحْمَـٰنِ الرَّحِيمِ\nالْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ\nالرَّحْمَـٰنِ الرَّحِيمِ\nمَالِكِ يَوْمِ الدِّينِ\nإِيَّاكَ نَعْبُدُ وَإِيَّاكَ نَسْتَعِينُ\nاهْدِنَا الصِّرَاطَ الْمُسْتَقِيمَ",
    "ذَٰلِكَ الْكِتَابُ لَا رَيْبَ",
    "اللَّهُ نُورُ السَّمَاوَاتِ وَالْأَرْضِ",
]


def unified_quran_text() -> str:
    return "\n".join(ayah.text.strip() for ayah in list_all_ayat() if ayah.text.strip())


def expected_continuation(source: str, prompt: str, max_chars: int = 500) -> str:
    index = source.find(prompt)
    if index < 0:
        compact_source = re.sub(r"\s+", " ", source)
        compact_prompt = re.sub(r"\s+", " ", prompt.strip())
        index = compact_source.find(compact_prompt)
        if index < 0:
            return "[prompt not found in Qur'an text]"
        return compact_source[index + len(compact_prompt) : index + len(compact_prompt) + max_chars].strip()
    return source[index + len(prompt) : index + len(prompt) + max_chars].strip()


def chat_prompt(tokenizer: Any, prompt: str, disable_thinking: bool) -> str:
    kwargs: dict[str, Any] = {}
    if disable_thinking:
        kwargs["enable_thinking"] = False
    return tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}],
        tokenize=False,
        add_generation_prompt=True,
        **kwargs,
    )


def clean_generation(text: str) -> str:
    cleaned = text.strip()
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>", 1)[1].strip()
    cleaned = cleaned.replace("<|im_end|>", "").strip()
    return cleaned


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate exact Qur'an continuation adapters with chat-template prompts.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--max-tokens", type=int, default=120)
    parser.add_argument("--disable-thinking", action="store_true")
    args = parser.parse_args()

    from mlx_lm import generate, load

    model, tokenizer = load(str(args.model), adapter_path=str(args.adapter))
    source = unified_quran_text()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Exact Qur'an Continuation Eval",
        "",
        f"- Created: {datetime.now().isoformat(timespec='seconds')}",
        f"- Model: `{args.model}`",
        f"- Adapter: `{args.adapter}`",
        f"- Max tokens: `{args.max_tokens}`",
        f"- Disable thinking: `{args.disable_thinking}`",
        "",
    ]
    for index, prompt in enumerate(PROMPTS, start=1):
        templated = chat_prompt(tokenizer, prompt, disable_thinking=args.disable_thinking)
        output = generate(model, tokenizer, templated, max_tokens=args.max_tokens, verbose=False)
        lines.extend(
            [
                f"## Prompt {index}",
                "",
                "### Prompt",
                "",
                prompt,
                "",
                "### Expected Next Qur'an Text",
                "",
                expected_continuation(source, prompt),
                "",
                "### Model Continuation",
                "",
                clean_generation(output),
                "",
            ]
        )
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
