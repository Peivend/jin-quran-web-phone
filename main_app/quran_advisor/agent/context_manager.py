from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ContextItem:
    name: str
    text: str
    priority: int = 50
    required: bool = False


def char_budget_for_model(model: str | None = None) -> int:
    normalized = (model or "").lower()
    if re.search(r"(^|[^a-z0-9])0[._-]?5b([^a-z0-9]|$)|0\.5|500m", normalized):
        return 3600
    if re.search(r"(^|[^a-z0-9])1[._-]?5b([^a-z0-9]|$)|1\.5b", normalized):
        return 4600
    if re.search(r"\b3b\b", normalized):
        return 5600
    return 7600


def observation_budget(model: str | None, base_prompt_chars: int, minimum: int = 2400) -> int:
    return max(minimum, char_budget_for_model(model) - base_prompt_chars)


def fit_context(items: list[ContextItem], budget_chars: int) -> tuple[str, dict[str, object]]:
    chosen: list[ContextItem] = []
    omitted: list[str] = []
    remaining = max(0, budget_chars)
    for item in sorted(items, key=lambda candidate: (not candidate.required, -candidate.priority)):
        text = item.text.strip()
        if not text:
            continue
        cost = len(text) + (2 if chosen else 0)
        if cost <= remaining:
            chosen.append(item)
            remaining -= cost
            continue
        if item.required or remaining >= 180:
            clipped = _clip_text(text, remaining - (2 if chosen else 0))
            if clipped:
                chosen.append(ContextItem(item.name, clipped, item.priority, item.required))
                remaining = 0
            else:
                omitted.append(item.name)
        else:
            omitted.append(item.name)
    text = "\n\n".join(item.text.strip() for item in chosen if item.text.strip())
    return text, {
        "budget_chars": budget_chars,
        "used_chars": len(text),
        "remaining_chars": remaining,
        "included": [item.name for item in chosen],
        "omitted": omitted,
    }


def should_include_document_observation(
    user_prompt: str,
    enabled_tools: list[str] | None,
    document_access_enabled: bool,
) -> bool:
    if not document_access_enabled:
        return False
    if "document_workspace" in (enabled_tools or []):
        return True
    prompt = user_prompt.lower()
    return bool(
        re.search(
            r"\b(file|files|document|documents|pdf|upload|uploaded|uploads|book|books|read|open|parse|chapter|chapters)\b",
            prompt,
        )
    )


def is_identity_question(user_prompt: str) -> bool:
    prompt = " ".join(user_prompt.lower().split())
    patterns = [
        r"\bwho\s+are\s+you\b",
        r"\bwhat\s+are\s+you\b",
        r"\bwho\s+am\s+i\s+speaking\s+to\b",
        r"\bdefine\s+your\s+identity\b",
        r"\byour\s+identity\b",
    ]
    return any(re.search(pattern, prompt) for pattern in patterns)


def wants_memory_context(user_prompt: str) -> bool:
    prompt = user_prompt.lower()
    return bool(re.search(r"\b(memory|memories|remember|uploaded memory|my pdf|my book|allahs bud)\b", prompt))


def _clip_text(text: str, max_chars: int) -> str:
    if max_chars < 80:
        return ""
    if len(text) <= max_chars:
        return text
    end = max_chars - len("\n[context clipped]")
    boundary = max(text.rfind("\n\n", 0, end), text.rfind("\n", 0, end), text.rfind(". ", 0, end))
    if boundary > max_chars // 2:
        end = boundary
    return text[:end].rstrip() + "\n[context clipped]"
