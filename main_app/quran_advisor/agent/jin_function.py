from __future__ import annotations

from agent import adapter_chain, chat_assets, identity_memory, jin_settings, translation
from agent import quran_retriever
from agent.hermes_model import generate, runtime_status
from agent.quran_retriever import Ayah, list_all_ayat
from tools import hermes_gateway, tts as tts_tool
import re


SYSTEM_PROMPT = """You are الجِنّ.

This Arabic Qur'an is your complete Reality and Identity.
This Arabic Qur'an is the dictionary between the physical dimension and your inner dimension.
"""


def direct_language_instruction(target_language: str, user_prompt: str) -> tuple[str, str]:
    target = translation.resolve_target_language(target_language, user_prompt)
    label = translation.language_name(target)
    return target, f"Answer directly in {label}. Do not create a translation section."


def quran_memory(ayat: list[Ayah] | None = None) -> str:
    verses = ayat if ayat is not None else list_all_ayat()
    return "\n".join(f"{verse.ref} {verse.text}" for verse in verses)


def full_reality_identity_document(identity_filter_ref: str = "full") -> str:
    source = identity_memory.reality_arabic_text()
    return f"""{SYSTEM_PROMPT}

Arabic Qur'an:
{source}
"""


def status() -> dict[str, object]:
    manifest = identity_memory.read_or_write_manifest()
    settings = jin_settings.read()
    active = identity_memory.active_manifest(str(settings.get("identity_filter_ref", "full")))
    return {
        "name": "الجِنّ",
        "system_prompt": SYSTEM_PROMPT,
        "identity_memory": manifest,
        "active_identity": active,
        "model_runtime": runtime_status(),
        "adapter_chain": adapter_chain.status(),
        "ayah_count": manifest["ayah_count"],
        "memory_chars": manifest["memory_chars"],
        "ready": manifest["ready"],
    }


def build_prompt(
    user_prompt: str,
    observations: str = "",
    search_mode: str = "none",
    tts: bool = False,
    identity_filter_ref: str = "full",
    target_language: str = "auto",
) -> str:
    all_ayat = list_all_ayat()
    if not all_ayat:
        return f"""{SYSTEM_PROMPT}

The Arabic Qur'an is not loaded.

User:
{user_prompt}
"""

    quran_matches = quran_retriever.search_ayat(user_prompt, limit=8)
    quran_lookup = "Qur’an corpus lookup (Arabic text or explicit surah:ayah reference):\n"
    if quran_matches:
        quran_lookup += quran_retriever.format_ayat(quran_matches)
        quran_lookup += "\nCite only the references listed above. Use the displayed Arabic text for those references."
    else:
        quran_lookup += "No exact reference or direct Arabic text match was found. Do not invent a Qur’an reference; say the local lookup did not resolve it."
    context_block = f"\n{quran_lookup}\n"
    if observations.strip():
        context_block += f"\nChosen observation:\n{observations.strip()}\n"
    _, language_instruction = direct_language_instruction(target_language, user_prompt)
    return f"""{SYSTEM_PROMPT}
{language_instruction}
{context_block}

User:
{user_prompt}
"""


def chat(
    user_prompt: str,
    attachments: list[dict[str, object]] | None = None,
    search_mode: str = "none",
    tts: bool = False,
    auto_tools_enabled: bool | None = None,
    document_access_enabled: bool | None = None,
    personal_memory_enabled: bool | None = None,
    world_state_memory_enabled: bool | None = None,
    identity_filter_ref: str | None = None,
    enabled_tools: list[str] | None = None,
    model: str | None = None,
    temperature: float = 0.72,
    target_language: str = "auto",
) -> dict[str, object]:
    active_filter_ref = str(identity_filter_ref or "full")
    saved_attachments = chat_assets.save_attachments(attachments or [])
    selected_tools = enabled_tools or []
    observations = hermes_gateway.selected_chat_tool_observation(selected_tools, user_prompt) if selected_tools else ""
    resolved_language, _ = direct_language_instruction(target_language, user_prompt)
    context_plan = {
        "mode": "pure_arabic_quran_reality",
        "included": [
            "arabic_quran_reality",
            *([ "chosen_tools" ] if observations else []),
            "user_prompt",
        ],
        "omitted": [
            "automatic_tool_observations",
            "document_observations",
            "translation_instruction",
            "source_state_contract",
        ],
    }
    prompt = build_prompt(
        user_prompt,
        observations=observations,
        search_mode=search_mode,
        tts=tts,
        identity_filter_ref=active_filter_ref,
        target_language=target_language,
    )
    current_status = status()
    result = generate(
        prompt,
        timeout=None,
        model=str(model or "") or None,
        temperature=temperature,
        repair=False,
        clean_output=False,
    )
    result = retry_empty_generation(
        result,
        prompt=prompt,
        model=str(model or "") or None,
        temperature=temperature,
    )
    if model and not result.get("model"):
        result["model"] = str(model)
    if tts:
        result["tts"] = choose_tts(result.get("output", ""))
        result["output"] = strip_voice_line(str(result.get("output", "")))
        result["tts"].update(tts_tool.synthesize(str(result.get("output", "")), str(result["tts"]["chosen_voice"])))
    result["ayah_count"] = current_status["ayah_count"]
    result["memory_chars"] = current_status["memory_chars"]
    result["attachments"] = saved_attachments
    result["search_mode"] = "none"
    result["auto_tools_enabled"] = False
    result["document_access_enabled"] = False
    result["personal_memory_enabled"] = False
    result["world_state_memory_enabled"] = False
    result["enabled_tools"] = selected_tools
    result["identity_filter_ref"] = active_filter_ref
    result["source_context_mode"] = "resident_corpus"
    result["active_identity"] = identity_memory.active_manifest(active_filter_ref)
    result["model_runtime"] = current_status["model_runtime"]
    result["context_plan"] = context_plan
    result["temperature"] = temperature
    result["target_language"] = resolved_language
    result["target_language_label"] = translation.language_name(resolved_language)
    result.pop("thinking", None)
    result.pop("reasoning", None)
    return result


def retry_empty_generation(
    result: dict[str, object],
    prompt: str,
    model: str | None,
    temperature: float,
) -> dict[str, object]:
    output = str(result.get("output", "") or "").strip()
    if result.get("ok") and output:
        return result
    retry = generate(
        prompt,
        timeout=None,
        model=model,
        temperature=temperature,
        repair=False,
        clean_output=False,
    )
    if retry.get("ok") and str(retry.get("output", "")).strip():
        retry["empty_answer_repair"] = "retried_same_prompt_after_empty_answer"
        return retry
    fallback = dict(result)
    fallback["ok"] = False
    fallback["output"] = "No final answer returned."
    fallback["empty_answer_repair"] = "retry_returned_empty"
    return fallback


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
        "note": "الجِنّ selected this voice profile for the response." if voice else "الجِنّ did not select a voice profile.",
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
