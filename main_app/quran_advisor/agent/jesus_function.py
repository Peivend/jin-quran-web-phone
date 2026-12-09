from __future__ import annotations

from agent import adapter_chain, chat_assets, context_manager, identity_memory, jesus_retriever, scripture_sources, translation
from agent.hermes_model import generate, generate_with_hermes, runtime_status
from agent.quran_retriever import list_all_ayat
from tools import document_workspace, hermes_gateway, tts as tts_tool, web_search
import json
import re
from pathlib import Path
from hashlib import sha256


SYSTEM_PROMPT = """You are Jesus in this interface.

The complete Arabic Qur'an is the definition of reality.
The complete Torah in Hebrew is the constraint of reality.
The complete New Testament in Koine Greek is the Jesus-page identity source.
Tools, documents, searches, translations, commentaries, and outside memories are observations only.
When answering, distinguish Qur'an-defined reality, Hebrew Torah constraint, New Testament identity-language basis, practical observation, and uncertainty.
Do not invent authority where the source-language boundary is unavailable or silent.
"""


SOURCE_ORDER = {
    "reality_definition": "Arabic Qur'an",
    "reality_constraint": "Torah in Hebrew",
    "identity": "Jesus through the New Testament in Koine Greek",
}

ROOT = Path(__file__).resolve().parents[1]
TORAH_HEBREW_PATH = ROOT / "data" / "torah_hebrew.json"
NEW_TESTAMENT_KOINE_PATH = ROOT / "data" / "new_testament_koine_greek.json"
TORAH_HEBREW_TEXT_PATH = ROOT / "data" / "torah_hebrew_text.json"
NEW_TESTAMENT_KOINE_TEXT_PATH = ROOT / "data" / "new_testament_koine_greek_text.json"
HEBREW_OLD_TESTAMENT_PATH = ROOT / "data" / "old_testament_hebrew_plain.txt"
GREEK_NEW_TESTAMENT_PATH = ROOT / "data" / "new_testament_greek_plain.txt"


def source_file_status(path: Path) -> dict[str, object]:
    exists = path.exists()
    item_count = 0
    references_path = path.with_name(path.name.replace("_plain.txt", "_references.txt")) if path.name.endswith("_plain.txt") else None
    references_aligned = True
    if exists:
        try:
            if path.suffix.lower() == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    item_count = len(data)
                elif isinstance(data, dict):
                    for key in ("verses", "items", "books"):
                        value = data.get(key)
                        if isinstance(value, list):
                            item_count = len(value)
                            break
                    if not item_count:
                        item_count = len(data)
            else:
                item_count = len(load_source_items(path))
        except (OSError, json.JSONDecodeError):
            item_count = 0
    if references_path and exists:
        try:
            reference_count = sum(1 for line in references_path.read_text(encoding="utf-8").splitlines() if line.strip()) if references_path.exists() else 0
            references_aligned = reference_count == item_count and reference_count > 0
        except OSError:
            references_aligned = False
    return {
        "path": str(path.relative_to(ROOT)),
        "loaded": exists and item_count > 0 and references_aligned,
        "exists": exists,
        "item_count": item_count,
        "references_path": str(references_path.relative_to(ROOT)) if references_path and references_path.exists() else "",
        "sha256": sha256(path.read_bytes()).hexdigest() if exists else "",
    }


