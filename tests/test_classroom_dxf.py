"""Geometry grading rejects ambiguous DXF data while allowing real vertex sequences."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
for skill in ("3dmine-control", "ventsim-control", "mining-cad", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import practice_geometry
import practice_returns


class ClassroomTests(unittest.TestCase):
    def grade(self, fields, entity="LINE"):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "class.dxf"
            tags = [(0, "SECTION"), (2, "ENTITIES"), (0, entity), (8, "TEST"),
                    *fields, (0, "ENDSEC"), (0, "EOF")]
            p.write_text("".join(f"{k}\n{v}\n" for k, v in tags), "ascii")
            return practice_geometry.check("V02", p)

    def test_conflicting_line_endpoints_and_extra_depth(self):
        line = [(10,310), (20,220), (30,0), (11,470), (21,340), (31,0)]
        self.assertTrue(self.grade(line)["ok"])
        self.assertTrue(self.grade(line+[(39,0)])["ok"])
        for value in [(11,-1), (21,-1), (31,-1), (39,2), (39,"1e-500"),
                      (39,"NaN"), (38,1), (8,"OTHER"), (32,0), (43,-2)]:
            with self.subTest(value=value):
                self.assertFalse(self.grade([value] + line)["ok"])

    def test_lightweight_polyline_keeps_vertex_pairs(self):
        pts = [(90,2), (10,310), (20,220), (42,0), (10,470), (20,340), (42,0)]
        self.assertTrue(self.grade(pts,"LWPOLYLINE")["ok"])
        for extra in [(30,1), (39,1), (42,1), (10,470), (90,2)]:
            with self.subTest(extra=extra):
                self.assertFalse(self.grade(pts+[extra],"LWPOLYLINE")["ok"])

    def test_incomplete_face_and_bad_vertex(self):
        for typ, record in (("3DFACE", [(23,0), (33,0)]), ("VERTEX", [(42,0),(42,0)]),
                            ("POINT", [(30,0), (30,1)]), ("VERTEX", [(71,1), (71,2)])):
            with self.subTest(typ=typ, record=record), self.assertRaises(ValueError):
                practice_returns._fields(typ, [(k, str(v)) for k, v in record])


if __name__ == "__main__":
    unittest.main()
