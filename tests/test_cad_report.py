"""Report CAD pages, using generated design SVGs and a disposable teaching handoff."""
import base64
import hashlib
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT /= "src"
for skill in ("3dmine-control", "solidcraft-control", "ventsim-control", "hintcad-control", "mining-cad"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import cad_report as C
import cad_sheet as host
import design_geometry as geo


def open_model():
    model = geo.Model(dict(
        mode="open", name="教学图", crs="教学平面", z_datum="教学高程",
        boundary=[[0, 0], [500, 0], [500, 500], [0, 500]], zmin=0, zmax=100,
        blocks=[dict(id="A", x=250, y=250, z=15, dx=15, dy=15, dz=10, material="ore", grade_pct=12)],
        open=dict(bottom=[[200, 200], [300, 200], [300, 300], [200, 300]], floor_z=10,
                  height=10, benches=2, berm=3, face_deg=60, road=[[30, 50, 10], [350, 40, 28]],
                  road_width=6, max_grade_pct=10,
                  terrain=dict(vertices=[[0, 0, 25], [500, 0, 25], [500, 500, 25], [0, 500, 25]],
                               triangles=[[0, 1, 2], [0, 2, 3]]))))
    rings = model.open_pit()
    model.choose()
    model.section(rings)
    return model


class SourceFormat(unittest.TestCase):
    def test_synthetic_open_pit_uses_original_svg_generator(self):
        model = open_model()
        layers = set()
        examples = [("P01", {}), ("A–A′", dict(section=True)), ("B01", dict(plane=model.units[0])),
                    ("M00", dict(section=True, detail=True)), ("M01", dict(plane=15, detail=True))]
        for code, args in examples:
            raw = geo.plot(model, code=code, **args).encode("utf8")
            sheet = C._sheet(raw, code, "open", [120000, 500000])
            layers.update(op["layer"] for op in sheet["ops"])
            self.assertEqual(len(sheet["ops"]), len(ET.fromstring(raw)[0]) + 2)
        self.assertFalse({"PIT", "TOE", "CREST", "SLOPE", "BOUNDARY", "TERRAIN", "CUT", "ROAD"} - layers)

    def test_only_the_exact_svg_dialect_and_bounded_geometry(self):
        # Obtain a genuine frame without depending on a saved report.
        model = open_model()
        raw = geo.plot(model).encode("utf8")
        for before, after in [(b"<svg ", b"<!DOCTYPE svg><svg "),
                              (b"<rect ", b"<rect onload='x' "),
                              (b"<rect ", b"<image "),
                              (b'width="420mm"', b'width="594mm"'),
                              (b'width="1392"', b'width="1440"'),
                              (b'>P01<', b'>M01<'),
                              (b'M24 146H1416', b'M24 146Q1416'),
                              (b'font-size="33"', b'font-size="NaN"')]:
            with self.subTest(after=after), self.assertRaises(ValueError):
                self.assertIn(before, raw)
                C._sheet(raw.replace(before, after, 1), "P01", "open", [10000, 10000])
        for limits in ([2, 10000], [10000, 2]):
            with self.assertRaises(ValueError):
                C._sheet(raw, "P01", "open", limits)

    def test_reject_unexpected_names_or_gaps(self):
        names = ["plan.svg", "section.svg", "planes/L01.svg",
                 "detail/00-block-section.svg", "detail/01-block-plane.svg"]
        codes = [host._drawing_code(Path(name)) for name in names]
        self.assertEqual(codes, ["P01", "A–A′", "L01", "M00", "M01"])
        for bad in ("x/y.svg", "detail/../folder.svg", "extras.svg", "detail/00-block-plane.svg"):
            with self.assertRaises(ValueError):
                host._drawing_code(Path(bad))
        rows = [(code, b"<svg/>") for code in codes]
        with patch.object(C, "_sheet", side_effect=lambda raw, code, mode, budget: code):
            self.assertEqual(C.read_sheets(reversed(rows)), codes)
            for bad in ("L08", "M03", "M01", "B01", "unknown"):
                with self.assertRaises(ValueError):
                    C.read_sheets(rows + [(bad, b"<svg/>")])

    def test_decoder_needs_no_project_or_file_handle(self):
        codes = ["P01", "A–A′", "B01", "M00", "M01"]
        many = [(code, b"S") for code in codes]
        with patch.object(Path, "open", side_effect=AssertionError("unexpected disk access")):
            with patch.object(C, "_sheet", side_effect=lambda raw, code, mode, budget: mode):
                self.assertEqual(C.read_sheets(many), ["open"]*5)
            with self.assertRaises(ValueError):
                C.read_sheets(many + [("B02", Path("outside.svg"))])


@unittest.skipUnless(find_spec("docx"), "The bundled Word library is required to create the teaching report")
class PinnedReport(unittest.TestCase):
    project = "教学验证"

    @classmethod
    def setUpClass(cls):
        import desk_linxi
        import native_project
        import report_chain

        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.enterClassContext(patch.dict(os.environ, {name: str(root) for name in
                                  ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE")}))
        cls.enterClassContext(patch.object(tempfile, "tempdir", str(root)))
        cls.enterClassContext(patch.object(native_project, "open_model", side_effect=AssertionError))
        cls.work = root / "work"
        sample = desk_linxi.create(cls.work)
        args = dict(project=cls.project, report=sample["combined"], combined=True, basic=True)
        preview = report_chain.preview(cls.work, **args)
        built = report_chain.build(cls.work, dict(args, input_sha256=preview["input_sha256"]))
        cls.enterClassContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        cls.pin = built["report"]["baseline_sha256"]
        cls.folder = cls.work / cls.project
        cls.drawing = cls.folder / Path(host.L.GEO).parent / "plan.svg"

    def test_order_coordinates_and_colours(self):
        pages = C.read_sheets(host._review_drawings(self.work, self.project, self.pin))
        self.assertEqual([s["code"] for s in pages],
                         ["P01", "A–A′", "L01", "L02", "L03", "L04", "M00", "M01", "M02", "M03"])
        for page in pages:
            self.assertTrue(any(op.get("value") == page["title"] for op in page["ops"]))
            self.assertTrue(any("非施工图" in op.get("value", "") for op in page["ops"]))
            for op in page["ops"]:
                self.assertRegex(op["layer"], r"^[A-Z_]{1,31}$")
                points = op["xy"] if op["type"] == "path" else [(op["x"], op["y"])]
                self.assertTrue(all(0 <= x <= 420 and 0 <= y <= 297 for x, y in points))
                for key in ("fill", "color"):
                    if op.get(key):
                        self.assertRegex(op[key], r"^#[0-9A-F]{6}$")
        ops = pages[0]["ops"]
        self.assertEqual({op["type"] for op in ops}, {"text", "path", "circle"})
        self.assertEqual(ops[0]["layer"], "PAPER")
        self.assertEqual(ops[1]["xy"][0], (7., 7.))
        title = next(op for op in ops if op.get("value") == pages[0]["title"])
        self.assertAlmostEqual(title["x"], 51*420/1440)
        self.assertAlmostEqual(title["y"], 79*420/1440)
        self.assertAlmostEqual(title["size"], 33*420/1440)
        self.assertEqual((title["align"], title["bold"]), ("start", True))
        axis = next(op for op in ops if op["layer"] == "SECTION_AXIS")
        self.assertEqual(axis["dash"], [n*(420/1440) for n in (12, 4, 2, 4)])
        stope = next(op for op in ops if op["layer"] == "STOPE")
        self.assertTrue(stope["closed"])
        self.assertEqual((stope["fill"], stope["color"]), ("#E8F2F1", "#177D77"))

    @unittest.skipUnless(find_spec("reportlab") and find_spec("PIL"), "Preview and PDF libraries are not installed")
    def test_preview_and_publish_verified_report_book(self):
        import cad_plot as plot
        import desk_api
        import desk_navigation as nav

        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest("Install the portable font pack") from exc
        convert = self.enterContext(patch.object(plot, "dwg", side_effect=AssertionError("No native conversion")))
        host = desk_api.Desk(self.work)
        self.addCleanup(host.close)
        source = dict(type="report", name=self.project, pin=self.pin)
        args = dict(kind="cad_sheet", task="preview", workspace_id=nav.workspace_id(self.work),
                    project=self.project, source=source, page=1, mono=False)
        codes = ["P01", "A–A′", "L01", "L02", "L03", "L04", "M00", "M01", "M02", "M03"]
        with self.assertRaises(ValueError):
            host.request("export", dict(args, source=dict(source, pin="0"*64)))
        view = host.request("export", args)
        self.assertEqual(view["source_sha256"], self.pin)
        self.assertEqual([page["code"] for page in view["pages"]], codes)
        self.assertTrue(base64.b64decode(view["preview"], validate=True).startswith(b"\x89PNG\r\n\x1a\n"))
        request = dict(args, task="publish", ticket=view["ticket"], dwg=False, book=True)
        with self.assertRaises(ValueError):
            host.request("export", dict(request, page=2))
        published = host.request("export", request)
        self.assertEqual(published["pages"], len(codes))
        self.assertIsNone(published["file"])
        folder = Path(published["folder"])
        self.assertEqual(folder.parent, self.work / "工作台导出")
        manifest = json.loads(Path(published["manifest"]).read_bytes())
        self.assertEqual(manifest["source"], source)
        self.assertEqual(manifest["source_sha256"], self.pin)
        self.assertEqual([page["code"] for page in manifest["sheets"]], codes)
        for row in manifest["sheets"]:
            raw = (folder / row["drawing"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), manifest["files"][row["drawing"]])
            self.assertEqual(row["dxf"], plot.compare(raw))
            self.assertEqual(row["dxf"]["units"], "mm")
            self.assertGreater(row["dxf"]["types"]["TEXT"], 0)
        pdf = Path(published["pdf"])
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))
        if find_spec("pypdf"):
            from pypdf import PdfReader
            self.assertEqual(len(PdfReader(pdf).pages), len(codes))
        convert.assert_not_called()
        self.assertEqual(host.request("export", args)["ticket"], view["ticket"])
        before = set(folder.parent.iterdir())
        raw = self.drawing.read_bytes()
        self.addCleanup(self.drawing.write_bytes, raw)
        self.drawing.write_bytes(raw + b"\n")
        with self.assertRaises(ValueError):
            host.request("export", request)
        self.assertEqual(set(folder.parent.iterdir()), before)

    def test_invalid_identity_and_file_change_after_check(self):
        for name, pin in ((self.project, "0"*64), (self.project, None),
                          (self.project, self.pin+" "), ("../"+self.project, self.pin)):
            with self.assertRaises(ValueError):
                C.read_sheets(host._review_drawings(self.work, name, pin))
        expected = hashlib.sha256(self.drawing.read_bytes()).hexdigest()
        with patch.object(Path, "open", return_value=io.BytesIO(b"<svg/>")):
            with self.assertRaisesRegex(ValueError, "与移交记录不符"):
                host._checked_drawing(self.drawing, 24*C._MIB, expected)

    def test_modified_sheet_is_rejected_before_parsing(self):
        raw = self.drawing.read_bytes()
        self.addCleanup(self.drawing.write_bytes, raw)
        self.drawing.write_bytes(raw+b"\n")
        with patch.object(C, "_sheet", side_effect=AssertionError), self.assertRaises(ValueError):
            C.read_sheets(host._review_drawings(self.work, self.project, self.pin))


if __name__ == "__main__":
    unittest.main()
