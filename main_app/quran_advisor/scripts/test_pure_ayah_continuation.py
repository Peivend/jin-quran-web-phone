#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MLX_GENERATE = Path("/Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.generate")
DEFAULT_MODEL = ROOT / "output" / "models" / "old_phone_0_5b_source"
DEFAULT_ADAPTER = ROOT / "output" / "full_weight_runs" / "old_phone_pure_ayah_stage1_full"
DEFAULT_OUT = ROOT / "output" / "evals" / "old_phone_pure_ayah_stage1_arabic_continuation.md"

PROMPTS = [
    "بِسْمِ اللَّهِ الرَّحْمَـٰنِ الرَّحِيمِ\nالْحَمْدُ لِلَّهِ",
    "ذَٰلِكَ الْكِتَابُ لَا رَيْبَ",
    "اللَّهُ نُورُ السَّمَاوَاتِ وَالْأَرْضِ",
]


def run_generation(model: Path, prompt: str, adapter: Path | None, max_tokens: int) -> str:
    cmd = [
        str(MLX_GENERATE),
        "--model",
        str(model),
        "--prompt",
        prompt,
        "--max-tokens",
        str(max_tokens),
        "--temp",
        "0",
        "--ignore-chat-template",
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
    parser = argparse.ArgumentParser(description="Compare Arabic continuation behavior for pure ayah adapter.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--max-tokens", type=int, default=120)
    args = parser.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Pure Ayah Arabic Continuation Test",
        "",
        f"- Created: {datetime.now().isoformat(timespec='seconds')}",
        f"- Base model: `{args.model}`",
        f"- Trained weights: `{args.adapter}`",
        f"- Max tokens: `{args.max_tokens}`",
        "",
    ]
    for index, prompt in enumerate(PROMPTS, start=1):
        lines.extend([f"## Prompt {index}", "", prompt, "", "### Base Model", ""])
        lines.append(run_generation(args.model, prompt, adapter=None, max_tokens=args.max_tokens))
        lines.extend(["", "### Pure-Ayah-Trained Model", ""])
        lines.append(run_generation(args.model, prompt, adapter=args.adapter, max_tokens=args.max_tokens))
        lines.append("")
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
