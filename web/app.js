const $ = (id) => document.getElementById(id);

const collectionReview = createCollectionReview(n => setPlayhead(n));

const LINE_H = 18;
const RULER_H = 28;
const MIN_ZOOM_CEILING = 16;
const TRACKS = [
  { key: "cases", name: "方案", h: 72 },
  { key: "log", name: "日志", h: 36 },
  { key: "l1", name: "一级", h: 42 },
  { key: "l2", name: "二级", h: 38 },
  { key: "l3", name: "三级", h: 34 },
  { key: "device", name: "设备", h: 32 },
];

const CASE_PALETTE = [
  "#3d8bff",
  "#ff8c42",
  "#e63956",
  "#2ec4b6",
  "#7b61ff",
  "#f4c430",
  "#ff5d8f",
  "#3ddc97",
  "#c77dff",
  "#ffb703",
];
const UNKNOWN_CASE_COLOR = "#6b7684";

const L1_COLOR = {
  登录: "#8b9cb0",
  方案管理: "#1ec8c8",
  主界面: "#5e78b9",
  方案预览: "#b07cff",
  准备: "#3d9bff",
  术中评估: "#ff9f1c",
  导航: "#2ed573",
};
const L2_COLOR = {
  股骨注册: "#4da3ff",
  股骨验证: "#89c4ff",
  胫骨注册: "#12d4c4",
  胫骨验证: "#7af0de",
  实时: "#189a88", 全程: "#8073d3",
  胫骨: "#14b8a6", 股骨: "#418eda", 股骨钻孔: "#8b5cf6",
  导板步骤: "#199e81", 打磨步骤: "#b87b35", 作业步骤: "#7d8fa8",
  截骨: "#279d6b", 截骨验证: "#b07837",
};
const L3_COLOR = {
  股骨软骨: "#7461c3", 胫骨软骨: "#9f66b4",
  截骨前: "#158c8c", 截骨后: "#ba804d",
};
const DEV_COLOR = {
  融合控制: "#448dbe", 输入: "#468c89", 设备: "#6a7c8f",
};
const LOG_COLOR = {
  重点: "#e8b84a",
  异常: "#ff5c5c",
  噪声: "#5c6e82",
  启动: "#6ec89a",
};

const LEGEND = [
  {
    title: "方案",
    note: "同一方案使用相同颜色",
    swatches: CASE_PALETTE,
    items: [["未关联方案", UNKNOWN_CASE_COLOR]],
  },
  { title: "日志", items: Object.entries(LOG_COLOR) },
  { title: "一级", items: Object.entries(L1_COLOR) },
  {
    title: "二级",
    items: Object.entries(L2_COLOR),
  },
  { title: "三级", items: Object.entries(L3_COLOR) },
  { title: "设备", items: Object.entries(DEV_COLOR) },
];

const state = {
  logs: [],
  selected: null,
  data: null,
  playhead: 1,
  follow: true,
  scale: 1,
  scrollX: 0,
  viewLines: [],
  lineIndex: new Map(),
  progScroll: false,
  hits: [],
  drawQueued: false,
  drag: null,
  requestId: 0,
  revealLine: null,
};

function fmtRange(log) {
  const d = log.date || "日期未知";
  const a = log.start_time || "--:--:--";
  const b = log.end_time || "--:--:--";
  return `${d}  ${a} – ${b}`;
}

function fmtSize(n) {
  if (n == null) return "";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}

function clamp(v, a, b) {
  return Math.max(a, Math.min(b, v));
}

async function api(path, opts) {
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

async function refreshSpec() {
  try {
    const s = await api("/api/spec");
    const c = s.counts || {};
    $("spec-info").title = c.error || "";
    $("spec-info").textContent = !s.ok ? "规则读取失败，请检查规则文件" :
      `映射 ${c.mapping || 0} · 关键 ${c.key || 0} · 异常 ${c.anomaly || 0} · 噪声 ${c.noise || 0}`;
  } catch (e) {
    $("spec-info").textContent = "规则未加载";
  }
}

async function refreshLogs() {
  const data = await api("/api/logs");
  state.logs = data.logs || [];
  renderList();
}

function renderList() {
  const ul = $("file-list");
  ul.innerHTML = "";
  if (!state.logs.length) {
    ul.innerHTML = `<li style="cursor:default;opacity:.7">还没有导入的日志</li>`;
    return;
  }
  for (const log of state.logs) {
    const li = document.createElement("li");
    if (state.selected === log.id) li.classList.add("active");
    li.setAttribute("role", "button");
    li.tabIndex = 0;
    li.setAttribute("aria-pressed", state.selected === log.id ? "true" : "false");
    const counts = log.counts || {};
    li.innerHTML = `
      <button class="del" data-del="${log.id}" title="删除">删除</button>
      <div class="fname"></div>
      <div class="fmeta"><span></span><span></span></div>
      <div class="badges"></div>`;
    li.querySelector(".fname").textContent = log.original_name;
    li.querySelector(".fmeta span").textContent = fmtRange(log);
    li.querySelector(".fmeta span:last-child").textContent =
      `${log.line_count || 0} 行 · ${fmtSize(log.size)}`;
    const badges = li.querySelector(".badges");
    if (log.file_quality?.analyzable === false) {
      const b = document.createElement("span");
      b.className = "badge key";
      b.textContent = "仅查看原文";
      b.title = log.file_quality.warnings?.join(" · ") || "";
      badges.appendChild(b);
    }
    if (counts.foreign) {
      const b = document.createElement("span");
      b.className = "badge key";
      b.textContent = "混合日志";
      badges.appendChild(b);
    }
    if (counts.key) {
      const b = document.createElement("span");
      b.className = "badge key";
      b.textContent = `重点 ${counts.key}`;
      badges.appendChild(b);
    }
    if (counts.anomaly) {
      const b = document.createElement("span");
      b.className = "badge anomaly";
      b.textContent = `异常 ${counts.anomaly}`;
      badges.appendChild(b);
    }
    li.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-del]")) return;
      selectLog(log.id);
    });
    li.addEventListener("keydown", (ev) => {
      if (ev.target.closest("[data-del]")) return;
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        selectLog(log.id);
      }
    });
    li.querySelector("[data-del]").addEventListener("click", async (ev) => {
      ev.stopPropagation();
      if (!confirm(`删除 ${log.original_name} ？`)) return;
      await api(`/api/logs/${log.id}`, { method: "DELETE" });
      if (state.selected === log.id) {
        state.requestId++;
        collectionReview.reset();
        state.selected = null;
        state.data = null;
        $("timeline-wrap").hidden = true;
        $("empty-state").hidden = false;
      }
      await refreshLogs();
    });
    ul.appendChild(li);
  }
}

