const I18N = {
  zh: {
    brandTitle: "AI 新物种猎手雷达",
    brandSub: "5 源无词捕获 · 书签收藏比提纯 · 评论区一楼穿透 · TypeSafe Jev 终审",
    sourcesLabel: "数据源 (勾谁看谁 & 扫谁)：",
    btnSelectAll: "全选",
    srcX: "𝕏 为你推荐 & 关注",
    srcHf: "🤗 HF 论文 & 飙升榜",
    srcGh: "📦 GitHub 日榜/月榜",
    srcRd: "👽 Reddit 高赞热帖",
    srcHn: "🟧 HN 深度文 & 手搓",
    btnDigest: "🏆 今日必读 Top 12",
    btnStarred: "⭐ 收藏夹",
    optJudge18: "Jev 精判 Top 18 条",
    optJudge26: "Jev 精判 Top 26 条",
    optJudge40: "Jev 精判 Top 40 条",
    btnScan: "⚡ 立即扫描已勾选源",
    btnScanBusy: "⏳ 正在多源抓取 + Jev 裁判打分中...",
    scanHint: "勾选上方数据源实时过滤列表；点「🏆 今日必读 Top 12」3 分钟扫完各渠道去重后的今日最精华 AI 知识与新品",
    catAll: "全部赛道",
    catInsight: "💡 深度新知 & 论文",
    catMedia: "🎬 视频·生图·语音·3D",
    catModel: "🧠 开源模型 & 权重",
    catLocal: "⚡ 低显存部署 / 白嫖算力",
    catWild: "🛠️ AI 实战野生项目",
    catAgent: "🤖 Agent / 自动化工具",
    searchPlaceholder: "搜项目名、模型、ComfyUI、GGUF、TTS、Agent...",
    chkReady: "🟢 只看立即可玩/已开源",
    chkVideo: "🎬 只看带演示视频",
    chkUnread: "👁 只看未读",
    freshPill: "🆕 新上榜",
    readOn: "已读",
    readOff: "✓",
    readTitle: "切换已读/未读（点开链接或展开原文也会自动标为已读）",
    noUnreadEmpty: "当前页没有未读条目 — 取消勾选「👁 只看未读」或翻到下一页查看更多。",
    time24h: "时间：24小时内",
    time3d: "时间：近 3 天",
    time7d: "时间：近 7 天",
    timeAll: "时间：全部历史",
    sortCombo: "排序：综合爆款度 (Jev + 20w查看 + 开源)",
    sortViews: "排序：🔥 查看量 (20w+ 爆款优先)",
    sortScore: "排序：纯 Jev 技术分 (高 → 低)",
    sortBookmarks: "排序：干货收藏密度 / Star",
    sortLatest: "排序：发布时间最新",
    sortRising: "排序：🚀 正在飙升 (涨速 · 小众优先)",
    risingBadge: (g) => `🚀 +${g}/小时`,
    risingTitle: "最近两次扫描之间的热度增速（星标 / 点赞 / 分数）",
    loadingFeed: "正在连接情报库...",
    btnCancel: "取消",
    authTitle: "管理员登录",
    authTip: "登录后可使用中文提炼翻译功能（浏览、扫描与收藏无需登录）。",
    lblAuthUser: "账号",
    lblAuthPass: "密码",
    btnLogin: "登录",
    btnSignInTop: "🔑 登录",
    btnSignedInFmt: (u) => `👤 ${u} (退出)`,
    noSourceEmpty: "未勾选任何数据源 — 请在上方勾选至少 1 个源头（如 📦 GitHub 暴涨新库）即可立即显示对应项目。",
    noItemsEmpty: "当前筛选下暂无条目 — 点击上方「⚡ 立即扫描已勾选源」一键抓取并由 Jev 判分入库！",
    zeroItems: "0 个精选项目",
    counterFmt: (total, p, tp) => `共 ${total} 条 · 第 ${p}/${tp} 页`,
    pageInfoFmt: (s, e, total, ps) =>
      `正在显示第 <strong>${s}-${e}</strong> 条 · 共 <strong>${total}</strong> 个精选项目（每页 ${ps} 条）`,
    prevPage: "← 上一页",
    nextPage: "下一页 →",
    btnBackTop: "↑ 顶部",
    btnTrPageEmpty: "🌐 翻译本页",
    btnTrPageAllDone: "✓ 本页已全译",
    btnTrPageCount: (n) => `🌐 翻译本页 (${n}条)`,
    btnTrTop10: "🌐 翻译前10页",
    btnTranslating: "⏳ 翻译中...",
    btnCardTr: "🌐 译",
    btnCardTrTitle: "用 DeepSeek 提炼为中文",
    btnCardShowRaw: "原",
    btnCardShowRawTitle: "切换查看原文标题与摘要",
    btnCardShowZh: "译",
    btnCardShowZhTitle: "切换查看已翻译的中文提炼",
    starOn: "★ 已藏",
    starOff: "☆ 收藏",
    videoPill: "▶ 视频演示",
    rawDetails: (who) => `展开原帖全文 (${who})`,
    origSource: "↗ 原帖来源",
    videoDirect: "🎬 视频直链",
    scoreJev: (s) => `Jev ${s}分`,
    scoreSig: (s) => `初筛 ${s}分`,
    bmLabel: (cnt, ratio) => `🔖 收藏 ${cnt}${ratio ? ` (收藏率 ${ratio}%)` : ""}`,
    viewsViralFmt: (v) => `🔥 ${v} 查看`,
    viewsFmt: (v) => `👁 ${v} 查看`,
    dlLabel: (cnt) => `⬇ 下载 ${cnt}`,
    catLabels: {
      DEEP_INSIGHT: "💡 深度新知/论文",
      IMAGE_VIDEO_AUDIO: "🎬 视觉·视频·音频·3D",
      MODEL_WEIGHTS: "🧠 开源模型/权重",
      LOCAL_HACK: "⚡ 低显存/白嫖算力",
      WILD_PROJECT: "🛠️ AI野生实战项目",
      AGENT_TOOL: "🤖 Agent/新工具",
      PENDING: "⏳ 待精判",
    },
    digestCounterFmt: (n, h) => `🏆 今日必读精选 ${n} 条（近 ${h}h 跨源去重 · 按含金量 #1–#${n} 排序）`,
    digestRoleShort: {
      HEADLINE: "🔥 重磅突破",
      INSIGHT: "💡 深度新知",
      BUILDER: "🛠️ 新锐工具",
    },
    playLabels: {
      READY_NOW: "🟢 立即可玩/已开源",
      DEMO_PAPER: "🟡 演示/论文先行",
      WAITLIST_HYPE: "⚪ 早期预告",
      PENDING: "待评估",
    },
  },
  en: {
    brandTitle: "AI Tech Radar",
    brandSub: "5-Source Zero-Keyword Discovery · Bookmark Ratio Signal · 1st-Reply Link Rescue · TypeSafe Jev Judge",
    sourcesLabel: "Sources (Filter & Scan):",
    btnSelectAll: "Select All",
    srcX: "𝕏 For You & Following",
    srcHf: "🤗 HF Papers & Trending",
    srcGh: "📦 GitHub Daily/Monthly",
    srcRd: "👽 Reddit Top Vetted",
    srcHn: "🟧 HN Frontpage & Show",
    btnDigest: "🏆 Daily Must-Read 12",
    btnStarred: "⭐ Starred",
    optJudge18: "Jev Judge Top 18",
    optJudge26: "Jev Judge Top 26",
    optJudge40: "Jev Judge Top 40",
    btnScan: "⚡ Scan Selected Sources",
    btnScanBusy: "⏳ Fetching Sources & Running Jev Judge...",
    scanHint: "Check/uncheck sources to filter live; click '🏆 Daily Must-Read 12' for a deduplicated 3-minute AI briefing",
    catAll: "All Tracks",
    catInsight: "💡 Deep Insights & Papers",
    catMedia: "🎬 Video · Image · Audio · 3D",
    catModel: "🧠 Open Models & Weights",
    catLocal: "⚡ Low-VRAM & Free GPU",
    catWild: "🛠️ Wild AI Builds",
    catAgent: "🤖 Agents & DevTools",
    searchPlaceholder: "Search repos, models, ComfyUI, GGUF, TTS, Agent...",
    chkReady: "🟢 Ready / Open-Source Only",
    chkVideo: "🎬 With Demo Video",
    chkUnread: "👁 Unread Only",
    freshPill: "🆕 NEW",
    readOn: "Read",
    readOff: "✓",
    readTitle: "Toggle read/unread (clicking links or expanding raw text marks read automatically)",
    noUnreadEmpty: "No unread items on this page — uncheck '👁 Unread Only' or try the next page.",
    time24h: "Time: Last 24h",
    time3d: "Time: Last 3 Days",
    time7d: "Time: Last 7 Days",
    timeAll: "Time: All Time",
    sortCombo: "Sort: Viral Rank (Jev + 200k Views + Open-Source)",
    sortViews: "Sort: 🔥 Views (200k+ Viral First)",
    sortScore: "Sort: Pure Jev Score (High → Low)",
    sortBookmarks: "Sort: Save Density / Stars",
    sortLatest: "Sort: Latest Published",
    sortRising: "Sort: 🚀 Rising Fast (growth · small first)",
    risingBadge: (g) => `🚀 +${g}/h`,
    risingTitle: "Heat gained per hour between the last two scans (stars / likes / points)",
    loadingFeed: "Connecting to intelligence database...",
    btnCancel: "Cancel",
    authTitle: "Admin Sign In",
    authTip: "Sign in as administrator to run manual Chinese translation (browsing, scan & bookmarks are open).",
    lblAuthUser: "Account",
    lblAuthPass: "Password",
    btnLogin: "Sign In",
    btnSignInTop: "🔑 Sign In",
    btnSignedInFmt: (u) => `👤 ${u} (Sign Out)`,
    noSourceEmpty: "No sources selected — check at least 1 source above (e.g. 📦 GitHub Surging Repos) to display items.",
    noItemsEmpty: "No items match current filters — click '⚡ Scan Selected Sources' above to fetch & score fresh projects!",
    zeroItems: "0 items",
    counterFmt: (total, p, tp) => `${total} items · Page ${p}/${tp}`,
    pageInfoFmt: (s, e, total, ps) =>
      `Showing <strong>${s}-${e}</strong> of <strong>${total}</strong> items (${ps} / page)`,
    prevPage: "← Prev",
    nextPage: "Next →",
    btnBackTop: "↑ Top",
    btnTrPageEmpty: "🌐 Translate Page",
    btnTrPageAllDone: "✓ Page Translated",
    btnTrPageCount: (n) => `🌐 Translate Page (${n})`,
    btnTrTop10: "🌐 Translate Top 10 Pages",
    btnTranslating: "⏳ Translating...",
    btnCardTr: "🌐 ZH",
    btnCardTrTitle: "Translate into Chinese via DeepSeek",
    btnCardShowRaw: "Raw",
    btnCardShowRawTitle: "Switch card to original post text",
    btnCardShowZh: "ZH",
    btnCardShowZhTitle: "Switch card to saved Chinese digest",
    starOn: "★ Starred",
    starOff: "☆ Star",
    videoPill: "▶ Video Demo",
    rawDetails: (who) => `View Full Raw Post (${who})`,
    origSource: "↗ Source Post",
    videoDirect: "🎬 Direct Video",
    scoreJev: (s) => `Jev ${s}`,
    scoreSig: (s) => `Sig ${s}`,
    bmLabel: (cnt, ratio) => `🔖 ${cnt}${ratio ? ` (${ratio}% saved)` : ""}`,
    viewsViralFmt: (v) => `🔥 ${v} views`,
    viewsFmt: (v) => `👁 ${v} views`,
    dlLabel: (cnt) => `⬇ ${cnt}`,
    catLabels: {
      DEEP_INSIGHT: "💡 Deep Insight / Paper",
      IMAGE_VIDEO_AUDIO: "🎬 Vision · Video · Audio · 3D",
      MODEL_WEIGHTS: "🧠 Open Models / Weights",
      LOCAL_HACK: "⚡ Low-VRAM / Free GPU",
      WILD_PROJECT: "🛠️ Wild AI Project",
      AGENT_TOOL: "🤖 Agent / DevTool",
      PENDING: "⏳ Unjudged",
    },
    digestCounterFmt: (n, h) => `🏆 Top ${n} Must-Reads (last ${h}h across sources)`,
    digestRoleShort: {
      HEADLINE: "🔥 Major Drop",
      INSIGHT: "💡 Deep Insight",
      BUILDER: "🛠️ Builder Tool",
    },
    playLabels: {
      READY_NOW: "🟢 Ready / Open-Source",
      DEMO_PAPER: "🟡 Demo / Paper",
      WAITLIST_HYPE: "⚪ Early Teaser",
      PENDING: "Pending",
    },
  },
};

