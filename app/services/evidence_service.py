"""
Project evidence for Jev: fetch a short README / model-card excerpt for items about to be judged,
so the judge sees what the project actually is instead of just a tweet or a bare model name.

Safety: only fixed, well-known hosts are contacted (raw.githubusercontent.com, huggingface.co).
URLs taken from posts are never fetched directly (no SSRF into private networks).
"""

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from app.core.config import get_system_proxy

logger = logging.getLogger(__name__)

MAX_BYTES = 200_000
EXCERPT_CHARS = 1200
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
    # GitHub / HF items may only carry their own page as original_url.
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
    except Exception as exc:  # network errors just mean "no evidence"
        logger.debug("evidence fetch failed for %s: %s", url, type(exc).__name__)
        return ""


async def attach_project_evidence(items: List[Dict[str, Any]]) -> int:
    """Adds item["project_evidence"] in place for items with a supported repo link. Returns count."""
    async with evidence_preparer() as prepare:
        try:
            await asyncio.wait_for(asyncio.gather(*[prepare(it) for it in items]), timeout=TOTAL_BUDGET_SEC)
        except asyncio.TimeoutError:
            logger.info("evidence budget reached")
    return sum(1 for it in items if it.get("project_evidence"))


class evidence_preparer:
    """
    Async context manager yielding `prepare(item)`, which attaches a README excerpt to one item.
    Lets the judge pipeline fetch evidence per item and score it right away, instead of
    waiting for every README before the first score starts.
    """

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None
        self._sem = asyncio.Semaphore(CONCURRENCY)

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            proxy=get_system_proxy(), follow_redirects=False, headers={"User-Agent": "AI-Tech-Radar/1.2"}
        )
        return self.prepare

    async def __aexit__(self, *exc) -> bool:
        if self._client is not None:
            await self._client.aclose()
        return False

    async def prepare(self, item: Dict[str, Any]) -> None:
        url = pick_evidence_link(item)
        if not url or self._client is None:
            return
        try:
            async with self._sem:
                excerpt = await asyncio.wait_for(_fetch_excerpt(self._client, url), timeout=PER_REQUEST_TIMEOUT + 0.5)
        except asyncio.TimeoutError:
            return
        if excerpt:
            item["project_evidence"] = excerpt
