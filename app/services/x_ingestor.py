import asyncio
import email.utils
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import httpx

from app.core.config import get_system_proxy, settings
from app.services.ranker_service import (
    classify_project_link,
    compute_signal_score,
    derive_canonical_key,
    is_chinese_post,
    is_obvious_spam_or_offtopic,
    needs_reply_link_rescue,
)

logger = logging.getLogger(__name__)

BEARER = "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

DEFAULT_OPS: Dict[str, Tuple[str, List[str]]] = {
    "HomeTimeline": ("KmJCeZ__ef1fNos7tKN_fg", []),
    "HomeLatestTimeline": ("IVA5BUbeYPTrpYekQH7jiA", []),
    "SearchTimeline": ("vLHjqbDv7TPFMBkIIO1nOA", []),
    "TweetDetail": ("dQDdKtt882nl-Km98FJGSQ", []),
}

DEFAULT_FEATURES = {
    "rweb_video_screen_enabled": True,
    "profile_label_improvements_pcf_label_in_post_enabled": True,
    "rweb_tipjar_consumption_enabled": True,
    "responsive_web_graphql_exclude_directive_enabled": True,
    "verified_phone_label_enabled": False,
    "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_timeline_navigation_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
    "premium_content_api_read_enabled": False,
    "communities_web_enable_tweet_community_results_fetch": True,
    "c9s_tweet_anatomy_moderator_badge_enabled": True,
    "responsive_web_grok_analyze_button_fetch_trends_enabled": False,
    "responsive_web_grok_analyze_post_followups_enabled": True,
    "responsive_web_jetfuel_frame": False,
    "responsive_web_grok_share_attachment_enabled": True,
    "articles_preview_enabled": True,
    "responsive_web_edit_tweet_api_enabled": True,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "view_counts_everywhere_api_enabled": True,
    "longform_notetweets_consumption_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True,
    "tweet_awards_web_tipping_enabled": False,
    "responsive_web_grok_show_grok_translated_post": False,
    "responsive_web_grok_analysis_button_from_backend": True,
    "creator_subscriptions_quote_tweet_preview_enabled": False,
    "freedom_of_speech_not_reach_fetch_enabled": True,
    "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "longform_notetweets_rich_text_read_enabled": True,
    "longform_notetweets_inline_media_enabled": True,
    "responsive_web_grok_image_annotation_enabled": True,
    "responsive_web_enhance_cards_enabled": False,
    "rweb_video_timestamps_enabled": True,
}

DEFAULT_FIELD_TOGGLES = {
    "withArticleRichContentState": True,
    "withArticlePlainText": False,
    "withGrokAnalyze": False,
    "withDisallowedReplyControls": False,
}

TARGET_OPS = ("HomeTimeline", "HomeLatestTimeline", "SearchTimeline", "TweetDetail")