const SOURCE_BADGE_EN = {
  "X 为你推荐": "X For You",
  "X 正在关注": "X Following",
  "X 关注时间线": "X Following",
  "X 热榜联动": "X Cross-Trending",
  "X 开源高热": "X Open-Weights",
  "X 硬核新知": "X Deep Insight",
  "X 源头大神": "X Primary Lab/VIP",
  "HuggingFace 飙升": "HF Trending",
  "HF Space 试玩榜": "HF Space",
  "HF 每日论文": "HF Daily Paper",
  "GitHub 暴涨新库": "GitHub Surging",
  "GitHub 今日飙升": "GitHub Daily #Trending",
  "GitHub 月度霸榜": "GitHub Monthly Top",
  "GitHub 新锐黑马": "GitHub Fresh AI",
  "HN 极客手搓": "Show HN",
  "HN 深度热议": "HN Frontpage",
};

const READ_STORAGE_KEY = "ai_radar_read_ids";
const MAX_STORED_READ_IDS = 800;

function _loadReadIds() {
  try {
    const arr = JSON.parse(localStorage.getItem(READ_STORAGE_KEY) || "[]");
    return Array.isArray(arr) ? new Set(arr.filter((x) => typeof x === "string" && x)) : new Set();
  } catch (_) {
    return new Set();
  }
}