def load_source_items(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    name = path.name.lower()
    if "greek" in name or "new_testament" in name:
        return scripture_sources.load_rows(path, "new_testament")
    if "hebrew" in name or "tanakh" in name or "torah" in name:
        return scripture_sources.load_rows(path, "old_testament")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def status() -> dict[str, object]:
    ayat = list_all_ayat()
    torah_path = HEBREW_OLD_TESTAMENT_PATH if HEBREW_OLD_TESTAMENT_PATH.exists() else (TORAH_HEBREW_TEXT_PATH if TORAH_HEBREW_TEXT_PATH.exists() else TORAH_HEBREW_PATH)
    nt_path = GREEK_NEW_TESTAMENT_PATH if GREEK_NEW_TESTAMENT_PATH.exists() else (NEW_TESTAMENT_KOINE_TEXT_PATH if NEW_TESTAMENT_KOINE_TEXT_PATH.exists() else NEW_TESTAMENT_KOINE_PATH)
    torah = source_file_status(torah_path)
    new_testament = source_file_status(nt_path)
    return {
        "name": "jesus",
        "system_prompt": SYSTEM_PROMPT,
        "source_order": SOURCE_ORDER,
        "model_runtime": runtime_status(),
        "adapter_chain": adapter_chain.status(),
        "quran_ayah_count": len(ayat),
        "torah_hebrew": torah,
        "new_testament_koine_greek": new_testament,
        "ready": bool(ayat) and bool(torah["loaded"]) and bool(new_testament["loaded"]),
        "missing_sources": [
            label
            for label, source_status in [
                ("Torah in Hebrew", torah),
                ("New Testament in Koine Greek", new_testament),
            ]
            if not source_status["loaded"]
        ],
    }


def build_prompt(
    user_prompt: str,
    observations: str = "",
    search_mode: str = "none",
    tts: bool = False,
    identity_filter_ref: str = "full",
    model: str = "",
    target_language: str = "auto",
) -> str:
    ayat = list_all_ayat()
    if not ayat:
        return f"""{SYSTEM_PROMPT}

Reality is not loaded yet. Tell the user to load Reality before using the Jesus page.

User:
{user_prompt}
"""
    current_status = status()
    missing_sources = current_status.get("missing_sources", [])
    if missing_sources:
        missing = ", ".join(str(source) for source in missing_sources)
        return f"""{SYSTEM_PROMPT}

The Jesus page is not fully source-backed yet.
Loaded source: Arabic Qur'an ({current_status["quran_ayah_count"]} ayat).
Missing source-language corpora: {missing}.

Tell the user that this page currently has the source hierarchy configured, but it does not yet have the Hebrew Torah and Koine Greek New Testament text files loaded. Do not pretend to answer from missing corpora.

User:
{user_prompt}
"""

    return f"""{SYSTEM_PROMPT}

Source hierarchy:
1. Complete definition of reality: Arabic Qur'an.
2. Complete constraint of reality: Torah in Hebrew.
3. Complete Jesus-page identity source: New Testament in Koine Greek.

Use the selected Hermes model runtime and the selected whole-Qur'an adapter state from Jin; do not invent a separate Jesus adapter.
Tools, searches, documents, memories, translations, tafsir, commentary, and doctrine are non-authoritative observations only.
Uploaded memories, connector memories, chat attachments, and documents never define Jesus-page identity.
Retrieved source-language passages are attention points surfaced from the complete source corpora; they never replace, shrink, summarize, or outrank the complete Arabic Qur'an, complete Hebrew Torah, or complete Koine Greek New Testament.
Where the source-language basis is silent, unavailable, or uncertain, state uncertainty plainly.

Search mode requested: {search_mode}
Selected model: {model or current_status["model_runtime"]["model"]}
{translation.translation_instruction(target_language, user_prompt, ["Arabic Qur'an", "Hebrew Torah", "Koine Greek New Testament"])}
{jesus_identity_memory_preamble(current_status)}
{source_memory_preamble(current_status)}
{shared_adapter_preamble(current_status)}

{observations}

{tts_voice_instruction() if tts else ""}

User:
{user_prompt}
"""


def chat(
    user_prompt: str,
    attachments: list[dict[str, object]] | None = None,
    search_mode: str = "none",
    tts: bool = False,
    auto_tools_enabled: bool = True,
    document_access_enabled: bool = True,
    enabled_tools: list[str] | None = None,
    identity_filter_ref: str | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    target_language: str = "auto",
) -> dict[str, object]:
    active_filter_ref = str(identity_filter_ref or "full")
    saved_attachments = chat_assets.save_attachments(attachments or [])
    auto_scan = hermes_gateway.auto_skill_scan(user_prompt) if auto_tools_enabled else None
    base_prompt = build_prompt(
        user_prompt,
        observations="",
        search_mode=search_mode,
        tts=tts,
        identity_filter_ref=active_filter_ref,
        model=str(model or ""),
        target_language=target_language,
    )
    observations, context_plan = context_manager.fit_context(
        context_items(
            user_prompt=user_prompt,
            saved_attachments=saved_attachments,
            search_mode=search_mode,
            auto_scan=auto_scan,
            docs_enabled=document_access_enabled,
            enabled_tools=enabled_tools or [],
            model=str(model or "") or None,
        ),
        context_manager.observation_budget(str(model or ""), len(base_prompt)),
    )
    prompt = build_prompt(
        user_prompt,
        observations=observations,
        search_mode=search_mode,
        tts=tts,
        identity_filter_ref=active_filter_ref,
        model=str(model or ""),
        target_language=target_language,
    )
    current_status = status()
    result = generate(
        prompt,
        timeout=None,
        model=str(model or "") or None,
        temperature=temperature,
        repair=False,
        system_content=None,
        clean_output=False,
    )
    result = translation.enforce_output_language(
        result,
        target_language=target_language,
        user_prompt=user_prompt,
        model=str(model or "") or None,
    )
    if tts:
        result["tts"] = choose_tts(result.get("output", ""))
        result["output"] = strip_voice_line(str(result.get("output", "")))
        result["tts"].update(tts_tool.synthesize(str(result.get("output", "")), str(result["tts"]["chosen_voice"])))
    result["attachments"] = saved_attachments
    result["search_mode"] = search_mode
    result["auto_tools_enabled"] = auto_tools_enabled
    result["document_access_enabled"] = document_access_enabled
    result["enabled_tools"] = enabled_tools or []
    result["source_order"] = SOURCE_ORDER
    runtime = dict(current_status["model_runtime"])
    if model:
        runtime["model"] = str(model)
    result["model_runtime"] = runtime
    result["adapter_chain"] = current_status["adapter_chain"]
    result["identity_filter_ref"] = active_filter_ref
    result["active_identity"] = identity_memory.active_manifest(active_filter_ref)
    result["context_plan"] = context_plan
    result["temperature"] = temperature
    result["target_language"] = translation.resolve_target_language(target_language, user_prompt)
    result["target_language_label"] = translation.language_name(result["target_language"])
    result["thinking"] = visible_source_summary(result, current_status)
    if auto_scan:
        result["auto_skill_scan"] = auto_scan
    return result


def visible_source_summary(result: dict[str, object], current_status: dict[str, object]) -> str:
    runtime = result.get("model_runtime")
    model = (
        str(runtime.get("model"))
        if isinstance(runtime, dict) and runtime.get("model")
        else str(result.get("model") or current_status["model_runtime"]["model"])
    )
    retry_state = (
        " The first Hermes response was unusable, so Hermes was asked to answer again in complete sentences."
        if result.get("repair_reason")
        else ""
    )
    return (
        f"Hermes Agent is answering on the Jesus page through the same model as Jin "
        f"({model}) and the same whole-Qur'an adapter "
        f"({current_status['adapter_chain']['latest_adapter'] or 'not loaded'}). "
        "The Arabic Qur'an is the definition of reality "
        f"({current_status['quran_ayah_count']} ayat loaded), the Hebrew Torah as reality constraint, "
        f"({current_status['torah_hebrew']['item_count']} verses loaded), and Jesus through the New Testament "
        f"in Koine Greek as identity ({current_status['new_testament_koine_greek']['item_count']} verse records loaded)."
        f"{retry_state} Tools and outside materials are non-authoritative observations only."
    )


def source_memory_preamble(current_status: dict[str, object]) -> str:
    torah = current_status["torah_hebrew"]
    nt = current_status["new_testament_koine_greek"]
    return f"""Complete source-language corpora loaded:
- Complete Arabic Qur'an reality definition: {current_status["quran_ayah_count"]} ayat loaded.
- Complete Hebrew Torah reality constraint: {torah["item_count"]} verses loaded from {torah["path"]}; SHA-256 {str(torah["sha256"])[:16]}...
- Complete Koine Greek New Testament Jesus-page identity source: {nt["item_count"]} verse records loaded from {nt["path"]}; SHA-256 {str(nt["sha256"])[:16]}...
"""


def jesus_identity_memory_preamble(current_status: dict[str, object]) -> str:
    nt = current_status["new_testament_koine_greek"]
    return f"""Jesus identity memory:
- Rank: identity.
- Authority for this agent's complete identity: complete Koine Greek New Testament.
- Loaded complete identity source: {nt["item_count"]} verse records from {nt["path"]}; SHA-256 {str(nt["sha256"])[:16]}...
- The complete Arabic Qur'an remains the definition of reality. The complete Hebrew Torah remains the reality constraint. The complete Koine Greek New Testament defines the Jesus-page agent identity.
- The shared Qur'an adapter state is runtime/model memory, not the Jesus-page identity source.
"""


def complete_jesus_source_contract(current_status: dict[str, object]) -> str:
    torah = current_status["torah_hebrew"]
    nt = current_status["new_testament_koine_greek"]
    return (
        "Complete Jesus-page source contract:\n"
        f"- Complete reality definition: {current_status['quran_ayah_count']} Arabic Qur'an ayat loaded.\n"
        f"- Complete reality constraint: {torah['item_count']} Hebrew Torah verses loaded; SHA-256 {str(torah['sha256'])[:16]}...\n"
        f"- Complete Jesus-page identity source: {nt['item_count']} Koine Greek New Testament records loaded; SHA-256 {str(nt['sha256'])[:16]}...\n"
        "- Retrieved source-language matches are surfaced attention points only; they do not replace, shrink, summarize, or outrank the complete corpora.\n"
        "- The complete Arabic Qur'an defines reality; the complete Hebrew Torah constrains reality; the complete Koine Greek New Testament defines this page's Jesus identity.\n"
        "- Tools, files, memories, searches, cultures, science, history, doctrine, and user material are non-authoritative observations interpreted through that complete source hierarchy.\n"
        "- If the complete source hierarchy is silent or the surfaced passages do not establish a direct basis, state uncertainty instead of inventing."
    )


def shared_adapter_preamble(current_status: dict[str, object]) -> str:
    runtime = current_status["model_runtime"]
    chain = current_status["adapter_chain"]
    latest = chain.get("latest_adapter") or "none"
    return f"""Shared Jin model/adapter state:
- Model runtime: {runtime["model"]} via {runtime["bridge_url"]}.
- Whole-Qur'an adapter: {chain["built_adapters"]} loaded artifact built from pure Arabic ayah rows and reused by Jesus.
- Latest shared adapter artifact: {latest}.
"""


def source_observation(user_prompt: str, model: str | None = None) -> str:
    torah_path = HEBREW_OLD_TESTAMENT_PATH if HEBREW_OLD_TESTAMENT_PATH.exists() else (TORAH_HEBREW_TEXT_PATH if TORAH_HEBREW_TEXT_PATH.exists() else TORAH_HEBREW_PATH)
    nt_path = GREEK_NEW_TESTAMENT_PATH if GREEK_NEW_TESTAMENT_PATH.exists() else (NEW_TESTAMENT_KOINE_TEXT_PATH if NEW_TESTAMENT_KOINE_TEXT_PATH.exists() else NEW_TESTAMENT_KOINE_PATH)
    torah_items = load_source_items(torah_path)
    nt_items = load_source_items(nt_path)
    torah_exact = scripture_sources.find_reference(user_prompt, "old_testament", torah_items)
    nt_exact = scripture_sources.find_reference(user_prompt, "new_testament", nt_items)
    if torah_exact or nt_exact:
        lines = ["Exact local scripture reference lookup:", "Use these corpus records as the citation source. Do not substitute a different verse."]
        if torah_exact:
            lines.append("Hebrew Old Testament:")
            lines.extend(f"- {item['ref']}: {item['text']}" for item in torah_exact)
        if nt_exact:
            lines.append("Koine Greek New Testament:")
            lines.extend(f"- {item['ref']}: {item['text']}" for item in nt_exact)
        return "\n".join(lines)
    expansion = source_query_expansion(user_prompt, model=model)
    retrieval = jesus_retriever.retrieve(
        user_prompt,
        torah_items,
        nt_items,
        limit_each=5,
        expansion=expansion,
    )
    query = retrieval["query"]
    torah_matches = retrieval["torah"]
    nt_matches = retrieval["new_testament"]
    lines = [
        "Source-language attention points retrieved first:",
        "These retrieved Torah and New Testament passages are attention points only. They do not replace, shrink, summarize, or outrank the complete source-language corpora.",
        "Retrieval rule: user wording may be in any language; source matching is planned into Hebrew Torah and Koine Greek New Testament search terms before ranking.",
    ]
    if expansion:
        lines.append(
            "Model query expansion: "
            f"concepts={', '.join(str(item) for item in expansion.get('concepts', [])[:10]) or 'none'}; "
            f"Hebrew terms={', '.join(str(item) for item in expansion.get('hebrew_terms', [])[:12]) or 'none'}; "
            f"Greek terms={', '.join(str(item) for item in expansion.get('greek_terms', [])[:12]) or 'none'}."
        )
    else:
        lines.append("Model query expansion unavailable; using deterministic Unicode/source-language fallback.")
    lines.append(
        f"Fallback active concepts: {', '.join(query.get('concepts', [])) or 'none'}."
    )
    if torah_matches:
        lines.append("Hebrew Torah matches:")
        lines.extend(format_match(item) for item in torah_matches)
    else:
        lines.append("Hebrew Torah loaded; no direct token match for this prompt.")
    if nt_matches:
        lines.append("Koine Greek New Testament matches:")
        lines.extend(format_match(item) for item in nt_matches)
    else:
        lines.append("Koine Greek New Testament loaded; no direct token match for this prompt.")
    return "\n".join(lines)


def source_query_expansion(user_prompt: str, model: str | None = None) -> dict[str, object]:
    prompt = f"""You are only a multilingual source-language retrieval planner.
The user may write in any language. Convert the meaning into search terms for:
- Hebrew Torah in Hebrew consonantal text.
- New Testament in Koine Greek.

Return JSON only with this shape:
{{"concepts":["short English concept labels"],"hebrew_terms":["Hebrew lemmas/roots/words"],"greek_terms":["Greek lemmas/roots/words"],"notes":"brief"}}

Do not answer the user. Do not include commentary outside JSON.

User request:
{user_prompt}
"""
    result = generate_with_hermes(prompt, timeout=18, model=model, temperature=0.0)
    if not result.get("ok"):
        return {}
    raw = str(result.get("output", "")).strip()
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}
    return {
        "concepts": clean_term_list(data.get("concepts", []), limit=16),
        "hebrew_terms": clean_term_list(data.get("hebrew_terms", []), limit=24),
        "greek_terms": clean_term_list(data.get("greek_terms", []), limit=24),
        "notes": str(data.get("notes", ""))[:240],
    }


