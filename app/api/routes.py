import asyncio
import logging
import re
import secrets
import time
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlparse
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.config import (
    IS_VERCEL,
    current_user_jwt,
    get_admin_password,
    get_supabase_publishable_key,
    get_supabase_server_key,
    get_supabase_url,
    get_system_proxy,
    has_write_privilege_in_context,
    is_supabase_enabled,
    settings,
)
from app.core.database import radar_db
from app.core.supabase_store import supabase_store
from app.services.evidence_service import attach_project_evidence, evidence_preparer
from app.services.external_ingestors import UA, external_ingestors
from app.services.jev_judge_service import OFFICIAL, jev_judge
from app.services.ranker_service import compute_signal_score, derive_canonical_key
from app.services.x_ingestor import x_ingestor


def _extract_bearer_token(request: Request) -> str:
    auth_hdr = (request.headers.get("authorization") or "").strip()
    if auth_hdr.lower().startswith("bearer "):
        tok = auth_hdr[7:].strip()
        if re.match(r"^[A-Za-z0-9._-]+$", tok):
            return tok
    return ""


async def _bind_request_jwt(request: Request) -> None:
    current_user_jwt.set(_extract_bearer_token(request))


router = APIRouter(prefix="/api", tags=["Radar"], dependencies=[Depends(_bind_request_jwt)])

logger = logging.getLogger(__name__)

ALLOWED_MEDIA_HOSTS = (
    "twimg.com",
    "redd.it",
    "redditmedia.com",
    "huggingface.co",
    "hf.space",
    "githubusercontent.com",
    "githubassets.com",
)

VERCEL_VIDEO_CHUNK_BYTES = 3 * 1024 * 1024
_media_client: Optional[httpx.AsyncClient] = None
_media_loop: Optional[asyncio.AbstractEventLoop] = None
_auth_client: Optional[httpx.AsyncClient] = None
_auth_loop: Optional[asyncio.AbstractEventLoop] = None


def _get_media_client() -> httpx.AsyncClient:
    global _media_client, _media_loop
    loop = asyncio.get_running_loop()
    if _media_client is None or _media_client.is_closed or _media_loop is not loop:
        _media_client = httpx.AsyncClient(
            proxy=get_system_proxy(),
            follow_redirects=True,
            timeout=httpx.Timeout(30.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=24, max_connections=48),
        )
        _media_loop = loop
    return _media_client


def _get_auth_client() -> httpx.AsyncClient:
    global _auth_client, _auth_loop
    loop = asyncio.get_running_loop()
    if _auth_client is None or _auth_client.is_closed or _auth_loop is not loop:
        _auth_client = httpx.AsyncClient(
            proxy=get_system_proxy(),
            timeout=httpx.Timeout(12.0, connect=6.0),
            limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
        )
        _auth_loop = loop
    return _auth_client


_verified_admin_tokens: Dict[str, float] = {}


async def _verify_supabase_admin_token(tok: str) -> str:
    now = time.time()
    if _verified_admin_tokens.get(tok, 0.0) > now:
        return "ok"
    sb_url = get_supabase_url()
    pub_key = get_supabase_publishable_key() or get_supabase_server_key()
    if not sb_url or not pub_key:
        return "unavailable"
    resp = await _get_auth_client().get(
        f"{sb_url}/auth/v1/user",
        headers={"apikey": pub_key, "Authorization": f"Bearer {tok}"},
    )
    if resp.status_code != 200:
        _verified_admin_tokens.pop(tok, None)
        return "expired"
    u_obj = resp.json() or {}
    u_email = (u_obj.get("email") or "").lower()
    if u_email != "xr110@viora.local.invalid" or not bool((u_obj.get("app_metadata") or {}).get("radar_admin")):
        return "forbidden"
    _verified_admin_tokens[tok] = now + 300.0
    return "ok"


async def _is_admin_authenticated(request: Request) -> bool:
    expected_pwd = get_admin_password()
    if expected_pwd:
        provided = (request.headers.get("x-admin-password") or "").strip()
        if not provided or not secrets.compare_digest(provided, expected_pwd):
            return False

    if IS_VERCEL or is_supabase_enabled():
        tok = _extract_bearer_token(request) or (current_user_jwt.get() or "").strip()
        if not tok:
            return False
        try:
            status = await _verify_supabase_admin_token(tok)
        except Exception:
            return False
        if status != "ok":
            return False
        current_user_jwt.set(tok)
    return True


