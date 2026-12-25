"""Review Carme registration dumps, verification records and related plan metadata.

The three log tables are snapshots emitted by UKAPrepareBusiness, not a
time series. Never associate points across a table restart or a plan boundary.
"""

from __future__ import annotations

import math
import re
from itertools import combinations
from statistics import median


BONE = r"(femur|tibia)"
TABLES = (
    re.compile(rf"probe2{BONE}marker point (\d{{1,6}}):\s*(.*)"),
    re.compile(rf"probe2ndi {BONE} point (\d{{1,6}}):\s*(.*)"),
    re.compile(rf"{BONE}marker2ndi NDIDATA (\d{{1,6}}):\s*(.*)"),
)
COUNT = re.compile(rf"{BONE} (register|verify) points num (\d{{1,6}})")
ERROR = re.compile(rf"{BONE} register error\s+(.*)")
VERIFY = re.compile(rf"{BONE} verify point (\d{{1,6}}) error\s+(.*)")
CHECK = re.compile(rf"probe2{BONE}marker check point (\d{{1,6}}):\s*(.*)")
EDIT = re.compile(rf"modify {BONE} coarse point, index:\s*(\d{{1,6}}),\s*to\((.*)\)")
CLEAR = re.compile(rf"{BONE} fine points cleared, register result reverted to coarse")
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
# Limits apply to the graph and quadratic comparisons, never to the raw log.
MAX_POINTS, MAX_ROUNDS, MAX_TOTAL = 256, 24, 1500


def _numbers(text, size):
    fields = [v.strip() for v in text.split(",")]
    if len(fields) != size or not all(NUMBER.fullmatch(v) for v in fields):
        return None
    values = [float(v) for v in fields]
    if all(math.isfinite(v) and abs(v) < 1e100 for v in values):
        return values
    return None


def _error(text):
    values = _numbers(text, 1)
    return values[0] if values and values[0] >= 0 else None


def _closure(xyz, probe, pose):
    # UKAPrepareBusiness serializes q0, qx, qy, qz, tx, ty, tz to two decimals.
    # Normalize the rounded quaternion for a descriptive inverse rotation only.
    length = math.hypot(*pose[:4])
    if not length:
        return None
    w, x, y, z = (v / length for v in pose[:4])
    a, b, c = (u - v for u, v in zip(probe, pose[4:]))
    local = [
        (1-2*(y*y+z*z))*a + 2*(x*y+w*z)*b + 2*(x*z-w*y)*c,
        2*(x*y-w*z)*a + (1-2*(x*x+z*z))*b + 2*(y*z+w*x)*c,
        2*(x*z+w*y)*a + 2*(y*z-w*x)*b + (1-2*(x*x+y*y))*c,
    ]
    return math.dist(xyz, local)


def _new_group(ev, bone):
    return dict(uuid=ev.get("case_id"), session_id=ev.get("session_id"),
                load_id=ev.get("load_id"), bone=bone, start=ev["line"],
                time=ev.get("time"), plan={}, rounds=[], checks=[], changes=[])


def _new_round(g, ev, error=None):
    r = dict(n=len(g["rounds"]) + 1, line=ev["line"], time=ev.get("time"),
             error=error, points=[], issues=[], tables=[{}, {}, {}], stage=0)
    g["rounds"].append(r)
    return r


def _table_row(g, active, ev, stage, match):
    index = int(match[2])
    thread = ev.get("thread")
    current = active.get(thread)
    # Each table is emitted by iterating an ordered map and re-numbering from 1.
    if (not current or current[0] is not g or stage < current[1]["stage"] or
            (stage == 0 and index == 1 and current[1]["tables"][0])):
        active[thread] = g, _new_round(g, ev)
    r = active[thread][1]
    r["stage"] = stage
    table = r["tables"][stage]
    value = _numbers(match[3], 7 if stage == 2 else 3)
    line = ev["line"]
    if index in table:
        r["issues"].append(dict(line=line, text=f"表内序号 {index} 重复，停用该编号"))
        value = None
    elif not index or value is None:
        r["issues"].append(dict(line=line, text="表内序号或坐标无效"))
        value = None
    table[index] = (line, value, ev.get("time"))


def _finish_round(r):
    marker, probe, pose = r.pop("tables")
    r.pop("stage")
    r["table_counts"] = [len(marker), len(probe), len(pose)]
    seen = {}
    for index in sorted(marker.keys() | probe.keys() | pose.keys()):
        line, xyz, time = marker.get(index, (None, None, None))
        probe_line, pos, _ = probe.get(index, (None, None, None))
        marker_line, transform, _ = pose.get(index, (None, None, None))
        if xyz is None:
            if index not in marker:
                r["issues"].append(dict(line=probe_line or marker_line,
                                        text=f"编号 {index} 缺阵列坐标，不能补作采集点"))
            continue
        closure = _closure(xyz, pos, transform) if pos and transform else None
        if closure is None:
            r["issues"].append(dict(line=line, text=f"编号 {index} 的 NDI 记录不全或无效"))
        repeated = seen.setdefault(tuple(xyz), index)
        r["points"].append(dict(index=index, xyz=xyz, line=line, time=time, probe_line=probe_line,
                                marker_line=marker_line, closure_mm=closure,
                                same_as=repeated if repeated != index else None))
    r["paired"] = sum(p["closure_mm"] is not None for p in r["points"])


