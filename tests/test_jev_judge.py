import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import jev_judge_service as judge_mod
from app.services.jev_judge_service import HEURISTIC, OFFICIAL, JevJudgeService


def _answers(score, noul, choice="AGENT_TOOL", play="READY_NOW"):
    return SimpleNamespace(answers={
        "category": SimpleNamespace(choice=choice),
        "playability": SimpleNamespace(choice=play),
        "utility_score": SimpleNamespace(score=score),
        "is_hype_bait": SimpleNamespace(noul=noul),
    })


class FakeClient:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc = resp, exc

    async def system_one(self, state, questions):
        self.last_state = state
        if self.exc:
            raise self.exc
        return self.resp

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


ITEM = {"id": "gh:a/b", "raw_title": "agent cli", "raw_text": "", "signal_score": 70,
        "project_links": [{"kind": "github", "url": "https://github.com/a/b"}]}


class JevScoringTests(unittest.TestCase):
    def run_single(self, resp):
        return asyncio.run(JevJudgeService()._evaluate_single_with_official_jev(FakeClient(resp), dict(ITEM)))

    def test_zero_score_stays_zero(self):
        _, _, score, hype = self.run_single(_answers(0, 0))
        self.assertEqual(score, 0.0)  # was 62.5 before the fix
        self.assertEqual(hype, 0.0)   # was 18 before the fix

    def test_missing_values_use_neutral_defaults(self):
        _, _, score, hype = self.run_single(_answers(None, None, choice=None, play=None))
        self.assertEqual(score, 62.5)
        self.assertEqual(hype, 18.0)

    def test_scores_are_clamped(self):
        self.assertEqual(self.run_single(_answers(4, 1))[2:], (99.0, 100.0))
        self.assertEqual(self.run_single(_answers(-1, 2))[2:], (0.0, 100.0))

    def test_evidence_is_forwarded_to_jev(self):
        client = FakeClient(_answers(3, 0.1))
        item = dict(ITEM, project_evidence="README: a fast local agent")
        asyncio.run(JevJudgeService()._evaluate_single_with_official_jev(client, item))
        self.assertEqual(client.last_state["project_evidence"], "README: a fast local agent")


class JevBatchSourceTests(unittest.TestCase):
    def test_official_answers_are_tagged_official(self):
        with patch.object(judge_mod, "get_typesafe_api_key", return_value="k"), \
             patch.object(judge_mod, "AsyncTypeSafeClient", return_value=FakeClient(_answers(3, 0.1))):
            res = asyncio.run(JevJudgeService().evaluate_batch([dict(ITEM)]))
        self.assertEqual(res["gh:a/b"].source, OFFICIAL)
        self.assertEqual(res["gh:a/b"].score, 75.0)

    def test_api_failure_falls_back_as_heuristic(self):
        with patch.object(judge_mod, "get_typesafe_api_key", return_value="k"), \
             patch.object(judge_mod, "AsyncTypeSafeClient", return_value=FakeClient(exc=RuntimeError("quota"))):
            res = asyncio.run(JevJudgeService().evaluate_batch([dict(ITEM)]))
        self.assertEqual(res["gh:a/b"].source, HEURISTIC)

    def test_no_key_is_heuristic(self):
        with patch.object(judge_mod, "get_typesafe_api_key", return_value=""):
            res = asyncio.run(JevJudgeService().evaluate_batch([dict(ITEM)]))
        self.assertEqual(res["gh:a/b"].source, HEURISTIC)

    def test_prepare_runs_per_item_before_judging(self):
        client = FakeClient(_answers(3, 0.1))

        async def prepare(it):
            await asyncio.sleep(0)
            it["project_evidence"] = "README excerpt"

        with patch.object(judge_mod, "get_typesafe_api_key", return_value="k"), \
             patch.object(judge_mod, "AsyncTypeSafeClient", return_value=client):
            res = asyncio.run(JevJudgeService().evaluate_batch([dict(ITEM)], prepare=prepare))
        self.assertEqual(res["gh:a/b"].source, OFFICIAL)
        self.assertEqual(client.last_state["project_evidence"], "README excerpt")

    def test_failing_prepare_does_not_block_scoring(self):
        async def prepare(it):
            raise RuntimeError("network down")

        with patch.object(judge_mod, "get_typesafe_api_key", return_value="k"), \
             patch.object(judge_mod, "AsyncTypeSafeClient", return_value=FakeClient(_answers(2, 0.1))):
            res = asyncio.run(JevJudgeService().evaluate_batch([dict(ITEM)], prepare=prepare))
        self.assertEqual(res["gh:a/b"].source, OFFICIAL)

    def test_budget_sec_preserves_completed_scores_and_cancels_stragglers(self):
        class SlowMixedClient(FakeClient):
            async def system_one(self, state, questions):
                if state["title"] == "slow":
                    await asyncio.sleep(5.0)
                return _answers(3, 0.1)

        fast_item = dict(ITEM, id="gh:a/fast", raw_title="fast")
        slow_item = dict(ITEM, id="gh:a/slow", raw_title="slow")
        with patch.object(judge_mod, "get_typesafe_api_key", return_value="k"), \
             patch.object(judge_mod, "AsyncTypeSafeClient", return_value=SlowMixedClient()):
            res = asyncio.run(JevJudgeService().evaluate_batch([fast_item, slow_item], budget_sec=0.12))
        self.assertIn("gh:a/fast", res)
        self.assertEqual(res["gh:a/fast"].source, OFFICIAL)
        self.assertNotIn("gh:a/slow", res)

    def test_chinese_detection_ignores_english_and_japanese_titles(self):
        self.assertFalse(JevJudgeService._contains_mostly_chinese("AAAWorld: How Far Are We From Generating AAA Games?"))
        self.assertFalse(JevJudgeService._contains_mostly_chinese("我がTTSの旅、いよいよ最終の地を迎えそうです。。。"))
        self.assertTrue(JevJudgeService._contains_mostly_chinese("百度开源 Unlimited-SVG：任意图转可编辑矢量图"))


if __name__ == "__main__":
    unittest.main()