async function selectLog(id) {
  collectionReview.reset();
  state.requestId++;
  state.selected = id;
  $("track-scroll").scrollTop = 0;
  state.data = null;
  state.revealLine = null;
  $("search-result").textContent = "";
  $("search-log").value = "";
  $("search-scope").value = "raw";
  $("search-log").placeholder = searchPrompts.raw;
  $("event-detail").textContent = "";
  $("event-title").textContent = "正在读取日志…";
  $("tl-title").textContent = state.logs.find(item => item.id === id)?.original_name || "";
  $("tl-meta").textContent = "";
  $("counts").replaceChildren();
  $("play-info").textContent = "";
  $("return-count").textContent = "";
  $("plan-summary-wrap").hidden = true;
  $("nle").hidden = true;
  $("event-details").open = false;
  renderList();
  await loadTimeline();
}

function lineVisible(ln) {
  if ($("tog-all").checked || state.data?.file_quality?.analyzable === false) return true;
  if (ln.n === state.revealLine || ln.timeline === "show") return true;
  if (ln.special === "startup" || ln.special === "version") return true;
  if (ln.mark === "key" || ln.mark === "anomaly") return true;
  if ($("tog-noise").checked && ln.noise) return true;
  return false;
}

function rebuildViewLines() {
  const lines = (state.data && state.data.lines) || [];
  state.viewLines = lines.filter(lineVisible);
  state.lineIndex = new Map();
  state.viewLines.forEach((ln, i) => state.lineIndex.set(ln.n, i));
}

function revealPlayhead() {
  const width = $("nle-canvas").clientWidth;
  const x = (state.playhead - 0.5) * state.scale;
  if (x < state.scrollX || x >= state.scrollX + width) {
    state.scrollX = clamp(x - width / 2, 0, maxScroll());
  }
}

function setSearchStatus(text) {
  $("search-result").textContent = text;
}

async function loadTimeline(opts = {}) {
  if (!state.selected) return;
  const requestId = ++state.requestId;
  const preserve = !!state.data;
  $("nle-tip").hidden = true;
  $("empty-state").hidden = true;
  $("timeline-wrap").hidden = false;
  const term = $("term");
  if (!preserve) term.textContent = "加载中…";
  const qs = new URLSearchParams({ window_only: "1", center: opts.center || (preserve ? state.playhead : 1) });
  if (opts.q) {
    qs.set("q", opts.q);
    qs.set("scope", opts.scope);
    qs.set("after", opts.after);
    qs.set("direction", opts.direction);
    setSearchStatus("搜索中…");
  }
  try {
    const data = await api(`/api/logs/${state.selected}/timeline?${qs}`);
    if (requestId !== state.requestId) return;
    $("nle").hidden = false;
    state.data = data;
    state.playhead = clamp(data.search.line || Number(qs.get("center")), 1, lineCount());
    state.revealLine = preserve ? state.playhead : null;
    if (opts.q) {
      setSearchStatus(data.search.total ? `${data.search.total} 处 · 行 ${state.playhead}` : "没有匹配");
    }
    state.follow = true;
    $("btn-follow").hidden = true;
    $("tl-title").textContent = data.name || "";
    const bits = [fmtRange(data)];
    if (data.date_source === "mtime") bits.push("日期取自文件时间");
    if (data.lines_windowed) bits.push(`终端窗口 ${data.lines_start}–${data.lines_end}`);
    bits.push(...(data.file_quality?.warnings || []));
    $("tl-meta").textContent = bits.join(" · ");
    $("tl-meta").classList.toggle("warn", !!data.file_quality?.warnings?.length);
    renderCounts(data.counts);
    if (!preserve || opts.reload) {
      collectionReview.load(data);
      renderSummary(data.summaries);
      renderLabels();
    }
    rebuildViewLines();
    if (!preserve) fitZoom();
    else revealPlayhead();
    renderTerm();
    scrollTermToPlayhead();
    updateEventDetail();
    queueDraw();
  } catch (e) {
    if (requestId !== state.requestId) return;
    if (preserve) {
      setSearchStatus(e.message);
      return;
    }
    collectionReview.reset();
    $("counts").textContent = "无法分析";
    $("event-title").textContent = "日志读取失败";
    term.textContent = e.message;
  }
}

function renderCounts(c) {
  $("prev-anomaly").disabled = $("next-anomaly").disabled = !state.data.ticks.anomaly?.length;
  $("next-deviation").disabled = !state.data.ticks.deviation?.length;
  const rawOnly = state.data.file_quality?.analyzable === false;
  $("return-count").textContent = rawOnly
    ? `${lineCount()} 行`
    : `${lineCount()} 行 · 已解析 ${c.parsed} 条 · 未映射 ${c.unmatched} 条 · 异常涉及 ${c.anomaly_lines} 行`;
  if (rawOnly) {
    $("counts").textContent = "仅查看原文 · 未执行 Carme 分析";
    return;
  }
  $("counts").innerHTML = `
    <div class="count"><b>${c.total}</b><span>事件</span></div>
    <div class="count k"><b>${c.key}</b><span>重点</span></div>
    <div class="count a"><b>${c.anomaly}</b><span>异常</span></div>
    <div class="count" title="配准或验证误差达到阈值，已计入异常"><b>${c.over_limit}</b><span>误差超限</span></div>
    <div class="count"><b>${c.noise}</b><span>噪声</span></div>`;
}

function forceText(f) {
  const angle = n => Number(n).toFixed(2) + "°";
  let text = (f.period === "before" ? "截前" : "截后") +
    `力线 · 内外翻 ${angle(f.varus)} · 屈曲 ${angle(f.flexion)}`;
  if (f.previous_line && f.delta_varus != null && f.delta_flexion != null) {
    text += `\n相对行 ${f.previous_line} 的变化 · 内外翻 ${angle(f.delta_varus)} · 屈曲 ${angle(f.delta_flexion)}`;
  }
  return text;
}

