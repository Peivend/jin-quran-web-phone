from __future__ import annotations

import html
import os
import re
import subprocess
import urllib.parse

SEARCH_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0 Safari/537.36"
)

FAILURE_PREFIX = "SEARCH_TOOL_FAILED"
BLOCKED_PREFIX = "SEARCH_TOOL_BLOCKED"
EMPTY_PREFIX = "SEARCH_TOOL_EMPTY"

BLOCKED_PATTERNS = (
    "please complete the following challenge",
    "select all squares containing a duck",
    "unusual traffic",
    "sorry, but your computer or network may be sending automated queries",
    "if you are not redirected within a few seconds",
    "if you're having trouble accessing google search",
    "enable javascript",
)


def search(query: str, mode: str = "internet") -> str:
    endpoint = os.environ.get("QURAN_ADVISOR_WEB_SEARCH_URL", "").strip()
    if not endpoint:
        return search_with_curl(query, mode=mode)
    try:
        import requests
    except ImportError:
        return "requests is not installed. Run: pip install -r requirements.txt"

    response = requests.get(endpoint, params={"q": query, "mode": mode}, timeout=20)
    response.raise_for_status()
    return response.text[:8000]


def search_with_curl(query: str, mode: str = "internet") -> str:
    encoded = urllib.parse.quote_plus(query)
    normalized = (mode or "internet").strip().lower()
    if normalized == "tor":
        url = f"https://ahmia.fi/search/?q={encoded}"
        command = curl_command(url, through_tor=True)
    elif normalized == "google":
        url = f"https://www.google.com/search?q={encoded}&hl=en&num=10"
        command = curl_command(url)
    elif normalized == "wikipedia":
        url = f"https://en.wikipedia.org/w/index.php?search={encoded}&title=Special%3ASearch&fulltext=1"
        command = curl_command(url)
    elif normalized in {"wikipedia_through_tor", "wikipedia-through-tor", "tor_wikipedia"}:
        url = f"https://en.wikipedia.org/w/index.php?search={encoded}&title=Special%3ASearch&fulltext=1"
        command = curl_command(url, through_tor=True)
    elif normalized in {"google_through_tor", "google-through-tor", "tor_google"}:
        url = f"https://www.google.com/search?q={encoded}&hl=en&num=10"
        command = curl_command(url, through_tor=True)
    elif normalized in {"internet_through_tor", "internet-through-tor", "tor_internet"}:
        url = f"https://duckduckgo.com/html/?q={encoded}"
        command = curl_command(url, through_tor=True)
    else:
        url = f"https://duckduckgo.com/html/?q={encoded}"
        command = curl_command(url)

    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=25)
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return f"{FAILURE_PREFIX}: {normalized} search failed: {exc}"
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        return f"{FAILURE_PREFIX}: {normalized} search failed with exit {completed.returncode}: {detail[:1000]}"
    return summarize_html(completed.stdout, url)


def curl_command(url: str, through_tor: bool = False) -> list[str]:
    command = [
        "curl",
        "-L",
        "--compressed",
        "--max-time",
        "20",
        "-A",
        SEARCH_USER_AGENT,
    ]
    if through_tor:
        command.extend(["--socks5-hostname", "127.0.0.1:9050"])
    command.append(url)
    return command


def summarize_html(raw: str, url: str) -> str:
    links = extract_result_links(raw, url)
    cleaned = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", raw)
    cleaned = re.sub(r"(?s)<[^>]+>", "\n", cleaned)
    lines = [html.unescape(line).strip() for line in cleaned.splitlines()]
    lines = [line for line in lines if len(line) > 35]
    if not lines and not links:
        return f"{EMPTY_PREFIX}: No readable search result text returned from {url}."
    link_block = "\nResult links:\n" + "\n".join(links[:10]) if links else ""
    summary = "Search results from " + url + link_block + "\n" + "\n".join(lines[:20])[:8000]
    if is_blocked_or_challenge(summary):
        return f"{BLOCKED_PREFIX}: Search endpoint returned an anti-bot, redirect, or challenge page instead of usable results from {url}."
    return summary


def extract_result_links(raw: str, base_url: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"""(?i)\bhref=["']([^"']+)["']""", raw):
        candidate = html.unescape(match.group(1)).strip()
        if not candidate or candidate.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        candidate = urllib.parse.urljoin(base_url, candidate)
        candidate = unwrap_search_redirect(candidate)
        parsed = urllib.parse.urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        cleaned = urllib.parse.urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", parsed.query, ""))
        if not is_useful_result_link(cleaned, base_url):
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            links.append(cleaned)
        if len(links) >= 16:
            break
    return links


def unwrap_search_redirect(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    for key in ("uddg", "q", "url"):
        values = query.get(key)
        if values and values[0].startswith(("http://", "https://")):
            return values[0]
    return url


def is_useful_result_link(url: str, base_url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    base = urllib.parse.urlparse(base_url)
    host = parsed.netloc.lower()
    base_host = base.netloc.lower()
    blocked_hosts = (
        "google.",
        "duckduckgo.",
        "bing.",
        "yahoo.",
        "ahmia.fi",
        "webcache.googleusercontent.com",
    )
    if host == base_host or any(blocked in host for blocked in blocked_hosts):
        return False
    path = parsed.path.lower()
    blocked_exts = (".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".woff", ".woff2", ".pdf")
    return not path.endswith(blocked_exts)


def is_failed_result(result: str) -> bool:
    return result.startswith((FAILURE_PREFIX, BLOCKED_PREFIX, EMPTY_PREFIX))


def is_blocked_or_challenge(text: str) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in BLOCKED_PATTERNS)


def format_observation(label: str, result: str) -> str:
    if is_failed_result(result):
        return (
            f"{label}: failed or returned no usable results.\n"
            "Instruction: do not infer, invent, or claim search results from this observation.\n"
            f"{result}"
        )
    return f"{label}:\n{result}"