const _readIdSet = _loadReadIds();

function _persistReadIds() {
  try {
    const arr = Array.from(_readIdSet);
    const trimmed = arr.length > MAX_STORED_READ_IDS ? arr.slice(arr.length - MAX_STORED_READ_IDS) : arr;
    localStorage.setItem(READ_STORAGE_KEY, JSON.stringify(trimmed));
  } catch (_) {}
}

function isItemRead(id) {
  return !!id && _readIdSet.has(id);
}

function setItemReadState(id, shouldBeRead) {
  if (!id) return;
  if (shouldBeRead) {
    _readIdSet.delete(id);
    _readIdSet.add(id);
    state.lastScanNewIds.delete(id);
  } else {
    _readIdSet.delete(id);
  }
  _persistReadIds();
}

function syncCardReadDom(cardEl, id) {
  if (!cardEl || !id) return;
  const dict = t();
  const read = isItemRead(id);
  cardEl.classList.toggle("is-read", read);
  if (read) {
    cardEl.classList.remove("is-fresh");
    cardEl.querySelector(".fresh-pill")?.remove();
  }
  const btn = cardEl.querySelector("[data-read-id]");
  if (btn) {
    btn.classList.toggle("is-read", read);
    btn.textContent = read ? dict.readOn : dict.readOff;
  }
}

const state = {
  uiLang: localStorage.getItem("ai_radar_ui_lang") === "en" ? "en" : "zh",
  starredOnly: false,
  digestMode: false,
  digestWindowHours: 24,
  category: "all",
  readyOnly: false,
  videoOnly: false,
  unreadOnly: false,
  q: "",
  sort: "combo",
  hours: 24,
  page: 1,
  pageSize: 10,
  effectivePageSize: 10,
  total: 0,
  totalPages: 1,
  currentItems: [],
  lastScanNewIds: new Set(),
  // Per-card language override: stores card IDs explicitly toggled away from default
  cardModeOverrides: {},
};

function isFreshItem(it) {
  if (!it || !it.id || isItemRead(it.id)) return false;
  if (state.lastScanNewIds.has(it.id)) return true;
  const disc = Number(it.discovered_at) || 0;
  return disc > 0 && Math.floor(Date.now() / 1000) - disc <= 2700;
}

function getVisibleItems() {
  return state.unreadOnly ? state.currentItems.filter((x) => !isItemRead(x.id)) : state.currentItems;
}

function t() {
  return I18N[state.uiLang] || I18N.zh;
}

function applyStaticI18n() {
  const dict = t();
  document.documentElement.lang = state.uiLang === "en" ? "en" : "zh-CN";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;
    if (dict[key] !== undefined) el.textContent = dict[key];
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.dataset.i18nPlaceholder;
    if (dict[key] !== undefined) el.placeholder = dict[key];
  });
  document.querySelectorAll("#ui-lang-switch .lang-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.uiLang === state.uiLang);
  });
  renderAuthButton();
}

function getCheckedSources() {
  return Array.from(document.querySelectorAll(".source-toggle input:checked")).map((el) => el.value);
}

function esc(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function updateCounts(sc) {
  if (!sc) return;
  for (const k of ["x", "huggingface", "github", "reddit", "hackernews", "starred"]) {
    const el = document.getElementById(`cnt-${k}`);
    if (el && sc[k] !== undefined) el.textContent = sc[k];
  }
}

function getSavedAuth() {
  try {
    return JSON.parse(localStorage.getItem("ai_radar_sb_auth") || "null");
  } catch (_) {
    return null;
  }
}

function setSavedAuth(sessionObj) {
  if (!sessionObj) {
    localStorage.removeItem("ai_radar_sb_auth");
  } else {
    localStorage.setItem("ai_radar_sb_auth", JSON.stringify(sessionObj));
  }
  renderAuthButton();
}

async function getValidAccessToken() {
  const sess = getSavedAuth();
  if (!sess || !sess.access_token) return "";
  const nowSec = Math.floor(Date.now() / 1000);
  if (sess.expires_at && sess.expires_at - nowSec < 90 && sess.refresh_token) {
    try {
      const r = await fetch("/api/auth/refresh", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: sess.refresh_token }),
      });
      if (r.ok) {
        const refreshed = await r.json();
        setSavedAuth(refreshed);
        return refreshed.access_token || "";
      }
      setSavedAuth(null);
      return "";
    } catch (_) {}
  }
  return sess.access_token;
}

function renderAuthButton() {
  const btn = document.getElementById("btn-auth-account");
  if (!btn) return;
  const dict = t();
  const sess = getSavedAuth();
  if (sess && sess.username) {
    btn.textContent = dict.btnSignedInFmt(sess.username);
  } else {
    btn.textContent = dict.btnSignInTop;
  }
}

let _pendingAuthResolve = null;
function openAuthModalForAction() {
  const modal = document.getElementById("auth-modal");
  const msg = document.getElementById("auth-msg");
  if (msg) msg.textContent = "";
  modal.classList.remove("hidden");
  document.getElementById("inp-auth-user")?.focus();
  return new Promise((resolve) => {
    _pendingAuthResolve = resolve;
  });
}

async function buildApiHeaders() {
  const h = { "Content-Type": "application/json" };
  const tok = await getValidAccessToken();
  if (tok) h["Authorization"] = `Bearer ${tok}`;
  const pwd = sessionStorage.getItem("ai_radar_admin_pwd") || "";
  if (pwd) h["X-Admin-Password"] = pwd;
  return h;
}

async function apiPost(url, bodyObj, timeoutMs = 65000) {
  const _fetchOnce = async () => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      return await fetch(url, {
        method: "POST",
        headers: await buildApiHeaders(),
        body: JSON.stringify(bodyObj || {}),
        signal: ctrl.signal,
      });
    } catch (err) {
      if (err && err.name === "AbortError") {
        throw new Error(state.uiLang === "en" ? `Request timed out (${Math.round(timeoutMs / 1000)}s)` : `请求超时 (${Math.round(timeoutMs / 1000)}秒)`);
      }
      throw err;
    } finally {
      clearTimeout(timer);
    }
  };
  let res = await _fetchOnce();
  if (res.status === 401) {
    const errBody = await res.text();
    if (errBody.includes("AUTH_REQUIRED")) {
      const loggedIn = await openAuthModalForAction();
      if (!loggedIn) {
        throw new Error(state.uiLang === "en" ? "Sign-in cancelled" : "未登录管理员账号，操作已取消");
      }
    } else {
      const promptMsg =
        state.uiLang === "en"
          ? "Enter your RADAR_ADMIN_PASSWORD:"
          : "请输入管理员口令 (RADAR_ADMIN_PASSWORD)：";
      const entered = window.prompt(promptMsg, "");
      if (!entered || !entered.trim()) {
        throw new Error(state.uiLang === "en" ? "Password required (401)" : "未输入口令，操作已取消");
      }
      sessionStorage.setItem("ai_radar_admin_pwd", entered.trim());
    }
    res = await _fetchOnce();
  }
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`HTTP ${res.status}: ${errText.slice(0, 120)}`);
  }
  return res.json();
}

