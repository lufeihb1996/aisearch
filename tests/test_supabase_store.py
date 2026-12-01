import time
import unittest
from unittest.mock import MagicMock, patch

from app.core import supabase_store as store_mod
from app.services.jev_judge_service import HEURISTIC, OFFICIAL, JevResult


class StorePayloadTests(unittest.TestCase):
    def setUp(self):
        self.store = store_mod.SupabaseRadarStore()
        self.client = MagicMock()
        self.client.post.return_value.json.return_value = []
        patcher = patch.object(self.store, "_get_client", return_value=self.client)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("get_supabase_url", "get_supabase_server_key", "get_supabase_publishable_key"):
            p = patch.object(store_mod, name, return_value="x")
            p.start()
            self.addCleanup(p.stop)

    def test_bulk_update_sends_evaluation_source(self):
        self.store.bulk_update_jev_evaluations({
            "a": JevResult("AGENT_TOOL", "READY_NOW", 0.0, 0.0, OFFICIAL),
            "b": JevResult("WILD_PROJECT", "DEMO_PAPER", 60.0, 15.0, HEURISTIC),
        })
        payload = self.client.post.call_args.kwargs["json"]["p_evals"]
        by_id = {p["id"]: p for p in payload}
        self.assertEqual(by_id["a"]["evaluation_source"], "official")
        self.assertEqual(by_id["a"]["score"], 0.0)
        self.assertEqual(by_id["b"]["evaluation_source"], "heuristic")

    def test_unevaluated_query_sends_cost_filter(self):
        self.store.get_unevaluated_top(limit=10, preferred_sources=["x"], priority_ids=["n1"])
        body = self.client.post.call_args.kwargs["json"]
        self.assertEqual(body["p_min_signal"], store_mod.settings.JEV_MIN_SIGNAL)
        self.assertEqual(body["p_max_age_hours"], store_mod.settings.JEV_MAX_AGE_HOURS)
        self.assertEqual(body["p_priority_ids"], ["n1"])

    def test_query_items_sinks_read_and_breaks_unjudged_wall(self):
        now = int(time.time())
        rows = [
            {
                "id": "old:read_high",
                "source": "github",
                "jev_evaluated": 1,
                "jev_score": 92.0,
                "jev_hype_prob": 5.0,
                "jev_category": "AGENT_TOOL",
                "jev_playability": "READY_NOW",
                "signal_score": 85.0,
                "created_at_ts": now - 3600,
                "discovered_at": now - 3600,
                "metrics": {"stars": 5000, "is_read": 1, "read_at": now - 60},
            },
            {
                "id": "old:mediocre_judged",
                "source": "x_home",
                "jev_evaluated": 1,
                "jev_score": 45.0,
                "jev_hype_prob": 20.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "DEMO_PAPER",
                "signal_score": 58.0,
                "created_at_ts": now - 16 * 3600,
                "discovered_at": now - 16 * 3600,
                "metrics": {"likes": 30},
            },
            {
                "id": "new:fresh_unjudged",
                "source": "github",
                "jev_evaluated": 0,
                "jev_score": 0.0,
                "jev_hype_prob": 0.0,
                "jev_category": "PENDING",
                "jev_playability": "PENDING",
                "signal_score": 74.0,
                "created_at_ts": now - 1800,
                "discovered_at": now - 600,
                "metrics": {"stars": 300},
            },
            {
                "id": "noise:low_sig",
                "source": "x_home",
                "jev_evaluated": 0,
                "jev_score": 0.0,
                "jev_hype_prob": 0.0,
                "jev_category": "PENDING",
                "jev_playability": "PENDING",
                "signal_score": 40.0,
                "created_at_ts": now - 600,
                "discovered_at": now - 600,
                "metrics": {},
            },
        ]
        self.client.get.return_value.json.return_value = rows
        out = self.store.query_items(sort="combo", hours=24, page=1, page_size=10)
        ids = [x["id"] for x in out["items"]]
        # Low-signal noise hidden; fresh unjudged beats old mediocre judged; read high-score sinks to the very end
        self.assertEqual(ids, ["new:fresh_unjudged", "old:mediocre_judged", "old:read_high"])
        self.assertEqual(out["unread_total"], 2)

        # Normal 'hot' sort ignores is_read completely so high-score read item stays #1
        hot_out = self.store.query_items(sort="hot", hours=24, page=1, page_size=10)
        self.assertEqual([x["id"] for x in hot_out["items"]], ["old:read_high", "new:fresh_unjudged", "old:mediocre_judged"])

        # Normal 'latest' sort ignores is_read completely and orders strictly by created_at_ts desc
        latest_out = self.store.query_items(sort="latest", hours=24, page=1, page_size=10)
        self.assertEqual([x["id"] for x in latest_out["items"]], ["new:fresh_unjudged", "old:read_high", "old:mediocre_judged"])

    def test_set_read_state_preserves_existing_metrics(self):
        self.client.get.return_value.json.return_value = [
            {"id": "gh:org/repo", "metrics": {"stars": 1200, "forks": 40}}
        ]
        val = self.store.set_read_state("gh:org/repo", True)
        self.assertEqual(val, 1)
        patched = self.client.patch.call_args.kwargs["json"]["metrics"]
        self.assertEqual(patched["stars"], 1200)
        self.assertEqual(patched["forks"], 40)
        self.assertEqual(patched["is_read"], 1)
        self.assertGreater(patched["read_at"], 0)

    def test_subchannel_round_robin_prevents_hf_models_starving_papers_and_spaces(self):
        # 20 high-download HF models (signal 78) + 3 HF Daily Papers (signal 61) + 2 HF Spaces (signal 59) + 2 GH Monthly
        pool = [
            {"id": f"hf:model:m{i}", "source": "huggingface", "source_badge": "HuggingFace 飙升", "signal_score": 78.0, "created_at_ts": 100}
            for i in range(20)
        ] + [
            {"id": f"hf:paper:p{i}", "source": "huggingface", "source_badge": "HF 每日论文", "signal_score": 61.0, "created_at_ts": 100}
            for i in range(3)
        ] + [
            {"id": f"hf:space:s{i}", "source": "huggingface", "source_badge": "HF Space 试玩榜", "signal_score": 59.0, "created_at_ts": 100}
            for i in range(2)
        ] + [
            {"id": f"gh:org/mo{i}", "source": "github", "source_badge": "GitHub 月度霸榜", "signal_score": 66.0, "created_at_ts": 100}
            for i in range(2)
        ] + [
            {"id": "hf:dataset:org/ds1", "source": "huggingface", "source_badge": "HuggingFace 飙升", "signal_score": 90.0, "created_at_ts": 100}
        ]
        self.client.post.return_value.json.return_value = pool
        picked = self.store.get_unevaluated_top(limit=8)
        picked_ids = {x["id"] for x in picked}
        picked_badges = {x["source_badge"] for x in picked}
        self.assertEqual(len(picked), 8)
        self.assertNotIn("hf:dataset:org/ds1", picked_ids)
        # Academic HF Daily Papers are off by default (HF_INCLUDE_PAPERS=False)
        self.assertNotIn("HF 每日论文", picked_badges)
        self.assertIn("HF Space 试玩榜", picked_badges)
        self.assertIn("GitHub 月度霸榜", picked_badges)

    def test_active_trending_github_and_hf_stay_in_24h_while_hf_papers_hidden(self):
        now = int(time.time())
        rows = [
            {
                "id": "gh:org/hot-repo",
                "source": "github",
                "source_badge": "GitHub 今日飙升",
                "jev_evaluated": 1,
                "jev_score": 72.0,
                "jev_hype_prob": 12.0,
                "jev_category": "AGENT_TOOL",
                "jev_playability": "READY_NOW",
                "signal_score": 76.0,
                "created_at_ts": now - 30 * 3600,
                "discovered_at": now - 30 * 3600,
                "growth_updated_at": now - 300,
                "metrics": {"stars": 4000, "stars_today": 750},
            },
            {
                "id": "gh:org/monthly-only",
                "source": "github",
                "source_badge": "GitHub 月度霸榜",
                "jev_evaluated": 1,
                "jev_score": 75.0,
                "jev_hype_prob": 10.0,
                "jev_category": "AGENT_TOOL",
                "jev_playability": "READY_NOW",
                "signal_score": 72.0,
                "created_at_ts": now - 36 * 3600,
                "discovered_at": now - 30 * 3600,
                "growth_updated_at": now - 300,
                "metrics": {"stars": 9000},
            },
            {
                "id": "hf:paper:2611.99999",
                "source": "huggingface",
                "source_badge": "HF 每日论文",
                "jev_evaluated": 1,
                "jev_score": 82.0,
                "jev_hype_prob": 5.0,
                "jev_category": "DEEP_INSIGHT",
                "jev_playability": "DEMO_PAPER",
                "signal_score": 68.0,
                "created_at_ts": now - 300,
                "discovered_at": now - 300,
                "metrics": {"paper_upvotes": 40},
            },
            {
                "id": "x:stale_tweet",
                "source": "x_home",
                "source_badge": "X 为你推荐",
                "jev_evaluated": 1,
                "jev_score": 80.0,
                "jev_hype_prob": 10.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "READY_NOW",
                "signal_score": 78.0,
                "created_at_ts": now - 30 * 3600,
                "discovered_at": now - 30 * 3600,
                "growth_updated_at": now - 300,
                "metrics": {"likes": 500},
            },
        ]
        self.client.get.return_value.json.return_value = rows
        out_24 = self.store.query_items(sort="combo", hours=24, page=1, page_size=10)
        self.assertEqual([x["id"] for x in out_24["items"]], ["gh:org/hot-repo"])
        self.assertEqual(out_24["source_counts"]["github"], 1)
        self.assertEqual(out_24["source_counts"]["huggingface"], 0)

        out_72 = self.store.query_items(sort="combo", hours=72, page=1, page_size=10)
        self.assertIn("gh:org/monthly-only", [x["id"] for x in out_72["items"]])
        self.assertNotIn("hf:paper:2611.99999", [x["id"] for x in out_72["items"]])

    def test_high_jev_breakthrough_survives_high_hype_while_clickbait_is_hidden(self):
        now = int(time.time())
        rows = [
            {
                "id": "gh:alesha-pro/llm.asm",
                "source": "github",
                "jev_evaluated": 1,
                "jev_score": 83.8,
                "jev_hype_prob": 78.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "READY_NOW",
                "signal_score": 76.0,
                "created_at_ts": now - 3600,
                "discovered_at": now - 3600,
                "metrics": {"stars": 1500, "stars_today": 300},
            },
            {
                "id": "hn:nvdriver",
                "source": "hackernews",
                "jev_evaluated": 1,
                "jev_score": 61.8,
                "jev_hype_prob": 84.0,
                "jev_category": "LOCAL_HACK",
                "jev_playability": "READY_NOW",
                "signal_score": 88.0,
                "created_at_ts": now - 3600,
                "discovered_at": now - 3600,
                "metrics": {"points": 813},
            },
            {
                "id": "x:empty_hype_bait",
                "source": "x_home",
                "jev_evaluated": 1,
                "jev_score": 35.0,
                "jev_hype_prob": 82.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "WAITLIST_HYPE",
                "signal_score": 85.0,
                "created_at_ts": now - 1800,
                "discovered_at": now - 1800,
                "metrics": {"likes": 900},
            },
        ]
        self.client.get.return_value.json.return_value = rows
        out = self.store.query_items(sort="hot", hours=24, page=1, page_size=10)
        ids = [x["id"] for x in out["items"]]
        self.assertEqual(ids, ["gh:alesha-pro/llm.asm", "hn:nvdriver"])
        self.assertNotIn("x:empty_hype_bait", ids)

    def test_solid_50_point_tool_has_no_cliff_penalty(self):
        solid = {
            "source": "huggingface",
            "jev_evaluated": 1,
            "jev_score": 50.2,
            "jev_hype_prob": 15.0,
            "jev_playability": "READY_NOW",
            "signal_score": 78.0,
            "metrics": {"downloads": 210_000},
        }
        weak = dict(solid, jev_score=38.0)
        # Difference should be (50.2 - 38.0)*0.5 = 6.1 plus the 10-point penalty applied only below 42.0
        self.assertAlmostEqual(
            self.store._feed_hot_score(solid) - self.store._feed_hot_score(weak),
            16.1,
            places=1,
        )


if __name__ == "__main__":
    unittest.main()
