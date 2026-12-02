import math
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

SPAM_PATTERNS = [
    r"comment\s+['\"`]?[a-z0-9_+-]{1,15}['\"`]?\s+(and\s+)?(i'?ll|to\s+get|for\s+the)\s+(dm|send)",
    r"reply\s+['\"`]?[a-z0-9_+-]{1,15}['\"`]?\s+and\s+i'?ll\s+send",
    r"retweet\s+and\s+comment",
    r"\bgiveaway\b",
    r"10\s+ai\s+tools\s+that\s+feel\s+illegal",
    r"\b\d+\s+(open[\s-]?source|github)\s+(repos|repositories)\s+(that|you\s+need)",
    r"bookmark\s+this\s+thread",
    r"点赞.{0,6}评论.{0,6}私信",
]
SPAM_RE = re.compile("|".join(SPAM_PATTERNS), re.IGNORECASE)

PURE_CRYPTO_TICKER_RE = re.compile(r"\$(BTC|ETH|SOL|DOGE|XRP|PEPE|SHIB|BNB)\b", re.IGNORECASE)
AI_HINT_RE = re.compile(
    r"\b(ai|llm|llms|vlm|gpt|chatgpt|claude|anthropic|openai|deepmind|gemini|grok|qwen|deepseek|gemma|llama|mistral|"
    r"minimax|moss|flux|wan|hunyuan|sora|kling|veo|midjourney|runway|diffusion|dit|lora|comfyui|comfyorg|gguf|vram|gpu|cuda|openvino|mlx|ollama|"
    r"vllm|sglang|llamacpp|llama\.cpp|unsloth|tensorrt|huggingface|hf|open[\s-]?(source|weights)|"
    r"elevenlabs|elevencreative|dreamina|seedance|seedream|seedaudio|seedtts|suno|udio|heygen|luma|pika|hailuo|krea|ideogram|recraft|"
    r"lovable|manus|replit|devin|regenerat\w*|inpaint\w*|outpaint\w*|upscal\w*|lip[\s-]?sync|"
    r"model|models|agent|agents|agentic|mcp|skill|skills|rag|eval|evals|finetun\w*|post[\s-]?training|"
    r"rlhf|grpo|sft|quantiz\w*|inference|multimodal|reasoning|transformer|flash[\s-]?attention|"
    r"tts|voice[\s-]?(clon\w*|ai|agent|synth\w*)|asr|avatar|3d[\s-]?(gen\w*|gaussian|mesh)|splatting|arxiv|benchmark|uncensored|colab|modelscope|"
    r"codegen|cursor|codex|opencode|windsurf|copilot|perplexity|notebooklm)\b|"
    r"(开源|模型|显存|部署|算力|权重|微调|量化|智能体|工作流|生图|视频生成|数字人|语音克隆|手搓|推理|多模态|"
    r"生成ai|動画生成|画像生成|音声合成|音声クローン|オープンソース|ローカルllm)",
    re.IGNORECASE,
)

REDDIT_LOW_SIGNAL_HELP_RE = re.compile(
    r"^(need\s+help|help\s+me|please\s+help|why\s+(is|does|won'?t)\s+my|getting\s+(an?\s+)?error|"
    r"black\s+screen|stuck\s+on|beginner\s+question|newbie\s+question)\b",
    re.IGNORECASE,
)

REDDIT_NOISE_FLAIR_RE = re.compile(
    r"\b(shitpost\w*|meme\w*|humor|funny|fluff|joke|satire|rant|complaint|politics|society|economics)\b",
    re.IGNORECASE,
)

REDDIT_ML_META_GOSSIP_RE = re.compile(
    r"\b(iclr|neurips|icml|aaai|cvpr|acl|emnlp)\b.*\b(review\w*|decision\w*|rebuttal|desk[\s-]?reject|score\w*)\b",
    re.IGNORECASE,
)

