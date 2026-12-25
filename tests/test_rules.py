"""Carme rule-table checks. All messages below are synthetic."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.spec import DEFAULT_SPEC, Spec


class RuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = Spec()

    def match(self, message, level="I"):
        return self.spec.classify(message, message, level)

    def test_table_and_precedence(self):
        self.assertIsNone(self.spec.error)
        for source in ("mapping", "key", "anomaly", "noise"):
            rules = getattr(self.spec, source)
            self.assertTrue(rules)
            for rule in rules:
                with self.subTest(source=source, event=rule["event_id"]):
                    self.assertRegex(rule["event_id"], r"^[a-z][a-z0-9_]*$")
                    self.assertIn(rule["track"], ("", "l1", "l2", "l3", "device"))
                    self.assertTrue(rule["step"])
                    if rule["mode"] == "exact":
                        self.assertEqual(self.match(rule["match"])["event_id"], rule["event_id"])
                    elif rule["mode"] == "regex":
                        self.assertIsNotNone(rule["regex"])

    def test_process_plan_and_operation_are_separate_events(self):
        cases = [
            ("startup carme application......", "startup"),
            ("Carme software version: demo", "version"),
            ("user demo login sucess ", "login"),
            ("start loading plan", "plan_loading"),
            ("loading plan id demo", "plan_load"),
            ("loading plan side left", "plan_side"),
            ("loading plan inout side out", "plan_inout"),
            ("loading plan sucess and switch to home page", "plan_loaded"),
            ("select pure guider mode", "mode_guider"),
            ("select polish mode", "mode_polish"),
            ("click start operation btn", "operation_start"),
            ("switch from home page to manage page", "back_to_plans"),
            ("Carme application exit", "exit"),
        ]
        for message, event in cases:
            with self.subTest(event=event):
                self.assertEqual(self.match(message, "T")["event_id"], event)
        for message in ("loading plan side NA", "loading plan inout side NA",
                        "read plan path demo from external fail"):
            self.assertEqual(self.match(message)["mark"], "anomaly")

    def test_navigation_tracks(self):
        for message, event, track in [
            ("prepare page take over", "page_prepare", "l1"),
            ("prepare femur register step", "femur_register", "l2"),
            ("prepare tibia verify step", "tibia_verify", "l2"),
            ("tibia cartilaginous step", "tibia_cartilage", "l3"),
            ("modify femur coarse point, index: 0, to(1,2,3)", "femur_coarse_edit", "l3"),
            ("femur fine points cleared, register result reverted to coarse", "femur_fine_clear", "l3"),
            ("switch gap whole page in gapmeasure page", "gap_whole", "l2"),
            ("switch femur drill step", "nav_femur_drill", "l2"),
            ("switch femur drill posterior", "drill_femur_posterior", "l3"),
            ("switch cut tibia hole2", "cut_tibia_hole2", "l3"),
            ("switch check femur distal step", "check_femur_distal", "l3"),
            ("switch polish tibia vertical plane step", "polish_tibia_vertical", "l3"),
            ("send robot cmd stop move", "cmd_stop_move", "device"),
        ]:
            with self.subTest(event=event):
                out = self.match(message)
                self.assertEqual((out["event_id"], out["track"]), (event, track))

    def test_registration_and_verification_boundary(self):
        for bone in ("femur", "tibia"):
            for suffix, event in (("register", f"{bone}_error"), ("verify point 0", f"verify_{bone}")):
                for text, value, mark in (("0", 0, "key"), ("9.99e-1", .999, "key"),
                                          ("1 mm", 1, "anomaly"), ("1.4", 1.4, "anomaly")):
                    with self.subTest(event=event, text=text):
                        out = self.match(f"{bone} {suffix} error {text}")
                        self.assertEqual(out["event_id"], event)
                        self.assertEqual(out["value_mm"], value)
                        self.assertEqual(out["mark"], mark)
                        self.assertEqual((out["threshold_op"], out["threshold"]), (">=", 1))
                        self.assertEqual(out.get("point"), 0 if suffix.startswith("verify") else None)

    def test_counts_and_invalid_values_never_turn_into_measurements(self):
        for bone in ("femur", "tibia"):
            for name in ("register", "verify"):
                out = self.match(f"{bone} {name} points num 5")
                self.assertEqual((out["event_id"], out["count"]), (f"{bone}_{name}_count", 5))
                self.assertIsNone(out.get("value_mm"))
        for message in ("femur verify point 3", "tibia verify point 4 error nan detail 0.1",
                        "femur register error -1", "tibia register error 1e400",
                        "femur verify point 2 error 0.2 extra 0.3", "tibia verify points num -5"):
            with self.subTest(message=message):
                out = self.match(message)
                self.assertTrue(out.get("invalid_value"))
                self.assertIsNone(out.get("value_mm"))
                self.assertEqual(out["mark"], "anomaly")

    def test_force_and_matrices(self):
        for stage in ("before", "after"):
            out = self.match(f"collect cut {stage} knee varus -1.2 flexion +2e1")
            self.assertEqual(out["event_id"], f"force_{stage}")
            self.assertEqual((out["varus"], out["flexion"]), (-1.2, 20))
            self.assertIsNone(out.get("threshold"))
            self.assertTrue(self.match(f"collect cut {stage} knee varus 1 flexion inf")["invalid_value"])
        values = ",".join(str(i) for i in range(16))
        for name, event in (("femurmarker2ct", "femur_register_matrix"),
                            ("tibiamarker2ct", "tibia_register_matrix"),
                            ("femoralcomponent2femur_cutted", "femur_cut_matrix"),
                            ("tray2tibia_cutted", "tibia_cut_matrix")):
            out = self.match(f"{name}: {values}.")
            self.assertEqual(out["event_id"], event)
            self.assertEqual(out["matrix"], list(range(16)))
            self.assertTrue(self.match(f"{name}: 1,2,3.")["invalid_value"])
            self.assertTrue(self.match(f"{name}: {values.replace('15', 'nan')}.")["invalid_value"])

    def test_force_report_skip_and_failure(self):
        self.assertEqual(self.match("force-line report: wrote picture3")["event_id"], "force_report_before")
        self.assertEqual(self.match("force-line report: wrote picture4")["event_id"], "force_report_after")
        skip = self.match("force-line report: skip picture4 (no collect)")
        self.assertEqual(skip["event_id"], "force_report_skip")
        self.assertNotEqual(skip["mark"], "anomaly")
        fail = self.match("force-line report renderer: captured image is null")
        self.assertEqual((fail["event_id"], fail["mark"]), ("force_report_failed", "anomaly"))

    def test_mxio_teach_and_kuka_states(self):
        for message, event, level, mark in [
            ("custom module listening on demo", "module_listening", "I", "key"),
            ("custom module listen failed: demo", "module_listen_failed", "W", "anomaly"),
            ("custom module heartbeat timeout: miss 1", "module_heartbeat_timeout", "W", "key"),
            ("custom module heartbeat lost", "module_heartbeat_lost", "W", "anomaly"),
            ("custom module heartbeat recovered", "module_heartbeat_recovered", "I", "key"),
            ("teach module unavailable; waiting for cart teach button", "teach_unavailable", "W", "key"),
            ("teach workflow aborted: demo", "teach_aborted", "W", "anomaly"),
            ("[KUKA] motion command response: demo", "motion_failed", "W", "anomaly"),
            ("kuka app is disconnected", "kuka_disconnected", "I", "anomaly"),
        ]:
            with self.subTest(event=event):
                out = self.match(message, level)
                self.assertEqual((out["event_id"], out["mark"]), (event, mark))
                self.assertEqual((out["track"], out["timeline"]), ("device", "show"))

    def test_teach_and_gravity_codes_use_current_uka_values_only(self):
        for value, label in enumerate(("机械臂断开", "已退出", "示教中", "等待按下台车按钮",
                                       "等待释放台车按钮", "等待机械臂进入示教")):
            out = self.match(f"teach workflow state={value}, uses_module=true, robot_motion_state=1")
            self.assertEqual(out["event_id"], "teach_state")
            self.assertIn(label, out["step"])
        self.assertEqual(self.match("teach workflow state=10, uses_module=false")["step"], "示教流程状态")
        for value, label in enumerate(("默认", "无手柄磨钻", "磨钻", "导板"), 1):
            out = self.match(f"gravity command sent for selection {value}")
            self.assertEqual(out["event_id"], "gravity_request")
            self.assertTrue(out["step"].endswith(label))
        self.assertEqual(self.match("gravity command sent for selection 40")["step"], "发送重力补偿选择指令")

    def test_input_and_fusion_specific_cases_have_priority(self):
        self.assertEqual(self.match("[UKA input] stage=filter ts=3 action=consume reason=tip_held")["event_id"],
                         "input_filter")
        for suffix, event, mark in [
            ("event=motion dispatch phase=Align", "fusion_event", "key"),
            ("event=finished phase=StopUnconfirmed", "fusion_event", "anomaly"),
            ("event=motion failure response phase=Align", "fusion_event", "anomaly"),
            ("event=first stop retry wait_ms=1", "fusion_retry", "key"),
            ("event=stop retry summary retries=2 wait_ms=4", "fusion_retry_summary", "key"),
            ("alignment calculation returned finite=false elapsed_ms=0", "fusion_align_invalid", "anomaly"),
            ("alignment calculation returned finite=true elapsed_ms=1", "fusion_align_result", "key"),
            ("interrupt reason=demo", "fusion_interrupt", "anomaly"),
        ]:
            with self.subTest(suffix=suffix):
                out = self.match(f"[UKA fusion] session=2 {suffix}")
                self.assertEqual((out["event_id"], out["mark"]), (event, mark))

    def test_joint_dump_does_not_hide_motion_or_stop(self):
        body = " joint, " + " ".join(f"a{i}:0" for i in range(1, 8))
        self.assertEqual(self.match("before teach" + body)["timeline"], "hide")
        self.assertEqual(self.match("robot enter no motion state" + body)["event_id"], "motion_idle")
        self.assertEqual(self.match("click stop button on mask widget" + body)["event_id"], "mask_stop")

    def test_noise_and_warning_fallback(self):
        message = "probe2ndi tibia point 1: 0, 0, 0"
        self.assertEqual(self.match(message)["source"], "noise")
        for level, mark in (("W", "key"), ("E", "anomaly"), ("C", "anomaly")):
            for msg in (message, "new event", ""):
                out = self.match(msg, level)
                self.assertEqual((out["mark"], out["timeline"]), (mark, "show"))
        out = self.match("=== CRASH DETECTED ===\nclick start operation btn", "E")
        self.assertEqual((out["event_id"], out["mark"]), ("crash", "anomaly"))
        self.assertEqual(self.match("new event\nclick start operation btn")["source"], "unmatched")
        self.assertEqual(self.match("Titan Application Startup")["source"], "unmatched")

    def test_reload_preserves_ids_and_rejects_broken_rule_tables(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "rules.md"
            text = DEFAULT_SPEC.read_text(encoding="utf-8")
            path.write_text(text, encoding="utf-8")
            spec = Spec(path)
            msg = "femur register error 1"
            self.assertEqual(spec.classify(msg, "", "I")["mark"], "anomaly")
            text = text.replace("股骨精配准误差", "自定义标签").replace(">=1", ">1")
            path.write_text(text, encoding="utf-8")
            self.assertTrue(spec.reload(force=True))
            out = spec.classify(msg, "", "I")
            self.assertEqual((out["step"], out["event_id"], out["mark"]), ("自定义标签", "femur_error", "key"))
            for broken in ("", text.replace(">1", ">nan"), text.replace("^user .*", "^user [")):
                path.write_text(broken, encoding="utf-8")
                self.assertFalse(spec.reload(force=True))
                self.assertTrue(spec.counts()["error"])
                self.assertEqual(spec.classify(msg, "", "I")["step"], "自定义标签")


if __name__ == "__main__":
    unittest.main()