def _nearest(points, other):
    result = []
    for pt in points:
        dist, index = min((math.dist(pt["xyz"], q["xyz"]), i) for i, q in enumerate(other))
        result.append(dict(index=index, mm=dist))
    return result


def _finish(g):
    rounds = g["rounds"]
    for r in rounds:
        _finish_round(r)
    sets = [r for r in rounds if r["points"]]
    total = sum(len(r["points"]) for r in sets)
    g.update(total=total, paired=sum(r["paired"] for r in sets), pairs=[], reason=None)
    if not sets:
        g["reason"] = "未见有效的骨阵列注册点坐标"
    elif len(sets) > MAX_ROUNDS or total > MAX_TOTAL or any(len(r["points"]) > MAX_POINTS for r in sets):
        g["reason"] = "记录数量超过绘图与比对上限，可按行号核查原文"
        g["limited"] = True
    elif not g["uuid"] or g["load_id"] is None or g["session_id"] is None:
        g["reason"] = "方案或会话归属不明，不跨批次比对"
    elif len(sets) < 2:
        g["reason"] = "仅一批有有效坐标，无法跨批次比较"
    else:
        for a, b in combinations(sets, 2):
            ab = _nearest(a["points"], b["points"])
            ba = _nearest(b["points"], a["points"])
            values = [q["mm"] for q in ab + ba]
            g["pairs"].append(dict(a=a["n"], b=b["n"], ab=ab, ba=ba,
                                   median=median(values), maximum=max(values)))
    return g


def build_consistency(events):
    """Group evidence per load, operation and bone, never by file-level UUID alone."""
    groups = []
    context = None
    bones, active, pending = {}, {}, {}
    for ev in events:
        eid = ev.get("event_id")
        key = (ev.get("session_id"), ev.get("load_id"), ev.get("case_id"))
        if key != context or eid in ("startup", "plan_loading", "plan_load", "back_to_plans",
                                      "back_to_login", "exit", "crash", "foreign"):
            bones.clear()
            active.clear()
            pending.clear()
            context = key
        if (not ev.get("parsed") or ev.get("source") == "foreign" or eid == "foreign"
                or not ev.get("thread")):
            active.clear()
            pending.clear()
            continue
        msg = ev["message"].strip()
        if eid == "operation_start":
            # The plan point counts precede the first start, and are not samples.
            active.clear()
            pending.clear()
            bones = {b: g for b, g in bones.items()
                     if not (g["rounds"] or g["checks"] or g["changes"])}
            continue
        thread = ev.get("thread")
        check = pending.pop(thread, None)
        for stage, regex in enumerate(TABLES):
            m = regex.fullmatch(msg)
            if m:
                break
        if m:
            if m[1] not in bones:
                bones[m[1]] = _new_group(ev, m[1])
                groups.append(bones[m[1]])
            _table_row(bones[m[1]], active, ev, stage, m)
            continue
        active.pop(thread, None)
        for kind in (COUNT, ERROR, VERIFY, CHECK, EDIT, CLEAR):
            m = kind.fullmatch(msg)
            if m:
                break
        if not m:
            continue
        if m[1] not in bones:
            bones[m[1]] = _new_group(ev, m[1])
            groups.append(bones[m[1]])
        g = bones[m[1]]
        line = ev["line"]
        if kind == COUNT:
            g["plan"][m[2]] = dict(count=int(m[3]), line=line)
        elif kind == ERROR:
            active[thread] = g, _new_round(g, ev, dict(mm=_error(m[2]), line=line))
        elif kind == VERIFY:
            v = dict(line=line, index=int(m[2]), mm=_error(m[3]), ct=None)
            g["checks"].append(v)
            pending[thread] = (g, v)
        elif kind == CHECK:
            # UKARegister writes the error then increments the index before
            # signalling progress. CT records can also appear with no error.
            if check and check[0] is g and check[1]["index"] + 1 == int(m[2]):
                v = check[1]
            else:
                v = dict(line=line, index=None, mm=None)
                g["checks"].append(v)
            v["ct"] = dict(line=line, progress=int(m[2]), xyz=_numbers(m[3], 3))
        elif kind == EDIT:
            g["changes"].append(dict(kind="edit", line=line, index=int(m[2]), xyz=_numbers(m[3], 3)))
        elif kind == CLEAR:
            g["changes"].append(dict(kind="clear", line=line))
    return [_finish(g) for g in groups]