function updateEventDetail() {
  const data = state.data;
  if (!data) return;
  const row = data.lines[state.playhead - data.lines_start];
  if (!row) return;
  const name = row.step || (row.source === "unmatched" ? "未映射" : "日志原文");
  $("event-title").textContent = `行 ${row.n} · ${name}　查看原文与依据`;
  const trace = row.trace || {};
  const f = trace.fields || {};
  const parts = [
    [row.session_id, row.case_id ? "方案 " + row.case_id : "未关联方案",
      row.thread && "线程 " + row.thread, row.event_id].filter(Boolean).join(" · "),
    row.notes,
  ];
  if (row.value_mm != null) {
    const limit = row.threshold != null ? ` · 超限条件 ${row.threshold_op === ">" ? ">" : "≥"} ${row.threshold} mm` : "";
    parts.push(`误差 ${row.value_mm} mm` + limit);
  }
  if (row.force_line) parts.push(forceText(row.force_line));
  if (trace.run) parts.push("融合编号 " + trace.run);
  const phases = [["phase", "当前阶段"], ["motion", "运动阶段"], ["next", "下一阶段"]]
    .filter(([key]) => trace[key])
    .map(([key, label]) => label + " " + [trace[key + "_label"], trace[key]].filter(Boolean).join(" "));
  if (phases.length) parts.push(phases.join(" · "));
  if (trace.stage) parts.push("输入环节 " + (trace.stage_label || trace.stage));
  const fields = {
    event: "事件", step: "步骤", ts: "按键时间戳",
    active: "应用活动", valid_before: "更新前有效", valid_after: "更新后有效",
    held_before: "此前按住", line: "调用行", tip_held: "提示保持", cmd: "指令",
    state: "示教状态", uses_module: "使用模块", robot_motion_state: "运动状态",
    module_available: "模块可用", robot_button_pressed: "机器人按键按下",
    edge: "按键边沿", action: "处理", valid: "输入有效", caller: "调用位置", reason: "原因",
    visible: "跟踪可见", pedal: "脚踏", distance_mm: "距离 (mm)", wait_ms: "等待 (ms)",
  };
  if (trace.stage && f.session != null) parts.push("导航计数快照 " + f.session);
  if (trace.run) Object.assign(fields, {
    robot: "运动状态", button: "手导按键", teach_ready: "示教就绪", teach_closing: "示教关闭中",
    hold: "保持", pending: "脚踏待处理", marker_age_ms: "阵列帧龄 (ms)",
    distance_age_ms: "距离记录时长 (ms)", teach_ms: "示教时长 (ms)", retries: "重试次数",
  });
  const values = Object.entries(fields).filter(([key]) => f[key] != null)
    .map(([key,label]) => label + " " + (["distance_mm","wait_ms","marker_age_ms","distance_age_ms","teach_ms","robot","button"].includes(key) && Number(f[key]) === -1 ? "无有效值" : f[key]));
  if (values.length) parts.push(values.join(" · "));
  const detail = $("event-detail");
  detail.replaceChildren();
  const links = [
    ["同轮上一条", trace.previous_run], ["同轮下一条", trace.next_run],
    ["按键来源", trace.previous_input], ["按键处理", trace.next_input],
    ["截前力线", row.force_line?.previous_line],
  ];
  for (const [label,n] of links) {
    if (!n) continue;
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label + " · 行 " + n;
    b.addEventListener("click", () => setPlayhead(n));
    detail.append(b);
  }
  if (detail.childElementCount) detail.append("\n");
  parts.push(data.blocks?.[row.event_line] || row.raw);
  detail.append(parts.filter(Boolean).join("\n"));
  detail.scrollTop = 0;
}

function renderSummary(summaries) {
  const wrap = $("plan-summary-wrap");
  const el = $("plan-summary");
  if (!wrap || !el) return;
  wrap.hidden = false;
  const items = summaries || [];
  el.replaceChildren();
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "ps-empty";
    empty.textContent = state.data?.file_quality?.analyzable === false ? "本文件仅供原文查看" : "暂无手术方案";
    el.append(empty);
    return;
  }
  for (const s of items) el.append(summaryCard(s));
}

function summaryCard(s) {
  const card = document.createElement("div");
  card.className = "ps-card";
  card.style.borderLeftColor = s.color || UNKNOWN_CASE_COLOR;
  const title = document.createElement("div");
  title.className = "ps-title";
  const uid = document.createElement("div");
  uid.className = "ps-uuid";
  const full = s.uuid || "";
  uid.textContent = full.slice(0, 8);
  uid.title = full;
  card.append(title, uid);
  const content = document.createElement("div");
  let current;
  function selectLoad(entry) {
    current = entry;
    title.textContent = entry.label || `方案${s.case_n || ""}`;
    content.replaceChildren();
    collectionReview.addShortcut(content, entry.uuid, entry.load_id);
    if (!entry.started) {
      const idle = document.createElement("div");
      idle.className = "ps-idle";
      idle.textContent = entry.idle_detail || "未见开始手术记录";
      content.append(idle);
    } else {
      for (const st of entry.steps || []) content.append(summaryStep(st));
    }
  }
  if (s.openings?.length > 1) {
    const picker = document.createElement("select");
    picker.className = "ps-load";
    picker.setAttribute("aria-label", "查看该方案的其他加载记录");
    for (const entry of s.openings) {
      const stage = entry.started ? "已点击开始" : entry.loaded ? "已加载" : "加载尝试";
      picker.add(new Option(`第 ${entry.n} 次 · ${stage} · 行 ${entry.start}`, entry.load_id));
    }
    picker.value = String(s.load_id);
    picker.addEventListener("click", ev => ev.stopPropagation());
    picker.addEventListener("change", () => {
      selectLoad(s.openings[picker.selectedIndex]);
      setPlayhead(current.start);
    });
    card.append(picker);
  }
  card.append(content);
  selectLoad(s);
  card.addEventListener("click", () => setPlayhead(current.start || 1));
  return card;
}

function jumpLine(ev, n) {
  if (!n) return;
  ev.stopPropagation();
  setPlayhead(n);
}

function evidenceStyle(item) {
  if (item.ok) return "ok";
  if (["warning", "invalid"].includes(item.status)) return "alert";
  return item.status === "missing" ? "bad" : "uncertain";
}

function summaryStep(st) {
  const wrap = document.createElement("div");
  wrap.className = "ps-step " + evidenceStyle(st);
  const hd = document.createElement("div");
  hd.className = "ps-hd";
  const mark = document.createElement("span");
  mark.className = "ps-mark";
  mark.textContent = st.ok ? "✓" : evidenceStyle(st) === "alert" ? "!" : "·";
  const body = document.createElement("div");
  const name = document.createElement("span");
  name.textContent = st.name;
  body.append(name);
  if (st.detail || (!st.ok && !st.planes?.length)) {
    const d = document.createElement("span");
    d.className = "ps-detail";
    d.textContent = " " + (st.detail || st.missing_detail || "未见记录");
    body.append(d);
  }
  if (st.points && st.points.length) {
    hd.title = "点 " + st.points.join(",");
  }
  hd.append(mark, body);
  wrap.append(hd);
  if (st.line) hd.addEventListener("click", (ev) => jumpLine(ev, st.line));
  const planes = st.planes || [];
  if (planes.length) {
    const box = document.createElement("div");
    box.className = "ps-planes";
    for (const p of planes) box.append(summaryPlane(p));
    wrap.append(box);
  }
  return wrap;
}

function summaryPlane(p) {
  const row = document.createElement("div");
  row.className = "ps-plane " + evidenceStyle(p);
  const note = p.detail || p.missing_detail || (p.ok ? "" : "未见记录");
  row.textContent = (p.ok ? "✓ " : "· ") + p.name + (note ? " · " + note : "");
  if (p.line) row.addEventListener("click", (ev) => jumpLine(ev, p.line));
  return row;
}

function renderLabels() {
  const labs = $("nle-labels");
  $("track-scroll").style.setProperty("--tracks-height", (RULER_H + TRACKS.reduce((h, t) => h + t.h, 0)) + "px");
  const rows = [{ name: "行号", h: RULER_H, ruler: true }, ...TRACKS];
  labs.innerHTML = rows
    .map(
      (r) =>
        `<div class="nle-lab${r.ruler ? " ruler" : ""}" style="height:${r.h}px">${r.name}</div>`
    )
    .join("");
  renderLegend();
}