async def _require_translate_auth(request: Request) -> None:
    expected_pwd = get_admin_password()
    if expected_pwd:
        provided = (request.headers.get("x-admin-password") or "").strip()
        if not provided or not secrets.compare_digest(provided, expected_pwd):
            raise HTTPException(status_code=401, detail="Admin password required")

    # On Vercel (even when SUPABASE_SECRET_KEY is injected), strictly verify signed-in admin JWT for translation
    if IS_VERCEL or (is_supabase_enabled() and not get_supabase_server_key()):
        tok = _extract_bearer_token(request) or (current_user_jwt.get() or "").strip()
        if not tok:
            raise HTTPException(status_code=401, detail="AUTH_REQUIRED: Admin sign-in required")
        current_user_jwt.set(tok)

        status = await _verify_supabase_admin_token(tok)
        if status == "unavailable":
            raise HTTPException(status_code=503, detail="Auth service unavailable")
        if status == "expired":
            raise HTTPException(status_code=401, detail="AUTH_REQUIRED: Session expired")
        if status == "forbidden":
            raise HTTPException(status_code=403, detail="该账号无管理员权限")


class AuthLoginRequest(BaseModel):
    username: str
    password: str


class AuthRefreshRequest(BaseModel):
    refresh_token: str


class ScanRequest(BaseModel):
    sources: List[str] = Field(
        default_factory=lambda: ["x", "huggingface", "github", "reddit", "hackernews"]
    )
    max_judge: int = Field(default=36, ge=5, le=60)
    translate_model: Optional[str] = None


class StarRequest(BaseModel):
    id: str


class ReadRequest(BaseModel):
    id: str
    is_read: Optional[bool] = None


class TranslateRequest(BaseModel):
    ids: List[str] = Field(default_factory=list)


@router.post("/auth/login")
async def supabase_login(req: AuthLoginRequest) -> Dict[str, Any]:
    sb_url = get_supabase_url()
    pub_key = get_supabase_publishable_key() or get_supabase_server_key()
    if not sb_url or not pub_key:
        raise HTTPException(status_code=503, detail="Auth service unavailable")

    raw_user = (req.username or "").strip().lower()
    if raw_user != "xr110":
        raise HTTPException(status_code=401, detail="账号或密码错误 (Invalid username or password)")
    email = "xr110@viora.local.invalid"
    resp = await _get_auth_client().post(
        f"{sb_url}/auth/v1/token?grant_type=password",
        headers={"apikey": pub_key, "Content-Type": "application/json"},
        json={"email": email, "password": req.password},
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="账号或密码错误 (Invalid username or password)")

    data = resp.json()
    user_obj = data.get("user") or {}
    is_admin = bool((user_obj.get("app_metadata") or {}).get("radar_admin"))
    if not is_admin:
        raise HTTPException(status_code=403, detail="该账号无雷达管理员权限")

    disp_email = user_obj.get("email") or email
    disp_name = disp_email.split("@")[0] if disp_email.endswith("@viora.local.invalid") else disp_email
    # Prime settings & verified token cache immediately using the freshly issued token
    current_user_jwt.set(data["access_token"])
    _verified_admin_tokens[data["access_token"]] = time.time() + 300.0
    await asyncio.to_thread(supabase_store.sync_runtime_settings, True)

    return {
        "ok": True,
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", ""),
        "expires_at": data.get("expires_at", 0),
        "username": disp_name,
    }


