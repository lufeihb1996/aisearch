import unittest

from app.api.routes import _curate_digest_items, _digest_rank_score, _digest_section_for
from app.services.external_ingestors import parse_github_trending_html
from app.services.ranker_service import (
    REDDIT_CLAUDE_TOOL_RE,
    REDDIT_ML_META_GOSSIP_RE,
    REDDIT_NOISE_FLAIR_RE,
    REDDIT_RANT_RE,
    REDDIT_VISUAL_MEDIA_RE,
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
        # Visual/video/ComfyUI filter on r/LocalLLaMA keeps background-removal & H3/ComfyUI, rejects pure text LLMs
        self.assertTrue(REDDIT_VISUAL_MEDIA_RE.search("BEN3: State of the Art MIT Background Removal Model"))
        self.assertTrue(REDDIT_VISUAL_MEDIA_RE.search("Plato's Key replaces 32B text encoder for MiniMax H3 in ComfyUI"))
        self.assertFalse(REDDIT_VISUAL_MEDIA_RE.search("Introducing Amazon Ergo 32B Uncensored text model"))
        self.assertTrue(REDDIT_CLAUDE_TOOL_RE.search("NotebookLM has an official MCP server now"))
        self.assertTrue(REDDIT_RANT_RE.search("Rant: Opus 5.5 - what the heck?"))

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

    def test_digest_curation_excludes_datasets_and_papers_by_default(self):
        model_item = {
            "id": "hf:model:org/cool-model-2",
            "canonical_key": "url:https://huggingface.co/org/cool-model-2",
            "source": "huggingface",
            "jev_evaluated": 1,
            "jev_score": 82.0,
            "jev_hype_prob": 10.0,
            "jev_category": "MODEL_WEIGHTS",
            "jev_playability": "READY_NOW",
            "signal_score": 76.0,
            "source_badge": "HuggingFace 飙升",
        }
        paper_item = {
            "id": "hf:paper:2611.00001",
            "canonical_key": "url:https://huggingface.co/papers/2611.00001",
            "source": "huggingface",
            "jev_evaluated": 1,
            "jev_score": 85.0,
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
        self.assertGreater(_digest_rank_score(model_item), 75.0)
        curated = _curate_digest_items([model_item, paper_item, dataset_item], safe_limit=6)
        self.assertEqual([x["id"] for x in curated], ["hf:model:org/cool-model-2"])
        self.assertEqual(curated[0]["digest_rank"], 1)

    def test_digest_rescues_high_jev_hype_and_solid_hn_while_blocking_clickbait(self):
        llm_asm = {
            "id": "gh:alesha-pro/llm.asm",
            "canonical_key": "url:https://github.com/alesha-pro/llm.asm",
            "source": "github",
            "raw_title": "alesha-pro/llm.asm: Qwen3-0.6B inference (12 KB), bare-metal boot",
            "jev_evaluated": 1,
            "jev_score": 83.8,
            "jev_hype_prob": 78.0,
            "jev_category": "WILD_PROJECT",
            "jev_playability": "READY_NOW",
            "signal_score": 76.0,
            "metrics": {"stars": 1500, "stars_today": 300},
        }
        nvdriver = {
            "id": "hn:nvdriver",
            "canonical_key": "url:https://github.com/nvdriver/nvdriver",
            "source": "hackernews",
            "raw_title": "Nvdriver is a clean-room, open-source Rust Linux kernel driver",
            "jev_evaluated": 1,
            "jev_score": 61.8,
            "jev_hype_prob": 84.0,
            "jev_category": "LOCAL_HACK",
            "jev_playability": "READY_NOW",
            "signal_score": 88.0,
            "metrics": {"points": 813},
        }
        hn_guide = {
            "id": "hn:guide",
            "canonical_key": "url:https://example.com/agent-harnesses",
            "source": "hackernews",
            "raw_title": "A Visual Guide to Agent Harnesses",
            "jev_evaluated": 1,
            "jev_score": 48.2,
            "jev_hype_prob": 20.0,
            "jev_category": "DEEP_INSIGHT",
            "jev_playability": "READY_NOW",
            "signal_score": 73.4,
            "metrics": {"points": 178},
        }
        marketing_hype = {
            "id": "gh:nexu-io/opengame",
            "canonical_key": "url:https://github.com/nexu-io/opengame",
            "source": "github",
            "raw_title": "nexu-io/opengame: ship your first $100K game",
            "jev_evaluated": 1,
            "jev_score": 63.0,
            "jev_hype_prob": 81.0,
            "jev_category": "AGENT_TOOL",
            "jev_playability": "READY_NOW",
            "signal_score": 76.0,
            "metrics": {"stars": 800},
        }
        copytrading_bait = {
            "id": "x:copytrade",
            "canonical_key": "x:copytrade",
            "source": "x_home",
            "raw_title": "F*CKING COPYTRADING AGENT",
            "jev_evaluated": 1,
            "jev_score": 42.8,
            "jev_hype_prob": 68.0,
            "jev_category": "WILD_PROJECT",
            "jev_playability": "DEMO_PAPER",
            "signal_score": 91.2,
            "metrics": {"views": 800_000},
        }
        self.assertGreater(_digest_rank_score(llm_asm), 80.0)
        self.assertGreater(_digest_rank_score(nvdriver), 68.0)
        self.assertGreater(_digest_rank_score(hn_guide), 68.0)
        self.assertEqual(_digest_rank_score(marketing_hype), -1.0)
        self.assertEqual(_digest_rank_score(copytrading_bait), -1.0)

    def test_digest_deduplicates_same_model_family_and_cross_platform_stories(self):
        pool = [
            {
                "id": "hf:model:Qwen/Qwen3.8-27B",
                "canonical_key": "url:https://huggingface.co/Qwen/Qwen3.8-27B",
                "source": "huggingface",
                "author": "Qwen",
                "raw_title": "Qwen/Qwen3.8-27B (text-generation)",
                "jev_evaluated": 1,
                "jev_score": 82.0,
                "jev_hype_prob": 12.0,
                "jev_category": "MODEL_WEIGHTS",
                "jev_playability": "READY_NOW",
                "signal_score": 84.0,
            },
            {
                "id": "hf:model:nari-labs/Qwen3.8-27B-NariQ-GGUF",
                "canonical_key": "url:https://huggingface.co/nari-labs/Qwen3.8-27B-NariQ-GGUF",
                "source": "huggingface",
                "author": "nari-labs",
                "raw_title": "nari-labs/Qwen3.8-27B-NariQ-GGUF (text-generation)",
                "jev_evaluated": 1,
                "jev_score": 76.0,
                "jev_hype_prob": 18.0,
                "jev_category": "LOCAL_HACK",
                "jev_playability": "READY_NOW",
                "signal_score": 80.0,
            },
            {
                "id": "hf:model:ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF",
                "canonical_key": "url:https://huggingface.co/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF",
                "source": "huggingface",
                "author": "ISTA-DASLab",
                "raw_title": "ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF (text-generation)",
                "jev_evaluated": 1,
                "jev_score": 68.0,
                "jev_hype_prob": 16.0,
                "jev_category": "LOCAL_HACK",
                "jev_playability": "READY_NOW",
                "signal_score": 81.0,
            },
            {
                "id": "x:inkling_adapter",
                "canonical_key": "x:inkling_adapter",
                "source": "x_home",
                "author": "alice",
                "raw_title": "Oh look: @huggingface just released Inkling-2-Mini-pi-adapter",
                "jev_evaluated": 1,
                "jev_score": 66.8,
                "jev_hype_prob": 14.0,
                "jev_category": "MODEL_WEIGHTS",
                "jev_playability": "READY_NOW",
                "signal_score": 73.4,
            },
            {
                "id": "rd:gemini4_weights",
                "canonical_key": "rd:gemini4_weights",
                "source": "reddit",
                "author": "dev1",
                "raw_title": "I built an LLM where Gemini 4 wrote the initial weights as code (full writeup)",
                "jev_evaluated": 1,
                "jev_score": 75.2,
                "jev_hype_prob": 25.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "READY_NOW",
                "signal_score": 71.2,
            },
            {
                "id": "hn:gemini4_weights",
                "canonical_key": "url:https://blog.example.com/gemini4-weights",
                "source": "hackernews",
                "author": "dev2",
                "raw_title": "I built an LLM where Gemini 4 wrote the initial weights as code",
                "jev_evaluated": 1,
                "jev_score": 62.0,
                "jev_hype_prob": 30.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "READY_NOW",
                "signal_score": 80.8,
                "metrics": {"points": 487},
            },
            {
                "id": "gh:alesha-pro/llm.asm",
                "canonical_key": "url:https://github.com/alesha-pro/llm.asm",
                "source": "github",
                "author": "alesha-pro",
                "raw_title": "alesha-pro/llm.asm: Qwen3.8-27B inference in 12 KB assembly",
                "jev_evaluated": 1,
                "jev_score": 83.8,
                "jev_hype_prob": 78.0,
                "jev_category": "WILD_PROJECT",
                "jev_playability": "READY_NOW",
                "signal_score": 76.0,
            },
        ]
        curated = _curate_digest_items(pool, safe_limit=12)
        ids = {x["id"] for x in curated}
        # Exactly 1 Qwen3.8, 1 Inkling-2-Mini, 1 Gemini-4-weights story (higher-traction HN wins), AND llm.asm kept cleanly!
        self.assertEqual(
            ids,
            {
                "hf:model:Qwen/Qwen3.8-27B",
                "hf:model:ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF",
                "hn:gemini4_weights",
                "gh:alesha-pro/llm.asm",
            },
        )


if __name__ == "__main__":
    unittest.main()
