from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SECRETS_PATH = ROOT / "memory" / "api_keys.json"

SERVICES = {
    "openai": {"env": "OPENAI_API_KEY", "label": "OpenAI / ChatGPT"},
    "anthropic": {"env": "ANTHROPIC_API_KEY", "label": "Anthropic / Claude"},
    "deepseek": {"env": "DEEPSEEK_API_KEY", "label": "DeepSeek"},
}


def read_store() -> dict[str, object]:
    if not SECRETS_PATH.exists():
        return {}
    try:
        return json.loads(SECRETS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def write_store(store: dict[str, object]) -> None:
    SECRETS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SECRETS_PATH.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        SECRETS_PATH.chmod(0o600)
    except OSError:
        pass


def get_key(service: str) -> str:
    config = SERVICES.get(service)
    if not config:
        return ""
    env_key = str(config["env"])
    from_env = os.environ.get(env_key, "").strip()
    if from_env:
        return from_env
    record = read_store().get(service, {})
    if isinstance(record, dict):
        return str(record.get("api_key", "")).strip()
    return ""


def status() -> dict[str, object]:
    store = read_store()
    services: dict[str, object] = {}
    for service, config in SERVICES.items():
        env_key = str(config["env"])
        from_env = os.environ.get(env_key, "").strip()
        record = store.get(service, {})
        local_key = str(record.get("api_key", "")).strip() if isinstance(record, dict) else ""
        key = from_env or local_key
        services[service] = {
            "label": config["label"],
            "configured": bool(key),
            "source": "environment" if from_env else ("local" if local_key else "missing"),
            "env_key": env_key,
            "last4": key[-4:] if key else "",
            "updated_at": str(record.get("updated_at", "")) if isinstance(record, dict) else "",
        }
    return {"ok": True, "path": str(SECRETS_PATH), "services": services}


def update(payload: dict[str, object]) -> dict[str, object]:
    store = read_store()
    now = datetime.now(timezone.utc).isoformat()
    for service in SERVICES:
        key_field = f"{service}_api_key"
        clear_field = f"clear_{service}"
        if bool(payload.get(clear_field, False)):
            store.pop(service, None)
            continue
        key = str(payload.get(key_field, "") or "").strip()
        if key:
            store[service] = {"api_key": key, "updated_at": now}
    write_store(store)
    return status()
