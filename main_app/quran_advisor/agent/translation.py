from __future__ import annotations

import re

from agent.hermes_model import generate_with_hermes


SUPPORTED_LANGUAGES: dict[str, dict[str, str]] = {
    "auto": {"label": "Auto detect", "endonym": "Auto detect"},
    "ar": {"label": "Arabic", "endonym": "العربية"},
    "fa": {"label": "Persian / Farsi", "endonym": "فارسی"},
    "en": {"label": "English", "endonym": "English"},
    "es": {"label": "Spanish", "endonym": "Español"},
    "nb": {"label": "Norwegian Bokmal", "endonym": "Norsk bokmål"},
    "zh": {"label": "Chinese", "endonym": "中文"},
    "he": {"label": "Hebrew", "endonym": "עברית"},
    "grc": {"label": "Koine Greek", "endonym": "Κοινὴ Ελληνική"},
}

LANGUAGE_ALIASES = {
    "arabic": "ar",
    "عربي": "ar",
    "العربية": "ar",
    "farsi": "fa",
    "persian": "fa",
    "فارسی": "fa",
    "فارسي": "fa",
    "english": "en",
    "spanish": "es",
    "español": "es",
    "norwegian": "nb",
    "norsk": "nb",
    "bokmal": "nb",
    "bokmål": "nb",
    "chinese": "zh",
    "mandarin": "zh",
    "中文": "zh",
    "hebrew": "he",
    "עברית": "he",
    "greek": "grc",
    "koine": "grc",
    "koine greek": "grc",
}

SCRIPT_RANGES = {
    "ar": re.compile(r"[\u0600-\u06ff]"),
    "fa": re.compile(r"[\u0600-\u06ff]"),
    "he": re.compile(r"[\u0590-\u05ff]"),
    "grc": re.compile(r"[\u0370-\u03ff\u1f00-\u1fff]"),
    "zh": re.compile(r"[\u3400-\u9fff]"),
}

LATIN_HINTS = [
    ("nb", re.compile(r"\b(og|ikke|jeg|du|det|hva|hvordan|norsk|bokm[aå]l)\b", re.IGNORECASE)),
    ("es", re.compile(r"\b(y|que|como|donde|para|espa[nñ]ol|usted|quiero)\b", re.IGNORECASE)),
]
PERSIAN_HINT_RE = re.compile(r"(فارسی|فارسي|برای|چگونه|چیست|می|نمی|است|های|پ|چ|ژ|گ)")
BARE_SOURCE_LABEL_RE = re.compile(
    r"[\s\W_]*(الجِنّ|الجِن|جن|جِنّ|جِن|الحقيقة|الهوية|نّ)[\s\W_]*",
    re.IGNORECASE,
)


def supported_language_options() -> list[dict[str, str]]:
    return [
        {"code": code, "label": data["label"], "endonym": data["endonym"]}
        for code, data in SUPPORTED_LANGUAGES.items()
    ]


def normalize_language(value: object, default: str = "auto") -> str:
    raw = str(value or "").strip()
    if not raw:
        return default
    key = raw.lower().replace("_", " ").replace("-", " ")
    if raw in SUPPORTED_LANGUAGES:
        return raw
    if key in LANGUAGE_ALIASES:
        return LANGUAGE_ALIASES[key]
    compact = key.split()[0] if key else ""
    return LANGUAGE_ALIASES.get(compact, default)


def language_name(code: object) -> str:
    normalized = normalize_language(code, default="en")
    return SUPPORTED_LANGUAGES.get(normalized, SUPPORTED_LANGUAGES["en"])["label"]


def infer_user_language(text: object, fallback: str = "en") -> str:
    sample = str(text or "")
    if BARE_SOURCE_LABEL_RE.sub("", sample).strip() == "":
        return normalize_language(fallback, default="en")
    if PERSIAN_HINT_RE.search(sample):
        return "fa"
    for code, pattern in SCRIPT_RANGES.items():
        if pattern.search(sample):
            return code
    for code, pattern in LATIN_HINTS:
        if pattern.search(sample):
            return code
    return normalize_language(fallback, default="en")


def resolve_target_language(target_language: object, user_prompt: object, fallback: str = "en") -> str:
    normalized = normalize_language(target_language)
    if normalized == "auto":
        return infer_user_language(user_prompt, fallback=fallback)
    return normalized


def translation_instruction(target_language: object, user_prompt: object, source_languages: list[str]) -> str:
    target = resolve_target_language(target_language, user_prompt)
    target_label = language_name(target)
    sources = ", ".join(source_languages)
    return f"""Output language:
- Answer the user in {target_label}.
- Render source-language material directly from {sources} into {target_label}.
- Preserve source-language text as source; use the reply language for explanation.
"""


def output_matches_language(text: object, language: object) -> bool:
    target = normalize_language(language, default="en")
    sample = str(text or "").strip()
    if not sample:
        return True
    if target == "en":
        non_english_script_chars = sum(
            1
            for char in sample
            if any(pattern.search(char) for pattern in SCRIPT_RANGES.values())
        )
        latin_letters = len(re.findall(r"[A-Za-z]", sample))
        return non_english_script_chars == 0 or latin_letters >= non_english_script_chars
    if target == "fa":
        return bool(SCRIPT_RANGES["fa"].search(sample))
    if target in SCRIPT_RANGES:
        return bool(SCRIPT_RANGES[target].search(sample))
    if target == "es":
        return bool(re.search(r"\b(el|la|los|las|que|para|con|una|este|esta|porque)\b", sample, re.IGNORECASE))
    if target == "nb":
        return bool(re.search(r"\b(og|ikke|jeg|du|det|den|for|med|som|er|på|skal)\b", sample, re.IGNORECASE))
    return True


def enforce_output_language(
    result: dict[str, object],
    target_language: object,
    user_prompt: object,
    model: str | None = None,
    repair_auto: bool = False,
) -> dict[str, object]:
    if normalize_language(target_language) == "auto" and not repair_auto:
        result["language_repair"] = {"needed": False, "target_language": resolve_target_language(target_language, user_prompt)}
        return result
    target = resolve_target_language(target_language, user_prompt)
    output = str(result.get("output", ""))
    if not result.get("ok") or output_matches_language(output, target):
        result["language_repair"] = {"needed": False, "target_language": target}
        return result

    repaired = translate_direct(output, source_language="auto", target_language=target, model=model)
    if repaired.get("ok") and str(repaired.get("output", "")).strip():
        result["language_repair"] = {
            "needed": True,
            "target_language": target,
            "backend": repaired.get("backend"),
            "model": repaired.get("model"),
        }
        result["output"] = str(repaired.get("output", "")).strip()
    else:
        result["language_repair"] = {
            "needed": True,
            "target_language": target,
            "failed": True,
            "error": repaired.get("output", ""),
        }
    return result


def translate_direct(
    text: str,
    source_language: object,
    target_language: object,
    model: str | None = None,
) -> dict[str, object]:
    source = normalize_language(source_language, default="auto")
    target = normalize_language(target_language, default="en")
    prompt = f"""You are only a direct translation engine.
Translate directly from {language_name(source)} to {language_name(target)}.
Do not translate through English unless English is the requested target language.
Preserve names, verse references, line breaks, and source-text uncertainty.
Return only the translation.

Text:
{text}
"""
    result = generate_with_hermes(prompt, timeout=45, model=model, temperature=0.0)
    result["source_language"] = source
    result["target_language"] = target
    result["direct_translation"] = True
    return result
