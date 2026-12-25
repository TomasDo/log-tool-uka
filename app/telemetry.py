"""Trace explicitly numbered Carme fusion states and timestamped pedal events."""
from __future__ import annotations

import re

# Values such as event=first stop retry and the Qt caller can contain spaces.
FIELD = re.compile(r"(?:^|\s)([a-z][a-z0-9_]*)=")
SESSION = re.compile(r"^\[UKA fusion\] session=(\d+)\b")
STAGE = re.compile(r"^\[UKA input\] stage=(\w+)")
PHASES = {
    "Idle": "空闲", "Gravity": "重力补偿", "Teach": "示教",
    "ExitTeach": "退出示教", "MidMove": "中间点移动", "Align": "正位",
    "Constraint": "约束", "Stopping": "停止中", "StopUnconfirmed": "停止未确认",
}
STAGES = {
    "filter": "事件过滤", "main": "主窗口", "device": "设备",
    "application": "应用状态", "navigation": "导航",
}


def _fields(msg: str) -> dict:
    tokens = list(FIELD.finditer(msg))
    values = {
        m[1]: msg[m.end():tokens[i + 1].start() if i + 1 < len(tokens) else None].strip()
        for i, m in enumerate(tokens)
    }
    if msg.startswith(("teach workflow state=", "teach start requested:")):
        return {k: v.removesuffix(",") for k, v in values.items()}
    return values


def _link(previous: dict, current: dict, key: str) -> None:
    previous["trace"]["next_" + key] = current["line"]
    current["trace"]["previous_" + key] = previous["line"]


def annotate_trace(events: list[dict]) -> None:
    """Only link records with source identifiers inside a single load.

    Input 'session' is a snapshot of the navigation counter, including zero
    before the first activation. It cannot prove an active fusion session.
    """
    runs = {}
    inputs = {}
    scope = None
    for ev in events:
        if ev.get("source") == "foreign" or not ev.get("parsed"):
            continue
        key = ev["session_id"], ev["load_id"]
        if scope != key or ev["event_id"] == "operation_start":
            runs.clear()
            inputs.clear()
            scope = key
        msg = ev["message"].strip()
        if not msg.startswith(("[UKA input] ", "[UKA fusion] ", "fusion geometry ",
                               "teach workflow state=", "teach start requested:")):
            continue
        fields = _fields(msg)
        trace = ev["trace"] = {"fields": fields}
        if match := SESSION.match(msg):
            # Some messages use plain prose between session= and the first field.
            run = fields["session"] = match[1]
            trace["run"] = run
            for phase in ("phase", "motion", "next"):
                if fields.get(phase):
                    trace[phase] = fields[phase]
                    trace[phase + "_label"] = PHASES.get(fields[phase])
            if run in runs:
                _link(runs[run], ev, "run")
            if fields.get("event") == "finished":
                runs.pop(run, None)
            else:
                runs[run] = ev
        elif match := STAGE.match(msg):
            stage = match[1]
            trace.update(stage=stage, stage_label=STAGES.get(stage))
            stamp = fields.get("ts", "")
            if not stamp.isdigit():
                continue
            trace["ts"] = stamp
            # filter → main or filter → consume, same Qt timestamp & thread.
            # Device and navigation events lack ts. Never pair by proximity.
            thread = ev["thread"]
            prev = inputs.pop(thread, None)
            if stage == "filter" and fields.get("edge"):
                inputs[thread] = ev
            elif prev and prev["trace"]["ts"] == stamp:
                if ((stage == "main" and prev["trace"]["fields"]["edge"] == fields.get("edge"))
                        or (stage == "filter" and fields.get("action") == "consume")):
                    _link(prev, ev, "input")


def matches(ev: dict, scope: str, query: str) -> bool:
    trace = ev.get("trace") or {}
    fields = trace.get("fields") or {}
    if scope == "event":
        return any(query in str(ev.get(k) or "").casefold() for k in ("step", "event_id", "notes")) or (
            query in fields.get("event", "").casefold()
        )
    if scope in ("phase", "motion", "next"):
        return query in {str(trace.get(k) or "").casefold() for k in (scope, scope + "_label")}
    if scope == "stage":
        return query in {str(trace.get(k) or "").casefold() for k in ("stage", "stage_label")}
    if scope == "plan":
        return query.strip("{}") in str(ev.get("case_id") or "").casefold() and bool(query.strip("{}"))
    return scope in ("run", "ts") and query == trace.get(scope)