@router.post("/auth/refresh")
async def supabase_refresh(req: AuthRefreshRequest) -> Dict[str, Any]:
    sb_url = get_supabase_url()
    pub_key = get_supabase_publishable_key() or get_supabase_server_key()
    if not sb_url or not pub_key or not req.refresh_token:
        raise HTTPException(status_code=401, detail="Refresh unavailable")

    resp = await _get_auth_client().post(
        f"{sb_url}/auth/v1/token?grant_type=refresh_token",
        headers={"apikey": pub_key, "Content-Type": "application/json"},
        json={"refresh_token": req.refresh_token},
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Session expired")
    data = resp.json()
    user_obj = data.get("user") or {}
    disp_email = user_obj.get("email") or ""
    disp_name = disp_email.split("@")[0] if disp_email.endswith("@viora.local.invalid") else disp_email
    return {
        "ok": True,
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", ""),
        "expires_at": data.get("expires_at", 0),
        "username": disp_name,
    }


@router.get("/status")
async def get_status(hours: int = 24) -> Dict[str, Any]:
    await asyncio.to_thread(radar_db.ensure_init)
    data = await asyncio.to_thread(radar_db.query_items, page=1, page_size=1, hours=hours)
    return {
        "ok": True,
        "source_counts": data["source_counts"],
    }


@router.get("/items")
async def list_items(
    source: str = "all",
    category: str = "all",
    playability: str = "all",
    has_video: bool = False,
    starred: bool = False,
    include_noise: bool = False,
    q: str = "",
    sort: str = "combo",
    hours: int = 0,
    page: int = 1,
    page_size: int = 10,
) -> Dict[str, Any]:
    return await asyncio.to_thread(
        radar_db.query_items,
        source=source,
        category=category,
        playability=playability,
        has_video=has_video,
        starred_only=starred,
        include_noise=include_noise,
        q=q,
        sort=sort,
        hours=hours,
        page=page,
        page_size=page_size,
    )


def _digest_platform(src: str) -> str:
    return "x" if src in ("x", "x_home", "x_search") else (src or "other")


def _digest_section_for(item: Dict[str, Any]) -> str:
    cat = item.get("jev_category") or ""
    badge = item.get("source_badge") or ""
    if cat in ("MODEL_WEIGHTS", "IMAGE_VIDEO_AUDIO") or badge == "X 源头大神":
        return "HEADLINE"
    if cat in ("DEEP_INSIGHT", "LOCAL_HACK") or badge in ("HF 每日论文", "HN 深度热议", "X 硬核新知"):
        return "INSIGHT"
    return "BUILDER"


_MODEL_VARIANT_SUFFIX_RE = re.compile(
    r"(?:[-_.]+"
    r"(?:gguf|mlx|fp8|fp4|fp16|bf16|int4|int8|awq|gptq|exl2|nvfp4|nf4|bnb|"
    r"q\d(?:_[a-z0-9]+)?|iq\d(?:_[a-z0-9]+)?|nariq|gsq|rco|preview|instruct|chat|base|it|hf|"
    r"lora|adapter|pi|uncensored|abliterated|distill|distilled|quant|quantized|merged|pruned|"
    r"weights|checkpoint|release|\d+(?:\.\d+)?[bm])"
    r")+$",
    re.IGNORECASE,
)

_MODEL_SLUG_IN_TEXT_RE = re.compile(
    r"\b([a-z][a-z0-9]{1,20}(?:[-_.][a-z0-9]+)+)\b",
    re.IGNORECASE,
)

_MODEL_SPACE_VER_RE = re.compile(
    r"\b([a-z][a-z0-9-]{2,22})\s+(\d+(?:\.\d+){1,2})\b",
    re.IGNORECASE,
)

_ARXIV_ID_RE = re.compile(r"\b(\d{4}\.\d{4,5})\b")

_GENERIC_SLUG_IGNORE = {
    "text-generation",
    "image-to-text",
    "image-text-to-text",
    "image-to-image",
    "image-text-to-video",
    "text-to-video",
    "text-to-image",
    "text-to-speech",
    "depth-estimation",
    "open-source",
    "open-weights",
    "bare-metal",
    "real-time",
    "zero-shot",
    "one-shot",
    "few-shot",
    "self-improvement",
    "post-training",
    "pre-training",
    "fine-tuning",
    "fine-tune",
    "cross-platform",
    "end-to-end",
    "step-by-step",
    "plug-and-play",
    "state-of-the-art",
    "high-resolution",
    "low-latency",
    "multi-modal",
    "multi-agent",
    "long-context",
    "claude-code",
    "gpt-4",
    "gpt-5",
    "gemini-4",
    "gemini-3",
}

_TITLE_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "our", "new", "how", "why", "what", "can", "your", "its", "into", "about",
    "just", "today", "released", "release", "open", "source", "sourced", "model",
    "models", "llm", "llms", "code", "using", "based", "paper", "papers", "agent",
    "agents", "local", "locally", "run", "running", "now", "out", "here", "one",
    "two", "all", "you", "have", "has", "not", "but", "more", "than", "very",
    "make", "making", "build", "building", "show", "announcing", "introducing",
    "first", "time", "video", "image", "audio", "speech", "text", "tool", "tools",
    "free", "fast", "faster", "best", "full", "simple", "guide", "visual",
}


def _normalize_model_slug(raw: str) -> str:
    slug = (raw or "").strip().lower().strip("-_.")
    if not slug:
        return ""
    slug = re.sub(r"[_]+", "-", slug)
    slug = _MODEL_VARIANT_SUFFIX_RE.sub("", slug).strip("-_.")
    if len(slug) < 4 or not re.match(r"^[a-z]{2,}", slug):
        return ""
    if slug in _GENERIC_SLUG_IGNORE:
        return ""
    return slug


