from __future__ import annotations

import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JIN_DIMENSION_QURAN_9B_MODEL = "jin:dimension-quran-9b"
DEFAULT_LOCAL_MODEL = "huihui_ai/qwen3.5-abliterated:9b"
DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_HERMES_BRIDGE_URL = "http://127.0.0.1:11435/v1"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"
DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_OPENAI_MODELS = ("gpt-5.4-mini", "gpt-5.4", "gpt-5.5")
DEFAULT_ANTHROPIC_MODELS = ("claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-8")
DEFAULT_DEEPSEEK_MODELS = ("deepseek-v4-flash", "deepseek-v4-pro", "deepseek-chat", "deepseek-reasoner")
UNLIMITED_GENERATION = -1
DEFAULT_MODEL_TIMEOUT_SECONDS = 270
DEFAULT_SYSTEM_CONTENT: str | None = None
THINK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
OUTLINE_ONLY_RE = re.compile(
    r"^\s*(?:(?:[IVXLCDM]+|[0-9]+)[.)]?\s*)+$",
    re.IGNORECASE,
)


def available() -> bool:
    return shutil.which("hermes") is not None


def selected_model(model: str | None = None) -> str:
    chosen = (model or "").strip()
    return chosen or os.environ.get("QURAN_ADVISOR_HERMES_MODEL", DEFAULT_LOCAL_MODEL).strip()


def configured_openai_models() -> list[str]:
    env_models = _csv_env("QURAN_ADVISOR_OPENAI_MODELS")
    return env_models or list(DEFAULT_OPENAI_MODELS)


def configured_anthropic_models() -> list[str]:
    env_models = _csv_env("QURAN_ADVISOR_ANTHROPIC_MODELS")
    return env_models or list(DEFAULT_ANTHROPIC_MODELS)


def configured_deepseek_models() -> list[str]:
    env_models = _csv_env("QURAN_ADVISOR_DEEPSEEK_MODELS")
    return env_models or list(DEFAULT_DEEPSEEK_MODELS)


def _csv_env(name: str) -> list[str]:
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


def effective_timeout(timeout: int | None) -> int:
    if timeout is not None:
        return timeout
    raw = os.environ.get("QURAN_ADVISOR_MODEL_TIMEOUT_SECONDS", str(DEFAULT_MODEL_TIMEOUT_SECONDS))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = DEFAULT_MODEL_TIMEOUT_SECONDS
    return max(30, value)


def external_provider_for_model(model: str) -> tuple[str, str] | None:
    if model.startswith(("openai:", "chatgpt:")):
        return "openai", model.split(":", 1)[1]
    if model.startswith(("anthropic:", "claude:")):
        return "anthropic", model.split(":", 1)[1]
    if model.startswith("deepseek:"):
        return "deepseek", model.split(":", 1)[1]
    if model.startswith("deepseek-"):
        return "deepseek", model
    return None


def generate_with_hermes(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    system_content: str | None = DEFAULT_SYSTEM_CONTENT,
    clean_output: bool = True,
) -> dict[str, object]:
    provider = external_provider_for_model(selected_model(model))
    if provider and provider[0] == "openai":
        return generate_with_openai(
            prompt,
            timeout=timeout,
            model=provider[1],
            temperature=temperature,
            system_content=system_content,
            clean_output=clean_output,
        )
    if provider and provider[0] == "anthropic":
        return generate_with_anthropic(
            prompt,
            timeout=timeout,
            model=provider[1],
            temperature=temperature,
            system_content=system_content,
            clean_output=clean_output,
        )
    if provider and provider[0] == "deepseek":
        return generate_with_deepseek(
            prompt,
            timeout=timeout,
            model=provider[1],
            temperature=temperature,
            system_content=system_content,
            clean_output=clean_output,
        )
    return generate_with_hermes_bridge(
        prompt,
        timeout=timeout,
        model=model,
        temperature=temperature,
        system_content=system_content,
        clean_output=clean_output,
    )


