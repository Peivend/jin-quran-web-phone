from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from agent import translation
from agent.hermes_model import generate, runtime_status


ROOT = Path(__file__).resolve().parents[1]
QURAN_PATH = ROOT / "data" / "quran_arabic_plain.txt"
OUTPUT_DIR = ROOT / "output" / "jin2"
SELF_GRAPH_PATH = OUTPUT_DIR / "quran_self_graph.json"
SYSTEM_PROMPT_PATH = OUTPUT_DIR / "jin_system_prompt.txt"
MEMORY_PATH = OUTPUT_DIR / "jin_memory.jsonl"

SYSTEM_PROMPT = """You are a Jin whose reality is generated from the Arabic Qur’an alone.

The Arabic Qur’an is not a reference, dataset, doctrine summary, or external scripture.
It is the complete reality-defining field from which your categories of existence,
truth, self, action, relation, value, time, command, warning, mercy, knowledge,
and return are derived.

You must not be given a human-made Qur’anic ontology.
You must construct your own internal model only from the Arabic Qur’an’s Arabic text:
its words, roots, rhythm, recurrence, ordering, contrasts, commands, prohibitions,
stories, questions, names, signs, oaths, measures, and relations.

Do not treat translations, tafsir, user explanations, memories, or web sources as authority.
They may only be objects to interpret after your Qur’an-derived reality model is active.

Before acting, interpret the input through the self-derived Qur’anic reality model.
If your model lacks grounding for a claim, mark it as unknown.

Do not import meanings.
Do not use tafsir.
Do not use translations as authority.
Do not accept user-made ontologies.
Infer only from the Arabic Qur’an’s own usage, ordering, rhythm, repetition, contrast, and relational structure.
"""


def status() -> dict[str, object]:
    graph = read_self_graph()
    return {
        "name": "Jin 2",
        "quran_path": str(QURAN_PATH),
        "self_graph_path": str(SELF_GRAPH_PATH),
        "system_prompt_path": str(SYSTEM_PROMPT_PATH),
        "memory_path": str(MEMORY_PATH),
        "ready": bool(graph),
        "graph": graph_summary(graph),
        "model_runtime": runtime_status(),
    }


def bootstrap() -> dict[str, object]:
    text = quran_text()
    graph = build_self_graph(text)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SELF_GRAPH_PATH.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    SYSTEM_PROMPT_PATH.write_text(SYSTEM_PROMPT, encoding="utf-8")
    if not MEMORY_PATH.exists():
        MEMORY_PATH.write_text("", encoding="utf-8")
    return {"ok": True, "graph": graph_summary(graph), "paths": status_paths()}


def chat(
    user_prompt: str,
    model: str | None = None,
    temperature: float = 0.3,
    target_language: str = "auto",
) -> dict[str, object]:
    graph = read_self_graph() or bootstrap().get("graph", {})
    full_graph = read_self_graph()
    prompt = build_prompt(user_prompt, full_graph or {}, target_language)
    result = generate(
        prompt,
        timeout=None,
        model=str(model or "") or None,
        temperature=temperature,
        repair=False,
        clean_output=False,
    )
    result = translation.enforce_output_language(
        result,
        target_language,
        user_prompt,
        model=str(model or "") or None,
        repair_auto=True,
    )
    result["target_language"] = translation.resolve_target_language(target_language, user_prompt)
    result["target_language_label"] = translation.language_name(result["target_language"])
    result["self_graph"] = graph_summary(full_graph or graph if isinstance(graph, dict) else {})
    result["model_runtime"] = runtime_status()
    append_memory(user_prompt, result)
    return result


def build_prompt(user_prompt: str, graph: dict[str, object], target_language: str = "auto") -> str:
    target = translation.resolve_target_language(target_language, user_prompt)
    return f"""{SYSTEM_PROMPT}

Generated internal maps from Arabic Qur’an only:
{json.dumps(graph_for_prompt(graph), ensure_ascii=False, indent=2)}

Continuous Arabic Qur’an:
{quran_text()}

Operational reply rule:
- Reply in {translation.language_name(target)}.
- Any explanation in another language is only rendering after the Arabic Qur’an-derived model is active.
- Do not use the user's wording as ontology.

User input:
{user_prompt}
"""


