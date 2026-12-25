"""Carme daily-log tracks and per-load evidence, indexed by physical line."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from decimal import Decimal

from parser import LOG_RE, event_message, over_limit_reached

ALL_LINES_LIMIT = 30_000
DEFAULT_WINDOW = 12_000
CASE_PALETTE = (
    "#3d8bff", "#ff8c42", "#e63956", "#2ec4b6", "#7b61ff",
    "#f4c430", "#ff5d8f", "#3ddc97", "#c77dff", "#ffb703",
)
UNKNOWN_CASE_COLOR = "#6b7684"
VERSION = re.compile(r"Carme software version:\s*(\S+)", re.I)
BONES = {"femur": "股骨", "tibia": "胫骨"}
MODES = {"mode_guider": "导板模式", "mode_polish": "打磨模式"}
PERIODS = {"before": "截前", "after": "截后"}
PAGES = {
    "startup": "登录", "back_to_login": "登录", "login": "方案管理",
    "back_to_plans": "方案管理", "plan_loaded": "主界面", "page_plan": "方案预览",
    "page_prepare": "准备", "page_gap": "术中评估", "page_navigation": "导航",
}
PREPARE = {
    "femur_register": "股骨注册", "femur_verify": "股骨验证",
    "tibia_register": "胫骨注册", "tibia_verify": "胫骨验证",
}
GAP = {"gap_realtime": "实时", "gap_whole": "全程"}
NAV_BONE = {"nav_tibia": "胫骨", "nav_femur": "股骨", "nav_femur_drill": "股骨钻孔"}
NAV_TASK = {"nav_cutter": "截骨", "nav_check": "截骨验证"}
PLANE_NAMES = {
    "check_tibia_vertical": "胫骨垂直面", "check_tibia_horizontal": "胫骨水平面",
    "check_femur_distal": "股骨远端", "check_femur_posterior": "股骨后方",
}
ERROR_TASK = {
    "femur_error": "femur_register", "tibia_error": "tibia_register",
    "verify_femur": "femur_verify", "verify_tibia": "tibia_verify",
}
LEVELS = {"device": 0, "l1": 1, "l2": 2, "l3": 3}
META_FIELDS = ("session_id", "load_id", "case_id", "event_id", "mark", "notes")
LINE_FIELDS = META_FIELDS + (
    "group", "level", "thread", "category", "step", "timeline", "track", "source",
    "threshold", "threshold_op", "value_mm", "invalid_value", "hlevel", "line_end",
    "trace", "force_line", "point", "count", "matrix",
)


def _scope(ev):
    return (ev.get("session_id"), ev.get("load_id"), ev.get("case_id"))


def enrich_events(events: list[dict]) -> None:
    """Keep measurements on their own lines, before filtering or windowing."""
    before = {}
    for ev in events:
        eid = ev["event_id"]
        ev["hlevel"] = LEVELS.get(ev.get("track"))
        key = _scope(ev)
        if eid not in ("force_before", "force_after"):
            continue
        # A malformed replacement must not silently fall back to an older sample.
        if eid == "force_before":
            before.pop(key, None)
        if ev.get("invalid_value") or any(ev.get(k) is None for k in ("varus", "flexion")):
            continue
        reading = dict(period=eid[6:], varus=ev["varus"], flexion=ev["flexion"])
        ev["force_line"] = reading
        if not ev.get("case_id"):
            continue
        if eid == "force_before":
            before[key] = ev
        elif key in before:
            prior = before[key]
            deltas = {
                "delta_" + field: float(Decimal(str(ev[field])) - Decimal(str(prior[field])))
                for field in ("varus", "flexion")
            }
            if all(math.isfinite(d) for d in deltas.values()):
                reading.update(previous_line=prior["line"], **deltas)


def _span(track, number, label, first, last, times, **extra):
    return dict(id=f"{track}-{number}", label=label, start=first, end=last,
                t0=times[first - 1], t1=times[last - 1], **extra)


def _opening(scope, meta, rows):
    label = meta["case_label"]
    if meta["loads"] > 1:
        label += f" · 第{meta['n']}/{meta['loads']}次加载"
    started = "operation_start" in meta
    loaded = "plan_loaded" in meta
    status = "未见开始手术记录" if loaded else "仅见加载尝试，未见成功或开始记录"
    return dict(
        uuid=scope[2], case_n=meta["case_n"], label=label, color=meta["color"],
        session_id=scope[0], load_id=scope[1], n=meta["n"], loads=meta["loads"],
        start=rows[0]["line"], end=rows[-1]["line_end"], started=started, loaded=loaded,
        idle_detail="" if started else status, steps=_evidence(rows) if started else [],
    )


def _build_cases(events, times):
    """Contiguous segments for the ruler, one evidence card per plan ID."""
    cases, sessions, markers = [], [], []
    versions, labels, loads, by_plan = {}, {}, defaultdict(list), defaultdict(dict)
    sections = []
    for ev in events:
        scope = _scope(ev)
        sid, load_id, uid = scope
        eid, line = ev["event_id"], ev["line"]
        if not sections or sections[-1][0] != scope:
            sections.append((scope, line))
        if eid in ("startup", "exit", "crash"):
            markers.append(dict(line=line, kind=eid, t=ev.get("time"), session_id=sid))
        elif eid == "version" and (m := VERSION.fullmatch(event_message(ev))):
            versions.setdefault(sid, dict(version=m[1], version_line=line))
        if not uid:
            continue
        by_plan[uid].setdefault(scope, len(by_plan[uid]) + 1)
        loads[scope].append(ev)
        meta = labels.setdefault(scope, {})
        if eid in ("plan_side", "plan_inout"):
            val = event_message(ev).rsplit(" ", 1)[-1].lower()
            if eid == "plan_side":
                meta["side"] = {"left": "左", "right": "右"}.get(val, "侧别未知")
            else:
                meta["compartment"] = {"in": "内侧", "out": "外侧"}.get(val, "间室未知")
        elif eid in MODES:
            meta["mode"] = MODES[eid]
        elif eid in ("plan_loaded", "operation_start"):
            meta[eid] = line

    for marker in markers:
        if marker["kind"] == "startup":
            marker.update(versions.get(marker["session_id"], {}))

    plan_order = {uid: index for index, uid in enumerate(by_plan, 1)}
    for scope, meta in labels.items():
        uid = scope[2]
        index = plan_order[uid]
        name = [f"方案{index}"]
        name.extend(meta[k] for k in ("side", "compartment", "mode") if meta.get(k))
        meta.update(case_n=index, n=by_plan[uid][scope], loads=len(by_plan[uid]),
                    color=CASE_PALETTE[(index - 1) % len(CASE_PALETTE)],
                    case_label=" · ".join(name))

    for i, (scope, first) in enumerate(sections):
        sid, load_id, uid = scope
        if sid is None:  # Incoming foreign lines delimit Carme spans but never create one.
            continue
        last = sections[i + 1][1] - 1 if i + 1 < len(sections) else len(times)
        meta = labels.get(scope, dict(n=0, case_n=0, color=UNKNOWN_CASE_COLOR, case_label="未关联方案"))
        segment = _span("session", i, meta["case_label"], first, last, times, uuid=uid,
                        session_id=sid, load_id=load_id, **meta, **versions.get(sid, {}))
        sessions.append(segment)
        cases.append({**segment, "id": f"case-{i}", "session_ids": [segment["id"]]})

    summaries = []
    for scopes in by_plan.values():
        # No borrowing a result from one opening to fill holes in another.
        openings = [_opening(s, labels[s], loads[s]) for s in scopes]
        chosen = next((o for o in reversed(openings) if o["started"]), openings[-1])
        if len(scopes) > 1:
            chosen = dict(chosen, openings=openings)
        summaries.append(chosen)
    return dict(cases=cases, sessions=sessions, markers=markers), summaries


def _task(eid, bone, mode):
    if eid in PREPARE:
        return "准备", PREPARE[eid]
    if eid in GAP:
        return "术中评估", GAP[eid]
    if eid in NAV_BONE:
        return "导航", NAV_BONE[eid]
    if eid == "nav_polish":
        # Carme shares the polish step switch with the guider workflow.
        if bone == "股骨钻孔":
            return "导航", bone
        action = {"mode_guider": "导板步骤", "mode_polish": "打磨步骤"}.get(mode, "作业步骤")
    elif eid in NAV_TASK:
        action = NAV_TASK[eid]
    else:
        return "", ""
    return "导航", " · ".join(filter(None, (bone, action)))


def _error_row(ev):
    entry = ev.get("value_mm")
    if entry is None or ev.get("invalid_value"):
        return None
    label = "配准" if ev.get("point") is None else f"验证点 {ev['point']}"
    return dict(label=label, value=entry, line=ev["line"], over=over_limit_reached(ev),
                threshold=ev.get("threshold"), threshold_op=ev.get("threshold_op"))


def _detail_page(eid):
    if eid.startswith(("gap_", "planning_")) or eid in ("force_before", "force_after", "implant_reset"):
        return "术中评估"
    if eid.startswith(("polish_", "drill_", "cut_", "reamer_")) or eid in PLANE_NAMES:
        return "导航"
    if eid == "probe_start" or eid.endswith("_cartilage"):
        return "准备"
    return None


def _build_tracks(events, times):
    tracks = {k: [] for k in ("l1", "l2", "l3", "device")}
    active = {}
    scope = mode = bone = parent = None

    def finish(track, end):
        sp = active.pop(track, None)
        if sp:
            sp["end"] = max(end, sp["start"])
            sp["t1"] = times[sp["end"] - 1]

    def emit(track, label, event, continuous=False):
        line = event["line"]
        finish(track, line - 1)
        spans = tracks[track]
        info = {k: event.get(k) for k in META_FIELDS}
        sp = _span(track, len(spans), label, line, event["line_end"], times,
                   level=LEVELS[track], **info)
        spans.append(sp)
        if continuous:
            active[track] = sp
        return sp

    def finish_all(end):
        for track in list(active):
            finish(track, end)

    for ev in events:
        eid, line = ev["event_id"], ev["line"]
        if _scope(ev) != scope:
            finish_all(line - 1)
            scope, mode, bone, parent = _scope(ev), None, None, None
        if eid == "foreign":
            continue
        if eid in ("exit", "crash", "navigation_end"):
            if eid == "navigation_end":
                finish_all(line - 1)
                emit("l1", ev["step"], ev)
            else:
                finish_all(ev["line_end"])
            parent = bone = None
            continue
        if eid in MODES:
            mode = eid
        if eid in NAV_BONE:
            bone = NAV_BONE[eid]
        if eid in PAGES:
            page = PAGES[eid]
            # The child's switch may precede the take_over log in UKAMainWindow.
            if parent != page:
                finish("l2", line - 1)
                finish("l3", line - 1)
                parent = None
            if page != "导航":
                bone = None
            emit("l1", page, ev, True)
            continue
        track = ev.get("track")
        if track == "l2":
            parent, name = _task(eid, bone, mode)
            if parent != "导航":
                bone = None
            finish("l3", line - 1)
            emit("l2", name or ev["step"], ev, True)
        elif track == "l3":
            label = ev["step"]
            page = _detail_page(eid)
            if page and parent != page:
                finish("l2", line - 1)
                parent = page
                if page != "导航":
                    bone = None
            continuous = (eid.startswith(("polish_", "drill_", "cut_")) or eid in PLANE_NAMES
                          or eid in ("gap_before_start", "gap_after_start", "planning_start"))
            sp = emit("l3", label, ev, continuous)
            error = _error_row(ev)
            if error:
                sp["errors"] = [error]
                sub = active.get("l2")
                if sub and sub["event_id"] == ERROR_TASK.get(eid):
                    sub.setdefault("errors", []).append(error)
                    sub["error_max"] = max(sub.get("error_max", 0), error["value"])
            elif eid.endswith("_fine_clear") and "l2" in active:
                if active["l2"]["event_id"].split("_")[0] == eid.split("_")[0]:
                    active["l2"]["result_state"] = "精配准已回退，历史误差仅供回查"
            elif ev.get("force_line"):
                sp["force_line"] = ev["force_line"]
        elif track == "device" or (ev.get("level") in ("W", "E", "C") and not track):
            sp = emit("device", ev["step"] or "设备提示", ev)
            if ev.get("trace"):
                sp["trace"] = ev["trace"]
    finish_all(len(times))
    return tracks


def _item(key, name, state, event, detail, **extra):
    row = dict(id=key, name=name, ok=state == "recorded", status=state, detail=detail, **extra)
    if event:
        row["line"] = event["line"]
    if not row["ok"]:
        row["missing_detail"] = detail
    return row


def _registration(rows, bone, label):
    """Verification indices are zero-based and configured per plan, per bone."""
    result = cleared = edit = verify_step = expected = malformed = None
    points = {}
    for ev in rows:
        eid = ev["event_id"]
        if eid == bone + "_verify_count":
            expected = ev.get("count")
        elif eid == bone + "_coarse_edit":
            edit = ev
        elif eid == bone + "_fine_clear":
            cleared, result, verify_step, malformed = ev, None, None, None
            points.clear()
        elif eid == bone + "_error":
            result, cleared, verify_step, edit, malformed = ev, None, None, None, None
            points.clear()  # get_result_* resets the matching bone's verification.
        elif eid == bone + "_verify":
            verify_step = ev
        elif eid == "verify_" + bone:
            n = ev.get("point")
            if n is None:
                malformed = ev
                continue
            if n == 0:
                malformed = None
            # A repeated or smaller point index supersedes the old tail.
            while points and next(reversed(points)) >= n:
                points.popitem()
            points[n] = ev

    if cleared:
        status, text = "cleared", "已清空精配准点并回退粗配准"
    elif result and _error_row(result):
        status = "warning" if over_limit_reached(result) else "recorded"
        text = f"误差 {result['value_mm']} mm" + ("，达到排查阈值" if status == "warning" else "")
    elif result:
        status, text = "invalid", "误差值无效"
    elif edit:
        status, text = "edited", "仅见粗配准计划点修改，未见配准误差"
    else:
        status, text = "missing", "未见配准误差"
    if edit and result:
        text += "，其后有粗点修改"
        status = "edited"
    registration = _item(bone + "_register", label + "注册", status, cleared or result or edit, text)
    verified = [i for i, ev in points.items() if _error_row(ev)]
    bad = [ev for ev in points.values() if not _error_row(ev) or over_limit_reached(ev)]
    target = next(iter(points.values()), None)
    if malformed:
        status, text, target = "invalid", "本轮有无效验证点记录，需核对原文", malformed
    elif points:
        known = isinstance(expected, int) and expected > 0
        complete = known and len(verified) == expected and min(verified) == 0 and max(verified) == expected - 1
        status = "recorded" if complete else "partial"
        text = f"有 {len(verified)} 个误差值" + (f"，计划 {expected} 点" if known else "，计划点数未知")
        if known and not complete:
            text += "，点号记录不全或与计划不符"
        if bad:
            target, status = bad[0], "warning"
            text += "，存在超限或无效值"
    elif cleared:
        status, text, target = "cleared", "回退后未见新的验证误差", cleared
    elif verify_step:
        status, text, target = "entered", "进入验证，未见验证误差", verify_step
    else:
        status, text = "missing", "未见验证误差"
    verification = _item(bone + "_verify", label + "验证", status, target, text,
                         points=verified, expected=expected)
    return [registration, verification]


def _gap(rows, period, label):
    """Changing the displayed track is independent of starting a new capture."""
    start = stop = None
    pending = False
    for ev in rows:
        eid = ev["event_id"]
        if eid == "gap_" + period + "_start":
            start, stop, pending = ev, None, True
        elif eid == "gap_" + period + "_stop":
            if not pending:
                start = None
            stop, pending = ev, False
        elif eid in ("gap_before", "gap_after", "navigation_end", "page_navigation",
                     "page_prepare", "page_plan", "gap_before_start", "gap_after_start"):
            pending = False
    if start and stop:
        status, text = "recorded", f"开始行 {start['line']}，结束行 {stop['line']}"
    elif start:
        status, text = "started", "只见开始，未见结束"
    elif stop:
        status, text = "partial", "只见结束，未见对应开始"
    else:
        status, text = "missing", "未见采集起止"
    return _item("gap_" + period, label + "间隙", status, stop or start, text)


def _force_text(f):
    text = f"内外翻 {f['varus']}°，屈曲 {f['flexion']}°"
    if "previous_line" in f:
        text += f"，较截前行 {f['previous_line']} 分别变化 {f['delta_varus']:+}°、{f['delta_flexion']:+}°"
    return text


def _evidence(rows):
    latest = {ev["event_id"]: ev for ev in rows}
    steps = []
    for bone, label in BONES.items():
        steps.extend(_registration(rows, bone, label))
    for period, label in PERIODS.items():
        steps.append(_gap(rows, period, label))
        key = "force_" + period
        ev = latest.get(key)
        if ev and ev.get("force_line"):
            status, text = "recorded", _force_text(ev["force_line"])
        elif ev:
            status, text = "invalid", "力线角度记录无效"
        else:
            status, text = "missing", "未见力线角度"
        steps.append(_item(key, label + "力线", status, ev, text))
        report = latest.get("force_report_" + period)
        if report:
            steps.append(_item(report["event_id"], label + "力线图", "recorded", report, "有写图记录"))
    for key in ("probe_start", "reamer_start", "reamer_finish", "planning_start", "planning_end"):
        if key in latest:
            ev = latest[key]
            state = "started" if key.endswith("_start") else "recorded"
            steps.append(_item(key, ev["step"], state, ev, "有开始记录" if state == "started" else "有结束记录"))
    planes = []
    for key, name in PLANE_NAMES.items():
        ev = latest.get(key)
        if ev:
            planes.append(_item(key, name, "entered", ev, "切换到此验证步"))
    if planes:
        steps.append(_item("plane_switch", "截骨验证", "entered", latest[planes[0]["id"]],
                           "切步不能证明已采集", planes=planes))
    for bone, label in BONES.items():
        key = bone + "_cut_matrix"
        ev = latest.get(key)
        if ev:
            valid = bool(ev.get("matrix")) and not ev.get("invalid_value")
            steps.append(_item(key, label + "截后矩阵", "recorded" if valid else "invalid",
                               ev, "已记录矩阵" if valid else "矩阵记录无效"))
    nav = latest.get("page_navigation")
    end = latest.get("navigation_end")
    if end and (not nav or end["line"] > nav["line"]):
        steps.append(_item("navigation", "导航", "recorded", end, "有结束记录"))
    elif nav:
        steps.append(_item("navigation", "导航", "entered", nav, "已进入，未见后续结束记录"))
    return steps


def _window(raw_lines, events, center, window):
    n = len(raw_lines)
    lo, hi = 1, n
    if n > ALL_LINES_LIMIT:
        size = max(1, min(window or DEFAULT_WINDOW, ALL_LINES_LIMIT))
        lo = max(1, min((center or 1) - size // 2, n - size + 1))
        hi = lo + size - 1
    rows = []
    for i in range(lo, hi + 1):
        raw = raw_lines[i - 1]
        m = LOG_RE.fullmatch(raw)
        lv = m[4] if m else ""
        rows.append(dict(n=i, raw=raw, lv=lv, level=lv or None, thread=m[5] if m else None,
                         t=m[1] if m else "", block=False, mark="none", noise=False, special=""))
    for ev in events:
        start, end = ev["line"], ev["line_end"]
        if start > hi:
            break
        if end < lo:
            continue
        fields = {k: ev[k] for k in LINE_FIELDS if k in ev}
        fields.update(event_line=start, lv=ev.get("level") or "", t=ev.get("time") or "",
                      noise=ev.get("category") == "noise" or ev.get("source") == "noise",
                      block=bool(ev.get("block")))
        for i in range(max(lo, start), min(hi, end) + 1):
            rows[i - lo].update(fields)
        if lo <= start and ev["event_id"] in ("startup", "version"):
            rows[start - lo]["special"] = ev["event_id"]
    return dict(line_count=n, lines=rows, lines_windowed=lo > 1 or hi < n,
                lines_start=lo, lines_end=hi)


def build_nle(events: list[dict], raw_lines: list[str],
              center: int | None = None, window: int | None = None) -> dict:
    """Whole-file tracks and counts, with bounded terminal rows."""
    if events and "hlevel" not in events[0]:
        enrich_events(events)
    times = [""] * len(raw_lines)
    ticks = {"key": [], "anomaly": [], "deviation": []}
    for ev in events:
        for i in range(ev["line"] - 1, ev["line_end"]):
            times[i] = ev.get("time") or ""
        if ev["mark"] in ("key", "anomaly"):
            ticks[ev["mark"]].append(ev["line"])
        if over_limit_reached(ev):
            ticks["deviation"].append(ev["line"])
    cases, summaries = _build_cases(events, times)
    tracks = _build_tracks(events, times)
    return dict(**_window(raw_lines, events, center, window),
                ticks=ticks, tracks={**tracks, **cases}, summaries=summaries)