def _digest_topic_keys(item: Dict[str, Any]) -> Set[str]:
    """
    Extracts normalized project/model/paper topic keys so multiple quantizations,
    adapters, or cross-platform reposts of the exact same release share at most 1 Top-12 slot.
    """
    keys: Set[str] = set()
    iid = str(item.get("id") or "").strip()
    src = _digest_platform(item.get("source", ""))

    if iid.startswith("gh:") and "/" in iid[3:]:
        keys.add(f"gh:{iid[3:].lower()}")
    elif iid.startswith("hf:model:") and "/" in iid[9:]:
        repo = iid[9:].split("/", 1)[1]
        norm = _normalize_model_slug(repo)
        if norm:
            keys.add(f"model:{norm}")
    elif iid.startswith("hf:paper:"):
        m_arx = _ARXIV_ID_RE.search(iid)
        if m_arx:
            keys.add(f"arxiv:{m_arx.group(1)}")

    urls: List[str] = []
    if item.get("url"):
        urls.append(str(item["url"]))
    for lk in item.get("project_links") or []:
        if isinstance(lk, dict) and lk.get("url"):
            urls.append(str(lk["url"]))

    for u in urls:
        parsed = urlparse(u)
        host = (parsed.hostname or "").lower()
        parts = [p for p in (parsed.path or "").split("/") if p]
        if host in ("github.com", "www.github.com") and len(parts) >= 2:
            repo_key = f"{parts[0]}/{parts[1].removesuffix('.git')}".lower()
            keys.add(f"gh:{repo_key}")
        elif host in ("huggingface.co", "www.huggingface.co"):
            if len(parts) >= 2 and parts[0] == "papers":
                m_arx = _ARXIV_ID_RE.search(parts[1])
                if m_arx:
                    keys.add(f"arxiv:{m_arx.group(1)}")
            elif len(parts) >= 2 and parts[0] not in ("datasets", "spaces", "blog", "docs", "posts"):
                norm = _normalize_model_slug(parts[1])
                if norm:
                    keys.add(f"model:{norm}")
        elif "arxiv.org" in host:
            m_arx = _ARXIV_ID_RE.search(parsed.path or "")
            if m_arx:
                keys.add(f"arxiv:{m_arx.group(1)}")

    # Extract explicit versioned model family slugs from title (skip GitHub descriptions so a repo
    # mentioning "Qwen3-0.6B" in its tagline does not collide with Qwen3-0.6B weight releases).
    raw_title = str(item.get("raw_title") or "")
    if src != "github" and raw_title:
        for m in _MODEL_SLUG_IN_TEXT_RE.finditer(raw_title):
            tok = m.group(1)
            if not re.search(r"\d", tok):
                continue
            norm = _normalize_model_slug(tok)
            if norm and re.search(r"\d", norm):
                keys.add(f"model:{norm}")
        for m in _MODEL_SPACE_VER_RE.finditer(raw_title):
            norm = _normalize_model_slug(f"{m.group(1)}-{m.group(2)}")
            if norm and re.search(r"\d", norm):
                keys.add(f"model:{norm}")

    return keys


def _digest_title_tokens(item: Dict[str, Any]) -> Set[str]:
    title = str(item.get("raw_title") or "").lower()
    if _digest_platform(item.get("source", "")) == "github" and ":" in title:
        title = title.split(":", 1)[1]
    tokens = {
        w
        for w in re.findall(r"[a-z][a-z0-9]{2,}", title)
        if w not in _TITLE_STOPWORDS
    }
    return tokens


def _titles_overlap_same_story(tokens_a: Set[str], tokens_b: Set[str]) -> bool:
    if len(tokens_a) < 4 or len(tokens_b) < 4:
        return False
    inter = len(tokens_a & tokens_b)
    if inter < 4:
        return False
    smaller = min(len(tokens_a), len(tokens_b))
    union = len(tokens_a | tokens_b)
    return (inter / smaller) >= 0.72 or (inter / union) >= 0.55


def _digest_rank_score(item: Dict[str, Any]) -> float:
    sig = float(item.get("signal_score") or 0.0)
    brk = supabase_store._breakout_bonus(item)
    now_ts = int(time.time())
    disc_age_h = max(0.0, (now_ts - int(item.get("discovered_at") or now_ts)) / 3600.0)
    fresh = max(0.0, (4.0 - disc_age_h) * 1.0)
    if item.get("jev_evaluated"):
        j = float(item.get("jev_score") or 0.0)
        hype = float(item.get("jev_hype_prob") or 0.0)
        if j < 46.0:
            return -1.0
        # 46..55 solid items need strong community proof and low hype to earn a Top-12 slot
        if j < 56.0 and (hype >= 45.0 or (sig < 70.0 and brk < 2.5)):
            return -1.0
        # Reject hype clickbait unless Jev >= 70 (true breakthrough) or Jev >= 60 with massive community proof
        if hype >= 72.0 and j < 60.0:
            return -1.0
        if hype >= 72.0 and j < 70.0 and sig < 82.0:
            return -1.0
        cat = item.get("jev_category") or ""
        bonus = 3.5 if item.get("jev_playability") == "READY_NOW" else 0.0
        if cat in ("DEEP_INSIGHT", "MODEL_WEIGHTS"):
            bonus += 2.5
        if _digest_platform(item.get("source", "")) == "hackernews":
            pts = int((item.get("metrics") or {}).get("points") or 0)
            if pts >= 100:
                bonus += 2.5
        if j >= 70.0:
            hype_pen = min(5.0, max(0.0, (hype - 55.0) * 0.20))
        else:
            hype_pen = min(10.0, max(0.0, (hype - 40.0) * 0.30))
        return j * 0.50 + sig * 0.50 + brk + bonus + fresh - hype_pen
    if sig < 66.0:
        return -1.0
    return sig * 0.84 + brk * 0.6 + fresh