function renderLegend() {
  const el = $("nle-legend");
  if (!el) return;
  el.innerHTML = LEGEND.map((g) => {
    const dots = (g.swatches || [])
      .map((c) => `<i class="lg-swatch" style="background:${c}"></i>`)
      .join("");
    const items = (g.items || [])
      .map(
        ([name, col]) =>
          `<div class="lg-item"><i class="lg-dot" style="background:${col}"></i><span>${name}</span></div>`
      )
      .join("");
    const note = g.note ? `<p class="lg-note">${g.note}</p>` : "";
    const extra = dots ? `<div class="lg-swatches">${dots}</div>` : "";
    return `<section class="lg-group"><h3>${g.title}</h3>${note}${extra}${items}</section>`;
  }).join("");
}

function lineCount() {
  return (state.data && state.data.line_count) || 1;
}

function canvasSize(cv) {
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth;
  const h = cv.clientHeight;
  const pw = Math.max(1, Math.floor(w * dpr));
  const ph = Math.max(1, Math.floor(h * dpr));
  if (cv.width !== pw || cv.height !== ph) {
    cv.width = pw;
    cv.height = ph;
  }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { w, h, ctx };
}

function minScale() {
  const cv = $("nle-canvas");
  const w = cv.clientWidth || 800;
  return w / Math.max(1, lineCount());
}

function maxScale() {
  return Math.max(MIN_ZOOM_CEILING, minScale() * 4);
}

function maxScroll() {
  const cv = $("nle-canvas");
  const w = cv.clientWidth || 800;
  return Math.max(0, lineCount() * state.scale - w);
}

function fitZoom() {
  state.scale = minScale();
  state.scrollX = 0;
}

function xOfLine(n) {
  return (n - 1) * state.scale - state.scrollX;
}

function lineAtX(x) {
  return clamp(Math.floor((x + state.scrollX) / state.scale) + 1, 1, lineCount());
}

function trackLayout() {
  let y = RULER_H;
  return TRACKS.map((t) => {
    const rec = { key: t.key, name: t.name, h: t.h, y };
    y += t.h;
    return rec;
  });
}

function spanRect(span) {
  const x = xOfLine(span.start);
  const w = Math.max(2, (span.end - span.start + 1) * state.scale);
  return { x, w };
}

function uniqueStartups(markers) {
  const out = [];
  for (const m of markers || []) {
    if (m.kind !== "startup") continue;
    const last = out[out.length - 1];
    if (last && m.line === last.line) {
      if (m.version && !last.version) {
        last.version = m.version;
        last.version_line = m.version_line;
      }
      continue;
    }
    out.push({ ...m });
  }
  for (const s of (state.data.tracks && state.data.tracks.sessions) || []) {
    if (!s.version) continue;
    const pin = out.find((p) => p.line === s.start);
    if (pin && !pin.version) {
      pin.version = s.version;
      pin.version_line = s.version_line;
    }
  }
  return out;
}