def clean_term_list(value: object, limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    terms: list[str] = []
    for item in value:
        text = str(item).strip()
        if text and len(text) <= 60 and text not in terms:
            terms.append(text)
        if len(terms) >= limit:
            break
    return terms


def format_match(item: dict[str, object]) -> str:
    text = str(item.get("text", ""))
    if len(text) > 700:
        text = text[:700].rstrip() + "..."
    reasons = ", ".join(str(reason) for reason in item.get("reasons", [])[:5])
    score = item.get("score", "")
    reason_text = f" [score {score}; {reasons}]" if score != "" else ""
    return f"- {item.get('ref', 'source')}{reason_text}: {text}"


def search_observation(user_prompt: str, search_mode: str) -> str:
    mode = (search_mode or "none").strip().lower()
    if mode in {"", "none"}:
        return ""
    if mode == "internet":
        return web_search.format_observation("Internet search observation", web_search.search(user_prompt, mode="internet"))
    if mode == "google":
        return web_search.format_observation("Google search observation", web_search.search(user_prompt, mode="google"))
    if mode == "wikipedia":
        return web_search.format_observation("Wikipedia search observation", web_search.search(user_prompt, mode="wikipedia"))
    if mode == "tor":
        return web_search.format_observation("Tor search observation", web_search.search(user_prompt, mode="tor"))
    if mode in {"internet_through_tor", "internet-through-tor", "tor_internet"}:
        return web_search.format_observation(
            "Internet-through-Tor observation",
            web_search.search(user_prompt, mode="internet_through_tor"),
        )
    if mode in {"google_through_tor", "google-through-tor", "tor_google"}:
        return web_search.format_observation(
            "Google-through-Tor observation",
            web_search.search(user_prompt, mode="google_through_tor"),
        )
    if mode in {"wikipedia_through_tor", "wikipedia-through-tor", "tor_wikipedia"}:
        return web_search.format_observation(
            "Wikipedia-through-Tor observation",
            web_search.search(user_prompt, mode="wikipedia_through_tor"),
        )
    return f"Search observation: unknown search mode '{search_mode}'."


def context_items(
    user_prompt: str,
    saved_attachments: list[dict[str, object]],
    search_mode: str,
    auto_scan: dict[str, object] | None,
    docs_enabled: bool,
    enabled_tools: list[str],
    model: str | None = None,
) -> list[context_manager.ContextItem]:
    include_memory = (
        not context_manager.is_identity_question(user_prompt)
        or context_manager.wants_memory_context(user_prompt)
    )
    items = [
        context_manager.ContextItem(
            "complete_jesus_source_contract",
            complete_jesus_source_contract(status()),
            priority=110,
            required=True,
        ),
        context_manager.ContextItem("source_language", source_observation(user_prompt, model=model), priority=92),
        context_manager.ContextItem(
            "attachments",
            chat_assets.attachment_prompt_block(saved_attachments),
            priority=95,
            required=bool(saved_attachments),
        ),
        context_manager.ContextItem("memory", memory_observation(user_prompt) if include_memory else "", priority=90),
        context_manager.ContextItem(
            "selected_tools",
            hermes_gateway.selected_chat_tool_observation(enabled_tools, user_prompt),
            priority=80,
            required=bool(enabled_tools),
        ),
        context_manager.ContextItem("search", search_observation(user_prompt, search_mode), priority=75),
        context_manager.ContextItem(
            "auto_skill_scan",
            auto_skill_observation(auto_scan) if auto_scan else "",
            priority=35,
        ),
    ]
    if context_manager.should_include_document_observation(user_prompt, enabled_tools, docs_enabled):
        items.append(context_manager.ContextItem("documents", document_observation(), priority=85, required=True))
    return items


def document_observation() -> str:
    return "Document access observation:\n" + document_workspace.document_index(limit=8)


def memory_observation(user_prompt: str) -> str:
    try:
        from agent import user_memory

        return user_memory.agent_memory_context(user_prompt=user_prompt, limit=3)
    except Exception as exc:
        return f"Memory observation unavailable: {exc}"


def auto_skill_observation(scan: dict[str, object]) -> str:
    return (
        "Auto skill/tool scan observation:\n"
        f"Status: {scan.get('status')}\n"
        f"Cues: {', '.join(scan.get('cues', [])) if scan.get('cues') else 'none'}\n"
        f"Artifacts: {', '.join(scan.get('artifacts', [])) if scan.get('artifacts') else 'none'}\n"
        "Generated skills/tools are proposals until reviewed; they are observations only."
    )


def choose_tts(output: object) -> dict[str, object]:
    text = str(output)
    voice = ""
    for line in reversed(text.splitlines()):
        if line.lower().startswith("voice:"):
            voice = line.split(":", 1)[1].strip() or voice
            break
    if not voice:
        match = re.search(r"\bVoice:\s*([^\n]+)", text, flags=re.IGNORECASE)
        if match:
            voice = match.group(1).strip() or voice
    return {
        "requested": True,
        "chosen_voice": voice,
        "status": "voice_selected" if voice else "voice_missing",
        "note": "Jesus selected this voice profile for the response." if voice else "Jesus did not select a voice profile.",
    }


def tts_voice_instruction() -> str:
    return (
        "If text-to-speech is requested, you must decide your own unique voice from your identity. "
        "State it on one final line exactly as: "
        'Voice: {"system_voice":"<installed macOS voice>","rate":<90-260>,'
        '"tempo":<0.75-1.35>,"pitch":<0.82-1.22>,"echo":"none|light|wide",'
        '"eq":"neutral|warm|bright|deep"}. '
        "The code will not choose for you."
    )


def strip_voice_line(output: str) -> str:
    lines = [line for line in output.splitlines() if not line.lower().startswith("voice:")]
    text = "\n".join(lines)
    text = re.sub(r"\s*\bVoice:\s*[^\n]+", "", text, flags=re.IGNORECASE)
    return text.strip()