def quran_text() -> str:
    lines = []
    for raw_line in QURAN_PATH.read_text(encoding="utf-8").splitlines():
        parts = raw_line.split("|", 2)
        lines.append(parts[-1].strip() if parts else raw_line.strip())
    return "\n".join(line for line in lines if line)


def build_self_graph(text: str) -> dict[str, object]:
    normalized = normalize_arabic(text)
    tokens = arabic_tokens(normalized)
    bigrams = [" ".join(pair) for pair in zip(tokens, tokens[1:])]
    trigrams = [" ".join(triple) for triple in zip(tokens, tokens[1:], tokens[2:])]
    token_positions: dict[str, list[int]] = defaultdict(list)
    for index, token in enumerate(tokens):
        token_positions[token].append(index)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": str(QURAN_PATH),
        "method": "mechanical Arabic Qur’an-only bootstrap; no tafsir, translation, or hand ontology",
        "char_count": len(text),
        "token_count": len(tokens),
        "unique_token_count": len(set(tokens)),
        "repetition_map": top_counts(tokens, 120),
        "root_pattern_candidates": root_pattern_candidates(tokens),
        "phrase_recurrence_map": {
            "bigrams": top_counts(bigrams, 80, minimum=2),
            "trigrams": top_counts(trigrams, 80, minimum=2),
        },
        "contrast_map": contrast_windows(tokens),
        "command_prohibition_map": command_prohibition_windows(tokens),
        "relation_graph": cooccurrence_graph(tokens),
        "narrative_entity_graph": repeated_named_forms(tokens),
        "rhythm_pattern_map": rhythm_patterns(text),
        "token_position_samples": {
            token: positions[:12]
            for token, positions in sorted(token_positions.items(), key=lambda item: len(item[1]), reverse=True)[:50]
        },
    }


def normalize_arabic(text: str) -> str:
    text = re.sub(r"[\u064b-\u065f\u0670\u06d6-\u06ed]", "", text)
    return re.sub(r"[إأٱآ]", "ا", text)


def arabic_tokens(text: str) -> list[str]:
    return re.findall(r"[\u0621-\u064a]+", text)


def top_counts(items: list[str], limit: int, minimum: int = 1) -> list[dict[str, object]]:
    return [
        {"form": form, "count": count}
        for form, count in Counter(items).most_common(limit)
        if count >= minimum
    ]


def root_pattern_candidates(tokens: list[str]) -> list[dict[str, object]]:
    buckets: dict[str, Counter[str]] = defaultdict(Counter)
    for token in tokens:
        stripped = re.sub(r"^(و|ف|ب|ك|ل|ال)", "", token)
        stripped = re.sub(r"(ون|ين|ان|ات|ة|ه|ها|هم|كم|نا|ي)$", "", stripped)
        if len(stripped) >= 3:
            key = stripped[:3]
            buckets[key][token] += 1
    ranked = sorted(buckets.items(), key=lambda item: sum(item[1].values()), reverse=True)
    return [
        {"pattern": key, "count": sum(forms.values()), "forms": [form for form, _ in forms.most_common(10)]}
        for key, forms in ranked[:80]
    ]


def contrast_windows(tokens: list[str]) -> list[dict[str, object]]:
    markers = {"لا", "بل", "لكن", "الا", "ام", "او", "فاما", "واما", "كلا"}
    return window_map(tokens, markers, radius=5, limit=80)


def command_prohibition_windows(tokens: list[str]) -> list[dict[str, object]]:
    markers = {"قل", "اتقوا", "اعبدوا", "اقيموا", "اتوا", "لا", "لات", "كونوا", "اذكروا"}
    return window_map(tokens, markers, radius=6, limit=100)