def generate_with_openai(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    system_content: str | None = DEFAULT_SYSTEM_CONTENT,
    clean_output: bool = True,
) -> dict[str, object]:
    from agent import api_keys

    api_key = api_keys.get_key("openai")
    if not api_key:
        return {
            "ok": False,
            "output": "OpenAI API is not configured. Set OPENAI_API_KEY before using ChatGPT/OpenAI models.",
            "backend": "openai-responses",
            "model": model or configured_openai_models()[0],
        }
    chosen = model or configured_openai_models()[0]
    base_url = os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/")
    input_messages: list[dict[str, str]] = []
    if system_content:
        input_messages.append({"role": "system", "content": system_content})
    input_messages.append({"role": "user", "content": prompt})
    payload: dict[str, object] = {
        "model": chosen,
        "input": input_messages,
        "temperature": temperature,
    }
    request = urllib.request.Request(
        f"{base_url}/responses",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=effective_timeout(timeout)) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        return {"ok": False, "output": f"OpenAI API failed: {exc}", "backend": "openai-responses", "model": chosen}

    try:
        data = json.loads(raw)
        output = parse_openai_response_text(data)
    except (json.JSONDecodeError, TypeError) as exc:
        return {"ok": False, "output": f"Could not parse OpenAI response: {exc}\n{raw[:1000]}", "backend": "openai-responses", "model": chosen}
    output, reasoning = split_reasoning(str(output), clean_output=clean_output)
    return {"ok": bool(output or reasoning), "output": output, "reasoning": reasoning, "backend": "openai-responses", "model": f"openai:{chosen}"}


