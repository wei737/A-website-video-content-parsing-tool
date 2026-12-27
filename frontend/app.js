(() => {
  "use strict";

  const STAGE_ORDER = ["parsing", "subtitle", "audio_asr", "vision", "summarizing"];
  const DETAIL_LABELS = {
    brief: "精简速览",
    standard: "标准笔记",
    deep: "深度精读",
  };
  const SOURCE_LABELS = {
    subtitle: "视频自带字幕",
    asr: "音频识别 ASR",
    none: "仅画面/元信息",
  };
  const PLATFORM_LABELS = {
    bilibili: "B站",
    youtube: "YouTube",
    douyin: "抖音",
    tiktok: "TikTok",
    xiaohongshu: "小红书",
    xigua: "西瓜视频",
    weibo: "微博",
    zhihu: "知乎",
    vimeo: "Vimeo",
    twitch: "Twitch",
    twitter: "X / Twitter",
    ted: "TED",
    coursera: "Coursera",
  };

  const state = {
    config: null,
    savedSecrets: { llm: "", vision: "", asr: "", sessdata: "" },
    presets: { llm: [], vision: [], asr: [] },
    history: [],
    currentTaskId: null,
    currentTask: null,
    previewMeta: null,
    detailLevel: "standard",
    eventSource: null,
    previewTimer: null,
    downloads: [],
    downloadPollTimer: null,
  };

  // DOM helper
  const $ = (id) => document.getElementById(id);

  const els = {
    sidebar: $("sidebar"),
    sidebarToggleBtn: $("sidebarToggleBtn"),
    brandHomeBtn: $("brandHomeBtn"),
    newTaskBtn: $("newTaskBtn"),
    historySearch: $("historySearch"),
    historyCount: $("historyCount"),
    historyList: $("historyList"),
    topbarTitle: $("topbarTitle"),
    apiStatusPill: $("apiStatusPill"),
    apiStatusDot: $("apiStatusDot"),
    apiStatusText: $("apiStatusText"),
    themeToggleBtn: $("themeToggleBtn"),
    openSettingsBtn: $("openSettingsBtn"),
    openDownloadsBtn: $("openDownloadsBtn"),
    dlActiveBadge: $("dlActiveBadge"),
    downloadsBackdrop: $("downloadsBackdrop"),
    downloadsDrawer: $("downloadsDrawer"),
    closeDownloadsBtn: $("closeDownloadsBtn"),
    downloadsList: $("downloadsList"),
    dlQualitySelect: $("dlQualitySelect"),
    dlAudioFmtSelect: $("dlAudioFmtSelect"),
    previewDownloadVideoBtn: $("previewDownloadVideoBtn"),
    previewDownloadAudioBtn: $("previewDownloadAudioBtn"),
    resDownloadVideoBtn: $("resDownloadVideoBtn"),
    resDownloadAudioBtn: $("resDownloadAudioBtn"),
    calloutOpenSettings: $("calloutOpenSettings"),
    setupCallout: $("setupCallout"),

    homeView: $("homeView"),
    taskView: $("taskView"),
    analyzeForm: $("analyzeForm"),
    videoUrlInput: $("videoUrlInput"),
    clearUrlBtn: $("clearUrlBtn"),
    startAnalyzeBtn: $("startAnalyzeBtn"),

    videoPreviewCard: $("videoPreviewCard"),
    previewCover: $("previewCover"),
    previewDuration: $("previewDuration"),
    previewTitle: $("previewTitle"),
    previewUploader: $("previewUploader"),
    previewBvid: $("previewBvid"),
    previewPageWrap: $("previewPageWrap"),
    previewPageSelect: $("previewPageSelect"),

    detailLevelGroup: $("detailLevelGroup"),
    optEnableAudio: $("optEnableAudio"),
    optEnableVision: $("optEnableVision"),
    optForceAsr: $("optForceAsr"),
    optForceRefresh: $("optForceRefresh"),
    visionExtraRow: $("visionExtraRow"),
    optMaxFrames: $("optMaxFrames"),
    optMaxFramesVal: $("optMaxFramesVal"),

    progressCard: $("progressCard"),
    progressTitle: $("progressTitle"),
    progressMessage: $("progressMessage"),
    progressPct: $("progressPct"),
    progressFill: $("progressFill"),
    cancelTaskBtn: $("cancelTaskBtn"),
    stageStepper: $("stageStepper"),
    taskErrorBanner: $("taskErrorBanner"),
    taskErrorText: $("taskErrorText"),
    retryFailedBtn: $("retryFailedBtn"),
    progressLogList: $("progressLogList"),

    resultWorkspace: $("resultWorkspace"),
    resCover: $("resCover"),
    resDuration: $("resDuration"),
    resTitleLink: $("resTitleLink"),
    resUploader: $("resUploader"),
    resBvid: $("resBvid"),
    resSourceBadge: $("resSourceBadge"),
    resVisionBadge: $("resVisionBadge"),
    resDetailBadge: $("resDetailBadge"),
    copyMdBtn: $("copyMdBtn"),
    downloadMdBtn: $("downloadMdBtn"),
    downloadZipBtn: $("downloadZipBtn"),
    reanalyzeBtn: $("reanalyzeBtn"),

    tldrCard: $("tldrCard"),
    tldrText: $("tldrText"),
    keywordList: $("keywordList"),
    framesTabCount: $("framesTabCount"),
    transcriptTabCount: $("transcriptTabCount"),
    tabSummary: $("tabSummary"),
    tabFrames: $("tabFrames"),
    tabTranscript: $("tabTranscript"),
    tabLogs: $("tabLogs"),
    framesGrid: $("framesGrid"),
    transcriptFilter: $("transcriptFilter"),
    transcriptList: $("transcriptList"),
    resultLogList: $("resultLogList"),
    chapterList: $("chapterList"),

    settingsBackdrop: $("settingsBackdrop"),
    settingsDrawer: $("settingsDrawer"),
    closeSettingsBtn: $("closeSettingsBtn"),
    cancelSettingsBtn: $("cancelSettingsBtn"),
    saveSettingsBtn: $("saveSettingsBtn"),

    cfgLlmPreset: $("cfgLlmPreset"),
    cfgLlmModel: $("cfgLlmModel"),
    cfgLlmBaseUrl: $("cfgLlmBaseUrl"),
    cfgLlmApiKey: $("cfgLlmApiKey"),
    llmKeyBadge: $("llmKeyBadge"),
    testLlmBtn: $("testLlmBtn"),
    testLlmResult: $("testLlmResult"),

    cfgVisionEnabled: $("cfgVisionEnabled"),
    cfgVisionUseMain: $("cfgVisionUseMain"),
    cfgVisionPreset: $("cfgVisionPreset"),
    cfgVisionModel: $("cfgVisionModel"),
    cfgVisionBaseUrl: $("cfgVisionBaseUrl"),
    cfgVisionApiKey: $("cfgVisionApiKey"),
    visionKeyBadge: $("visionKeyBadge"),
    cfgVisionMaxFrames: $("cfgVisionMaxFrames"),
    cfgVisionThreshold: $("cfgVisionThreshold"),
    testVisionBtn: $("testVisionBtn"),
    testVisionResult: $("testVisionResult"),

    cfgAsrEnabled: $("cfgAsrEnabled"),
    cfgAsrMode: $("cfgAsrMode"),
    cfgAsrLanguage: $("cfgAsrLanguage"),
    cfgAsrLocalModel: $("cfgAsrLocalModel"),
    asrLocalFields: $("asrLocalFields"),
    cfgAsrUseMain: $("cfgAsrUseMain"),
    cfgAsrPreset: $("cfgAsrPreset"),
    cfgAsrModel: $("cfgAsrModel"),
    cfgAsrBaseUrl: $("cfgAsrBaseUrl"),
    cfgAsrApiKey: $("cfgAsrApiKey"),
    asrKeyBadge: $("asrKeyBadge"),
    asrApiFields: $("asrApiFields"),
    testAsrBtn: $("testAsrBtn"),
    testAsrResult: $("testAsrResult"),

    cfgBiliSessdata: $("cfgBiliSessdata"),
    sessdataBadge: $("sessdataBadge"),
    cfgNetProxy: $("cfgNetProxy"),
    cfgNetBypassBili: $("cfgNetBypassBili"),
    cfgNetCookiesFile: $("cfgNetCookiesFile"),

    cfgSystemDesktopNotify: $("cfgSystemDesktopNotify"),
    cfgSystemBrowserNotify: $("cfgSystemBrowserNotify"),
    cfgSystemAutostart: $("cfgSystemAutostart"),
    testNotifyBtn: $("testNotifyBtn"),
    systemModeHint: $("systemModeHint"),

    lightboxModal: $("lightboxModal"),
    lightboxBackdrop: $("lightboxBackdrop"),
    lightboxClose: $("lightboxClose"),
    lightboxImg: $("lightboxImg"),
    lightboxTitle: $("lightboxTitle"),
    lightboxDesc: $("lightboxDesc"),
    lightboxJump: $("lightboxJump"),

    toastContainer: $("toastContainer"),
  };

  // Utilities
  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDuration(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${h}:${pad(m)}:${pad(r)}` : `${pad(m)}:${pad(r)}`;
  }

  function formatLogTime(iso) {
    if (!iso) return "";
    try {
      const d = new Date(iso);
      return d.toTimeString().slice(0, 8);
    } catch {
      return "";
    }
  }

  function showToast(msg, type = "info") {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    els.toastContainer.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s";
      setTimeout(() => el.remove(), 260);
    }, 3000);
  }

  async function apiFetch(url, options = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const isJson = (resp.headers.get("content-type") || "").includes("application/json");
    const data = isJson ? await resp.json() : await resp.text();
    if (!resp.ok) {
      const detail = typeof data === "object" && data?.detail ? data.detail : String(data || resp.statusText);
      throw new Error(detail);
    }
    return data;
  }

  // Safe lightweight Markdown renderer (offline-ready, no CDN)
  function sanitizeUrl(url) {
    const raw = String(url || "").trim();
    if (
      raw.startsWith("http://") ||
      raw.startsWith("https://") ||
      raw.startsWith("/api/")
    ) {
      return raw;
    }
    return "#";
  }

  function renderInline(text) {
    let out = escapeHtml(text);

    // Inline code first (protect content)
    const codeSlots = [];
    out = out.replace(/`([^`\n]+)`/g, (_, code) => {
      const idx = codeSlots.length;
      codeSlots.push(`<code>${code}</code>`);
      return `@@CODE${idx}@@`;
    });

    // Images inline
    out = out.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, src) => {
      const safe = sanitizeUrl(src);
      return `<figure class="md-figure" data-img="${escapeHtml(safe)}" data-alt="${escapeHtml(alt)}"><img src="${escapeHtml(safe)}" alt="${escapeHtml(alt)}" loading="lazy" />${alt ? `<figcaption>${alt}</figcaption>` : ""}</figure>`;
    });

    // Links (highlight video timestamp jump links)
    out = out.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
      const safe = sanitizeUrl(href);
      const isTs = /^\d{1,2}:\d{2}(:\d{2})?$/.test(label.trim()) && safe.startsWith("http");
      const cls = isTs ? ' class="md-timestamp"' : "";
      return `<a${cls} href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    });

    // Bold & italic
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");

    // Restore inline code
    out = out.replace(/@@CODE(\d+)@@/g, (_, idx) => codeSlots[Number(idx)] || "");
    return out;
  }

  function renderMarkdown(md) {
    if (!md) return '<p style="color:var(--text-muted)">暂无总结内容</p>';
    const lines = String(md).replace(/\r\n/g, "\n").split("\n");
    const html = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      // Fenced code block
      if (/^```/.test(line.trim())) {
        const lang = line.trim().slice(3).trim();
        const codeLines = [];
        i++;
        while (i < lines.length && !/^```/.test(lines[i].trim())) {
          codeLines.push(lines[i]);
          i++;
        }
        i++;
        html.push(`<pre><code class="lang-${escapeHtml(lang)}">${escapeHtml(codeLines.join("\n"))}</code></pre>`);
        continue;
      }

      // Blank line
      if (!line.trim()) {
        i++;
        continue;
      }

      // Horizontal rule
      if (/^(-{3,}|\*{3,}|_{3,})$/.test(line.trim())) {
        html.push("<hr />");
        i++;
        continue;
      }

      // Headings
      const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        const lvl = hMatch[1].length;
        html.push(`<h${lvl}>${renderInline(hMatch[2].trim())}</h${lvl}>`);
        i++;
        continue;
      }

      // Blockquote
      if (line.trim().startsWith(">")) {
        const qLines = [];
        while (i < lines.length && lines[i].trim().startsWith(">")) {
          qLines.push(lines[i].trim().replace(/^>\s?/, ""));
          i++;
        }
        html.push(`<blockquote>${qLines.map((l) => renderInline(l)).join("<br />")}</blockquote>`);
        continue;
      }

      // Table
      if (
        line.includes("|") &&
        i + 1 < lines.length &&
        /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])
      ) {
        const parseRow = (r) =>
          r
            .trim()
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((c) => c.trim());
        const headers = parseRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          rows.push(parseRow(lines[i]));
          i++;
        }
        const thead = `<thead><tr>${headers.map((h) => `<th>${renderInline(h)}</th>`).join("")}</tr></thead>`;
        const tbody = `<tbody>${rows
          .map((r) => `<tr>${r.map((c) => `<td>${renderInline(c)}</td>`).join("")}</tr>`)
          .join("")}</tbody>`;
        html.push(`<table>${thead}${tbody}</table>`);
        continue;
      }

      // Unordered list
      if (/^\s*[-*+]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*+]\s+/, ""));
          i++;
        }
        html.push(`<ul>${items.map((it) => `<li>${renderInline(it)}</li>`).join("")}</ul>`);
        continue;
      }

      // Ordered list
      if (/^\s*\d+\.\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
          i++;
        }
        html.push(`<ol>${items.map((it) => `<li>${renderInline(it)}</li>`).join("")}</ol>`);
        continue;
      }

      // Standalone image line
      const imgOnly = line.trim().match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/);
      if (imgOnly) {
        html.push(renderInline(line.trim()));
        i++;
        continue;
      }

      // Paragraph
      const pLines = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(#{1,4}\s+|```|>|[-*+]\s+|\d+\.\s+|(-{3,}|\*{3,}))/.test(lines[i].trim())
      ) {
        pLines.push(lines[i]);
        i++;
      }
      html.push(`<p>${pLines.map((l) => renderInline(l)).join("<br />")}</p>`);
    }

    return html.join("\n");
  }

  // Theme
  function initTheme() {
    const saved = localStorage.getItem("bilinote-theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);
  }

  function toggleTheme() {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("bilinote-theme", next);
  }

  // Views
  function closeEventStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
  }

  function showHomeView() {
    closeEventStream();
    state.currentTaskId = null;
    state.currentTask = null;
    els.homeView.classList.remove("hidden");
    els.taskView.classList.add("hidden");
    els.topbarTitle.textContent = "新建总结";
    renderHistoryList();
    els.sidebar.classList.remove("open");
  }

  function showTaskView() {
    els.homeView.classList.add("hidden");
    els.taskView.classList.remove("hidden");
    els.sidebar.classList.remove("open");
  }

  // Config & Presets
  function normalizePresets(presetsObj) {
    if (!presetsObj || typeof presetsObj !== "object") {
      return { llm: [], vision: [], asr: [] };
    }
    const toList = (val) => {
      if (Array.isArray(val)) return val;
      if (val && typeof val === "object") {
        return Object.entries(val).map(([id, item]) => ({ id, ...item }));
      }
      return [];
    };
    return {
      llm: toList(presetsObj.llm),
      vision: toList(presetsObj.vision),
      asr: toList(presetsObj.asr),
    };
  }

  function populatePresetSelect(selectEl, list) {
    selectEl.innerHTML = '<option value="">— 选择预设快速填充 —</option>';
    list.forEach((p, idx) => {
      const opt = document.createElement("option");
      opt.value = String(idx);
      opt.textContent = p.label || p.name || p.id || `预设 ${idx + 1}`;
      selectEl.appendChild(opt);
    });
  }

  function updateApiStatusBadge() {
    const cfg = state.config;
    if (!cfg) return;
    const ok = Boolean(cfg.has_llm_key || (cfg.llm?.base_url || "").includes("localhost") || (cfg.llm?.base_url || "").includes("127.0.0.1"));
    els.apiStatusDot.className = `status-dot ${ok ? "ok" : "warn"}`;
    els.apiStatusText.textContent = ok
      ? `${cfg.llm?.model || "已配置模型"}`
      : "未配置大模型 API Key";
    els.setupCallout.classList.toggle("hidden", ok);
  }

  async function loadConfig() {
    try {
      const cfg = await apiFetch("/api/config");
      state.config = cfg;
      state.presets = normalizePresets(cfg.presets);
      populatePresetSelect(els.cfgLlmPreset, state.presets.llm);
      populatePresetSelect(els.cfgVisionPreset, state.presets.vision);
      populatePresetSelect(els.cfgAsrPreset, state.presets.asr);

      // Sync home defaults
      if (cfg.vision) {
        els.optEnableVision.checked = Boolean(cfg.vision.enabled);
        const mf = Number(cfg.vision.max_frames) || 8;
        els.optMaxFrames.value = String(mf);
        els.optMaxFramesVal.textContent = String(mf);
        els.visionExtraRow.classList.toggle("hidden", !els.optEnableVision.checked);
      }
      if (cfg.asr) {
        els.optEnableAudio.checked = Boolean(cfg.asr.enabled);
      }
      updateApiStatusBadge();
    } catch (err) {
      showToast(`读取配置失败：${err.message}`, "error");
    }
  }

  function syncSettingsVisibility() {
    const visionUseMain = els.cfgVisionUseMain.checked;
    document.querySelectorAll(".vision-custom-api").forEach((el) => {
      el.classList.toggle("hidden", visionUseMain);
    });

    const isAsrApi = els.cfgAsrMode.value === "api";
    els.asrApiFields.classList.toggle("hidden", !isAsrApi);
    els.asrLocalFields.classList.toggle("hidden", isAsrApi);

    const asrUseMain = els.cfgAsrUseMain.checked;
    document.querySelectorAll(".asr-custom-api").forEach((el) => {
      el.classList.toggle("hidden", asrUseMain);
    });
  }

  function resetSecretInputsEncrypted() {
    document.querySelectorAll(".secret-input").forEach((input) => {
      input.type = "password";
      input.dataset.pinned = "";
    });
  }

  async function openSettings() {
    let secrets = { llm_api_key: "", vision_api_key: "", asr_api_key: "", bilibili_sessdata: "" };
    let sysStatus = { autostart: false, tray_mode: false, desktop_notify: true, browser_notify: true };
    try {
      const [cfg, sec, sys] = await Promise.all([
        apiFetch("/api/config"),
        apiFetch("/api/config/secrets"),
        apiFetch("/api/system/status"),
      ]);
      state.config = cfg;
      secrets = sec || secrets;
      sysStatus = sys || sysStatus;
    } catch (err) {
      showToast(`读取配置失败：${err.message}`, "error");
    }

    state.savedSecrets = {
      llm: secrets.llm_api_key || "",
      vision: secrets.vision_api_key || "",
      asr: secrets.asr_api_key || "",
      sessdata: secrets.bilibili_sessdata || "",
    };

    const cfg = state.config;
    resetSecretInputsEncrypted();
    if (cfg) {
      els.cfgLlmBaseUrl.value = cfg.llm?.base_url || "";
      els.cfgLlmModel.value = cfg.llm?.model || "";
      els.cfgLlmApiKey.value = state.savedSecrets.llm;
      els.llmKeyBadge.textContent = cfg.has_llm_key ? "已保存（点击可查看明文）" : "未设置";

      els.cfgVisionEnabled.checked = Boolean(cfg.vision?.enabled);
      els.cfgVisionUseMain.checked = Boolean(cfg.vision?.use_main_api);
      els.cfgVisionBaseUrl.value = cfg.vision?.base_url || "";
      els.cfgVisionModel.value = cfg.vision?.model || "";
      els.cfgVisionApiKey.value = state.savedSecrets.vision;
      els.visionKeyBadge.textContent = cfg.has_vision_key ? "已保存（点击可查看明文）" : "未设置";
      els.cfgVisionMaxFrames.value = String(cfg.vision?.max_frames || 8);
      els.cfgVisionThreshold.value = String(cfg.vision?.scene_threshold ?? 0.28);

      els.cfgAsrEnabled.checked = Boolean(cfg.asr?.enabled);
      els.cfgAsrMode.value = cfg.asr?.mode || "api";
      els.cfgAsrLanguage.value = cfg.asr?.language || "zh";
      const localChoices = ["small", "base", "medium", "large-v3-turbo", "tiny"];
      els.cfgAsrLocalModel.value = localChoices.includes(cfg.asr?.model) ? cfg.asr.model : "small";
      els.cfgAsrUseMain.checked = Boolean(cfg.asr?.use_main_api);
      els.cfgAsrBaseUrl.value = cfg.asr?.base_url || "";
      els.cfgAsrModel.value = localChoices.includes(cfg.asr?.model) ? "FunAudioLLM/SenseVoiceSmall" : (cfg.asr?.model || "");
      els.cfgAsrApiKey.value = state.savedSecrets.asr;
      els.asrKeyBadge.textContent = cfg.has_asr_key ? "已保存（点击可查看明文）" : "未设置";

      els.cfgBiliSessdata.value = state.savedSecrets.sessdata;
      els.sessdataBadge.textContent = cfg.has_sessdata ? "已保存（点击可查看明文）" : "未设置";

      els.cfgNetProxy.value = cfg.network?.proxy || "";
      els.cfgNetBypassBili.checked = cfg.network?.proxy_bypass_bilibili !== false;
      els.cfgNetCookiesFile.value = cfg.network?.cookies_file || "";

      els.cfgSystemDesktopNotify.checked = cfg.system?.desktop_notify !== false;
      els.cfgSystemBrowserNotify.checked = Boolean(cfg.system?.browser_notify);
    }

    els.cfgSystemAutostart.checked = Boolean(sysStatus.autostart);
    els.systemModeHint.innerHTML = sysStatus.tray_mode
      ? "当前运行模式：<strong>后台托盘静默运行中</strong>（无终端窗口，右键右下角 BiliNote 托盘图标可打开网页或退出）。"
      : "当前运行模式：<strong>终端窗口模式</strong>。关闭终端后双击 <code>BiliNote.vbs</code> 或 <code>start.bat</code> 即可无黑框后台驻留托盘运行。";

    [els.testLlmResult, els.testVisionResult, els.testAsrResult].forEach((el) => {
      el.classList.add("hidden");
      el.textContent = "";
    });
    syncSettingsVisibility();
    els.settingsBackdrop.classList.remove("hidden");
    els.settingsDrawer.classList.remove("hidden");
  }

  function closeSettings() {
    resetSecretInputsEncrypted();
    els.settingsBackdrop.classList.add("hidden");
    els.settingsDrawer.classList.add("hidden");
  }

  async function saveSettings() {
    const cfg = state.config || {};
    const diffSecret = (inputVal, prevSaved) => {
      const trimmed = inputVal.trim();
      if (trimmed === prevSaved) return "__KEEP__";
      return trimmed;
    };

    const asrMode = els.cfgAsrMode.value;
    const asrModel = asrMode === "local" ? els.cfgAsrLocalModel.value : els.cfgAsrModel.value.trim();

    const payload = {
      llm: {
        provider: cfg.llm?.provider || "custom",
        base_url: els.cfgLlmBaseUrl.value.trim(),
        api_key: diffSecret(els.cfgLlmApiKey.value, state.savedSecrets.llm),
        model: els.cfgLlmModel.value.trim(),
      },
      vision: {
        enabled: els.cfgVisionEnabled.checked,
        use_main_api: els.cfgVisionUseMain.checked,
        base_url: els.cfgVisionBaseUrl.value.trim(),
        api_key: diffSecret(els.cfgVisionApiKey.value, state.savedSecrets.vision),
        model: els.cfgVisionModel.value.trim(),
        max_frames: Math.min(20, Math.max(2, Number(els.cfgVisionMaxFrames.value) || 8)),
        scene_threshold: Math.min(0.9, Math.max(0.05, Number(els.cfgVisionThreshold.value) || 0.28)),
      },
      asr: {
        enabled: els.cfgAsrEnabled.checked,
        mode: asrMode,
        use_main_api: els.cfgAsrUseMain.checked,
        base_url: els.cfgAsrBaseUrl.value.trim(),
        api_key: diffSecret(els.cfgAsrApiKey.value, state.savedSecrets.asr),
        model: asrModel,
        language: els.cfgAsrLanguage.value.trim() || "zh",
      },
      bilibili: {
        sessdata: diffSecret(els.cfgBiliSessdata.value, state.savedSecrets.sessdata),
      },
      network: {
        proxy: els.cfgNetProxy.value.trim(),
        proxy_bypass_bilibili: els.cfgNetBypassBili.checked,
        cookies_file: els.cfgNetCookiesFile.value.trim(),
      },
      system: {
        desktop_notify: els.cfgSystemDesktopNotify.checked,
        browser_notify: els.cfgSystemBrowserNotify.checked,
      },
    };

    try {
      els.saveSettingsBtn.disabled = true;
      await apiFetch("/api/config", { method: "PUT", body: JSON.stringify(payload) });
      await loadConfig();
      closeSettings();
      showToast("配置已保存到本地", "success");
    } catch (err) {
      showToast(`保存失败：${err.message}`, "error");
    } finally {
      els.saveSettingsBtn.disabled = false;
    }
  }

  async function testConfigTarget(target, resultEl, btnEl) {
    const payload = { target };
    const maybeKey = (val, prev) => {
      const t = val.trim();
      if (t === prev) return undefined;
      return t;
    };
    if (target === "llm") {
      payload.base_url = els.cfgLlmBaseUrl.value.trim() || undefined;
      payload.model = els.cfgLlmModel.value.trim() || undefined;
      const k = maybeKey(els.cfgLlmApiKey.value, state.savedSecrets.llm);
      if (k !== undefined) payload.api_key = k;
    } else if (target === "vision") {
      payload.use_main_api = els.cfgVisionUseMain.checked;
      payload.base_url = (payload.use_main_api ? els.cfgLlmBaseUrl.value : els.cfgVisionBaseUrl.value).trim() || undefined;
      payload.model = els.cfgVisionModel.value.trim() || undefined;
      const k = payload.use_main_api
        ? maybeKey(els.cfgLlmApiKey.value, state.savedSecrets.llm)
        : maybeKey(els.cfgVisionApiKey.value, state.savedSecrets.vision);
      if (k !== undefined) payload.api_key = k;
    } else if (target === "asr") {
      payload.mode = els.cfgAsrMode.value;
      if (payload.mode === "local") {
        payload.model = els.cfgAsrLocalModel.value;
      } else {
        payload.use_main_api = els.cfgAsrUseMain.checked;
        payload.base_url = (payload.use_main_api ? els.cfgLlmBaseUrl.value : els.cfgAsrBaseUrl.value).trim() || undefined;
        payload.model = els.cfgAsrModel.value.trim() || undefined;
        const k = payload.use_main_api
          ? maybeKey(els.cfgLlmApiKey.value, state.savedSecrets.llm)
          : maybeKey(els.cfgAsrApiKey.value, state.savedSecrets.asr);
        if (k !== undefined) payload.api_key = k;
      }
    }

    btnEl.disabled = true;
    resultEl.classList.remove("hidden", "ok", "fail");
    resultEl.textContent = "正在测试连通性...";
    try {
      const res = await apiFetch("/api/config/test", { method: "POST", body: JSON.stringify(payload) });
      resultEl.classList.add(res.ok ? "ok" : "fail");
      resultEl.textContent = `${res.ok ? "✓" : "✕"} ${res.message}${res.latency_ms ? ` (${res.latency_ms}ms)` : ""}`;
    } catch (err) {
      resultEl.classList.add("fail");
      resultEl.textContent = `✕ 测试失败：${err.message}`;
    } finally {
      btnEl.disabled = false;
    }
  }

  // Video Preview
  function extractVideoInput(raw) {
    const text = String(raw || "").trim();
    const urlMatch = text.match(/https?:\/\/[^\s]+/i);
    if (urlMatch) return urlMatch[0];
    const bvMatch = text.match(/^BV[0-9A-Za-z]{10}$/);
    if (bvMatch) return `https://www.bilibili.com/video/${bvMatch[0]}`;
    return text;
  }

  function looksLikeVideoUrl(text) {
    return /^(https?:\/\/[a-z0-9.-]+\.[a-z]{2,}\/|BV[0-9A-Za-z]{10}$)/i.test(text);
  }

  async function fetchVideoPreview(rawInput) {
    const url = extractVideoInput(rawInput);
    if (!looksLikeVideoUrl(url)) {
      els.videoPreviewCard.classList.add("hidden");
      state.previewMeta = null;
      return;
    }
    els.videoPreviewCard.classList.remove("hidden");
    els.previewTitle.textContent = "正在解析视频信息...";
    els.previewUploader.textContent = "解析中";
    els.previewBvid.textContent = "";
    els.previewPageWrap.classList.add("hidden");

    try {
      const meta = await apiFetch("/api/video/preview", {
        method: "POST",
        body: JSON.stringify({ url }),
      });
      state.previewMeta = meta;
      els.previewCover.src = meta.cover_proxy_url || "";
      els.previewDuration.textContent = formatDuration(meta.duration);
      els.previewTitle.textContent = meta.title || meta.bvid;
      const pName = meta.platform_name || PLATFORM_LABELS[meta.platform] || meta.platform || "视频";
      els.previewUploader.textContent = `${pName} · ${meta.uploader || "未知作者"}`;
      els.previewBvid.textContent = meta.bvid || "";

      if (Array.isArray(meta.pages) && meta.pages.length > 1) {
        els.previewPageSelect.innerHTML = "";
        meta.pages.forEach((p) => {
          const opt = document.createElement("option");
          opt.value = String(p.page);
          opt.textContent = `P${p.page} · ${p.part || "分P"} (${formatDuration(p.duration)})`;
          if (p.page === meta.page) opt.selected = true;
          els.previewPageSelect.appendChild(opt);
        });
        els.previewPageWrap.classList.remove("hidden");
      } else {
        els.previewPageWrap.classList.add("hidden");
      }
    } catch (err) {
      state.previewMeta = null;
      els.previewTitle.textContent = `解析提示：${err.message}`;
      els.previewUploader.textContent = "请检查链接是否有效";
    }
  }

  // History
  async function loadHistory() {
    try {
      const list = await apiFetch("/api/tasks");
      state.history = Array.isArray(list) ? list : [];
      renderHistoryList();
    } catch (err) {
      console.error("Failed to load history", err);
    }
  }

  function renderHistoryList() {
    const kw = els.historySearch.value.trim().toLowerCase();
    const filtered = state.history.filter((item) => {
      if (!kw) return true;
      return (
        (item.title || "").toLowerCase().includes(kw) ||
        (item.bvid || "").toLowerCase().includes(kw) ||
        (item.uploader || "").toLowerCase().includes(kw)
      );
    });

    els.historyCount.textContent = String(filtered.length);
    if (!filtered.length) {
      els.historyList.innerHTML = '<div class="history-empty">暂无匹配记录</div>';
      return;
    }

    els.historyList.innerHTML = filtered
      .map((item) => {
        const active = item.id === state.currentTaskId ? " active" : "";
        const thumb = item.cover_proxy_url
          ? `<img class="history-thumb" src="${escapeHtml(item.cover_proxy_url)}" alt="" loading="lazy" />`
          : `<div class="history-thumb"></div>`;
        const title = item.title || item.bvid || item.url;
        const pageSuffix = item.page > 1 ? ` P${item.page}` : "";
        return `
          <div class="history-item${active}" data-id="${escapeHtml(item.id)}">
            ${thumb}
            <div class="history-body">
              <div class="history-title" title="${escapeHtml(title)}">${escapeHtml(title)}</div>
              <div class="history-sub">
                <span class="h-status-dot ${escapeHtml(item.status)}"></span>
                <span>${escapeHtml(item.bvid || "解析中")}${pageSuffix}</span>
                ${item.duration ? `<span>· ${formatDuration(item.duration)}</span>` : ""}
              </div>
            </div>
            <button type="button" class="history-del" data-del="${escapeHtml(item.id)}" title="删除记录">✕</button>
          </div>
        `;
      })
      .join("");
  }

  function maybeRequestBrowserNotificationPermission() {
    if (!("Notification" in window)) return;
    if (state.config?.system?.desktop_notify !== false) return;
    if (!state.config?.system?.browser_notify) return;
    if (Notification.permission === "default") {
      Notification.requestPermission().catch(() => {});
    }
  }

  function showBrowserNotification(title, body, taskId) {
    // Avoid double OS notifications when backend Windows desktop notification is enabled.
    if (state.config?.system?.desktop_notify !== false) return;
    if (!state.config?.system?.browser_notify) return;
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    try {
      const n = new Notification(title, { body });
      n.onclick = () => {
        window.focus();
        if (taskId) openTask(taskId);
        n.close();
      };
    } catch {
      // Ignore browser restriction errors
    }
  }

  // Task Submission & SSE
  async function startAnalyzeTask(payload) {
    maybeRequestBrowserNotificationPermission();
    try {
      els.startAnalyzeBtn.disabled = true;
      const res = await apiFetch("/api/tasks", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await loadHistory();
      if (res.cached) {
        showToast("命中本地缓存，直接打开历史总结", "success");
      }
      await openTask(res.task_id);
    } catch (err) {
      showToast(`创建任务失败：${err.message}`, "error");
    } finally {
      els.startAnalyzeBtn.disabled = false;
    }
  }

  async function openTask(taskId) {
    closeEventStream();
    state.currentTaskId = taskId;
    showTaskView();
    renderHistoryList();

    try {
      const task = await apiFetch(`/api/tasks/${encodeURIComponent(taskId)}`);
      state.currentTask = task;
      renderTaskState(task);
      if (task.status === "queued" || task.status === "running") {
        subscribeTaskEvents(taskId);
      }
    } catch (err) {
      showToast(`加载任务失败：${err.message}`, "error");
      showHomeView();
    }
  }

  function renderLogs(container, logs) {
    if (!Array.isArray(logs) || !logs.length) {
      container.innerHTML = '<div class="log-row"><span class="log-msg">暂无日志</span></div>';
      return;
    }
    container.innerHTML = logs
      .map(
        (l) => `
        <div class="log-row">
          <span class="log-time">${escapeHtml(formatLogTime(l.timestamp))}</span>
          <span class="log-msg ${escapeHtml(l.level || "info")}">[${escapeHtml(l.progress ?? 0)}%] ${escapeHtml(l.message)}</span>
        </div>
      `
      )
      .join("");
    container.scrollTop = container.scrollHeight;
  }

  function updateStepper(currentStage, status) {
    const idx = STAGE_ORDER.indexOf(currentStage);
    els.stageStepper.querySelectorAll(".stage-step").forEach((el) => {
      const st = el.dataset.stage;
      const stIdx = STAGE_ORDER.indexOf(st);
      el.classList.remove("active", "done");
      if (status === "completed") {
        el.classList.add("done");
      } else if (idx >= 0) {
        if (stIdx < idx) el.classList.add("done");
        else if (stIdx === idx) el.classList.add("active");
      }
    });
  }

  function renderTaskState(task) {
    els.topbarTitle.textContent = task.title || task.bvid || "视频总结任务";

    if (task.status === "completed") {
      els.progressCard.classList.add("hidden");
      els.resultWorkspace.classList.remove("hidden");
      renderCompletedResult(task);
    } else {
      els.resultWorkspace.classList.add("hidden");
      els.progressCard.classList.remove("hidden");

      const pct = Math.min(100, Math.max(0, Number(task.progress) || 0));
      els.progressTitle.textContent = task.title || "正在解析 B 站视频...";
      els.progressPct.textContent = `${pct}%`;
      els.progressFill.style.width = `${pct}%`;

      const lastLog = Array.isArray(task.logs) && task.logs.length ? task.logs[task.logs.length - 1] : null;
      els.progressMessage.textContent = lastLog ? lastLog.message : `当前阶段：${task.stage || "初始化"}`;
      updateStepper(task.stage, task.status);
      renderLogs(els.progressLogList, task.logs || []);

      const isTerminal = task.status === "failed" || task.status === "cancelled";
      els.cancelTaskBtn.classList.toggle("hidden", isTerminal);
      if (isTerminal) {
        els.taskErrorBanner.classList.remove("hidden");
        els.taskErrorText.textContent =
          task.status === "cancelled" ? "任务已手动取消" : task.error || "未知错误";
      } else {
        els.taskErrorBanner.classList.add("hidden");
      }
    }
  }

  function subscribeTaskEvents(taskId) {
    closeEventStream();
    const es = new EventSource(`/api/tasks/${encodeURIComponent(taskId)}/events`);
    state.eventSource = es;

    es.onmessage = async (evt) => {
      if (!evt.data) return;
      try {
        const data = JSON.parse(evt.data);
        if (data.type === "ping") return;

        if (state.currentTask) {
          if (typeof data.progress === "number") state.currentTask.progress = data.progress;
          if (data.stage) state.currentTask.stage = data.stage;
          if (data.status) state.currentTask.status = data.status;
          if (data.title) state.currentTask.title = data.title;
          if (data.error) state.currentTask.error = data.error;
          if (data.type === "snapshot" && Array.isArray(data.logs)) {
            state.currentTask.logs = data.logs;
          } else if (data.message) {
            state.currentTask.logs = state.currentTask.logs || [];
            const last = state.currentTask.logs[state.currentTask.logs.length - 1];
            if (!last || last.message !== data.message || last.progress !== data.progress) {
              state.currentTask.logs.push({
                stage: data.stage || state.currentTask.stage || "",
                progress: data.progress ?? state.currentTask.progress ?? 0,
                message: data.message,
                level: data.level || "info",
                timestamp: data.timestamp || new Date().toISOString(),
              });
            }
          }
          renderTaskState(state.currentTask);
        }

        if (["completed", "failed", "cancelled"].includes(data.status) || data.level === "done") {
          closeEventStream();
          const full = await apiFetch(`/api/tasks/${encodeURIComponent(taskId)}`);
          state.currentTask = full;
          renderTaskState(full);
          loadHistory();
          if (full.status === "completed") {
            showToast("视频总结已生成！", "success");
            showBrowserNotification(
              "BiliNote · 总结已完成",
              `《${full.title || full.bvid}》${full.tldr ? "\n" + full.tldr.slice(0, 80) : ""}`,
              full.id
            );
          } else if (full.status === "failed") {
            showBrowserNotification(
              "BiliNote · 任务异常",
              `《${full.title || full.bvid}》${full.error || "请检查接口配置"}`,
              full.id
            );
          }
        }
      } catch (e) {
        console.warn("SSE parse error:", e);
      }
    };

    es.onerror = () => {
      // Fallback poll once if connection closes unexpectedly
      setTimeout(async () => {
        if (state.currentTaskId !== taskId) return;
        try {
          const full = await apiFetch(`/api/tasks/${encodeURIComponent(taskId)}`);
          state.currentTask = full;
          renderTaskState(full);
          if (["completed", "failed", "cancelled"].includes(full.status)) {
            closeEventStream();
            loadHistory();
          }
        } catch {
          // ignore
        }
      }, 1500);
    };
  }

  // Render Completed Task
  function renderCompletedResult(task) {
    const meta = task.meta || {};
    els.resCover.src = task.cover_proxy_url || meta.cover_proxy_url || "";
    els.resDuration.textContent = formatDuration(task.duration || meta.duration);
    els.resTitleLink.textContent = task.title || meta.title || task.bvid;
    els.resTitleLink.href = task.url || meta.url || `https://www.bilibili.com/video/${task.bvid}`;
    els.resUploader.textContent = `${meta.platform_name || PLATFORM_LABELS[task.platform] || "视频"} · ${task.uploader || meta.uploader || "未知作者"}`;
    els.resBvid.textContent = task.page > 1 ? `${task.bvid} · P${task.page}` : task.bvid;
    els.resSourceBadge.textContent = SOURCE_LABELS[task.transcript_source] || "内容解析";
    els.resDetailBadge.textContent = DETAIL_LABELS[task.detail_level] || "标准笔记";

    const frames = Array.isArray(task.keyframes) ? task.keyframes : [];
    const transcript = Array.isArray(task.transcript) ? task.transcript : [];
    const chapters = Array.isArray(task.chapters) ? task.chapters : [];
    const keywords = Array.isArray(task.keywords) ? task.keywords : [];

    if (frames.length > 0) {
      els.resVisionBadge.textContent = `视觉关键帧 × ${frames.length}`;
      els.resVisionBadge.classList.remove("hidden");
    } else {
      els.resVisionBadge.classList.add("hidden");
    }

    // TL;DR
    if (task.tldr || keywords.length) {
      els.tldrCard.classList.remove("hidden");
      els.tldrText.textContent = task.tldr || "";
      els.keywordList.innerHTML = keywords
        .map((k) => `<span class="keyword-tag"># ${escapeHtml(k)}</span>`)
        .join("");
    } else {
      els.tldrCard.classList.add("hidden");
    }

    // Tabs count
    els.framesTabCount.textContent = String(frames.length);
    els.transcriptTabCount.textContent = String(transcript.length);

    // Tab 1: Markdown
    els.tabSummary.innerHTML = renderMarkdown(task.summary_md || "");

    // Tab 2: Keyframes
    if (!frames.length) {
      els.framesGrid.innerHTML = '<div class="history-empty">本次分析未提取视频关键帧（可开启「图像识别辅助」后重新分析）</div>';
    } else {
      els.framesGrid.innerHTML = frames
        .map(
          (f) => `
          <div class="frame-card">
            <div class="frame-img-wrap" data-img="${escapeHtml(f.url)}" data-title="${escapeHtml(f.time_str + " " + (f.title || "关键帧"))}" data-desc="${escapeHtml(f.description || "")}" data-jump="${escapeHtml(f.jump_url || "#")}">
              <img src="${escapeHtml(f.url)}" alt="${escapeHtml(f.title || f.time_str)}" loading="lazy" />
              <span class="preview-duration">${escapeHtml(f.time_str)}</span>
            </div>
            <div class="frame-body">
              <div class="frame-head">
                <span class="frame-title">${escapeHtml(f.title || `关键帧 #${f.index}`)}</span>
                <a class="md-timestamp" href="${escapeHtml(f.jump_url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(f.time_str)} ↗</a>
              </div>
              ${f.description ? `<p class="frame-desc">${escapeHtml(f.description)}</p>` : ""}
              ${f.extracted_text ? `<div class="frame-ocr">${escapeHtml(f.extracted_text)}</div>` : ""}
            </div>
          </div>
        `
        )
        .join("");
    }

    // Tab 3: Transcript
    els.transcriptFilter.value = "";
    renderTranscriptRows(transcript, task);

    // Tab 4: Logs
    renderLogs(els.resultLogList, task.logs || []);

    // Sticky Chapters Rail
    if (!chapters.length) {
      els.chapterList.innerHTML = '<div class="rail-empty">当前总结未拆分独立章节</div>';
    } else {
      els.chapterList.innerHTML = chapters
        .map(
          (ch) => `
          <a class="chapter-item" href="${escapeHtml(ch.jump_url || "#")}" target="_blank" rel="noopener noreferrer">
            <div class="chapter-item-top">
              <span class="chapter-time">${escapeHtml(ch.time_str || formatDuration(ch.time_sec))}</span>
              <span class="chapter-title">${escapeHtml(ch.title)}</span>
            </div>
            ${ch.summary ? `<div class="chapter-summary">${escapeHtml(ch.summary)}</div>` : ""}
          </a>
        `
        )
        .join("");
    }

    // Default active tab
    switchResultTab("summary");
  }

  function buildVideoJump(task, seconds) {
    const s = Math.max(0, Math.floor(Number(seconds) || 0));
    const platform = task?.platform || task?.meta?.platform || "bilibili";
    const baseUrl = task?.url || task?.meta?.url || "";
    if (platform === "bilibili") {
      const bvid = task?.bvid || "";
      const page = Number(task?.page) || 1;
      if (!bvid) return baseUrl || "#";
      return page > 1
        ? `https://www.bilibili.com/video/${bvid}?p=${page}&t=${s}`
        : `https://www.bilibili.com/video/${bvid}?t=${s}`;
    }
    if (platform === "youtube" && baseUrl) {
      const sep = baseUrl.includes("?") ? "&" : "?";
      return `${baseUrl.replace(/([?&])t=\d+s?/i, "$1").replace(/[?&]$/, "")}${sep}t=${s}s`;
    }
    if (platform === "vimeo" && baseUrl) {
      return `${baseUrl.split("#")[0]}#t=${s}s`;
    }
    return baseUrl || "#";
  }

  function renderTranscriptRows(transcript, task) {
    const kw = els.transcriptFilter.value.trim().toLowerCase();
    const list = transcript.filter((seg) => !kw || (seg.text || "").toLowerCase().includes(kw));
    if (!list.length) {
      els.transcriptList.innerHTML = '<div class="history-empty">暂无逐字稿内容</div>';
      return;
    }
    els.transcriptList.innerHTML = list
      .map(
        (seg) => `
        <div class="transcript-row">
          <a class="md-timestamp" href="${escapeHtml(buildVideoJump(task, seg.start))}" target="_blank" rel="noopener noreferrer">${formatDuration(seg.start)}</a>
          <div class="transcript-text">${escapeHtml(seg.text)}</div>
        </div>
      `
      )
      .join("");
  }

  function switchResultTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    els.tabSummary.classList.toggle("hidden", tabName !== "summary");
    els.tabFrames.classList.toggle("hidden", tabName !== "frames");
    els.tabTranscript.classList.toggle("hidden", tabName !== "transcript");
    els.tabLogs.classList.toggle("hidden", tabName !== "logs");
  }

  function formatFileSize(bytes) {
    const b = Number(bytes) || 0;
    if (b <= 0) return "";
    if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
    if (b < 1024 * 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(1)} MB`;
    return `${(b / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }

  function openDownloadsDrawer() {
    els.downloadsBackdrop.classList.remove("hidden");
    els.downloadsDrawer.classList.remove("hidden");
    loadDownloads();
  }

  function closeDownloadsDrawer() {
    els.downloadsBackdrop.classList.add("hidden");
    els.downloadsDrawer.classList.add("hidden");
  }

  function renderDownloadsList() {
    const list = state.downloads || [];
    const activeCount = list.filter((j) => j.status === "queued" || j.status === "running").length;
    els.dlActiveBadge.textContent = String(activeCount);
    els.dlActiveBadge.classList.toggle("hidden", activeCount === 0);

    if (!list.length) {
      els.downloadsList.innerHTML =
        '<div class="history-empty">暂无下载任务。在首页粘贴视频链接，或在总结结果页点击「下载视频 / 仅下载音频」即可开始。</div>';
      return;
    }

    els.downloadsList.innerHTML = list
      .map((j) => {
        const isVideo = j.mode === "video";
        const modeTag = isVideo ? `MP4 · ${escapeHtml(j.quality || "1080p")}` : `音频 · ${escapeHtml((j.audio_format || "mp3").toUpperCase())}`;
        const pTag = escapeHtml(j.platform_name || PLATFORM_LABELS[j.platform] || j.platform || "视频");
        const sizeTag = j.file_size ? ` · ${formatFileSize(j.file_size)}` : "";
        const isActive = j.status === "queued" || j.status === "running";
        const pct = Math.min(100, Math.max(0, Number(j.progress) || 0));
        const statusText =
          j.status === "completed"
            ? "已完成"
            : j.status === "failed"
              ? `失败：${j.error || j.message || "未知错误"}`
              : j.status === "cancelled"
                ? "已取消"
                : `${pct}% · ${j.message || "准备中..."}`;

        let actions = "";
        if (j.status === "completed") {
          actions = `
            <a class="btn-primary btn-xs" href="${escapeHtml(j.download_url || `/api/downloads/${j.id}/file`)}" download>💾 浏览器保存</a>
            <button type="button" class="btn-outline btn-xs" data-dl-reveal="${escapeHtml(j.id)}">📂 打开目录</button>
            <button type="button" class="btn-ghost btn-xs btn-danger-ghost" data-dl-del="${escapeHtml(j.id)}">删除文件</button>
          `;
        } else if (isActive) {
          actions = `<button type="button" class="btn-outline btn-xs btn-danger-ghost" data-dl-cancel="${escapeHtml(j.id)}">取消下载</button>`;
        } else {
          actions = `<button type="button" class="btn-ghost btn-xs" data-dl-del="${escapeHtml(j.id)}">移除记录</button>`;
        }

        return `
          <div class="dl-item">
            <div class="dl-item-head">
              <div class="dl-item-title">${escapeHtml(j.title || j.bvid || j.url)}</div>
              <span class="meta-pill ${isVideo ? "pill-blue" : "pill-accent"}">${modeTag}</span>
            </div>
            <div class="dl-item-meta">
              <span>${pTag}</span>
              <span>· ${escapeHtml(statusText)}${sizeTag}</span>
            </div>
            ${isActive ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${pct}%"></div></div>` : ""}
            <div class="dl-item-actions">${actions}</div>
          </div>
        `;
      })
      .join("");
  }

  function ensureDownloadPolling() {
    const hasActive = (state.downloads || []).some((j) => j.status === "queued" || j.status === "running");
    if (hasActive && !state.downloadPollTimer) {
      state.downloadPollTimer = setInterval(() => loadDownloads(true), 1200);
    } else if (!hasActive && state.downloadPollTimer) {
      clearInterval(state.downloadPollTimer);
      state.downloadPollTimer = null;
    }
  }

  async function loadDownloads(silent = false) {
    try {
      const prevMap = new Map((state.downloads || []).map((j) => [j.id, j.status]));
      const list = await apiFetch("/api/downloads");
      state.downloads = Array.isArray(list) ? list : [];
      state.downloads.forEach((j) => {
        const old = prevMap.get(j.id);
        if (old && (old === "queued" || old === "running") && j.status === "completed") {
          showToast(`下载完成：${j.filename || j.title}`, "success");
          showBrowserNotification("BiliNote · 下载完成", `${j.title}\n${j.filename || ""}`, null);
        }
      });
      renderDownloadsList();
      ensureDownloadPolling();
    } catch (err) {
      if (!silent) showToast(`加载下载列表失败：${err.message}`, "error");
    }
  }

  async function startMediaDownload({ url, page = null, mode = "video", quality = "1080p", audio_format = "mp3" }) {
    const cleanUrl = extractVideoInput(url);
    if (!cleanUrl) {
      showToast("请先输入有效的视频链接", "error");
      return;
    }
    maybeRequestBrowserNotificationPermission();
    try {
      const job = await apiFetch("/api/downloads", {
        method: "POST",
        body: JSON.stringify({ url: cleanUrl, page, mode, quality, audio_format }),
      });
      showToast(mode === "video" ? "已加入视频下载队列" : "已加入音频下载队列", "success");
      openDownloadsDrawer();
      await loadDownloads(true);
      return job;
    } catch (err) {
      showToast(`发起下载失败：${err.message}`, "error");
    }
  }

  // Lightbox
  function openLightbox(src, title, desc, jumpUrl) {
    els.lightboxImg.src = src;
    els.lightboxTitle.textContent = title || "关键帧预览";
    els.lightboxDesc.textContent = desc || "";
    if (jumpUrl && jumpUrl !== "#") {
      els.lightboxJump.href = jumpUrl;
      els.lightboxJump.classList.remove("hidden");
    } else {
      els.lightboxJump.classList.add("hidden");
    }
    els.lightboxModal.classList.remove("hidden");
  }

  function closeLightbox() {
    els.lightboxModal.classList.add("hidden");
    els.lightboxImg.src = "";
  }

  // Event bindings
  function bindEvents() {
    els.themeToggleBtn.addEventListener("click", toggleTheme);
    els.sidebarToggleBtn.addEventListener("click", () => els.sidebar.classList.toggle("open"));
    els.brandHomeBtn.addEventListener("click", showHomeView);
    els.newTaskBtn.addEventListener("click", showHomeView);

    els.openSettingsBtn.addEventListener("click", openSettings);
    els.openDownloadsBtn.addEventListener("click", openDownloadsDrawer);
    els.closeDownloadsBtn.addEventListener("click", closeDownloadsDrawer);
    els.downloadsBackdrop.addEventListener("click", closeDownloadsDrawer);

    els.previewDownloadVideoBtn.addEventListener("click", () => {
      const pageVal =
        !els.previewPageWrap.classList.contains("hidden") && els.previewPageSelect.value
          ? Number(els.previewPageSelect.value)
          : null;
      startMediaDownload({
        url: els.videoUrlInput.value,
        page: pageVal,
        mode: "video",
        quality: els.dlQualitySelect.value || "1080p",
      });
    });

    els.previewDownloadAudioBtn.addEventListener("click", () => {
      const pageVal =
        !els.previewPageWrap.classList.contains("hidden") && els.previewPageSelect.value
          ? Number(els.previewPageSelect.value)
          : null;
      startMediaDownload({
        url: els.videoUrlInput.value,
        page: pageVal,
        mode: "audio",
        audio_format: els.dlAudioFmtSelect.value || "mp3",
      });
    });

    els.resDownloadVideoBtn.addEventListener("click", () => {
      if (!state.currentTask) return;
      startMediaDownload({
        url: state.currentTask.url,
        page: state.currentTask.page || null,
        mode: "video",
        quality: els.dlQualitySelect?.value || "1080p",
      });
    });

    els.resDownloadAudioBtn.addEventListener("click", () => {
      if (!state.currentTask) return;
      startMediaDownload({
        url: state.currentTask.url,
        page: state.currentTask.page || null,
        mode: "audio",
        audio_format: els.dlAudioFmtSelect?.value || "mp3",
      });
    });

    els.downloadsList.addEventListener("click", async (e) => {
      const cancelBtn = e.target.closest("[data-dl-cancel]");
      if (cancelBtn) {
        try {
          await apiFetch(`/api/downloads/${encodeURIComponent(cancelBtn.dataset.dlCancel)}/cancel`, { method: "POST" });
          showToast("已取消下载");
          await loadDownloads(true);
        } catch (err) {
          showToast(`取消失败：${err.message}`, "error");
        }
        return;
      }
      const revealBtn = e.target.closest("[data-dl-reveal]");
      if (revealBtn) {
        try {
          await apiFetch(`/api/downloads/${encodeURIComponent(revealBtn.dataset.dlReveal)}/reveal`, { method: "POST" });
        } catch (err) {
          showToast(`打开目录失败：${err.message}`, "error");
        }
        return;
      }
      const delBtn = e.target.closest("[data-dl-del]");
      if (delBtn) {
        try {
          await apiFetch(`/api/downloads/${encodeURIComponent(delBtn.dataset.dlDel)}`, { method: "DELETE" });
          showToast("已移除下载记录");
          await loadDownloads(true);
        } catch (err) {
          showToast(`删除失败：${err.message}`, "error");
        }
      }
    });
    els.apiStatusPill.addEventListener("click", openSettings);
    els.calloutOpenSettings.addEventListener("click", openSettings);
    els.closeSettingsBtn.addEventListener("click", closeSettings);
    els.cancelSettingsBtn.addEventListener("click", closeSettings);
    els.settingsBackdrop.addEventListener("click", closeSettings);
    els.saveSettingsBtn.addEventListener("click", saveSettings);

    els.cfgVisionUseMain.addEventListener("change", syncSettingsVisibility);
    els.cfgAsrMode.addEventListener("change", syncSettingsVisibility);
    els.cfgAsrUseMain.addEventListener("change", syncSettingsVisibility);

    // Preset selection handlers
    els.cfgLlmPreset.addEventListener("change", () => {
      const p = state.presets.llm[Number(els.cfgLlmPreset.value)];
      if (!p) return;
      if (p.base_url) els.cfgLlmBaseUrl.value = p.base_url;
      if (p.model) els.cfgLlmModel.value = p.model;
    });
    els.cfgVisionPreset.addEventListener("change", () => {
      const p = state.presets.vision[Number(els.cfgVisionPreset.value)];
      if (!p) return;
      if (p.model) els.cfgVisionModel.value = p.model;
      if (p.base_url) {
        els.cfgVisionBaseUrl.value = p.base_url;
        els.cfgVisionUseMain.checked = false;
        syncSettingsVisibility();
      }
    });
    els.cfgAsrPreset.addEventListener("change", () => {
      const p = state.presets.asr[Number(els.cfgAsrPreset.value)];
      if (!p) return;
      if (p.base_url) {
        els.cfgAsrBaseUrl.value = p.base_url;
        els.cfgAsrUseMain.checked = false;
        syncSettingsVisibility();
      }
      if (p.model) els.cfgAsrModel.value = p.model;
    });

    // Secret input: click/focus reveals plaintext, blur hides unless pinned by eye button
    document.querySelectorAll(".secret-input").forEach((input) => {
      input.addEventListener("focus", () => {
        input.type = "text";
      });
      input.addEventListener("blur", () => {
        if (input.dataset.pinned !== "1") {
          input.type = "password";
        }
      });
    });

    // Eye toggle: pin/unpin plaintext display
    document.querySelectorAll(".eye-btn").forEach((btn) => {
      btn.addEventListener("mousedown", (e) => {
        // Prevent input blur before click toggles state
        e.preventDefault();
      });
      btn.addEventListener("click", () => {
        const input = $(btn.dataset.target);
        if (!input) return;
        const nextPlain = input.type === "password";
        input.type = nextPlain ? "text" : "password";
        input.dataset.pinned = nextPlain ? "1" : "";
      });
    });

    // Test API buttons
    els.testLlmBtn.addEventListener("click", () => testConfigTarget("llm", els.testLlmResult, els.testLlmBtn));
    els.testVisionBtn.addEventListener("click", () => testConfigTarget("vision", els.testVisionResult, els.testVisionBtn));
    els.testAsrBtn.addEventListener("click", () => testConfigTarget("asr", els.testAsrResult, els.testAsrBtn));

    // Autostart & Desktop Notification Controls
    els.cfgSystemBrowserNotify.addEventListener("change", () => {
      if (els.cfgSystemBrowserNotify.checked && "Notification" in window && Notification.permission === "default") {
        Notification.requestPermission().catch(() => {});
      }
    });

    els.cfgSystemAutostart.addEventListener("change", async () => {
      const desired = els.cfgSystemAutostart.checked;
      els.cfgSystemAutostart.disabled = true;
      try {
        const res = await apiFetch("/api/system/autostart", {
          method: "PUT",
          body: JSON.stringify({ enabled: desired }),
        });
        els.cfgSystemAutostart.checked = Boolean(res.autostart);
        showToast(res.autostart ? "已开启 Windows 开机自启动" : "已关闭开机自启动", "success");
      } catch (err) {
        els.cfgSystemAutostart.checked = !desired;
        showToast(`设置开机自启动失败：${err.message}`, "error");
      } finally {
        els.cfgSystemAutostart.disabled = false;
      }
    });

    els.testNotifyBtn.addEventListener("click", async () => {
      els.testNotifyBtn.disabled = true;
      try {
        if (els.cfgSystemDesktopNotify.checked) {
          await apiFetch("/api/system/notify-test", { method: "POST" });
          showToast("已发送 Windows 桌面测试通知", "success");
        } else if (els.cfgSystemBrowserNotify.checked && "Notification" in window) {
          if (Notification.permission === "default") {
            await Notification.requestPermission().catch(() => {});
          }
          if (Notification.permission === "granted") {
            new Notification("BiliNote · 浏览器通知测试", { body: "任务完成后会通过浏览器弹出提醒。" });
            showToast("已发送浏览器测试通知", "success");
          } else {
            showToast("浏览器未授予通知权限", "error");
          }
        } else {
          showToast("请先勾选至少一种通知方式", "error");
        }
      } catch (err) {
        showToast(`发送测试通知失败：${err.message}`, "error");
      } finally {
        els.testNotifyBtn.disabled = false;
      }
    });

    // URL input & debounced preview
    els.videoUrlInput.addEventListener("input", () => {
      const val = els.videoUrlInput.value.trim();
      els.clearUrlBtn.classList.toggle("hidden", !val);
      clearTimeout(state.previewTimer);
      if (!val) {
        els.videoPreviewCard.classList.add("hidden");
        state.previewMeta = null;
        return;
      }
      state.previewTimer = setTimeout(() => fetchVideoPreview(val), 480);
    });

    els.clearUrlBtn.addEventListener("click", () => {
      els.videoUrlInput.value = "";
      els.clearUrlBtn.classList.add("hidden");
      els.videoPreviewCard.classList.add("hidden");
      state.previewMeta = null;
      els.videoUrlInput.focus();
    });

    // Segmented detail level
    els.detailLevelGroup.addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      state.detailLevel = btn.dataset.value;
      els.detailLevelGroup.querySelectorAll(".seg-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
    });

    // Vision toggle & slider
    els.optEnableVision.addEventListener("change", () => {
      els.visionExtraRow.classList.toggle("hidden", !els.optEnableVision.checked);
    });
    els.optMaxFrames.addEventListener("input", () => {
      els.optMaxFramesVal.textContent = els.optMaxFrames.value;
    });

    // Analyze form submit
    els.analyzeForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const url = extractVideoInput(els.videoUrlInput.value);
      if (!url) return;
      const pageVal =
        !els.previewPageWrap.classList.contains("hidden") && els.previewPageSelect.value
          ? Number(els.previewPageSelect.value)
          : null;

      await startAnalyzeTask({
        url,
        page: pageVal,
        detail_level: state.detailLevel,
        enable_audio: els.optEnableAudio.checked,
        enable_vision: els.optEnableVision.checked,
        force_asr: els.optForceAsr.checked,
        max_frames: Number(els.optMaxFrames.value) || 8,
        force_refresh: els.optForceRefresh.checked,
      });
    });

    // Cancel & Retry
    els.cancelTaskBtn.addEventListener("click", async () => {
      if (!state.currentTaskId) return;
      els.cancelTaskBtn.disabled = true;
      try {
        await apiFetch(`/api/tasks/${encodeURIComponent(state.currentTaskId)}/cancel`, { method: "POST" });
        showToast("任务已取消");
        const full = await apiFetch(`/api/tasks/${encodeURIComponent(state.currentTaskId)}`);
        state.currentTask = full;
        renderTaskState(full);
        await loadHistory();
      } catch (err) {
        showToast(`取消失败：${err.message}`, "error");
      } finally {
        els.cancelTaskBtn.disabled = false;
      }
    });

    els.retryFailedBtn.addEventListener("click", () => {
      if (state.currentTask?.url) {
        els.videoUrlInput.value = state.currentTask.url;
        els.clearUrlBtn.classList.remove("hidden");
      }
      showHomeView();
    });

    // History search & click
    els.historySearch.addEventListener("input", renderHistoryList);
    els.historyList.addEventListener("click", async (e) => {
      const delBtn = e.target.closest(".history-del");
      if (delBtn) {
        e.stopPropagation();
        const id = delBtn.dataset.del;
        try {
          await apiFetch(`/api/tasks/${encodeURIComponent(id)}`, { method: "DELETE" });
          if (state.currentTaskId === id) showHomeView();
          await loadHistory();
          showToast("已删除记录");
        } catch (err) {
          showToast(`删除失败：${err.message}`, "error");
        }
        return;
      }
      const item = e.target.closest(".history-item");
      if (item) {
        await openTask(item.dataset.id);
      }
    });

    // Result tabs
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchResultTab(btn.dataset.tab));
    });

    // Transcript search
    els.transcriptFilter.addEventListener("input", () => {
      if (state.currentTask) {
        renderTranscriptRows(state.currentTask.transcript || [], state.currentTask);
      }
    });

    // Copy & Export buttons
    els.copyMdBtn.addEventListener("click", async () => {
      const md = state.currentTask?.summary_md || "";
      if (!md) return;
      try {
        await navigator.clipboard.writeText(md);
        showToast("已复制 Markdown 总结到剪贴板", "success");
      } catch {
        showToast("复制失败，请手动下载 .md 文件", "error");
      }
    });

    els.downloadMdBtn.addEventListener("click", () => {
      if (!state.currentTaskId) return;
      window.location.href = `/api/tasks/${encodeURIComponent(state.currentTaskId)}/export?format=md`;
    });

    els.downloadZipBtn.addEventListener("click", () => {
      if (!state.currentTaskId) return;
      window.location.href = `/api/tasks/${encodeURIComponent(state.currentTaskId)}/export?format=zip`;
    });

    els.reanalyzeBtn.addEventListener("click", async () => {
      if (!state.currentTask) return;
      const opts = state.currentTask.options || {};
      await startAnalyzeTask({
        url: state.currentTask.url,
        page: state.currentTask.page || null,
        detail_level: state.currentTask.detail_level || "standard",
        enable_audio: opts.enable_audio ?? true,
        enable_vision: opts.enable_vision ?? true,
        force_asr: opts.force_asr ?? false,
        max_frames: opts.max_frames ?? 8,
        force_refresh: true,
      });
    });

    // Lightbox triggers (markdown figures & frame gallery)
    els.tabSummary.addEventListener("click", (e) => {
      const fig = e.target.closest(".md-figure");
      if (!fig) return;
      openLightbox(fig.dataset.img, fig.dataset.alt || "关键帧", "", "");
    });

    els.framesGrid.addEventListener("click", (e) => {
      const wrap = e.target.closest(".frame-img-wrap");
      if (!wrap) return;
      openLightbox(wrap.dataset.img, wrap.dataset.title, wrap.dataset.desc, wrap.dataset.jump);
    });

    els.lightboxBackdrop.addEventListener("click", closeLightbox);
    els.lightboxClose.addEventListener("click", closeLightbox);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeLightbox();
        closeSettings();
        closeDownloadsDrawer();
      }
    });
  }

  // Init
  async function init() {
    initTheme();
    bindEvents();
    await Promise.all([loadConfig(), loadHistory(), loadDownloads(true)]);
  }

  init();
})();