function roundRect(ctx, x, y, w, h, r) {
  const rr = Math.min(r, h / 2, w / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function drawFlag(ctx, x, y, version) {
  ctx.save();
  ctx.fillStyle = "#6ec89a";
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(x + 11, y + 6);
  ctx.lineTo(x, y + 12);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "#1a3a2a";
  ctx.lineWidth = 1;
  ctx.stroke();
  if (version) {
    ctx.font = "10px ui-sans-serif, sans-serif";
    const tw = Math.ceil(ctx.measureText(version).width) + 8;
    let bx = x + 13;
    const vw = $("nle-canvas").clientWidth;
    if (bx + tw > vw - 4) {
      bx = x > vw * 0.55 ? x - tw - 4 : Math.max(0, vw - tw - 4);
    }
    ctx.fillStyle = "#163328";
    roundRect(ctx, bx, y, tw, 13, 3);
    ctx.fill();
    ctx.strokeStyle = "#6ec89a";
    ctx.stroke();
    ctx.fillStyle = "#b8f0d0";
    ctx.fillText(version, bx + 4, y + 10);
    ctx.restore();
    return { x: Math.min(x, bx), y, w: Math.abs(bx - x) + tw + 11, h: 13 };
  }
  ctx.restore();
  return { x, y, w: 12, h: 12 };
}

function drawPlayhead(ctx, h) {
  const x = xOfLine(state.playhead) + state.scale * 0.5;
  ctx.save();
  ctx.strokeStyle = "rgba(255,255,255,0.85)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(x, 0);
  ctx.lineTo(x, h);
  ctx.stroke();
  ctx.strokeStyle = "#73c1ff";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.fillStyle = "#73c1ff";
  ctx.beginPath();
  ctx.moveTo(x - 6, 0);
  ctx.lineTo(x + 6, 0);
  ctx.lineTo(x, 10);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function drawTicks(ctx, y, h, w) {
  const n = lineCount();
  const ticks = (state.data && state.data.ticks) || { key: [], anomaly: [] };
  const keySet = new Set(ticks.key || []);
  const anomSet = new Set(ticks.anomaly || []);
  const showDim = $("tog-all").checked;
  if (state.scale >= 1.15) {
    const a = lineAtX(0);
    const b = lineAtX(w);
    for (let i = a; i <= b; i++) {
      const x = xOfLine(i);
      let color = null;
      if (anomSet.has(i)) color = LOG_COLOR.异常;
      else if (keySet.has(i)) color = LOG_COLOR.重点;
      else if (showDim) color = "rgba(90,110,130,0.45)";
      if (!color) continue;
      ctx.fillStyle = color;
      ctx.fillRect(x, y + 4, Math.max(1, state.scale * 0.7), h - 8);
    }
    return;
  }
  for (let px = 0; px < w; px++) {
    const a = lineAtX(px);
    const b = lineAtX(px + 1);
    let anom = false;
    let key = false;
    for (let i = a; i <= b; i++) {
      if (anomSet.has(i)) {
        anom = true;
        break;
      }
      if (keySet.has(i)) key = true;
    }
    if (anom) ctx.fillStyle = LOG_COLOR.异常;
    else if (key) ctx.fillStyle = LOG_COLOR.重点;
    else if (showDim) ctx.fillStyle = "rgba(90,110,130,0.28)";
    else continue;
    ctx.fillRect(px, y + 5, 1, h - 10);
  }
}

function ellipsize(ctx, text, maxW) {
  const t = text || "";
  if (maxW <= 0) return "";
  if (ctx.measureText(t).width <= maxW) return t;
  const ell = "…";
  let lo = 0;
  let hi = t.length;
  while (lo < hi) {
    const mid = Math.ceil((lo + hi) / 2);
    if (ctx.measureText(t.slice(0, mid) + ell).width <= maxW) lo = mid;
    else hi = mid - 1;
  }
  return lo ? t.slice(0, lo) + ell : "";
}

function drawSpans(ctx, spans, y, h, colorFn, trackKey) {
  for (const s of spans || []) {
    const { x, w } = spanRect(s);
    if (x + w < 0 || x > ctx.canvas.clientWidth) continue;
    const col = colorFn(s) || "#4a6078";
    ctx.fillStyle = col;
    roundRect(ctx, x, y + 4, w, h - 8, 3);
    ctx.fill();
    ctx.fillStyle = "rgba(0,0,0,0.18)";
    ctx.fillRect(x, y + 4, Math.min(2, w), h - 8);
    if (w >= 28) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(x + 4, y + 4, w - 8, h - 8);
      ctx.clip();
      ctx.fillStyle = "rgba(255,255,255,0.92)";
      ctx.font = "12px ui-sans-serif, sans-serif";
      ctx.fillText(ellipsize(ctx, s.label || "", w - 10), x + 6, y + h / 2 + 4);
      ctx.restore();
    }
    state.hits.push({
      type: "span",
      track: trackKey,
      span: s,
      x,
      y: y + 4,
      w,
      h: h - 8,
    });
  }
}

function fullCaseLabel(s) {
  if (!s.uuid) return "未关联方案";
  if (s.loads > 1) return `${s.case_label || "方案"} · 第 ${s.n}/${s.loads} 次加载`;
  return s.case_label || s.label || "手术";
}

function compactCaseLabel(s) {
  if (!s.uuid) return "未关联";
  if (s.loads > 1) return `${s.case_n} · #${s.n}`;
  const n = s.case_n || s.n;
  return n ? `手术${n}` : "手术";
}

function pickCaseLabel(ctx, s, maxW) {
  if (maxW < 10) return "";
  const full = fullCaseLabel(s);
  if (ctx.measureText(full).width <= maxW) return full;
  const compact = compactCaseLabel(s);
  if (ctx.measureText(compact).width <= maxW) return compact;
  return ellipsize(ctx, compact, maxW);
}

function drawCases(ctx, y, h, w) {
  const sessions = ((state.data && state.data.tracks) || {}).sessions || [];
  const labelH = 18;
  const barY = y + labelH + 1;
  const barH = Math.max(10, h - labelH - 6);
  ctx.font = "12px ui-sans-serif, sans-serif";
  for (let i = 0; i < sessions.length; i++) {
    const s = sessions[i];
    const x = xOfLine(s.start);
    const endX = xOfLine(s.end + 1);
    const nextX = i + 1 < sessions.length ? xOfLine(sessions[i + 1].start) : w + 8;
    let barW = Math.max(3, endX - x);
    if (x + barW > nextX - 1) barW = Math.max(2, nextX - 1 - x);
    if (x + barW < 0 || x > w) continue;
    const col = s.color || (s.uuid ? "#4e79a7" : "#5a6570");
    ctx.fillStyle = col;
    roundRect(ctx, x, barY, barW, barH, 3);
    ctx.fill();
    if (!s.uuid) {
      ctx.fillStyle = "rgba(255,255,255,0.12)";
      for (let px = x; px < x + barW; px += 4) {
        ctx.fillRect(px, barY, 1.5, barH);
      }
    }
    ctx.fillStyle = "rgba(14,20,27,0.85)";
    ctx.fillRect(x + barW - 1, barY, 1, barH);
    state.hits.push({
      type: "span",
      track: "cases",
      span: s,
      x,
      y: barY,
      w: barW,
      h: barH,
    });
  }
  let prevEnd = -1e9;
  for (let i = 0; i < sessions.length; i++) {
    const s = sessions[i];
    const x = Math.max(0, xOfLine(s.start));
    const nextX = i + 1 < sessions.length ? xOfLine(sessions[i + 1].start) : w;
    const maxW = Math.max(0, Math.min(nextX, w) - x - 3);
    if (maxW < 10 || x + 2 < prevEnd) continue;
    const label = pickCaseLabel(ctx, s, maxW);
    if (!label) continue;
    ctx.fillStyle = "rgba(230,238,246,0.92)";
    ctx.fillText(label, x + 1, y + 12);
    prevEnd = x + 1 + ctx.measureText(label).width;
  }
}

function drawRuler(ctx, w) {
  ctx.fillStyle = "#101820";
  ctx.fillRect(0, 0, w, RULER_H);
  ctx.fillStyle = "#6a7c90";
  ctx.font = "10px ui-sans-serif, sans-serif";
  const n = lineCount();
  const target = 80;
  const linesPer = Math.max(1, Math.round(target / state.scale));
  const step = niceStep(linesPer);
  const a = lineAtX(0);
  const b = lineAtX(w);
  const start = Math.floor(a / step) * step;
  for (let i = Math.max(1, start); i <= b; i += step) {
    const x = xOfLine(i);
    ctx.fillStyle = "#3a516c";
    ctx.fillRect(x, RULER_H - 6, 1, 6);
    ctx.fillStyle = "#8a9bb0";
    ctx.fillText(String(i), x + 3, 12);
  }
  void n;
}

function niceStep(n) {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(1, n))));
  const m = n / p;
  if (m <= 1) return p;
  if (m <= 2) return 2 * p;
  if (m <= 5) return 5 * p;
  return 10 * p;
}

