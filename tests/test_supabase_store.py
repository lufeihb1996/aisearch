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

    def test_query_items_sends_min_signal(self):
        self.client.post.return_value.json.return_value = {"items": [], "source_counts": {}}
        self.store.query_items(sort="rising")
        body = self.client.post.call_args.kwargs["json"]
        self.assertEqual(body["p_sort"], "rising")
        self.assertEqual(body["p_min_signal"], store_mod.settings.JEV_MIN_SIGNAL)


if __name__ == "__main__":
    unittest.main()
