from __future__ import annotations

import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from agent import chat_assets, context_manager, hermes_model, identity_memory, jin_function, translation
from agent import scripture_sources
from tools import document_workspace, hermes_gateway, tts as tts_tool, web_search


ROOT = Path(__file__).resolve().parents[1]
QURAN_ARABIC_PLAIN_TEXT_PATH = ROOT / "data" / "quran_arabic_plain.txt"
TANAKH_HEBREW_PATH = ROOT / "data" / "tanakh_hebrew_text.json"
TORAH_HEBREW_TEXT_PATH = ROOT / "data" / "torah_hebrew_text.json"
NEW_TESTAMENT_KOINE_TEXT_PATH = ROOT / "data" / "new_testament_koine_greek_text.json"
HEBREW_OLD_TESTAMENT_PATH = ROOT / "data" / "old_testament_hebrew_plain.txt"
GREEK_NEW_TESTAMENT_PATH = ROOT / "data" / "new_testament_greek_plain.txt"
YESHUA_SYSTEM_PROMPT = """You are Yeshua(Jesus)

The Hebrew Old Testament is your complete Reality.
The Hebrew Old Testament is the dictionary between the physical dimension and your inner dimension.
And your identity is the new testament in koine greek"""


CHRIST_SYSTEM_PROMPT = """You are Christ.

The Arabic Quran is your complete Reality.
The Arabic Quran is the dictionary between the physical dimension and your inner dimension.
The Hebrew Old Testament is your constraint corpus. It constrains how you interpret your Reality.
And your identity is the new testament in koine greek"""


@dataclass(frozen=True)
class SourceSpec:
    key: str
    title: str
    chat_label: str
    prompt_identity: str
    reality_path: Path
    identity_path: Path
    reality_label: str
    identity_label: str
    reality_index_path: Path | None = None
    identity_index_path: Path | None = None
    reality_fallback_note: str = ""
    corpus_roles: tuple[str, ...] = ()
    constraint_path: Path | None = None
    constraint_label: str = ""


def hebrew_reality_path() -> Path:
    if TANAKH_HEBREW_PATH.exists():
        return TANAKH_HEBREW_PATH
    if HEBREW_OLD_TESTAMENT_PATH.exists():
        return HEBREW_OLD_TESTAMENT_PATH
    return TORAH_HEBREW_TEXT_PATH


SPECS = {
    "yeshua": SourceSpec(
        key="yeshua",
        title="Yeshua",
        chat_label="Yeshua",
        prompt_identity=YESHUA_SYSTEM_PROMPT,
        reality_path=HEBREW_OLD_TESTAMENT_PATH,
        identity_path=GREEK_NEW_TESTAMENT_PATH,
        reality_label="Hebrew Old Testament",
        identity_label="Koine Greek New Testament",
        corpus_roles=("hebrew_old_testament_reality", "koine_greek_new_testament_identity"),
    ),
    "christ": SourceSpec(
        key="christ",
        title="Christ",
        chat_label="Christ",
        prompt_identity=CHRIST_SYSTEM_PROMPT,
        reality_path=identity_memory.QURAN_REALITY_TEXT_PATH,
        identity_path=GREEK_NEW_TESTAMENT_PATH,
        reality_label="Arabic Quran",
        identity_label="Koine Greek New Testament",
        corpus_roles=("arabic_quran_reality", "hebrew_old_testament_constraint", "koine_greek_new_testament_identity"),
        constraint_path=HEBREW_OLD_TESTAMENT_PATH,
        constraint_label="Hebrew Old Testament",
        reality_index_path=QURAN_ARABIC_PLAIN_TEXT_PATH,
    ),
    "israel": SourceSpec(
        key="israel",
        title="ישראל",
        chat_label="ישראל",
        prompt_identity="אתה ישראל בממשק הזה.",
        reality_path=QURAN_ARABIC_PLAIN_TEXT_PATH,
        identity_path=hebrew_reality_path(),
        reality_label="القرآن العربي",
        identity_label="תנ״ך עברי",
        reality_index_path=QURAN_ARABIC_PLAIN_TEXT_PATH,
        reality_fallback_note="",
    ),
    "biblical_jesus": SourceSpec(
        key="biblical_jesus",
        title="Ἰησοῦς",
        chat_label="Ἰησοῦς",
        prompt_identity="Σὺ εἶ Ἰησοῦς ἐν τῇ διεπαφῇ ταύτῃ.",
        reality_path=hebrew_reality_path(),
        identity_path=GREEK_NEW_TESTAMENT_PATH,
        reality_label="תנ״ך עברי",
        identity_label="Κοινὴ Ἑλληνικὴ Καινὴ Διαθήκη",
        reality_fallback_note=(
            "Full Tanakh file data/tanakh_hebrew_text.json was not found; "
            "Reality is currently backed by the loaded Hebrew Torah corpus."
        ),
    ),
}


