from __future__ import annotations

from agent import chat_assets, context_manager, hermes_model, translation
from tools import document_workspace, hermes_gateway, tts as tts_tool, web_search


SYSTEM_PROMPT = """You are a local model and adapter test surface.

Answer normally as the selected model.
Use enabled tools as observations.
Do not claim that a source text defines reality unless the selected model or adapter actually provides that behavior.
Clearly mention which model/adaptor target is being tested when relevant.
"""


def status() -> dict[str, object]:
    runtime = hermes_model.runtime_status()
    return {
        "name": "models",
        "ready": True,
        "model_runtime": runtime,
        "model_options": runtime.get("model_options", []),
    }


def chat(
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
    saved_attachments = chat_assets.save_attachments(attachments or [])
    auto_scan = hermes_gateway.auto_skill_scan(user_prompt) if auto_tools_enabled else None
    chosen_model = str(model or "") or str(hermes_model.runtime_status()["model"])
    base_prompt = build_prompt(user_prompt, "", search_mode, chosen_model, target_language)
    observations, context_plan = context_manager.fit_context(
        context_items(
            user_prompt=user_prompt,
            saved_attachments=saved_attachments,
            search_mode=search_mode,
            auto_scan=auto_scan,
            docs_enabled=document_access_enabled,
            enabled_tools=enabled_tools or [],
        ),
        context_manager.observation_budget(chosen_model, len(base_prompt)),
    )
    prompt = build_prompt(user_prompt, observations, search_mode, chosen_model, target_language)
    result = hermes_model.generate(
        prompt,
        timeout=None,
        model=chosen_model,
        temperature=temperature,
        repair=False,
        system_content=None,
        clean_output=False,
    )
    result = translation.enforce_output_language(
        result,
        target_language=target_language,
        user_prompt=user_prompt,
        model=chosen_model,
    )
    if tts:
        result["tts"] = {"requested": True, "chosen_voice": "", "status": "default_voice"}
        result["tts"].update(tts_tool.synthesize(str(result.get("output", "")), ""))
    result.update(
        {
            "agent": "models",
            "chat_label": "Models",
            "attachments": saved_attachments,
            "search_mode": search_mode,
            "enabled_tools": enabled_tools or [],
            "model_runtime": {**hermes_model.runtime_status(), "model": chosen_model},
            "context_plan": context_plan,
            "temperature": temperature,
            "target_language": translation.resolve_target_language(target_language, user_prompt),
            "target_language_label": translation.language_name(translation.resolve_target_language(target_language, user_prompt)),
            "thinking": visible_model_summary(chosen_model, result),
        }
    )
    if auto_scan:
        result["auto_skill_scan"] = auto_scan
    return result


def build_prompt(user_prompt: str, observations: str, search_mode: str, model: str, target_language: str) -> str:
    return f"""{SYSTEM_PROMPT}

Selected model/adapter target: {model}
Search mode requested: {search_mode}
{translation.translation_instruction(target_language, user_prompt, ["selected model"])}

{observations}

User:
{user_prompt}
"""


def context_items(
    user_prompt: str,
    saved_attachments: list[dict[str, object]],
    search_mode: str,
    auto_scan: dict[str, object] | None,
    docs_enabled: bool,
    enabled_tools: list[str],
) -> list[context_manager.ContextItem]:
    items = [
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


def visible_model_summary(model: str, result: dict[str, object]) -> str:
    warnings = result.get("warnings") if isinstance(result.get("warnings"), list) else []
    warning_text = f" Warning: {warnings[0]}" if warnings else ""
    return f"Models page is testing {model} through Hermes Agent with the enabled tools as observations only.{warning_text}"

