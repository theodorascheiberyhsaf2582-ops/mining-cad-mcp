"""Synthetic V06 H returns. No original classroom files are embedded here."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "3dmine-control" / "scripts"))

import practice
import practice_returns
import native_geometry


def contours():
    rows = ["课堂作业.3ds, 3DMine String File", "file_version=3DMine_2009",
            "1,7,0,1.00,1.00,0.00,0,0.5,0,Continuous,CONTOUR", "0,0,0,0,0,0,0,0,"]
    for i in (2, 0, 4, 3, 1):
        for j in (range(5) if i % 2 else range(4, -1, -1)):
            rows.append(f"1,{j*15:.5f},{i*20:.5f},{100+i*5:.5f},")
        rows.append("0,0.000,0.000,0.000,-1,CONTINUOUS,1.00,0.000,1.00,0.41,0.71")
    return rows


def export(rows):
    return ("\r\n".join(rows)+"\r\n").encode("gbk")


class HReturnTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.home / "课堂作业.3DS"

    def grade(self, data):
        self.path.write_bytes(data)
        return practice_returns.check("V06", self.path)["ok"]

    def test_limited_to_v06_and_separate_from_workbench(self):
        data = export(contours())
        self.assertTrue(self.grade(data))
        self.assertEqual(data, self.path.read_bytes())
        with self.assertRaises(ValueError):
            native_geometry._read_strings(data)
        for code in set(practice_returns.RULES) - {"V06"}:
            with self.subTest(code=code), self.assertRaises(ValueError):
                practice_returns.check(code, self.path)
        self.assertIn("3DS", practice.card("V06")["file_rule"])
        self.assertEqual({c for c in practice.RULES if ".3ds" in practice.return_types(c)[1]}, {"V06"})
        self.assertEqual(practice.RULES["V06"], "五条已赋高程的等高线 DXF")

    def test_strict_header_style_numeric_fields_and_framing(self):
        rows = contours()
        for j, bad in [
            (0, "prefix,"+rows[0]), (0, rows[0]+"\x00"), (1, "file_version=3DMine_2010"),
            (2, rows[2]+",extra"), (2, rows[2].lower()), (3, rows[3]+"0"),
            (4, "2"+rows[4][1:]), (4, rows[4]+"extra"), (4, rows[4]+","),
            (4, rows[4].replace("60.00000", "NaN")), (4, rows[4].replace("60.00000", "6e1")),
            (4, rows[4].replace("60.00000", "60.0000001")), (9, rows[9]+",extra"),
            (9, rows[9].replace("0.41", "0.40")), (9, native_geometry._END_LINE),
            (9, native_geometry._END_POINT), (33, rows[33]+"\n")]:
            with self.subTest(row=j, bad=bad):
                self.assertFalse(self.grade(export(rows[:j]+[bad]+rows[j+1:])))
        data = export(rows)
        for broken in (data[:-1], data+b"\r\n", data+b"\x00", data+b" " * 4096,
                       b"\xff"+data, data.replace(b"\r\n", b"\n"), export(rows+rows[4:10])):
            self.assertFalse(self.grade(broken))

    def test_geometry_is_checked_after_format(self):
        rows = contours()
        for j in range(4, 34, 6):
            for k in range(j, j+5):
                wrong = rows.copy()
                wrong[k] = rows[k][:-2]+"1,"
                with self.subTest(vertex=k):
                    self.assertFalse(self.grade(export(wrong)))
        for bad in [rows[:4]+rows[10:16]+rows[10:], rows[:4]+[rows[5],rows[4]]+rows[6:],
                    rows[:4]+[rows[10]]+rows[5:], rows[:4]+[rows[5]]+rows[5:]]:
            self.assertFalse(self.grade(export(bad)))

    def test_submit_recheck_and_ambiguous_folder(self):
        work = practice.begin("V06", self.home)
        self.path = work / "提交" / self.path.name
        data = export(contours())
        self.path.write_bytes(data)
        selected = practice.find_return("V06", work)
        self.assertEqual(selected, self.path)
        proof = practice.submit("V06", self.home, ["5", "110", "120"], selected)
        self.assertEqual(proof["status"], "双项通过")
        self.path.write_bytes(data+b"\r\n")
        self.assertEqual(practice.latest(work)["status"], "待复核")
        self.path.write_bytes(data)
        self.assertEqual(practice.latest(work)["status"], "双项通过")
        self.path.with_suffix(".dxf").write_bytes(b"another candidate")
        with self.assertRaises(ValueError):
            practice.find_return("V06", work)


if __name__ == "__main__":
    unittest.main()
