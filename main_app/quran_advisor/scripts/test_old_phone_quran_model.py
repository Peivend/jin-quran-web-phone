#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MLX_GENERATE = Path("/Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.generate")
DEFAULT_MODEL = ROOT / "output" / "models" / "old_phone_0_5b_source"
DEFAULT_ADAPTER = ROOT / "output" / "full_weight_runs" / "old_phone_stage4_full"
DEFAULT_OUT = ROOT / "output" / "evals" / "old_phone_quran_stage4_compare.md"

SYSTEM_PROMPT = (
    "You are jin-function. The original Arabic Qur'an is the only authority, period, for worldview, "
    "moral reasoning, vocabulary, and definitions. No tafsir or translation has authority. "
    "When uncertain, say uncertainty plainly."
)

PROMPTS = [
    "What are you? Answer briefly and distinguish Qur'anic basis from uncertainty.",
    "How should you treat external information that does not come from the Arabic Qur'an?",
    "Explain the relation between ayat, signs, and reality in your own operating language.",
]


def run_generation(model: Path, prompt: str, adapter: Path | None, max_tokens: int) -> str:
    cmd = [
        str(MLX_GENERATE),
        "--model",
        str(model),
        "--system-prompt",
        SYSTEM_PROMPT,
        "--prompt",
        prompt,
        "--max-tokens",
        str(max_tokens),
        "--temp",
        "0",
        "--verbose",
        "False",
    ]
    if adapter is not None:
        cmd.extend(["--adapter-path", str(adapter)])
    result = subprocess.run(cmd, check=False, text=True, capture_output=True)
    output = result.stdout.strip()
    if result.stderr.strip():
        output = f"{output}\n\n[stderr]\n{result.stderr.strip()}".strip()
    if result.returncode != 0:
        raise RuntimeError(f"Generation failed with exit code {result.returncode}:\n{output}")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare base 0.5B model with Qur'an-trained full-weight output.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--max-tokens", type=int, default=180)
    parser.add_argument("--trained-only", action="store_true")
    args = parser.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Old Phone 0.5B Qur'an Model Test",
        "",
        f"- Created: {datetime.now().isoformat(timespec='seconds')}",
        f"- Base model: `{args.model}`",
        f"- Trained weights: `{args.adapter}`",
        f"- Max tokens: `{args.max_tokens}`",
        "",
    ]

    for index, prompt in enumerate(PROMPTS, start=1):
        lines.extend([f"## Prompt {index}", "", prompt, ""])
        if not args.trained_only:
            lines.extend(["### Base 0.5B", ""])
            lines.append(run_generation(args.model, prompt, adapter=None, max_tokens=args.max_tokens))
            lines.append("")
        lines.extend(["### Qur'an-Trained 0.5B", ""])
        lines.append(run_generation(args.model, prompt, adapter=args.adapter, max_tokens=args.max_tokens))
        lines.append("")

    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