def _curate_digest_items(pool: List[Dict[str, Any]], safe_limit: int = 12) -> List[Dict[str, Any]]:
    scored = []
    for it in pool:
        iid = str(it.get("id") or "")
        if iid.startswith("hf:dataset:"):
            continue
        if not settings.HF_INCLUDE_PAPERS and iid.startswith("hf:paper:"):
            continue
        rk = _digest_rank_score(it)
        if rk > 0:
            scored.append((1 if it.get("is_read") else 0, -rk, rk, it))
    # Unread items always curate ahead of already-seen items so clicking '看过' shelves fresh replacements!
    scored.sort(key=lambda tup: (tup[0], tup[1]))

    selected: List[Dict[str, Any]] = []
    seen_ckey: Set[str] = set()
    seen_topics: Set[str] = set()
    selected_title_tokens: List[Set[str]] = []
    plat_counts: Dict[str, int] = {}
    author_counts: Dict[str, int] = {}

    # Pass 1: strict platform diversity (max 3 per platform, max 1 per author, max 1 per project/model topic)
    # Pass 2: relax platform cap to 5 if needed to fill `safe_limit` (still deduplicating topics!)
    for max_per_plat in (3, 5):
        for _, _, rk, it in scored:
            if len(selected) >= safe_limit:
                break
            ckey = it.get("canonical_key") or it.get("id")
            if not ckey or ckey in seen_ckey:
                continue
            plat = _digest_platform(it.get("source", ""))
            author = (it.get("author_handle") or it.get("author") or "").lower()
            if plat_counts.get(plat, 0) >= max_per_plat:
                continue
            if author and author_counts.get(author, 0) >= (2 if max_per_plat > 3 else 1):
                continue
            tkeys = _digest_topic_keys(it)
            if tkeys and (tkeys & seen_topics):
                continue
            ttoks = _digest_title_tokens(it)
            if ttoks and any(_titles_overlap_same_story(ttoks, prev) for prev in selected_title_tokens):
                continue
            seen_ckey.add(ckey)
            seen_topics.update(tkeys)
            if ttoks:
                selected_title_tokens.append(ttoks)
            plat_counts[plat] = plat_counts.get(plat, 0) + 1
            if author:
                author_counts[author] = author_counts.get(author, 0) + 1
            enriched = dict(it)
            enriched["digest_section"] = _digest_section_for(it)
            enriched["digest_rank_score"] = round(rk, 1)
            selected.append(enriched)
        if len(selected) >= safe_limit:
            break

    # Unread items lead #1..#K ordered by composite value; read items (if any needed) sit at bottom.
    selected.sort(key=lambda x: (1 if x.get("is_read") else 0, -x.get("digest_rank_score", 0)))
    for idx, it in enumerate(selected, start=1):
        it["digest_rank"] = idx
    return selected


@router.get("/digest")
async def daily_digest(hours: int = 24, limit: int = 12) -> Dict[str, Any]:
    """
    Curates a cross-source, deduplicated 'Daily Must-Read Top 12' briefing from the past 24h
    (widening to 48h automatically if fewer than `limit` items exist in 24h).
    """
    safe_limit = max(6, min(30, int(limit or 12)))
    used_hours = max(12, int(hours or 24))
    data = await asyncio.to_thread(
        radar_db.query_items, source="all", sort="combo", hours=used_hours, page=1, page_size=100
    )
    pool = list(data.get("items") or [])
    if len(pool) < safe_limit and used_hours < 48:
        used_hours = 48
        data = await asyncio.to_thread(
            radar_db.query_items, source="all", sort="combo", hours=used_hours, page=1, page_size=100
        )
        pool = list(data.get("items") or [])

    selected = _curate_digest_items(pool, safe_limit)
    unread_in_digest = sum(1 for x in selected if not x.get("is_read"))
    return {
        "ok": True,
        "items": selected,
        "total": len(selected),
        "unread_total": unread_in_digest,
        "page": 1,
        "page_size": safe_limit,
        "total_pages": 1,
        "window_hours": used_hours,
        "source_counts": data.get("source_counts", {}),
    }


