from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from tools import hermes_gateway, web_search


ROOT = Path(__file__).resolve().parents[1]
MISSIONS_PATH = ROOT / "memory" / "surfer_missions.json"
SEARCH_MODES = ("wikipedia", "internet", "google", "internet_through_tor")
MAX_VISITS = 5
WIKIMEDIA_FAMILY_HOST_MARKERS = (
    "wikipedia.org",
    "wikiquote.org",
    "wikibooks.org",
    "wikiversity.org",
    "wiktionary.org",
    "wikisource.org",
    "wikimedia.org",
    "mediawiki.org",
    "wikidata.org",
)
LOW_VALUE_WIKIMEDIA_HOST_MARKERS = (
    "developer.wikimedia.org",
    "stats.wikimedia.org",
    "upload.wikimedia.org",
    "meta.wikimedia.org",
    "commons.wikimedia.org",
    "donate.wikimedia.org",
    "foundation.wikimedia.org",
    "wikimediafoundation.org",
    "mediawiki.org",
    "wikidata.org",
)
QUERY_STOP_WORDS = {
    "about",
    "after",
    "before",
    "can",
    "could",
    "everything",
    "find",
    "gather",
    "how",
    "into",
    "looks",
    "out",
    "public",
    "search",
    "tell",
    "then",
    "what",
    "when",
    "where",
    "with",
    "you",
}


def start_mission(prompt: str, memory_kind: str = "world_state") -> dict[str, object]:
    missions = _load_missions()
    mission_id = str(int(time.time() * 1000))
    query = hermes_gateway.surf_query_from_prompt(prompt)
    mission = {
        "id": mission_id,
        "created_at": _now(),
        "updated_at": _now(),
        "prompt": prompt.strip(),
        "memory_kind": memory_kind,
        "query": query,
        "goal": _mission_goal(prompt, query),
        "plan": _mission_plan(prompt, query, memory_kind),
        "state": "searching",
        "search_index": 0,
        "candidates": [],
        "visited_urls": [],
        "observations": [],
        "decisions": [],
        "log": [
            "Mission started.",
            f"Derived search query: {query}",
        ],
        "browser_url": hermes_gateway._search_page_url("internet", query),
        "needs_user_action": False,
        "user_action": "",
        "saved_memory": None,
    }
    missions[mission_id] = mission
    _save_missions(missions)
    return continue_mission(mission_id)


def continue_mission(mission_id: str) -> dict[str, object]:
    missions = _load_missions()
    mission = missions.get(str(mission_id))
    if not mission:
        return {"ok": False, "error": "Mission not found.", "id": mission_id}
    if mission.get("state") in {"saved", "waiting_user", "exhausted"}:
        return _public_mission(mission)
    if mission.get("state") == "searching":
        _advance_search(mission)
    elif mission.get("state") == "visiting":
        _visit_next_page(mission)
    else:
        mission["state"] = "searching"
        _advance_search(mission)
    mission["updated_at"] = _now()
    missions[str(mission_id)] = mission
    _save_missions(missions)
    return _public_mission(mission)


def run_mission(mission_id: str, max_steps: int = 4) -> dict[str, object]:
    result: dict[str, object] = {}
    for _ in range(max(1, min(max_steps, 8))):
        result = continue_mission(mission_id)
        mission = result.get("mission", {}) if isinstance(result, dict) else {}
        if mission.get("state") in {"saved", "waiting_user", "exhausted"}:
            return result
    return result or get_mission(mission_id)


def save_mission(mission_id: str) -> dict[str, object]:
    missions = _load_missions()
    mission = missions.get(str(mission_id))
    if not mission:
        return {"ok": False, "error": "Mission not found.", "id": mission_id}
    if mission.get("state") == "saved":
        return _public_mission(mission)
    if not _usable_observation_count(mission):
        return {
            "ok": False,
            "error": "Mission has no usable observations to save yet.",
            "mission": _public_mission(mission)["mission"],
        }
    _save_memory(mission)
    mission["updated_at"] = _now()
    missions[str(mission_id)] = mission
    _save_missions(missions)
    return _public_mission(mission)


def get_mission(mission_id: str) -> dict[str, object]:
    mission = _load_missions().get(str(mission_id))
    if not mission:
        return {"ok": False, "error": "Mission not found.", "id": mission_id}
    return _public_mission(mission)


