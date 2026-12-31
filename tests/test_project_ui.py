"""Hidden Tk controls, real worker queue. No user dialogs or external processes."""
import gc
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "src"):
    scripts = folder / "skills/3dmine-control/scripts"
    if (scripts / "project_ui.py").is_file():
        sys.path.insert(0, str(scripts))
        break

import project_ui as ui


class ReportWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Finalize unreachable Tk variables on their owner thread before starting report jobs.
        gc.collect()
        cls.root = ui.tk.Tk()
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)
        if "clam" in ui.ttk.Style(cls.root).theme_names():
            ui.ttk.Style(cls.root).theme_use("clam")

    def release_window(self):
        # Runs last, after destroying hidden frames and removing per-test patches.
        # A retained callback or mock would keep the old Tcl variables alive until
        # the next worker happens to trigger cyclic collection.
        self.root.__dict__.pop("report_callback_exception", None)
        self.app = self.screen = None
        gc.collect()

    def setUp(self):
        self.addCleanup(self.release_window)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.project = self.parent / "报告01"
        self.project.mkdir()
        self.native_dir = self.parent / "3DMine原生" / self.project.name
        self.native_dir.mkdir(parents=True)
        self.report = self.parent / "报告.txt"
        self.report.write_text("原始资料", encoding="utf8")
        self.data = dict(root=str(self.project), status="study", name="教学", mode="露天",
                         metrics={}, tasks=0, urgent=0, first_tasks=[],
                         handoff=dict(ok=True, baseline_sha256="a"*64, summary="已登记"))
        self.ready = dict(ok=True, status="ready", summary="核对通过", folder=str(self.native_dir),
                          scene_count=3, block_count=6, teaching=True, native_sha256="b"*64,
                          baseline_sha256="a"*64,
                          scenes=[dict(key="overview", title="三维联合观察"),
                                  dict(key="design", title="设计全图"),
                                  dict(key="base_001", title="基准 · 第 1 期")])
        self.native = Mock()
        self.native.prepare.return_value = self.native.verify.return_value = self.ready
        self.native.open_model.return_value = dict(pid=73, note="尚未确认导入", import_verified=False)
        self.enterContext(patch.dict(sys.modules, native_project=self.native))
        self.startfile = self.enterContext(patch.object(ui.os, "startfile", create=True))
        self.build = self.enterContext(patch.object(ui.desk, "build", return_value=self.data))
        for name in ("askdirectory", "askopenfilename", "askopenfilenames"):
            self.enterContext(patch.object(ui.filedialog, name, side_effect=AssertionError("unexpected dialog")))
        self.screen = self.host()
        self.app = ui.Workbench(self.screen, self.parent)
        self.app.rows = [("report", self.report)]
        self.app.sync_rows()
        self.root.update()

    def host(self):
        # An unmapped top-level alone leaves its children at 1x1. A placed child
        # exercises real Tk layout at fixed sizes while the entire window stays hidden.
        frame = ui.tk.Frame(self.root)
        frame.place(x=0, y=0, width=1100, height=760)
        for method in ("title", "geometry", "minsize", "protocol"):
            setattr(frame, method, Mock())
        self.addCleanup(frame.destroy)
        return frame

    def tearDown(self):
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertEqual([], self.errors)
        self.assertEqual(self.report.read_text(encoding="utf8"), "原始资料")

    def click(self, title):
        button = next(b for b in self.app.buttons if b["text"] == title)
        self.assertFalse(button.instate(["disabled"]), title)
        button.invoke()
        self.wait()

    def wait(self):
        start = time.monotonic()
        while self.app.pending is not None:
            self.assertLess(time.monotonic()-start, 10)
            self.root.update()
            time.sleep(.01)
        self.root.update()

    def message(self):
        return self.app.output.get("1.0", "end")

    def test_auto_build_and_explicit_open(self):
        a = self.app
        self.assertTrue(a.auto_native.get())
        self.click("生成新一轮")
        self.assertEqual(self.native.prepare.call_args.args, (self.project,))
        self.assertEqual(self.native.prepare.call_args.kwargs["expected_sha256"], "a"*64)
        self.assertIn("教学案例", self.message())
        self.assertIn("b"*64, self.message())
        self.assertIn("a"*64, self.message())
        self.startfile.assert_not_called()
        self.native.open_model.assert_not_called()
        self.assertEqual(a.scenes.get(), "设计全图")
        self.click("原生目录")
        self.startfile.assert_called_once_with(str(self.native_dir))
        for scene in ("design", "overview", "model", "base_001"):
            a.scenes.current(a.scene_keys.index(scene))
            calls = self.native.open_model.call_count
            a.open_model.invoke()
            self.assertTrue(a.open_model.instate(["disabled"]))
            a.open_model.invoke()
            a.close()
            self.assertTrue(a.pending)
            self.wait()
            self.assertEqual(self.native.open_model.call_count, calls+1)
            self.native.open_model.assert_called_with(self.project, scene=scene,
                                                     expected_sha256="a"*64, native_sha256="b"*64)
            self.assertIn("尚未确认导入", self.message())
            self.assertNotIn("导入成功", self.message())

    def test_skipped_incomplete_or_unselected(self):
        for status, auto in [("partial", True), ("blocked", True), ("study", False)]:
            self.data.update(status=status)
            self.app.auto_native.set(auto)
            self.click("生成新一轮")
            self.assertEqual(self.app.current, self.project)
            self.assertFalse(self.app.open_page.instate(["disabled"]))
            self.assertTrue(self.app.open_model.instate(["disabled"]))
            self.assertIn("已登记", self.message())
        self.native.prepare.assert_not_called()
        self.native.open_model.assert_not_called()

    def test_launch_receipt_without_import_claim(self):
        self.click("生成新一轮")
        self.native.open_model.return_value = dict(pid=73, exited=True, note="无法核实接收情况",
                                                   folder="运行目录01", import_verified=False)
        self.click("打开原生设计")
        self.assertIn("启动进程已退出", self.app.status.get())
        self.assertIn("无法核实接收情况", self.message())
        self.assertIn("运行目录01", self.message())
        self.native.open_model.assert_called_once()

    def test_optional_failure_preserves_report_then_recovers(self):
        self.native.prepare.side_effect = OSError("原生写入失败")
        self.click("生成新一轮")
        self.assertIn("原生写入失败", self.message())
        self.assertIn("已登记", self.message())
        self.click("项目目录")
        self.startfile.assert_called_once_with(str(self.project))
        self.native.prepare.side_effect = None
        self.click("补建原生")
        self.assertIsNotNone(self.app.native)
        self.native.open_model.side_effect = FileNotFoundError("H 版缺失")
        self.click("打开原生设计")
        self.assertIn("H 版缺失", self.message())
        self.assertEqual(self.app.current, self.project)
        self.assertFalse(self.app.native_dir.instate(["disabled"]))
        self.native.open_model.assert_called_once()
        self.native.verify.side_effect = ValueError("清单已变化")
        self.click("复核原生")
        self.assertIn("清单已变化", self.message())
        self.assertTrue(self.app.open_model.instate(["disabled"]))
        self.assertEqual(self.app.scenes.get(), "")
        self.native.verify.side_effect = None
        self.click("复核原生")
        self.assertEqual(self.native.verify.call_args.kwargs["native_sha256"], "b"*64)
        self.assertFalse(self.app.open_model.instate(["disabled"]))
        self.app.sync_rows()
        self.assertIsNone(self.app.current)
        self.assertTrue(self.app.native_dir.instate(["disabled"]))
        self.assertIsNone(self.app.native_sha256)

    def test_old_project_and_read_only_verification(self):
        a = self.app
        a.expected.set("a"*64)
        with patch.object(a, "pick", return_value=""):
            self.click("补建原生")
            self.native.prepare.assert_not_called()
        with patch.object(a, "pick", return_value=str(self.project)):
            self.click("复核原生")
            self.native.prepare.assert_not_called()
            self.assertEqual(self.native.verify.call_args.kwargs["expected_sha256"], "a"*64)
            self.assertEqual(a.current, self.project)
            opts = ui.src.arguments([("report", self.report)])
            with patch.object(ui.src, "reload_inputs", return_value=opts):
                self.click("载入上轮")
            self.assertEqual(a.current, self.project)
            self.assertIsNone(a.native)
            self.ready["block_count"] = 0
            self.click("补建原生")
            self.native.prepare.assert_called_once()
            self.assertNotIn("model", a.scene_keys)
            bad = dict(ok=False, summary="未通过", details=["文件不一致"])
            with patch.object(ui.project_check, "check", return_value=bad):
                self.click("复查项目")
            self.assertIsNone(a.current)
            self.assertIsNone(a.native)
            self.assertTrue(a.open_model.instate(["disabled"]))
        self.build.assert_not_called()
        self.startfile.assert_not_called()

    def test_incomplete_native_result_and_worker_failure(self):
        self.native.verify.return_value = dict(ok=False, status="blocked", summary="尚有缺项",
                                               baseline_sha256="a"*64)
        with patch.object(self.app, "pick", return_value=str(self.project)):
            self.click("复核原生")
        self.assertEqual(self.app.current, self.project)
        self.assertTrue(self.app.open_model.instate(["disabled"]))
        self.assertFalse(self.app.open_dir.instate(["disabled"]))
        for status in ("partial", "blocked"):
            self.native.prepare.return_value = dict(ok=False, status=status, summary="存在缺项")
            self.click("生成新一轮")
            self.assertIn("存在缺项", self.message())
            self.assertTrue(self.app.open_model.instate(["disabled"]))
            self.assertFalse(self.app.open_dir.instate(["disabled"]))
        with patch.object(ui.threading.Thread, "start", side_effect=RuntimeError("线程资源不足")):
            self.click("补建原生")
        self.assertIn("线程资源不足", self.message())
        self.assertFalse(self.app.open_dir.instate(["disabled"]))
        self.assertIsNone(self.app.pending)

    def test_layout_resize_and_scroll(self):
        self.check_layout(self.screen, self.app)

    def test_high_dpi_layout(self):
        scaling = self.root.tk.call("tk", "scaling")
        self.addCleanup(self.root.tk.call, "tk", "scaling", scaling)
        self.root.tk.call("tk", "scaling", 2)
        frame = self.host()
        self.check_layout(frame, ui.Workbench(frame, self.parent))

    def check_layout(self, frame, a):
        body = a.open_model.master.master.master
        canvas = body.master
        for width, height in [(640, 420), (800, 500), (1100, 760)]:
            frame.place_configure(width=width, height=height)
            self.root.update()
            for widget in [*a.buttons, *a.controls, a.listing, a.output, a.combo, a.scenes]:
                self.assertGreater(widget.winfo_width(), 20, str(widget))
                self.assertGreaterEqual(widget.winfo_height(), widget.winfo_reqheight(), str(widget))
                if widget.winfo_class() in ("TButton", "Checkbutton"):
                    self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth(), str(widget))
            canvas.xview_moveto(1.0)
            canvas.yview_moveto(1.0)
            self.root.update()
            self.assertEqual(body.winfo_y()+body.winfo_height(), canvas.winfo_height())
            self.assertEqual(body.winfo_x()+body.winfo_width(), canvas.winfo_width())
            if height == 420:
                self.assertLess(body.winfo_y(), 0)
            canvas.xview_moveto(0)
            canvas.yview_moveto(0)
            self.root.update()
            self.assertEqual((body.winfo_x(), body.winfo_y()), (0, 0))


if __name__ == "__main__":
    unittest.main()
