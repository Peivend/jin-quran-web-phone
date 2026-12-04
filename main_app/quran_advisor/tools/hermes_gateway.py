from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from importlib.util import find_spec
from pathlib import Path

from tools import code_writer, document_workspace, image_lab, local_files, web_search


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = ROOT.parent
OUTPUT_DIR = ROOT / "output" / "capability_tools"
SOCIAL_PUBLISHER_AVAILABLE = find_spec("tools.social_publisher") is not None


GATEWAY_TOOLS = [
    {
        "id": "web_search_extract",
        "name": "Web search & extract",
        "docs": "Guarded web search and readable page extraction. Failed, blocked, and empty results are marked unusable.",
        "setup": "local curl / optional Tor proxy",
        "status": "available locally",
        "example": "wikipedia Avicenna\nextract https://example.org/page",
    },
    {
        "id": "internet_surfer",
        "name": "Internet surfer",
        "docs": "Autonomously chooses searches from the chat request, finds useful web observations, and extracts explicit URLs when present.",
        "setup": "local HTTP extractor",
        "status": "available locally",
        "example": "https://example.org/page",
    },
    {
        "id": "video_watcher",
        "name": "Video watcher",
        "docs": "Observes video URLs or uploaded videos through metadata, page extraction, and yt-dlp metadata when available.",
        "setup": "ffprobe / optional yt-dlp",
        "status": "available locally",
        "example": "https://youtube.com/watch?v=...",
    },
    {
        "id": "music_listener",
        "name": "Music listener",
        "docs": "Observes audio/music URLs or uploads through metadata and local audio analysis when files are uploaded.",
        "setup": "ffprobe / uploaded audio analysis",
        "status": "available locally",
        "example": "https://example.org/song.mp3",
    },
    {
        "id": "image_generation",
        "name": "Image generation",
        "docs": "Image Lab generation gate connected to ComfyUI status and verified-generation training readiness.",
        "setup": "ComfyUI + verified dataset",
        "status": "gated locally",
        "example": "fal-ai/qwen-image\nA square illuminated manuscript interface panel",
    },
    {
        "id": "text_to_speech",
        "name": "Text-to-speech",
        "docs": "Text-to-speech through Hermes. Current local catalog reports Edge TTS.",
        "setup": "hermes tools",
        "status": "available locally",
    },
    {
        "id": "cloud_browser",
        "name": "Browser automation",
        "docs": "Browser automation through Hermes. Current local catalog reports Local browser.",
        "setup": "hermes tools",
        "status": "available locally",
    },
    {
        "id": "cloud_terminal",
        "name": "Terminal",
        "docs": "Terminal execution through Hermes. Current local catalog reports local terminal.",
        "setup": "hermes tools",
        "status": "available locally",
    },
    {
        "id": "programming_workspace",
        "name": "Programming workspace",
        "docs": "Workspace-aware programming tool for reading files, drafting patches, running tests, and preparing VS Code-friendly changes.",
        "setup": "local permission gate",
        "status": "available locally",
        "example": "list quran_advisor\nread quran_advisor/agent/jin_function.py\nrun-tests\ncheck-js",
    },
    {
        "id": "document_workspace",
        "name": "Document workspace",
        "docs": "Reads approved user/workspace documents and creates markdown, text, or docx files under the app document output folder.",
        "setup": "local permission gate",
        "status": "available locally",
        "example": "index\nread quran_advisor/output/documents/example.md\nwrite-md jin-note.md\nDraft content here.",
    },
    {
        "id": "memory_workspace",
        "name": "Memory",
        "docs": "Explicitly chosen memory access. Reads relevant stored memories only when selected.",
        "setup": "local memory database",
        "status": "available locally",
        "example": "my book\nuploaded memory\nfacebook",
    },
    {
        "id": "skill_tool_builder",
        "name": "Skill & tool builder",
        "docs": "Creates proposed skills, tool schemas, and integration plans before any generated tool is allowed to run.",
        "setup": "local permission gate",
        "status": "available locally",
        "example": "Memory Review Tool\nDraft a tool that reviews memory rows before training.",
    },
    {
        "id": "research_dataset_trainer",
        "name": "Research dataset trainer",
        "docs": "Searches approved sources, assembles reviewable training datasets, exports MLX data, and starts training only after explicit approval.",
        "setup": "requires search endpoint or Nous/Firecrawl for internet research",
        "status": "partially configured",
        "example": "Arabic morphology\nhttps://example.org/source | Excerpt or note for review",
    },
    {
        "id": "social_publisher",
        "name": "Social publisher",
        "docs": "Connects Hermes to its own Bluesky profile, autonomous posting, and comment replies. When autonomy is on, the daemon can post and reply without draft approval.",
        "setup": "Bluesky handle and app password in HERMES_SOCIAL_<PROFILE>_HANDLE and HERMES_SOCIAL_<PROFILE>_APP_PASSWORD",
        "status": "autonomous Bluesky daemon" if SOCIAL_PUBLISHER_AVAILABLE else "module unavailable",
        "example": "profile hermes bluesky Hermes https://bsky.social\nautonomy hermes on 1800\npost hermes\nToday I am thinking about...",
    },
]