def _advance_search(mission: dict[str, object]) -> None:
    query = str(mission.get("query", ""))
    index = int(mission.get("search_index", 0))
    candidates = list(mission.get("candidates", []))
    while index < len(SEARCH_MODES) and len(candidates) < MAX_VISITS:
        mode = SEARCH_MODES[index]
        index += 1
        result = web_search.search(query, mode=mode)
        ok = not web_search.is_failed_result(result)
        found = hermes_gateway._candidate_urls_from_search_result(result) if ok else []
        candidates = hermes_gateway._rank_candidate_urls(
            hermes_gateway._dedupe_urls([*candidates, *found]),
            query,
        )
        _record_decision(
            mission,
            "search_route",
            mode,
            f"{mode.replace('_', ' ')} returned {len(found)} candidate URL(s); usable={ok}.",
        )
        mission["log"].append(
            f"Search via {mode.replace('_', ' ')}: {'usable' if ok else 'blocked/empty'}; {len(found)} candidates."
        )
        if candidates:
            break
    mission["search_index"] = index
    mission["candidates"] = candidates[:10]
    if candidates:
        selected, reason = _select_candidate(candidates, query, mission)
        mission["state"] = "visiting"
        mission["browser_url"] = selected
        _record_decision(mission, "source_selection", selected, reason)
        mission["log"].append(f"Browser target selected: {selected} ({reason})")
        return
    if index >= len(SEARCH_MODES):
        mission["state"] = "exhausted"
        mission["log"].append("No usable search route returned extractable candidates.")


def _visit_next_page(mission: dict[str, object]) -> None:
    visited = set(str(url) for url in mission.get("visited_urls", []))
    candidates = [str(url) for url in mission.get("candidates", [])]
    remaining = [url for url in candidates if url not in visited]
    next_url, reason = _select_candidate(remaining, str(mission.get("query", "")), mission, visited=visited)
    if not next_url:
        _finish_or_wait(mission)
        return
    mission["browser_url"] = next_url
    mission.setdefault("visited_urls", []).append(next_url)
    _record_decision(mission, "visit", next_url, reason)
    observation = hermes_gateway.extract_url(next_url)
    ok = not web_search.is_failed_result(observation)
    mission.setdefault("observations", []).append(
        {
            "url": next_url,
            "ok": ok,
            "observation": observation[:5000],
            "summary": _observation_summary(observation),
        }
    )
    mission["log"].append(f"Visited {next_url}: {'extracted' if ok else 'not usable'} ({reason}).")
    if hermes_gateway._private_access_gate(str(mission.get("prompt", ""))):
        mission["state"] = "waiting_user"
        mission["needs_user_action"] = True
        mission["user_action"] = hermes_gateway._private_access_gate(str(mission.get("prompt", "")))
        mission["log"].append(f"Paused for user action: {mission['user_action']}")
        return
    if _usable_observation_count(mission) >= 3 or len(mission.get("visited_urls", [])) >= MAX_VISITS:
        _save_memory(mission)


def _finish_or_wait(mission: dict[str, object]) -> None:
    if hermes_gateway._private_access_gate(str(mission.get("prompt", ""))):
        mission["state"] = "waiting_user"
        mission["needs_user_action"] = True
        mission["user_action"] = hermes_gateway._private_access_gate(str(mission.get("prompt", "")))
        mission["log"].append(f"Paused for user action: {mission['user_action']}")
    elif _usable_observation_count(mission):
        _save_memory(mission)
    else:
        mission["state"] = "exhausted"
        mission["log"].append("No usable pages were extracted; memory was not saved.")


def _save_memory(mission: dict[str, object]) -> None:
    from agent import user_memory

    content = _mission_report(mission)
    memory = user_memory.add_note(
        f"Surfer mission: {str(mission.get('prompt', ''))[:80]}",
        content,
        source="visible-surfer-mission",
        memory_kind=str(mission.get("memory_kind", "world_state")),
    )
    mission["saved_memory"] = memory
    mission["state"] = "saved"
    mission["log"].append(f"Saved memory #{memory.get('id')}.")


def _usable_observation_count(mission: dict[str, object]) -> int:
    return sum(1 for item in mission.get("observations", []) if item.get("ok"))


def _mission_goal(prompt: str, query: str) -> str:
    prompt = prompt.strip()
    if prompt:
        return f"Gather public observations relevant to: {prompt[:240]}"
    return f"Gather public observations relevant to: {query}"


def _mission_plan(prompt: str, query: str, memory_kind: str) -> list[str]:
    plan = [
        f"Derive focused search terms: {query}",
        "Try local search routes in order: Wikipedia, internet, Google, Tor-backed internet.",
        "Prefer source pages likely to contain readable evidence instead of search pages.",
        "Extract observations from several distinct sources before saving.",
    ]
    if memory_kind == "personal" or hermes_gateway._private_access_gate(prompt):
        plan.append("Pause for visible user action before login, private account access, CAPTCHA, or personal export steps.")
    else:
        plan.append("Save only public observations into world-state memory unless the user chooses a different memory kind.")
    return plan


