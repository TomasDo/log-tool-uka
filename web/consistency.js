// Optional Carme registration review. Every row link uses original file numbering.
function createCollectionReview(jump) {
  const open = document.getElementById("collection-check");
  const dialog = el("dialog");
  dialog.id = "collection-review";
  dialog.setAttribute("aria-labelledby", "cc-title");
  const title = el("h2", "", "股骨与胫骨采集点检查");
  title.id = "cc-title";
  const plan = el("select");
  plan.id = "cc-plan";
  plan.setAttribute("aria-label", "方案、骨和采集区间");
  const print = button("打印 / 存为 PDF", () => window.print());
  print.id = "cc-print";
  const close = button("关闭", () => dialog.close());
  close.id = "cc-close";
  const report = el("article");
  report.id = "cc-report";
  dialog.append(el("header", "cc-toolbar", title, plan, print, close), report);
  document.body.append(dialog);
  let groups = [], labels = new Map(), date = "", dispose = null;
  const colors = ["#5cbcff", "#ffae63", "#55dabc", "#d79cff", "#fa8295", "#d6dd7c"];
  const color = n => colors[(n - 1) % colors.length];
  const mm = (v, digits = 2) => v == null ? "—" : v.toFixed(digits);
  const xyz = v => v ? v.map(x => mm(x)).join(" / ") : "无有效坐标";
  const roundName = n => "第 " + n + " 批";
  const prefix = open.textContent;
  const p = (...text) => el("p", "", ...text);
  const hint = (...text) => el("p", "cc-hint", ...text);
  const bone = g => g.bone === "femur" ? "股骨" : "胫骨";

  function el(tag, cls, ...children) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...children);
    return node;
  }
  function button(label, action, cls = "") {
    const b = el("button", cls, label);
    b.type = "button";
    b.addEventListener("click", action);
    return b;
  }
  function line(n) {
    return button("行 " + n, () => { dialog.close(); jump(n); }, "cc-line");
  }
  function badge(n) {
    const b = el("span", "cc-round", roundName(n));
    b.style.setProperty("--dot", color(n));
    return b;
  }
  function table(headings, rows) {
    const row = (tag, cells) => el("tr", "", ...cells.map(v => el(tag, "", v)));
    return el("div", "cc-table", el("table", "",
      el("thead", "", row("th", headings)),
      el("tbody", "", ...rows.map(cells => row("td", cells)))));
  }
  function section(title, ...children) {
    return el("section", "cc-section", el("h3", "", title), ...children);
  }
  function label(g) {
    const name = labels.get(g.load_id) || "方案未确认";
    const status = g.total ? g.total + " 条坐标" : g.rounds.length ? "配准记录" :
      g.checks.length ? "验证记录" : g.changes.length ? "修改或回退" : "仅计划点数";
    return [name, bone(g), status, g.time, "行 " + g.start].filter(Boolean).join(" · ");
  }
  function bestIndex(uuid, loadId) {
    let best = -1, score = -1;
    groups.forEach((g, index) => {
      if (uuid != null && g.uuid !== uuid) return;
      if (loadId != null && g.load_id !== loadId) return;
      const n = g.pairs.length ? 5 : g.total ? 4 : g.rounds.length ? 3 :
        g.checks.length ? 2 : g.changes.length ? 1 : 0;
      if (n > score) { best = index; score = n; }
    });
    return best;
  }
  function reset() {
    if (dialog.open) dialog.close();
    groups = [];
    labels.clear();
    open.disabled = true;
    open.textContent = prefix;
    report.replaceChildren();
    plan.replaceChildren();
  }
  function load(data) {
    const previous = groups[plan.selectedIndex];
    groups = data.collection_check || [];
    labels = new Map(data.summaries.flatMap(s => s.openings || [s]).map(s => [s.load_id, s.label]));
    date = data.date_source === "filename" ? data.date : "";
    const available = groups.filter(g => g.pairs.length).length;
    open.textContent = prefix + (available ? " · " + available + " 组可比" : "");
    open.disabled = data.file_quality?.analyzable === false;
    plan.replaceChildren(...groups.map((g, i) => new Option(label(g), i)));
    const found = groups.findIndex(g => g.start === previous?.start && g.bone === previous?.bone);
    plan.selectedIndex = found >= 0 ? found : bestIndex();
  }
  function show(index) {
    if (index !== undefined) plan.selectedIndex = index;
    dialog.showModal();
    render();
  }
  function addShortcut(card, uuid, loadId) {
    if (!uuid) return;
    const i = bestIndex(uuid, loadId);
    if (i < 0) return;
    card.append(button("采集点检查", ev => {
      ev.stopPropagation();
      show(i);
    }, "cc-shortcut"));
  }
  function summary(g) {
    const box = el("section", "cc-conclusion",
      el("h3", "", bone(g) + "注册点"),
      el("h4", "", g.reason || (g.pairs.length + " 组批次可比较")),
      p("有效阵列坐标 " + g.total + " 条　可用 NDI 反算 " + g.paired + " 条"));
    const counts = el("p");
    for (const [key, name] of [["register", "计划注册点"], ["verify", "计划验证点"]]) {
      const item = g.plan[key];
      if (item) counts.append(name + " " + item.count + " 个 ", line(item.line), "　");
    }
    if (counts.childNodes.length) box.append(counts,
      hint("计划点数来自方案加载。仅凭点数、进入页面、修改计划或配准误差，无法确认实际采集数量。"));
    if (g.total) box.append(hint("每批依次写出阵列坐标、探针 NDI 坐标和阵列位姿，表内序号重新编号。批次表示输出记录，不能还原实际操作次数或最终采用的点集。"));
    return box;
  }
  function history(g) {
    const block = section("配准与坐标记录", table(
      ["批次", "记录时间", "配准误差 mm", "阵列 / 探针 / 位姿", "可反算", "同坐标记录", "原文"],
      g.rounds.map(r => [badge(r.n), r.time, r.error ? (r.error.mm ?? "值无效") : "未见",
        r.table_counts.join(" / "), r.paired, r.points.filter(pt => pt.same_as).length, line(r.line)])));
    const issues = g.rounds.flatMap(r => r.issues.map(v => [badge(r.n), v.text, line(v.line)]));
    if (issues.length) block.append(el("details", "cc-notes",
      el("summary", "", "核查缺项或无效记录 · " + issues.length),
      table(["批次", "原因", "原文"], issues)));
    if (g.total) block.append(hint("同坐标统计同一批中与此前记录三轴数值相同的条数。坐标和四元数输出保留两位小数，反算差值受舍入影响，不能用作配准误差。"));
    return block;
  }
  function checks(g) {
    return section("验证点记录", table(["误差索引", "误差 mm", "坐标进度", "CT 坐标 mm", "原文"],
      g.checks.map(c => {
        const links = el("span", "", line(c.line));
        if (c.ct && c.ct.line !== c.line) links.append("　", line(c.ct.line));
        return [c.index ?? "—", c.index == null ? "—" : c.mm ?? "值无效",
          c.ct?.progress ?? "—", c.ct ? xyz(c.ct.xyz) : "—", links];
      })), hint("误差索引从 0 开始，坐标进度从 1 开始。仅合并同线程连续且编号对应的记录。验证点位于 CT 坐标系，不参与阵列点比对。"));
  }
  function changes(g) {
    return section("计划调整与回退", table(["操作", "计划点索引", "CT 坐标 mm", "原文"],
      g.changes.map(v => v.kind === "edit" ?
        ["修改粗配准计划点", v.index, xyz(v.xyz), line(v.line)] :
        ["清空精配准点，回退粗配准", "—", "—", line(v.line)])));
  }
  function comparisons(g) {
    return section("批次间最近点距离",
      table(["对照批次", "双向中位数 mm", "双向最大值 mm"],
        g.pairs.map(pair => [el("span", "", badge(pair.a), "　", badge(pair.b)),
          mm(pair.median), mm(pair.maximum)])),
      hint("在同一骨阵列坐标系内，分别从两批向另一批查找最近点，合并两组距离统计。允许重复匹配，不按序号认定为同一采点。阵列相对骨骼是否移动无法由此判定。"));
  }
  function cloud(g) {
    const sets = g.rounds.filter(r => r.points.length);
    const points = [], refs = new Map();
    for (const r of sets) {
      r.points.forEach((p, i) => {
        const pt = {...p, n: r.n, i, idx: points.length, id: "P" + p.index};
        points.push(pt);
        refs.set([r.n, i].join(), pt);
      });
    }
    function counterparts(pt) {
      return g.pairs.filter(pair => [pair.a, pair.b].includes(pt.n)).map(pair => {
        const forward = pair.a === pt.n;
        const other = forward ? pair.b : pair.a;
        const match = (forward ? pair.ab : pair.ba)[pt.i];
        return {pt: refs.get([other, match.index].join()), mm: match.mm};
      });
    }
    let selected = points[0];
    let matches = [], hits = [], drag = null, yaw = -.48, pitch = -.45, zoom = 1;
    const hidden = new Set();
    const canvas = el("canvas");
    canvas.setAttribute("aria-label", "骨阵列坐标系三维点图，可拖动旋转，也可用右侧列表选点");
    const detail = el("div", "cc-point");
    const selector = el("select");
    selector.setAttribute("aria-label", "选择采集点");
    const pointLabel = pt => roundName(pt.n) + "  " + pt.id;
    for (const pt of points) selector.add(new Option(pointLabel(pt), pt.idx));
    selector.onchange = () => choose(points[selector.value]);
    const toggles = el("div", "cc-toggles");
    const legend = new Map();
    for (const {n} of sets) {
      const check = el("input");
      check.type = "checkbox";
      check.checked = true;
      legend.set(n, check);
      check.onchange = () => {
        if (check.checked) hidden.delete(n);
        else if (hidden.size < sets.length - 1) hidden.add(n);
        else check.checked = true;
        if (hidden.has(selected.n)) choose(points.find(pt => !hidden.has(pt.n)));
        else draw();
      };
      toggles.append(el("label", "", check, badge(n)));
    }
    const ctr = [0, 1, 2].map(k => {
      const values = points.map(pt => pt.xyz[k]);
      return (Math.max(...values) + Math.min(...values)) / 2;
    });
    for (const pt of points) pt.centered = pt.xyz.map((v, k) => v - ctr[k]);
    const radius = Math.max(1, ...points.map(pt => Math.hypot(...pt.centered)));
    const controls = el("div", "cc-views");
    for (const [name, a, b] of [["XY", 0, 0], ["XZ", 0, Math.PI/2], ["YZ", -Math.PI/2, 0], ["复位", -.48, -.45]]) {
      controls.append(button(name, () => { yaw = a; pitch = b; zoom = 1; draw(); }));
    }
    const plot = el("div", "cc-plot", canvas, controls);
    const block = section("采集点分布",
      el("div", "cc-legend", toggles, hint("虚线连接所选点与其他批次的最近点")),
      el("div", "cc-grid", plot, el("aside", "", selector, detail)),
      hint("拖动旋转，滚轮缩放，点击点位查看坐标及原文行号。勾选批次只影响图中显示，距离按三维坐标计算。表中时间为写入时间。"));
    const list = el("details", "cc-notes cc-points", el("summary", "", "查看逐点明细 · 展开后可一并打印"));
    list.ontoggle = () => {
      if (!list.open || list.childElementCount > 1) return;
      list.append(hint("坐标和距离均为毫米。点号取自记录，显示其他批次最近点的编号和距离。点击点号可在图上定位。"));
      for (const s of sets) {
        const others = sets.filter(v => v.n !== s.n);
        const locate = pt => button(pt.id, () => {
          choose(pt);
          plot.scrollIntoView({block: "center"});
        }, "cc-link");
        const rows = points.filter(pt => pt.n === s.n).sort((a, b) => a.line - b.line).map(pt => [
          locate(pt), pt.time, ...pt.xyz.map(v => mm(v)), ...counterparts(pt).map(q =>
            q ? el("span", "", locate(q.pt), "　" + mm(q.mm)) : "—"), line(pt.line)]);
        list.append(el("div", "cc-detail-round", el("h3", "", badge(s.n)),
          table(["点号", "时间", "X", "Y", "Z", ...others.map(v => "对照" + roundName(v.n)), "原文"], rows)));
      }
    };
    function choose(pt) {
      selected = pt;
      selector.value = pt.idx;
      legend.get(pt.n).checked = true;
      hidden.delete(pt.n);
      const pointText = xyz(pt.xyz);
      detail.replaceChildren(el("div", "cc-time", pt.time, "　", line(pt.line)),
        hint("骨阵列坐标 X / Y / Z（mm）"), el("b", "cc-xyz", pointText));
      matches = [];
      const rows = [];
      for (const match of counterparts(pt)) {
        if (!match) continue;
        const q = match.pt;
        matches.push(q);
        rows.push(el("div", "cc-pair", button(pointLabel(q), () => choose(q), "cc-link"),
          el("b", "", mm(match.mm) + " mm"), line(q.line)));
      }
      if (rows.length) detail.append(hint("其他批次的最近点"), ...rows);
      if (pt.closure_mm != null) {
        detail.append(hint("NDI 反算差值 " + mm(pt.closure_mm, 6) + " mm"),
          el("div", "cc-ndi", "探针 ", line(pt.probe_line), "　阵列 ", line(pt.marker_line)));
      } else detail.append(hint("NDI 记录不全或无效，未反算此点。"));
      if (pt.same_as) detail.append(hint("与本批 P" + pt.same_as + " 的记录坐标相同。"));
      draw();
    }
    function draw() {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      const ctx = canvas.getContext("2d");
      ctx.scale(dpr, dpr);
      const ca = Math.cos(yaw), sa = Math.sin(yaw), cb = Math.cos(pitch), sb = Math.sin(pitch);
      const scale = Math.max(1, Math.min(w, h) - 44) / (radius * 2) * zoom;
      function rotate([x, y, z]) {
        const u = x * ca - z * sa, v = x * sa + z * ca;
        return [u, y * cb - v * sb, y * sb + v * cb];
      }
      function project(pt) {
        const [x, y, z] = rotate(pt.centered);
        return {x: w/2 + x * scale, y: h/2 - y * scale, z, pt};
      }
      function stroke(a, b, ink) {
        ctx.strokeStyle = ink;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
      hits = points.filter(pt => !hidden.has(pt.n)).map(project).sort((a, b) => a.z - b.z);
      const origin = project(selected);
      ctx.setLineDash([4, 4]);
      for (const q of matches) if (!hidden.has(q.n)) stroke(origin, project(q), "#d1e1f2");
      ctx.setLineDash([]);
      const dot = ({pt, x, y}, highlight) => {
        const r = 5;
        ctx.fillStyle = color(pt.n);
        ctx.strokeStyle = highlight ? "#ffffff" : "#0a1826";
        ctx.lineWidth = highlight ? 1.6 : 1;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 2 * Math.PI);
        ctx.fill();
        ctx.stroke();
      };
      hits.forEach(hit => dot(hit, false));
      for (const q of matches) if (!hidden.has(q.n)) dot(project(q), true);
      dot(origin, true);
      ctx.beginPath();
      ctx.arc(origin.x, origin.y, 10, 0, 2 * Math.PI);
      ctx.stroke();
      ctx.fillStyle = "#f2f7fd";
      ctx.font = "bold 12px system-ui";
      ctx.fillText(selected.id, origin.x + (origin.x > w - 50 ? -40 : 13), origin.y + 4);
      ctx.lineWidth = 1.2;
      ctx.font = "11px system-ui";
      const center = {x: 42, y: h-42};
      ["X", "Y", "Z"].forEach((axis, i) => {
        const [u, v] = rotate([0, 1, 2].map(j => i === j ? 1 : 0));
        if (Math.hypot(u, v) < .15) return;
        stroke(center, {x: center.x + u*25, y: center.y - v*25}, "#9ab0c6");
        ctx.fillText(axis, center.x + u*34-3, center.y - v*34+4);
      });
      const bar = 10 ** Math.floor(Math.log10(100 / scale));
      stroke({x: w-20, y: h-19}, {x: w-20-bar*scale, y: h-19}, "#9ab0c6");
      ctx.textAlign = "right";
      ctx.fillText(Number(bar.toPrecision(2)) + " mm", w-20, h-25);
    }
    canvas.onpointerdown = e => {
      canvas.setPointerCapture(e.pointerId);
      drag = {x: e.clientX, y: e.clientY, yaw, pitch, moved: false};
    };
    canvas.onpointermove = e => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.hypot(dx, dy) > 3) drag.moved = true;
      if (!drag.moved) return;
      yaw = drag.yaw - dx / 135;
      pitch = drag.pitch + dy / 135;
      draw();
    };
    canvas.onpointerup = e => {
      if (drag && !drag.moved) {
        const box = canvas.getBoundingClientRect();
        let best, radius = 13;
        for (const {x, y, pt} of hits) {
          const d = Math.hypot(e.clientX - box.left - x, e.clientY - box.top - y);
          if (d <= radius) { best = pt; radius = d; }
        }
        if (best) choose(best);
      }
      drag = null;
    };
    canvas.onlostpointercapture = () => { drag = null; };
    canvas.addEventListener("wheel", e => {
      e.preventDefault();
      zoom = Math.max(.5, Math.min(6, zoom * Math.exp(-e.deltaY / 600)));
      draw();
    }, {passive: false});
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    dispose = () => observer.disconnect();
    choose(selected);
    return {block, list};
  }

  function render() {
    dispose?.();
    dispose = null;
    const g = groups[plan.selectedIndex];
    report.replaceChildren();
    report.scrollTop = 0;
    plan.hidden = print.hidden = !g;
    if (!g) {
      report.append(section("未找到注册或验证点记录",
        p("此文件未见股骨、胫骨的计划点数量、配准误差、点坐标或验证记录。可返回日志核查方案加载和准备过程。")));
      return;
    }
    report.append(el("div", "cc-meta", [date, label(g)].filter(Boolean).join("　/　")), summary(g));
    if (g.changes.length) report.append(changes(g));
    if (g.rounds.length) report.append(history(g));
    if (g.pairs.length) report.append(comparisons(g));
    if (g.total && !g.limited && (g.pairs.length || g.rounds.filter(r => r.points.length).length === 1)) {
      const plot = cloud(g);
      report.append(plot.block, plot.list);
    }
    if (g.checks.length) report.append(checks(g));
  }
  open.addEventListener("click", () => show());
  plan.addEventListener("change", render);
  dialog.addEventListener("close", () => {
    dispose?.();
    dispose = null;
  });
  return {reset, load, addShortcut};
}