IMAGE_MODELS = [
    "fal-ai/flux-2/klein/9b",
    "fal-ai/flux-2-pro",
    "fal-ai/z-image/turbo",
    "fal-ai/nano-banana-pro",
    "fal-ai/gpt-image-1.5",
    "fal-ai/gpt-image-2",
    "fal-ai/ideogram/v3",
    "fal-ai/recraft/v4/pro/text-to-image",
    "fal-ai/qwen-image",
]

CHAT_TOOL_IDS = {tool["id"] for tool in GATEWAY_TOOLS}


def hermes_path() -> str | None:
    return shutil.which("hermes")


def run_hermes(args: list[str], timeout: int = 30) -> dict[str, object]:
    path = hermes_path()
    if not path:
        return {"ok": False, "output": "Hermes CLI was not found on PATH."}
    try:
        completed = subprocess.run(
            [path, *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "Hermes command timed out."}
    output = (completed.stdout + "\n" + completed.stderr).strip()
    return {"ok": completed.returncode == 0, "output": output}


def status() -> dict[str, object]:
    result = run_hermes(["status"])
    text = str(result["output"])
    portal = run_hermes(["portal", "status"])
    portal_text = str(portal["output"])
    portal_tools = run_hermes(["portal", "tools"])
    tools_text = str(portal_tools["output"])
    gateway = run_hermes(["gateway", "status"])
    gateway_text = str(gateway["output"])
    portal_logged_in = "Auth:    logged in" in portal_text or "✓ logged in" in portal_text
    managed_tools_available = "via Nous Portal" in portal_text or "via Nous Portal" in tools_text
    gateway_running = "Gateway is running" in gateway_text or "Status:       ✓" in text
    return {
        "ok": bool(result["ok"]),
        "hermes_path": hermes_path(),
        "raw": text,
        "portal_raw": portal_text,
        "portal_tools_raw": tools_text,
        "gateway_raw": gateway_text,
        "nous_logged_in": portal_logged_in,
        "managed_tools_available": managed_tools_available,
        "gateway_running": gateway_running,
        "tools": GATEWAY_TOOLS,
        "image_models": IMAGE_MODELS,
        "setup_commands": [
            "hermes setup --portal",
            "hermes tools",
            "hermes portal status",
            "hermes portal tools",
            "hermes auth add nous --type oauth",
            "hermes gateway status",
            "hermes gateway run",
            "hermes status",
        ],
    }


def gateway_placeholder(tool_id: str, payload: str) -> dict[str, object]:
    if tool_id == "web_search_extract":
        return web_search_extract(payload)
    if tool_id == "internet_surfer":
        return media_observation_tool("internet_surfer", payload)
    if tool_id == "video_watcher":
        return media_observation_tool("video_watcher", payload)
    if tool_id == "music_listener":
        return media_observation_tool("music_listener", payload)
    if tool_id == "image_generation":
        return image_generation_tool(payload)
    if tool_id == "programming_workspace":
        return programming_workspace(payload)
    if tool_id == "document_workspace":
        return document_workspace_tool(payload)
    if tool_id == "memory_workspace":
        return memory_workspace_tool(payload)
    if tool_id == "skill_tool_builder":
        return skill_tool_builder(payload)
    if tool_id == "research_dataset_trainer":
        return research_dataset_trainer(payload)
    if tool_id == "social_publisher":
        if not SOCIAL_PUBLISHER_AVAILABLE:
            return {"ok": False, "tool_id": tool_id, "output": "Social publisher is unavailable in this copy of Jin."}
        from tools import social_publisher

        return social_publisher.handle_command(payload)
    return {
        "ok": False,
        "tool_id": tool_id,
        "payload": payload,
        "output": (
            "This tool is listed but not yet bound to a local executor. "
            "Configure the required provider or add an allowlisted local handler before running it."
        ),
    }


def selected_chat_tool_observation(tool_ids: list[str], user_prompt: str) -> str:
    selected = [tool_id for tool_id in tool_ids if tool_id in CHAT_TOOL_IDS]
    if not selected:
        return ""
    lines = [
        "Selected chat tools observation:",
        "The user turned on these tools for this answer. Tool output is external observation only.",
    ]
    for tool_id in selected:
        lines.append(f"\n{_chat_tool_label(tool_id)}:")
        lines.append(_safe_chat_tool_state(tool_id, user_prompt))
    return "\n".join(lines)


def _chat_tool_label(tool_id: str) -> str:
    for tool in GATEWAY_TOOLS:
        if tool["id"] == tool_id:
            return str(tool["name"])
    return tool_id


def _safe_chat_tool_state(tool_id: str, user_prompt: str) -> str:
    if tool_id == "web_search_extract":
        urls = re.findall(r"https?://[^\s)>\"]+", user_prompt)
        if urls:
            return extract_url(urls[0])[:4000]
        return "Enabled. Use the chat search mode for live search, or include an http(s) URL to extract readable page text."
    if tool_id == "internet_surfer":
        return internet_surfer_observation(user_prompt)
    if tool_id == "video_watcher":
        return media_url_observation(user_prompt, kind="video")
    if tool_id == "music_listener":
        return media_url_observation(user_prompt, kind="audio")
    if tool_id == "image_generation":
        return json.dumps(
            {"comfyui": image_lab.comfy_status(), "dataset": image_lab.dataset_status()},
            ensure_ascii=False,
        )[:4000]
    if tool_id == "text_to_speech":
        return "Enabled. The model may choose a voice label; audio synthesis still follows the chat Text-to-speech toggle."
    if tool_id == "cloud_browser":
        return "Enabled as an observation request. Browser automation is not executed silently from chat."
    if tool_id == "cloud_terminal":
        return "Enabled as an observation request. Terminal commands are not executed silently from chat."
    if tool_id == "programming_workspace":
        return "Enabled. Programming workspace can read/list approved workspace files and run allowlisted checks when explicitly invoked."
    if tool_id == "document_workspace":
        return document_workspace.document_index(limit=16)
    if tool_id == "memory_workspace":
        return memory_workspace_observation(user_prompt)
    if tool_id == "skill_tool_builder":
        return "Enabled. Skill/tool builder may propose reviewable tools; generated tools stay disabled until reviewed."
    if tool_id == "research_dataset_trainer":
        return "Enabled. Research dataset trainer can assemble reviewable datasets only through explicit tool invocation."
    if tool_id == "social_publisher":
        if not SOCIAL_PUBLISHER_AVAILABLE:
            return "Social publisher is unavailable in this copy of Jin."
        return (
            "Enabled. Hermes can post and reply from its configured Bluesky account when autonomy is on "
            "and the server has Bluesky handle/app-password credentials."
        )
    return "Enabled. No safe automatic observation is available for this tool."


def memory_workspace_observation(user_prompt: str) -> str:
    from agent import user_memory

    return user_memory.agent_memory_context(
        user_prompt=user_prompt,
        limit=6,
        include_personal=True,
        include_world_state=True,
    )


def memory_workspace_tool(payload: str) -> dict[str, object]:
    query = payload.strip()
    return {
        "ok": True,
        "tool_id": "memory_workspace",
        "payload": payload,
        "output": memory_workspace_observation(query),
    }


def media_observation_tool(tool_id: str, payload: str) -> dict[str, object]:
    if tool_id == "internet_surfer":
        return internet_surfer_result(payload)
    elif tool_id == "video_watcher":
        output = media_url_observation(payload, kind="video")
    elif tool_id == "music_listener":
        output = media_url_observation(payload, kind="audio")
    else:
        output = "Unknown media tool."
    return {"ok": not output.startswith(web_search.FAILURE_PREFIX), "tool_id": tool_id, "payload": payload, "output": output}


def internet_surfer_observation(text: str) -> str:
    return str(internet_surfer_result(text)["output"])


def internet_surfer_result(text: str) -> dict[str, object]:
    urls = _urls_from_text(text)
    if urls:
        output = "Internet surfing observation:\n" + extract_url(urls[0])[:6000]
        return {
            "ok": not output.startswith(web_search.FAILURE_PREFIX),
            "tool_id": "internet_surfer",
            "payload": text,
            "output": output,
            "browser_url": urls[0],
            "query": "",
            "candidates": urls[:5],
        }
    return autonomous_surf_result(text)


def autonomous_surf_observation(text: str) -> str:
    return str(autonomous_surf_result(text)["output"])


def autonomous_surf_result(text: str) -> dict[str, object]:
    query = surf_query_from_prompt(text)
    lines = [
        "Autonomous internet surfing observation:",
        f"Chosen search query: {query}",
        "The surfer selected search routes itself from the available local tools.",
    ]
    usable = 0
    candidates: list[str] = []
    for mode in ("wikipedia", "internet_through_tor", "internet", "google"):
        result = web_search.search(query, mode=mode)
        label = f"{mode.replace('_', ' ').title()} search"
        lines.append("")
        lines.append(web_search.format_observation(label, result)[:4000])
        if not web_search.is_failed_result(result):
            usable += 1
            candidates.extend(_candidate_urls_from_search_result(result))
        if usable >= 2:
            break
    candidates = _rank_candidate_urls(_dedupe_urls(candidates), query)
    if usable == 0:
        lines.append("")
        lines.append("No usable search route returned results. Do not invent URLs or facts from this observation.")
    if candidates:
        lines.append("")
        lines.append(f"Browser target selected: {candidates[0]}")
    else:
        lines.append("")
        lines.append("Browser target selected: no result URL found; search page fallback only.")
    return {
        "ok": usable > 0,
        "tool_id": "internet_surfer",
        "payload": text,
        "output": "\n".join(lines),
        "browser_url": candidates[0] if candidates else _search_page_url("internet", query),
        "query": query,
        "candidates": candidates[:8],
    }


def surf_mission_result(text: str, max_pages: int = 5) -> dict[str, object]:
    query = surf_query_from_prompt(text)
    private_gate = _private_access_gate(text)
    lines = [
        "Visible surfer mission:",
        f"User request: {text.strip()}",
        f"Derived search query: {query}",
        "Mission log:",
    ]
    searches: list[dict[str, object]] = []
    candidates: list[str] = []
    for mode in ("wikipedia", "internet", "google", "internet_through_tor"):
        result = web_search.search(query, mode=mode)
        ok = not web_search.is_failed_result(result)
        found = _candidate_urls_from_search_result(result) if ok else []
        candidates.extend(found)
        searches.append({"mode": mode, "ok": ok, "candidate_count": len(found), "preview": result[:1200]})
        lines.append(f"- Search via {mode.replace('_', ' ')}: {'usable' if ok else 'blocked/empty'}; {len(found)} candidate URLs.")
        if len(_dedupe_urls(candidates)) >= max_pages:
            break
    candidates = _rank_candidate_urls(_dedupe_urls(candidates), query)
    page_observations: list[dict[str, object]] = []
    for index, url in enumerate(candidates[:max_pages], start=1):
        extracted = extract_url(url)
        ok = not web_search.is_failed_result(extracted)
        page_observations.append({"url": url, "ok": ok, "observation": extracted[:5000]})
        lines.append(f"- Page {index}: {url} -> {'extracted' if ok else 'not usable'}")
    if private_gate:
        lines.append(f"- User action needed: {private_gate}")
    if not page_observations:
        lines.append("- No pages could be extracted. Do not infer facts from missing data.")
    report = "\n".join(lines)
    if page_observations:
        report += "\n\nExtracted observations:\n"
        for item in page_observations:
            if item["ok"]:
                report += f"\nSource: {item['url']}\n{item['observation'][:2500]}\n"
    browser_url = candidates[0] if candidates else _search_page_url("internet", query)
    return {
        "ok": bool(page_observations) and any(bool(item["ok"]) for item in page_observations),
        "tool_id": "visible_surfer_mission",
        "payload": text,
        "query": query,
        "browser_url": browser_url,
        "candidates": candidates[:10],
        "searches": searches,
        "pages": page_observations,
        "needs_user_action": bool(private_gate),
        "user_action": private_gate,
        "output": report[:16000],
    }


def _private_access_gate(text: str) -> str:
    lowered = text.lower()
    if re.search(r"\b(captcha|2fa|two[- ]factor|verification code)\b", lowered):
        return "captcha or verification must be completed by the user in the visible browser."
    if re.search(r"\b(log ?in|login|facebook|instagram|chatgpt|claude|deepseek|gmail|account)\b", lowered):
        return "private account access requires the user to log in or export data manually; the agent may continue after approval."
    return ""


def _candidate_urls_from_search_result(result: str) -> list[str]:
    candidates: list[str] = []
    for line in result.splitlines():
        if line.startswith("Search results from "):
            continue
        candidates.extend(_urls_from_text(line))
        for match in re.finditer(r"\b((?:www\.)?[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s<>()\[\]{}\"']*)?)", line):
            raw = match.group(1).rstrip(".,;:")
            if raw.startswith(("http://", "https://")):
                continue
            if "/" not in raw and not raw.startswith("www."):
                continue
            candidates.append("https://" + raw)
    return [url for url in candidates if _is_useful_browser_candidate(url)]


def _is_useful_browser_candidate(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    host = parsed.netloc.lower()
    blocked_hosts = (
        "google.",
        "duckduckgo.",
        "bing.",
        "yahoo.",
        "ahmia.fi",
        "creativecommons.org",
        "donate.wikimedia.org",
        "foundation.wikimedia.org",
    )
    if any(blocked in host for blocked in blocked_hosts):
        return False
    if "special:search" in parsed.path.lower():
        return False
    return True


def _dedupe_urls(urls: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            deduped.append(url)
    return deduped


def _rank_candidate_urls(urls: list[str], query: str) -> list[str]:
    tokens = [token for token in re.findall(r"[a-z0-9]+", query.lower()) if len(token) > 3]

    def score(url: str) -> tuple[int, str]:
        parsed = urllib.parse.urlparse(url)
        comparable = (parsed.netloc + parsed.path + " " + parsed.query).lower()
        matches = sum(1 for token in tokens if token in comparable)
        penalty = 0
        if "wiki" in parsed.netloc.lower():
            penalty += 5
        if "search" in parsed.path.lower() or "search=" in parsed.query.lower():
            penalty += 8
        return (penalty - matches * 4, url)

    return sorted(urls, key=score)


def _search_page_url(mode: str, query: str) -> str:
    encoded = urllib.parse.quote_plus(query)
    if mode == "google":
        return f"https://www.google.com/search?q={encoded}&hl=en&num=10"
    if mode == "wikipedia":
        return f"https://en.wikipedia.org/w/index.php?search={encoded}&title=Special%3ASearch&fulltext=1"
    return f"https://duckduckgo.com/html/?q={encoded}"


def surf_query_from_prompt(text: str) -> str:
    without_urls = re.sub(r"https?://[^\s)>\"]+", " ", text)
    cleaned = " ".join(without_urls.split())
    if not cleaned:
        return "current useful web sources"
    cleaned = re.sub(
        r"\b(jin|jesus|please|can you|could you|search|surf|internet|web|find|look up|watch|listen|tool|tools|open|browser|browse|need|needs|for|me|the|and|a|an|to|with|about)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = " ".join(cleaned.split())
    return cleaned[:180] or "current useful web sources"


def media_url_observation(text: str, kind: str) -> str:
    urls = _urls_from_text(text)
    label = "Video watching" if kind == "video" else "Music listening"
    if not urls:
        upload_hint = "Upload a video file" if kind == "video" else "Upload an audio/music file"
        return f"{label} observation: {upload_hint} or include a direct http(s) URL for metadata/page observation."
    url = urls[0]
    metadata = media_metadata_from_url(url, kind=kind)
    page = ""
    if not _looks_like_direct_media_url(url, kind):
        page = "\n\nPage observation:\n" + extract_url(url)[:4000]
    return f"{label} observation for {url}:\n{metadata}{page}"


def media_metadata_from_url(url: str, kind: str) -> str:
    ytdlp = shutil.which("yt-dlp")
    if ytdlp and _looks_like_streaming_page(url):
        try:
            completed = subprocess.run(
                [ytdlp, "--dump-json", "--skip-download", "--no-warnings", url],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            return "yt-dlp metadata failed: timed out."
        if completed.returncode == 0 and completed.stdout.strip():
            try:
                data = json.loads(completed.stdout)
                fields = {
                    "title": data.get("title"),
                    "duration": data.get("duration"),
                    "uploader": data.get("uploader"),
                    "webpage_url": data.get("webpage_url"),
                    "description": str(data.get("description", ""))[:1000],
                }
                return "Streaming metadata observation:\n" + json.dumps(fields, ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                return "Streaming metadata observation:\n" + completed.stdout[:3000]
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return "Media metadata unavailable: ffprobe is not installed."
    entries = "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,sample_rate,channels"
    try:
        completed = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", entries, "-of", "json", url],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return "Media metadata failed: ffprobe timed out."
    if completed.returncode != 0:
        return f"Media metadata failed: {(completed.stderr or completed.stdout).strip()[:1000]}"
    return "Media metadata observation:\n" + completed.stdout[:4000]


def _urls_from_text(text: str) -> list[str]:
    return [url.rstrip(".,;") for url in re.findall(r"https?://[^\s)>\"]+", text)]


def _looks_like_direct_media_url(url: str, kind: str) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    audio_exts = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm")
    video_exts = (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi")
    return path.endswith(video_exts if kind == "video" else audio_exts)


def _looks_like_streaming_page(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    return any(domain in host for domain in ("youtube.com", "youtu.be", "vimeo.com", "soundcloud.com", "bandcamp.com"))


def web_search_extract(payload: str) -> dict[str, object]:
    command, body = _first_line_and_rest(payload)
    parts = command.split(maxsplit=1)
    action = parts[0].strip().lower() if parts else "internet"
    arg = parts[1].strip() if len(parts) > 1 else body.strip()
    if action not in {
        "internet",
        "google",
        "wikipedia",
        "tor",
        "internet_through_tor",
        "google_through_tor",
        "wikipedia_through_tor",
        "extract",
        "url",
    }:
        action = "internet"
        arg = payload.strip()
    try:
        if action in {"extract", "url"}:
            output = extract_url(arg)
            ok = not web_search.is_failed_result(output)
        else:
            result = web_search.search(arg, mode=action)
            label = f"{action.replace('_', ' ').title()} search observation"
            output = web_search.format_observation(label, result)
            ok = not web_search.is_failed_result(result)
        return {"ok": ok, "tool_id": "web_search_extract", "payload": payload, "output": output}
    except Exception as exc:
        return {"ok": False, "tool_id": "web_search_extract", "payload": payload, "output": str(exc)}


def extract_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Use: extract https://example.org/page")
    request = urllib.request.Request(cleaned, headers={"User-Agent": web_search.SEARCH_USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            content_type = response.headers.get("content-type", "")
            raw = response.read(1_000_000).decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        return f"{web_search.FAILURE_PREFIX}: extract failed for {cleaned}: {exc}"
    if "html" not in content_type.lower() and "<html" not in raw.lower():
        return f"Extracted non-HTML text from {cleaned}\n{raw[:8000]}"
    return web_search.summarize_html(raw, cleaned)


def image_generation_tool(payload: str) -> dict[str, object]:
    model, prompt = _first_line_and_rest(payload)
    if not prompt:
        prompt = model
        model = IMAGE_MODELS[0]
    model = model.strip() or IMAGE_MODELS[0]
    prompt = prompt.strip()
    if not prompt:
        return {
            "ok": False,
            "tool_id": "image_generation",
            "payload": payload,
            "output": "Use: <model> followed by the prompt on the next lines.",
        }
    dataset = image_lab.dataset_status()
    comfy = image_lab.comfy_status()
    if not dataset["generate_enabled"]:
        output = (
            "Image generation is gated, not failed.\n"
            f"Verified dataset: {dataset['verified_count']}/{dataset['minimum_for_training']} "
            f"({dataset['progress_percent']}%).\n"
            f"Generate state: {dataset['generate_state']}.\n"
            "Next: verify more generations in Image Lab, then train until the trained score reaches target."
        )
        return {
            "ok": False,
            "tool_id": "image_generation",
            "payload": payload,
            "output": output,
            "dataset": dataset,
            "comfyui": comfy,
        }
    if not comfy["ok"]:
        return {
            "ok": False,
            "tool_id": "image_generation",
            "payload": payload,
            "output": f"ComfyUI is unavailable at {comfy['url']}: {comfy.get('error', comfy.get('status'))}",
            "dataset": dataset,
            "comfyui": comfy,
        }
    request = image_lab.record_generation_request(model=model, prompt=prompt)
    return {
        "ok": True,
        "tool_id": "image_generation",
        "payload": payload,
        "output": f"Recorded approved image generation request:\n{request['path']}",
        "request": request,
        "dataset": dataset,
        "comfyui": comfy,
    }


def _within_workspace(path_text: str) -> Path:
    root = WORKSPACE_ROOT.resolve()
    candidate = (root / path_text.strip()).resolve() if path_text.strip() else root
    if candidate != root and root not in candidate.parents:
        raise ValueError(f"Path is outside the approved workspace: {candidate}")
    return candidate


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", text.strip().lower()).strip("-._")
    return slug or "draft"


def _first_line_and_rest(payload: str) -> tuple[str, str]:
    lines = payload.strip().splitlines()
    if not lines:
        return "", ""
    return lines[0].strip(), "\n".join(lines[1:]).strip()


def programming_workspace(payload: str) -> dict[str, object]:
    command, body = _first_line_and_rest(payload)
    parts = command.split(maxsplit=1)
    action = parts[0].lower() if parts else "help"
    arg = parts[1] if len(parts) > 1 else ""

    try:
        if action in {"", "help"}:
            output = (
                "Programming workspace commands:\n"
                "list [path]\n"
                "read <path>\n"
                "draft-code <filename> followed by file content on the next lines\n"
                "run-tests\n"
                "check-js"
            )
        elif action == "list":
            output = local_files.list_files(_within_workspace(arg))
        elif action == "read":
            output = local_files.read_text_file(_within_workspace(arg))
        elif action == "draft-code":
            if not arg or not body:
                raise ValueError("Use: draft-code <filename> followed by content on the next lines.")
            output = code_writer.write_code(arg, body)
        elif action == "run-tests":
            output = _run_allowlisted_command(
                ["python3", "-m", "unittest", "discover", "quran_advisor/tests"],
                env_extra={"PYTHONPATH": "quran_advisor"},
            )
        elif action == "check-js":
            output = _run_allowlisted_command(["node", "--check", "quran_advisor/web/app.js"])
        else:
            raise ValueError(f"Unknown programming command: {action}")
        return {"ok": True, "tool_id": "programming_workspace", "payload": payload, "output": output}
    except Exception as exc:
        return {"ok": False, "tool_id": "programming_workspace", "payload": payload, "output": str(exc)}


def _run_allowlisted_command(command: list[str], env_extra: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(WORKSPACE_ROOT),
        env=env,
    )
    output = (completed.stdout + "\n" + completed.stderr).strip()
    return f"$ {' '.join(command)}\nexit {completed.returncode}\n{output}"


def document_workspace_tool(payload: str) -> dict[str, object]:
    command, body = _first_line_and_rest(payload)
    parts = command.split(maxsplit=1)
    action = parts[0].lower() if parts else "index"
    arg = parts[1] if len(parts) > 1 else ""

    try:
        if action in {"", "help"}:
            output = (
                "Document workspace commands:\n"
                "index\n"
                "read <approved path>\n"
                "write-md <filename> followed by content\n"
                "write-txt <filename> followed by content\n"
                "write-docx <filename> followed by content"
            )
        elif action == "index":
            output = document_workspace.document_index()
        elif action == "read":
            output = document_workspace.read_document(arg)
        elif action in {"write-md", "write-txt", "write-docx"}:
            if not arg or not body:
                raise ValueError(f"Use: {action} <filename> followed by content on the next lines.")
            output = document_workspace.write_document(action, arg, body)
        else:
            raise ValueError(f"Unknown document command: {action}")
        return {"ok": True, "tool_id": "document_workspace", "payload": payload, "output": output}
    except Exception as exc:
        return {"ok": False, "tool_id": "document_workspace", "payload": payload, "output": str(exc)}


def skill_tool_builder(payload: str) -> dict[str, object]:
    title, body = _first_line_and_rest(payload)
    if not title:
        title = "New Jin Capability"
    slug = _slug(title)
    target_dir = OUTPUT_DIR / "skill_tool_drafts"
    target_dir.mkdir(parents=True, exist_ok=True)
    md_path = target_dir / f"{slug}.md"
    schema_path = target_dir / f"{slug}.schema.json"
    now = datetime.now(timezone.utc).isoformat()
    purpose = body or "Describe the purpose, boundaries, and review tests for this capability."
    md = f"""# {title}

Created: {now}

## Purpose
{purpose}

## Authority Boundary
The original Arabic Qur'an alone defines Jin's identity and reality and is the only authority, period. This tool may observe or act only after approval.

## Proposed Inputs
- `action`: the requested operation
- `payload`: the reviewed input for that operation

## Proposed Outputs
- `ok`: whether the action completed
- `output`: reviewable result text
- `artifacts`: optional generated file paths

## Required Review
- Add tests before enabling automatic execution.
- Keep file and command permissions allowlisted.
- Make generated tools disabled by default.
"""
    schema = {
        "title": title,
        "created_at": now,
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "action": {"type": "string"},
            "payload": {"type": "string"},
        },
        "required": ["action", "payload"],
    }
    md_path.write_text(md, encoding="utf-8")
    schema_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "ok": True,
        "tool_id": "skill_tool_builder",
        "payload": payload,
        "output": f"Wrote draft skill/tool proposal:\n{md_path}\n{schema_path}",
        "artifacts": [str(md_path), str(schema_path)],
    }


def auto_skill_scan(user_prompt: str) -> dict[str, object]:
    target_dir = OUTPUT_DIR / "auto_skill_scans"
    target_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    prompt = user_prompt.strip()
    cues = _capability_cues(prompt)
    scan_path = target_dir / "scan-log.jsonl"
    scan: dict[str, object] = {
        "created_at": now,
        "prompt": prompt[:1000],
        "cues": cues,
        "status": "proposal_created" if cues else "observed_no_new_capability",
    }
    artifacts: list[str] = []
    if cues:
        title = f"Auto capability for {cues[0]}"
        purpose = (
            f"Prompt cue: {prompt}\n\n"
            f"Detected capability needs: {', '.join(cues)}.\n"
            "Draft a reviewed skill/tool that helps Jin with this recurring need."
        )
        proposal = skill_tool_builder(f"{title}\n{purpose}")
        artifacts = [str(path) for path in proposal.get("artifacts", [])]
        scan["proposal_artifacts"] = artifacts
    with scan_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(scan, ensure_ascii=False) + "\n")
    return {
        "ok": True,
        "status": scan["status"],
        "cues": cues,
        "scan_log": str(scan_path),
        "artifacts": artifacts,
    }


def _capability_cues(text: str) -> list[str]:
    lowered = text.lower()
    cue_map = {
        "document_creation": ["write", "create", "draft", "document", "docx", "pdf", "file"],
        "research_search": ["search", "google", "internet", "tor", "research"],
        "memory_import": ["remember", "memory", "upload", "instagram", "facebook", "chatgpt", "claude", "deepseek"],
        "image_training": ["image", "comfyui", "train", "dataset", "generation"],
        "programming": ["code", "program", "vscode", "test", "tool", "skill"],
    }
    cues: list[str] = []
    for cue, terms in cue_map.items():
        if any(term in lowered for term in terms):
            cues.append(cue)
    return cues


def research_dataset_trainer(payload: str) -> dict[str, object]:
    topic, body = _first_line_and_rest(payload)
    if not topic:
        topic = "research-topic"
    slug = _slug(topic)
    target_dir = OUTPUT_DIR / "research_datasets" / slug
    target_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()

    sources = _parse_sources(body)
    search_note = ""
    if not sources:
        search_result = web_search.search(topic)
        search_note = search_result
        sources = [{"source": "configured-search", "excerpt": search_result[:2000]}]

    rows = []
    for index, source in enumerate(sources, start=1):
        rows.append(
            {
                "id": f"{slug}-{index:03d}",
                "topic": topic,
                "created_at": now,
                "source": source["source"],
                "excerpt": source["excerpt"],
                "status": "needs_review",
                "authority_boundary": "Training data may affect task behavior only; Qur'an identity/reality is unchanged.",
            }
        )

    sources_path = target_dir / "sources.json"
    review_path = target_dir / "review.jsonl"
    manifest_path = target_dir / "manifest.json"
    sources_path.write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    with review_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "dataset_kind": "reviewable_research_dataset",
        "topic": topic,
        "rows": len(rows),
        "created_at": now,
        "path": str(target_dir),
        "ready_for_training": False,
        "next_step": "Review rows in review.jsonl, mark approved rows, then export MLX training data.",
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    note = f"\n\nSearch note:\n{search_note}" if search_note else ""
    return {
        "ok": True,
        "tool_id": "research_dataset_trainer",
        "payload": payload,
        "output": f"Wrote reviewable research dataset:\n{manifest_path}\n{review_path}\n{sources_path}{note}",
        "artifacts": [str(manifest_path), str(review_path), str(sources_path)],
    }


def _parse_sources(body: str) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    for line in body.splitlines():
        text = line.strip()
        if not text:
            continue
        if "|" in text:
            source, excerpt = [part.strip() for part in text.split("|", 1)]
        else:
            source, excerpt = "user-provided", text
        sources.append({"source": source, "excerpt": excerpt})
    return sources