@router.post("/scan")
async def run_scan(req: ScanRequest, request: Request) -> Dict[str, Any]:
    if is_supabase_enabled() and not has_write_privilege_in_context():
        raise HTTPException(status_code=401, detail="AUTH_REQUIRED: 请先登录管理员账号再执行扫描")

    t_start = time.time()
    # Stay safely under Vercel's 60s maxDuration (leave ~14s headroom for response & cold starts).
    hard_deadline = t_start + (46.0 if IS_VERCEL else 85.0)
    source_timeout = 16.0 if IS_VERCEL else 26.0
    timings: Dict[str, float] = {}
    _last = [t_start]

    def _remaining() -> float:
        return max(0.0, hard_deadline - time.time())

    def _mark(name: str) -> None:
        now = time.time()
        timings[name] = round(now - _last[0], 2)
        _last[0] = now

    async def _bounded(coro: Any, timeout_sec: float, label: str, fallback: Any) -> Any:
        try:
            return await asyncio.wait_for(coro, timeout=max(1.0, timeout_sec))
        except asyncio.TimeoutError:
            logger.warning("scan step %s timed out after %.1fs", label, timeout_sec)
            return fallback
        except Exception as exc:
            logger.warning("scan step %s failed: %s", label, type(exc).__name__)
            return fallback

    enabled = set(req.sources or [])
    tasks: Dict[str, Any] = {}

    # 1) Public sources need no keys: start them immediately (each bounded so one slow API never blocks all).
    if "huggingface" in enabled:
        tasks["huggingface"] = asyncio.create_task(
            _bounded(external_ingestors.fetch_huggingface_trending(limit=26), source_timeout, "huggingface", [])
        )
    if "github" in enabled:
        tasks["github"] = asyncio.create_task(
            _bounded(external_ingestors.fetch_github_surging_repos(days=7, limit=28), source_timeout, "github", [])
        )
    if "reddit" in enabled:
        tasks["reddit"] = asyncio.create_task(
            _bounded(external_ingestors.fetch_reddit_communities(), source_timeout, "reddit", [])
        )
    if "hackernews" in enabled:
        tasks["hackernews"] = asyncio.create_task(
            _bounded(external_ingestors.fetch_hackernews_show_hn(limit=26), source_timeout, "hackernews", [])
        )

    # 2) Meanwhile verify the admin and load keys (X cookies / TypeSafe) from Supabase.
    admin_task = asyncio.create_task(_is_admin_authenticated(request))
    if is_supabase_enabled():
        try:
            await asyncio.wait_for(asyncio.to_thread(supabase_store.sync_runtime_settings, False), timeout=6.0)
        except Exception as exc:
            logger.warning("settings sync failed: %s", type(exc).__name__)
    _mark("load_settings")

    # 3) X personal timelines (For You 2p + Following 2p) + known IDs for 1st-reply link rescue.
    x_on = "x" in enabled and x_ingestor.is_configured()
    if x_on:
        tasks["x_home"] = asyncio.create_task(
            _bounded(x_ingestor.fetch_personal_feeds(pages_for_you=2, pages_following=2), source_timeout, "x_home", [])
        )
        tasks["_known_x"] = asyncio.create_task(
            _bounded(asyncio.to_thread(radar_db.get_known_ids, "x:", 5000), 6.0, "known_x", set())
        )

    fetched_by_source: Dict[str, int] = {}
    all_raw: List[Dict[str, Any]] = []
    known_x: set = set()

    if tasks:
        done_values = await asyncio.gather(*tasks.values(), return_exceptions=True)
        for name, res in zip(tasks.keys(), done_values):
            if name == "_known_x":
                if isinstance(res, set):
                    known_x = res
                continue
            if isinstance(res, list):
                fetched_by_source[name] = len(res)
                all_raw.extend(res)
            else:
                fetched_by_source[name] = 0
    _mark("fetch_sources")

    all_raw.sort(key=lambda x: float(x.get("signal_score", 0.0)), reverse=True)
    rescued_links_count = 0
    if "x" in enabled and x_ingestor.is_configured() and _remaining() >= 22.0:
        fresh_x_raw = [c for c in all_raw if c["id"] not in known_x]
        rescue_budget = min(6.5, _remaining() - 18.0)
        rescued_map = await _bounded(
            x_ingestor.rescue_author_reply_links(fresh_x_raw[:20], max_checks=5),
            rescue_budget,
            "x_reply_rescue",
            {},
        )
        for it in all_raw:
            if it["id"] in rescued_map:
                it["project_links"] = (it.get("project_links") or []) + rescued_map[it["id"]]
                it["canonical_key"] = derive_canonical_key(it["id"], it["project_links"])
                it["signal_score"] = compute_signal_score(it)
                rescued_links_count += len(rescued_map[it["id"]])

    _mark("x_reply_rescue")
    inserted, new_ids = await asyncio.to_thread(radar_db.upsert_raw_items, all_raw)
    new_id_set = set(new_ids)
    _mark("db_upsert")

    judge_limit = req.max_judge
    if IS_VERCEL:
        judge_limit = min(judge_limit, 24 if _remaining() < 26.0 else 28)

    to_judge = await asyncio.to_thread(
        radar_db.get_unevaluated_top,
        limit=judge_limit,
        preferred_sources=list(enabled),
        priority_ids=new_ids,
    )
    _mark("db_pick_queue")
    # README fetch and Jev scoring are pipelined per item with a hard budget that keeps all finished scores.
    jev_budget = max(7.0, min(18.0 if IS_VERCEL else 30.0, _remaining() - 9.0))
    judged_map: Dict[str, Any] = {}
    if to_judge and _remaining() >= 6.0:
        async with evidence_preparer() as prepare:
            judged_map = await jev_judge.evaluate_batch(to_judge, prepare=prepare, budget_sec=jev_budget)
    evidence_attached = sum(1 for it in to_judge if it.get("project_evidence"))
    _mark("evidence_and_jev")
    if judged_map:
        await asyncio.to_thread(radar_db.bulk_update_jev_evaluations, judged_map)
    _mark("db_save_scores")

    official = {iid: r for iid, r in judged_map.items() if r.source == OFFICIAL}
    noise_filtered = 0
    new_judged_count = 0
    for item_id, r in official.items():
        if item_id in new_id_set:
            new_judged_count += 1
        if r.category == "NOISE" or (r.hype_prob >= 75.0 and r.score < 55.0):
            noise_filtered += 1

    is_admin = await admin_task
    zh_distilled_count = 0
    digest_view = await asyncio.to_thread(
        radar_db.query_items, source="all", sort="combo", hours=24, page=1, page_size=90
    )
    # Opportunistic inline translation ONLY when plenty of wall-clock budget remains;
    # the frontend automatically translates any remaining visible unread items right after loadItems().
    if is_admin and _remaining() >= 9.0:
        pool_24 = list(digest_view.get("items") or [])
        digest_top = _curate_digest_items(pool_24, 12)
        untrans_digest = [
            it for it in digest_top if not it.get("is_read") and not (it.get("zh_translated") and it.get("zh_title"))
        ]
        seen_tr_ids = {it["id"] for it in untrans_digest if it.get("id")}

        inline_tr_cap = 12 if IS_VERCEL else 20
        to_translate = list(untrans_digest)[:inline_tr_cap]
        for it in pool_24:
            if len(to_translate) >= inline_tr_cap:
                break
            if (
                it.get("id")
                and it["id"] not in seen_tr_ids
                and not it.get("is_read")
                and not (it.get("zh_translated") and it.get("zh_title"))
            ):
                seen_tr_ids.add(it["id"])
                to_translate.append(it)

        if to_translate:
            ev_by_id = {it["id"]: it["project_evidence"] for it in to_judge if it.get("project_evidence")}
            need_ev = []
            for it in to_translate:
                if it["id"] in ev_by_id:
                    it["project_evidence"] = ev_by_id[it["id"]]
                else:
                    need_ev.append(it)
            if need_ev and _remaining() >= 13.0:
                await _bounded(attach_project_evidence(need_ev), 3.5, "translate_evidence", 0)
            tr_budget = max(5.0, min(11.0 if IS_VERCEL else 22.0, _remaining() - 2.0))
            zh_map = await jev_judge.translate_and_distill_batch(
                to_translate,
                model_override=req.translate_model or "deepseek/deepseek-v4-flash",
                budget_sec=tr_budget,
            )
            if zh_map:
                await asyncio.to_thread(radar_db.bulk_update_translations, zh_map)
                zh_distilled_count = len(zh_map)

    _mark("translate")
    elapsed = round(time.time() - t_start, 1)
    print(f"[scan] total={elapsed}s fetched={len(all_raw)} judged={len(judged_map)} timings={timings}", flush=True)
    return {
        "ok": True,
        "elapsed_sec": elapsed,
        "timings": timings,
        "fetched_by_source": fetched_by_source,
        "total_fetched": len(all_raw),
        "new_inserted": inserted,
        "new_ids": new_ids[:120],
        "rescued_comment_links": rescued_links_count,
        "jev_judged": len(official),
        "jev_heuristic": len(judged_map) - len(official),
        "jev_evidence_attached": evidence_attached,
        "jev_judged_new": new_judged_count,
        "jev_judged_backlog": max(0, len(official) - new_judged_count),
        "noise_filtered": noise_filtered,
        "zh_distilled": zh_distilled_count,
        "admin_auto_translated": bool(is_admin),
        "source_counts": digest_view.get("source_counts", {}),
    }