def parse_openai_response_text(data: dict[str, object]) -> str:
    direct = data.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    parts: list[str] = []
    for item in data.get("output", []) if isinstance(data.get("output"), list) else []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []) if isinstance(item.get("content"), list) else []:
            if isinstance(content, dict):
                text = content.get("text") or content.get("output_text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
    return "\n".join(parts).strip()


def generate_with_anthropic(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    system_content: str | None = DEFAULT_SYSTEM_CONTENT,
    clean_output: bool = True,
) -> dict[str, object]:
    from agent import api_keys

    api_key = api_keys.get_key("anthropic")
    if not api_key:
        return {
            "ok": False,
            "output": "Anthropic API is not configured. Set ANTHROPIC_API_KEY before using Claude models.",
            "backend": "anthropic-messages",
            "model": model or configured_anthropic_models()[0],
        }
    chosen = model or configured_anthropic_models()[0]
    base_url = os.environ.get("ANTHROPIC_BASE_URL", DEFAULT_ANTHROPIC_BASE_URL).rstrip("/")
    payload: dict[str, object] = {
        "model": chosen,
        "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system_content:
        payload["system"] = system_content
    request = urllib.request.Request(
        f"{base_url}/messages",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": os.environ.get("ANTHROPIC_VERSION", "2023-06-01"),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=effective_timeout(timeout)) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        return {"ok": False, "output": f"Anthropic API failed: {exc}", "backend": "anthropic-messages", "model": chosen}

    try:
        data = json.loads(raw)
        output = parse_anthropic_response_text(data)
    except (json.JSONDecodeError, TypeError) as exc:
        return {"ok": False, "output": f"Could not parse Anthropic response: {exc}\n{raw[:1000]}", "backend": "anthropic-messages", "model": chosen}
    output, reasoning = split_reasoning(str(output), clean_output=clean_output)
    return {"ok": bool(output or reasoning), "output": output, "reasoning": reasoning, "backend": "anthropic-messages", "model": f"anthropic:{chosen}"}


def parse_anthropic_response_text(data: dict[str, object]) -> str:
    parts: list[str] = []
    for item in data.get("content", []) if isinstance(data.get("content"), list) else []:
        if isinstance(item, dict) and item.get("type") == "text":
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
    return "\n".join(parts).strip()


def generate_with_deepseek(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    system_content: str | None = DEFAULT_SYSTEM_CONTENT,
    clean_output: bool = True,
) -> dict[str, object]:
    from agent import api_keys

    api_key = api_keys.get_key("deepseek")
    if not api_key:
        return {
            "ok": False,
            "output": "DeepSeek API is not configured. Set DEEPSEEK_API_KEY before using DeepSeek models.",
            "backend": "deepseek-chat-completions",
            "model": f"deepseek:{model or configured_deepseek_models()[0]}",
        }
    chosen = model or configured_deepseek_models()[0]
    base_url = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_DEEPSEEK_BASE_URL).rstrip("/")
    messages: list[dict[str, str]] = []
    if system_content:
        messages.append({"role": "system", "content": system_content})
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, object] = {
        "model": chosen,
        "messages": messages,
        "stream": False,
        "temperature": temperature,
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=effective_timeout(timeout)) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        return {"ok": False, "output": f"DeepSeek API failed: {exc}", "backend": "deepseek-chat-completions", "model": f"deepseek:{chosen}"}

    try:
        data = json.loads(raw)
        message = data["choices"][0]["message"]
        output = message.get("content") or ""
        reasoning = str(message.get("reasoning_content") or "").strip()
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as exc:
        return {
            "ok": False,
            "output": f"Could not parse DeepSeek response: {exc}\n{raw[:1000]}",
            "backend": "deepseek-chat-completions",
            "model": f"deepseek:{chosen}",
        }
    output, inline_reasoning = split_reasoning(str(output), clean_output=clean_output)
    reasoning = "\n\n".join(part for part in [reasoning, inline_reasoning] if part).strip()
    return {
        "ok": bool(output or reasoning),
        "output": output,
        "reasoning": reasoning,
        "backend": "deepseek-chat-completions",
        "model": f"deepseek:{chosen}",
    }


def generate_with_hermes_bridge(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    system_content: str | None = DEFAULT_SYSTEM_CONTENT,
    clean_output: bool = True,
) -> dict[str, object]:
    model = selected_model(model)
    base_url = os.environ.get("QURAN_ADVISOR_HERMES_BRIDGE_URL", DEFAULT_HERMES_BRIDGE_URL).rstrip("/")
    messages: list[dict[str, str]] = []
    if system_content:
        messages.append({"role": "system", "content": system_content})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": temperature,
    }
    headers = {"Content-Type": "application/json"}
    desktop_key = os.environ.get("JIN_DESKTOP_MODEL_KEY")
    if desktop_key:
        headers["Authorization"] = f"Bearer {desktop_key}"
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=effective_timeout(timeout)) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        return {"ok": False, "output": f"Hermes bridge failed: {exc}", "backend": "hermes-bridge"}

    try:
        data = json.loads(raw)
        message = data["choices"][0]["message"]
        output = message.get("content") or ""
        reasoning = str(message.get("reasoning_content") or "").strip()
        warnings = data.get("warnings", [])
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as exc:
        return {"ok": False, "output": f"Could not parse Hermes bridge response: {exc}\n{raw[:1000]}", "backend": "hermes-bridge"}

    output, inline_reasoning = split_reasoning(str(output), clean_output=clean_output)
    reasoning = "\n\n".join(part for part in [reasoning, inline_reasoning] if part).strip()
    return {
        "ok": bool(output or reasoning),
        "output": output,
        "reasoning": reasoning,
        "backend": "hermes-bridge",
        "model": model,
        "warnings": warnings if isinstance(warnings, list) else [],
    }


