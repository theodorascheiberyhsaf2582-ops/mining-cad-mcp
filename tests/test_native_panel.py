"""Hidden Tk integration tests using the report queue and a simulated H launch."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    scripts = path / "skills/3dmine-control/scripts"
    if (scripts / "project_ui.py").is_file():
        sys.path.insert(0, str(scripts))
        break

import project_ui as ui
import native_view


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ui.tk.Tk()
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)

    def setUp(self):
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "新一轮"
        self.project.mkdir()
        self.screen = ui.tk.Frame(self.root)
        self.screen.place(x=0, y=0, width=1100, height=760)
        self.addCleanup(self.screen.destroy)
        for method in ("title", "geometry", "minsize", "protocol"):
            setattr(self.screen, method, Mock())
        self.app = ui.Workbench(self.screen, self.project.parent)
        self.app.select_project(self.project, "a"*64)
        self.app.show_native(dict(ok=True, status="ready", block_count=23, folder="原生", summary="完成",
                                  native_sha256="b"*64, baseline_sha256="a"*64,
                                  scenes=[dict(key="design", title="设计全图", layers=2)]))
        self.app.set_busy(False)
        self.pin = dict(expected_sha256="a"*64, native_sha256="b"*64)
        self.start = self.enterContext(patch.object(ui.os, "startfile", create=True))
        self.inspect = self.enterContext(patch.object(native_view, "inspect", side_effect=self.catalog))
        self.create = self.enterContext(patch.object(native_view, "create", side_effect=self.render))
        self.root.update()

    def tearDown(self):
        self.start.assert_not_called()
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertEqual([], self.errors)
        self.assertFalse(self.app.pending)

    def catalog(self, path, scene, offset=0, **kwargs):
        self.assertNotEqual(threading.current_thread(), threading.main_thread())
        self.assertEqual(path, self.project)
        if scene == "model":
            attr = dict(min=1, max=3, top=[dict(value=1), dict(value=3)])
            model = dict(count=23, grade="Fe", attributes=dict.fromkeys(("MAT","CAT","Z","Fe"), attr),
                         notice="仅统计原块")
            return dict(model=model, note="核对单位")
        return dict(layers=[dict(layer=("道路 图层", "PIT_SHELL")[offset], lines=2)],
                    next_offset=None if offset else 1, source_sha256="c"*64, counts=dict(lines=4),
                    bounds_xyz=[[0,0,-50], [10,20,30]], note="供核对")

    def render(self, path, scene, open_in_3dmine, **kwargs):
        self.assertNotEqual(threading.current_thread(), threading.main_thread())
        return dict(details=dict(count=12, faces=36), note="尚需核对", run_id="run01",
                    copy_path="示例.blk" if scene == "model" else "示例.3dp", exited=open_in_3dmine)

    def wait(self):
        start = time.monotonic()
        while self.app.pending is not None:
            self.assertLess(time.monotonic()-start, 10)
            self.root.update()
            time.sleep(.01)
        self.root.update()

    def show(self, scene="design"):
        self.app.scenes.current(self.app.scene_keys.index(scene))
        self.app.toggle.invoke()
        self.wait()
        self.panel = self.app.view_panel
        self.assertIsNotNone(self.panel.key, self.text())

    def button(self, name):
        return next(w for line in self.panel.form.winfo_children() for w in line.winfo_children()
                    if isinstance(w, ui.ttk.Button) and w["text"] == name)

    def text(self):
        return self.app.output.get("1.0", "end")

    def test_layers_section_and_explicit_launch(self):
        self.show()
        self.assertEqual(self.inspect.call_count, 2)
        p = self.panel
        self.assertEqual(p.names, ["道路 图层", "PIT_SHELL"])
        p.layers.selection_set(1)
        p.axis.set("Z")
        p.direction.set("俯视")
        p.entries["coordinate"].insert(0, "-13.5")
        button = self.button("生成副本")
        button.invoke()
        self.assertTrue(button.instate(["disabled"]))
        self.assertTrue(p.direction.instate(["disabled"]))
        self.assertEqual(p.layers["state"], "disabled")
        button.invoke()
        self.app.close()
        self.assertIn("请在本轮结束后关闭", self.app.status.get())
        self.wait()
        self.create.assert_called_once_with(self.project, "design", direction="plan", layers=["PIT_SHELL"],
                                            section_axis="z", coordinate=-13.5, open_in_3dmine=False, **self.pin)
        for item in ("run_id", "run01", "示例.3dp", "三角面 36", "另存", "未启动"):
            self.assertIn(item, self.text())
        self.button("清除选层").invoke()
        self.button("生成并打开副本").invoke()
        self.wait()
        self.create.assert_called_with(self.project, "design", direction="plan", section_axis="z",
                                       coordinate=-13.5, open_in_3dmine=True, **self.pin)
        self.assertIn("已退出", self.text())
        self.assertNotIn("导入成功", self.text())

    def test_models_and_format_change(self):
        self.show("model")
        p = self.panel
        self.assertTrue(p.direction.instate(["disabled"]))
        self.assertIn("Fe", self.text())
        self.assertIn("dblock", self.text())
        self.button("生成副本").invoke()
        self.wait()
        self.create.assert_called_with(self.project, "model", direction="default", open_in_3dmine=False, **self.pin)
        self.assertIn("示例.blk", self.text())
        self.assertIn("dblock", self.text())
        p.format.current(1)
        p.format.event_generate("<<ComboboxSelected>>")
        self.assertTrue(p.direction.instate(["readonly"]))
        p.direction.set("等轴测")
        fields = dict(material="1，3", category="2", min_grade="-2", max_grade="3", min_z="0", max_z="25")
        for key, value in fields.items():
            p.entries[key].insert(0, value)
        self.button("生成副本").invoke()
        self.wait()
        self.create.assert_called_with(self.project, "block_surface", direction="iso", material=[1,3], category=[2],
                                       min_grade=-2, max_grade=3, min_z=0, max_z=25, open_in_3dmine=False, **self.pin)
        self.assertIn("示例.3dp", self.text())
        self.assertEqual(self.inspect.call_args.args[1], "model")

    def test_changed_inputs_errors_and_reverification(self):
        self.show()
        p = self.panel
        p.layers.selection_set(0)
        self.app.scenes.current(self.app.scene_keys.index("model"))
        self.button("生成副本").invoke()
        self.assertIn("重新读取", self.text())
        self.app.scenes.event_generate("<<ComboboxSelected>>")
        self.wait()
        self.assertEqual(p.key[1], "model")
        self.app.expected.set("d"*64)
        self.assertIsNone(p.form)
        self.inspect.side_effect = ValueError("项目基线已变化")
        p.refresh.invoke()
        self.wait()
        self.assertIn("项目基线已变化", self.text())
        self.assertEqual(self.inspect.call_args.kwargs["native_sha256"], "b"*64)
        self.assertEqual(self.inspect.call_args.kwargs["expected_sha256"], "d"*64)
        self.app.expected.set("")
        self.inspect.side_effect = self.catalog
        p.refresh.invoke()
        self.wait()
        for field, value in [("material", "1,1"), ("category", "-3"), ("max_z", "nan"), ("min_grade", "inf")]:
            p.entries[field].insert(0, value)
            self.button("生成副本").invoke()
            self.assertIn("操作未完成", self.text())
            p.entries[field].delete(0, "end")
        self.create.assert_not_called()
        self.create.side_effect = ValueError("原块表有变化")
        self.button("生成副本").invoke()
        self.wait()
        self.assertIn("原块表有变化", self.text())
        self.assertIsNotNone(self.app.current)
        self.app.sync_rows()
        self.root.update()
        self.assertFalse(p.visible)
        self.assertIsNone(p.key)
        self.assertTrue(self.app.toggle.instate(["disabled"]))

    def test_layout_scroll_and_collapse(self):
        self.show()
        body = self.panel.frame.master.master
        canvas = body.master
        for i in range(2):
            self.app.scenes.current(i)
            self.app.scenes.event_generate("<<ComboboxSelected>>")
            self.wait()
            for width, height in ((640,420), (1100,760)):
                self.screen.place_configure(width=width, height=height)
                self.root.update()
                for row in self.panel.form.winfo_children():
                    for widget in row.winfo_children():
                        if isinstance(widget, (ui.ttk.Button, ui.ttk.Entry, ui.tk.Listbox)):
                            self.assertGreater(widget.winfo_width(), 20, str(widget))
                            self.assertGreaterEqual(widget.winfo_height(), widget.winfo_reqheight(), str(widget))
                canvas.yview_moveto(1)
                canvas.xview_moveto(1)
                self.root.update()
                self.assertEqual(body.winfo_height()+body.winfo_y(), canvas.winfo_height())
                self.assertEqual(body.winfo_width()+body.winfo_x(), canvas.winfo_width())
        self.app.toggle.invoke()
        self.root.update()
        self.assertFalse(self.panel.visible)
        self.assertEqual(self.app.open_model["text"], "打开原生设计")
        self.assertFalse(self.app.open_model.instate(["disabled"]))


if __name__ == "__main__":
    unittest.main()