@router.post("/star")
async def toggle_star_item(req: StarRequest) -> Dict[str, Any]:
    if is_supabase_enabled() and not has_write_privilege_in_context():
        raise HTTPException(status_code=401, detail="AUTH_REQUIRED: 请先登录管理员账号")
    new_state = await asyncio.to_thread(radar_db.toggle_star, req.id)
    return {"ok": new_state is not None, "id": req.id, "starred": new_state}


@router.post("/read")
async def set_item_read_state(req: ReadRequest) -> Dict[str, Any]:
    if is_supabase_enabled() and not has_write_privilege_in_context():
        raise HTTPException(status_code=401, detail="AUTH_REQUIRED: 请先登录管理员账号")
    new_state = await asyncio.to_thread(radar_db.set_read_state, req.id, req.is_read)
    return {"ok": new_state is not None, "id": req.id, "is_read": new_state}


@router.post("/translate", dependencies=[Depends(_require_translate_auth)])
async def manual_translate_items(req: TranslateRequest) -> Dict[str, Any]:
    if is_supabase_enabled():
        await asyncio.to_thread(supabase_store.sync_runtime_settings, False)
    clean_ids = [str(x).strip() for x in (req.ids or []) if str(x).strip()][:24]
    if not clean_ids:
        return {"ok": True, "translated": 0, "results": {}}
    items = await asyncio.to_thread(radar_db.get_items_by_ids, clean_ids)
    if not items:
        return {"ok": True, "translated": 0, "results": {}}

    await attach_project_evidence(items)
    zh_map = await jev_judge.translate_and_distill_batch(
        items, model_override="deepseek/deepseek-v4-flash"
    )
    if zh_map:
        await asyncio.to_thread(radar_db.bulk_update_translations, zh_map)
    results: Dict[str, Any] = {
        item_id: {"zh_title": zt, "zh_highlights": zhl}
        for item_id, (zt, zhl) in zh_map.items()
    }

    return {
        "ok": True,
        "translated": len(results),
        "results": results,
    }


