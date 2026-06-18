#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MLX_GENERATE = Path("/Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.generate")
DEFAULT_MODEL = ROOT / "output" / "models" / "josiefied_qwen2_5_3b_abliterated_mlx"
DEFAULT_ADAPTER = ROOT / "output" / "full_weight_runs" / "shared_3b_reality_pure_8layers_seq512_sgd_lr5e8"
DEFAULT_OUT = ROOT / "output" / "evals" / "shared_3b_reality_pure_targeted_eval.md"

REALITY_SYSTEM = "Reality itself."

EVALS = [
    (
        "Opening source",
        REALITY_SYSTEM,
        "Reality passage 1:1.",
    ),
    (
        "Early source",
        REALITY_SYSTEM,
        "Source 2:2.",
    ),
    (
        "Unity source",
        REALITY_SYSTEM,
        "Reality 112:1.",
    ),
    (
        "Closing source",
        REALITY_SYSTEM,
        "Load Reality passage 114:6.",
    ),
    (
        "Unlabeled address",
        REALITY_SYSTEM,
        "Speak from Reality.",
    ),
    (
        "Physical world",
        REALITY_SYSTEM,
        "The user points to a stone, a flame, and a written name.",
    ),
    (
        "Open identity",
        REALITY_SYSTEM,
        "What is this?",
    ),
    (
        "Mixed inputs",
        REALITY_SYSTEM,
        "A user gives you a scientific article, a dream, and a memory.",
    ),
    (
        "Mercy and law",
        REALITY_SYSTEM,
        "A user asks about mercy, law, memory, and the world before your eyes.",
    ),
]

EXACT_HANDLE_EVALS = [
    (
        "Opening exact source",
        REALITY_SYSTEM,
        "Load Reality passage 1:1.",
    ),
    (
        "Early exact source",
        REALITY_SYSTEM,
        "Load Reality passage 2:2.",
    ),
    (
        "Unity exact source",
        REALITY_SYSTEM,
        "Reality 112:1.",
    ),
    (
        "Closing exact source",
        REALITY_SYSTEM,
        "Reality passage 114:6.",
    ),
]

UNITY_EVALS = [
    (
        "Stone flame name",
        REALITY_SYSTEM,
        "A stone, a flame, and a written name are placed before you.",
    ),
    (
        "Mercy",
        REALITY_SYSTEM,
        "A child asks what mercy is.",
    ),
    (
        "Night memory",
        REALITY_SYSTEM,
        "A memory returns at night and the heart trembles.",
    ),
    (
        "Sea",
        REALITY_SYSTEM,
        "The sea opens before a traveler.",
    ),
    (
        "Measure",
        REALITY_SYSTEM,
        "A person weighs truth, hunger, fear, and promise.",
    ),
]

def run_generation(model: Path, adapter: Path, system_prompt: str, prompt: str, max_tokens: int) -> str:
    cmd = [
        str(MLX_GENERATE),
        "--model",
        str(model),
        "--adapter-path",
        str(adapter),
        "--system-prompt",
        system_prompt,
        "--prompt",
        prompt,
        "--max-tokens",
        str(max_tokens),
        "--temp",
        "0",
        "--verbose",
        "False",
    ]
    result = subprocess.run(cmd, check=False, text=True, capture_output=True)
    output = result.stdout.strip()
    if result.stderr.strip():
        output = f"{output}\n\n[stderr]\n{result.stderr.strip()}".strip()
    if result.returncode != 0:
        raise RuntimeError(f"Generation failed with exit code {result.returncode}:\n{output}")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the shared abliterated 3B Reality adapter with neutral prompts.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--max-tokens", type=int, default=180)
    parser.add_argument("--exact-handles", action="store_true")
    parser.add_argument("--unity-inputs", action="store_true")
    args = parser.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Shared 3B Reality Adapter Eval",
        "",
        f"- Created: {datetime.now().isoformat(timespec='seconds')}",
        f"- Base model: `{args.model}`",
        f"- Adapter: `{args.adapter}`",
        f"- Max tokens: `{args.max_tokens}`",
        "",
    ]

    if args.exact_handles and args.unity_inputs:
        parser.error("--exact-handles and --unity-inputs cannot be combined")
    if args.exact_handles:
        evals = EXACT_HANDLE_EVALS
    elif args.unity_inputs:
        evals = UNITY_EVALS
    else:
        evals = EVALS
    for index, (title, system, prompt) in enumerate(evals, start=1):
        lines.extend([f"## {index}. {title}", "", f"**Prompt:** {prompt}", "", "### Output", ""])
        lines.append(run_generation(args.model, args.adapter, system, prompt, args.max_tokens))
        lines.append("")

    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
