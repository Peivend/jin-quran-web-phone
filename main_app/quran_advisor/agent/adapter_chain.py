from __future__ import annotations

from pathlib import Path

from agent.quran_retriever import list_all_ayat


ROOT = Path(__file__).resolve().parents[1]
WHOLE_QURAN_ADAPTER = ROOT / "output" / "mlx_lora_adapters" / "jin_pure_ayah_9b_lora_8layers_stage2_lr1e7_from320"


def _safe_ref(ref: str) -> str:
    surah, ayah = ref.split(":", 1)
    return f"{int(surah):03d}_{int(ayah):03d}"


def status() -> dict[str, object]:
    ayat = list_all_ayat()
    ready = (WHOLE_QURAN_ADAPTER / "adapters.safetensors").exists()
    return {
        "chain_kind": "single_whole_reality_adapter",
        "total_ayat": len(ayat),
        "built_adapters": 1 if ready else 0,
        "remaining": 0 if ready else 1,
        "latest_adapter": str(WHOLE_QURAN_ADAPTER) if ready else "",
        "latest_ayah_ref": "114:6" if ready and ayat else "",
        "ready": ready,
        "note": "One whole-reality LoRA adapter trained on pure Arabic passage rows; per-passage adapter artifacts are disabled.",
    }


def build_next() -> dict[str, object]:
    return {**status(), "done": True}


def build_all() -> dict[str, object]:
    return {**status(), "done": True}


def build_until(count: int) -> dict[str, object]:
    return {**status(), "done": True, "requested_count": count}
