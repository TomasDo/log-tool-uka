"""Parse docs/carme-log-spec.md markdown tables into match rules.

Only tables with a 日志匹配 / match column define classification rules.
Section keywords: 步骤映射, 关键信息, 异常, 噪声.
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPEC = ROOT / "docs" / "carme-log-spec.md"

HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")

MODE_ALIASES = {
    "exact": "exact",
    "contains": "contains",
    "contain": "contains",
    "substring": "contains",
    "子串": "contains",
    "包含": "contains",
    "prefix": "prefix",
    "前缀": "prefix",
    "startswith": "prefix",
    "regex": "regex",
    "regexp": "regex",
    "re": "regex",
    "正则": "regex",
}

TIMELINE_ALIASES = {
    "show": "show",
    "显示": "show",
    "hide": "hide",
    "隐藏": "hide",
}

MARK_ALIASES = {
    "none": "none",
    "普通": "none",
    "key": "key",
    "重点": "key",
    "重点标注": "key",
    "anomaly": "anomaly",
    "异常": "anomaly",
    "异常标注": "anomaly",
    "pin": "pin",
    "flag": "pin",
    "标记": "pin",
    "旗标": "pin",
    "特殊": "pin",
}

CATEGORY_ALIASES = {
    "lifecycle": "lifecycle",
    "生命周期": "lifecycle",
    "page": "page",
    "页面": "page",
    "step": "step",
    "手术步骤": "step",
    "步骤": "step",
    "key": "key",
    "关键": "key",
    "关键信息": "key",
    "robot": "robot",
    "机器人": "robot",
    "noise": "noise",
    "噪声": "noise",
    "other": "other",
    "其他": "other",
}


FLOAT_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


THRESHOLD_RE = re.compile(rf"(>=|>)?\s*({FLOAT_RE.pattern})(?:\s*mm)?", re.I)
ERROR_RE = re.compile(
    rf"(?:femur|tibia) (?:register|verify point (?P<point>\d{{1,9}})) "
    rf"error\s+(?P<value>{FLOAT_RE.pattern})(?:\s*mm)?", re.I)
FORCE_RE = re.compile(
    rf"collect cut (?:before|after) knee varus ({FLOAT_RE.pattern}) flexion ({FLOAT_RE.pattern})")
COUNT_RE = re.compile(r"(?:femur|tibia) (?:register|verify) points num (\d{1,9})")


def parse_threshold_cell(value: str) -> float | None:
    """Read the nonnegative bound in a threshold such as >=1 or >1mm."""
    bound = THRESHOLD_RE.fullmatch((value or "").strip())
    if not bound:
        return None
    number = float(bound[2])
    return number if math.isfinite(number) and number >= 0 else None


def _finite(token: str) -> float | None:
    if not FLOAT_RE.fullmatch(token):
        return None
    value = float(token)
    return value if math.isfinite(value) else None


def _invalid(out: dict, notes: str) -> dict:
    out.update(invalid_value=True, mark="anomaly", timeline="show", notes=notes)
    return out


def _measurements(out: dict, rule: dict, msg: str) -> dict:
    """Only read values at the positions actually written by the application."""
    event_id = out["event_id"]
    if event_id in ("verify_femur", "verify_tibia", "femur_error", "tibia_error"):
        bound, op = rule["threshold"], rule["threshold_op"]
        out.update(threshold=bound, threshold_op=op)
        match = ERROR_RE.fullmatch(msg)
        value = _finite(match["value"]) if match else None
        if value is None or value < 0:
            return _invalid(out, "缺少有效的非负误差值，不能用作配准或验证结果。")
        out["value_mm"] = value
        if match["point"] is not None:
            out["point"] = int(match["point"])
        if bound is not None and (value >= bound if op == ">=" else value > bound):
            out.update(mark="anomaly", timeline="show")
    elif event_id in ("force_before", "force_after"):
        match = FORCE_RE.fullmatch(msg)
        if not match or any(_finite(t) is None for t in match.groups()):
            return _invalid(out, "力线记录缺少有效的内翻角或屈曲角。")
        out.update(varus=float(match[1]), flexion=float(match[2]))
    elif event_id in ("femur_register_count", "femur_verify_count",
                      "tibia_register_count", "tibia_verify_count"):
        match = COUNT_RE.fullmatch(msg)
        if not match:
            return _invalid(out, "计划点数缺失或格式错误。")
        out["count"] = int(match[1])
    elif event_id in ("femur_register_matrix", "tibia_register_matrix",
                      "femur_cut_matrix", "tibia_cut_matrix"):
        cells = msg.partition(":")[2].removesuffix(".").split(",")
        if len(cells) != 16:
            return _invalid(out, "矩阵应有 16 项，请核对原文。")
        values = [_finite(cell.strip()) for cell in cells]
        if None in values:
            return _invalid(out, "矩阵中存在缺失或非有限值。")
        out["matrix"] = values
    return out


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _is_separator(cells: list[str]) -> bool:
    if not cells:
        return False
    return all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) or c == "" for c in cells)


def _col_field(header: str) -> str | None:
    h = header.strip()
    n = re.sub(r"\s+", "", h).lower()
    if n in ("事件id", "event_id"):
        return "event_id"
    if n in ("轨道", "track"):
        return "track"
    if "日志匹配" in h or n in ("match", "pattern", "匹配"):
        return "match"
    if "匹配方式" in h or n in ("mode", "方式"):
        return "mode"
    if "软件步骤" in h or n in ("step",):
        return "step"
    if "类别" in h or "分类" in h or n == "category":
        return "category"
    if "时间轴" in h or n == "timeline":
        return "timeline"
    if "标注" in h or n == "mark":
        return "mark"
    if "阈值" in h or n in ("threshold", "thresh"):
        return "threshold"
    if "说明" in h or n in ("notes", "note", "备注"):
        return "notes"
    if "级别" in h or n == "level":
        return "level"
    if "步骤" in h and "源码" not in h and "顺序" not in h:
        return "step"
    return None


def _norm(value: str, aliases: dict[str, str], default: str) -> str:
    v = (value or "").strip().lower()
    if not v:
        return default
    if v in aliases:
        return aliases[v]
    for k, mapped in aliases.items():
        if k in v or v in k:
            return mapped
    return default


def _section_of(heading: str) -> str | None:
    h = heading.strip()
    hl = h.lower()
    if any(k in h for k in ("软件页面与步骤", "业务顺序")):
        return "skip"
    if "噪声" in h or "noise" in hl:
        return "noise"
    if "异常" in h or "anomal" in hl:
        return "anomaly"
    if "关键信息" in h or "重点标注" in h:
        return "key"
    if "步骤映射" in h or "step mapping" in hl:
        return "mapping"
    return None


def parse_table(table_lines: list[str]) -> list[dict] | None:
    rows = [_cells(ln) for ln in table_lines if ln.strip()]
    if len(rows) < 2:
        return None
    headers = rows[0]
    fields = [_col_field(h) for h in headers]
    if "match" not in fields:
        return None
    start = 1
    if _is_separator(rows[1]):
        start = 2
    rules = []
    for row in rows[start:]:
        if _is_separator(row):
            continue
        rec: dict[str, str] = {}
        for i, field in enumerate(fields):
            if field is None:
                continue
            rec[field] = row[i] if i < len(row) else ""
        pattern = (rec.get("match") or "").strip()
        if not pattern or set(pattern) <= set("-: "):
            continue
        mode = _norm(rec.get("mode", ""), MODE_ALIASES, "contains")
        cell = rec.get("threshold", "")
        threshold = parse_threshold_cell(cell)
        if threshold is None and cell not in ("", "-", "—", "–"):
            raise ValueError(f"阈值格式错误 {cell!r}，请检查 {pattern!r}")
        rule = {
            "match": pattern,
            "event_id": rec.get("event_id", ""),
            "track": rec.get("track", ""),
            "mode": mode,
            "step": (rec.get("step") or "").strip(),
            "category": _norm(rec.get("category", ""), CATEGORY_ALIASES, "other"),
            "timeline": _norm(rec.get("timeline", ""), TIMELINE_ALIASES, "show"),
            "mark": _norm(rec.get("mark", ""), MARK_ALIASES, "none"),
            "notes": (rec.get("notes") or "").strip(),
            "level": (rec.get("level") or "").strip().upper(),
            "threshold": threshold,
            "threshold_op": ">=" if cell.startswith(">=") else ">",
            "regex": None,
        }
        if mode == "regex":
            try:
                rule["regex"] = re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"正则表达式错误 {pattern!r}，{exc}") from exc
        rules.append(rule)
    return rules


def parse_spec_text(text: str) -> dict:
    lines = text.splitlines()
    section = None
    buckets = {"mapping": [], "key": [], "anomaly": [], "noise": []}
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        mh = HEADING_RE.match(line)
        if mh:
            tagged = _section_of(mh.group(1))
            if tagged is not None:
                section = tagged
            i += 1
            continue
        if line.strip().startswith("|"):
            table = []
            while i < n and lines[i].strip().startswith("|"):
                table.append(lines[i])
                i += 1
            if section in buckets:
                parsed = parse_table(table)
                if parsed:
                    buckets[section].extend(parsed)
            continue
        i += 1
    return buckets


def rule_matches(rule: dict, text: str, level: str | None = None) -> bool:
    if not text:
        return False
    want_level = rule.get("level") or ""
    if want_level:
        allowed = {c for c in want_level.upper() if c in "TDIWEC"}
        if allowed and (level or "") not in allowed:
            return False
    mode = rule.get("mode") or "contains"
    pat = rule["match"]
    if mode == "exact":
        return text == pat
    if mode == "prefix":
        return text.startswith(pat)
    if mode == "regex":
        rx = rule.get("regex")
        if rx is None:
            return False
        return rx.search(text) is not None
    return pat in text


class Spec:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else DEFAULT_SPEC
        self.mtime: float | None = None
        self.mapping: list[dict] = []
        self.key: list[dict] = []
        self.anomaly: list[dict] = []
        self.noise: list[dict] = []
        self.error: str | None = None
        self.loaded_at: float | None = None
        self._by_initial: dict[str, list[tuple[str, dict]]] = {}
        self.reload(force=True)

    def reload(self, force: bool = False) -> bool:
        """Keep the last usable table if an in-progress edit cannot be read."""
        try:
            mtime = self.path.stat().st_mtime
            if not force and self.error is None and mtime == self.mtime:
                return False
            text = self.path.read_text(encoding="utf-8")
            buckets = parse_spec_text(text)
            if not any(buckets.values()):
                raise ValueError("未找到日志匹配规则")
            self.mapping = buckets["mapping"]
            self.key = buckets["key"]
            self.anomaly = buckets["anomaly"]
            self.noise = buckets["noise"]
            # Keep table priority while skipping impossible prefixes on large files.
            rules = [(name, r) for name in ("anomaly", "noise", "mapping", "key")
                     for r in buckets[name]]
            initials = {r["match"][0] for _, r in rules if r["mode"] in ("exact", "prefix")}
            self._by_initial = {
                char: [(name, r) for name, r in rules
                       if r["mode"] not in ("exact", "prefix") or r["match"][0] == char]
                for char in initials | {""}
            }
            self.mtime = mtime
            self.loaded_at = time.time()
            self.error = None
            return True
        except (OSError, ValueError) as exc:
            self.error = str(exc)
            return False

    def maybe_reload(self) -> bool:
        return self.reload(force=False)

    def counts(self) -> dict:
        return {
            "mapping": len(self.mapping),
            "key": len(self.key),
            "anomaly": len(self.anomaly),
            "noise": len(self.noise),
            "path": str(self.path),
            "error": self.error,
        }

    def classify(self, message: str, raw: str, level: str | None) -> dict:
        """Match the message body, never incidental strings inside a stack dump."""
        msg = (message or "").strip()
        if "\n" in msg:
            msg = msg.split("\n", 1)[0].rstrip()
        index = self._by_initial
        for source, rule in index.get(msg[:1], index.get("", ())):
            if rule_matches(rule, msg, level):
                out = _measurements(_from_rule(rule, source), rule, msg)
                break
        else:
            out = dict(step="", category="other", timeline="hide", mark="none",
                       source="unmatched", rule="", event_id="", track="", notes="")

        # Never let a previous hide/noise decision erase a warning or an error.
        if level in ("E", "C", "W"):
            if out["source"] in ("unmatched", "noise"):
                label = ("警告" if level == "W" else "错误") if msg else (
                    "空警告行" if level == "W" else "空错误行"
                )
                out.update(step=label, category="other", source="level", rule=f"level:{level}",
                           event_id="warning" if level == "W" else "error", track="device")
            out["timeline"] = "show"
            if level in ("E", "C"):
                out["mark"] = "anomaly"
            elif out["mark"] == "none":
                out["mark"] = "key"
        return out


def _from_rule(rule: dict, source: str) -> dict:
    return {
        "step": rule.get("step") or "",
        "category": rule.get("category") or "other",
        "timeline": rule.get("timeline") or "show",
        "mark": rule.get("mark") or "none",
        "source": source,
        "rule": rule.get("match") or "",
        "notes": rule.get("notes") or "",
        "event_id": rule.get("event_id") or "",
        "track": rule.get("track") or "",
    }