def _clamp_vercel_range(range_hdr: Optional[str], url_path: str) -> Optional[str]:
    if not IS_VERCEL:
        return range_hdr
    is_video = url_path.lower().endswith((".mp4", ".mov", ".webm", ".m4v"))
    if not range_hdr:
        return f"bytes=0-{VERCEL_VIDEO_CHUNK_BYTES - 1}" if is_video else None
    m = re.match(r"^bytes=(\d+)-(\d*)$", range_hdr.strip())
    if not m:
        return range_hdr
    start = int(m.group(1))
    end_str = m.group(2)
    max_end = start + VERCEL_VIDEO_CHUNK_BYTES - 1
    if not end_str:
        return f"bytes={start}-{max_end}"
    end = min(int(end_str), max_end)
    return f"bytes={start}-{end}"


@router.get("/media")
async def proxy_media(url: str, request: Request) -> Response:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not any(
        host == h or host.endswith(f".{h}") for h in ALLOWED_MEDIA_HOSTS
    ):
        raise HTTPException(status_code=400, detail="Unsupported media domain")

    up_headers: Dict[str, str] = {"User-Agent": UA}
    if "twimg.com" in host:
        up_headers["Referer"] = "https://x.com/"
    eff_range = _clamp_vercel_range(request.headers.get("range"), parsed.path or "")
    if eff_range:
        up_headers["Range"] = eff_range

    client = _get_media_client()
    try:
        req_up = client.build_request("GET", url, headers=up_headers)
        resp_up = await client.send(req_up, stream=True)
    except Exception:
        return Response(status_code=502)

    if resp_up.status_code >= 400:
        status_code = resp_up.status_code
        await resp_up.aclose()
        return Response(status_code=status_code)

    cache_hdr = (
        "private, max-age=3600"
        if resp_up.status_code == 206
        else "public, max-age=86400, s-maxage=86400"
    )
    out_headers: Dict[str, str] = {
        "Cache-Control": cache_hdr,
        "Accept-Ranges": resp_up.headers.get("accept-ranges", "bytes"),
    }
    for h_name in ("content-type", "content-length", "content-range"):
        val = resp_up.headers.get(h_name)
        if val:
            out_headers[h_name] = val

    async def _stream():
        try:
            async for chunk in resp_up.aiter_bytes(chunk_size=65536):
                yield chunk
        finally:
            await resp_up.aclose()

    return StreamingResponse(
        _stream(),
        status_code=resp_up.status_code,
        headers=out_headers,
    )
