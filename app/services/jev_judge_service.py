import asyncio
import json
import logging
import math
import re
from typing import Any, Awaitable, Callable, Dict, List, NamedTuple, Optional, Tuple
import httpx
from typesafe_sdk import AsyncTypeSafeClient, Choice, Noul, Score

from app.core.config import get_openrouter_api_key, get_system_proxy, get_typesafe_api_key, settings

logger = logging.getLogger(__name__)

OFFICIAL = "official"
HEURISTIC = "heuristic"


class JevResult(NamedTuple):
    category: str
    playability: str
    score: float
    hype_prob: float
    source: str  # "official" (TypeSafe answered) or "heuristic" (keyword fallback, retried later)


def _num_or_default(value: Any, default: float) -> float:
    """0 is a real answer; only a missing / non-numeric value falls back to the default."""
    if value is None:
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return num if math.isfinite(num) else default


class JevJudgeService:
    def is_jev_configured(self) -> bool:
        return bool(get_typesafe_api_key() or get_openrouter_api_key())

    async def _evaluate_single_with_official_jev(
        self, client: AsyncTypeSafeClient, item: Dict[str, Any]
    ) -> Tuple[str, str, float, float]:
        state = {
            "source": item.get("source_badge", ""),
            "author": item.get("author_handle") or item.get("author", ""),
            "title": item.get("raw_title", ""),
            "content": (item.get("raw_text") or "")[:900],
            "links": [lk.get("url") for lk in (item.get("project_links") or [])[:4]],
            "has_demo_video": bool(item.get("video_url")),
            "metrics": item.get("metrics", {}),
        }
        evidence = (item.get("project_evidence") or "").strip()
        if evidence:
            # README / model-card excerpt fetched from the linked repo, so Jev judges the project itself.
            state["project_evidence"] = evidence[:1500]

        questions = {
            "category": Choice(
                instructions=(
                    "Classify this item for an AI builder/enthusiast radar tracking cool new models, "
                    "open-source repos, creative generation (video/image/audio/3D), local GPU hacks, "
                    "and clever apps built around AI."
                ),
                criteria={
                    "MODEL_WEIGHTS": "New AI model release, open weights, fine-tune, benchmark breakthrough, or LLM/VLM drop.",
                    "IMAGE_VIDEO_AUDIO": "Image/video/music/TTS/voice-clone/avatar/3D generation model, LoRA, or ComfyUI workflow/node.",
                    "LOCAL_HACK": "Low-VRAM optimization, GGUF quantization, uncensored local run, free GPU/Colab/ModelScope deployment trick, or speed boost.",
                    "WILD_PROJECT": "Creative standalone project, weekend hack, dashboard, or vertical app built USING AI/LLMs/APIs.",
                    "AGENT_TOOL": "Developer tool, AI browser, computer-use agent, coding assistant, CLI, SDK, or MCP tool.",
                    "NOISE": "Generic opinion, engagement bait, politics, pure crypto price talk, vague hype without any concrete tool/model/technique.",
                },
            ),
            "playability": Choice(
                instructions="How immediately usable or testable is the thing described?",
                criteria={
                    "READY_NOW": "Open-source code, open weights, HuggingFace Space, free download, live web app, or reproducible tutorial available right now.",
                    "DEMO_PAPER": "Research paper, technical blog, or real product demo video shown, but code/access is partial or paid.",
                    "WAITLIST_HYPE": "Teaser/waitlist only or no tangible artifact yet.",
                },
            ),
            "utility_score": Score(
                instructions="Rate how genuinely novel, fun, practical, or technically impressive this is for an AI builder.",
                criteria=[
                    "Trivial noise or repetitive fluff",
                    "Minor incremental update",
                    "Solid useful tool, workflow, or repo",
                    "High-impact release, clever hack, or must-bookmark resource",
                    "Breakthrough model/speedup or extraordinarily cool playable AI project",
                ],
            ),
            "is_hype_bait": Noul(
                instructions="Is this post mostly exaggerated clickbait or marketing fluff lacking real substance?"
            ),
        }

        resp = await client.system_one(state=state, questions=questions)
        cat_ans = resp.answers.get("category")
        play_ans = resp.answers.get("playability")
        score_ans = resp.answers.get("utility_score")
        hype_ans = resp.answers.get("is_hype_bait")

        category = getattr(cat_ans, "choice", None) or "WILD_PROJECT"
        playability = getattr(play_ans, "choice", None) or "DEMO_PAPER"
        raw_score = _num_or_default(getattr(score_ans, "score", None), 2.5)  # 0.0 to 4.0; 0 stays 0
        jev_score = min(99.0, max(0.0, round((raw_score / 4.0) * 100.0, 1)))
        raw_hype = _num_or_default(getattr(hype_ans, "noul", None), 0.18)  # 0.0 to 1.0; 0 stays 0
        hype_prob = round(min(1.0, max(0.0, raw_hype)) * 100.0, 1)
        return category, playability, jev_score, hype_prob

    @staticmethod
    def _fallback_heuristic_judge(item: Dict[str, Any]) -> Tuple[str, str, float, float]:
        txt = f"{item.get('raw_title', '')} {item.get('raw_text', '')}".lower()
        links = item.get("project_links") or []
        kinds = {lk.get("kind") for lk in links}

        if any(w in txt for w in ("comfyui", "lora", "video", "diffusion", "tts", "voice", "music", "avatar", "lip-sync", "3d", "flux", "minimax", "moss")):
            cat = "IMAGE_VIDEO_AUDIO"
        elif any(w in txt for w in ("gguf", "vram", "12gb", "24gb", "quant", "uncensored", "abliterated", "modelscope", "colab", "显存", "t/s")):
            cat = "LOCAL_HACK"
        elif any(w in txt for w in ("open weights", "open-weights", "qwen", "deepseek", "gemma", "llama", "checkpoint", "huggingface")):
            cat = "MODEL_WEIGHTS"
        elif any(w in txt for w in ("browser", "computer use", "claude code", "cursor", "mcp", "cli", "agent", "autopilot")):
            cat = "AGENT_TOOL"
        else:
            cat = "WILD_PROJECT"

        play = "READY_NOW" if kinds.intersection({"github", "huggingface", "hf_space", "website", "platform"}) else "DEMO_PAPER"
        score = min(95.0, max(45.0, float(item.get("signal_score", 60.0))))
        return cat, play, score, 15.0

    async def evaluate_batch(
        self,
        items: List[Dict[str, Any]],
        prepare: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> Dict[str, JevResult]:
        """
        Returns {item_id: JevResult}. Keyword-fallback results are tagged HEURISTIC so the
        database keeps them out of the "already judged" set and retries them on the next scan.

        `prepare(item)` (optional) runs per item right before it is judged, e.g. to attach a
        README excerpt, so each item is scored as soon as its own evidence arrives.
        """
        if not items:
            return {}
        results: Dict[str, JevResult] = {}
        api_key = get_typesafe_api_key()

        def _fallback(it: Dict[str, Any]) -> JevResult:
            return JevResult(*self._fallback_heuristic_judge(it), source=HEURISTIC)

        if api_key:
            sem = asyncio.Semaphore(16)
            try:
                async with AsyncTypeSafeClient(api_key=api_key) as client:
                    async def _worker(it: Dict[str, Any]) -> None:
                        if prepare is not None:
                            try:
                                await prepare(it)
                            except Exception as e:  # evidence is optional
                                logger.debug(f"prepare skipped ({it['id']}): {e}")
                        async with sem:
                            try:
                                values = await asyncio.wait_for(
                                    self._evaluate_single_with_official_jev(client, it),
                                    timeout=11.0,
                                )
                                results[it["id"]] = JevResult(*values, source=OFFICIAL)
                            except Exception as e:
                                logger.warning(f"Official Jev item eval fallback ({it['id']}): {e}")
                                results[it["id"]] = _fallback(it)

                    await asyncio.gather(*[_worker(it) for it in items])
                return results
            except Exception as e:
                logger.error(f"Official TypeSafe client batch error: {e}")

        for it in items:
            if it["id"] not in results:
                results[it["id"]] = _fallback(it)
        return results

    @staticmethod
    def _contains_mostly_chinese(text: str) -> bool:
        cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
        return cjk >= 10

    async def translate_and_distill_batch(
        self, items: List[Dict[str, Any]], model_override: str = ""
    ) -> Dict[str, Tuple[str, List[str]]]:
        """
        Distills surviving items (whether English, Arabic, Japanese, or Chinese) into:
        - zh_title: crisp 1-line Chinese title highlighting what it is + key numbers/edge
        - zh_highlights: 2-3 track-specific bullet points tailored to item jev_category
        """
        if not items:
            return {}
        out: Dict[str, Tuple[str, List[str]]] = {}
        or_key = get_openrouter_api_key()
        proxy = get_system_proxy()
        model_name = (model_override or settings.OPENROUTER_MODEL or "deepseek/deepseek-v4-flash").strip()

        if or_key:
            chunks = [items[start : start + 4] for start in range(0, len(items), 4)]
            sem = asyncio.Semaphore(6)

            async def _translate_chunk(
                client: httpx.AsyncClient, chunk: List[Dict[str, Any]]
            ) -> None:
                payload_items = [
                    {
                        "id": it["id"],
                        "category": it.get("jev_category") or "PENDING",
                        "playability": it.get("jev_playability") or "PENDING",
                        "source": it.get("source_badge", ""),
                        "title": it.get("raw_title", ""),
                        "text": (it.get("raw_text") or "")[:420],
                        "links": [lk.get("url") for lk in (it.get("project_links") or [])[:3]],
                    }
                    for it in chunk
                ]
                prompt = (
                    "你是硬核 AI 极客情报编辑。将以下 AI 帖子逐条提炼为接地气的简体中文：\n"
                    "1. `zh_title`（≤38字）：一句话讲清【项目/模型名 + 核心功能 + 关键指标/卖点】，拒绝空话。\n"
                    "2. `zh_highlights`（2-3条，每条≤38字）：按 `category` 差异化提炼，严禁编造原文未提参数：\n"
                    "   - `MODEL_WEIGHTS`：参数/架构(MoE/DiT/多模态)/上下文；评测对比优势；开源协议与生态。\n"
                    "   - `IMAGE_VIDEO_AUDIO`：画质/一致性/控制力；速度或硬件要求(仅原文提及时)；ComfyUI/LoRA/试玩。\n"
                    "   - `LOCAL_HACK`：显存与量化规格(GGUF/FP8)；实测速度(tok/s)与引擎；关键优化手法。\n"
                    "   - `AGENT_TOOL`：自动化的具体工作流与痛点；形态(CLI/MCP/插件/模型)；开源或上手方式。\n"
                    "   - `WILD_PROJECT`：具体玩法(输入→产出)；实现巧思或模型组合；能否在线试玩/改源码。\n"
                    "   - `PENDING` 自动归类后按上述视角提炼。\n"
                    "严格只输出 JSON 数组：[{\"id\":\"...\",\"zh_title\":\"...\",\"zh_highlights\":[\"...\",\"...\"]}]\n\n"
                    f"待处理：\n{json.dumps(payload_items, ensure_ascii=False)}"
                )
                async with sem:
                    try:
                        resp = await client.post(
                            "https://openrouter.ai/api/v1/chat/completions",
                            headers={
                                "Authorization": f"Bearer {or_key}",
                                "Content-Type": "application/json",
                            },
                            json={
                                "model": model_name,
                                "messages": [{"role": "user", "content": prompt}],
                                "temperature": 0.2,
                            },
                        )
                        if resp.status_code == 200:
                            content = (
                                resp.json()
                                .get("choices", [{}])[0]
                                .get("message", {})
                                .get("content", "")
                            )
                            m_json = re.search(r"\[.*\]", content, re.DOTALL)
                            if m_json:
                                parsed = json.loads(m_json.group(0))
                                for entry in parsed:
                                    iid = entry.get("id")
                                    zt = (entry.get("zh_title") or "").strip()
                                    zh_list = [str(x).strip() for x in (entry.get("zh_highlights") or []) if str(x).strip()][:3]
                                    if iid and zt:
                                        out[iid] = (zt, zh_list)
                    except Exception as e:
                        logger.warning(f"OpenRouter Chinese digest warning: {e}")

            async with httpx.AsyncClient(proxy=proxy, timeout=22.0) as client:
                await asyncio.gather(*[_translate_chunk(client, c) for c in chunks])

        # Only return items actually translated (or already Chinese) so failed API calls retry next scan instead of locking English!
        for it in items:
            if it["id"] not in out and self._contains_mostly_chinese(it.get("raw_text", "")):
                raw_t = (it.get("raw_title") or "").strip()
                raw_lines = [ln.strip() for ln in (it.get("raw_text") or "").splitlines() if ln.strip()]
                bullets = raw_lines[1:4] if len(raw_lines) > 1 else raw_lines[:2]
                out[it["id"]] = (raw_t[:90], [b[:90] for b in bullets])

        return out


jev_judge = JevJudgeService()
