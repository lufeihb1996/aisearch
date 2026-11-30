"""
Project & discussion evidence for Jev and Chinese distillation:
- GitHub / HuggingFace items -> short README / model-card excerpt
- Hacker News stories -> top root practitioner comments from `hn.algolia.com`

Safety: only fixed, well-known hosts are contacted (`raw.githubusercontent.com`, `huggingface.co`,
`hn.algolia.com`). Arbitrary URLs from user posts are never fetched directly (no SSRF).
"""

import asyncio
import html
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from app.core.config import get_system_proxy

logger = logging.getLogger(__name__)

MAX_BYTES = 200_000
EXCERPT_CHARS = 1350
PER_REQUEST_TIMEOUT = 4.0
TOTAL_BUDGET_SEC = 6.0
CONCURRENCY = 8

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_FRONT_MATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.S)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_CODE_FENCE_RE = re.compile(r"```.*?```", re.S)
_WS_RE = re.compile(r"\s+")


def _safe_segments(*parts: str) -> bool:
    return all(_SEGMENT_RE.match(p or "") for p in parts)


def evidence_url_for(link_url: str, kind: str) -> Optional[str]:
    """Map a project link to a fixed-host raw README URL, or None if not supported."""
    try:
        parsed = urlparse(link_url or "")
    except ValueError:
        return None
    host = (parsed.hostname or "").lower().removeprefix("www.")
    parts = [p for p in (parsed.path or "").split("/") if p]

    if host == "github.com" and len(parts) >= 2 and _safe_segments(parts[0], parts[1]):
        return f"https://raw.githubusercontent.com/{parts[0]}/{parts[1]}/HEAD/README.md"

    if host == "huggingface.co":
        if parts[:1] == ["spaces"] and len(parts) >= 3 and _safe_segments(parts[1], parts[2]):
            return f"https://huggingface.co/spaces/{parts[1]}/{parts[2]}/raw/main/README.md"
        if parts[:1] == ["datasets"] and len(parts) >= 3 and _safe_segments(parts[1], parts[2]):
            return f"https://huggingface.co/datasets/{parts[1]}/{parts[2]}/raw/main/README.md"
        if len(parts) >= 2 and parts[0] not in ("papers", "blog", "docs") and _safe_segments(parts[0], parts[1]):
            return f"https://huggingface.co/{parts[0]}/{parts[1]}/raw/main/README.md"
    return None


def clean_readme(text: str) -> str:
    """Strip YAML front matter, code blocks, images, HTML and link syntax; collapse whitespace."""
    t = _FRONT_MATTER_RE.sub("", text or "")
    t = _CODE_FENCE_RE.sub(" ", t)
    t = _MD_IMAGE_RE.sub(" ", t)
    t = _MD_LINK_RE.sub(r"\1", t)
    t = _HTML_TAG_RE.sub(" ", t)
    t = t.replace("#", " ")
    t = _WS_RE.sub(" ", t).strip()
    return t[:EXCERPT_CHARS]


def pick_evidence_link(item: Dict[str, Any]) -> Optional[str]:
    links = item.get("project_links") or []
    for kind in ("github", "hf_space", "huggingface"):
        for lk in links:
            if isinstance(lk, dict) and lk.get("kind") == kind:
                url = evidence_url_for(lk.get("url", ""), kind)
                if url:
                    return url
    return evidence_url_for(item.get("original_url", ""), "")


async def _fetch_excerpt(client: httpx.AsyncClient, url: str) -> str:
    try:
        async with client.stream("GET", url, timeout=PER_REQUEST_TIMEOUT) as resp:
            if resp.status_code != 200:
                return ""
            chunks: List[bytes] = []
            size = 0
            async for chunk in resp.aiter_bytes():
                chunks.append(chunk)
                size += len(chunk)
                if size >= MAX_BYTES:
                    break
        return clean_readme(b"".join(chunks).decode("utf-8", errors="ignore"))
    except Exception as exc:
        logger.debug("evidence fetch failed for %s: %s", url, type(exc).__name__)
        return ""


async def _fetch_hn_comments_excerpt(client: httpx.AsyncClient, hn_id: str) -> str:
    if not hn_id.isdigit():
        return ""
    try:
        resp = await client.get(
            f"https://hn.algolia.com/api/v1/items/{hn_id}",
            timeout=PER_REQUEST_TIMEOUT,
        )
        if resp.status_code != 200:
            return ""
        children = (resp.json() or {}).get("children") or []
        snippets: List[str] = []
        for child in children:
            raw_c = child.get("text") or ""
            if not raw_c:
                continue
            txt = html.unescape(_HTML_TAG_RE.sub(" ", raw_c))
            txt = _WS_RE.sub(" ", txt).strip()
            if len(txt) >= 35:
                snippets.append(txt[:280])
            if len(snippets) >= 3:
                break
        return ("HN 高赞评论: " + " | ".join(snippets))[:750] if snippets else ""
    except Exception as exc:
        logger.debug("HN comments fetch failed for %s: %s", hn_id, type(exc).__name__)
        return ""


async def attach_project_evidence(items: List[Dict[str, Any]]) -> int:
    """Adds item["project_evidence"] in place for items with repo links or HN threads. Returns count."""
    async with evidence_preparer() as prepare:
        try:
            await asyncio.wait_for(asyncio.gather(*[prepare(it) for it in items]), timeout=TOTAL_BUDGET_SEC)
        except asyncio.TimeoutError:
            logger.info("evidence budget reached")
    return sum(1 for it in items if it.get("project_evidence"))


class evidence_preparer:
    """
    Async context manager yielding `prepare(item)`, which attaches README and/or HN top-comment
    evidence to one item right before Jev scoring.
    """

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None
        self._sem = asyncio.Semaphore(CONCURRENCY)

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            proxy=get_system_proxy(), follow_redirects=False, headers={"User-Agent": "AI-Tech-Radar/1.3"}
        )
        return self.prepare

    async def __aexit__(self, *exc) -> bool:
        if self._client is not None:
            await self._client.aclose()
        return False

    async def prepare(self, item: Dict[str, Any]) -> None:
        if self._client is None:
            return
        readme_url = pick_evidence_link(item)
        item_id = str(item.get("id") or "")
        hn_id = item_id.removeprefix("hn:") if item_id.startswith("hn:") else ""
        if not readme_url and not hn_id:
            return

        parts: List[str] = []
        try:
            async with self._sem:
                tasks = []
                if readme_url:
                    tasks.append(_fetch_excerpt(self._client, readme_url))
                if hn_id:
                    tasks.append(_fetch_hn_comments_excerpt(self._client, hn_id))
                done = await asyncio.wait_for(asyncio.gather(*tasks), timeout=PER_REQUEST_TIMEOUT + 0.8)
                parts = [p for p in done if p]
        except asyncio.TimeoutError:
            return
        if parts:
            item["project_evidence"] = "\n".join(parts)[:EXCERPT_CHARS]