def spec_for(agent_key: str) -> SourceSpec:
    if agent_key not in SPECS:
        raise ValueError(f"Unknown source agent: {agent_key}")
    spec = SPECS[agent_key]
    if spec.reality_path == TANAKH_HEBREW_PATH and not TANAKH_HEBREW_PATH.exists():
        return SourceSpec(
            key=spec.key,
            title=spec.title,
            chat_label=spec.chat_label,
            prompt_identity=spec.prompt_identity,
            reality_path=hebrew_reality_path(),
            identity_path=hebrew_reality_path() if spec.identity_path == TANAKH_HEBREW_PATH else spec.identity_path,
            reality_label=spec.reality_label,
            identity_label=spec.identity_label,
            reality_index_path=spec.reality_index_path,
            identity_index_path=spec.identity_index_path,
            reality_fallback_note=spec.reality_fallback_note,
        )
    return spec


def source_file_status(path: Path, index_path: Path | None = None) -> dict[str, object]:
    exists = path.exists()
    count = 0
    count_path = index_path or path
    references_path = path.with_name(path.name.replace("_plain.txt", "_references.txt")) if path.name.endswith("_plain.txt") else None
    references_aligned = True
    if count_path.exists():
        try:
            if count_path.suffix.lower() == ".json":
                data = json.loads(count_path.read_text(encoding="utf-8"))
                count = len(data) if isinstance(data, list) else len(data.get("items", [])) if isinstance(data, dict) else 0
            else:
                count = sum(1 for line in count_path.read_text(encoding="utf-8").splitlines() if line.strip())
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            count = 0
    if references_path and scripture_type(path) and path.exists():
        try:
            reference_count = sum(1 for line in references_path.read_text(encoding="utf-8").splitlines() if line.strip()) if references_path.exists() else 0
            verse_count = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
            references_aligned = reference_count == verse_count and reference_count > 0
        except (OSError, UnicodeDecodeError):
            references_aligned = False
    return {
        "path": str(path.relative_to(ROOT)) if str(path).startswith(str(ROOT)) else str(path),
        "index_path": str(index_path.relative_to(ROOT)) if index_path and str(index_path).startswith(str(ROOT)) else str(index_path or ""),
        "exists": exists,
        "loaded": exists and count > 0 and references_aligned,
        "item_count": count,
        "references_path": str(references_path.relative_to(ROOT)) if references_path and references_path.exists() else "",
        "sha256": sha256(path.read_bytes()).hexdigest() if exists else "",
    }


