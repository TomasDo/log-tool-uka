"""Parse Carme spdlog daily-logger files into classified events."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path

from spec import Spec

LOG_RE = re.compile(
    r"^[\ufeff\x00]*\[(\d{2}:\d{2}:\d{2}(?:\.\d{3})?) ([+\-]\d{2}:?\d{2})\] "
    r"\[(\w+)\] "
    r"\[---([TDIWEC])---\] "
    r"\[thread (\d+)\] ?(.*)$"
)
DATE_IN_NAME = re.compile(r"log_file_(\d{4}-\d{2}-\d{2})")
CST = timezone(timedelta(hours=8))

MAX_EVENTS_PAYLOAD = 50_000

CRASH_RE = re.compile(r"^(?:[= ]*CRASH DETECTED[= ]*|Caught signal\s+\d+\b.*)$")
CRASH_END_RE = re.compile(r"[= ]*END OF BACKTRACE[= ]*")
PLAN_RE = re.compile(
    r"loading plan id\s+(?:\{([0-9a-f-]{36})\}|([0-9a-f-]{36}))", re.I
)
UUID_RE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
START = "startup carme application"
OTHER_STARTS = ("Titan Application Startup", "Oberon Application Startup")
# Shared logger name, log directory, robot commands and plan UUID alone don't
# identify a product. These messages are specific to the Carme workflow.
CARME_PREFIXES = (
    START, "Carme software version:", "Carme application exit", "loading plan id ",
    "[UKA input] ", "[UKA fusion] ", "loading plan inout side ",
    "click start operation btn", "prepare femur register step",
    "prepare tibia register step", "prepare femur verify step",
    "prepare tibia verify step", "switch polish femur ", "switch polish tibia ",
    "switch cut tibia hole", "switch cut femur ", "switch femur drill ",
    "switch check tibia horizontal step", "switch check tibia vertical step",
    "gap measure page take over", "cutter navigation page take over",
    "collect cut before knee varus ", "collect cut after knee varus ",
    "start collect cut before knee gap", "start collect cut after knee gap",
    "select pure guider mode", "select polish mode", "force-line report",
    "implant selection applied ", "femur verify point ", "tibia verify point ",
    "femur register points num ", "tibia register points num ",
)


def extract_date_from_name(name: str) -> str | None:
    m = DATE_IN_NAME.search(name)
    if m:
        try:
            datetime.strptime(m[1], "%Y-%m-%d")
            return m[1]
        except ValueError:
            pass
    return None


def resolve_file_date(
    path: Path, original_name: str | None = None, source_mtime: float | None = None
) -> tuple[str | None, str]:
    """Source mtime is in seconds, never the upload copy timestamp."""
    d = extract_date_from_name(original_name or path.name)
    if d:
        return d, "filename"
    if source_mtime is not None:
        try:
            return datetime.fromtimestamp(source_mtime, CST).strftime("%Y-%m-%d"), "mtime"
        except (ValueError, TypeError, OSError, OverflowError):
            pass
    return None, "unknown"


def parse_log_lines(lines: list[str], file_date: str | None) -> list[dict]:
    events: list[dict] = []
    pending: list[tuple[int, str]] = []
    last_time = None
    last_tz = None
    last_thread = None

    def flush_unmatched() -> None:
        nonlocal pending
        if not pending:
            return
        first_nonblank = next((i for i, (_, s) in enumerate(pending) if s.strip()), len(pending))
        pending = pending[first_nonblank:]
        while pending and not pending[-1][1].strip():
            pending.pop()
        if not pending:
            return
        start = pending[0][0]
        end = pending[-1][0]
        body = [p[1] for p in pending]
        raw = "\n".join(body)
        first = body[0]
        crash = bool(CRASH_RE.fullmatch(first.strip()))
        # Backtrace.cpp emits a leading newline. Its empty E/C header and
        # following crash marker describe one crash with a multi-line span.
        header = events[-1] if events else None
        if header and not header["block"] and header["level"] in ("E", "C"):
            message = header["message"].strip()
            if (crash and not message) or CRASH_RE.fullmatch(message):
                header.update(
                    line_end=end, raw="\n".join(lines[header["line"] - 1:end]),
                    message=message or first.strip(), block=True, crash=True,
                )
                pending = []
                return
        events.append(
            {
                "line": start,
                "line_end": end,
                "time": last_time,
                "tz": last_tz,
                "date": file_date,
                "level": None,
                "thread": last_thread,
                "logger": None,
                "message": first[:240],
                "crash": crash,
                "raw": raw,
                "parsed": False,
                "block": True,
            }
        )
        pending = []

    for i, raw_line in enumerate(lines, 1):
        line = raw_line.rstrip("\n\r")
        m = LOG_RE.fullmatch(line)
        if m:
            flush_unmatched()
            hhmmss, tz, logger, level, thread, message = m.groups()
            last_time, last_tz, last_thread = hhmmss, tz, thread
            events.append(
                {
                    "line": i,
                    "line_end": i,
                    "time": hhmmss,
                    "tz": tz,
                    "date": file_date,
                    "level": level,
                    "thread": thread,
                    "logger": logger,
                    "message": message,
                    "raw": line,
                    "parsed": True,
                    "block": False,
                }
            )
            # Accept NUL padding only before a complete spdlog header.
            # The raw line and its physical line number are never rewritten.
            padding = line[:m.start(1)].count("\x00")
            if padding:
                events[-1]["leading_nuls"] = padding
        else:
            pending.append((i, line))
            if CRASH_END_RE.fullmatch(line.strip()):
                flush_unmatched()
    flush_unmatched()
    return events


def _foreign_ranges(events: list[dict]) -> set[int]:
    """Identify other products in legacy shared tka_logs by their startup."""
    other = False
    foreign = set()
    for i, ev in enumerate(events):
        msg = ev["message"].strip() if ev.get("parsed") else ""
        if msg.startswith(OTHER_STARTS):
            other = True
            # Titan writes keyboard and brand setup before its startup banner.
            j = i - 1
            while j >= 0 and events[j]["thread"] == ev["thread"] and events[j]["parsed"]:
                prefix = events[j]["message"].strip()
                if not prefix.startswith(("TKAKeyboard ", "BrandKnee ini ")):
                    break
                foreign.add(j)
                j -= 1
        if msg.startswith(START):
            other = False
        if other:
            foreign.add(i)
    return foreign


def inspect_content(text: str, events: list[dict]) -> dict:
    if not text.strip("\ufeff\x00 \r\n\t"):
        raise ValueError("文件为空或全部为零字节，无法分析")
    foreign = _foreign_ranges(events)
    startup = carme = False
    parsed = malformed = recovered = foreign_lines = 0
    for i, ev in enumerate(events):
        if i in foreign:
            foreign_lines += ev["line_end"] - ev["line"] + 1
            continue
        if not ev["parsed"]:
            if not ev.get("crash"):
                malformed += ev["line_end"] - ev["line"] + 1
            continue
        parsed += 1
        recovered += int(bool(ev.get("leading_nuls")))
        msg = ev["message"].strip()
        startup |= msg.startswith(START)
        carme |= msg.startswith(CARME_PREFIXES)
    if foreign and not startup:
        raise ValueError("识别到 Titan 或 Oberon 启动记录，未见 Carme 启动记录，请使用对应产品工具")
    warnings = []
    if not parsed:
        warnings.append("未识别到标准日志行，仅供原文查看")
    elif not carme:
        warnings.append("无法确认是 Carme 日志，仅供原文查看")
    elif not startup:
        warnings.append("缺少 Carme 启动行，按片段分析")
    if foreign_lines:
        warnings.append(f"混入其他产品日志 {foreign_lines} 行，原文保留，已排除业务分析")
    if parsed and malformed:
        warnings.append(f"{malformed} 行格式异常，仅保留原文")
    if "\x00" in text:
        warnings.append(f"含零字节，前导零后恢复 {recovered} 行，请复核文件完整性")
    return dict(product="carme" if carme else "unknown", analyzable=carme,
                partial=carme and not startup, warnings=warnings, foreign_lines=foreign_lines,
                unparsed_lines=malformed, recovered_lines=recovered)


def event_message(ev: dict) -> str:
    if ev.get("source") == "foreign" or (ev.get("block") and not ev.get("crash")):
        return ""
    return (ev.get("message") or "").strip()


def _plan_id(msg: str) -> str | None:
    match = PLAN_RE.fullmatch(msg)
    uid = (match[1] or match[2]) if match else ""
    return uid.lower() if UUID_RE.fullmatch(uid) else None


@dataclass
class _Session:
    sid: str
    load: int
    case: str | None = None
    loading: int | None = None


def annotate_context(events: list[dict]) -> None:
    """A UUID is a plan identifier, not proof that the load succeeded.

    Opening starts before UKAMainWindow writes its UUID. A new attempt, even
    for the same UUID, starts with no inherited measurements or input trace.
    """
    current = None
    for i, ev in enumerate(events):
        eid, line = ev["event_id"], ev["line"]
        if eid == "foreign":
            current = None
            ev.update(session_id=None, load_id=None, case_id=None)
            continue
        if current is None or eid == "startup":
            current = _Session(f"session-{line}", line)
        if eid in ("plan_loading", "back_to_plans", "back_to_login"):
            current.load, current.case = line, None
            current.loading = i if eid == "plan_loading" else None
        elif eid == "plan_load":
            current.case = _plan_id(event_message(ev))
            if current.loading is None:
                current.load = line
            else:
                for j in range(current.loading, i):
                    events[j]["case_id"] = current.case
                current.loading = None
        elif eid in ("operation_start", "plan_loaded"):
            current.loading = None
        ev.update(session_id=current.sid, load_id=current.load, case_id=current.case)
        if eid in ("exit", "crash"):
            current = None


def classify_events(events: list[dict], spec: Spec) -> list[dict]:
    from telemetry import annotate_trace

    spec.maybe_reload()
    foreign = _foreign_ranges(events)
    out = []
    for i, raw in enumerate(events):
        if i in foreign:
            cls = dict(source="foreign", event_id="foreign", category="foreign",
                       step="其他产品日志", notes="原文保留，不计入 Carme 业务分析",
                       mark="none", timeline="hide", track="")
        else:
            msg = event_message(raw)
            cls = spec.classify(msg, raw.get("raw") or "", raw.get("level"))
        cls.setdefault("value_mm", None)
        cls.setdefault("threshold", None)
        out.append(dict(raw, **cls))
    annotate_context(out)
    last = group = page = None
    started = False
    for ev in out:
        if last != ev["load_id"]:
            last = ev["load_id"]
            started, group, page = False, "", ""
        eid = ev["event_id"]
        if eid == "operation_start":
            started = True
        if eid == "kuka_disconnected" and not started and ev.get("level") not in ("E", "C"):
            ev.update(mark="key", timeline="show", notes="当前区间未见手术开始，保留断开记录")
        if ev.get("track") == "l1":
            page = ev["step"]
        if ev.get("track") in ("l1", "l2"):
            group = ev["step"]
        if ev.get("leading_nuls"):
            ev["notes"] = f"原行含 {ev['leading_nuls']} 个前导零字节。" + ev.get("notes", "")
        ev.update(group=group or ev["step"], page=page or "",
                  session=eid if eid in ("startup", "exit") else None)
    annotate_trace(out)
    return out


def over_limit_reached(ev):
    value, limit = ev.get("value_mm"), ev.get("threshold")
    if value is None or limit is None or ev.get("invalid_value"):
        return False
    return value > limit if ev.get("threshold_op") == ">" else value >= limit


def summarize(events: list[dict]) -> dict:
    total = len(events)
    key = anomaly = noise = unmatched = shown = parsed = 0
    anomaly_lines = over_limit = foreign = 0
    start = end = None
    for ev in events:
        if ev.get("parsed"):
            parsed += 1
        if ev.get("time"):
            if start is None:
                start = ev["time"]
            end = ev["time"]
        mark = ev.get("mark")
        src = ev.get("source")
        if mark == "key":
            key += 1
        if mark == "anomaly":
            anomaly += 1
            anomaly_lines += ev.get("line_end", ev["line"]) - ev["line"] + 1
        if src == "foreign":
            foreign += 1
        if over_limit_reached(ev):
            over_limit += 1
        if src == "noise" or ev.get("category") == "noise":
            noise += 1
        if src == "unmatched":
            unmatched += 1
        if ev.get("timeline") == "show":
            shown += 1
    return {
        "total": total,
        "parsed": parsed,
        "unmatched_blocks": total - parsed,
        "key": key,
        "anomaly": anomaly,
        "anomaly_lines": anomaly_lines,
        "over_limit": over_limit,
        "foreign": foreign,
        "noise": noise,
        "unmatched": unmatched,
        "shown": shown,
        "hidden_noise": noise,
        "start_time": start,
        "end_time": end,
    }


def filter_events(events: list[dict], show_noise: bool = False, show_all: bool = False) -> list[dict]:
    if show_all:
        return events
    out = []
    for ev in events:
        if ev.get("source") == "unmatched":
            continue
        if (ev.get("source") == "noise" or ev.get("category") == "noise") and not show_noise:
            if ev.get("mark") == "anomaly":
                out.append(ev)
            continue
        if ev.get("timeline") == "show" or ev.get("mark") in ("key", "anomaly"):
            out.append(ev)
        elif show_noise and (ev.get("source") == "noise" or ev.get("category") == "noise"):
            out.append(ev)
    return out


def to_public_event(ev: dict, idx: int) -> dict:
    return {
        "i": idx,
        "line": ev["line"],
        "line_end": ev.get("line_end") or ev["line"],
        "time": ev.get("time"),
        "tz": ev.get("tz"),
        "date": ev.get("date"),
        "level": ev.get("level"),
        "thread": ev.get("thread"),
        "message": ev.get("message") or "",
        "raw": ev.get("raw") or "",
        "step": ev.get("step") or "",
        "category": ev.get("category") or "other",
        "timeline": ev.get("timeline") or "hide",
        "mark": ev.get("mark") or "none",
        "source": ev.get("source") or "",
        "group": ev.get("group") or "",
        "page": ev.get("page") or "",
        "session": ev.get("session"),
        "value_mm": ev.get("value_mm"),
        "threshold": ev.get("threshold"),
        "block": bool(ev.get("block")),
        "hlevel": ev.get("hlevel"),
        "event_id": ev.get("event_id", ""),
        "track": ev.get("track", ""),
        "notes": ev.get("notes", ""),
        "case_id": ev.get("case_id"),
        "load_id": ev.get("load_id"),
        "session_id": ev.get("session_id"),
        "threshold_op": ev.get("threshold_op"),
        "point": ev.get("point"),
        "count": ev.get("count"),
        "matrix": ev.get("matrix"),
        "trace": ev.get("trace"),
        "force_line": ev.get("force_line"),
        "parsed": ev.get("parsed", False),
        "invalid_value": bool(ev.get("invalid_value")),
        "leading_nuls": ev.get("leading_nuls", 0),
    }


def parse_and_classify(
    path: Path, spec: Spec, original_name: str | None = None, source_mtime: float | None = None
) -> tuple[list[dict], dict]:
    from nle import enrich_events

    file_date, date_source = resolve_file_date(path, original_name, source_mtime)
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    raw_events = parse_log_lines(lines, file_date)
    quality = inspect_content(text, raw_events)
    events = classify_events(raw_events, spec) if quality["analyzable"] else []
    if events:
        enrich_events(events)
    meta = summarize(events)
    meta.update(file_quality=quality, line_count=len(lines), date=file_date,
                date_source=date_source, size=path.stat().st_size)
    return events, meta
