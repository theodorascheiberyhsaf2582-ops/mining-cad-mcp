"""Tests run in a withdrawn Tk root with mock input and a private event name."""
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import window as w

p = w.p


@unittest.skipUnless(os.name == "nt","Session event is specific to Windows.")
class Events(unittest.TestCase):
    def test_repeated_activation_is_coalesced_and_released(self):
        tag = str(uuid4())
        first = w.Activation(tag)
        try:
            self.assertTrue(first.owner)
            self.assertFalse(first.raised())
            for _ in range(20):
                client = w.Activation(tag)
                try:
                    self.assertFalse(client.owner)
                finally:
                    client.close()
            self.assertTrue(first.raised())
            self.assertFalse(first.raised())
        finally:
            first.close()
        fresh = w.Activation(tag)
        try:
            self.assertTrue(fresh.owner)
        finally:
            fresh.close()


class PrinterWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = root = tk.Tk()
        root.withdraw()
        cls.errors = []
        root.report_callback_exception = lambda *args: cls.errors.append(str(args[1])[:120])
        with patch.object(root,"clipboard_get",side_effect=AssertionError("Clipboard at startup")):
            cls.win = w.Window(root)
            root.update_idletasks()
            assert cls.win.doc is None and str(cls.win.save["state"])=="disabled"
            assert not root.winfo_ismapped()

    @classmethod
    def tearDownClass(cls):
        assert not cls.root.winfo_ismapped()
        cls.win.close()
        assert not cls.errors,cls.errors

    def test_copy_only_selected_pens(self):
        a = self.win
        a.accept(lambda:p.read(p.AI/"checks/UG-04.json"))
        rows = w.brief.visible(a.spec,False)
        names = [r["key"] for r in rows]
        with patch.object(self.root,"clipboard_clear") as clear, patch.object(self.root,"clipboard_append") as append:
            with patch.object(a.canvas,"focus_set"):
                for key in ["VENT_FORWARD","VENT_REVERSE","VENT_DOOR","VENT_DOOR"]:
                    a.toggle_row(SimpleNamespace(y=(names.index(key)+.5)*a.sc(52)))
            self.assertEqual(a.chosen,{"VENT_FORWARD","VENT_REVERSE"})
            clear.assert_not_called()
            a.copy.invoke()
            clear.assert_called_once()
            self.assertEqual(append.call_args.args[0].encode("utf8"),(p.HERE/"example-brief.json").read_bytes())
            self.assertIn("2 支",a.status["text"])
            a.reset_selection()
            self.assertFalse(a.chosen)
            a.copy.invoke()
            self.assertEqual(p.decode(append.call_args.args[0].encode("utf8"))["count"],len(rows))
            a.chosen.add("VENT_DOOR")
            a.issues.invoke()
            self.assertFalse(a.chosen)
            self.assertEqual(a.copy["text"],"复制笔样")
            a.accept(lambda:p.read(p.AI/"checks/RD-03.json"))
            a.issues.invoke()
            self.assertEqual(a.copy["state"],"disabled")
            self.assertEqual(a.save["state"],"normal")
            a.copy_pens()
            self.assertIn("剪贴板未变",a.status["text"])
            self.assertEqual(clear.call_count,2)
            self.assertEqual(append.call_count,2)

    def test_table_layout(self):
        a = self.win
        for label,key in w.INDEX.items():
            a.examples.set(label)
            a.sample()
            self.assertEqual(a.spec["sheet"],key)
            a.chosen.update(x["key"] for x in a.spec["samples"])
            for size in (783,896,1088,1350):
                width = a.sc(size)
                a.draw(SimpleNamespace(width=width))
                for c in (a.thead,a.canvas):
                    boxes = [(c.bbox(i),c.itemcget(i,"text")) for i in c.find_all() if c.type(i)=="text"]
                    for j,(b,t) in enumerate(boxes):
                        self.assertLessEqual(b[2],width,(key,t))
                        for z,u in boxes[j+1:]:
                            self.assertFalse(min(b[2],z[2])-max(b[0],z[0])>0 and
                                             min(b[3],z[3])-max(b[1],z[1])>1,(key,t,u))
            a.issues.invoke()
            self.root.update_idletasks()
            self.assertTrue(a.filter.get())
            self.assertFalse(self.root.winfo_ismapped())

    def test_paste_and_errors_retain_last_good_preview(self):
        a = self.win
        data = (p.AI/"checks/UG-04.json").read_text(encoding="utf8")
        with patch.object(self.root,"clipboard_get",return_value=data) as source:
            a.paste_button.invoke()
            source.assert_called_once()
        self.assertEqual(a.spec["sheet"],"UG-04")
        good = a.doc
        for text in ["", "bad", "a"*2097153, '{"mono":true}', '{"schema":"mining-cad-preset/1"}']:
            with patch.object(self.root,"clipboard_get",return_value=text):
                a.paste_button.invoke()
            self.assertIs(a.doc,good)
            self.assertIn("原记录未变",a.status.cget("text"))
        with patch.object(w.filedialog,"askopenfilename",return_value=""):
            a.open_button.invoke()
        self.assertIs(a.doc,good)
        self.assertFalse(self.root.winfo_ismapped())

    def test_output_is_fresh_and_bounded(self):
        a = self.win
        with TemporaryDirectory() as dest:
            with patch.object(w.filedialog,"askopenfilename",return_value=str(p.AI/"checks/RD-02.json")):
                a.open_button.invoke()
            self.assertEqual(a.spec["sheet"],"RD-02")
            a.issues.invoke()
            outputs = []
            first = None
            with patch.object(w.filedialog,"askdirectory",return_value=dest):
                for _ in range(2):
                    a.save.invoke()
                    self.assertIsNotNone(a.pending)
                    self.assertEqual(str(a.paste_button["state"]),"disabled")
                    self.assertEqual(str(a.copy["state"]),"disabled")
                    self.assertEqual(str(a.issues["state"]),"disabled")
                    self.assertFalse(a.accept(lambda: {}))
                    end = time.monotonic()+20
                    while a.pending is not None and time.monotonic()<end:
                        self.root.update()
                        time.sleep(.01)
                    self.assertIsNone(a.pending)
                    self.assertTrue(a.output)
                    folder,checksum = a.output
                    self.assertEqual(folder.parent.resolve(),Path(dest).resolve())
                    self.assertEqual(len(list(folder.iterdir())),5)
                    self.assertEqual(checksum,p.sha256((folder/"proof.pdf").read_bytes()).hexdigest())
                    self.assertEqual(p.read(folder/"proof.json")["sections"][0],a.spec)
                    with patch.object(os,"startfile",create=True) as op:
                        a.view.invoke()
                        op.assert_called_once()
                    (folder/"proof.pdf").write_bytes(b"changed for test")
                    with patch.object(os,"startfile",create=True) as op:
                        a.view.invoke()
                        op.assert_not_called()
                    outputs.append(folder)
                    if first is None:
                        first = folder
            self.assertNotEqual(*outputs)
            self.assertEqual((first/"proof.pdf").read_bytes(),b"changed for test")
            self.assertFalse(self.root.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