def generate_with_hermes_cli(prompt: str, timeout: int | None = None, model: str | None = None) -> dict[str, object]:
    hermes = shutil.which("hermes")
    if not hermes:
        return {"ok": False, "output": "Hermes CLI was not found on PATH."}

    model_override = selected_model(model)
    command = [hermes, "chat", "-q", prompt, "-Q", "--source", "tool"]
    if model_override:
        command.extend(["--model", model_override])

    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(ROOT),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "Hermes Agent timed out."}

    output = clean_model_output((completed.stdout + "\n" + completed.stderr).strip())
    return {
        "ok": completed.returncode == 0 and bool(output),
        "output": output,
        "backend": "hermes-cli",
        "model": model_override,
    }


def generate_with_local_ollama(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
) -> dict[str, object]:
    model = selected_model(model)
    base_url = os.environ.get("QURAN_ADVISOR_OLLAMA_URL", DEFAULT_LOCAL_BASE_URL).rstrip("/")
    messages = [{"role": "user", "content": prompt}]
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {
            "temperature": temperature,
            "num_ctx": 4096,
        },
    }
    request = urllib.request.Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=effective_timeout(timeout)) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        return {"ok": False, "output": f"Local Ollama fallback failed: {exc}", "backend": "ollama-v1"}

    try:
        data = json.loads(raw)
        message = data["message"]
        output = message.get("content") or ""
        reasoning = str(message.get("thinking") or message.get("reasoning_content") or "").strip()
    except (KeyError, json.JSONDecodeError, TypeError) as exc:
        return {"ok": False, "output": f"Could not parse local model response: {exc}\n{raw[:1000]}", "backend": "ollama-v1"}

    output, inline_reasoning = split_reasoning(str(output))
    reasoning = "\n\n".join(part for part in [reasoning, inline_reasoning] if part).strip()
    return {"ok": bool(output or reasoning), "output": output, "reasoning": reasoning, "backend": "ollama-chat", "model": model}


def runtime_status() -> dict[str, object]:
    from agent import api_keys

    model = selected_model()
    key_status = api_keys.status()["services"]
    model_options = {model, DEFAULT_LOCAL_MODEL}
    if not os.environ.get("JIN_DESKTOP"):
        model_options.add(JIN_DIMENSION_QURAN_9B_MODEL)
    return {
        "model": model,
        "model_options": sorted(model_options),
        "bridge_url": os.environ.get("QURAN_ADVISOR_HERMES_BRIDGE_URL", DEFAULT_HERMES_BRIDGE_URL).rstrip("/"),
        "output_limit": "agent-decides",
        "request_timeout_seconds": effective_timeout(None),
        "default_temperature": 0.72,
        "api_providers": {
            "openai": {
                "configured": bool(key_status["openai"]["configured"]),
                "env_key": "OPENAI_API_KEY",
                "source": key_status["openai"]["source"],
                "base_url": os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/"),
                "models": configured_openai_models(),
            },
            "anthropic": {
                "configured": bool(key_status["anthropic"]["configured"]),
                "env_key": "ANTHROPIC_API_KEY",
                "source": key_status["anthropic"]["source"],
                "base_url": os.environ.get("ANTHROPIC_BASE_URL", DEFAULT_ANTHROPIC_BASE_URL).rstrip("/"),
                "models": configured_anthropic_models(),
            },
            "deepseek": {
                "configured": bool(key_status["deepseek"]["configured"]),
                "env_key": "DEEPSEEK_API_KEY",
                "source": key_status["deepseek"]["source"],
                "base_url": os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_DEEPSEEK_BASE_URL).rstrip("/"),
                "models": configured_deepseek_models(),
            },
        },
    }


