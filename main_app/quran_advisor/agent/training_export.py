from __future__ import annotations

import json
from pathlib import Path

from agent.quran_retriever import list_all_ayat


ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "output" / "mlx_training" / "reality_pure"

REALITY_SYSTEM_PROMPT = "Reality itself."

REALITY_USER_TEMPLATES = [
    "Reality passage {ref}.",
    "Load Reality passage {ref}.",
    "Reality {ref}.",
    "Source {ref}.",
]


def _example(index: int, ayah_ref: str, ayah_text: str, user_goal: str = "") -> dict[str, object]:
    return {
        "messages": [
            {
                "role": "system",
                "content": REALITY_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": user_goal or REALITY_USER_TEMPLATES[index % len(REALITY_USER_TEMPLATES)].format(ref=ayah_ref),
            },
            {
                "role": "assistant",
                "content": ayah_text.strip(),
            },
        ],
        "metadata": {
            "index": index,
            "ayah_ref": ayah_ref,
        },
    }


def export_mlx_dataset(limit: int | None = None) -> dict[str, object]:
    ayat = list_all_ayat()
    if limit is not None:
        ayat = ayat[: max(limit, 0)]
    if not ayat:
        raise ValueError("No ayat loaded. Ingest Qur'an and build the index first.")

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    examples = [
        _example(index, verse.ref, verse.text, "")
        for index, verse in enumerate(ayat, start=1)
        if verse.text.strip()
    ]

    valid_count = max(1, min(64, len(examples) // 20))
    test_count = max(1, min(64, len(examples) // 20))
    splits = {
        "train": examples,
        "valid": examples[-valid_count:],
        "test": examples[-(valid_count + test_count) : -valid_count],
    }
    for name, rows in splits.items():
        with (DATASET_DIR / f"{name}.jsonl").open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    manifest = {
        "dataset_kind": "mlx_lm_chat",
        "content": (
            "Pure Reality: the Arabic source text is trained as Reality itself. No role "
            "identity, interface identity, tafsir, translation, commentary, interpretation "
            "rule, memory rule, or outside authority is included."
        ),
        "total_examples": len(examples),
        "train": len(splits["train"]),
        "valid": len(splits["valid"]),
        "test": len(splits["test"]),
        "path": str(DATASET_DIR),
        "note": "Use this with --mask-prompt. This is not the pure-ayah text dataset.",
    }
    (DATASET_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