async function loadStatus() {
  try {
    const headers = await buildApiHeaders();
    const res = await fetch(`/api/status?hours=${encodeURIComponent(state.hours)}`, { headers });
    const d = await res.json();
    renderAuthButton();
    updateCounts(d.source_counts);
  } catch (e) {
    console.error(e);
  }
}

function updateTranslatePageButton() {
  const btn = document.getElementById("btn-translate-page");
  if (!btn) return;
  const dict = t();
  const visible = getVisibleItems();
  if (!visible.length) {
    btn.disabled = true;
    btn.textContent = dict.btnTrPageEmpty;
    return;
  }
  const untranslated = visible.filter((x) => !(x.zh_translated && x.zh_title));
  if (untranslated.length === 0) {
    btn.disabled = true;
    btn.textContent = dict.btnTrPageAllDone;
  } else {
    btn.disabled = false;
    btn.textContent = dict.btnTrPageCount(untranslated.length);
  }
}

function renderPagination(total, page, totalPages, pageSize) {
  const bar = document.getElementById("pagination-bar");
  if (!bar) return;
  const dict = t();
  if (!total || total <= 0) {
    bar.classList.add("hidden");
    bar.innerHTML = "";
    return;
  }

  bar.classList.remove("hidden");
  const startIdx = (page - 1) * pageSize + 1;
  const endIdx = Math.min(total, page * pageSize);

  const pages = [];
  if (totalPages <= 7) {
    for (let p = 1; p <= totalPages; p++) pages.push(p);
  } else {
    pages.push(1);
    if (page > 3) pages.push("...");
    const winStart = Math.max(2, page - 1);
    const winEnd = Math.min(totalPages - 1, page + 1);
    for (let p = winStart; p <= winEnd; p++) pages.push(p);
    if (page < totalPages - 2) pages.push("...");
    pages.push(totalPages);
  }

  const pageBtns = pages
    .map((p) => {
      if (p === "...") return `<span class="page-dots">…</span>`;
      const activeCls = p === page ? " active" : "";
      return `<button class="page-btn${activeCls}" type="button" data-page="${p}">${p}</button>`;
    })
    .join("");

  bar.innerHTML = `
    <div class="page-info">${dict.pageInfoFmt(startIdx, endIdx, total, pageSize)}</div>
    <div class="page-controls">
      <button class="page-btn" type="button" data-page="${page - 1}" ${page <= 1 ? "disabled" : ""}>${esc(dict.prevPage)}</button>
      ${pageBtns}
      <button class="page-btn" type="button" data-page="${page + 1}" ${page >= totalPages ? "disabled" : ""}>${esc(dict.nextPage)}</button>
    </div>
  `;
}

function renderCardsFromState() {
  const grid = document.getElementById("cards-grid");
  const dict = t();
  const visible = getVisibleItems();
  const pageSizeUsed = state.effectivePageSize || state.pageSize;

  if (state.digestMode) {
    document.getElementById("result-counter").textContent =
      visible.length > 0 ? dict.digestCounterFmt(visible.length, state.digestWindowHours || 24) : dict.zeroItems;
  } else {
    document.getElementById("result-counter").textContent =
      state.total > 0 ? dict.counterFmt(state.total, state.page, state.totalPages) : dict.zeroItems;
  }

  if (!visible.length) {
    const checked = getCheckedSources();
    let msg = dict.noItemsEmpty;
    if (!state.starredOnly && !state.digestMode && checked.length === 0) {
      msg = dict.noSourceEmpty;
    } else if (state.unreadOnly && state.currentItems.length > 0) {
      msg = dict.noUnreadEmpty;
    }
    grid.innerHTML = `<div class="empty-state">${esc(msg)}</div>`;
    renderPagination(state.digestMode ? 0 : state.total, state.page, state.totalPages, pageSizeUsed);
    updateTranslatePageButton();
    return;
  }

  grid.innerHTML = visible.map(renderCard).join("");
  renderPagination(state.digestMode ? 0 : state.total, state.page, state.totalPages, pageSizeUsed);
  updateTranslatePageButton();
}

let _loadAbortCtrl = null;
let _loadSeq = 0;

async function loadItems() {
  if (_loadAbortCtrl) {
    _loadAbortCtrl.abort();
    _loadAbortCtrl = null;
  }
  const seq = ++_loadSeq;
  const grid = document.getElementById("cards-grid");
  const checked = getCheckedSources();

  if (state.digestMode) {
    const ctrl = new AbortController();
    _loadAbortCtrl = ctrl;
    try {
      const res = await fetch(`/api/digest?hours=${encodeURIComponent(state.hours || 24)}&limit=12`, {
        signal: ctrl.signal,
      });
      const data = await res.json();
      if (seq !== _loadSeq) return;
      updateCounts(data.source_counts);
      state.currentItems = data.items || [];
      state.total = data.total ?? state.currentItems.length;
      state.page = 1;
      state.totalPages = 1;
      state.effectivePageSize = 12;
      state.digestWindowHours = data.window_hours || 24;
      renderCardsFromState();
    } catch (err) {
      if (err && err.name === "AbortError") return;
      if (seq !== _loadSeq) return;
      state.currentItems = [];
      state.total = 0;
      grid.innerHTML = `<div class="empty-state">Error: ${esc(err.message)}</div>`;
      renderPagination(0, 1, 1, state.pageSize);
      updateTranslatePageButton();
    }
    return;
  }

  if (!state.starredOnly && checked.length === 0) {
    state.currentItems = [];
    state.total = 0;
    state.totalPages = 1;
    state.effectivePageSize = state.pageSize;
    renderCardsFromState();
    return;
  }

  const pageSizeReq = state.unreadOnly ? 30 : state.pageSize;
  const params = new URLSearchParams();
  if (state.starredOnly) {
    params.set("starred", "true");
    params.set("source", "all");
  } else {
    params.set("source", checked.length === 5 ? "all" : checked.join(","));
  }
  params.set("category", state.category);
  if (state.readyOnly) params.set("playability", "READY_NOW");
  if (state.videoOnly) params.set("has_video", "true");
  if (state.q) params.set("q", state.q);
  params.set("sort", state.sort);
  params.set("hours", String(state.hours));
  params.set("page", String(state.page));
  params.set("page_size", String(pageSizeReq));

  const ctrl = new AbortController();
  _loadAbortCtrl = ctrl;
  try {
    const res = await fetch(`/api/items?${params.toString()}`, { signal: ctrl.signal });
    const data = await res.json();
    if (seq !== _loadSeq) return;
    updateCounts(data.source_counts);
    state.currentItems = data.items || [];
    state.total = data.total ?? state.currentItems.length;
    state.page = data.page || 1;
    state.totalPages = data.total_pages || 1;
    state.effectivePageSize = data.page_size || pageSizeReq;
    renderCardsFromState();
  } catch (err) {
    if (err && err.name === "AbortError") return;
    if (seq !== _loadSeq) return;
    state.currentItems = [];
    state.total = 0;
    grid.innerHTML = `<div class="empty-state">Error: ${esc(err.message)}</div>`;
    renderPagination(0, 1, 1, state.pageSize);
    updateTranslatePageButton();
  }
}

