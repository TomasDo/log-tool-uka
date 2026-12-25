"""Synthetic Carme logger records, including incomplete files and repeated loads."""
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import nle
import parser
from spec import Spec

BOOT = "startup carme application......"
LOAD = "start loading plan"
PLAN = "loading plan id {ABCDEF01-1234-1234-1234-000000000001}"
SECOND = PLAN.replace("0001}", "0002}")
OK = "loading plan sucess and switch to home page"
BEGIN = "click start operation btn"
END = "end navigation"
BACK = "switch from home page to manage page"
V0 = "femur verify point 0 error 0.51"
V1 = "femur verify point 1 error 0.71"
CLEAR = "femur fine points cleared, register result reverted to coarse"
BEFORE = "collect cut before knee varus -1.3 flexion 2.1"
AFTER = "collect cut after knee varus 0.8 flexion 0.9"
GAP = "start collect cut before knee gap"
STOP = "stop collect cut before knee gap"
NAV = "cutter navigation page take over"
SPEC = Spec()


def line(message, level="I"):
    return f"[10:11:00.023 +08:00] [Daily_logger] [---{level}---] [thread 22] {message}"


def view(*messages, **kwargs):
    raw = [line(m) for m in messages]
    events = parser.classify_events(parser.parse_log_lines(raw, None), SPEC)
    data = nle.build_nle(events, raw, **kwargs)
    json.dumps(data, allow_nan=False)
    return data


def steps(card):
    return {s["id"]: s for s in card["steps"]}