def _record_decision(mission: dict[str, object], kind: str, choice: str, reason: str) -> None:
    mission.setdefault("decisions", []).append(
        {
            "at": _now(),
            "kind": kind,
            "choice": choice,
            "reason": reason,
        }
    )


def _select_candidate(
    candidates: list[str],
    query: str,
    mission: dict[str, object],
    visited: set[str] | None = None,
) -> tuple[str, str]:
    visited = visited or set()
    if not candidates:
        return "", "No unvisited candidate URL remains."
    terms = topical_query_terms(query)
    scored: list[tuple[int, str, str]] = []
    for index, url in enumerate(candidates):
        if url in visited:
            continue
        lowered = url.lower()
        if is_irrelevant_wikimedia_candidate(lowered, terms):
            continue
        score = max(0, 100 - index * 4)
        matches = [term for term in terms if term in lowered]
        score += len(matches) * 12
        if "wikipedia.org" in lowered:
            score += 8
        if any(marker in lowered for marker in LOW_VALUE_WIKIMEDIA_HOST_MARKERS):
            score -= 60
        if any(marker in lowered for marker in ("/search", "google.", "duckduckgo.", "bing.")):
            score -= 25
        reason_bits = [
            f"rank {index + 1}",
            f"{len(matches)} query term match(es)",
        ]
        if "wikipedia.org" in lowered:
            reason_bits.append("public reference source")
        scored.append((score, url, ", ".join(reason_bits)))
    if not scored:
        return "", "No unvisited candidate URL remains."
    scored.sort(key=lambda item: item[0], reverse=True)
    score, url, reason = scored[0]
    return url, f"{reason}; source score {score}"


def topical_query_terms(text: str) -> list[str]:
    return [
        term.lower()
        for term in re_words(text)
        if len(term) > 2 and term.lower() not in QUERY_STOP_WORDS
    ]


def is_irrelevant_wikimedia_candidate(lowered_url: str, terms: list[str]) -> bool:
    if not terms:
        return False
    if not any(marker in lowered_url for marker in WIKIMEDIA_FAMILY_HOST_MARKERS):
        return False
    return not any(term in lowered_url for term in terms)


def re_words(text: str) -> list[str]:
    import re

    return re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]+", text or "")


def _observation_summary(observation: str) -> str:
    if web_search.is_failed_result(observation):
        return observation.splitlines()[0][:240]
    lines = [line.strip() for line in observation.splitlines() if len(line.strip()) > 40]
    return " ".join(lines[:3])[:500] or observation[:500]


def _mission_report(mission: dict[str, object]) -> str:
    parts = [
        "Visible surfer mission:",
        f"Prompt: {mission.get('prompt', '')}",
        f"Query: {mission.get('query', '')}",
        f"Goal: {mission.get('goal', '')}",
        "",
        "Plan:",
        *[f"- {line}" for line in mission.get("plan", [])],
        "",
        "Mission log:",
        *[f"- {line}" for line in mission.get("log", [])],
        "",
        "Decisions:",
        *[
            f"- {item.get('kind')}: {item.get('choice')} — {item.get('reason')}"
            for item in mission.get("decisions", [])
        ],
        "",
        "Extracted observations:",
    ]
    for item in mission.get("observations", []):
        if item.get("ok"):
            parts.append(f"\nSource: {item.get('url')}\n{str(item.get('observation', ''))[:2500]}")
    return "\n".join(parts)


def _public_mission(mission: dict[str, object]) -> dict[str, object]:
    return {
        "ok": mission.get("state") not in {"exhausted"},
        "mission": {
            **mission,
            "output": _mission_report(mission),
            "usable_observation_count": _usable_observation_count(mission),
            "next_action": _next_action(mission),
        },
    }


def _next_action(mission: dict[str, object]) -> str:
    state = str(mission.get("state", ""))
    if state == "searching":
        return "Continue: run the next search route."
    if state == "visiting":
        return "Continue: visit and extract the next candidate page."
    if state == "waiting_user":
        return str(mission.get("user_action", "User action required."))
    if state == "saved":
        saved = mission.get("saved_memory") or {}
        return f"Saved to memory #{saved.get('id')}."
    if state == "exhausted":
        return "No usable observations left to collect."
    return "Continue mission."


def _load_missions() -> dict[str, dict[str, object]]:
    if not MISSIONS_PATH.exists():
        return {}
    try:
        data = json.loads(MISSIONS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _save_missions(missions: dict[str, dict[str, object]]) -> None:
    MISSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    MISSIONS_PATH.write_text(json.dumps(missions, ensure_ascii=False, indent=2), encoding="utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