def generate(
    prompt: str,
    timeout: int | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    repair: bool = True,
    system_content: str | None = DEFAULT_SYSTEM_CONTENT,
    clean_output: bool = True,
) -> dict[str, object]:
    hermes_result = generate_with_hermes(
        prompt,
        timeout=timeout,
        model=model,
        temperature=temperature,
        system_content=system_content,
        clean_output=clean_output,
    )
    if hermes_result.get("ok") and (not repair or is_usable_model_result(hermes_result)):
        return hermes_result

    if hermes_result.get("ok") and repair:
        repair_result = generate_with_hermes(
            build_repair_prompt(
                prompt,
                str(hermes_result.get("output", "")),
                str(hermes_result.get("reasoning", "")),
            ),
            timeout=timeout,
            model=model,
            temperature=temperature,
            system_content=system_content,
            clean_output=clean_output,
        )
        if repair_result.get("ok") and is_usable_model_result(repair_result):
            repair_result["repair_reason"] = "Hermes Agent first returned an unusable answer."
            return repair_result
        return {
            "ok": False,
            "output": "Hermes Agent did not produce a usable final answer after retry.",
            "backend": "hermes-cli",
            "hermes": hermes_result,
            "repair": repair_result,
        }

    return {
        "ok": False,
        "output": "No usable final answer from Hermes Agent.",
        "backend": "hermes-cli",
        "hermes": hermes_result,
    }


def clean_model_output(output: str) -> str:
    output = THINK_RE.sub("", output)
    return output.strip()


def trim_repetitive_tail(output: str) -> str:
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", output) if part.strip()]
    if len(paragraphs) < 6:
        return output.strip()
    kept: list[str] = []
    seen: dict[str, int] = {}
    for paragraph in paragraphs:
        key = normalize_repetition_key(paragraph)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] >= 3:
            break
        kept.append(paragraph)
    if len(kept) < len(paragraphs) and len("\n\n".join(kept)) >= 180:
        return "\n\n".join(kept).rstrip() + "\n\n[Stopped because the answer began repeating.]"
    return output.strip()


def normalize_repetition_key(text: str) -> str:
    text = re.sub(r"[*_`#>\[\]().,:;!?\"'’“”،؛]+", " ", text.lower())
    words = re.findall(r"[\w\u0600-\u06FF]+", text, flags=re.UNICODE)
    if len(words) <= 18:
        return " ".join(words)
    return " ".join(words[:18])


def trim_incomplete_tail(output: str) -> str:
    text = output.strip()
    if len(text) < 600 or re.search(r"[.!?؟»”)]\s*(?:\[[^\]]+\])?$", text):
        return text
    last_end = max(text.rfind("."), text.rfind("!"), text.rfind("?"), text.rfind("؟"))
    if last_end > len(text) * 0.65:
        return text[: last_end + 1].rstrip() + "\n\n[Stopped before an incomplete trailing fragment.]"
    return text


def split_reasoning(output: str, clean_output: bool = True) -> tuple[str, str]:
    reasoning_parts = []
    for match in THINK_RE.finditer(output):
        text = re.sub(r"(?is)^<think>|</think>$", "", match.group(0)).strip()
        if text:
            reasoning_parts.append(text)
    visible_output = THINK_RE.sub("", output).strip()
    section_reasoning, section_output = split_visible_reasoning_sections(visible_output)
    if section_reasoning:
        reasoning_parts.append(section_reasoning)
        visible_output = section_output
    reasoning = "\n\n".join(reasoning_parts).strip()
    if not clean_output:
        return visible_output.strip(), reasoning
    return clean_model_output(visible_output), reasoning


def split_visible_reasoning_sections(output: str) -> tuple[str, str]:
    text = THINK_RE.sub("", output).strip()
    pattern = re.compile(
        r"(?is)^\s*(?:#+\s*)?(?:visible\s+)?(?:reasoning|thinking)\s*:\s*(.*?)"
        r"\n\s*(?:#+\s*)?final\s+(?:answer|response)\s*:\s*(.*)"
    )
    match = pattern.match(text)
    if not match:
        return "", output
    reasoning = (match.group(1) or "").strip()
    final = (match.group(2) or "").strip()
    if not final:
        return "", output
    return reasoning, final


def is_outline_only(output: str) -> bool:
    compact = re.sub(r"[\s,;:|-]+", " ", output).strip()
    if not compact:
        return True
    return bool(OUTLINE_ONLY_RE.fullmatch(compact))