function drawNle() {
  const data = state.data;
  if (!data) return;
  const cv = $("nle-canvas");
  const { w, h, ctx } = canvasSize(cv);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#121a22";
  ctx.fillRect(0, 0, w, h);
  state.hits = [];
  const layout = trackLayout();
  drawRuler(ctx, w);
  ctx.strokeStyle = "#1b2733";
  ctx.lineWidth = 1;
  for (const t of layout) {
    ctx.beginPath();
    ctx.moveTo(0, t.y);
    ctx.lineTo(w, t.y);
    ctx.stroke();
  }
  const tracks = data.tracks || {};
  const byKey = Object.fromEntries(layout.map((t) => [t.key, t]));
  drawCases(ctx, byKey.cases.y, byKey.cases.h, w);
  drawTicks(ctx, byKey.log.y, byKey.log.h, w);
  drawSpans(ctx, tracks.l1, byKey.l1.y, byKey.l1.h, (s) => L1_COLOR[s.label], "l1");
  drawSpans(ctx, tracks.l2, byKey.l2.y, byKey.l2.h, (s) => L2_COLOR[s.label] || L2_COLOR[s.label.split(" · ").at(-1)] || "#5aa6e8", "l2");
  drawSpans(ctx, tracks.l3, byKey.l3.y, byKey.l3.h, (s) => L3_COLOR[s.label] || "#7466b9", "l3");
  if (byKey.device) {
    drawSpans(ctx, tracks.device, byKey.device.y, byKey.device.h, (s) => s.mark === "anomaly" ? LOG_COLOR.异常 : DEV_COLOR[s.label] || (s.event_id?.startsWith("input_") ? DEV_COLOR.输入 : s.event_id?.startsWith("fusion_") ? DEV_COLOR.融合控制 : null) || (s.mark === "key" ? "#b78b32" : "#6a7c8f"), "device");
  }

  // exit markers: thin dim line
  for (const m of tracks.markers || []) {
    if (m.kind !== "exit") continue;
    const x = xOfLine(m.line) + state.scale * 0.5;
    ctx.strokeStyle = "rgba(227,93,93,0.45)";
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(x, RULER_H);
    ctx.lineTo(x, h);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  const pins = uniqueStartups(tracks.markers).slice().sort((a, b) => a.line - b.line);
  let badgeRight = -1e9;
  ctx.font = "10px ui-sans-serif, sans-serif";
  for (const pin of pins) {
    const x = xOfLine(pin.line) + state.scale * 0.5;
    ctx.strokeStyle = "rgba(110,200,154,0.7)";
    ctx.lineWidth = 1.25;
    ctx.setLineDash([3, 2]);
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
    ctx.stroke();
    ctx.setLineDash([]);
    let ver = pin.version || "";
    let right = x + 12;
    if (ver) {
      const tw = Math.ceil(ctx.measureText(ver).width) + 8;
      const bx = x + 13;
      if (bx < badgeRight + 8) ver = "";
      else right = bx + tw;
    }
    const r1 = drawFlag(ctx, x, 2, ver);
    if (ver) badgeRight = right;
    state.hits.push({ type: "pin", pin, ...r1 });
  }

  drawPlayhead(ctx, h);
  updatePlayInfo();
  drawOverview();
}

function drawOverview() {
  const cv = $("overview");
  const data = state.data;
  if (!data) return;
  const { w, h, ctx } = canvasSize(cv);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#0c1218";
  ctx.fillRect(0, 0, w, h);
  const n = lineCount();
  const px = (line) => ((line - 1) / n) * w;
  for (const c of (data.tracks && data.tracks.cases) || []) {
    ctx.fillStyle = c.color || "#4e79a7";
    ctx.globalAlpha = 0.55;
    ctx.fillRect(px(c.start), 4, Math.max(2, px(c.end + 1) - px(c.start)), h - 8);
    ctx.globalAlpha = 1;
  }
  const viewW = $("nle-canvas").clientWidth || w;
  const x0 = (state.scrollX / (n * state.scale)) * w;
  const x1 = ((state.scrollX + viewW) / (n * state.scale)) * w;
  ctx.strokeStyle = "rgba(255,255,255,0.7)";
  ctx.strokeRect(x0, 1, Math.max(2, x1 - x0), h - 2);
  const ph = px(state.playhead + 0.5);
  ctx.fillStyle = "#73c1ff";
  ctx.fillRect(ph, 0, 2, h);
  for (const m of (data.tracks && data.tracks.markers) || []) {
    if (m.kind !== "startup") continue;
    ctx.fillStyle = "#6ec89a";
    ctx.fillRect(px(m.line), 1, 2, h - 2);
  }
}

function queueDraw() {
  if (state.drawQueued) return;
  state.drawQueued = true;
  requestAnimationFrame(() => {
    state.drawQueued = false;
    drawNle();
  });
}

function timeOfLine(n) {
  const lines = (state.data && state.data.lines) || [];
  if (!lines.length) return "";
  const first = lines[0].n;
  const ln = lines[n - first];
  if (ln && ln.n === n) return ln.t || "";
  let best = "";
  for (const l of lines) {
    if (l.n > n) break;
    if (l.t) best = l.t;
  }
  return best;
}

function updatePlayInfo() {
  const el = $("play-info");
  if (!el || !state.data) return;
  const t = timeOfLine(state.playhead);
  el.textContent = `行 ${state.playhead} / ${lineCount()}` + (t ? `  ${t}` : "");
}

async function setPlayhead(n, fromTerm = false) {
  const data = state.data;
  if (!data) return;
  const next = clamp(n | 0, 1, lineCount());
  if (next < data.lines_start || next > data.lines_end) {
    await loadTimeline({ center: next });
    return;
  }
  state.requestId++;
  $("nle-tip").hidden = true;
  if ($("search-result").textContent === "搜索中…") setSearchStatus("");
  state.playhead = next;
  state.follow = true;
  $("btn-follow").hidden = true;
  if (state.revealLine != null || !state.lineIndex.has(next)) {
    state.revealLine = next;
    rebuildViewLines();
    renderTerm();
  }
  revealPlayhead();
  updateEventDetail();
  if (fromTerm) renderTerm();
  else scrollTermToPlayhead();
  queueDraw();
}

function scrollTermToPlayhead() {
  const term = $("term");
  const idx = state.lineIndex.has(state.playhead)
    ? state.lineIndex.get(state.playhead)
    : state.viewLines.findIndex((l) => l.n >= state.playhead);
  if (idx < 0) {
    renderTerm();
    return;
  }
  const y = idx * LINE_H - term.clientHeight * 0.35;
  state.progScroll = true;
  term.scrollTop = Math.max(0, y);
  renderTerm();
  requestAnimationFrame(() => {
    state.progScroll = false;
  });
}

function renderTerm() {
  const term = $("term");
  const lines = state.viewLines;
  if (!state.data) return;
  let spacer = term.querySelector("#term-spacer");
  if (!spacer) {
    term.innerHTML = "";
    spacer = document.createElement("div");
    spacer.id = "term-spacer";
    term.appendChild(spacer);
  }
  spacer.style.height = `${Math.max(lines.length, 1) * LINE_H}px`;
  const y = term.scrollTop;
  const vh = term.clientHeight || 200;
  const start = Math.max(0, Math.floor(y / LINE_H) - 6);
  const end = Math.min(lines.length, Math.ceil((y + vh) / LINE_H) + 6);
  const keep = new Set();
  for (let i = start; i < end; i++) keep.add(String(lines[i].n));
  for (const node of [...spacer.children]) {
    if (!keep.has(node.dataset.n)) node.remove();
  }
  const have = new Set([...spacer.children].map((n) => n.dataset.n));
  for (let i = start; i < end; i++) {
    const ln = lines[i];
    const id = String(ln.n);
    let el = have.has(id)
      ? spacer.querySelector(`[data-n="${id}"]`)
      : null;
    if (!el) {
      el = document.createElement("div");
      el.dataset.n = id;
      el.innerHTML = `<span class="tn"></span><span class="tt"></span><span class="tlv"></span><span class="traw"></span>`;
      el.addEventListener("click", () => {
        state.follow = true;
        $("btn-follow").hidden = true;
        setPlayhead(ln.n, true);
        scrollTermToPlayhead();
      });
      spacer.appendChild(el);
    }
    el.style.top = `${i * LINE_H}px`;
    const cls = ["tline"];
    el.title = [ln.step, ln.notes, ln.raw].filter(Boolean).join("\n");
    if (ln.n === state.playhead) cls.push("play");
    if (ln.special === "startup") cls.push("startup");
    else if (ln.special === "version") cls.push("version");
    if (ln.mark === "key") cls.push("key");
    if (ln.mark === "anomaly") cls.push("anomaly");
    if (ln.noise) cls.push("noise");
    el.className = cls.join(" ");
    el.querySelector(".tn").textContent = ln.n;
    el.querySelector(".tt").textContent = ln.t || "";
    const lv = el.querySelector(".tlv");
    lv.textContent = ln.lv || "";
    lv.className = "tlv" + (ln.lv ? ` lv-${ln.lv}` : "");
    el.querySelector(".traw").textContent = ln.raw || "";
  }
}

function hitAt(mx, my) {
  for (let i = state.hits.length - 1; i >= 0; i--) {
    const h = state.hits[i];
    if (mx >= h.x && mx <= h.x + h.w && my >= h.y && my <= h.y + h.h) return h;
  }
  return null;
}

function tipHtml(hit) {
  if (!hit) return "";
  if (hit.type === "pin") {
    const p = hit.pin;
    return `启动${p.version ? "  " + p.version : ""}\n行 ${p.line}` + (p.t ? `  ${p.t}` : "");
  }
  const s = hit.span;
  const name = hit.track === "cases" ? fullCaseLabel(s) : s.label;
  let out = `${name}\n行 ${s.start}–${s.end}`;
  if (s.t0) out += `\n${s.t0} – ${s.t1 || ""}`;
  const errs = s.errors || [];
  if (errs.length) {
    for (const e of errs) {
      const flag = e.over ? "  超限" : "";
      out += `\n${e.label}  ${Number(e.value).toFixed(2)} mm${flag}`;
    }
    if (s.error_max != null) out += `\n最大  ${Number(s.error_max).toFixed(2)} mm`;
  }
  if (s.notes) out += "\n" + s.notes;
  if (s.result_state) out += "\n" + s.result_state;
  if (s.force_line) out += "\n" + forceText(s.force_line);
  return out;
}

function bindNle() {
  const cv = $("nle-canvas");
  const ov = $("overview");
  const tip = $("nle-tip");

  cv.addEventListener("wheel", (ev) => {
    if (!state.data) return;
    const scroll = $("track-scroll");
    if (!ev.shiftKey && !ev.deltaX && scroll.scrollHeight > scroll.clientHeight) return;
    ev.preventDefault();
    const dx = ev.deltaX || ev.deltaY;
    state.scrollX = clamp(state.scrollX + dx, 0, maxScroll());
    queueDraw();
  }, { passive: false });

  cv.addEventListener("pointerdown", (ev) => {
    if (!state.data) return;
    cv.setPointerCapture(ev.pointerId);
    const rect = cv.getBoundingClientRect();
    const x = ev.clientX - rect.left;
    const y = ev.clientY - rect.top;
    cv.classList.add("dragging");
    state.drag = {
      kind: "pan",
      x0: x,
      y0: y,
      sx: state.scrollX,
      moved: false,
      hit: hitAt(x, y),
    };
  });

  cv.addEventListener("pointermove", (ev) => {
    const rect = cv.getBoundingClientRect();
    const x = ev.clientX - rect.left;
    const y = ev.clientY - rect.top;
    if (state.drag) {
      const dx = x - state.drag.x0;
      if (Math.abs(dx) > 3) state.drag.moved = true;
      state.scrollX = clamp(state.drag.sx - dx, 0, maxScroll());
      queueDraw();
      tip.hidden = true;
      return;
    }
    const hit = hitAt(x, y);
    if (hit) {
      tip.hidden = false;
      tip.textContent = tipHtml(hit);
      const box = $("nle").getBoundingClientRect();
      tip.style.left = `${clamp(ev.clientX - box.left + 12, 0, Math.max(0, box.width - tip.offsetWidth - 4))}px`;
      tip.style.top = `${clamp(ev.clientY - box.top + 12, 0, Math.max(0, box.height - tip.offsetHeight - 4))}px`;
      cv.style.cursor = "pointer";
    } else {
      tip.hidden = true;
      cv.style.cursor = "grab";
    }
  });

  const hideTip = () => { tip.hidden = true; };
  cv.addEventListener("pointerleave", hideTip);
  $("track-scroll").addEventListener("scroll", hideTip);
  function endDrag(ev) {
    if (!state.drag) return;
    const rect = cv.getBoundingClientRect();
    const x = ev.clientX - rect.left;
    const y = ev.clientY - rect.top;
    const d = state.drag;
    state.drag = null;
    cv.classList.remove("dragging");
    if (!d.moved) {
      if (d.hit && d.hit.type === "span") setPlayhead(d.hit.span.start);
      else if (d.hit && d.hit.type === "pin") setPlayhead(d.hit.pin.line);
      else setPlayhead(lineAtX(x));
    }
    void y;
  }
  cv.addEventListener("pointerup", endDrag);
  cv.addEventListener("pointercancel", () => {
    state.drag = null;
    cv.classList.remove("dragging");
  });

  ov.addEventListener("pointerdown", (ev) => {
    if (!state.data) return;
    ov.setPointerCapture(ev.pointerId);
    const seek = (e) => {
      const r = ov.getBoundingClientRect();
      const t = clamp((e.clientX - r.left) / r.width, 0, 1);
      setPlayhead(Math.round(t * (lineCount() - 1)) + 1);
      const viewW = $("nle-canvas").clientWidth || r.width;
      const x = (state.playhead - 0.5) * state.scale;
      state.scrollX = clamp(x - viewW / 2, 0, maxScroll());
      queueDraw();
    };
    state.drag = { kind: "overview" };
    seek(ev);
    const move = (e) => seek(e);
    const up = () => {
      ov.removeEventListener("pointermove", move);
      ov.removeEventListener("pointerup", up);
      state.drag = null;
    };
    ov.addEventListener("pointermove", move);
    ov.addEventListener("pointerup", up);
  });

  $("btn-zoom-in").addEventListener("click", () => {
    const cvw = $("nle-canvas").clientWidth / 2;
    const line = (cvw + state.scrollX) / state.scale;
    state.scale = clamp(state.scale * 1.25, minScale(), maxScale());
    state.scrollX = clamp(line * state.scale - cvw, 0, maxScroll());
    queueDraw();
  });
  $("btn-zoom-out").addEventListener("click", () => {
    const cvw = $("nle-canvas").clientWidth / 2;
    const line = (cvw + state.scrollX) / state.scale;
    state.scale = clamp(state.scale / 1.25, minScale(), maxScale());
    state.scrollX = clamp(line * state.scale - cvw, 0, maxScroll());
    queueDraw();
  });
  $("btn-zoom-fit").addEventListener("click", () => {
    fitZoom();
    queueDraw();
  });
}

function bindTerm() {
  const term = $("term");
  term.addEventListener("scroll", () => {
    if (state.progScroll) {
      renderTerm();
      return;
    }
    if (state.follow) {
      state.follow = false;
      $("btn-follow").hidden = false;
    }
    renderTerm();
  });
  $("btn-follow").addEventListener("click", () => {
    state.follow = true;
    $("btn-follow").hidden = true;
    scrollTermToPlayhead();
  });
}

function bindSplit() {
  const split = $("split");
  const term = $("term-wrap");
  const workspace = $("workspace");
  const nle = $("nle");
  const applyTermH = (h) => {
    nle.style.flex = "";
    nle.style.height = "";
    term.style.flex = `0 0 ${h}px`;
    term.style.height = `${h}px`;
    queueDraw();
  };
  const maxTerm = () => {
    const ws = workspace.getBoundingClientRect().height;
    const splitH = split.getBoundingClientRect().height || 8;
    return Math.max(64, ws - splitH - 290);
  };
  split.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    ev.preventDefault();
    split.setPointerCapture(ev.pointerId);
    const startY = ev.clientY;
    const startH = term.getBoundingClientRect().height;
    const move = (e) => {
      applyTermH(clamp(startH + (e.clientY - startY), 64, maxTerm()));
    };
    const up = () => {
      split.removeEventListener("pointermove", move);
      split.removeEventListener("pointerup", up);
      split.removeEventListener("pointercancel", up);
    };
    split.addEventListener("pointermove", move);
    split.addEventListener("pointerup", up);
    split.addEventListener("pointercancel", up);
  });
  window.addEventListener("resize", () => {
    const h = term.getBoundingClientRect().height;
    const mx = maxTerm();
    if (h > mx) applyTermH(mx);
  });
}

