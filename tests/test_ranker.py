import unittest

from app.api.routes import _curate_digest_items, _digest_rank_score, _digest_section_for
from app.services.external_ingestors import parse_github_trending_html
from app.services.ranker_service import (
    REDDIT_ML_META_GOSSIP_RE,
    REDDIT_NOISE_FLAIR_RE,
    compute_signal_score,
    is_chinese_post,
    is_obvious_spam_or_offtopic,
)


class ChinesePostTests(unittest.TestCase):
    def test_chinese_posts_are_detected(self):
        self.assertTrue(is_chinese_post("刚刚开源了一个本地跑的视频生成模型，12G 显存就能用，效果很惊艳 https://github.com/a/b"))
        self.assertTrue(is_chinese_post("Qwen3 发布了，推理速度提升三倍，已经可以在 HuggingFace 下载"))
        self.assertTrue(is_chinese_post("short", lang="zh"))
        self.assertTrue(is_chinese_post("short", lang="zh-tw"))

    def test_other_languages_are_kept(self):
        self.assertFalse(is_chinese_post("Introducing a new open-weights video model that runs on 12GB VRAM"))
        self.assertFalse(is_chinese_post("新しい動画生成モデルを公開しました。ローカルで動きます"))  # Japanese
        self.assertFalse(is_chinese_post("새로운 오픈소스 모델 공개 중국어 한자"))  # Korean
        self.assertFalse(is_chinese_post("Huge drop from the 通义 team: Qwen3 is out with open weights and Apache license"))
        self.assertFalse(is_chinese_post("Great thread\n\n[引用原帖]: new model release"))
        self.assertFalse(is_chinese_post("", lang="en"))

    def test_x_allows_chatgpt_japanese_ai_and_github_utility_tools(self):
        self.assertFalse(is_obvious_spam_or_offtopic("CapCut plugin in ChatGPT for making great videos", "x_home"))
        self.assertFalse(is_obvious_spam_or_offtopic("新しい動画生成ツールを試してみました", "x_home"))
        self.assertFalse(
            is_obvious_spam_or_offtopic(
                "Layers is now live in ElevenCreative. Edit image details without regenerating.",
                "x_home",
                author="ElevenCreative ElevenCreative",
            )
        )
        # Non-AI GitHub utility tool (like tailscale/tailcat): blocked without repo link, allowed with GitHub link
        self.assertTrue(is_obvious_spam_or_offtopic("Tailscale tailcat connects two machines directly via WireGuard", "x_home", has_github_link=False))
        self.assertFalse(is_obvious_spam_or_offtopic("Tailscale tailcat connects two machines directly via WireGuard", "x_home", has_github_link=True))


class KnowledgeAndIngestorTests(unittest.TestCase):
    def test_github_trending_parser_extracts_clean_description_and_velocity(self):
        sample_html = """
        <article class="Box-row">
          <div class="float-right"><p>Sponsor</p></div>
          <h2 class="h3 lh-condensed"><a href="/org/cool-agent">org / cool-agent</a></h2>
          <p class="col-9 color-fg-muted my-1">A fast local MCP coding agent for 8GB GPUs.</p>
          <div>
            <span itemprop="programmingLanguage">Python</span>
            <a href="/org/cool-agent/stargazers">12,345</a>
            <a href="/org/cool-agent/forks">980</a>
            <span>1,221 stars today</span>
          </div>
        </article>
        """
        rows = parse_github_trending_html(sample_html)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["full_name"], "org/cool-agent")
        self.assertEqual(rows[0]["description"], "A fast local MCP coding agent for 8GB GPUs.")
        self.assertEqual(rows[0]["stars"], 12345)
        self.assertEqual(rows[0]["forks"], 980)
        self.assertEqual(rows[0]["period_stars"], 1221)

    def test_reddit_high_upvote_discussion_passes_threshold_while_1_upvote_fails(self):
        good = {
            "source": "reddit",
            "raw_text": "Detailed Qwen3 27B quantization benchmark across Q4_K_M and IQ4_XS on 24GB VRAM. " * 4,
            "metrics": {"score": 220, "comments": 65},
            "project_links": [],
        }
        noise = {
            "source": "reddit",
            "raw_text": "Need help why is my screen black",
            "metrics": {"score": 1, "comments": 0},
            "project_links": [],
        }
        self.assertGreaterEqual(compute_signal_score(good), 58.0)
        self.assertLess(compute_signal_score(noise), 40.0)
        self.assertTrue(REDDIT_NOISE_FLAIR_RE.search("Shitposting"))
        self.assertTrue(REDDIT_NOISE_FLAIR_RE.search("Humor"))
        self.assertFalse(REDDIT_NOISE_FLAIR_RE.search("LLM News"))
        self.assertTrue(REDDIT_ML_META_GOSSIP_RE.search("AAAI 2027 Decisions [D]"))
        self.assertFalse(REDDIT_ML_META_GOSSIP_RE.search("Streaming compressed 4D volumes into NVIDIA fVDB [P]"))

    def test_hn_frontpage_essay_and_hf_daily_paper_score_above_threshold(self):
        hn_essay = {
            "source": "hackernews",
            "source_badge": "HN 深度热议",
            "raw_text": "How Claude Code structures agent loops",
            "metrics": {"points": 320, "comments": 140},
            "project_links": [{"kind": "website", "url": "https://blog.example.com/post"}],
        }
        hf_paper = {
            "source": "huggingface",
            "source_badge": "HF 每日论文",
            "raw_text": "Paper abstract",
            "metrics": {"paper_upvotes": 45, "comments": 4},
            "project_links": [{"kind": "paper", "url": "https://huggingface.co/papers/2611.00001"}],
        }
        self.assertGreaterEqual(compute_signal_score(hn_essay), 68.0)
        self.assertGreaterEqual(compute_signal_score(hf_paper), 64.0)

    def test_digest_curation_excludes_datasets_and_caps_per_platform(self):
        paper_item = {
            "id": "hf:paper:2611.00001",
            "canonical_key": "url:https://huggingface.co/papers/2611.00001",
            "source": "huggingface",
            "jev_evaluated": 1,
            "jev_score": 82.0,
            "jev_hype_prob": 10.0,
            "jev_category": "DEEP_INSIGHT",
            "jev_playability": "DEMO_PAPER",
            "signal_score": 70.0,
            "source_badge": "HF 每日论文",
        }
        dataset_item = {
            "id": "hf:dataset:org/fineweb",
            "canonical_key": "url:https://huggingface.co/datasets/org/fineweb",
            "source": "huggingface",
            "jev_evaluated": 1,
            "jev_score": 88.0,
            "jev_hype_prob": 5.0,
            "jev_category": "MODEL_WEIGHTS",
            "jev_playability": "READY_NOW",
            "signal_score": 80.0,
            "source_badge": "HuggingFace 飙升",
        }
        self.assertEqual(_digest_section_for(paper_item), "INSIGHT")
        self.assertGreater(_digest_rank_score(paper_item), 75.0)
        curated = _curate_digest_items([paper_item, dataset_item], safe_limit=6)
        self.assertEqual([x["id"] for x in curated], ["hf:paper:2611.00001"])
        self.assertEqual(curated[0]["digest_rank"], 1)


if __name__ == "__main__":
    unittest.main()