class XIngestor:
    def __init__(self) -> None:
        self._ops_cache: Dict[str, Tuple[str, Dict[str, bool]]] = {}
        self._ops_cached_at: float = 0.0
        self._ops_lock = asyncio.Lock()

    def is_configured(self) -> bool:
        return bool((settings.TWITTER_AUTH_TOKEN or "").strip() and (settings.TWITTER_CT0 or "").strip())

    def _cookies(self) -> Dict[str, str]:
        return {
            "auth_token": (settings.TWITTER_AUTH_TOKEN or "").strip(),
            "ct0": (settings.TWITTER_CT0 or "").strip(),
        }

    def _api_headers(self) -> Dict[str, str]:
        return {
            "authorization": f"Bearer {BEARER}",
            "x-csrf-token": (settings.TWITTER_CT0 or "").strip(),
            "x-twitter-auth-type": "OAuth2Session",
            "x-twitter-active-user": "yes",
            "content-type": "application/json",
            "referer": "https://x.com/home",
            "user-agent": UA,
        }

    def _scan_js_for_ops(self, js_text: str) -> None:
        for op in TARGET_OPS:
            # Match full metadata with featureSwitches first
            mo = re.search(
                rf'queryId:"([^"]+)",operationName:"{op}",operationType:"[^"]+",metadata:\{{featureSwitches:\[([^\]]*)\]',
                js_text,
            )
            if mo:
                qid = mo.group(1)
                switches = re.findall(r'"([^"]+)"', mo.group(2))
                feats = dict(DEFAULT_FEATURES)
                for s in switches:
                    feats.setdefault(s, True)
                self._ops_cache[op] = (qid, feats)
                continue
            # Fallback if bundle format omits featureSwitches
            mo_simple = re.search(rf'queryId:"([^"]+)",operationName:"{op}"', js_text)
            if mo_simple and op not in self._ops_cache:
                self._ops_cache[op] = (mo_simple.group(1), dict(DEFAULT_FEATURES))

    async def _ensure_graphql_ops(
        self, client: httpx.AsyncClient, needed_op: Optional[str] = None, force: bool = False
    ) -> None:
        async with self._ops_lock:
            now = time.time()
            if (
                not force
                and self._ops_cache
                and (now - self._ops_cached_at) < 1800
                and (needed_op is None or needed_op in self._ops_cache)
            ):
                return
            try:
                rh = await client.get(
                    "https://x.com/home",
                    cookies=self._cookies(),
                    headers={"user-agent": UA, "accept": "text/html"},
                )
                if rh.status_code != 200:
                    logger.warning(f"x.com/home bundle discovery HTTP {rh.status_code}")
                    return
                page_html = rh.text
                bundle_urls: List[str] = []
                seen_b: Set[str] = set()

                def _push_bundle(u: str) -> None:
                    if u and u not in seen_b:
                        seen_b.add(u)
                        bundle_urls.append(u)

                # 1. Direct script tags (both client-web and x-web bundles)
                for u in re.findall(
                    r"https://abs\.twimg\.com/(?:responsive-web/client-web|x-web)[^\"'\s<>\\]+\.js", page_html
                ):
                    _push_bundle(u)

                # 2. Webpack lazy chunk map for HomeTimeline, Search, TweetDetail / Conversation
                chunk_matches = re.findall(
                    r'([A-Za-z0-9_]+):"(?:shared~|bundle\.)?([^"]*(?:HomeTimeline|Search|TweetDetail|Conversation|Explore)[^"]*)"',
                    page_html,
                )
                # Reconstruct full chunk names carefully from raw `<id>:"<chunk_name>"`
                raw_chunks = re.findall(
                    r'(\d+):"([^"]*(?:HomeTimeline|Search|TweetDetail|Conversation|Explore)[^"]*)"',
                    page_html,
                )
                for cid, cname in raw_chunks[:10]:
                    m_hashes = re.findall(rf'\b{re.escape(cid)}:"([a-f0-9]{{6,12}})"', page_html)
                    if m_hashes:
                        _push_bundle(f"https://abs.twimg.com/responsive-web/client-web/{cname}.{m_hashes[-1]}a.js")

                _ = chunk_matches  # keep lint clean if raw_chunks already covered numeric IDs

                # Fetch discovered JS bundles concurrently (capped at 8)
                resps = await asyncio.gather(
                    *[client.get(b_url, headers={"user-agent": UA}) for b_url in bundle_urls[:8]],
                    return_exceptions=True,
                )
                for rb in resps:
                    if isinstance(rb, Exception) or rb.status_code != 200:
                        continue
                    self._scan_js_for_ops(rb.text)

                if self._ops_cache:
                    self._ops_cached_at = time.time()
                    logger.info(f"X GraphQL ops refreshed: {list(self._ops_cache.keys())}")
            except Exception as e:
                logger.warning(f"GraphQL bundle discovery warning: {e}")

    def _get_op(self, op: str) -> Tuple[str, Dict[str, bool]]:
        if op in self._ops_cache:
            return self._ops_cache[op]
        qid, _ = DEFAULT_OPS[op]
        return qid, dict(DEFAULT_FEATURES)

    @staticmethod
    def _parse_created_ts(created_at: str) -> int:
        if not created_at:
            return int(time.time())
        try:
            dt = email.utils.parsedate_to_datetime(created_at)
            return int(dt.timestamp())
        except Exception:
            return int(time.time())

    @classmethod
    def _extract_media_and_urls(cls, tweet_obj: Dict[str, Any]) -> Tuple[List[Dict[str, str]], str, str]:
        legacy = tweet_obj.get("legacy", {}) or {}
        links: List[Dict[str, str]] = []
        seen_urls: Set[str] = set()

        def _add_url(u: Optional[str]) -> None:
            if not u:
                return
            info = classify_project_link(u)
            if info and info["url"] not in seen_urls:
                seen_urls.add(info["url"])
                links.append(info)

        for u_ent in (legacy.get("entities", {}) or {}).get("urls", []) or []:
            _add_url(u_ent.get("expanded_url") or u_ent.get("url"))

        note_res = (
            tweet_obj.get("note_tweet", {})
            .get("note_tweet_results", {})
            .get("result", {})
        ) or {}
        for u_ent in (note_res.get("entity_set", {}) or {}).get("urls", []) or []:
            _add_url(u_ent.get("expanded_url") or u_ent.get("url"))

        card_legacy = (tweet_obj.get("card", {}) or {}).get("legacy", {}) or {}
        for bv in card_legacy.get("binding_values", []) or []:
            val = (bv.get("value", {}) or {}).get("string_value", "")
            if val and val.startswith(("http://", "https://")):
                _add_url(val)

        video_url = ""
        image_url = ""
        media_list = (legacy.get("extended_entities", {}) or {}).get("media", []) or (
            legacy.get("entities", {}) or {}
        ).get("media", []) or []
        for m in media_list:
            if not image_url and m.get("media_url_https"):
                image_url = m["media_url_https"]
            mtype = m.get("type", "")
            if mtype in ("video", "animated_gif"):
                variants = (m.get("video_info", {}) or {}).get("variants", []) or []
                mp4s = [v for v in variants if v.get("content_type") == "video/mp4" and v.get("url")]
                if mp4s:
                    mp4s.sort(key=lambda v: int(v.get("bitrate", 0) or 0), reverse=True)
                    video_url = mp4s[0]["url"]

        if not image_url:
            for bv in card_legacy.get("binding_values", []) or []:
                img_v = (bv.get("value", {}) or {}).get("image_value", {}) or {}
                if img_v.get("url"):
                    image_url = img_v["url"]
                    break

        return links, video_url, image_url

    @classmethod
    def _parse_tweet_result(cls, raw_res: Dict[str, Any], source: str, badge: str) -> Optional[Dict[str, Any]]:
        if not raw_res:
            return None
        if "tweet" in raw_res:
            raw_res = raw_res["tweet"]
        legacy = raw_res.get("legacy", {})
        if not legacy:
            return None

        if legacy.get("retweeted_status_result"):
            return None

        tid = str(legacy.get("id_str") or raw_res.get("rest_id") or "")
        if not tid:
            return None

        core_user = (raw_res.get("core", {}) or {}).get("user_results", {}).get("result", {}) or {}
        u_leg = core_user.get("legacy", {}) or {}
        u_core = core_user.get("core", {}) or {}
        handle = u_core.get("screen_name") or u_leg.get("screen_name") or "user"
        author_name = u_core.get("name") or u_leg.get("name") or handle
        followers = int(
            (core_user.get("relationship_counts", {}) or {}).get("followers")
            or u_leg.get("followers_count", 0)
            or 0
        )

        note_text = (
            raw_res.get("note_tweet", {})
            .get("note_tweet_results", {})
            .get("result", {})
            .get("text")
        )
        full_text = (note_text or legacy.get("full_text") or "").strip()
        clean_text = re.sub(r"https?://t\.co/[A-Za-z0-9]+", "", full_text).strip()

        if settings.X_EXCLUDE_CHINESE and is_chinese_post(clean_text, legacy.get("lang")):
            return None

        links, video_url, image_url = cls._extract_media_and_urls(raw_res)

        quoted = (raw_res.get("quoted_status_result", {}) or {}).get("result", {})
        if "tweet" in quoted:
            quoted = quoted["tweet"]
        if quoted and quoted.get("legacy"):
            q_note = (
                quoted.get("note_tweet", {})
                .get("note_tweet_results", {})
                .get("result", {})
                .get("text")
            )
            q_text = re.sub(r"https?://t\.co/[A-Za-z0-9]+", "", (q_note or quoted["legacy"].get("full_text") or "")).strip()
            if q_text:
                clean_text = f"{clean_text}\n\n[引用原帖]: {q_text}".strip()
            q_links, q_vid, q_img = cls._extract_media_and_urls(quoted)
            seen = {lk["url"] for lk in links}
            for lk in q_links:
                if lk["url"] not in seen:
                    links.append(lk)
                    seen.add(lk["url"])
            video_url = video_url or q_vid
            image_url = image_url or q_img

        if is_obvious_spam_or_offtopic(clean_text, source):
            return None

        likes = int(legacy.get("favorite_count", 0) or 0)
        bookmarks = int(legacy.get("bookmark_count", 0) or 0)
        retweets = int(legacy.get("retweet_count", 0) or 0)
        views_str = (raw_res.get("views", {}) or {}).get("count")
        views = int(views_str) if views_str and str(views_str).isdigit() else 0

        if quoted and quoted.get("legacy"):
            q_leg = quoted["legacy"]
            q_views_str = (quoted.get("views", {}) or {}).get("count")
            q_views = int(q_views_str) if q_views_str and str(q_views_str).isdigit() else 0
            views = max(views, q_views)
            likes = max(likes, int(q_leg.get("favorite_count", 0) or 0))
            bookmarks = max(bookmarks, int(q_leg.get("bookmark_count", 0) or 0))
            retweets = max(retweets, int(q_leg.get("retweet_count", 0) or 0))

        first_line = clean_text.split("\n")[0].strip()[:110]
        item: Dict[str, Any] = {
            "id": f"x:{tid}",
            "tweet_id": tid,
            "source": source,
            "source_badge": badge,
            "author": author_name,
            "author_handle": f"@{handle}",
            "author_followers": followers,
            "raw_title": first_line,
            "raw_text": clean_text[:2200],
            "original_url": f"https://x.com/{handle}/status/{tid}",
            "project_links": links,
            "video_url": video_url,
            "image_url": image_url,
            "metrics": {
                "likes": likes,
                "bookmarks": bookmarks,
                "retweets": retweets,
                "views": views,
            },
            "created_at_ts": cls._parse_created_ts(legacy.get("created_at", "")),
        }
        item["canonical_key"] = derive_canonical_key(item["id"], links)
        item["signal_score"] = compute_signal_score(item)
        return item

    @classmethod
    def _extract_entries_from_instructions(
        cls, instructions: List[Dict[str, Any]], source: str, badge: str
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        parsed_items: List[Dict[str, Any]] = []
        next_cursor: Optional[str] = None
        for inst in instructions:
            entries = inst.get("entries") or []
            for entry in entries:
                eid = str(entry.get("entryId", ""))
                content = entry.get("content", {}) or {}
                if eid.startswith("cursor-bottom"):
                    next_cursor = content.get("value")
                    continue
                if "promoted" in eid.lower():
                    continue
                item_content = content.get("itemContent", {}) or {}
                if item_content:
                    if item_content.get("promotedMetadata"):
                        continue
                    tr = (item_content.get("tweet_results", {}) or {}).get("result", {})
                    if tr:
                        item = cls._parse_tweet_result(tr, source, badge)
                        if item:
                            parsed_items.append(item)
                # Also extract tweets inside TimelineTimelineModule (e.g. X Search Top / media carousels)
                for sub in content.get("items") or []:
                    sub_ic = ((sub.get("item") or {}).get("itemContent") or {})
                    if sub_ic.get("promotedMetadata"):
                        continue
                    tr = (sub_ic.get("tweet_results", {}) or {}).get("result", {})
                    if tr:
                        item = cls._parse_tweet_result(tr, source, badge)
                        if item:
                            parsed_items.append(item)
        return parsed_items, next_cursor

    async def fetch_personal_feeds(self, pages_for_you: int = 2, pages_following: int = 2) -> List[Dict[str, Any]]:
        if not self.is_configured():
            return []
        proxy = get_system_proxy()
        collected: Dict[str, Dict[str, Any]] = {}
        async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=9.5) as client:
            async def _fetch_feed(op_name: str, pages: int, badge: str) -> None:
                qid, feats = self._get_op(op_name)
                cursor: Optional[str] = None
                for _ in range(pages):
                    variables: Dict[str, Any] = {
                        "count": 40,
                        "includePromotedContent": False,
                        "latestControlAvailable": True,
                        "requestContext": "launch",
                    }
                    if cursor:
                        variables["cursor"] = cursor
                    try:
                        resp = await client.post(
                            f"https://x.com/i/api/graphql/{qid}/{op_name}",
                            json={"variables": variables, "features": feats, "queryId": qid},
                            cookies=self._cookies(),
                            headers=self._api_headers(),
                        )
                        if resp.status_code in (400, 404, 422):
                            await self._ensure_graphql_ops(client, needed_op=op_name, force=True)
                            qid, feats = self._get_op(op_name)
                            resp = await client.post(
                                f"https://x.com/i/api/graphql/{qid}/{op_name}",
                                json={"variables": variables, "features": feats, "queryId": qid},
                                cookies=self._cookies(),
                                headers=self._api_headers(),
                            )
                        if resp.status_code != 200:
                            logger.warning(f"{op_name} HTTP {resp.status_code}")
                            break
                        instructions = (
                            resp.json()
                            .get("data", {})
                            .get("home", {})
                            .get("home_timeline_urt", {})
                            .get("instructions", [])
                        )
                        batch, cursor = self._extract_entries_from_instructions(instructions, "x_home", badge)
                        for b in batch:
                            m = b["metrics"]
                            if m["likes"] >= 8 or m["bookmarks"] >= 3 or b["project_links"] or b["video_url"]:
                                collected[b["id"]] = b
                        if not cursor:
                            break
                    except Exception as e:
                        logger.warning(f"Error fetching {op_name}: {e}")
                        break

            await asyncio.gather(
                _fetch_feed("HomeTimeline", pages_for_you, "X 为你推荐"),
                _fetch_feed("HomeLatestTimeline", pages_following, "X 正在关注"),
            )

        return list(collected.values())

    async def _run_search_queries(
        self, queries: List[Tuple[str, str]], known_x_ids: Set[str]
    ) -> List[Dict[str, Any]]:
        if not self.is_configured() or not queries:
            return []
        proxy = get_system_proxy()
        collected: Dict[str, Dict[str, Any]] = {}
        async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=9.0) as client:
            if "SearchTimeline" not in self._ops_cache:
                await self._ensure_graphql_ops(client, needed_op="SearchTimeline")

            async def _one_query(raw_q: str, badge: str) -> None:
                qid, feats = self._get_op("SearchTimeline")
                eff_q = raw_q
                if settings.X_EXCLUDE_CHINESE and "-lang:zh" not in eff_q and "from:" not in eff_q:
                    eff_q = f"{eff_q} -lang:zh"
                variables = {
                    "rawQuery": eff_q,
                    "count": 25,
                    "querySource": "typed_query",
                    "product": "Top",
                }
                params = {
                    "variables": json.dumps(variables),
                    "features": json.dumps(feats),
                    "fieldToggles": json.dumps(DEFAULT_FIELD_TOGGLES),
                }
                try:
                    resp = await client.get(
                        f"https://x.com/i/api/graphql/{qid}/SearchTimeline",
                        params=params,
                        cookies=self._cookies(),
                        headers=self._api_headers(),
                    )
                    if resp.status_code in (400, 404, 422):
                        await self._ensure_graphql_ops(client, needed_op="SearchTimeline", force=True)
                        qid, feats = self._get_op("SearchTimeline")
                        params["features"] = json.dumps(feats)
                        resp = await client.get(
                            f"https://x.com/i/api/graphql/{qid}/SearchTimeline",
                            params=params,
                            cookies=self._cookies(),
                            headers=self._api_headers(),
                        )
                    if resp.status_code != 200:
                        logger.warning(f"SearchTimeline ({badge}) HTTP {resp.status_code}: {resp.text[:160]}")
                        return
                    payload = resp.json()
                    instructions = (
                        (payload.get("data") or {})
                        .get("search_by_raw_query", {})
                        .get("search_timeline", {})
                        .get("timeline", {})
                        .get("instructions", [])
                    )
                    batch, _ = self._extract_entries_from_instructions(instructions, "x_search", badge)
                    for b in batch:
                        if b["id"] not in known_x_ids:
                            # Keep X 源头大神 badge if an item matches multiple streams
                            prev = collected.get(b["id"])
                            if prev and prev.get("source_badge") == "X 源头大神":
                                continue
                            collected[b["id"]] = b
                except Exception as e:
                    logger.warning(f"X search warning ({badge}): {e}")

            await asyncio.gather(*[_one_query(rq, bg) for rq, bg in queries])
        return list(collected.values())

    def _build_vip_queries(self) -> List[Tuple[str, str]]:
        handles = [
            h.strip().lstrip("@")
            for h in (settings.X_VIP_ACCOUNTS or "").split(",")
            if re.match(r"^[A-Za-z0-9_]{1,30}$", h.strip().lstrip("@"))
        ]
        out: List[Tuple[str, str]] = []
        # Split into compact chunks of 8 handles so X search query length stays well below limits
        for idx in range(0, len(handles), 8):
            group = handles[idx : idx + 8]
            if group:
                from_clause = " OR ".join(f"from:{h}" for h in group)
                out.append((f"({from_clause}) min_faves:30 within_time:48h -is:retweet -filter:replies", "X 源头大神"))
        return out

    async def fetch_open_launches(self) -> List[Dict[str, Any]]:
        queries: List[Tuple[str, str]] = [
            (
                '("github.com" OR "huggingface.co" OR "open weights" OR comfyui OR gguf OR mcp) min_faves:80 within_time:48h -is:retweet -filter:replies -"bookmark this" -"10 repos"',
                "X 开源高热",
            ),
            (
                '("technical report" OR "arxiv.org" OR "post-training" OR "we trained" OR "benchmark" OR "architecture") (llm OR agent OR model OR vlm OR rlhf OR gpu) min_faves:120 within_time:48h -is:retweet -filter:replies -"giveaway"',
                "X 硬核新知",
            ),
            *self._build_vip_queries(),
        ]
        return await self._run_search_queries(queries, set())

    async def fetch_reverse_hot_terms(
        self, hot_terms: List[str], known_x_ids: Set[str]
    ) -> List[Dict[str, Any]]:
        clean_terms: List[str] = []
        for t in hot_terms:
            slug = t.split("/")[-1].strip()
            if 4 <= len(slug) <= 28 and re.match(r"^[A-Za-z0-9._-]+$", slug):
                clean_terms.append(f'"{slug}"')
            if len(clean_terms) >= 4:
                break
        if not clean_terms:
            return []
        return await self._run_search_queries(
            [(f"({' OR '.join(clean_terms)}) min_faves:15 -is:retweet -filter:replies", "X 热榜联动")],
            known_x_ids,
        )

    async def fetch_broad_launches_and_reverse_terms(
        self, hot_terms: List[str], known_x_ids: Set[str]
    ) -> List[Dict[str, Any]]:
        open_res, rev_res = await asyncio.gather(
            self.fetch_open_launches(),
            self.fetch_reverse_hot_terms(hot_terms, known_x_ids),
        )
        merged = {it["id"]: it for it in [*open_res, *rev_res] if it["id"] not in known_x_ids}
        return list(merged.values())

    async def rescue_author_reply_links(
        self, candidates: List[Dict[str, Any]], max_checks: int = 6
    ) -> Dict[str, List[Dict[str, str]]]:
        """
        Penetrates 'Links in first comment 👇' on X:
        Fetches TweetDetail for top candidates missing direct links and extracts URLs posted by the author in replies.
        """
        if not self.is_configured():
            return {}
        targets = [
            c
            for c in candidates
            if c.get("source", "").startswith("x_")
            and needs_reply_link_rescue(c.get("raw_text", ""), c.get("project_links", []))
        ][:max_checks]
        if not targets:
            return {}

        proxy = get_system_proxy()
        rescued: Dict[str, List[Dict[str, str]]] = {}
        sem = asyncio.Semaphore(6)
        async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, timeout=6.5) as client:
            if "TweetDetail" not in self._ops_cache:
                await self._ensure_graphql_ops(client, needed_op="TweetDetail")

            async def _rescue_one(item: Dict[str, Any]) -> None:
                async with sem:
                    qid, feats = self._get_op("TweetDetail")
                    tid = item.get("tweet_id") or item["id"].removeprefix("x:")
                    author_handle = (item.get("author_handle") or "").lstrip("@").lower()
                    variables = {
                        "focalTweetId": tid,
                        "with_rux_injections": False,
                        "rankingMode": "Relevance",
                        "includePromotedContent": False,
                        "withCommunity": True,
                        "withQuickPromoteEligibilityTweetFields": True,
                        "withBirdwatchNotes": True,
                        "withVoice": True,
                    }
                    params = {
                        "variables": json.dumps(variables),
                        "features": json.dumps(feats),
                        "fieldToggles": json.dumps(DEFAULT_FIELD_TOGGLES),
                    }
                    try:
                        resp = await client.get(
                            f"https://x.com/i/api/graphql/{qid}/TweetDetail",
                            params=params,
                            cookies=self._cookies(),
                            headers=self._api_headers(),
                        )
                        if resp.status_code in (400, 404, 422):
                            await self._ensure_graphql_ops(client, needed_op="TweetDetail", force=True)
                            qid, feats = self._get_op("TweetDetail")
                            params["features"] = json.dumps(feats)
                            resp = await client.get(
                                f"https://x.com/i/api/graphql/{qid}/TweetDetail",
                                params=params,
                                cookies=self._cookies(),
                                headers=self._api_headers(),
                            )
                        if resp.status_code != 200:
                            logger.debug(f"TweetDetail HTTP {resp.status_code} for {tid}")
                            return
                        instructions = (
                            (resp.json().get("data") or {})
                            .get("threaded_conversation_with_injections_v2", {})
                            .get("instructions", [])
                        )
                        found_links: List[Dict[str, str]] = []
                        seen_u: Set[str] = set()
                        for inst in instructions:
                            for entry in inst.get("entries") or []:
                                sub_items = (entry.get("content", {}) or {}).get("items") or []
                                for sub in sub_items:
                                    tr = (
                                        (sub.get("item", {}) or {})
                                        .get("itemContent", {})
                                        .get("tweet_results", {})
                                        .get("result", {})
                                    )
                                    if "tweet" in tr:
                                        tr = tr["tweet"]
                                    if not tr:
                                        continue
                                    u_res = (tr.get("core", {}) or {}).get("user_results", {}).get("result", {}) or {}
                                    r_handle = (
                                        (u_res.get("core", {}) or {}).get("screen_name")
                                        or (u_res.get("legacy", {}) or {}).get("screen_name")
                                        or ""
                                    ).lower()
                                    lks, _, _ = self._extract_media_and_urls(tr)
                                    for lk in lks:
                                        if r_handle == author_handle or lk.get("kind") in (
                                            "github",
                                            "huggingface",
                                            "hf_space",
                                        ):
                                            if lk["url"] not in seen_u:
                                                seen_u.add(lk["url"])
                                                lk["label"] = f"💬评论区抠出 · {lk['label']}"
                                                found_links.append(lk)
                        if found_links:
                            rescued[item["id"]] = found_links
                    except Exception as e:
                        logger.debug(f"TweetDetail rescue skipped for {tid}: {e}")

            await asyncio.gather(*[_rescue_one(it) for it in targets])

        return rescued


x_ingestor = XIngestor()