function bindKeys() {
  window.addEventListener("keydown", (ev) => {
    if (!state.data || document.querySelector("dialog[open]")) return;
    const tag = (ev.target && ev.target.tagName) || "";
    if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) return;
    if (ev.key === "ArrowLeft") {
      ev.preventDefault();
      setPlayhead(state.playhead - 1);
    } else if (ev.key === "ArrowRight") {
      ev.preventDefault();
      setPlayhead(state.playhead + 1);
    } else if (ev.key === "Home") {
      ev.preventDefault();
      setPlayhead(1);
    } else if (ev.key === "End") {
      ev.preventDefault();
      setPlayhead(lineCount());
    }
  });
  window.addEventListener("resize", () => {
    if (!state.data) return;
    state.scale = clamp(state.scale, minScale(), maxScale());
    state.scrollX = clamp(state.scrollX, 0, maxScroll());
    renderTerm();
    queueDraw();
  });
}

$("file-input").addEventListener("change", async (ev) => {
  const files = [...ev.target.files];
  ev.target.value = "";
  uploadLogs(files);
});

document.addEventListener("dragover", ev => {
  if (ev.dataTransfer.types.includes("Files")) ev.preventDefault();
});
document.addEventListener("drop", ev => {
  if (!ev.dataTransfer.types.includes("Files")) return;
  ev.preventDefault();
  const files = [...ev.dataTransfer.files].filter(f => /\.(txt|log)$/i.test(f.name));
  if (!files.length) $("upload-status").textContent = "请选择 .txt 或 .log 日志文件";
  else uploadLogs(files);
});

