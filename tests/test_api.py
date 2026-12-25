"""Synthetic daily logs. Always run with a temporary store."""
from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

A = "12345678-1111-2222-3333-000000000001"
B = "12345678-1111-2222-3333-000000000002"
START = "startup carme application......"
OPEN = "start loading plan"
LOAD = "loading plan id "
BEGIN = "click start operation btn"


def line(message, thread=43, time="10:45:32", level="I"):
    return f"[{time} +08:00] [Daily_logger] [---{level}---] [thread {thread}] {message}"


def daily(*messages):
    return ("\n".join(line(m) for m in (START, *messages)) + "\n").encode()


class Response:
    command = "GET"
    path = "/api/logs/test/timeline?q=sensitive-keyword"

    def _json(self, code, data):
        self.status = code
        self.payload = json.loads(json.dumps(data, allow_nan=False))


class CarmeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, LOG_TOOL_DATA_DIR=td):
            from app import main
            import nle
            cls.main = main
            cls.nle = nle

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.store = self.main.Store(Path(td.name))
        store = patch.object(self.main, "STORE", self.store)
        store.start()
        self.addCleanup(store.stop)
        self.addCleanup(self.main._metadata.cache_clear)
        self.res = Response()

    def upload(self, data, name="file.txt", mtime=None):
        return self.main.Handler._import_one(self.res, name, data, source_mtime=mtime)

    def show(self, rec, **params):
        qs = {k:[str(v)] for k,v in {"show_all":1, **params}.items()}
        self.main.Handler._timeline(self.res, rec, qs)
        self.assertEqual(self.res.status, 200)
        return self.res.payload

    def test_extension_and_directory_are_not_product_identifiers(self):
        for msg in ("Titan Application Startup", "Oberon Application Startup", "TKAKeyboard set keyboard invalid"):
            if "Startup" in msg:
                with self.assertRaises(ValueError):
                    self.upload(line(msg).encode())
            else:
                self.assertFalse(self.upload(line(msg).encode())["file_quality"]["analyzable"])
        rec = self.upload(daily(LOAD + A), "tka_log_file_2026-08-20.txt")
        self.assertTrue(rec["file_quality"]["analyzable"])
        self.assertEqual(rec["date"], "2026-08-20")
        self.assertEqual(self.show(rec)["summaries"][0]["uuid"], A)

    def test_intervening_titan_session_in_legacy_log(self):
        msgs = [START, LOAD + A, BEGIN, "TKAKeyboard set keyboard invalid",
                "BrandKnee ini is already exist", "Titan Application Startup",
                "robot stop teach", "femur register error 6", "Titan vesrion V3",
                "temp pdf dir: folder", "from login page switch to plan manage page",
                START, LOAD + B]
        raw = [line(m, thread=8 if 3 <= i < 11 else 5) for i,m in enumerate(msgs)]
        rec = self.upload("\n".join(raw).encode())
        result = self.show(rec, q="Titan vesrion")
        self.assertEqual([r["raw"] for r in result["lines"]], raw)
        self.assertEqual(result["file_quality"]["foreign_lines"], 8)
        self.assertEqual(result["counts"]["foreign"], 8)
        self.assertEqual(result["counts"]["anomaly"], 0)
        self.assertTrue(all(not e["case_id"] for e in result["events"][3:11]))
        self.assertEqual([s["started"] for s in result["summaries"]], [True, False])
        self.assertEqual(result["search"]["line"], 9)
        self.assertFalse(self.show(rec, scope="event", q="femur_error")["search"]["total"])

    def test_shared_messages_and_bad_headers_are_raw_only(self):
        for text in ("startup carme application......", line("start load plan uuid: " + A),
                     line("femur register error 3"), line("robot stop teach")):
            rec = self.upload(text.encode())
            result = self.show(rec, q=text[:5])
            self.assertEqual(result["search"]["total"], 1)
            self.assertFalse(result["file_quality"]["analyzable"])
            self.assertEqual(result["events"], [])
            self.assertEqual(result["summaries"], [])
            self.assertEqual(result["collection_check"], [])
        for b in (b"", b"\x00\x00", b" \n\r"):
            with self.assertRaises(ValueError):
                self.upload(b)

    def test_millisecond_fragment_and_missing_headers(self):
        body = "\ufeff" + line("Carme software version: V2.3", time="10:10:01.014")
        result = self.show(self.upload((body + "\r\ninvalid").encode(), mtime=0))
        self.assertEqual(result["date"], "1970-01-01")
        self.assertEqual(result["events"][0]["time"], "10:10:01.014")
        self.assertTrue(result["file_quality"]["partial"])
        self.assertEqual(result["file_quality"]["unparsed_lines"], 1)
        self.assertEqual(result["lines"][0]["raw"], body)

    def test_plan_search_loads_and_disconnection_classification(self):
        rec = self.upload(daily(OPEN, LOAD + "{" + A.upper() + "}", BEGIN, "kuka app is disconnected",
                                OPEN, LOAD + B, "kuka app is disconnected", "switch from home page to manage page",
                                LOAD + "bad", BEGIN))
        result = self.show(rec, q=A, scope="plan")
        ev = result["events"]
        self.assertEqual(result["search"], {"total":4, "line":2})
        self.assertEqual(ev[4]["mark"], "anomaly")
        self.assertEqual(ev[7]["mark"], "key")
        self.assertIsNone(ev[8]["case_id"])
        self.assertIsNone(ev[10]["case_id"])
        self.assertNotEqual(ev[4]["load_id"], ev[5]["load_id"])

    def test_raw_and_event_search_outside_window_and_payload(self):
        rec = self.upload(daily("a hidden Needle", "unknown", "femur register error 1", "hidden needle"))
        with patch.object(self.nle, "ALL_LINES_LIMIT", 2), patch.object(self.main, "MAX_EVENTS_PAYLOAD", 2):
            result = self.show(rec, q="NEEDLE", after=2)
            self.assertEqual(result["search"], {"line":5, "total":2})
            self.assertTrue(result["truncated"])
            self.assertEqual(result["selected_event"]["line"], 5)
            self.assertEqual(result["lines"][-1]["n"], 5)
            self.assertEqual(self.show(rec, q="needle", after=5)["search"]["line"], 2)
            self.assertEqual(self.show(rec, q="needle", after=2, direction="prev")["search"]["line"], 5)
            e = self.show(rec, q="femur_error", scope="event", window_only=1)
            self.assertEqual(e["events"], [])
            self.assertEqual(e["lines"][-1]["threshold"], 1)
            self.assertEqual(e["ticks"]["deviation"], [4])
            self.assertEqual(e["counts"]["over_limit"], 1)
            self.assertEqual(e["ticks"]["anomaly"], [4])

    def test_fusion_state_query_and_distinct_session_boundaries(self):
        def state(run, event, phase):
            return f"[UKA fusion] session={run} event={event} phase={phase} motion=Idle next=Teach step=1"
        rec = self.upload(daily(
            LOAD + A, state(1, "alignment calculation begin", "Align"),
            state(11, "stop dispatch", "Stopping"), state(1, "awaiting stop confirmation", "StopUnconfirmed"),
            state(1, "finished", "StopUnconfirmed"), state(1, "motion dispatch", "Align"),
            OPEN, LOAD + B, state(1, "motion dispatch", "Align")))
        d = self.show(rec, q=1, scope="run")
        ev = d["events"]
        self.assertEqual(d["search"], {"line":3,"total":5})
        self.assertEqual(ev[2]["trace"]["next_run"], 5)
        self.assertEqual(ev[4]["trace"]["previous_run"], 3)
        self.assertNotIn("previous_run", ev[6]["trace"])
        self.assertNotIn("previous_run", ev[-1]["trace"])
        self.assertEqual(self.show(rec, q="正位", mode="phase")["search"]["total"], 3)
        self.assertEqual(self.show(rec, q="Teach", scope="phase")["search"]["total"], 0)
        self.assertEqual(self.show(rec, q="stop dispatch", scope="event")["search"]["line"], 4)

    def test_input_query_and_conservative_linking(self):
        filt = "[UKA input] stage=filter edge=press ts=102 target=x"
        main = "[UKA input] stage=main edge=press ts=102 held_before=false action=forward"
        rec = self.upload(daily(filt, main, "[UKA input] stage=device edge=press valid=true action=emit_click",
                                filt, main.replace("press", "release"), filt, LOAD + A, main,
                                "[UKA input] stage=application active=false session=0"))
        result = self.show(rec, q="102", scope="ts")
        self.assertEqual(result["search"]["total"], 6)
        self.assertEqual(self.show(rec, q="设备", scope="stage")["search"]["line"], 4)
        self.assertEqual(self.show(rec, q=0, scope="run")["search"]["total"], 0)
        self.assertEqual(result["events"][1]["trace"]["next_input"], 3)
        for index in (3, 5, 8):
            self.assertNotIn("previous_input", result["events"][index]["trace"])

    def test_merged_crash_keeps_full_text_across_window(self):
        crash = line("", level="E") + "\n=== CRASH DETECTED ===\nframe1\nframe2\n=== END OF BACKTRACE ==="
        rec = self.upload((line(START) + "\n" + crash).encode())
        with patch.object(self.nle, "ALL_LINES_LIMIT", 2):
            d = self.show(rec, q="frame2", window_only=1)
        self.assertEqual(d["ticks"]["anomaly"], [2])
        self.assertEqual(d["search"]["line"], 5)
        self.assertEqual(d["blocks"]["2"], crash)
        self.assertEqual(d["counts"]["anomaly_lines"], 5)
        self.assertEqual(d["counts"]["anomaly"], 1)

    def test_list_refresh_duplicate_identity_and_delete(self):
        a = self.upload(daily("AAA"))
        b = self.upload(daily("BBB"))
        self.assertNotEqual(a["id"], b["id"])
        self.assertTrue(self.upload(daily("BBB"))["duplicate"])
        self.assertEqual(len(self.store.list_logs()), 2)
        refreshed = self.main._current_record(dict(a, counts={}))
        self.assertEqual(refreshed["counts"], a["counts"])
        self.assertTrue(self.store.delete(b["id"]))
        self.assertEqual(self.store.stored_path(a).read_bytes(), daily("AAA"))

    def test_access_log_excludes_search_content(self):
        output = StringIO()
        with redirect_stderr(output):
            self.main.Handler.log_message(self.res, "%s", self.res.path)
        self.assertNotIn("sensitive", output.getvalue())

    def test_shared_ndi_message_is_not_a_product_signature(self):
        data = line("femurmarker2ndi NDIDATA 1: 1, 0, 0, 0, 10, 20, 30").encode()
        result = self.show(self.upload(data))
        self.assertFalse(result["file_quality"]["analyzable"])
        self.assertEqual(result["collection_check"], [])
        self.assertEqual(result["lines"][0]["raw"], data.decode())

    def test_motion_next_and_teach_fields_are_distinct(self):
        rec = self.upload(daily(
            "[UKA fusion] session=4 event=motion dispatch phase=ExitTeach motion=Align next=Constraint",
            "teach workflow state=1, uses_module=true, robot_motion_state=0",
            "teach start requested: module_available=true, robot_button_pressed=false, robot_motion_state=1"))
        self.assertEqual(self.show(rec, q="正位", scope="motion")["search"]["line"], 2)
        self.assertEqual(self.show(rec, q="约束", scope="next")["search"]["line"], 2)
        self.assertEqual(self.show(rec, q="约束", scope="phase")["search"]["total"], 0)
        ev = self.show(rec)["events"]
        self.assertEqual(ev[2]["trace"]["fields"]["state"], "1")
        self.assertEqual(ev[3]["trace"]["fields"]["robot_button_pressed"], "false")

    def test_edited_threshold_updates_counts_ticks_and_selected_measurement(self):
        rules = self.main.SPEC.path.read_text(encoding="utf-8").replace(">=1", ">1")
        path = self.store.data_dir / "test-rules.md"
        path.write_text(rules, encoding="utf-8")
        with patch.object(self.main, "SPEC", self.main.Spec(path)):
            rec = self.upload(daily("femur verify points num 2", "femur verify point 0 error 1",
                                    "femur verify point 1 error 1.01"))
            data = self.show(rec, center=3)
            self.assertEqual(data["events"][1]["count"], 2)
            self.assertEqual(data["selected_event"]["point"], 0)
            self.assertEqual(data["selected_event"]["threshold_op"], ">")
            self.assertEqual(data["counts"]["over_limit"], 1)
            self.assertEqual(data["ticks"]["deviation"], [4])
            self.assertEqual(data["ticks"]["anomaly"], [4])

    def test_http_import_path_upload_search_and_delete(self):
        import threading
        from urllib.request import Request, urlopen

        class Quiet(self.main.Handler):
            def log_message(self, *args):
                pass

        srv = self.main.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        self.addCleanup(srv.server_close)
        thread = threading.Thread(target=srv.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(srv.shutdown)
        root = f"http://127.0.0.1:{srv.server_port}"

        def request(url, body=None, mime="application/json", method=None):
            req = Request(root + url, data=body, method=method, headers={"Content-Type": mime})
            with urlopen(req, timeout=5) as response:
                return json.load(response)

        original = self.store.data_dir / "example.txt"
        content = daily(LOAD + A, BEGIN, "femur register error 1")
        original.write_bytes(content)
        data = request("/api/logs/import-path", json.dumps({"path": str(original)}).encode())
        rec = data["imported"][0]
        upload = (b'--test\r\nContent-Disposition: form-data; name="files"; filename="example.txt"\r\n\r\n'
                  + content + b'\r\n--test--\r\n')
        reuse = request("/api/logs", upload, "multipart/form-data; boundary=test")
        self.assertTrue(reuse["imported"][0]["duplicate"])
        self.assertEqual(len(request("/api/logs")["logs"]), 1)
        url = "/api/logs/" + rec["id"]
        data = request(url + "/timeline?q=femur_error&scope=event&window_only=1")
        self.assertEqual(data["search"], {"line": 4, "total": 1})
        self.assertEqual(data["ticks"]["deviation"], [4])
        self.assertEqual(data["selected_event"]["case_id"], A)
        self.assertTrue(request(url, method="DELETE")["ok"])
        self.assertEqual(request("/api/logs")["logs"], [])
        self.assertEqual(original.read_bytes(), content)
