import asyncio
import datetime
import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.core.config import get_system_proxy, settings
from app.services.ranker_service import (
    AI_HINT_RE,
    REDDIT_CLAUDE_TOOL_RE,
    REDDIT_LOW_SIGNAL_HELP_RE,
    REDDIT_ML_META_GOSSIP_RE,
    REDDIT_NOISE_FLAIR_RE,
    REDDIT_RANT_RE,
    REDDIT_VISUAL_MEDIA_RE,
    classify_project_link,
    compute_signal_score,
    derive_canonical_key,
)

logger = logging.getLogger(__name__)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

_GH_ARTICLE_RE = re.compile(r'<article[^>]*class="[^"]*Box-row[^"]*"[^>]*>(.*?)</article>', re.S)
_GH_H2_HREF_RE = re.compile(r'<h2[^>]*>.*?<a[^>]+href="/([^/]+/[^/"?#\s]+)"', re.S)
_GH_DESC_RE = re.compile(r'<p[^>]*class="[^"]*col-9[^"]*"[^>]*>(.*?)</p>', re.S)
_GH_LANG_RE = re.compile(r'itemprop="programmingLanguage"[^>]*>(.*?)</span>', re.S)
_GH_PERIOD_STARS_RE = re.compile(r'([\d,]+)\s+stars\s+(today|this\s+week|this\s+month)', re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def _parse_int(raw: str) -> int:
    digits = re.sub(r"[^\d]", "", raw or "")
    return int(digits) if digits else 0


def parse_github_trending_html(page_html: str) -> List[Dict[str, Any]]:
    """Parse GitHub /trending HTML into structured repo dicts."""
    out: List[Dict[str, Any]] = []
    for block in _GH_ARTICLE_RE.findall(page_html or ""):
        m_repo = _GH_H2_HREF_RE.search(block)
        if not m_repo:
            continue
        full_name = m_repo.group(1).strip()
        if full_name.count("/") != 1:
            continue

        m_desc = _GH_DESC_RE.search(block)
        desc = html.unescape(_TAG_RE.sub(" ", m_desc.group(1))).strip() if m_desc else ""
        desc = re.sub(r"\s+", " ", desc)

        m_lang = _GH_LANG_RE.search(block)
        lang = html.unescape(_TAG_RE.sub("", m_lang.group(1))).strip() if m_lang else ""

        escaped_repo = re.escape(full_name)
        m_stars = re.search(rf'href="/{escaped_repo}/stargazers"[^>]*>(.*?)</a>', block, re.S)
        m_forks = re.search(rf'href="/{escaped_repo}/forks"[^>]*>(.*?)</a>', block, re.S)
        stars = _parse_int(_TAG_RE.sub("", m_stars.group(1))) if m_stars else 0
        forks = _parse_int(_TAG_RE.sub("", m_forks.group(1))) if m_forks else 0

        m_period = _GH_PERIOD_STARS_RE.search(_TAG_RE.sub(" ", block))
        period_stars = _parse_int(m_period.group(1)) if m_period else 0

        out.append(
            {
                "full_name": full_name,
                "description": desc,
                "language": lang,
                "stars": stars,
                "forks": forks,
                "period_stars": period_stars,
            }
        )
    return out


class ExternalIngestors:
    async def fetch_huggingface_trending(self, limit: int = 26) -> List[Dict[str, Any]]:
        """
        Fetches playable/downloadable HuggingFace Trending Spaces & Models (excluding datasets).
        Academic HF Daily Papers (`api/daily_papers`) are disabled by default via `settings.HF_INCLUDE_PAPERS`.
        """
        proxy = get_system_proxy()
        now = int(time.time())
        papers_out: List[Dict[str, Any]] = []
        repos_out: List[Dict[str, Any]] = []
        include_papers = bool(settings.HF_INCLUDE_PAPERS)

        try:
            async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=8.5) as client:
                if include_papers:
                    r_papers, r_trend = await asyncio.gather(
                        client.get("https://huggingface.co/api/daily_papers?limit=35", headers={"user-agent": UA}),
                        client.get("https://huggingface.co/api/trending?limit=24", headers={"user-agent": UA}),
                        return_exceptions=True,
                    )
                else:
                    r_papers = None
                    r_trend = await client.get("https://huggingface.co/api/trending?limit=35", headers={"user-agent": UA})

                # 1. Daily Papers (optional; off by default)
                if include_papers and r_papers is not None and not isinstance(r_papers, Exception) and r_papers.status_code == 200:
                    raw_papers = r_papers.json()
                    if isinstance(raw_papers, list):
                        for entry in raw_papers:
                            paper = (entry or {}).get("paper") or {}
                            pid = str(paper.get("id") or "").strip()
                            title = str(paper.get("title") or entry.get("title") or "").strip()
                            if not pid or not title:
                                continue
                            upvotes = int(paper.get("upvotes") or 0)
                            num_comments = int(entry.get("numComments") or 0)
                            gh_repo = str(paper.get("githubRepo") or "").strip()
                            proj_page = str(paper.get("projectPage") or "").strip()
                            if upvotes < 3 and not gh_repo:
                                continue

                            summary = str(paper.get("ai_summary") or paper.get("summary") or entry.get("summary") or "").strip()
                            summary = re.sub(r"\s+", " ", summary)
                            org_obj = paper.get("organization") or entry.get("organization") or {}
                            org_name = str(org_obj.get("fullname") or org_obj.get("name") or "").strip()
                            sub_by = paper.get("submittedOnDailyBy") or entry.get("submittedBy") or {}
                            author_name = org_name or str(sub_by.get("fullname") or sub_by.get("name") or "HF Paper")
                            author_handle = str(org_obj.get("name") or sub_by.get("name") or "hf-papers")

                            paper_url = f"https://huggingface.co/papers/{pid}"
                            links: List[Dict[str, str]] = [
                                {"label": f"HF Paper 论文 · {pid}", "url": paper_url, "kind": "paper"}
                            ]
                            for extra_u in (gh_repo, proj_page):
                                if extra_u.startswith(("http://", "https://")):
                                    info = classify_project_link(extra_u)
                                    if info and all(x["url"] != info["url"] for x in links):
                                        links.append(info)

                            thumb = str(entry.get("thumbnail") or "").strip()
                            if not thumb:
                                m_urls = paper.get("mediaUrls") or []
                                if m_urls and str(m_urls[0]).startswith(("http://", "https://")):
                                    thumb = str(m_urls[0])

                            desc_lines = [f"[HF 每日精选论文] {title}"]
                            if org_name:
                                desc_lines.append(f"机构/团队: {org_name} · 社区投票: {upvotes} · 讨论: {num_comments}")
                            else:
                                desc_lines.append(f"社区投票: {upvotes} · 讨论: {num_comments}")
                            if summary:
                                desc_lines.append(summary[:950])

                            it: Dict[str, Any] = {
                                "id": f"hf:paper:{pid}",
                                "source": "huggingface",
                                "source_badge": "HF 每日论文",
                                "author": author_name,
                                "author_handle": author_handle,
                                "author_followers": 0,
                                "raw_title": title[:150],
                                "raw_text": "\n".join(desc_lines),
                                "original_url": paper_url,
                                "project_links": links,
                                "video_url": "",
                                "image_url": thumb if thumb.startswith(("http://", "https://")) else "",
                                "metrics": {"paper_upvotes": upvotes, "likes": upvotes, "comments": num_comments},
                                "created_at_ts": now,
                            }
                            it["canonical_key"] = derive_canonical_key(it["id"], links)
                            it["signal_score"] = compute_signal_score(it)
                            papers_out.append(it)

                        papers_out.sort(
                            key=lambda x: (
                                x["metrics"].get("paper_upvotes", 0) + (8 if any(l["kind"] == "github" for l in x["project_links"]) else 0),
                                x["signal_score"],
                            ),
                            reverse=True,
                        )
                        papers_out = papers_out[:10]

                # 2. Trending Spaces & Models (capped to top 16)
                if not isinstance(r_trend, Exception) and r_trend.status_code == 200:
                    raw_list = r_trend.json().get("recentlyTrending", [])
                    for entry in raw_list:
                        rtype = entry.get("repoType", "model")
                        rdata = entry.get("repoData", {}) or {}
                        repo_id = rdata.get("id") or rdata.get("name")
                        if not repo_id:
                            continue
                        likes = int(rdata.get("likes", 0) or 0)
                        downloads = int(rdata.get("downloads", 0) or 0)
                        if rtype == "dataset":
                            continue

                        author_obj = rdata.get("authorData", {}) or {}
                        author_name = author_obj.get("fullname") or rdata.get("author") or repo_id.split("/")[0]
                        pipeline_tag = rdata.get("pipeline_tag") or rtype

                        if rtype == "space":
                            url = f"https://huggingface.co/spaces/{repo_id}"
                            kind = "hf_space"
                            label = f"HF Space 在线试玩 · {repo_id}"
                            badge = "HF Space 试玩榜"
                        elif rtype == "dataset":
                            url = f"https://huggingface.co/datasets/{repo_id}"
                            kind = "huggingface"
                            label = f"HF Dataset · {repo_id}"
                            badge = "HuggingFace 飙升"
                        else:
                            url = f"https://huggingface.co/{repo_id}"
                            kind = "huggingface"
                            label = f"HF 模型权重 · {repo_id}"
                            badge = "HuggingFace 飙升"

                        desc_parts = [f"[{rtype.upper()} · {pipeline_tag}] {repo_id}"]
                        if rdata.get("shortDescription"):
                            desc_parts.append(str(rdata["shortDescription"]))
                        if downloads:
                            desc_parts.append(f"近期下载量: {downloads:,} · 点赞: {likes:,}")
                        else:
                            desc_parts.append(f"HuggingFace 热度赞: {likes:,}")

                        links = [{"label": label, "url": url, "kind": kind}]
                        it = {
                            "id": f"hf:{rtype}:{repo_id}",
                            "source": "huggingface",
                            "source_badge": badge,
                            "author": author_name,
                            "author_handle": repo_id.split("/")[0],
                            "author_followers": 0,
                            "raw_title": f"{repo_id} ({pipeline_tag})",
                            "raw_text": "\n".join(desc_parts),
                            "original_url": url,
                            "project_links": links,
                            "video_url": "",
                            "image_url": rdata.get("thumbnail") or "",
                            "metrics": {"likes": likes, "downloads": downloads},
                            "created_at_ts": now,
                        }
                        it["canonical_key"] = derive_canonical_key(it["id"], links)
                        it["signal_score"] = compute_signal_score(it)
                        repos_out.append(it)

                    spaces = [x for x in repos_out if x["source_badge"] == "HF Space 试玩榜"]
                    models = [x for x in repos_out if x["source_badge"] != "HF Space 试玩榜"]
                    spaces.sort(key=lambda x: x["signal_score"], reverse=True)
                    models.sort(key=lambda x: x["signal_score"], reverse=True)
                    quota_each = max(4, (limit - len(papers_out)) // 2)
                    repos_out = spaces[:quota_each] + models[: max(4, limit - len(papers_out) - len(spaces[:quota_each]))]
        except Exception as e:
            logger.warning(f"HF Trending/Papers fetch error: {e}")

        combined = papers_out + repos_out
        combined.sort(key=lambda x: x.get("signal_score", 0.0), reverse=True)
        return combined[:limit]

    async def fetch_github_surging_repos(self, days: int = 7, limit: int = 28) -> List[Dict[str, Any]]:
        """
        3-in-1 deduplicated GitHub discovery:
        1) Official GitHub Daily Trending (`since=daily`) — catches ANY repo (old or new) exploding today (+stars today)
        2) Official GitHub Monthly Trending (`since=monthly`) — deduplicated monthly kings (tagged separately if not in daily)
        3) 7-day fresh AI dark-horse search (`created:>7d stars:>30`) — catches niche AI tools before global Trending
        """
        proxy = get_system_proxy()
        now = int(time.time())
        since_date = (datetime.date.today() - datetime.timedelta(days=min(days, 10))).isoformat()
        by_repo: Dict[str, Dict[str, Any]] = {}

        def _build_gh_item(
            full_name: str,
            desc: str,
            lang: str,
            stars: int,
            forks: int,
            badge: str,
            created_ts: int,
            stars_today: int = 0,
            stars_month: int = 0,
            topics: Optional[List[str]] = None,
            homepage: str = "",
        ) -> Dict[str, Any]:
            owner = full_name.split("/")[0]
            html_url = f"https://github.com/{full_name}"
            links = [{"label": f"GitHub · {full_name}", "url": html_url, "kind": "github"}]
            if homepage and homepage.startswith(("http://", "https://")):
                hp_info = classify_project_link(homepage)
                if hp_info and hp_info["url"] != html_url:
                    links.append(hp_info)

            vel_parts = [f"★ {stars:,} Stars"]
            if stars_today > 0:
                vel_parts.append(f"今日暴涨 +{stars_today:,}")
            if stars_month > 0:
                vel_parts.append(f"本月 +{stars_month:,}")
            vel_parts.append(f"Forks: {forks:,}")

            text_lines = [
                f"{full_name} — {desc}" if desc else full_name,
                f"语言: {lang or 'Multi'} · {' · '.join(vel_parts)}",
            ]
            if topics:
                text_lines.append(f"标签: {', '.join(topics[:8])}")

            metrics: Dict[str, Any] = {"stars": stars, "forks": forks}
            if stars_today > 0:
                metrics["stars_today"] = stars_today
            if stars_month > 0:
                metrics["stars_month"] = stars_month

            it: Dict[str, Any] = {
                "id": f"gh:{full_name.lower()}",
                "source": "github",
                "source_badge": badge,
                "author": owner,
                "author_handle": f"@{owner}",
                "author_followers": 0,
                "raw_title": f"{full_name}: {desc[:95]}" if desc else full_name,
                "raw_text": "\n".join(text_lines),
                "original_url": html_url,
                "project_links": links,
                "video_url": "",
                "image_url": "",
                "metrics": metrics,
                "created_at_ts": created_ts,
            }
            it["canonical_key"] = derive_canonical_key(it["id"], links)
            it["signal_score"] = compute_signal_score(it)
            return it

        try:
            ai_q = (
                f"(llm OR agent OR comfyui OR diffusion OR mcp OR skill OR claude OR rag OR tts OR voice OR 3d OR vlm) "
                f"created:>{since_date} stars:>30"
            )
            async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=8.5) as client:
                r_daily, r_monthly, r_search = await asyncio.gather(
                    client.get("https://github.com/trending?since=daily", headers={"user-agent": UA}),
                    client.get("https://github.com/trending?since=monthly", headers={"user-agent": UA}),
                    client.get(
                        "https://api.github.com/search/repositories",
                        params={"q": ai_q, "sort": "stars", "order": "desc", "per_page": 16},
                        headers={"user-agent": UA, "accept": "application/vnd.github+json"},
                    ),
                    return_exceptions=True,
                )

                # 1. Daily Trending (highest freshness priority)
                if not isinstance(r_daily, Exception) and r_daily.status_code == 200:
                    for row in parse_github_trending_html(r_daily.text):
                        fn = row["full_name"]
                        blob = f"{fn} {row['description']} {row['language']}"
                        if not AI_HINT_RE.search(blob):
                            continue
                        key = fn.lower()
                        by_repo[key] = _build_gh_item(
                            fn,
                            row["description"],
                            row["language"],
                            row["stars"],
                            row["forks"],
                            badge="GitHub 今日飙升",
                            created_ts=now,
                            stars_today=row["period_stars"],
                        )

                # 2. Monthly Trending (deduplicated; monthly-only items get 36h-ago timestamp so they enrich 3d/7d/all without flooding 24h)
                if not isinstance(r_monthly, Exception) and r_monthly.status_code == 200:
                    monthly_only_added = 0
                    for row in parse_github_trending_html(r_monthly.text):
                        fn = row["full_name"]
                        blob = f"{fn} {row['description']} {row['language']}"
                        if not AI_HINT_RE.search(blob):
                            continue
                        key = fn.lower()
                        if key in by_repo:
                            existing = by_repo[key]
                            if row["period_stars"] > 0:
                                existing["metrics"]["stars_month"] = row["period_stars"]
                            existing["metrics"]["stars"] = max(existing["metrics"].get("stars", 0), row["stars"])
                            existing["signal_score"] = compute_signal_score(existing)
                        elif monthly_only_added < 10:
                            by_repo[key] = _build_gh_item(
                                fn,
                                row["description"],
                                row["language"],
                                row["stars"],
                                row["forks"],
                                badge="GitHub 月度霸榜",
                                created_ts=now - 36 * 3600,
                                stars_month=row["period_stars"],
                            )
                            monthly_only_added += 1

                # 3. 7-day fresh AI dark horses (deduplicated against daily & monthly)
                if not isinstance(r_search, Exception) and r_search.status_code == 200:
                    fresh_added = 0
                    for repo in r_search.json().get("items", []) or []:
                        fn = (repo.get("full_name") or "").strip()
                        if not fn:
                            continue
                        desc = (repo.get("description") or "").strip()
                        topics = repo.get("topics") or []
                        lang = repo.get("language") or ""
                        if not AI_HINT_RE.search(f"{fn} {desc} {' '.join(topics)}"):
                            continue
                        key = fn.lower()
                        homepage = (repo.get("homepage") or "").strip()
                        if key in by_repo:
                            existing = by_repo[key]
                            if homepage and homepage.startswith(("http://", "https://")):
                                hp_info = classify_project_link(homepage)
                                if hp_info and all(x["url"] != hp_info["url"] for x in existing["project_links"]):
                                    existing["project_links"].append(hp_info)
                        elif fresh_added < 10:
                            by_repo[key] = _build_gh_item(
                                fn,
                                desc,
                                lang,
                                int(repo.get("stargazers_count", 0) or 0),
                                int(repo.get("forks_count", 0) or 0),
                                badge="GitHub 新锐黑马",
                                created_ts=now,
                                topics=topics,
                                homepage=homepage,
                            )
                            fresh_added += 1
        except Exception as e:
            logger.warning(f"GitHub surging fetch error: {e}")

        items = list(by_repo.values())
        items.sort(key=lambda x: (1 if x["source_badge"] == "GitHub 今日飙升" else 0, x.get("signal_score", 0.0)), reverse=True)
        return items[:limit]

    async def fetch_reddit_communities(self) -> List[Dict[str, Any]]:
        """
        Visual / Video / ComfyUI focused Reddit discovery (capped at <=21 total items per scan):
        - r/StableDiffusion (max 9): open-source video/image generation, LoRA, low-VRAM tricks
        - r/comfyui (max 7): ComfyUI workflows & custom nodes
        - r/LocalLLaMA (max 3): ONLY visual/video/image/audio/TTS/background-removal/ComfyUI gems (no pure text LLMs)
        - r/ClaudeAI (max 2): ONLY practical MCP/skill/workflow/tool releases (rants blocked)
        - Extracts native Reddit demo videos (`v.redd.it`) & rescues author 1st-comment GitHub/HF/workflow links.
        """
        items = await self._fetch_reddit_via_arctic_shift(max_total=21)
        if items:
            return items
        return await self._fetch_reddit_via_rss(max_total=16)

    async def _fetch_reddit_via_arctic_shift(self, max_total: int = 21) -> List[Dict[str, Any]]:
        proxy = get_system_proxy()
        # (subreddit, per_sub_cap, min_upvotes_without_repo)
        base_configs: List[Tuple[str, int, int]] = [
            ("StableDiffusion", 9, 14),
            ("comfyui", 7, 10),
            ("LocalLLaMA", 3, 28),
            ("ClaudeAI", 2, 30),
        ]
        if settings.REDDIT_INCLUDE_ML:
            base_configs.append(("MachineLearning", 2, 20))
        sub_configs = tuple(base_configs)
        per_sub_buckets: Dict[str, List[Dict[str, Any]]] = {s: [] for s, _, _ in sub_configs}
        min_upv_map: Dict[str, int] = {s: min_u for s, _, min_u in sub_configs}
        seen_ids: set[str] = set()
        url_re = re.compile(r"https?://[^\s\)\]>\"']+")

        async def _pull_sub(client: httpx.AsyncClient, sub: str) -> Tuple[str, List[Dict[str, Any]]]:
            for attempt in range(2):
                try:
                    resp = await client.get(
                        "https://arctic-shift.photon-reddit.com/api/posts/search",
                        params={"subreddit": sub, "after": "24h", "limit": 100, "sort": "asc"},
                        headers={"user-agent": "AI-Tech-Radar/1.3"},
                    )
                    if resp.status_code == 200:
                        return sub, resp.json().get("data", []) or []
                    if attempt == 0:
                        await asyncio.sleep(0.35)
                except Exception as exc:
                    if attempt == 1:
                        logger.warning(f"Arctic Shift r/{sub} error: {exc}")
            return sub, []

        selected: List[Dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=10.0) as client:
                results = await asyncio.gather(*[_pull_sub(client, s) for s, _, _ in sub_configs])

                for sub, posts in results:
                    min_upv = min_upv_map.get(sub, 15)
                    for post in posts:
                        pid = str(post.get("id") or "").strip()
                        if not pid or pid in seen_ids:
                            continue
                        title = html.unescape(str(post.get("title") or "")).strip()
                        if not title:
                            continue
                        selftext = html.unescape(str(post.get("selftext") or "")).strip()
                        if selftext in ("[removed]", "[deleted]"):
                            continue

                        flair = str(post.get("link_flair_text") or "").strip()
                        if flair and REDDIT_NOISE_FLAIR_RE.search(flair):
                            continue
                        if sub == "LocalLLaMA" and not REDDIT_VISUAL_MEDIA_RE.search(f"{title} {selftext[:400]}"):
                            continue
                        if sub == "MachineLearning" and REDDIT_ML_META_GOSSIP_RE.search(f"{title} {selftext[:200]}"):
                            continue

                        upvotes = int(post.get("score") or 0)
                        num_comments = int(post.get("num_comments") or 0)
                        ext_url = str(post.get("url") or "").strip()

                        candidate_urls: List[str] = []
                        if ext_url.startswith(("http://", "https://")):
                            candidate_urls.append(ext_url)
                        if selftext:
                            candidate_urls.extend(url_re.findall(selftext))

                        links: List[Dict[str, str]] = []
                        seen_u: set[str] = set()
                        for u in candidate_urls:
                            u_clean = u.replace("\\_", "_").rstrip(".,;:!?\\")
                            info = classify_project_link(u_clean)
                            if info and info["url"] not in seen_u:
                                seen_u.add(info["url"])
                                links.append(info)

                        has_repo_or_paper = any(
                            lk["kind"] in ("github", "huggingface", "hf_space", "paper", "platform") for lk in links
                        )
                        if sub == "ClaudeAI":
                            if REDDIT_RANT_RE.search(title):
                                continue
                            if not (has_repo_or_paper or REDDIT_CLAUDE_TOOL_RE.search(f"{title} {selftext[:300]}")):
                                continue

                        repo_floor = 12 if sub in ("LocalLLaMA", "ClaudeAI") else 5
                        if upvotes < min_upv and not (has_repo_or_paper and upvotes >= repo_floor):
                            continue
                        if REDDIT_LOW_SIGNAL_HELP_RE.search(title) and upvotes < 60 and not has_repo_or_paper:
                            continue

                        seen_ids.add(pid)
                        sub_name = str(post.get("subreddit") or sub)
                        author = str(post.get("author") or "redditor").strip()
                        permalink = str(post.get("permalink") or "").strip()
                        post_url = (
                            f"https://www.reddit.com{permalink}"
                            if permalink.startswith("/")
                            else f"https://www.reddit.com/r/{sub_name}/comments/{pid}/"
                        )

                        # Extract native Reddit demo video (v.redd.it fallback MP4)
                        video_url = ""
                        media_candidates: List[Any] = [post.get("secure_media"), post.get("media")]
                        for cp in (post.get("crosspost_parent_list") or [])[:1]:
                            if isinstance(cp, dict):
                                media_candidates.extend([cp.get("secure_media"), cp.get("media")])
                        for mh in media_candidates:
                            if isinstance(mh, dict):
                                rv = mh.get("reddit_video")
                                if isinstance(rv, dict) and rv.get("fallback_url"):
                                    v_raw = html.unescape(str(rv["fallback_url"]).strip())
                                    if v_raw.startswith(("http://", "https://")):
                                        video_url = v_raw
                                        break

                        # Extract preview image, direct i.redd.it image, or gallery media_metadata image
                        img_url = ""
                        preview_imgs = ((post.get("preview") or {}).get("images") or [])
                        if preview_imgs and isinstance(preview_imgs[0], dict):
                            src_url = ((preview_imgs[0].get("source") or {}).get("url") or "").strip()
                            if src_url.startswith(("http://", "https://")):
                                img_url = html.unescape(src_url)
                        if not img_url and ext_url.startswith(("https://i.redd.it/", "https://preview.redd.it/")):
                            img_url = ext_url
                        if not img_url and isinstance(post.get("media_metadata"), dict):
                            for mv in post["media_metadata"].values():
                                if isinstance(mv, dict):
                                    s_u = ((mv.get("s") or {}).get("u") or (mv.get("s") or {}).get("gif") or "").strip()
                                    if s_u.startswith(("http://", "https://")):
                                        img_url = html.unescape(s_u)
                                        break
                        if not img_url:
                            thumb = str(post.get("thumbnail") or "").strip()
                            if thumb.startswith(("http://", "https://")):
                                img_url = html.unescape(thumb)

                        clean_body = re.sub(r"\s+", " ", selftext).strip()
                        full_text = f"{title}\n{clean_body}".strip()[:1800]
                        created_ts = int(post.get("created_utc") or time.time())

                        it: Dict[str, Any] = {
                            "id": f"rd:t3_{pid}",
                            "source": "reddit",
                            "source_badge": f"Reddit r/{sub_name}",
                            "author": author.removeprefix("/u/"),
                            "author_handle": f"/u/{author.removeprefix('/u/')}",
                            "author_followers": 0,
                            "raw_title": title[:140],
                            "raw_text": full_text,
                            "original_url": post_url,
                            "project_links": links,
                            "video_url": video_url,
                            "image_url": img_url,
                            "metrics": {
                                "subreddit": sub_name,
                                "score": upvotes,
                                "likes": upvotes,
                                "comments": num_comments,
                            },
                            "created_at_ts": created_ts,
                        }
                        it["canonical_key"] = derive_canonical_key(it["id"], links)
                        it["signal_score"] = compute_signal_score(it)
                        per_sub_buckets.setdefault(sub, []).append(it)

                # Enforce per-community caps first so comment link rescue only checks surviving top posts
                for sub, cap, _ in sub_configs:
                    bucket = per_sub_buckets.get(sub, [])
                    bucket.sort(key=lambda x: (x.get("signal_score", 0), x["metrics"].get("score", 0)), reverse=True)
                    selected.extend(bucket[:cap])

                # Author 1st-comment link rescue (many r/StableDiffusion & r/comfyui authors post video + links in comment #1)
                rescue_targets = [
                    it
                    for it in selected
                    if it.get("author") not in ("", "[deleted]", "AutoModerator", "redditor")
                    and not any(
                        lk.get("kind") in ("github", "huggingface", "hf_space", "platform")
                        for lk in (it.get("project_links") or [])
                    )
                ][:6]

                if rescue_targets:
                    sem_c = asyncio.Semaphore(4)

                    async def _rescue_rd_comment(item: Dict[str, Any]) -> None:
                        async with sem_c:
                            pid_full = str(item.get("id") or "").removeprefix("rd:")
                            if not pid_full.startswith("t3_"):
                                return
                            try:
                                rc = await client.get(
                                    "https://arctic-shift.photon-reddit.com/api/comments/search",
                                    params={"link_id": pid_full, "author": item["author"], "limit": 8},
                                    headers={"user-agent": "AI-Tech-Radar/1.3"},
                                    timeout=3.5,
                                )
                                if rc.status_code != 200:
                                    return
                                existing_u = {lk["url"] for lk in (item.get("project_links") or []) if lk.get("url")}
                                added = False
                                for cm in rc.json().get("data", []) or []:
                                    body = html.unescape(str(cm.get("body") or ""))
                                    for raw_u in url_re.findall(body):
                                        info = classify_project_link(raw_u.replace("\\_", "_").rstrip(".,;:!?\\"))
                                        if info and info["url"] not in existing_u:
                                            existing_u.add(info["url"])
                                            info["label"] = f"💬评论区抠出 · {info['label']}"
                                            item["project_links"].append(info)
                                            added = True
                                if added:
                                    item["canonical_key"] = derive_canonical_key(item["id"], item["project_links"])
                                    item["signal_score"] = compute_signal_score(item)
                            except Exception:
                                pass

                    try:
                        await asyncio.wait_for(
                            asyncio.gather(*[_rescue_rd_comment(it) for it in rescue_targets]),
                            timeout=4.5,
                        )
                    except asyncio.TimeoutError:
                        pass
        except Exception as e:
            logger.warning(f"Arctic Shift fetch error: {e}")

        selected.sort(key=lambda x: (x.get("signal_score", 0), x.get("created_at_ts", 0)), reverse=True)
        return selected[:max_total]

    async def _fetch_reddit_via_rss(self, max_total: int = 16) -> List[Dict[str, Any]]:
        proxy = get_system_proxy()
        items: List[Dict[str, Any]] = []
        subs_str = "StableDiffusion+comfyui" + ("+MachineLearning" if settings.REDDIT_INCLUDE_ML else "")
        url = f"https://www.reddit.com/r/{subs_str}/top/.rss?t=day&limit=20"
        try:
            async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=5.5) as client:
                resp = await client.get(
                    url,
                    headers={
                        "user-agent": UA,
                        "accept": "application/atom+xml,application/xml,text/xml;q=0.9,*/*;q=0.8",
                    },
                )
                if resp.status_code != 200 or "<entry>" not in resp.text:
                    return []

                ns = {"atom": "http://www.w3.org/2005/Atom", "media": "http://search.yahoo.com/mrss/"}
                root = ET.fromstring(resp.text)
                for rank_idx, entry in enumerate(root.findall("atom:entry", ns)):
                    eid = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
                    title = html.unescape(entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
                    if not title:
                        continue
                    link_el = entry.find("atom:link", ns)
                    post_url = link_el.attrib.get("href", "") if link_el is not None else ""
                    cat_el = entry.find("atom:category", ns)
                    sub = cat_el.attrib.get("term", "Reddit") if cat_el is not None else "Reddit"
                    author_name = (entry.findtext("atom:author/atom:name", default="", namespaces=ns) or "").strip()
                    raw_html = entry.findtext("atom:content", default="", namespaces=ns) or ""
                    unescaped = html.unescape(raw_html)

                    ext_urls = re.findall(r'href=["\'](https?://[^"\']+)["\']', unescaped)
                    links: List[Dict[str, str]] = []
                    seen_u: set[str] = set()
                    for u in ext_urls:
                        info = classify_project_link(u)
                        if info and info["url"] not in seen_u:
                            seen_u.add(info["url"])
                            links.append(info)

                    thumb_el = entry.find("media:thumbnail", ns)
                    img_url = thumb_el.attrib.get("url", "") if thumb_el is not None else ""
                    plain_body = re.sub(r"<[^>]+>", " ", unescaped)
                    plain_body = re.sub(r"\s+", " ", plain_body).strip()
                    plain_body = re.sub(r"submitted by\s+/u/\S+\s*\[link\]\s*\[comments\]", "", plain_body).strip()
                    est_score = max(25, 180 - rank_idx * 6)

                    it: Dict[str, Any] = {
                        "id": f"rd:{eid or hash(post_url)}",
                        "source": "reddit",
                        "source_badge": f"Reddit r/{sub}",
                        "author": author_name.removeprefix("/u/"),
                        "author_handle": author_name,
                        "author_followers": 0,
                        "raw_title": title[:140],
                        "raw_text": f"{title}\n{plain_body}".strip()[:1600],
                        "original_url": post_url,
                        "project_links": links,
                        "video_url": "",
                        "image_url": img_url,
                        "metrics": {"subreddit": sub, "score": est_score},
                        "created_at_ts": int(time.time()),
                    }
                    it["canonical_key"] = derive_canonical_key(it["id"], links)
                    it["signal_score"] = compute_signal_score(it)
                    items.append(it)
        except Exception as e:
            logger.warning(f"Reddit RSS parse error: {e}")
        return items[:max_total]

    async def fetch_hackernews_show_hn(self, limit: int = 26) -> List[Dict[str, Any]]:
        """
        Dual-channel Hacker News discovery (deduplicated by story ID):
        1) `HN 深度热议`: Front-page AI technical essays, engineering blogs & major launches (`story`, points > 65 in 48h)
        2) `HN 极客手搓`: Indie builder `Show HN` AI releases (`show_hn`, points > 14)
        """
        proxy = get_system_proxy()
        now = int(time.time())
        by_id: Dict[str, Dict[str, Any]] = {}

        def _parse_hit(hit: Dict[str, Any], badge: str) -> Optional[Dict[str, Any]]:
            oid = str(hit.get("objectID") or "").strip()
            title = (hit.get("title") or "").strip()
            if not oid or not title:
                return None
            story_text = html.unescape(re.sub(r"<[^>]+>", " ", hit.get("story_text") or "")).strip()
            story_text = re.sub(r"\s+", " ", story_text)
            target_url = (hit.get("url") or "").strip()
            if not AI_HINT_RE.search(f"{title} {story_text} {target_url}"):
                return None

            pts = int(hit.get("points", 0) or 0)
            comments = int(hit.get("num_comments", 0) or 0)
            hn_url = f"https://news.ycombinator.com/item?id={oid}"
            links: List[Dict[str, str]] = []
            if target_url:
                info = classify_project_link(target_url)
                if info:
                    links.append(info)

            is_show = bool(re.match(r"^Show HN:\s*", title, flags=re.IGNORECASE)) or badge == "HN 极客手搓"
            clean_title = re.sub(r"^Show HN:\s*", "", title, flags=re.IGNORECASE).strip()
            eff_badge = "HN 极客手搓" if is_show else badge
            body_summary = story_text[:1100] if story_text else f"Hacker News 热议帖 · ▲ {pts} 赞 · 💬 {comments} 条技术讨论"

            it: Dict[str, Any] = {
                "id": f"hn:{oid}",
                "source": "hackernews",
                "source_badge": eff_badge,
                "author": hit.get("author") or "hacker",
                "author_handle": f"hn/{hit.get('author', '')}",
                "author_followers": 0,
                "raw_title": clean_title[:140],
                "raw_text": f"{title}\n{body_summary}".strip(),
                "original_url": target_url or hn_url,
                "project_links": links,
                "video_url": "",
                "image_url": "",
                "metrics": {"points": pts, "comments": comments, "hn_url": hn_url},
                "created_at_ts": int(hit.get("created_at_i") or now),
            }
            it["canonical_key"] = derive_canonical_key(it["id"], links)
            it["signal_score"] = compute_signal_score(it)
            return it

        try:
            async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=7.5) as client:
                r_top, r_show = await asyncio.gather(
                    client.get(
                        "https://hn.algolia.com/api/v1/search",
                        params={
                            "tags": "story",
                            "numericFilters": f"points>65,created_at_i>{now - 48 * 3600}",
                            "hitsPerPage": 45,
                        },
                        headers={"user-agent": UA},
                    ),
                    client.get(
                        "https://hn.algolia.com/api/v1/search",
                        params={
                            "tags": "show_hn",
                            "numericFilters": f"points>10,created_at_i>{now - 72 * 3600}",
                            "hitsPerPage": 40,
                        },
                        headers={"user-agent": UA},
                    ),
                    return_exceptions=True,
                )

                # Show HN first so `HN 极客手搓` badge wins on overlap, then front-page high-point stories
                if not isinstance(r_show, Exception) and r_show.status_code == 200:
                    for hit in r_show.json().get("hits", []) or []:
                        parsed = _parse_hit(hit, "HN 极客手搓")
                        if parsed:
                            by_id[parsed["id"]] = parsed

                if not isinstance(r_top, Exception) and r_top.status_code == 200:
                    for hit in r_top.json().get("hits", []) or []:
                        parsed = _parse_hit(hit, "HN 深度热议")
                        if parsed and parsed["id"] not in by_id:
                            by_id[parsed["id"]] = parsed
        except Exception as e:
            logger.warning(f"HN fetch error: {e}")

        items = list(by_id.values())
        items.sort(key=lambda x: x.get("signal_score", 0.0), reverse=True)
        return items[:limit]


external_ingestors = ExternalIngestors()