class TimelineTests(unittest.TestCase):
    def test_startups_versions_and_repeated_plan_openings(self):
        d = view(BOOT, "Carme software version: v1.2", LOAD, PLAN, "loading plan side left",
                 "loading plan inout side out", OK, "select polish mode", BEGIN, BEFORE, BACK,
                 LOAD, PLAN, "loading plan side right", "loading plan inout side in",
                 "select pure guider mode", BEGIN, AFTER, "Carme application exit",
                 BOOT, "Carme software version: V2", LOAD, PLAN, "select polish mode",
                 LOAD, SECOND, OK)
        s, other = d["summaries"]
        self.assertEqual([m.get("version") for m in d["tracks"]["markers"]], ["v1.2", None, "V2"])
        self.assertEqual([x["start"] for x in d["tracks"]["sessions"] if x["uuid"]], [3, 12, 22, 25])
        self.assertEqual(s["n"], 2)
        self.assertEqual(s["loads"], 3)
        self.assertEqual([x["load_id"] for x in s["openings"]], [3, 12, 22])
        self.assertEqual(s["start"], 12)
        self.assertIn("右 · 内侧 · 导板模式", s["label"])
        self.assertTrue(s["started"])
        first, second, idle = s["openings"]
        self.assertFalse(any("openings" in row for row in s["openings"]))
        self.assertIn("左 · 外侧 · 打磨模式", first["label"])
        self.assertTrue(steps(first)["force_before"]["ok"])
        self.assertFalse(steps(second)["force_before"]["ok"])
        self.assertNotIn("previous_line", d["lines"][17]["force_line"])
        self.assertIn("仅见加载尝试", idle["idle_detail"])
        self.assertTrue(other["loaded"])
        self.assertFalse(other["started"])
        self.assertEqual(other["steps"], [])
        self.assertNotIn("openings", other)
        self.assertNotEqual(s["color"], other["color"])

    def test_foreign_and_unknown_are_never_plan_evidence(self):
        d = view(BOOT, PLAN, BEGIN, BEFORE, "Titan Application Startup",
                 "femur register error 8", BOOT, "loading plan id NA", AFTER)
        self.assertEqual(len(d["summaries"]), 1)
        self.assertEqual(d["summaries"][0]["end"], 4)
        self.assertEqual(d["lines"][5]["event_id"], "foreign")
        self.assertEqual(d["ticks"]["deviation"], [])
        self.assertNotIn("previous_line", d["lines"][-1]["force_line"])
        for name in ("sessions", "cases", "l1", "l2", "l3", "device"):
            self.assertFalse(any(s["start"] <= 5 <= s["end"] for s in d["tracks"][name]))

    def test_task_before_takeover_and_error_at_threshold(self):
        d = view(PLAN, BEGIN, "prepare tibia register step", "prepare page take over",
                 "tibia register error 1", "femur register error .9", "prepare tibia verify step",
                 "tibia verify point 0 error 1.02", "switch button cut before",
                 "gap measure page take over", "switch gap whole page in gapmeasure page", GAP)
        reg, verify, whole = d["tracks"]["l2"]
        self.assertEqual((reg["start"], reg["end"]), (3, 6))
        self.assertEqual([row["line"] for row in reg["errors"]], [5])
        self.assertEqual(verify["end"], 8)
        self.assertEqual(whole["label"], "全程")
        self.assertEqual(verify["error_max"], 1.02)
        self.assertEqual(d["ticks"]["deviation"], [5, 8])
        self.assertEqual(d["lines"][4]["threshold_op"], ">=")
        self.assertEqual(d["lines"][7]["point"], 0)
        self.assertEqual(steps(d["summaries"][0])["tibia_register"]["status"], "warning")

    def test_verify_expected_indices_and_invalid_tail(self):
        base = (PLAN, "femur verify points num 2", BEGIN, "femur register error .1",
                "prepare femur verify step", V0, V1)
        def check(*tail):
            return steps(view(*base, *tail)["summaries"][0])["femur_verify"]
        self.assertTrue(check()["ok"])
        self.assertEqual(check(V0)["points"], [0])
        self.assertEqual(check(V0)["status"], "partial")
        self.assertFalse(check(V0, "femur verify point 2 error .1")["ok"])
        self.assertEqual(check("femur verify point 1 error nan")["status"], "invalid")
        self.assertTrue(check("femur verify point 1 error nan", V0, V1)["ok"])
        self.assertEqual(check("femur register error .2")["points"], [])
        self.assertFalse(steps(view(PLAN, BEGIN, V0, V1)["summaries"][0])["femur_verify"]["ok"])

    def test_clear_edit_and_other_bone(self):
        d = view(PLAN, BEGIN, "prepare femur register step", "femur register error .72",
                 V0, "tibia register error .3", CLEAR, "modify tibia coarse point, index: 3, to(1, 2, 3)")
        card = steps(d["summaries"][0])
        self.assertEqual(card["femur_register"]["status"], "cleared")
        self.assertEqual(card["femur_verify"]["points"], [])
        self.assertEqual(card["tibia_register"]["status"], "edited")
        self.assertIn("回退", d["tracks"]["l2"][0]["result_state"])
        self.assertEqual(d["lines"][3]["value_mm"], .72)

    def test_force_and_gap_are_separate_and_preserve_signs(self):
        d = view(PLAN, BEGIN, BEFORE, AFTER, GAP, STOP, "switch button cut after",
                 "femur and tibia model clear cut before track points",
                 "force-line report: wrote picture3", "start collect cut after knee gap", NAV)
        f = d["lines"][3]["force_line"]
        self.assertEqual((f["previous_line"], f["delta_varus"], f["delta_flexion"]), (3, 2.1, -1.2))
        self.assertEqual(d["tracks"]["l3"][1]["force_line"], f)
        card = steps(d["summaries"][0])
        self.assertTrue(card["gap_before"]["ok"])
        self.assertEqual(card["gap_after"]["status"], "started")
        self.assertIn("行 3", card["force_after"]["detail"])
        self.assertTrue(card["force_report_before"]["ok"])
        self.assertFalse(d["ticks"]["deviation"])
        for messages in [(BEFORE, BEFORE + "x"), (BEFORE, LOAD, PLAN), (BEFORE, BOOT, PLAN), ()]:
            force = view(*messages, AFTER)["lines"][-1]["force_line"]
            self.assertNotIn("previous_line", force)

    def test_gap_partial_and_interrupted(self):
        for messages in [(STOP,), (GAP, STOP, GAP), (GAP, "switch button cut after", STOP),
                         (GAP, NAV, STOP), (GAP, STOP, STOP)]:
            card = view(PLAN, BEGIN, *messages)["summaries"][0]
            self.assertFalse(steps(card)["gap_before"]["ok"])

    def test_navigation_shared_mode_plane_and_matrix(self):
        matrix = "tray2tibia_cutted: 1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1."
        d = view(PLAN, BEGIN, "select pure guider mode", "switch tibia step", "switch polish step",
                 "switch polish tibia vertical plane step", NAV, "switch check step",
                 "switch check tibia horizontal step", matrix, "switch femur drill step",
                 "switch polish step", "switch femur drill anterior", END)
        t = d["tracks"]
        self.assertEqual(t["l2"][1]["label"], "胫骨 · 导板步骤")
        self.assertEqual(t["l2"][-1]["label"], "股骨钻孔")
        self.assertEqual(t["l3"][0]["end"], 7)
        self.assertEqual(t["l1"][-1]["event_id"], "navigation_end")
        self.assertEqual(len(d["lines"][9]["matrix"]), 16)
        card = steps(d["summaries"][0])
        self.assertTrue(card["tibia_cut_matrix"]["ok"])
        plane, = card["plane_switch"]["planes"]
        self.assertFalse(plane["ok"])
        self.assertEqual(plane["line"], 9)
        self.assertTrue(card["navigation"]["ok"])
        same = view(PLAN, "select polish mode", "switch tibia step", "switch polish step")
        self.assertIn("打磨", same["tracks"]["l2"][-1]["label"])
        unknown = view(PLAN, "switch polish step")
        self.assertEqual(unknown["tracks"]["l2"][0]["label"], "作业步骤")

    def test_window_retains_global_summary_and_trace(self):
        ev = "[UKA fusion] session=4 event=alignment calculation begin phase=Align"
        with patch.object(nle, "ALL_LINES_LIMIT", 2):
            d = view(BOOT, PLAN, BEGIN, "femur register error 1.2", BEFORE, ev, AFTER,
                     center=999, window=2)
        self.assertEqual(d["ticks"]["deviation"], [4])
        self.assertEqual(steps(d["summaries"][0])["femur_register"]["line"], 4)
        self.assertTrue(d["lines_windowed"])
        self.assertEqual([row["n"] for row in d["lines"]], [6, 7])
        self.assertEqual(d["lines"][0]["trace"]["phase"], "Align")
        self.assertEqual(d["tracks"]["device"][-1]["start"], 6)
        self.assertEqual(d["lines"][1]["force_line"]["previous_line"], 5)

    def test_crash_rows_and_unparsed_text(self):
        raw = ["", line(BOOT), line("", "E"), "=== CRASH DETECTED ===", "frame", "=== END OF BACKTRACE ===", ""]
        events = parser.classify_events(parser.parse_log_lines(raw, None), SPEC)
        d = nle.build_nle(events, raw)
        self.assertEqual([row["raw"] for row in d["lines"]], raw)
        self.assertEqual(d["ticks"]["anomaly"], [3])
        self.assertEqual(d["lines"][4]["event_line"], 3)
        self.assertEqual(d["lines"][4]["lv"], "E")
        self.assertTrue(d["lines"][4]["block"])
        self.assertEqual(nle.build_nle([], ["unknown"])["summaries"], [])
        self.assertEqual(nle.build_nle([], [])["lines"], [])


if __name__ == "__main__":
    unittest.main()