# Visual / video / image / ComfyUI / audio / low-VRAM filter for r/LocalLLaMA so pure text LLMs are excluded.
REDDIT_VISUAL_MEDIA_RE = re.compile(
    r"\b(video|i2v|t2v|v2v|image[\s-]?(gen\w*|edit\w*|upscal\w*|to[\s-]?video|sr)|text[\s-]?to[\s-]?(image|video|speech|audio)|"
    r"diffusion|comfyui|comfy|lora|flux|wan\s*\d|ltx|minimax|h3\b|kling|veo|sora|hunyuan|sana|kandinsky|seedvr|seedance|seedream|seedaudio|"
    r"inpaint\w*|outpaint\w*|upscal\w*|controlnet|ip[\s-]?adapter|instantid|face[\s-]?swap|character[\s-]?(swap|sheet|consisten\w*)|"
    r"background[\s-]?remov\w*|matting|segment\w*|green[\s-]?screen|rotoscop\w*|depth|3d[\s-]?(gen\w*|mesh|gaussian|splat\w*)|"
    r"tts|voice[\s-]?(clon\w*|sep\w*|synth\w*)|speech|audio|music|suno|udio|lip[\s-]?sync|avatar|talking[\s-]?head|ocr|vision[\s-]?encoder|"
    r"text[\s-]?encoder|plato'?s\s+key|film[\s-]?grain|color[\s-]?match\w*|mv\b|anime|sprite)\b",
    re.IGNORECASE,
)

REDDIT_CLAUDE_TOOL_RE = re.compile(
    r"\b(mcp|skill|skills|workflow|plugin|extension|cli|open[\s-]?source|github|hook|hooks|automat\w*|tool|server|released|built|made)\b",
    re.IGNORECASE,
)

REDDIT_RANT_RE = re.compile(
    r"\b(rant|i\s+wish|anyone\s+switch|what\s+the\s+heck|am\s+i\s+the\s+only|why\s+did|getting\s+worse|nerfed|lobotom\w*)\b",
    re.IGNORECASE,
)

IGNORED_LINK_HOSTS = {
    "x.com",
    "twitter.com",
    "t.co",
    "pic.twitter.com",
    "pbs.twimg.com",
    "video.twimg.com",
    "www.reddit.com",
    "reddit.com",
    "old.reddit.com",
    "i.redd.it",
    "v.redd.it",
    "preview.redd.it",
    "news.ycombinator.com",
}


def classify_project_link(url: str) -> Optional[Dict[str, str]]:
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        parsed = urlparse(url)
        host = (parsed.netloc or "").lower().removeprefix("www.")
        if not host or host in IGNORED_LINK_HOSTS:
            return None
        path = parsed.path.rstrip("/")
        if host == "github.com" and path.count("/") >= 2:
            parts = [p for p in path.split("/") if p][:2]
            if parts[0] not in ("sponsors", "topics", "trending", "orgs", "settings", "login", "features"):
                clean = f"https://github.com/{parts[0]}/{parts[1]}"
                return {"label": f"GitHub · {parts[0]}/{parts[1]}", "url": clean, "kind": "github"}
        if host == "huggingface.co" and path:
            if path.startswith("/spaces/"):
                sp = "/".join([p for p in path.split("/") if p][:3])
                return {"label": "HF Space 试玩", "url": f"https://huggingface.co/{sp}", "kind": "hf_space"}
            if path.startswith("/papers/"):
                return {"label": "HF Paper 论文", "url": f"https://huggingface.co{path}", "kind": "paper"}
            parts = [p for p in path.split("/") if p][:2]
            if len(parts) == 2 and parts[0] not in ("blog", "docs", " tasks", "collections"):
                clean = f"https://huggingface.co/{'/'.join(parts)}"
                return {"label": f"HuggingFace · {'/'.join(parts)}", "url": clean, "kind": "huggingface"}
        if host in ("arxiv.org", "alphaxiv.org"):
            return {"label": "论文 ArXiv", "url": url, "kind": "paper"}
        if host in ("modelscope.cn", "civitai.com", "colab.research.google.com"):
            return {"label": host.split(".")[0].capitalize(), "url": url, "kind": "platform"}
        return {"label": f"官网/深度文 · {host}", "url": url, "kind": "website"}
    except Exception:
        return None


def derive_canonical_key(fallback_id: str, project_links: List[Dict[str, str]]) -> str:
    for kind_priority in ("github", "hf_space", "huggingface", "paper", "website", "platform"):
        for lk in project_links:
            if lk.get("kind") == kind_priority and lk.get("url"):
                u = lk["url"].lower().rstrip("/")
                return f"url:{u}"
    return fallback_id


