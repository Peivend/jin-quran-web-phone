from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = ROOT / "memory" / "jin_settings.json"

DEFAULTS = {
    "auto_tools_enabled": True,
    "document_access_enabled": True,
    "personal_memory_enabled": True,
    "world_state_memory_enabled": True,
    "identity_filter_ref": "full",
}

BOOLEAN_KEYS = {
    "auto_tools_enabled",
    "document_access_enabled",
    "personal_memory_enabled",
    "world_state_memory_enabled",
}
STRING_KEYS = {"identity_filter_ref"}


def read() -> dict[str, object]:
    if not SETTINGS_PATH.exists():
        write(DEFAULTS)
        return dict(DEFAULTS)
    try:
        loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        loaded = {}
    settings = dict(DEFAULTS)
    settings.update({key: loaded[key] for key in DEFAULTS if key in loaded})
    return settings


def write(settings: dict[str, object]) -> dict[str, object]:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    merged = dict(DEFAULTS)
    merged.update({key: bool(settings[key]) for key in BOOLEAN_KEYS if key in settings})
    merged.update({key: str(settings[key] or DEFAULTS[key]) for key in STRING_KEYS if key in settings})
    SETTINGS_PATH.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return merged