async function uploadLogs(files) {
  if (!files.length) return;
  const fd = new FormData();
  for (const f of files) fd.append("files", f, f.name);
  fd.append("last_modified", JSON.stringify(files.map(f => f.lastModified)));
  $("upload-status").textContent = `正在导入 ${files.length} 个文件…`;
  try {
    const res = await fetch("/api/logs", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "导入失败");
    const n = (data.imported || []).length;
    const errors = (data.errors || []).map(e => `${e.name} · ${e.error}`);
    const duplicates = data.imported.filter(r => r.duplicate).length;
    const status = `已导入 ${n - duplicates} 个` + (duplicates ? `，复用 ${duplicates} 个` : "");
    $("upload-status").textContent = [status, ...errors].join("\n");
    await refreshLogs();
    if (data.imported && data.imported[0]) selectLog(data.imported[0].id);
  } catch (e) {
    $("upload-status").textContent = e.message;
  }
}

function applyFilters() {
  $("tog-noise").disabled = $("tog-all").checked;
  if (!state.data) return;
  state.revealLine = null;
  rebuildViewLines();
  renderTerm();
  if (state.follow) scrollTermToPlayhead();
  queueDraw();
}
$("tog-noise").addEventListener("change", applyFilters);
$("tog-all").addEventListener("change", applyFilters);
$("reload-spec").addEventListener("click", async () => {
  try {
    await api("/api/spec/reload", { method: "POST" });
    await Promise.all([refreshSpec(), refreshLogs()]);
    if (state.selected) await loadTimeline({ center: state.playhead, reload: true });
  } catch (e) {
    $("spec-info").textContent = "规则加载失败 · " + e.message;
  }
});

function seekTick(kind, direction) {
  const lines = state.data?.ticks[kind] || [];
  if (!lines.length) return;
  const next = lines.findIndex(n => n > state.playhead);
  const at = lines.findIndex(n => n >= state.playhead);
  const index = direction > 0 ? (next < 0 ? 0 : next)
    : (at <= 0 ? lines.length - 1 : at - 1);
  setSearchStatus(`${kind === "anomaly" ? "异常" : "超限"} ${index + 1} / ${lines.length}`);
  setPlayhead(lines[index]);
}

function searchLog(direction) {
  const q = $("search-log").value.trim();
  const scope = $("search-scope").value;
  if (!q || !state.data) return;
  loadTimeline({ q, scope, direction, after: state.playhead });
}

$("prev-anomaly").onclick = () => seekTick("anomaly", -1);
$("next-anomaly").onclick = () => seekTick("anomaly", 1);
$("next-deviation").onclick = () => seekTick("deviation", 1);
$("search-prev").onclick = () => searchLog("prev");
$("search-next").onclick = () => searchLog("next");
const searchPrompts = {
  raw: "搜索全文件，含隐藏行", event: "中文标签、说明或事件 ID",
  plan: "方案 UUID 或片段", run: "输入 session 数字", phase: "例如 正位、Teach",
  motion: "例如 示教、Idle", next: "例如 约束、Align",
  stage: "例如 设备、filter", ts: "输入 ts 数字",
};
$("search-log").oninput = () => setSearchStatus("");
$("search-scope").onchange = () => {
  $("search-log").placeholder = searchPrompts[$("search-scope").value];
  $("search-log").value = "";
  $("search-log").focus();
  setSearchStatus("");
};
$("search-log").addEventListener("keydown", ev => {
  if (ev.key === "Enter" && !ev.isComposing) searchLog(ev.shiftKey ? "prev" : "next");
});

new ResizeObserver(() => {
  if (!state.data) return;
  state.scale = clamp(state.scale, minScale(), maxScale());
  state.scrollX = clamp(state.scrollX, 0, maxScroll());
  if (state.follow) scrollTermToPlayhead();
  else renderTerm();
  queueDraw();
}).observe($("nle-canvas"));

applyFilters();
bindNle();
bindTerm();
bindSplit();
bindKeys();
refreshSpec();
refreshLogs();