function formatRelativeAge(ts) {
  if (!ts) return "";
  const diffSec = Math.max(0, Math.floor(Date.now() / 1000) - Number(ts));
  if (state.uiLang === "en") {
    if (diffSec < 3600) return `${Math.max(1, Math.floor(diffSec / 60))}m ago`;
    if (diffSec < 86400) return `${(diffSec / 3600).toFixed(1).replace(/\.0$/, "")}h ago`;
    return `${Math.floor(diffSec / 86400)}d ago`;
  }
  if (diffSec < 3600) return `${Math.max(1, Math.floor(diffSec / 60))}分钟前`;
  if (diffSec < 86400) return `${(diffSec / 3600).toFixed(1).replace(/\.0$/, "")}小时前`;
  return `${Math.floor(diffSec / 86400)}天前`;
}

function formatViews(num) {
  const n = Number(num || 0);
  if (!n || n <= 0) return "";
  if (state.uiLang === "en") {
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`;
    if (n >= 1_000) return `${(n / 1_000).toFixed(1).replace(/\.0$/, "")}K`;
    return String(n);
  }
  if (n >= 10_000) {
    const wan = n / 10_000;
    return `${wan >= 100 ? Math.round(wan) : wan.toFixed(1).replace(/\.0$/, "")}万`;
  }
  return n.toLocaleString();
}

function renderMetrics(item) {
  const dict = t();
  const m = item.metrics || {};
  const parts = [];
  if (item.author_handle || item.author) {
    parts.push(`<span>👤 ${esc(item.author_handle || item.author)}</span>`);
  }
  const ageStr = formatRelativeAge(item.created_at_ts);
  if (ageStr) {
    parts.push(`<span>🕒 ${esc(ageStr)}</span>`);
  }
  if (m.views && Number(m.views) > 0) {
    const vNum = Number(m.views);
    const vText = formatViews(vNum);
    if (vNum >= 200_000) {
      parts.push(`<span class="views-viral" title="${vNum.toLocaleString()} views">${esc(dict.viewsViralFmt(vText))}</span>`);
    } else {
      parts.push(`<span class="views-stat" title="${vNum.toLocaleString()} views">${esc(dict.viewsFmt(vText))}</span>`);
    }
  }
  if (m.stars !== undefined) {
    const starParts = [`★ ${Number(m.stars).toLocaleString()}`];
    if (m.stars_today) {
      starParts.push(state.uiLang === "en" ? `+${Number(m.stars_today).toLocaleString()} today` : `今日 +${Number(m.stars_today).toLocaleString()}`);
    } else if (m.stars_month) {
      starParts.push(state.uiLang === "en" ? `+${Number(m.stars_month).toLocaleString()}/mo` : `本月 +${Number(m.stars_month).toLocaleString()}`);
    }
    parts.push(`<span class="bm-highlight">${esc(starParts.join(" · "))}</span>`);
  }
  if (m.paper_upvotes !== undefined) {
    parts.push(
      `<span class="bm-highlight">${esc(
        state.uiLang === "en" ? `🗳️ ${m.paper_upvotes} upvotes` : `🗳️ 论文投票 ${m.paper_upvotes}`
      )}</span>`
    );
  }
  if (m.bookmarks) {
    parts.push(
      `<span class="bm-highlight">${esc(dict.bmLabel(Number(m.bookmarks).toLocaleString(), m.bookmark_ratio))}</span>`
    );
  }
  if (m.likes && m.paper_upvotes === undefined && item.source !== "reddit") {
    parts.push(`<span>❤️ ${Number(m.likes).toLocaleString()}</span>`);
  }
  if (m.downloads) {
    parts.push(`<span>${esc(dict.dlLabel(Number(m.downloads).toLocaleString()))}</span>`);
  }
  if (m.points) {
    parts.push(`<span>▲ ${m.points} pts · 💬 ${m.comments || 0}</span>`);
  } else if (item.source === "reddit" && m.score !== undefined) {
    parts.push(
      `<span>${esc(
        state.uiLang === "en" ? `▲ ${m.score} upvotes · 💬 ${m.comments || 0}` : `▲ ${m.score} 赞 · 💬 ${m.comments || 0}`
      )}</span>`
    );
  }
  return parts.join("");
}

function proxyMediaUrl(rawUrl) {
  if (!rawUrl) return "";
  // encodeURIComponent leaves ' ( ) * ! ~ untouched; percent-encode them too so the result
  // only contains [A-Za-z0-9%._-] and can never break out of quoted HTML/inline-JS contexts.
  const encoded = encodeURIComponent(rawUrl).replace(
    /['()*!~]/g,
    (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`
  );
  return `/api/media?url=${encoded}`;
}

function extractRawHighlights(it) {
  const rawTitle = (it.raw_title || "").trim();
  const lines = String(it.raw_text || "")
    .split(/\r?\n/)
    .map((ln) => ln.trim())
    .filter((ln) => ln && ln !== rawTitle && !rawTitle.startsWith(ln.slice(0, 40)));
  if (lines.length) {
    return lines.slice(0, 3).map((ln) => (ln.length > 125 ? `${ln.slice(0, 125)}…` : ln));
  }
  // Fallback for 1-line link posts (e.g. HN / short X posts) before AI translation runs
  const fallback = [];
  const links = it.project_links || [];
  if (links.length && links[0].label) {
    fallback.push(
      state.uiLang === "en"
        ? `Linked resource: ${localizeLinkLabel(links[0])}`
        : `关联资源：${links[0].label}（点右上角「🌐 译」提炼核心结论）`
    );
  } else {
    fallback.push(
      state.uiLang === "en"
        ? "Single-line post — click '🌐 ZH' on this card to distill key takeaways"
        : "单行热帖 — 点击卡片右上角「🌐 译」由 AI 结合上下文提炼核心看点"
    );
  }
  return fallback;
}

function localizeBadge(b) {
  if (state.uiLang !== "en") return b;
  return SOURCE_BADGE_EN[b] || b;
}

function localizeLinkLabel(lk) {
  const raw = lk.label || "";
  if (state.uiLang !== "en") return raw;
  return raw
    .replace("HF Space 在线试玩", "HF Space Demo")
    .replace("HF 模型权重", "HF Model")
    .replace("项目官网 / 试玩", "Website / Demo");
}

