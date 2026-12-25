"""Synthetic examples following Carme's bulk registration log format."""

import json
import unittest

from app.consistency import MAX_POINTS, build_consistency


A = "aaaaaaaa-0000-0000-0000-000000000001"
B = "bbbbbbbb-0000-0000-0000-000000000002"
ERROR = "femur register error 0.42"
CLEAR = "femur fine points cleared, register result reverted to coarse"
EDIT = "modify femur coarse point, index: 3, to(7.5, -8, 0)"
MARKER = "probe2femurmarker point 1: 1, 2, 3"
PROBE = "probe2ndi femur point 1: 11, 22, 33"
POSE = "femurmarker2ndi NDIDATA 1: 1, 0, 0, 0, 10, 20, 30"


def records(*messages):
    result = []
    for i, item in enumerate(messages, 1):
        message, metadata = item if isinstance(item, tuple) else (item, {})
        ev = dict(message=message, event_id="", case_id=A, session_id="session-1",
                  load_id=2, time=f"10:00:01.{i:03}", parsed=True, thread="51", line=i)
        ev.update(metadata)
        result.append(ev)
    return result


def review(*messages):
    result = build_consistency(records(*messages))
    json.dumps(result, allow_nan=False)
    return result


class CollectionTest(unittest.TestCase):
    def test_plan_numbers_are_never_samples(self):
        g, = review("femur register points num 30", "femur verify points num 3",
                    ("click start operation btn", dict(event_id="operation_start")),
                    EDIT, ERROR, CLEAR)
        self.assertEqual(g["plan"]["register"], {"count": 30, "line": 1})
        self.assertEqual(g["plan"]["verify"]["count"], 3)
        self.assertEqual(g["rounds"][0]["error"]["mm"], .42)
        self.assertEqual(g["changes"][0]["xyz"], [7.5, -8, 0])
        self.assertEqual(g["total"], 0)
        self.assertEqual(g["pairs"], [])
        self.assertEqual(g["changes"][-1]["kind"], "clear")

    def test_bulk_numbered_tables_and_repeated_coordinates(self):
        g, = review(ERROR, MARKER, "probe2femurmarker point 2: 1.0, 2.0, 3.0",
                    PROBE, "probe2ndi femur point 2: 8, 21, 33",
                    POSE, "femurmarker2ndi NDIDATA 2: 0.71, 0, 0, 0.71, 10, 20, 30")
        r, = g["rounds"]
        self.assertEqual(r["table_counts"], [2, 2, 2])
        self.assertEqual(r["paired"], 2)
        p, q = r["points"]
        self.assertEqual((p["line"], p["probe_line"], p["marker_line"]), (2, 4, 6))
        self.assertEqual(p["time"], "10:00:01.002")
        self.assertEqual(q["same_as"], 1)
        self.assertAlmostEqual(q["closure_mm"], 0)
        self.assertEqual(p["closure_mm"], 0)

    def test_missing_table_row_does_not_shift_later_numbers(self):
        g, = review(ERROR, MARKER, "probe2femurmarker point 2: 1, 2, 3",
                    "probe2ndi femur point 2: 11, 22, 33",
                    "femurmarker2ndi NDIDATA 2: 1, 0, 0, 0, 10, 20, 30")
        p, q = g["rounds"][0]["points"]
        self.assertIsNone(p["closure_mm"])
        self.assertEqual(q["closure_mm"], 0)
        self.assertEqual(g["paired"], 1)
        self.assertEqual(review(PROBE, POSE)[0]["total"], 0)

    def test_invalid_and_duplicate_values_never_supply_missing_data(self):
        g, = review("femur register error nan", MARKER, PROBE, PROBE, POSE,
                    "probe2femurmarker point 1: 0, 0, -1e9999",
                    "probe2femurmarker point 2: 2, 1, nan")
        self.assertIsNone(g["rounds"][0]["error"]["mm"])
        self.assertEqual(g["total"], 1)
        self.assertEqual(g["paired"], 0)
        self.assertTrue(all(r["issues"] for r in g["rounds"]))
        self.assertFalse(review(MARKER, PROBE, "femurmarker2ndi NDIDATA 1: 0,0,0,0,10,20,30")[0]["paired"])

    def test_interleaved_thread_but_no_cross_thread_association(self):
        g, = review(MARKER, ("heartbeat", dict(thread="2")), PROBE, POSE)
        self.assertEqual(g["paired"], 1)
        for middle in [("other", dict(thread="51")), ("other", dict(parsed=False)), CLEAR, EDIT]:
            g, = review(MARKER, middle, PROBE, POSE)
            self.assertEqual(g["paired"], 0)
        g, = review(MARKER, (PROBE, dict(thread="2")), POSE)
        self.assertEqual(g["paired"], 0)

    def test_same_bone_bidirectional_nearest_not_by_ordinal(self):
        g, = review(ERROR, MARKER, "probe2femurmarker point 2: 7, 2, 3",
                    CLEAR, ERROR, "probe2femurmarker point 1: 7, 2, 3",
                    "probe2femurmarker point 2: 1, 2, 4")
        pair, = g["pairs"]
        self.assertEqual(pair["ab"], [{"index": 1, "mm": 1}, {"index": 0, "mm": 0}])
        self.assertAlmostEqual(pair["median"], .5)
        self.assertAlmostEqual(pair["maximum"], 1)

    def test_separate_bones_loads_and_operations(self):
        a, b = review(MARKER, MARKER.replace("femur", "tibia"))
        self.assertEqual([a["bone"], b["bone"]], ["femur", "tibia"])
        for metadata in (dict(case_id=B), dict(load_id=9), dict(session_id="next")):
            a, b = review(MARKER, (MARKER, metadata))
            self.assertEqual([a["pairs"], b["pairs"]], [[], []])
        a, b = review(MARKER, ("again", dict(event_id="operation_start")), MARKER)
        self.assertEqual(a["total"], b["total"])
        g, = review((MARKER, dict(case_id=None)), (MARKER, dict(case_id=None)))
        self.assertEqual(g["total"], 2)
        self.assertFalse(g["pairs"])
        self.assertEqual(review((MARKER, dict(source="foreign"))), [])

    def test_verification_ct_index_is_one_more_than_error_index(self):
        err = "tibia verify point 0 error 0.31"
        ct = "probe2tibiamarker check point 1: 7, 8, 9"
        g, = review(err, ct, err, ct.replace("point 1", "point 3"), err, "other", ct)
        self.assertEqual(len(g["checks"]), 5)
        self.assertEqual(g["checks"][0]["ct"]["xyz"], [7, 8, 9])
        self.assertIsNone(g["checks"][1]["ct"])
        self.assertIsNone(g["checks"][2]["mm"])
        self.assertFalse(g["rounds"])
        self.assertEqual(g["total"], 0)

    def test_large_snapshot_preserves_totals_without_quadratic_work(self):
        g, = review(*(f"probe2femurmarker point {i}: 0,0,{i}" for i in range(1, MAX_POINTS + 2)),
                    ERROR, MARKER)
        self.assertEqual(g["total"], MAX_POINTS + 2)
        self.assertTrue(g["limited"])
        self.assertFalse(g["pairs"])
