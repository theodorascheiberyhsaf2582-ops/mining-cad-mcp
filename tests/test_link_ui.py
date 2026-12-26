"""Hidden Tk tests. Exercise controls and the real work queue with a stubbed conversion layer."""
from __future__ import annotations

import copy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
for base in (ROOT, ROOT / "src"):
    scripts = base / "skills/3dmine-control/scripts"
    if (scripts / "link_ui.py").is_file():
        sys.path.insert(0, str(scripts))
        break

import link_ui as ui


class LinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ui.tk.Tk()
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)
        style = ui.ttk.Style(cls.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        cls.qa = ROOT / "qa/link_ui"
        cls.qa.mkdir(exist_ok=True, parents=True)

    def setUp(self):
        tmp = TemporaryDirectory(dir=self.qa)
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name) / "地质资料 2026"
        self.project = self.work / "第 1 轮"
        self.project.mkdir(parents=True)
        self.source = self.project / "留存资料.txt"
        self.source.write_bytes(b"source")
        self.settings = self.work / "条件" / "settings.json"
        self.settings.parent.mkdir()
        self.settings.write_text("{}", encoding="utf8")
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.main_thread = threading.get_ident()
        self.info = dict(ok=True, project=self.project.name, stage="native_ready",
                         baseline_sha256="a"*64, native_sha256="b"*64,
                         targets=list(ui.TARGETS), scenes=["design", "overview", "阶段2"],
                         segments=[{"route": "A1", "segment": 1}, {"route": "D 2", "segment": 3},
                                   {"route": "D 2", "segment": 4}], note="请检查教学项目")
        self.bridge = Mock()
        self.bridge.status.side_effect = self.fresh
        self.bridge.build.side_effect = self.generate
        self.bridge.verify.side_effect = self.verify
        self.enterContext(patch.dict(sys.modules, mine_link=self.bridge))
        self.open = self.enterContext(patch.object(ui.os, "startfile", create=True))
        self.pick_dir = self.enterContext(patch.object(ui.filedialog, "askdirectory", return_value=""))
        self.pick_file = self.enterContext(patch.object(ui.filedialog, "askopenfilename", return_value=""))
        # A placed child lets Tk perform the real geometry calculations without mapping a window.
        self.host = ui.tk.Frame(self.root)
        self.host.place(x=0, y=0, width=1100, height=730)
        for name in ("title", "geometry", "minsize", "protocol"):
            setattr(self.host, name, Mock())
        self.addCleanup(self.host.destroy)
        self.app = ui.LinkWindow(self.host)
        self.root.update()

    def tearDown(self):
        self.wait()
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertEqual(self.errors, [])
        self.assertEqual(self.source.read_bytes(), b"source")

    def wait(self):
        limit = time.monotonic() + 8
        while self.app.pending is not None:
            self.assertLess(time.monotonic(), limit)
            self.root.update()
            time.sleep(.008)
        self.root.update()

    def fresh(self, work, project):
        self.assertNotEqual(threading.get_ident(), self.main_thread)
        self.assertEqual(work, self.work)
        self.assertEqual(project, self.project.name)
        return copy.deepcopy(self.info)

    def record(self, work, batch):
        self.assertNotEqual(threading.get_ident(), self.main_thread)
        self.assertEqual(work, self.work)
        self.assertEqual(Path(batch).name, batch)
        folder = work / "联合建模" / batch
        return dict(ok=True, batch=batch, folder=str(folder), index=str(folder / "index.html"), sha256="c"*64)

    def generate(self, work, project, batch, targets, **options):
        self.assertEqual(project, self.project.name)
        data = self.record(work, batch)
        Path(data["folder"]).mkdir(parents=True)
        Path(data["index"]).write_text("test", encoding="utf-8")
        return dict(data, status="review", warnings=["风路条件待核对"], results={k: {} for k in targets})

    def verify(self, work, batch, *, expected_sha256=None):
        return dict(self.record(work, batch), note="复查文件完成")

    def read(self):
        self.pick_dir.return_value = str(self.project)
        self.app.choose.invoke()
        self.wait()
        self.bridge.status.assert_called_with(self.work, self.project.name)

    def message(self):
        return self.app.output.get("1.0", "end")

    def test_share_button_pins_and_routes(self):
        self.info["scenes"].append("drifts")
        self.read()
        a=self.app
        self.assertTrue(a.shared_build.instate(["!disabled"]))
        self.assertTrue(a.sc_check.instate(["disabled"]))
        a.vent_settings.set(str(self.settings))
        a.dwg.set(True)
        a.shared_build.invoke()
        self.wait()
        args,kw=self.bridge.build.call_args
        self.assertEqual(args[-1],["ventsim","solidcraft"])
        self.assertTrue(kw["shared"] and kw["all_segments"])
        self.assertFalse(kw["dwg"])
        self.assertEqual(kw["expected_sha256"],"a"*64)
        self.assertEqual(kw["native_sha256"],"b"*64)
        self.assertEqual(kw["vent_settings"],"条件/settings.json")
        self.open.assert_not_called()

    def test_cannot_share_missing_scene(self):
        self.read()
        a=self.app
        self.assertTrue(a.shared_build.instate(["disabled"]))
        self.assertTrue(a.reverse_build.instate(["disabled"]))
        self.assertTrue(a.sc_check.instate(["disabled"]))

    def test_review_sc_returns_without_opening_desktop(self):
        self.read()
        a=self.app
        folder=self.work/"联合建模"/"原联用"
        folder.mkdir(parents=True)
        a.receipt=(folder,"b"*64)
        a.trusted_receipt=True
        a.native_targets={"shared","solidcraft","ventsim"}
        a.sync()
        self.assertTrue(a.sc_check.instate(["!disabled"]))
        model=self.work/"副本.sc"
        model.write_bytes(b"mock")
        self.pick_file.return_value=str(model)
        module=Mock()
        module.check.return_value=dict(can_rebuild=True,model_sha256="f"*64,changed_count=1,blockers=[],
             changes=[dict(body="S0001",route="A",segment=1,airway_id=9,before_m=20,after_m=22,before_end_m=[10,20,40],after_end_m=[12,20,40])],note="仅核对")
        with patch.dict(sys.modules,solid_return=module):
            a.sc_check.invoke()
            self.wait()
            self.assertIn("20 → 22",self.message())
            self.assertIn("10 / 20 / 40 → 12 / 20 / 40",self.message())
            self.assertIsNotNone(a.sc_receipt)
            self.assertEqual(a.sc_check.cget("text"),"另建复核稿")
            with patch.object(ui.simpledialog,"askstring",return_value=None):
                a.sc_check.invoke()
            module.build.assert_not_called()
            self.open.assert_not_called()

    def test_defaults_and_background_build(self):
        a = self.app
        self.assertTrue(a.generate.instate(["disabled"]))
        self.assertTrue(a.page.instate(["disabled"]))
        self.read()
        self.assertEqual(a.scene.get(), "联合概览")
        self.assertEqual(a.current, self.project)
        self.assertIn("请检查教学项目", self.message())
        self.assertFalse(a.dwg.get())
        self.assertFalse(a.all_segments.get())
        self.assertEqual({k for k, v in a.checked.items() if v.get()}, {"cad", "gis"})
        batch = a.batch.get()
        a.generate.invoke()
        self.assertTrue(a.pending)
        self.assertTrue(a.choose.instate(["disabled"]))
        self.assertTrue(a.generate.instate(["disabled"]))
        a.generate.invoke()
        a.close()
        self.assertTrue(a.pending)
        self.wait()
        self.bridge.build.assert_called_once_with(self.work, self.project.name, batch, ["cad", "gis"],
                                                  scene="overview", route=None, segment=1, all_segments=False,
                                                  vent_settings=None, dwg=False, start_station_m=0.0,
                                                  expected_sha256="a"*64, native_sha256="b"*64)
        self.assertNotEqual(a.batch.get(), batch)
        self.assertIn("风路条件待核对", self.message())
        self.assertIn("含待复核项", a.status.get())
        self.open.assert_not_called()
        a.page.invoke()
        self.open.assert_called_once_with(str(self.work/"联合建模"/batch/"index.html"))
        a.folder.invoke()
        self.open.assert_called_with(str(self.work/"联合建模"/batch))
        a.recheck.invoke()
        self.wait()
        self.bridge.verify.assert_called_once_with(self.work, batch, expected_sha256="c"*64)
        self.assertIn("已核对留存摘要", self.message())

    def test_explicit_targets_vent_settings_and_route_selection(self):
        self.read()
        a = self.app
        for widget in [*a.toggles.values(), a.all_box, a.dwg_box]:
            self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
        a.scene.current(0)
        a.dwg_box.invoke()
        for name in ("ventsim", "solidcraft", "hintcad"):
            a.toggles[name].invoke()
        self.pick_file.return_value = str(self.settings)
        a.pick_vent.invoke()
        self.assertEqual(a.vent_settings.get(), "条件/settings.json")
        a.route.current(1)
        a.route_changed()
        self.assertEqual(a.segment.get(), "3")
        a.segment.current(1)
        a.start_station.set("1250.5")
        a.generate.invoke()
        self.wait()
        self.assertEqual(self.bridge.build.call_args.args[-1], list(ui.TARGETS))
        self.assertEqual(self.bridge.build.call_args.kwargs, dict(
            scene="design", route="D 2", segment=4, all_segments=False, vent_settings="条件/settings.json",
            dwg=True, start_station_m=1250.5, expected_sha256="a"*64, native_sha256="b"*64))
        self.assertFalse(a.dwg.get())
        a.all_box.invoke()
        self.assertTrue(a.segment.instate(["disabled"]))
        self.assertTrue(a.route.instate(["disabled"]))
        a.clear_vent.invoke()
        a.generate.invoke()
        self.wait()
        options = self.bridge.build.call_args.kwargs
        self.assertTrue(options["all_segments"])
        self.assertIsNone(options["route"])
        self.assertIsNone(options["vent_settings"])
        self.assertFalse(options["dwg"])
        self.assertFalse(a.all_segments.get())

    def test_deselected_options_cannot_trigger_work(self):
        self.read()
        a = self.app
        a.dwg_box.invoke()
        a.toggles["cad"].invoke()
        self.assertFalse(a.dwg.get())
        a.vent_settings.set("../out.json")
        a.start_station.set("NaN")
        a.toggles["solidcraft"].invoke()
        a.all_box.invoke()
        a.toggles["solidcraft"].invoke()
        a.generate.invoke()
        self.wait()
        args, kwargs = self.bridge.build.call_args
        self.assertEqual(args[-1], ["gis"])
        self.assertFalse(kwargs["dwg"])
        self.assertFalse(kwargs["all_segments"])
        self.assertIsNone(kwargs["vent_settings"])
        self.assertEqual(kwargs["start_station_m"], 0)

    def test_incomplete_project_refresh_clears_stale_choices(self):
        self.read()
        a = self.app
        a.dwg_box.invoke()
        a.toggles["solidcraft"].invoke()
        a.all_box.invoke()
        self.info.update(stage="needs_inputs", targets=[], segments=[], scenes=[], note="请补齐报告")
        a.refresh.invoke()
        self.wait()
        self.assertEqual(a.route.get(), "")
        self.assertFalse(a.dwg.get())
        self.assertFalse(a.all_segments.get())
        self.assertIn("请补齐报告", self.message())
        self.assertTrue(a.generate.instate(["disabled"]))
        self.info.update(stage="native_pending", targets=["ventsim"], native_sha256=None)
        a.refresh.invoke()
        self.wait()
        self.assertEqual(a.stage.get(), "待补原生工程")
        a.toggles["ventsim"].invoke()
        a.generate.invoke()
        self.wait()
        self.assertEqual(self.bridge.build.call_args.args[-1], ["ventsim"])
        self.assertIsNone(self.bridge.build.call_args.kwargs["native_sha256"])
        self.assertIsNone(self.bridge.build.call_args.kwargs["vent_settings"])

    def test_no_escape_or_overwrite(self):
        self.read()
        a = self.app
        (self.work/"联合建模"/"存在").mkdir(parents=True)
        for value in ("", "..", "../外部", "嵌套/目录", "目录:流", "存在", "末尾 ", "CON"):
            a.batch.set(value)
            a.generate.invoke()
            self.wait()
        self.bridge.build.assert_not_called()
        a.batch.set("新批")
        a.toggles["ventsim"].invoke()
        external = self.work.parent/"outside.json"
        external.write_text("{}", encoding="utf8")
        for value in (str(external), "../outside.json", "C:relative.json", "no-such.json"):
            a.vent_settings.set(value)
            a.generate.invoke()
            self.wait()
        self.bridge.build.assert_not_called()
        a.vent_settings.set("")
        a.toggles["hintcad"].invoke()
        for station in ("NaN", "Inf", "K12+0", "1+2", "", "-1", "1.0001", "1000000001"):
            a.start_station.set(station)
            a.generate.invoke()
            self.wait()
        self.bridge.build.assert_not_called()
        self.assertFalse((self.work/"联合建模"/"新批").exists())

    def test_old_batch_and_mismatched_sha(self):
        a = self.app
        folder = self.work/"联合建模"/"旧批次"
        folder.mkdir(parents=True)
        (folder/"index.html").write_text("test", encoding="utf8")
        self.pick_dir.return_value = str(folder)
        a.old_digest.set("bad")
        a.old.invoke()
        self.bridge.verify.assert_not_called()
        a.old_digest.set("")
        a.old.invoke()
        self.wait()
        self.bridge.verify.assert_called_with(self.work, folder.name, expected_sha256=None)
        self.assertIn("未提供外部摘要", self.message())
        a.old_digest.set("B"*64)
        a.old.invoke()
        self.wait()
        self.bridge.verify.assert_called_with(self.work, folder.name, expected_sha256="b"*64)
        self.assertIsNone(a.receipt)
        self.assertTrue(a.page.instate(["disabled"]))
        self.assertIn("留存值不符", self.message())
        self.open.assert_not_called()

    def test_limits_and_scene_names(self):
        self.info["segments"] = [{"route":"D", "segment":n} for n in range(1, 252)]
        self.info["scenes"] = ["overview", "drifts", "block_surface", "base_004", "cap_003"]
        self.read()
        a = self.app
        self.assertEqual(a.scene["values"], ("联合概览", "井巷实体", "原块外表面", "基准 · 第 4 期", "能力约束 · 第 3 期"))
        a.toggles["solidcraft"].invoke()
        self.assertEqual(str(a.all_box["state"]), "disabled")
        self.assertIn("250", self.message())
        self.assertEqual(str(a.route["state"]), "readonly")

    def test_rejects_unexpected_result_location(self):
        self.read()
        a = self.app
        original = self.generate

        def wrong(*args, **kwargs):
            result = original(*args, **kwargs)
            result["index"] = str(self.source)
            return result

        self.bridge.build.side_effect = wrong
        a.generate.invoke()
        self.wait()
        self.assertIn("位置异常", self.message())
        self.assertTrue(a.page.instate(["disabled"]))
        self.open.assert_not_called()

    def test_status_exception_cannot_reuse_stale_state(self):
        self.read()
        self.bridge.status.side_effect = ValueError("基线不符")
        self.app.refresh.invoke()
        self.wait()
        self.assertIn("基线不符", self.message())
        self.assertEqual(self.app.stage.get(), "项目读取未通过")
        self.assertTrue(self.app.generate.instate(["disabled"]))
        self.assertFalse(self.app.refresh.instate(["disabled"]))
        self.bridge.build.assert_not_called()

    def test_prepare_native_and_resume(self):
        self.read()
        a = self.app
        a.toggles["ventsim"].invoke()
        a.generate.invoke()
        self.wait()
        self.assertTrue(a.prep["hintcad"].instate(["disabled"]))
        self.assertFalse(a.prep["ventsim"].instate(["disabled"]))
        folder = self.work / "原生联动" / "20260101-020304-1234567890ab"
        folder.mkdir(parents=True)
        receipt = dict(status="prepared",kind="ventsim",folder=str(folder),entry=str(folder/"initial.vsm"),
                       save_as=str(folder/"F5.vsm"),steps=["核对菜单","F5"],summary={},task_sha256="d"*64,
                       batch=a.receipt[0].name,run_id=folder.name)
        with patch.object(ui,"_exchange",return_value=receipt) as exchange:
            a.prep["ventsim"].invoke()
            self.wait()
            exchange.assert_called_once_with(self.work,"ventsim",batch=receipt["batch"],expected_sha256="c"*64)
        self.assertEqual(a.task_digest.get(),"d"*64)
        self.assertIn("F5.vsm",self.message())
        self.assertIn("尚未启动软件",self.message())
        a.task_folder.invoke()
        self.open.assert_called_once_with(str(folder))
        pending = dict(kind="ventsim",batch=receipt["batch"],status="awaiting_return",
                       file_checks_passed=False,note="等候回件",return_path=receipt["save_as"])
        with patch.object(ui,"_resume_exchange",return_value=pending) as resume:
            a.task_check.invoke()
            self.wait()
            resume.assert_called_once_with(folder,"d"*64)
            self.assertIn("等候回件",self.message())
            a.refresh.invoke()
            self.wait()
            self.assertIsNone(a.task_dir)
            self.assertEqual(a.task_digest.get(),"")
            self.assertTrue(a.task_check.instate(["disabled"]))
            a.task_digest.set("e"*64)
            self.pick_dir.return_value=str(folder)
            a.resume_task.invoke()
            self.wait()
            resume.assert_called_with(folder,"e"*64)

    def test_existing_receipt_does_not_gain_external_pin_on_recheck(self):
        self.read()
        a=self.app
        a.generate.invoke()
        self.wait()
        folder,pin=a.receipt
        self.pick_dir.return_value=str(folder)
        self.bridge.verify.side_effect=lambda w,b,**kw:dict(self.verify(w,b,**kw),targets=["hintcad"])
        a.old.invoke()
        self.wait()
        self.assertTrue(a.prep["hintcad"].instate(["disabled"]))
        a.recheck.invoke()
        self.wait()
        self.assertTrue(a.prep["hintcad"].instate(["disabled"]))
        a.old_digest.set(pin)
        a.old.invoke()
        self.wait()
        self.assertFalse(a.prep["hintcad"].instate(["disabled"]))

    def test_scrollable_small_screen(self):
        self.host.place_configure(width=620, height=410)
        self.root.update()
        self.app.fit_body()
        self.root.update()
        # The content's requested minimum must remain available via both scrollbars.
        frame = self.host.grid_slaves(row=1, column=0)[0]
        canvas = next(w for w in frame.winfo_children() if isinstance(w, ui.tk.Canvas))
        self.assertLess(canvas.yview()[1], 1)
        self.assertLess(canvas.xview()[1], 1)
        canvas.yview_moveto(1.0)
        canvas.xview_moveto(1.0)
        self.root.update()
        self.assertEqual(canvas.yview()[1], 1)
        self.assertEqual(canvas.xview()[1], 1)
        self.assertEqual(self.root.state(), "withdrawn")


if __name__ == "__main__":
    unittest.main()