function renderCard(it) {
  const dict = t();
  const finalScore = it.jev_evaluated ? Math.round(it.jev_score) : Math.round(it.signal_score);
  const scoreCls = finalScore >= 78 ? "score-badge high" : "score-badge";
  const scoreLabel = it.jev_evaluated ? dict.scoreJev(finalScore) : dict.scoreSig(finalScore);

  const playKey = it.jev_playability || "PENDING";
  const playLabel = dict.playLabels[playKey] || playKey;
  const catLabel = dict.catLabels[it.jev_category] || it.jev_category;

  const badges = (it.sources_merged && it.sources_merged.length ? it.sources_merged : [it.source_badge])
    .map((b) => `<span class="src-tag">${esc(localizeBadge(b))}</span>`)
    .join("");

  const hasZh = !!(it.zh_translated && it.zh_title);
  // Default card display follows UI language (zh -> Chinese if translated; en -> Raw English), unless user clicked card toggle
  const override = state.cardModeOverrides[it.id]; // "zh" | "raw" | undefined
  const showZh = hasZh && (override ? override === "zh" : state.uiLang === "zh");

  const title = showZh ? it.zh_title : it.raw_title || it.zh_title || "Untitled AI Project";
  const zhArr = showZh && Array.isArray(it.zh_highlights) && it.zh_highlights.length ? it.zh_highlights : null;
  const bulletArr = zhArr || extractRawHighlights(it);
  const highlights = bulletArr.map((h) => `<li>${esc(h)}</li>`).join("");
  const digestPill =
    state.digestMode && it.digest_rank
      ? `<span class="digest-rank-pill">TOP ${Number(it.digest_rank)} · ${esc(
          (dict.digestRoleShort && dict.digestRoleShort[it.digest_section]) || ""
        )}</span>`
      : "";

  const proxiedImg = proxyMediaUrl(it.image_url);
  const proxiedVid = proxyMediaUrl(it.video_url);

  let mediaHtml = "";
  if (proxiedVid) {
    const posterAttr = proxiedImg ? `poster="${esc(proxiedImg)}"` : "";
    const preloadMode = proxiedImg ? "none" : "metadata";
    mediaHtml = `
      <div class="media-box has-video">
        <span class="video-pill">${esc(dict.videoPill)}</span>
        <video
          controls
          preload="${preloadMode}"
          playsinline
          webkit-playsinline
          ${posterAttr}
          src="${esc(proxiedVid)}"
          onplay="const p=this.parentElement.querySelector('.video-pill');if(p)p.style.display='none';"
          onerror="const box=this.parentElement;if('${esc(proxiedImg)}'){box.innerHTML='<img loading=\\'lazy\\' src=\\'${esc(proxiedImg)}\\' alt=\\'preview\\' onerror=\\'this.parentElement.style.display=&quot;none&quot;\\' />';}else{box.style.display='none';}"
        ></video>
      </div>`;
  } else if (proxiedImg) {
    mediaHtml = `<div class="media-box"><img loading="lazy" src="${esc(proxiedImg)}" alt="preview" onerror="this.parentElement.style.display='none'" /></div>`;
  }

  const deliverableBtns = (it.project_links || [])
    .slice(0, 4)
    .map(
      (lk) =>
        `<a class="link-btn primary-deliverable" href="${esc(lk.url)}" target="_blank" rel="noopener">🔗 ${esc(
          localizeLinkLabel(lk)
        )}</a>`
    )
    .join("");

  const videoDl = proxiedVid
    ? `<a class="link-btn" href="${esc(proxiedVid)}" target="_blank" rel="noopener">${esc(dict.videoDirect)}</a>`
    : "";

  let trActionBtn = "";
  if (!hasZh) {
    trActionBtn = `<button class="card-tr-btn" data-tr-id="${esc(it.id)}" type="button" title="${esc(
      dict.btnCardTrTitle
    )}">${esc(dict.btnCardTr)}</button>`;
  } else if (showZh) {
    trActionBtn = `<button class="card-raw-btn" data-toggle-card-lang="${esc(
      it.id
    )}" data-target-mode="raw" type="button" title="${esc(dict.btnCardShowRawTitle)}">${esc(
      dict.btnCardShowRaw
    )}</button>`;
  } else {
    trActionBtn = `<button class="card-raw-btn active" data-toggle-card-lang="${esc(
      it.id
    )}" data-target-mode="zh" type="button" title="${esc(dict.btnCardShowZhTitle)}">${esc(
      dict.btnCardShowZh
    )}</button>`;
  }

  const read = isItemRead(it.id);
  const fresh = isFreshItem(it);
  const cardCls = `radar-card${read ? " is-read" : ""}${fresh ? " is-fresh" : ""}`;
  const freshHtml = fresh ? `<span class="fresh-pill">${esc(dict.freshPill)}</span>` : "";

  return `
    <article class="${cardCls}" data-card-id="${esc(it.id)}">
      <div class="card-top">
        ${freshHtml}
        ${digestPill}
        <span class="${scoreCls}">${esc(scoreLabel)}</span>
        <span class="play-badge play-${esc(playKey)}">${esc(playLabel)}</span>
        <span class="cat-tag">${esc(catLabel)}</span>
        ${badges}
        <span class="card-actions">
          ${trActionBtn}
          <button class="read-btn ${read ? "is-read" : ""}" data-read-id="${esc(it.id)}" type="button" title="${esc(
            dict.readTitle
          )}">${esc(read ? dict.readOn : dict.readOff)}</button>
          <button class="star-btn ${it.starred ? "starred" : ""}" data-star-id="${esc(it.id)}" type="button">
            ${esc(it.starred ? dict.starOn : dict.starOff)}
          </button>
        </span>
      </div>

      <h2 class="card-title">${esc(title)}</h2>
      ${highlights ? `<ul class="highlights-list">${highlights}</ul>` : ""}
      ${mediaHtml}

      <div class="metrics-row">${renderMetrics(it)}</div>

      <details class="raw-details">
        <summary>${esc(dict.rawDetails(it.author || localizeBadge(it.source_badge)))}</summary>
        <pre>${esc(it.raw_text)}</pre>
      </details>

      <div class="links-footer">
        ${deliverableBtns}
        ${it.original_url ? `<a class="link-btn" href="${esc(it.original_url)}" target="_blank" rel="noopener">${esc(dict.origSource)}</a>` : ""}
        ${videoDl}
      </div>
    </article>
  `;
}

async function translateItemsByIds(ids, triggerBtn, opts = {}) {
  if (!ids || !ids.length) return;
  const dict = t();
  const log = document.getElementById("scan-log");
  const oldLabel = triggerBtn ? triggerBtn.textContent : "";
  if (triggerBtn) {
    triggerBtn.disabled = true;
    triggerBtn.textContent = dict.btnTranslating;
  }
  if (!opts.silent) {
    log.textContent =
      state.uiLang === "en"
        ? `Translating ${ids.length} item(s) into Chinese via DeepSeek...`
        : `正在调用 DeepSeek 翻译提炼 ${ids.length} 条项目...`;
  }

  try {
    const d = await apiPost("/api/translate", { ids });
    const map = d.results || {};
    for (const it of state.currentItems) {
      if (map[it.id]) {
        it.zh_title = map[it.id].zh_title;
        it.zh_highlights = map[it.id].zh_highlights;
        it.zh_translated = 1;
        // Show Chinese immediately on translated card even if user was in EN mode!
        state.cardModeOverrides[it.id] = "zh";
      }
    }
    renderCardsFromState();
    if (!opts.silent) {
      log.textContent =
        state.uiLang === "en"
          ? `✅ Translated ${d.translated || 0} item(s) into Chinese and saved to database`
          : `✅ 已完成 ${d.translated || 0} 条中文提炼并永久入库（可点卡片右上角「原」随时对照原文）`;
    }
  } catch (e) {
    if (!opts.silent) {
      log.textContent = state.uiLang === "en" ? `❌ Translation error: ${e.message}` : `❌ 翻译失败: ${e.message}`;
    }
    if (triggerBtn) {
      triggerBtn.disabled = false;
      triggerBtn.textContent = oldLabel;
    }
  }
}