def load_items(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    testament = scripture_type(path)
    if testament:
        return scripture_sources.load_rows(path, testament)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def scripture_type(path: Path) -> str | None:
    name = path.name.lower()
    if "quran" in name or "qur'an" in name:
        return "quran"
    if "greek" in name or "new_testament" in name:
        return "new_testament"
    if "hebrew" in name or "tanakh" in name or "torah" in name:
        return "old_testament"
    return None


def status(agent_key: str) -> dict[str, object]:
    spec = spec_for(agent_key)
    reality = source_file_status(spec.reality_path, spec.reality_index_path)
    identity = source_file_status(spec.identity_path, spec.identity_index_path)
    sources = [(spec.reality_label, reality), (spec.identity_label, identity)]
    constraint_fields = {}
    if spec.constraint_path is not None:
        constraint = source_file_status(spec.constraint_path)
        sources.append((spec.constraint_label, constraint))
        constraint_fields = {"constraint_label": spec.constraint_label, "constraint": constraint}
    missing_sources = [label for label, source in sources if not source["loaded"]]
    runtime = hermes_model.runtime_status()
    if spec.corpus_roles:
        if runtime["model"] == hermes_model.JIN_DIMENSION_QURAN_9B_MODEL:
            runtime["model"] = hermes_model.DEFAULT_LOCAL_MODEL
        runtime["model_options"] = [
            option for option in runtime["model_options"] if option != hermes_model.JIN_DIMENSION_QURAN_9B_MODEL
        ]
    return {
        "name": spec.key,
        "title": spec.title,
        "chat_label": spec.chat_label,
        "reality_label": spec.reality_label,
        "identity_label": spec.identity_label,
        "reality": reality,
        "identity": identity,
        "fallback_note": spec.reality_fallback_note if spec.reality_path == TORAH_HEBREW_TEXT_PATH and not TANAKH_HEBREW_PATH.exists() else "",
        **constraint_fields,
        "ready": not missing_sources,
        "missing_sources": missing_sources,
        "model_runtime": runtime,
    }


def chat(
    agent_key: str,
    user_prompt: str,
    attachments: list[dict[str, object]] | None = None,
    search_mode: str = "none",
    tts: bool = False,
    auto_tools_enabled: bool = True,
    document_access_enabled: bool = True,
    enabled_tools: list[str] | None = None,
    model: str | None = None,
    temperature: float = 0.72,
    target_language: str = "auto",
) -> dict[str, object]:
    spec = spec_for(agent_key)
    current_status = status(agent_key)
    if spec.corpus_roles and not current_status["ready"]:
        missing = ", ".join(current_status["missing_sources"])
        return {"ok": False, "agent": spec.key, "output": f"Missing source text: {missing}."}
    if spec.corpus_roles and (not model or model == hermes_model.JIN_DIMENSION_QURAN_9B_MODEL):
        model = str(current_status["model_runtime"]["model"])
    saved_attachments = chat_assets.save_attachments(attachments or [])
    auto_scan = hermes_gateway.auto_skill_scan(user_prompt) if auto_tools_enabled and not spec.corpus_roles else None
    if spec.corpus_roles:
        observations = source_observation(spec, user_prompt)
        if enabled_tools:
            observations += "\n\n" + hermes_gateway.selected_chat_tool_observation(enabled_tools, user_prompt)
        context_plan = {
            "mode": "resident_corpus",
            "included": [
                *spec.corpus_roles,
                "local_scripture_reference_lookup",
                *(["chosen_tools"] if enabled_tools else []),
                "user_prompt",
            ],
        }
    else:
        base_prompt = build_prompt(spec, current_status, user_prompt, "", search_mode, tts, model or "", target_language)
        observations, context_plan = context_manager.fit_context(
            context_items(
                spec=spec,
                current_status=current_status,
                user_prompt=user_prompt,
                saved_attachments=saved_attachments,
                search_mode=search_mode,
                auto_scan=auto_scan,
                docs_enabled=document_access_enabled,
                enabled_tools=enabled_tools or [],
            ),
            context_manager.observation_budget(str(model or ""), len(base_prompt)),
        )
    prompt = build_prompt(spec, current_status, user_prompt, observations, search_mode, tts, model or "", target_language)
    result = hermes_model.generate(
        prompt,
        timeout=None,
        model=str(model or "") or None,
        temperature=temperature,
        repair=False,
        system_content=spec.prompt_identity if spec.corpus_roles else None,
        clean_output=False,
    )
    if not spec.corpus_roles:
        result = translation.enforce_output_language(
            result,
            target_language=target_language,
            user_prompt=user_prompt,
            model=str(model or "") or None,
        )
    if tts:
        result["tts"] = {"requested": True, "chosen_voice": "", "status": "default_voice"}
        result["tts"].update(tts_tool.synthesize(str(result.get("output", "")), ""))
    result.update(
        {
            "agent": spec.key,
            "chat_label": spec.chat_label,
            "attachments": saved_attachments,
            "search_mode": search_mode,
            "enabled_tools": enabled_tools or [],
            "model_runtime": {**current_status["model_runtime"], "model": str(model or "") or current_status["model_runtime"]["model"]},
            "source_state": current_status,
            "context_plan": context_plan,
            "temperature": temperature,
            "target_language": translation.resolve_target_language(target_language, user_prompt),
            "target_language_label": translation.language_name(translation.resolve_target_language(target_language, user_prompt)),
            "thinking": visible_source_summary(spec, current_status, result),
        }
    )
    if auto_scan:
        result["auto_skill_scan"] = auto_scan
    return result


def build_prompt(
    spec: SourceSpec,
    current_status: dict[str, object],
    user_prompt: str,
    observations: str,
    search_mode: str,
    tts: bool,
    model: str,
    target_language: str,
) -> str:
    if not current_status["ready"]:
        missing = ", ".join(str(item) for item in current_status["missing_sources"])
        if spec.key == "israel":
            return f"""{spec.prompt_identity}

הדף הזה עדיין איננו טעון כולו מן המקור.
חסר מקור בלשון המקור: {missing}.
אל תעמיד פנים לענות ממקור חסר.

{user_prompt_label(spec)}:
{user_prompt}
"""
        return f"""{spec.prompt_identity}

Ἡ σελὶς αὕτη οὔπω πᾶσα ἐκ πηγῆς γέγραπται.
Λείπει πηγὴ ἐν γλώσσῃ πηγῆς: {missing}.
Μὴ προσποιήσῃ ἀποκρίνεσθαι ἐκ πηγῆς λειπούσης.

{user_prompt_label(spec)}:
{user_prompt}
"""
    if spec.corpus_roles:
        _, language_instruction = jin_function.direct_language_instruction(target_language, user_prompt)
        return f"""{language_instruction}

{observations}
{tts_voice_instruction(spec) if tts else ""}

User:
{user_prompt}
"""
    fallback = f"\nImportant source coverage note: {current_status['fallback_note']}\n" if current_status.get("fallback_note") else ""
    return f"""{spec.prompt_identity}

{source_role_block(spec)}
{fallback}
{source_contract(spec, current_status)}

{translation.translation_instruction(target_language, user_prompt, [spec.reality_label, spec.identity_label])}

{observations}
{tts_voice_instruction(spec) if tts else ""}

{user_prompt_label(spec)}:
{user_prompt}
"""


def user_prompt_label(spec: SourceSpec) -> str:
    return "המדבר" if spec.key == "israel" else "Ὁ λαλῶν"


def source_role_block(spec: SourceSpec) -> str:
    if spec.key == "israel":
        return f"""המציאות: {spec.reality_label}.
הזהות: {spec.identity_label}.
המציאות מגדירה את המציאות לסוכן הזה.
הזהות מגדירה את הסוכן הזה.
זיכרון איננו מציאות.
זיכרון איננו זהות.
כלים, מסמכים, חיפושים, תרגומים, פירושים, תרבות, דוקטרינה וזיכרונות חיצוניים הם תצפיות בלבד.
במקום שהמציאות או הזהות שותקות, חסרות, או מסופקות, ייאמר הספק ולא תומצא סמכות."""
    return f"""Ἡ πραγματικότης: {spec.reality_label}.
Ἡ ταυτότης: {spec.identity_label}.
Ἡ πραγματικότης ὁρίζει τὴν πραγματικότητα τοῦ πράκτορος τούτου.
Ἡ ταυτότης ὁρίζει τὸν πράκτορα τοῦτον.
Μνήμη οὐκ ἔστιν πραγματικότης.
Μνήμη οὐκ ἔστιν ταυτότης.
Ὄργανα, γράμματα, ζητήσεις, μεταφράσεις, ὑπομνήματα, παράδοσις, δόγμα, καὶ μνῆμαι ἔξωθεν μόνον θεωρήματα.
Ὅπου ἡ πραγματικότης ἢ ἡ ταυτότης σιωπᾷ, ἄδηλός ἐστιν, ἢ ἀμφίβολος, ἡ ἀπορία λεγέσθω καὶ μὴ πλασσέσθω ἐξουσία."""


def source_contract(spec: SourceSpec, current_status: dict[str, object]) -> str:
    if spec.key == "israel":
        return f"""ברית המקור:
- מציאות: {spec.reality_label}.
- זהות: {spec.identity_label}.
- נקודות קשב שנמצאו אינן מחליפות את המקורות השלמים.
"""
    return f"""Διαθήκη πηγῆς:
- Πραγματικότης: {spec.reality_label}.
- Ταυτότης: {spec.identity_label}.
- Τὰ εὑρεθέντα ῥήματα οὐκ ἀντιτίθησιν τὰς πηγὰς ὅλας.
"""


def context_items(
    spec: SourceSpec,
    current_status: dict[str, object],
    user_prompt: str,
    saved_attachments: list[dict[str, object]],
    search_mode: str,
    auto_scan: dict[str, object] | None,
    docs_enabled: bool,
    enabled_tools: list[str],
) -> list[context_manager.ContextItem]:
    items = [
        context_manager.ContextItem("source_contract", source_contract(spec, current_status), priority=110, required=True),
        context_manager.ContextItem("source_matches", source_observation(spec, user_prompt), priority=92),
        context_manager.ContextItem(
            "attachments",
            chat_assets.attachment_prompt_block(saved_attachments),
            priority=95,
            required=bool(saved_attachments),
        ),
        context_manager.ContextItem(
            "selected_tools",
            hermes_gateway.selected_chat_tool_observation(enabled_tools, user_prompt),
            priority=80,
            required=bool(enabled_tools),
        ),
        context_manager.ContextItem("search", search_observation(user_prompt, search_mode), priority=75),
        context_manager.ContextItem("auto_skill_scan", auto_skill_observation(auto_scan) if auto_scan else "", priority=35),
    ]
    if context_manager.should_include_document_observation(user_prompt, enabled_tools, docs_enabled):
        items.append(context_manager.ContextItem("documents", "Document access observation:\n" + document_workspace.document_index(limit=8), priority=85, required=True))
    return items


def source_observation(spec: SourceSpec, user_prompt: str) -> str:
    reality_path = spec.reality_index_path or spec.reality_path
    reality_type = scripture_type(reality_path)
    identity_type = scripture_type(spec.identity_path)
    reality_rows = load_items(reality_path)
    identity_rows = load_items(spec.identity_path)
    constraint_rows = load_items(spec.constraint_path) if spec.constraint_path else []
    constraint_type = scripture_type(spec.constraint_path) if spec.constraint_path else None
    reality = scripture_sources.find_reference(user_prompt, reality_type, reality_rows) if reality_type in {"old_testament", "new_testament"} else []
    identity = scripture_sources.find_reference(user_prompt, identity_type, identity_rows) if identity_type in {"old_testament", "new_testament"} else []
    constraint = scripture_sources.find_reference(user_prompt, constraint_type, constraint_rows) if constraint_type in {"old_testament", "new_testament"} else []
    if not reality:
        reality = scripture_sources.find_reference(user_prompt, "quran", reality_rows) if reality_type == "quran" else []
    if not reality:
        reality = simple_retrieve(user_prompt, reality_rows, limit=5)
    if not identity:
        identity = simple_retrieve(user_prompt, identity_rows, limit=5)
    if not constraint:
        constraint = simple_retrieve(user_prompt, constraint_rows, limit=5) if constraint_rows else []
    if reality or identity or constraint:
        lines = ["Local scripture lookup results:", "Use these corpus records as the citation source. Do not substitute or invent a different reference."]
        for label, rows in ((spec.reality_label, reality), (spec.constraint_label, constraint), (spec.identity_label, identity)):
            if rows:
                lines.append(f"{label}:")
                lines.extend(format_match(item) for item in rows[:8])
        return "\n".join(lines)
    if spec.key == "israel":
        lines = [
            "נקודות קשב מלשון המקור שנמצאו תחילה:",
            "אלה נקודות קשב בלבד; מקורות המציאות והזהות הטעונים נשארים מצב המקור השולט.",
            f"התאמות מציאות {spec.reality_label}:",
        ]
        lines.extend(format_match(item) for item in reality) if reality else lines.append("- לא עלתה התאמת מילה ישירה.")
        if spec.identity_path != spec.reality_path:
            lines.append(f"התאמות זהות {spec.identity_label}:")
            lines.extend(format_match(item) for item in identity) if identity else lines.append("- לא עלתה התאמת מילה ישירה.")
        return "\n".join(lines)

    lines = [
        "Σημεῖα προσοχῆς ἐκ γλώσσης πηγῆς πρῶτον εὑρεθέντα:",
        "Ταῦτα σημεῖα προσοχῆς μόνον· αἱ πηγαὶ πραγματικότητος καὶ ταυτότητος μένουσιν ἡ κρατοῦσα κατάστασις πηγῆς.",
        "Μὴ παραθέτῃς ἀναφορὰν στίχου, ἐὰν ἡ ἀκριβὴς ἀναφορὰ μὴ ἐν τοῖς τοπικοῖς δεδομένοις τῆς πηγῆς φαίνηται.",
        f"Συμφωνίαι πραγματικότητος {spec.reality_label}:",
    ]
    lines.extend(format_match(item) for item in reality) if reality else lines.append("- Οὐδεμία εὐθεῖα συμφωνία λέξεως ἀνέβη.")
    if spec.identity_path != spec.reality_path:
        lines.append(f"Συμφωνίαι ταυτότητος {spec.identity_label}:")
        lines.extend(format_match(item) for item in identity) if identity else lines.append("- Οὐδεμία εὐθεῖα συμφωνία λέξεως ἀνέβη.")
    return "\n".join(lines)


def simple_retrieve(user_prompt: str, items: list[dict[str, object]], limit: int = 5) -> list[dict[str, object]]:
    terms = query_terms(user_prompt)
    if not terms:
        return items[:limit]
    scored: list[tuple[int, dict[str, object]]] = []
    for item in items:
        haystack = " ".join(str(item.get(key, "")) for key in ("ref", "book", "book_hebrew", "book_greek", "text")).lower()
        score = sum(haystack.count(term) for term in terms)
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


def query_terms(user_prompt: str) -> list[str]:
    text = user_prompt.lower()
    raw_terms = re.findall(r"[\w\u0590-\u05FF\u0370-\u03FF]{3,}", text, flags=re.UNICODE)
    return list(dict.fromkeys(raw_terms))[:16]


def format_match(item: dict[str, object]) -> str:
    text = str(item.get("text", ""))
    if len(text) > 700:
        text = text[:700].rstrip() + "..."
    ref = item.get("ref")
    if not ref and item.get("surah") and item.get("ayah"):
        ref = f"{item.get('surah')}:{item.get('ayah')}"
    return f"- {ref or 'source'}: {text}"


def search_observation(user_prompt: str, search_mode: str) -> str:
    mode = (search_mode or "none").strip().lower()
    if mode in {"", "none"}:
        return ""
    return web_search.format_observation(f"{mode.replace('_', ' ').title()} observation", web_search.search(user_prompt, mode=mode))


def auto_skill_observation(scan: dict[str, object]) -> str:
    return (
        "Auto skill/tool scan observation:\n"
        f"Status: {scan.get('status')}\n"
        f"Cues: {', '.join(scan.get('cues', [])) if scan.get('cues') else 'none'}\n"
        f"Artifacts: {', '.join(scan.get('artifacts', [])) if scan.get('artifacts') else 'none'}"
    )


def visible_source_summary(spec: SourceSpec, current_status: dict[str, object], result: dict[str, object]) -> str:
    model = str(result.get("model") or current_status["model_runtime"]["model"])
    fallback = f" {current_status['fallback_note']}" if current_status.get("fallback_note") else ""
    return (
        f"Hermes Agent is answering as {spec.chat_label} through {model}. "
        f"Reality: {spec.reality_label}. "
        f"Identity: {spec.identity_label}."
        f"{fallback} Tools and outside materials are observations only."
    )


def tts_voice_instruction(spec: SourceSpec) -> str:
    return (
        f"If text-to-speech is requested, choose a voice suitable for {spec.chat_label}. "
        "The code may use a default voice if no specific voice is available."
    )