_HAN_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_KANA_HANGUL_RE = re.compile(r"[\u3040-\u30ff\uac00-\ud7af]")
_URL_RE = re.compile(r"https?://\S+")


def is_chinese_post(text: str, lang: Optional[str] = None) -> bool:
    """
    True for Chinese-language posts. Uses X's own `lang` tag first, then a character check:
    enough Han characters and no Japanese kana / Korean hangul (so Japanese posts are kept).
    """
    if (lang or "").lower().startswith("zh"):
        return True
    body = _URL_RE.sub("", text or "")
    if _KANA_HANGUL_RE.search(body):
        return False
    han = len(_HAN_RE.findall(body))
    visible = len(re.sub(r"\s", "", body))
    return han >= 6 and visible > 0 and han / visible >= 0.2


def is_obvious_spam_or_offtopic(
    text: str, source: str, has_github_link: bool = False, author: str = ""
) -> bool:
    if not text or len(text.strip()) < 12:
        return True
    if SPAM_RE.search(text):
        return True
    if source == "x_home":
        probe = f"{author} {text}" if author else text
        if PURE_CRYPTO_TICKER_RE.search(text) and not AI_HINT_RE.search(probe):
            return True
        # Allow high-signal open-source GitHub utility tools (e.g. Tailscale/CLI tools) even without AI keywords
        if not AI_HINT_RE.search(probe) and not has_github_link:
            return True
    return False


def needs_reply_link_rescue(text: str, project_links: List[Dict[str, str]]) -> bool:
    if project_links:
        return False
    lower = text.lower()
    cues = (
        "comment", "reply", "below", "thread", "link in", "links in", "link below",
        "on hf", "on github", "github repo", "hf repo", "open weights", "paper in",
        "👇", "⬇️", "↓", "🧵", "评论", "一楼", "置顶", "リプ", "リンク",
    )
    return any(c in lower for c in cues)