async function ensureHighValueTranslated() {
  // Backend /api/scan already distills 'Daily Must-Read Top 12' + Jev >= 66 items.
  // Only top up any remaining untranslated high-value items on the active view (never 100 low-score items).
  const missing = state.currentItems
    .filter((x) => !(x.zh_translated && x.zh_title) && (state.digestMode || (x.jev_evaluated && Number(x.jev_score) >= 66)))
    .map((x) => x.id)
    .slice(0, 12);
  if (missing.length > 0) {
    await translateItemsByIds(missing, null, { silent: true });
  }
}

async function triggerScan() {
  const dict = t();
  const btn = document.getElementById("btn-scan");
  const log = document.getElementById("scan-log");
  const checkedSources = getCheckedSources();
  if (!checkedSources.length) {
    alert(state.uiLang === "en" ? "Please select at least 1 data source!" : "请至少勾选 1 个数据源！");
    return;
  }
  const maxJudge = parseInt(document.getElementById("max-judge-select").value, 10) || 26;
  const hasAdmin = !!(getSavedAuth() && getSavedAuth().access_token);

  btn.disabled = true;
  btn.textContent = dict.btnScanBusy;
  log.textContent =
    state.uiLang === "en"
      ? hasAdmin
        ? `Fetching ${checkedSources.length} source(s), scoring fairly by channel & distilling Top 12 + ≥66 items...`
        : `Fetching ${checkedSources.length} source(s), rescuing hidden links & running official TypeSafe Jev...`
      : hasAdmin
        ? `正在并发拉取 ${checkedSources.length} 个源头、各栏目均衡送审 Jev，并自动精炼「今日必读」与 ≥66 分干货...`
        : `正在并发拉取 ${checkedSources.length} 个源头、穿透评论区隐藏链接并调用官方 Jev 打分（未登录仅抓取不自动翻译）...`;

  try {
    const d = await apiPost("/api/scan", { sources: checkedSources, max_judge: maxJudge });
    state.lastScanNewIds = new Set(Array.isArray(d.new_ids) ? d.new_ids : []);
    const newJ = d.jev_judged_new ?? 0;
    const oldJ = d.jev_judged_backlog ?? 0;
    const zhCnt = d.zh_distilled ?? 0;
    const zhSuffixEn = zhCnt > 0 ? ` · ZH distilled ${zhCnt}` : "";
    const zhSuffixZh = zhCnt > 0 ? ` · 精炼中文 ${zhCnt} 条` : "";
    const heur = d.jev_heuristic ?? 0;
    const heurEn = heur > 0 ? ` · ${heur} fell back to keyword guess (will retry)` : "";
    const heurZh = heur > 0 ? ` · ${heur} 条 Jev 调用失败暂用关键词估分（下次自动重评）` : "";
    log.textContent =
      state.uiLang === "en"
        ? `✅ Scan complete (${d.elapsed_sec}s): Fetched ${d.total_fetched} · New ${d.new_inserted} · Rescued links ${d.rescued_comment_links} · Jev judged ${d.jev_judged} (${newJ} new + ${oldJ} backlog, filtered ${d.noise_filtered} noise)${heurEn}${zhSuffixEn}`
        : `✅ 扫描完成 (${d.elapsed_sec}s)：抓回 ${d.total_fetched} 条 · 新增入库 ${d.new_inserted} 条 · 抠出隐藏链接 ${d.rescued_comment_links} 个 · Jev 精判 ${d.jev_judged} 条 (新帖 ${newJ} + 补评 ${oldJ}，剔除水贴 ${d.noise_filtered} 条)${heurZh}${zhSuffixZh}`;
    updateCounts(d.source_counts);
    state.page = 1;
    await loadItems();
    if (hasAdmin || d.admin_auto_translated) {
      await ensureHighValueTranslated();
    }
  } catch (e) {
    log.textContent = state.uiLang === "en" ? `❌ Scan failed: ${e.message}` : `❌ 扫描出错: ${e.message}`;
  } finally {
    btn.disabled = false;
    btn.textContent = t().btnScan;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  try {
    localStorage.removeItem("ai_radar_admin_pwd");
  } catch (_) {}
  applyStaticI18n();
  const starToggleBtn = document.getElementById("btn-starred-toggle");
  const digestToggleBtn = document.getElementById("btn-digest-toggle");

  function exitSpecialModes() {
    if (state.starredOnly) {
      state.starredOnly = false;
      starToggleBtn.classList.remove("active");
    }
    if (state.digestMode) {
      state.digestMode = false;
      digestToggleBtn?.classList.remove("active");
    }
  }

  // Global UI Language Switch (中文 / EN)
  document.getElementById("ui-lang-switch").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-ui-lang]");
    if (!btn) return;
    const nextLang = btn.dataset.uiLang;
    if (nextLang === state.uiLang) return;
    state.uiLang = nextLang;
    localStorage.setItem("ai_radar_ui_lang", nextLang);
    state.cardModeOverrides = {};
    applyStaticI18n();
    renderCardsFromState();
  });

  // Source toggle: immediately filters the list AND controls scan scope
  document.querySelectorAll(".source-toggle input").forEach((inp) => {
    inp.addEventListener("change", () => {
      inp.closest(".source-toggle").classList.toggle("checked", inp.checked);
      exitSpecialModes();
      state.page = 1;
      loadItems();
    });
  });

  document.getElementById("btn-select-all-sources").addEventListener("click", () => {
    document.querySelectorAll(".source-toggle input").forEach((inp) => {
      inp.checked = true;
      inp.closest(".source-toggle").classList.add("checked");
    });
    exitSpecialModes();
    state.page = 1;
    loadItems();
  });

  digestToggleBtn?.addEventListener("click", () => {
    state.digestMode = !state.digestMode;
    digestToggleBtn.classList.toggle("active", state.digestMode);
    if (state.digestMode && state.starredOnly) {
      state.starredOnly = false;
      starToggleBtn.classList.remove("active");
    }
    state.page = 1;
    loadItems();
  });

  starToggleBtn.addEventListener("click", () => {
    state.starredOnly = !state.starredOnly;
    starToggleBtn.classList.toggle("active", state.starredOnly);
    if (state.starredOnly && state.digestMode) {
      state.digestMode = false;
      digestToggleBtn?.classList.remove("active");
    }
    state.page = 1;
    loadItems();
  });

  document.getElementById("btn-scan").addEventListener("click", triggerScan);

  document.getElementById("btn-translate-page").addEventListener("click", (e) => {
    const ids = getVisibleItems()
      .filter((x) => !(x.zh_translated && x.zh_title))
      .map((x) => x.id);
    translateItemsByIds(ids, e.currentTarget);
  });

  // Category chips
  document.getElementById("category-chips").addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    document.querySelectorAll("#category-chips .chip").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    btn.scrollIntoView?.({ behavior: "smooth", inline: "center", block: "nearest" });
    if (state.digestMode) {
      state.digestMode = false;
      digestToggleBtn?.classList.remove("active");
    }
    state.category = btn.dataset.cat;
    state.page = 1;
    loadItems();
  });

  document.getElementById("chk-ready-only").addEventListener("change", (e) => {
    state.readyOnly = e.target.checked;
    state.page = 1;
    loadItems();
  });

  document.getElementById("chk-video-only").addEventListener("change", (e) => {
    state.videoOnly = e.target.checked;
    state.page = 1;
    loadItems();
  });

  document.getElementById("chk-unread-only")?.addEventListener("change", (e) => {
    state.unreadOnly = e.target.checked;
    state.page = 1;
    loadItems();
  });

  document.getElementById("time-select").addEventListener("change", (e) => {
    state.hours = parseInt(e.target.value, 10) || 0;
    state.page = 1;
    loadItems();
  });

  document.getElementById("sort-select").addEventListener("change", (e) => {
    state.sort = e.target.value;
    state.page = 1;
    loadItems();
  });

  let searchTimer = null;
  const searchInp = document.getElementById("search-input");
  searchInp.addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.q = e.target.value.trim();
      state.page = 1;
      loadItems();
    }, 240);
  });
  searchInp.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      clearTimeout(searchTimer);
      state.q = e.target.value.trim();
      state.page = 1;
      loadItems();
      e.target.blur();
    }
  });

  // Pagination click delegation
  document.getElementById("pagination-bar").addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-page]");
    if (!btn || btn.disabled) return;
    const targetPage = parseInt(btn.dataset.page, 10);
    if (!targetPage || targetPage === state.page) return;
    state.page = targetPage;
    await loadItems();
    document.querySelector(".filter-panel")?.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  // Card actions: single-card manual translate, raw/zh toggle, read state, outbound links, star
  const cardsGrid = document.getElementById("cards-grid");
  cardsGrid.addEventListener(
    "play",
    (e) => {
      const cardEl = e.target.closest?.("[data-card-id]");
      const cid = cardEl?.dataset.cardId;
      if (cid && !isItemRead(cid)) {
        setItemReadState(cid, true);
        syncCardReadDom(cardEl, cid);
      }
    },
    true
  );
  cardsGrid.addEventListener(
    "toggle",
    (e) => {
      if (e.target.matches?.("details.raw-details") && e.target.open) {
        const cardEl = e.target.closest("[data-card-id]");
        const cid = cardEl?.dataset.cardId;
        if (cid && !isItemRead(cid)) {
          setItemReadState(cid, true);
          syncCardReadDom(cardEl, cid);
        }
      }
    },
    true
  );
  cardsGrid.addEventListener("click", async (e) => {
    const outLink = e.target.closest("a.link-btn");
    if (outLink) {
      const cardEl = outLink.closest("[data-card-id]");
      const cid = cardEl?.dataset.cardId;
      if (cid && !isItemRead(cid)) {
        setItemReadState(cid, true);
        syncCardReadDom(cardEl, cid);
      }
      return;
    }

    const readBtn = e.target.closest("[data-read-id]");
    if (readBtn) {
      const cid = readBtn.dataset.readId;
      const nextRead = !isItemRead(cid);
      setItemReadState(cid, nextRead);
      if (state.unreadOnly && nextRead) {
        renderCardsFromState();
      } else {
        syncCardReadDom(readBtn.closest("[data-card-id]"), cid);
      }
      return;
    }

    const trBtn = e.target.closest("[data-tr-id]");
    if (trBtn) {
      await translateItemsByIds([trBtn.dataset.trId], trBtn);
      return;
    }

    const toggleBtn = e.target.closest("[data-toggle-card-lang]");
    if (toggleBtn) {
      const cid = toggleBtn.dataset.toggleCardLang;
      state.cardModeOverrides[cid] = toggleBtn.dataset.targetMode;
      renderCardsFromState();
      return;
    }

    const btn = e.target.closest("[data-star-id]");
    if (!btn) return;
    const id = btn.dataset.starId;
    try {
      const d = await apiPost("/api/star", { id });
      if (d.ok) {
        const target = state.currentItems.find((x) => x.id === id);
        if (target) target.starred = d.starred ? 1 : 0;
        const dict = t();
        btn.classList.toggle("starred", !!d.starred);
        btn.textContent = d.starred ? dict.starOn : dict.starOff;
        loadStatus();
      }
    } catch (err) {
      const log = document.getElementById("scan-log");
      if (log) log.textContent = `❌ ${err.message}`;
    }
  });

  // Admin Account Auth modal
  const authModal = document.getElementById("auth-modal");
  const closeAuth = (ok = false) => {
    authModal.classList.add("hidden");
    if (_pendingAuthResolve) {
      const r = _pendingAuthResolve;
      _pendingAuthResolve = null;
      r(ok);
    }
  };
  document.getElementById("btn-auth-account")?.addEventListener("click", async () => {
    const sess = getSavedAuth();
    if (sess && sess.username) {
      setSavedAuth(null);
      await loadStatus();
      return;
    }
    openAuthModalForAction();
  });
  document.getElementById("btn-close-auth")?.addEventListener("click", () => closeAuth(false));
  document.getElementById("btn-cancel-auth")?.addEventListener("click", () => closeAuth(false));
  authModal?.addEventListener("click", (e) => {
    if (e.target === authModal) closeAuth(false);
  });

  const submitAuth = async () => {
    const u = (document.getElementById("inp-auth-user")?.value || "").trim();
    const p = document.getElementById("inp-auth-pass")?.value || "";
    const msg = document.getElementById("auth-msg");
    const submitBtn = document.getElementById("btn-submit-auth");
    if (!u || !p) {
      msg.textContent = state.uiLang === "en" ? "Please enter username and password." : "请输入账号和密码";
      return;
    }
    submitBtn.disabled = true;
    msg.textContent = state.uiLang === "en" ? "Signing in..." : "正在登录...";
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: u, password: p }),
      });
      const d = await res.json();
      if (!res.ok || !d.ok) {
        msg.textContent = d.detail || (state.uiLang === "en" ? "Sign-in failed" : "账号或密码不正确");
        return;
      }
      document.getElementById("inp-auth-pass").value = "";
      setSavedAuth(d);
      closeAuth(true);
      await loadStatus();
    } catch (err) {
      msg.textContent = err.message;
    } finally {
      submitBtn.disabled = false;
    }
  };
  document.getElementById("btn-submit-auth")?.addEventListener("click", submitAuth);
  document.getElementById("inp-auth-user")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      document.getElementById("inp-auth-pass")?.focus();
    }
  });
  document.getElementById("inp-auth-pass")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") submitAuth();
  });

  // Floating Back-to-Top button for long mobile feeds
  const backTopBtn = document.getElementById("btn-back-top");
  if (backTopBtn) {
    let ticking = false;
    window.addEventListener(
      "scroll",
      () => {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(() => {
            backTopBtn.classList.toggle("hidden", window.scrollY < 560);
            ticking = false;
          });
        }
      },
      { passive: true }
    );
    backTopBtn.addEventListener("click", () => {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  renderAuthButton();
  loadItems();
});
