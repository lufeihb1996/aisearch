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
    def __init__(self) -> None:
        self._or_client: Optional[httpx.AsyncClient] = None
        self._or_proxy: Optional[str] = None
        self._or_loop: Optional[asyncio.AbstractEventLoop] = None

    def _get_openrouter_client(self, proxy: Optional[str]) -> httpx.AsyncClient:
        loop = asyncio.get_running_loop()
        if (
            self._or_client is None
            or self._or_client.is_closed
            or self._or_proxy != proxy
            or self._or_loop is not loop
        ):
            self._or_client = httpx.AsyncClient(
                proxy=proxy,
                timeout=httpx.Timeout(22.0, connect=8.0),
                limits=httpx.Limits(max_keepalive_connections=12, max_connections=24),
            )
            self._or_proxy = proxy
            self._or_loop = loop
        return self._or_client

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
                    "Classify this item for an AI builder & learner radar tracking breakthrough models, "
                    "deep technical knowledge/papers, open-source repos, creative generation (video/image/audio/3D), "
                    "local GPU hacks, and clever AI apps."
                ),
                criteria={
                    "MODEL_WEIGHTS": "New AI model release, open weights, fine-tune, or major LLM/VLM capability drop.",
                    "DEEP_INSIGHT": "High-value AI research paper, technical blog/essay, engineering postmortem, architecture/benchmark analysis, or actionable workflow/prompting lesson.",
                    "IMAGE_VIDEO_AUDIO": "Image/video/music/TTS/voice-clone/avatar/3D generation model, LoRA, or ComfyUI workflow/node.",
                    "LOCAL_HACK": "Low-VRAM optimization, GGUF quantization, uncensored local run, free GPU/Colab/ModelScope trick, or inference speedup.",
                    "WILD_PROJECT": "Creative standalone project, weekend hack, dashboard, vertical AI app, or high-signal open-source GitHub utility/networking/system tool (e.g. Tailscale tools, compilers, CLI apps).",
                    "AGENT_TOOL": "Developer tool, AI browser, computer-use agent, coding assistant, skill, CLI, SDK, or MCP tool.",
                    "NOISE": "Generic opinion, engagement bait, politics, pure crypto price talk, low-effort question, or vague hype without real substance.",
                },
            ),
            "playability": Choice(
                instructions="How immediately usable, reproducible, or learnable is the thing described?",
                criteria={
                    "READY_NOW": "Open-source code, open weights, HuggingFace Space, live web app, or a complete self-contained technical guide/recipe you can apply right now.",
                    "DEMO_PAPER": "Research paper, benchmark study, or product demo video shown, where code/access is partial or paid.",
                    "WAITLIST_HYPE": "Teaser/waitlist only or no tangible artifact/insight yet.",
                },
            ),
            "utility_score": Score(
                instructions=(
                    "Rate how genuinely novel, insightful, practical, or technically impressive this is for someone "
                    "who wants the best daily AI knowledge AND tools. Reward deep technical insights, breakthrough papers, "
                    "and real benchmarks just as highly as great open-source repos."
                ),
                criteria=[
                    "Noise, spam, newbie help request, or zero-substance chatter",
                    "Routine commentary, minor patch, or low-novelty wrapper",
                    "Decent incremental update, niche utility, or standard news item",
                    "Solid practical open-source tool, notable model or paper, strong benchmark, or insightful engineering post worth reading today",
                    "Major breakthrough model/paper, jaw-dropping technical feat or speedup, or must-try viral release",
                ],
            ),
            "is_hype_bait": Noul(
                instructions=(
                    "Is this post mostly empty clickbait, engagement farming, or pure marketing fluff WITHOUT tangible substance? "
                    "Score LOW (near 0) whenever the post ships verifiable open-source code, open model weights, a research paper, "
                    "real benchmarks, or a concrete technical demo — even if the title or feat sounds dramatic or surprising."
                )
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
        elif any(w in txt for w in ("open weights", "open-weights", "qwen", "deepseek", "gemma", "llama", "checkpoint")):
            cat = "MODEL_WEIGHTS"
        elif "paper" in kinds or any(w in txt for w in ("arxiv", "benchmark", "study", "ablation", "technical report", "post-training")):
            cat = "DEEP_INSIGHT"
        elif any(w in txt for w in ("browser", "computer use", "claude code", "cursor", "mcp", "skill", "cli", "agent", "autopilot")):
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
        budget_sec: Optional[float] = None,
    ) -> Dict[str, JevResult]:
        """
        Returns {item_id: JevResult}. Keyword-fallback results are tagged HEURISTIC so the
        database keeps them out of the "already judged" set and retries them on the next scan.

        `prepare(item)` (optional) runs per item right before it is judged, e.g. to attach a
        README excerpt, so each item is scored as soon as its own evidence arrives.
        If `budget_sec` is set and expires before all items finish, pending tasks are cancelled
        and all already-completed official scores are returned intact.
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
                                    timeout=10.0,
                                )
                                results[it["id"]] = JevResult(*values, source=OFFICIAL)
                            except asyncio.CancelledError:
                                raise
                            except Exception as e:
                                logger.warning(f"Official Jev item eval fallback ({it['id']}): {e}")
                                results[it["id"]] = _fallback(it)

                    worker_tasks = [asyncio.create_task(_worker(it)) for it in items]
                    if budget_sec is not None and budget_sec > 0:
                        done, pending = await asyncio.wait(worker_tasks, timeout=budget_sec)
                        for p in pending:
                            p.cancel()
                        if pending:
                            await asyncio.gather(*pending, return_exceptions=True)
                            logger.info(
                                "Jev batch hit %.1fs budget: saved %d/%d items",
                                budget_sec,
                                len(results),
                                len(items),
                            )
                        _ = done
                    else:
                        await asyncio.gather(*worker_tasks)
                return results
            except Exception as e:
                logger.error(f"Official TypeSafe client batch error: {e}")

        for it in items:
            if it["id"] not in results:
                results[it["id"]] = _fallback(it)
        return results

    @staticmethod
    def _contains_mostly_chinese(text: str) -> bool:
        """
        True only for genuine Chinese-authored titles/text — rejects Japanese (contains kana)
        and English items whose raw_text only carries our own Chinese metadata headers.
        """
        cleaned = (text or "").strip()
        if not cleaned or re.search(r"[\u3040-\u30ff]", cleaned):
            return False
        non_ws = re.sub(r"\s+", "", cleaned)
        if not non_ws:
            return False
        cjk = len(re.findall(r"[\u4e00-\u9fff]", non_ws))
        return cjk >= 6 and (cjk / len(non_ws)) >= 0.30

    async def translate_and_distill_batch(
        self,
        items: List[Dict[str, Any]],
        model_override: str = "",
        budget_sec: Optional[float] = None,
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
                        "text": (it.get("raw_text") or "")[:500],
                        "evidence": (it.get("project_evidence") or "")[:420],
                        "links": [lk.get("url") for lk in (it.get("project_links") or [])[:3]],
                    }
                    for it in chunk
                ]
                prompt = (
                    "你是硬核 AI 知识主编。请把以下 AI 帖子提炼成「5秒读完就能学到真东西」的简体中文卡片（严禁公关套话与编造参数）：\n"
                    "1. `zh_title`（≤38字）：一句话讲透【核心主体 + 到底做了什么/发现什么 + 最硬核的结论或数字】。\n"
                    "2. `zh_highlights`（2-3条，每条≤42字）：重点喂「知识增量」，让人不点原帖也看懂精髓：\n"
                    "   - `DEEP_INSIGHT`（论文/深度文/实测）：① 核心结论或反直觉发现；② 关键方法原理或对比数据；③ 对实战的直接启发（若含 HN 评论观点可点出）。\n"
                    "   - `MODEL_WEIGHTS`：架构/参数亮点；实测强在哪（对比谁）；开源协议与上手门槛。\n"
                    "   - `IMAGE_VIDEO_AUDIO`：画质/一致性/可控性突破点；硬件门槛或速度（仅原文提及时）；ComfyUI/试玩可用性。\n"
                    "   - `LOCAL_HACK`：显存与量化规格；实测速度与引擎；省显存/提速的核心技巧。\n"
                    "   - `AGENT_TOOL`：解决什么具体痛点；实现巧思或工作流形态（CLI/MCP/Skill）；怎么白嫖或安装。\n"
                    "   - `WILD_PROJECT`：输入什么→产出什么；背后怎么搭的；能否在线试玩或改源码。\n"
                    "   - `PENDING` 自动归类后按对应视角提炼。\n"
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

            client = self._get_openrouter_client(proxy)
            chunk_tasks = [asyncio.create_task(_translate_chunk(client, c)) for c in chunks]
            if budget_sec is not None and budget_sec > 0:
                _, pending = await asyncio.wait(chunk_tasks, timeout=budget_sec)
                for p in pending:
                    p.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
                    logger.info(
                        "Translation batch hit %.1fs budget: saved %d/%d items",
                        budget_sec,
                        len(out),
                        len(items),
                    )
            else:
                await asyncio.gather(*chunk_tasks)

        # Only auto-accept items whose own title is genuinely Chinese (never English/Japanese with metadata boilerplate).
        for it in items:
            raw_t = (it.get("raw_title") or "").strip()
            if it["id"] not in out and self._contains_mostly_chinese(raw_t):
                raw_lines = [ln.strip() for ln in (it.get("raw_text") or "").splitlines() if ln.strip()]
                bullets = raw_lines[1:4] if len(raw_lines) > 1 else raw_lines[:2]
                out[it["id"]] = (raw_t[:90], [b[:90] for b in bullets])

        return out


jev_judge = JevJudgeService()
