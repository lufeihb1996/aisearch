import json
import logging
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import httpx

from app.core.config import (
    apply_runtime_overrides,
    current_user_jwt,
    get_supabase_publishable_key,
    get_supabase_server_key,
    get_supabase_url,
    get_system_proxy,
    settings,
)

logger = logging.getLogger(__name__)


class SupabaseRadarStore:
    """
    Zero-env-config Supabase client (matching MOSS_Krea_Studio pattern):
    - Public feed queries run directly with bundled `publishableKey` (`sb_publishable_...`).
    - Owner actions & secret `radar_settings` sync use either the signed-in owner's Supabase Auth JWT
      (`Authorization: Bearer <user_jwt>`) enforced by Postgres RLS (`app_metadata.radar_admin`),
      or `SUPABASE_SECRET_KEY` / `SUPABASE_SERVICE_ROLE_KEY` if configured.
    """

    def __init__(self) -> None:
        self._client: Optional[httpx.Client] = None
        self._settings_synced_at: float = 0.0

    def _get_client(self) -> httpx.Client:
        if self._client is None or self._client.is_closed:
            self._client = httpx.Client(
                proxy=get_system_proxy(),
                timeout=httpx.Timeout(25.0, connect=8.0),
                limits=httpx.Limits(max_keepalive_connections=16, max_connections=32),
            )
        return self._client

    @staticmethod
    def _headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        srv_key = get_supabase_server_key()
        pub_key = get_supabase_publishable_key()
        user_jwt = (current_user_jwt.get() or "").strip()

        if srv_key:
            hdrs = {
                "apikey": srv_key,
                "Authorization": f"Bearer {srv_key}",
                "Content-Type": "application/json",
            }
        else:
            hdrs = {
                "apikey": pub_key,
                "Content-Type": "application/json",
            }
            if user_jwt:
                hdrs["Authorization"] = f"Bearer {user_jwt}"

        if extra:
            hdrs.update(extra)
        return hdrs

    @staticmethod
    def _rest_url(path: str) -> str:
        return f"{get_supabase_url()}/rest/v1/{path.lstrip('/')}"

    @staticmethod
    def _normalize_row(d: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(d)
        for jcol, default in (
            ("sources_merged", []),
            ("zh_highlights", []),
            ("project_links", []),
            ("metrics", {}),
        ):
            val = out.get(jcol)
            if isinstance(val, str):
                try:
                    out[jcol] = json.loads(val)
                except Exception:
                    out[jcol] = default
            elif val is None:
                out[jcol] = default
        m = out.get("metrics") if isinstance(out.get("metrics"), dict) else {}
        out["is_read"] = 1 if m.get("is_read") else 0
        out["read_at"] = int(m.get("read_at") or 0)
        return out

    def sync_runtime_settings(self, force: bool = False) -> Dict[str, str]:
        # Only attempt reading protected `radar_settings` when authenticated as admin or using server key
        if not get_supabase_server_key() and not current_user_jwt.get():
            return {}
        now = time.time()
        if not force and (now - self._settings_synced_at) < 300.0:
            return {}
        try:
            resp = self._get_client().get(
                self._rest_url("radar_settings"),
                params={"select": "key,value"},
                headers=self._headers(),
            )
            if resp.status_code == 200:
                rows = resp.json() or []
                kv = {r["key"]: r["value"] for r in rows if r.get("key") and r.get("value")}
                if kv:
                    apply_runtime_overrides(kv)
                    self._settings_synced_at = now
                return kv
        except Exception as e:
            logger.warning(f"Supabase runtime settings sync skipped: {e}")
        return {}

    def save_runtime_settings(self, kv: Dict[str, str]) -> None:
        clean_rows = [
            {"key": k, "value": v.strip()}
            for k, v in kv.items()
            if k and v and v.strip()
        ]
        if not clean_rows:
            return
        resp = self._get_client().post(
            self._rest_url("radar_settings"),
            params={"on_conflict": "key"},
            headers=self._headers({"Prefer": "resolution=merge-duplicates,return=minimal"}),
            json=clean_rows,
        )
        resp.raise_for_status()
        apply_runtime_overrides({r["key"]: r["value"] for r in clean_rows})
        self._settings_synced_at = time.time()

    def ensure_init(self) -> None:
        self.sync_runtime_settings(force=False)

    def get_known_ids(self, prefix: Optional[str] = None, limit: int = 5000) -> Set[str]:
        params: Dict[str, Any] = {
            "select": "id",
            "order": "discovered_at.desc",
            "limit": str(min(max(1, limit), 5000)),
        }
        if prefix:
            params["id"] = f"like.{prefix}*"
        resp = self._get_client().get(
            self._rest_url("radar_items"),
            params=params,
            headers=self._headers(),
        )
        resp.raise_for_status()
        return {row["id"] for row in (resp.json() or []) if row.get("id")}

    def upsert_raw_items(self, items: List[Dict[str, Any]]) -> Tuple[int, List[str]]:
        if not items:
            return 0, []
        resp = self._get_client().post(
            self._rest_url("rpc/radar_upsert_items"),
            headers=self._headers(),
            json={"p_items": items},
        )
        resp.raise_for_status()
        data = resp.json() or {}
        return int(data.get("inserted", 0)), list(data.get("new_ids") or [])

    @staticmethod
    def _balance_unevaluated_by_subchannel(
        rows: List[Dict[str, Any]],
        limit: int,
        priority_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Sub-channel round-robin so high-download HF models or link-heavy posts never starve
        `HF 每日论文`, `HF Space 试玩榜`, `GitHub 月度霸榜`, `HN 深度热议`, or `r/LocalLLaMA`.
        """
        target = max(1, int(limit or 26))
        prio_set = {pid for pid in (priority_ids or []) if pid}

        buckets: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            iid = str(r.get("id") or "")
            if not iid or iid.startswith("hf:dataset:"):
                continue
            if not settings.HF_INCLUDE_PAPERS and iid.startswith("hf:paper:"):
                continue
            badge = (r.get("source_badge") or r.get("source") or "other").strip()
            buckets.setdefault(badge, []).append(r)

        if not buckets:
            return []

        for badge_items in buckets.values():
            badge_items.sort(
                key=lambda x: (
                    0 if x.get("id") in prio_set else 1,
                    -float(x.get("signal_score") or 0.0),
                    -int(x.get("created_at_ts") or 0),
                )
            )

        # Higher-knowledge / primary discovery channels get 2 seats per wave; supplementary get 1.
        high_quota_badges = {
            "HF 每日论文",
            "HuggingFace 飙升",
            "HF Space 试玩榜",
            "HN 深度热议",
            "HN 极客手搓",
            "GitHub 今日飙升",
            "GitHub 新锐黑马",
            "GitHub 暴涨新库",
            "Reddit r/StableDiffusion",
            "Reddit r/comfyui",
            "Reddit r/LocalLLaMA",
            "Reddit r/ClaudeAI",
            "X 为你推荐",
        }
        ordered_badges = sorted(
            buckets.keys(),
            key=lambda b: (
                0 if any(it.get("id") in prio_set for it in buckets[b]) else 1,
                0 if b in high_quota_badges else 1,
                -float(buckets[b][0].get("signal_score") or 0.0),
            ),
        )

        selected: List[Dict[str, Any]] = []
        cursors: Dict[str, int] = {b: 0 for b in ordered_badges}
        while len(selected) < target:
            progressed = False
            for b in ordered_badges:
                quota = 2 if b in high_quota_badges else 1
                items_b = buckets[b]
                cur = cursors[b]
                take = 0
                while cur < len(items_b) and take < quota and len(selected) < target:
                    selected.append(items_b[cur])
                    cur += 1
                    take += 1
                    progressed = True
                cursors[b] = cur
                if len(selected) >= target:
                    break
            if not progressed:
                break

        return selected

    def get_unevaluated_top(
        self,
        limit: int = 28,
        preferred_sources: Optional[List[str]] = None,
        priority_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        safe_limit = max(1, int(limit or 28))
        pool_limit = min(100, max(safe_limit * 3, 90))
        clean_prio = [pid for pid in (priority_ids or []) if pid][:300]
        resp = self._get_client().post(
            self._rest_url("rpc/radar_get_unevaluated_top"),
            headers=self._headers(),
            json={
                "p_limit": pool_limit,
                "p_sources": list(preferred_sources) if preferred_sources else None,
                "p_priority_ids": clean_prio if clean_prio else None,
                "p_min_signal": float(settings.JEV_MIN_SIGNAL),
                "p_max_age_hours": int(settings.JEV_MAX_AGE_HOURS),
            },
        )
        resp.raise_for_status()
        normalized = [self._normalize_row(r) for r in (resp.json() or [])]
        return self._balance_unevaluated_by_subchannel(normalized, safe_limit, clean_prio)

    def get_untranslated_approved(
        self,
        limit: int = 16,
        preferred_sources: Optional[List[str]] = None,
        min_jev_score: float = 70.0,
        priority_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        expanded: List[str] = []
        for s in (preferred_sources or []):
            if s == "x":
                expanded.extend(["x_home", "x_search"])
            elif s:
                expanded.append(s)

        base_filters: Dict[str, str] = {
            "select": "*",
            "jev_evaluated": "eq.1",
            "jev_category": "neq.NOISE",
            "jev_hype_prob": "lt.72",
            "jev_score": f"gte.{round(float(min_jev_score), 1)}",
            "zh_translated": "eq.0",
            "order": "jev_score.desc,signal_score.desc",
        }
        if expanded:
            quoted = ",".join(f'"{x}"' for x in expanded)
            base_filters["source"] = f"in.({quoted})"

        collected: List[Dict[str, Any]] = []
        seen_ids: Set[str] = set()
        clean_prio = [str(x).strip() for x in (priority_ids or []) if str(x).strip()][:100]

        if clean_prio:
            escaped = ",".join('"' + x.replace('"', '\\"') + '"' for x in clean_prio)
            prio_params = dict(base_filters)
            prio_params["id"] = f"in.({escaped})"
            prio_params["limit"] = str(limit)
            resp_p = self._get_client().get(
                self._rest_url("radar_items"),
                params=prio_params,
                headers=self._headers(),
            )
            resp_p.raise_for_status()
            for r in (resp_p.json() or []):
                nr = self._normalize_row(r)
                if nr.get("id") and nr["id"] not in seen_ids:
                    seen_ids.add(nr["id"])
                    collected.append(nr)

        if len(collected) < limit:
            fill_params = dict(base_filters)
            fill_params["limit"] = str(limit)
            resp = self._get_client().get(
                self._rest_url("radar_items"),
                params=fill_params,
                headers=self._headers(),
            )
            resp.raise_for_status()
            for r in (resp.json() or []):
                if len(collected) >= limit:
                    break
                nr = self._normalize_row(r)
                if nr.get("id") and nr["id"] not in seen_ids:
                    seen_ids.add(nr["id"])
                    collected.append(nr)

        return collected[:limit]

    def get_items_by_ids(self, item_ids: List[str]) -> List[Dict[str, Any]]:
        clean = [str(i).strip() for i in (item_ids or []) if str(i).strip()]
        if not clean:
            return []
        escaped = ",".join('"' + x.replace('"', '\\"') + '"' for x in clean)
        resp = self._get_client().get(
            self._rest_url("radar_items"),
            params={"select": "*", "id": f"in.({escaped})"},
            headers=self._headers(),
        )
        resp.raise_for_status()
        return [self._normalize_row(r) for r in (resp.json() or [])]

    def bulk_update_jev_evaluations(self, judged_map: Dict[str, Any]) -> None:
        """judged_map values: JevResult(category, playability, score, hype_prob, source)."""
        if not judged_map:
            return
        payload = [
            {
                "id": item_id,
                "category": r.category,
                "playability": r.playability,
                "score": round(float(r.score), 1),
                "hype_prob": round(float(r.hype_prob), 1),
                "evaluation_source": r.source,
            }
            for item_id, r in judged_map.items()
        ]
        resp = self._get_client().post(
            self._rest_url("rpc/radar_bulk_update_jev"),
            headers=self._headers(),
            json={"p_evals": payload},
        )
        resp.raise_for_status()

    def update_translation(self, item_id: str, zh_title: str, zh_highlights: List[str]) -> None:
        resp = self._get_client().patch(
            self._rest_url("radar_items"),
            params={"id": f"eq.{item_id}"},
            headers=self._headers({"Prefer": "return=minimal"}),
            json={
                "zh_title": zh_title,
                "zh_highlights": zh_highlights,
                "zh_translated": 1,
            },
        )
        resp.raise_for_status()

    def bulk_update_translations(
        self, zh_map: Dict[str, Tuple[str, List[str]]]
    ) -> None:
        if not zh_map:
            return
        payload = [
            {
                "id": item_id,
                "zh_title": zt,
                "zh_highlights": zhl,
            }
            for item_id, (zt, zhl) in zh_map.items()
            if item_id and zt
        ]
        if not payload:
            return
        resp = self._get_client().post(
            self._rest_url("rpc/radar_bulk_update_translations"),
            headers=self._headers(),
            json={"p_translations": payload},
        )
        resp.raise_for_status()

    def update_project_links(self, item_id: str, links: List[Dict[str, str]]) -> None:
        rows = self.get_items_by_ids([item_id])
        if not rows:
            return
        existing = list(rows[0].get("project_links") or [])
        seen = {x.get("url") for x in existing if isinstance(x, dict)}
        for lk in links:
            if lk.get("url") and lk["url"] not in seen:
                existing.append(lk)
                seen.add(lk["url"])
        resp = self._get_client().patch(
            self._rest_url("radar_items"),
            params={"id": f"eq.{item_id}"},
            headers=self._headers({"Prefer": "return=minimal"}),
            json={"project_links": existing},
        )
        resp.raise_for_status()

    def toggle_star(self, item_id: str) -> Optional[int]:
        rows = self.get_items_by_ids([item_id])
        if not rows:
            return None
        new_val = 0 if rows[0].get("starred") else 1
        resp = self._get_client().patch(
            self._rest_url("radar_items"),
            params={"id": f"eq.{item_id}"},
            headers=self._headers({"Prefer": "return=minimal"}),
            json={"starred": new_val},
        )
        resp.raise_for_status()
        return new_val

    def set_read_state(self, item_id: str, is_read: Optional[bool] = None) -> Optional[int]:
        rows = self.get_items_by_ids([item_id])
        if not rows:
            return None
        cur_metrics = dict(rows[0].get("metrics") or {})
        cur_read = 1 if cur_metrics.get("is_read") else 0
        new_val = (1 if is_read else 0) if is_read is not None else (0 if cur_read else 1)
        cur_metrics["is_read"] = new_val
        cur_metrics["read_at"] = int(time.time()) if new_val else 0
        resp = self._get_client().patch(
            self._rest_url("radar_items"),
            params={"id": f"eq.{item_id}"},
            headers=self._headers({"Prefer": "return=minimal"}),
            json={"metrics": cur_metrics},
        )
        resp.raise_for_status()
        return new_val

    @staticmethod
    def _breakout_bonus(r: Dict[str, Any]) -> float:
        """
        Extra boost (0..+8.5) for genuine breakout viral hits across all 5 platforms,
        damped if Jev flags hype/clickbait.
        """
        m = r.get("metrics") if isinstance(r.get("metrics"), dict) else {}
        src = str(r.get("source") or "")
        bonus = 0.0

        if src in ("x", "x_home", "x_search"):
            views = int(m.get("views") or 0)
            bm = int(m.get("bookmarks") or 0)
            likes = int(m.get("likes") or 0)
            if views >= 500_000 or bm >= 1000:
                bonus = 8.5
            elif views >= 200_000 or bm >= 350 or likes >= 2000:
                bonus = 6.0
            elif views >= 80_000 or bm >= 150:
                bonus = 3.0
        elif src == "github":
            st_today = int(m.get("stars_today") or 0)
            stars = int(m.get("stars") or 0)
            if st_today >= 500 or stars >= 10_000:
                bonus = 8.0
            elif st_today >= 200 or stars >= 3000:
                bonus = 5.5
            elif st_today >= 80 or stars >= 1000:
                bonus = 3.0
        elif src == "huggingface":
            upv = int(m.get("paper_upvotes") or 0)
            likes = int(m.get("likes") or 0)
            dl = int(m.get("downloads") or 0)
            if upv >= 50 or likes >= 500 or dl >= 200_000:
                bonus = 7.5
            elif upv >= 25 or likes >= 200 or dl >= 50_000:
                bonus = 5.0
            elif upv >= 12 or likes >= 80:
                bonus = 2.5
        elif src == "reddit":
            sc = int(m.get("score") or m.get("likes") or 0)
            if sc >= 400:
                bonus = 7.5
            elif sc >= 180:
                bonus = 5.0
            elif sc >= 80:
                bonus = 2.5
        elif src == "hackernews":
            pts = int(m.get("points") or 0)
            if pts >= 250:
                bonus = 7.5
            elif pts >= 130:
                bonus = 5.0
            elif pts >= 70:
                bonus = 2.5

        if r.get("jev_evaluated"):
            hype = float(r.get("jev_hype_prob") or 0.0)
            j = float(r.get("jev_score") or 0.0)
            if hype >= 55.0 and j < 68.0:
                bonus *= 0.3
        return bonus

    @classmethod
    def _feed_hot_score(cls, r: Dict[str, Any]) -> float:
        """Pure quality + breakout heat score: Jev 50% + Community Signal 50% + breakout boost."""
        sig = float(r.get("signal_score") or 0.0)
        brk = cls._breakout_bonus(r)
        if r.get("jev_evaluated"):
            j = float(r.get("jev_score") or 0.0)
            hype = float(r.get("jev_hype_prob") or 0.0)
            play = r.get("jev_playability") or ""
            play_adj = 5.0 if play == "READY_NOW" else (-10.0 if play == "WAITLIST_HYPE" else 0.0)
            if j >= 70.0:
                hype_pen = min(6.0, max(0.0, (hype - 55.0) * 0.20))
            else:
                hype_pen = max(0.0, (hype - 45.0) * 0.35)
            base = j * 0.50 + sig * 0.50 + play_adj + brk - hype_pen
            if j < 42.0:
                base -= 10.0
            elif j < 48.0:
                base -= 4.0
            return base
        return sig * 0.88 + brk * 0.6

    @classmethod
    def _feed_combo_score(cls, r: Dict[str, Any], now_ts: int) -> float:
        """
        Unread-first recommendation score = 50/50 Jev+breakout heat + gentle freshness (+6 max / -8 max).
        """
        base = cls._feed_hot_score(r)
        disc_at = int(r.get("discovered_at") or now_ts)
        disc_age_h = max(0.0, (now_ts - disc_at) / 3600.0)
        fresh_boost = max(0.0, (4.0 - disc_age_h) * 1.5)

        created_ts = int(r.get("created_at_ts") or disc_at)
        created_age_h = max(0.0, (now_ts - created_ts) / 3600.0)
        age_decay = min(8.0, max(0.0, created_age_h - 10.0) * 0.5)
        return base + fresh_boost - age_decay

    def query_items(
        self,
        source: str = "all",
        category: str = "all",
        playability: str = "all",
        has_video: bool = False,
        starred_only: bool = False,
        include_noise: bool = False,
        q: str = "",
        sort: str = "combo",
        hours: int = 0,
        page: int = 1,
        page_size: int = 10,
        sink_read: bool = True,
    ) -> Dict[str, Any]:
        now_ts = int(time.time())
        min_sig = float(settings.JEV_MIN_SIGNAL)
        cutoff = (now_ts - int(hours) * 3600) if (hours and int(hours) > 0 and not starred_only) else 0

        params: Dict[str, str] = {
            "select": "*",
            "order": "discovered_at.desc,signal_score.desc",
            "limit": "950",
        }
        if cutoff > 0:
            # Keep active GitHub Daily Trending & HF Trending Models/Spaces visible in 24h while still on the board.
            params["or"] = f"(created_at_ts.gte.{cutoff},and(source.in.(github,huggingface),growth_updated_at.gte.{cutoff}))"
        if starred_only:
            params["starred"] = "eq.1"
        elif not include_noise:
            params["jev_category"] = "neq.NOISE"

        resp = self._get_client().get(
            self._rest_url("radar_items"),
            params=params,
            headers=self._headers(),
        )
        resp.raise_for_status()
        raw_rows = [self._normalize_row(r) for r in (resp.json() or [])]

        # 1. Base visibility filter + per-source counts across the active time window
        window_visible: List[Dict[str, Any]] = []
        active_daily_trending_badges = {
            "GitHub 今日飙升",
            "GitHub 新锐黑马",
            "GitHub 暴涨新库",
            "HuggingFace 飙升",
            "HF Space 试玩榜",
        }
        src_counts: Dict[str, int] = {
            "x": 0,
            "huggingface": 0,
            "github": 0,
            "reddit": 0,
            "hackernews": 0,
            "starred": 0,
            "unread": 0,
        }
        for r in raw_rows:
            iid = str(r.get("id") or "")
            if iid.startswith("hf:dataset:"):
                continue
            if not settings.HF_INCLUDE_PAPERS and iid.startswith("hf:paper:"):
                continue
            if cutoff > 0 and int(r.get("created_at_ts") or 0) < cutoff:
                is_active_trending = (
                    r.get("source") in ("github", "huggingface")
                    and int(r.get("growth_updated_at") or 0) >= cutoff
                    and (int(hours) > 24 or r.get("source_badge") in active_daily_trending_badges)
                )
                if not is_active_trending:
                    continue
            if not include_noise and not starred_only:
                if r.get("jev_category") == "NOISE":
                    continue
                if r.get("jev_evaluated"):
                    hype = float(r.get("jev_hype_prob") or 0.0)
                    j_val = float(r.get("jev_score") or 0.0)
                    # Only hide true low-substance hype bait; never hide high-value open-source breakthroughs.
                    if hype >= 75.0 and j_val < 55.0:
                        continue
                if not r.get("jev_evaluated") and float(r.get("signal_score") or 0.0) < min_sig:
                    continue
            window_visible.append(r)
            plat = "x" if r.get("source") in ("x_home", "x_search", "x") else str(r.get("source") or "")
            if plat in src_counts:
                src_counts[plat] += 1
            if r.get("starred"):
                src_counts["starred"] += 1
            if not r.get("is_read"):
                src_counts["unread"] += 1

        # 2. Active user filters
        allowed_sources: Set[str] = set()
        if source and source != "all":
            for tok in source.split(","):
                t_clean = tok.strip()
                if t_clean == "x":
                    allowed_sources.update(("x", "x_home", "x_search"))
                elif t_clean:
                    allowed_sources.add(t_clean)

        q_lower = (q or "").strip().lower()
        filtered: List[Dict[str, Any]] = []
        for r in window_visible:
            if allowed_sources and r.get("source") not in allowed_sources:
                continue
            if category and category != "all" and r.get("jev_category") != category:
                continue
            if playability and playability != "all" and r.get("jev_playability") != playability:
                continue
            if has_video and not r.get("video_url"):
                continue
            if starred_only and not r.get("starred"):
                continue
            if sort == "rising":
                if float(r.get("rising_score") or 0.0) <= 0 or int(r.get("growth_updated_at") or 0) < now_ts - 48 * 3600:
                    continue
            if q_lower:
                haystack = " ".join(
                    (
                        str(r.get("zh_title") or ""),
                        str(r.get("raw_title") or ""),
                        str(r.get("raw_text") or ""),
                        " ".join(str(x) for x in (r.get("zh_highlights") or [])),
                        str(r.get("author_handle") or ""),
                    )
                ).lower()
                if q_lower not in haystack:
                    continue
            filtered.append(r)

        unread_filtered = sum(1 for r in filtered if not r.get("is_read"))

        # 3. Sort:
        # - `combo` (default): unread first (`is_read == 0`), read sunk to bottom; ranked by quality + freshness.
        # - `hot`: normal leaderboard, completely unaffected by `is_read`, pure quality + community heat.
        # - `latest`: normal chronological feed, completely unaffected by `is_read`, newest published first.
        apply_sink = bool(sink_read and not starred_only and sort not in ("hot", "latest"))

        def _sort_key(r: Dict[str, Any]) -> Tuple[Any, ...]:
            read_flag = (1 if r.get("is_read") else 0) if apply_sink else 0
            if read_flag == 1:
                return (1, -int(r.get("read_at") or 0), -float(r.get("signal_score") or 0.0))

            if sort == "hot":
                return (0, -self._feed_hot_score(r), -int(r.get("created_at_ts") or 0))
            if sort == "latest":
                return (0, -int(r.get("created_at_ts") or 0), -self._feed_hot_score(r))
            if sort == "rising":
                return (0, -float(r.get("rising_score") or 0.0), -float(r.get("growth_per_hour") or 0.0))
            if sort == "views":
                views = int((r.get("metrics") or {}).get("views") or 0)
                return (0, -views, -float(r.get("signal_score") or 0.0), -float(r.get("jev_score") or 0.0))
            if sort == "bookmarks":
                return (0, -float(r.get("signal_score") or 0.0), -float(r.get("jev_score") or 0.0))
            if sort == "score":
                return (
                    0,
                    -int(r.get("jev_evaluated") or 0),
                    -float(r.get("jev_score") or 0.0),
                    -float(r.get("signal_score") or 0.0),
                )
            return (0, -self._feed_combo_score(r, now_ts), -int(r.get("created_at_ts") or 0))

        filtered.sort(key=_sort_key)

        safe_page_size = max(1, min(100, int(page_size or 10)))
        total = len(filtered)
        total_pages = max(1, (total + safe_page_size - 1) // safe_page_size)
        safe_page = min(max(1, int(page or 1)), total_pages)
        offset = (safe_page - 1) * safe_page_size

        return {
            "items": filtered[offset : offset + safe_page_size],
            "total": total,
            "unread_total": unread_filtered,
            "page": safe_page,
            "page_size": safe_page_size,
            "total_pages": total_pages,
            "source_counts": src_counts,
        }


supabase_store = SupabaseRadarStore()