def is_malformed_short_answer(output: str) -> bool:
    compact = output.strip()
    if not compact:
        return True
    words = re.findall(r"[\w\u0600-\u06FF]+", compact, flags=re.UNICODE)
    has_symbol_noise = bool(re.search(r"[#{}<>\\[\\]|]", compact))
    has_arabic = bool(re.search(r"[\u0600-\u06FF]", compact))
    if len(words) >= 1 and not has_symbol_noise:
        return False
    if has_arabic and len(words) >= 2 and not has_symbol_noise:
        return False
    return len(words) == 0 or (len(compact) < 24 and has_symbol_noise)


def is_corrupted_token_soup(output: str) -> bool:
    text = output.strip()
    if len(text) < 220:
        return False
    ascii_words = re.findall(r"[A-Za-z]{2,}", text)
    cjk_chars = re.findall(r"[\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF]", text)
    arabic_chars = re.findall(r"[\u0600-\u06FF]", text)
    cyrillic_chars = re.findall(r"[\u0400-\u04FF]", text)
    thai_chars = re.findall(r"[\u0E00-\u0E7F]", text)
    scripts_present = sum(
        bool(items)
        for items in (ascii_words, cjk_chars, arabic_chars, cyrillic_chars, thai_chars)
    )
    code_like = re.findall(
        r"\b(?:[A-Za-z]+(?:[A-Z_][A-Za-z0-9_]*){1,}|[A-Za-z_]+(?:Type|Data|Event|Args|Path|Stream|Object|"
        r"Property|Method|CLASS|SHADOW|PROFILE|JSON|HTML|XML|SQL|CLI)[A-Za-z0-9_]*)\b",
        text,
    )
    symbol_noise = re.findall(r"[{}[\]<>_%|=/\\]", text)
    compact_runs = re.findall(r"[^\s]{34,}", text)
    normal_sentence_count = len(re.findall(r"\b(?:I|You|The|This|Reality|User|Jin|am|is|are|the|and|of|to)\b", text))
    if scripts_present >= 4 and len(code_like) >= 10 and len(symbol_noise) >= 4:
        return True
    if scripts_present >= 3 and len(compact_runs) >= 6 and len(code_like) >= 8:
        return True
    if len(text) > 700 and len(code_like) >= 18 and normal_sentence_count < 12:
        return True
    return False


def is_usable_final_answer(output: str) -> bool:
    return (
        not is_reasoning_only_output(output)
        and not is_outline_only(output)
        and not is_malformed_short_answer(output)
        and not is_corrupted_token_soup(output)
    )


def is_usable_model_result(result: dict[str, object]) -> bool:
    output = str(result.get("output", ""))
    return is_usable_final_answer(output)


def is_reasoning_only_output(output: str) -> bool:
    text = output.strip()
    if not text:
        return True
    starts_like_reasoning = bool(
        re.match(
            r"(?is)^\s*(?:#+\s*)?(?:thinking\s+process|reasoning|analysis|chain\s+of\s+thought)\s*:",
            text,
        )
    )
    has_final_label = bool(re.search(r"(?is)\bfinal\s+(?:answer|response)\s*:", text))
    return starts_like_reasoning and not has_final_label


def build_repair_prompt(prompt: str, previous_output: str, previous_reasoning: str = "") -> str:
    previous_reasoning_block = f"\nPrevious visible reasoning:\n{previous_reasoning}\n" if previous_reasoning else ""
    return f"""{prompt}

Hermes Agent returned an unusable final answer:
{previous_output}
{previous_reasoning_block}

Try again as Hermes Agent.
Return only the final answer in complete sentences.
Do not include Thinking Process, Reasoning, Analysis, Chain of thought, planning notes, markdown task analysis, or hidden scratchpad text.
Do not answer with roman numerals, numbered headings, or an outline skeleton alone.
Do not answer with a single word, broken token, symbol fragment, or malformed text.
"""