def compute_signal_score(item: Dict[str, Any]) -> float:
    """
    Tier-1 'Knowledge + Breakout + Deliverable Score' (0 - 100):
    Balances concrete artifacts (GitHub / HF Space / Papers) WITH pure high-signal AI knowledge
    (high-save X deep dives, VIP lab/pioneer posts, high-upvote Reddit benchmarks, front-page HN essays,
    and daily star velocity on GitHub).
    """
    source = item.get("source", "")
    badge = item.get("source_badge", "")
    m = item.get("metrics", {}) or {}
    links = item.get("project_links", []) or []
    has_video = bool(item.get("video_url"))
    raw_len = len((item.get("raw_text") or "").strip())
    score = 25.0

    # 1. Deliverable / format bonus
    kinds = {lk.get("kind") for lk in links}
    has_repo_artifact = bool(kinds.intersection({"hf_space", "github", "huggingface"}))
    if "hf_space" in kinds:
        score += 16.0
    elif "github" in kinds:
        score += 15.0
    elif "huggingface" in kinds:
        score += 13.0
    elif "paper" in kinds:
        score += 12.0
    elif "website" in kinds or "platform" in kinds:
        score += 9.0

    if has_video:
        score += 7.0

    if source in ("x_home", "x_search"):
        likes = max(0, int(m.get("likes", 0) or 0))
        bookmarks = max(0, int(m.get("bookmarks", 0) or 0))
        retweets = max(0, int(m.get("retweets", 0) or 0))
        views = max(0, int(m.get("views", 0) or 0))
        followers = max(100, int(item.get("author_followers", 1000) or 1000))

        bm_ratio = (bookmarks / max(likes, 1)) if likes >= 8 else 0.0
        bm_kv = ((bookmarks / views) * 1000) if views >= 1000 else 0.0
        if likes >= 10:
            m["bookmark_ratio"] = round(bm_ratio * 100, 1)
        if views >= 1000:
            m["bm_per_kviews"] = round(bm_kv, 2)

        # Views viral ladder
        if views >= 500_000:
            views_pts = 19.0
        elif views >= 200_000:
            views_pts = 15.5
        elif views >= 100_000:
            views_pts = 12.0
        elif views >= 50_000:
            views_pts = 8.5
        elif views >= 15_000:
            views_pts = 4.5
        elif views >= 3_000:
            views_pts = 2.0
        else:
            views_pts = 0.0

        # Anti-gossip damper: high views with almost zero saves
        if views >= 100_000 and (bookmarks / max(views, 1)) < 0.0005:
            views_pts *= 0.45
        score += views_pts

        # Save density (Bookmark/View + Bookmark/Like, max +22)
        kv_pts = min(14.0, bm_kv * 2.8) if views >= 1000 else 0.0
        bl_pts = min(14.0, bm_ratio * 20.0) if likes >= 8 else (4.0 if bookmarks >= 3 else 0.0)
        save_pts = min(22.0, max(kv_pts, bl_pts) + 0.35 * min(kv_pts, bl_pts))
        # Guard against small niche posts (e.g. 75 likes / 3k views) getting max save-ratio points
        if likes < 150 and views < 20_000 and bookmarks < 120:
            save_pts = min(11.0, save_pts * 0.55)
        score += save_pts

        # Knowledge depth compensation: long-form high-save posts or VIP primary sources without a repo link
        if not has_repo_artifact:
            if raw_len >= 260 and (bm_kv >= 2.2 or bm_ratio >= 0.28 or bookmarks >= 35):
                score += 9.0
            if badge == "X 源头大神":
                score += 8.0
        elif badge == "X 源头大神":
            score += 4.0

        # Small-account breakout + fresh (<8h) velocity boost
        eng = likes + bookmarks * 2.0 + retweets * 1.5
        if eng > 0:
            score += min(6.0, (eng / math.sqrt(followers)) * 0.35)
        created_ts = int(item.get("created_at_ts") or 0)
        if created_ts > 0 and (time.time() - created_ts) < 8 * 3600 and (bookmarks >= 4 or kinds or has_video):
            score += 3.0

    elif source == "huggingface":
        if "paper_upvotes" in m:
            upv = max(0, int(m.get("paper_upvotes", 0) or 0))
            cm = max(0, int(m.get("comments", 0) or 0))
            score += min(32.0, math.log10(max(1, upv + 1)) * 16.5)
            score += min(5.0, cm * 0.6)
        else:
            likes = int(m.get("likes", 0) or 0)
            downloads = int(m.get("downloads", 0) or 0)
            score += min(28.0, math.log10(max(1, likes + 1)) * 9.8)
            if downloads > 1000:
                score += min(9.0, math.log10(downloads) * 1.8)

    elif source == "github":
        stars = max(0, int(m.get("stars", 0) or 0))
        stars_today = max(0, int(m.get("stars_today", 0) or 0))
        stars_month = max(0, int(m.get("stars_month", 0) or 0))
        if stars_today > 0:
            score += min(26.0, math.log10(stars_today + 1) * 8.5)
            score += min(11.0, math.log10(max(1, stars + 1)) * 2.4)
        elif stars_month > 0:
            score += min(21.0, math.log10(stars_month + 1) * 5.0)
            score += min(11.0, math.log10(max(1, stars + 1)) * 2.3)
        else:
            score += min(34.0, math.log10(max(1, stars + 1)) * 10.5)

    elif source == "reddit":
        upvotes = max(0, int(m.get("score", 0) or 0))
        comments = max(0, int(m.get("comments", 0) or 0))
        score += min(30.0, math.log10(max(1, upvotes + 1)) * 11.2)
        score += min(7.0, math.log10(max(1, comments + 1)) * 3.5)
        if not has_repo_artifact and raw_len >= 240 and upvotes >= 60:
            score += 8.0

    elif source == "hackernews":
        pts = max(0, int(m.get("points", 0) or 0))
        comments = max(0, int(m.get("comments", 0) or 0))
        score += min(34.0, math.log10(max(1, pts + 1)) * 12.2)
        score += min(6.0, math.log10(max(1, comments + 1)) * 2.8)
        if not has_repo_artifact and pts >= 80:
            score += 8.0

    return round(min(99.0, max(5.0, score)), 1)