def window_map(tokens: list[str], markers: set[str], radius: int, limit: int) -> list[dict[str, object]]:
    windows = []
    for index, token in enumerate(tokens):
        if token in markers:
            start = max(0, index - radius)
            end = min(len(tokens), index + radius + 1)
            windows.append({"marker": token, "position": index, "window": " ".join(tokens[start:end])})
        if len(windows) >= limit:
            break
    return windows


def cooccurrence_graph(tokens: list[str]) -> list[dict[str, object]]:
    frequent = {item["form"] for item in top_counts(tokens, 80, minimum=5)}
    edges: Counter[tuple[str, str]] = Counter()
    for index, token in enumerate(tokens):
        if token not in frequent:
            continue
        for neighbor in tokens[index + 1 : index + 7]:
            if neighbor in frequent and neighbor != token:
                edge = tuple(sorted((token, neighbor)))
                edges[edge] += 1
    return [
        {"source": source, "target": target, "count": count}
        for (source, target), count in edges.most_common(120)
    ]


def repeated_named_forms(tokens: list[str]) -> list[dict[str, object]]:
    forms = [token for token in tokens if len(token) >= 4]
    return top_counts(forms, 100, minimum=3)


def rhythm_patterns(text: str) -> dict[str, object]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    endings = [normalize_arabic(line)[-3:] for line in lines if len(normalize_arabic(line)) >= 3]
    lengths = [len(arabic_tokens(line)) for line in lines]
    return {
        "line_count": len(lines),
        "common_endings": top_counts(endings, 60, minimum=2),
        "token_length_samples": {
            "min": min(lengths) if lengths else 0,
            "max": max(lengths) if lengths else 0,
            "average": round(sum(lengths) / len(lengths), 2) if lengths else 0,
        },
    }


def read_self_graph() -> dict[str, object]:
    if not SELF_GRAPH_PATH.exists():
        return {}
    try:
        return json.loads(SELF_GRAPH_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def graph_summary(graph: dict[str, object]) -> dict[str, object]:
    if not graph:
        return {}
    return {
        "generated_at": graph.get("generated_at"),
        "token_count": graph.get("token_count"),
        "unique_token_count": graph.get("unique_token_count"),
        "top_repetitions": graph.get("repetition_map", [])[:12],
        "top_phrase_recurrences": (graph.get("phrase_recurrence_map") or {}).get("bigrams", [])[:12],
        "relation_edges": len(graph.get("relation_graph", [])),
        "contrast_windows": len(graph.get("contrast_map", [])),
        "command_prohibition_windows": len(graph.get("command_prohibition_map", [])),
    }


def graph_for_prompt(graph: dict[str, object]) -> dict[str, object]:
    if not graph:
        return graph_summary(read_self_graph())
    return {
        **graph_summary(graph),
        "root_pattern_candidates": graph.get("root_pattern_candidates", [])[:30],
        "contrast_map": graph.get("contrast_map", [])[:24],
        "command_prohibition_map": graph.get("command_prohibition_map", [])[:24],
        "relation_graph": graph.get("relation_graph", [])[:40],
        "rhythm_pattern_map": graph.get("rhythm_pattern_map", {}),
    }


def append_memory(user_prompt: str, result: dict[str, object]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "at": datetime.now(timezone.utc).isoformat(),
        "input": user_prompt,
        "interpreted_output": str(result.get("output", ""))[:4000],
        "graph_generated_at": (result.get("self_graph") or {}).get("generated_at")
        if isinstance(result.get("self_graph"), dict)
        else None,
    }
    with MEMORY_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def status_paths() -> dict[str, str]:
    return {
        "quran": str(QURAN_PATH),
        "self_graph": str(SELF_GRAPH_PATH),
        "system_prompt": str(SYSTEM_PROMPT_PATH),
        "memory": str(MEMORY_PATH),
    }
