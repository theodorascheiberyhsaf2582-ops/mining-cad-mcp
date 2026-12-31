"""Offline CAD publication through the portable workbench. All sources are synthetic."""
import base64
from copy import deepcopy
import gzip
import hashlib
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT /= "src"
for mod in ("3dmine-control", "ventsim-control", "solidcraft-control", "hintcad-control", "mining-cad"):
    sys.path.insert(0, str(ROOT / "skills" / mod / "scripts"))

import cad_pit
import cad_plot as plot
import cad_sheet as cad
import desk_api
import desk_navigation as nav


def pit_model():
    """Minimal replacement surfaces with seven tiers and separate crest/toe seams."""
    layers = []

    def add(name, solids=(), paths=()):
        layers.append(dict(label=name, layer="L"+str(len(layers)), solids=solids, paths=paths))

    def tri(a, b, c):
        return [[a, b, c], [[0, 1, 2]]]

    ground = tri([0, 0, 125], [200, 0, 125], [0, 200, 125])
    for label in ("表土层", "缓坡草地", "山麓林地", "山脊"):
        add(label, [ground])
    add("地形等高线", paths=[[False, [[10, 12, 125], [150, 12, 125]]]])
    add("采场境界", paths=[[True, [*ground[0], ground[0][0]]]])
    platforms = []
    for i in range(1, 8):
        y, z = 12+i*10, 125-i*5
        a, b, c, d = [20, y, z], [94, y, z], [94, y+4, z-5], [20, y+4, z-5]
        add(f"第{i}级坡面", [([a, b, c, d], [[0, 1, 2], [0, 2, 3]])])
        platforms.extend((tri(a, b, [55, y-2, z]), tri(c, d, [55, y+6, z-5])))
    add("台阶平台", platforms)
    axis = [[15, 20, 120], [15, 100, 85]]
    add("螺旋坡道路基", [(axis, [])])
    add("连续中线", paths=[[False, axis]])
    for label in ("环坑路面", "两侧路缘", "连接道中线", "场区连接道", "连廊"):
        add(label)
    for j, label in enumerate(("坑底回车场", "东侧台坪", "露天料堆", "矿化带", "厂房与转运站", "双仓")):
        x = 8 + 14*j
        add(label, [tri([x, 105, 85], [x+8, 105, 85], [x, 112, 85])])
    return dict(version="青峰露天矿 · 全矿模型", layers=layers)


def mine_state():
    rows = []
    for i in range(4):
        rows.append(dict(airway_id=1+i, route="运输巷", start_node=i, end_node=i+1,
                         start_m=[50*i, 0, 80], end_m=[50*(i+1), 0, 80],
                         section_xy_mm=[[-1500, 0], [1500, 0], [1500, 2400], [-1500, 2400]],
                         u_axis=[0, 1, 0], v_axis=[0, 0, 1]))
    rows.append(dict(airway_id=5, start_m=[50, 0, 100], end_m=[50, 0, 120],
                     start_node=1, end_node=9, route="上方竖井"))
    return dict(session="教学巷道", revision="a"*64, no=2, state="clean", teaching=True,
                model=dict(segments=rows))


def road_data():
    rows, points = [], []
    for i in range(3):
        y = 50*i
        points.extend([0, y, i, -4, y, i-.1, 4, y, i-.1])
        rows.append([y, i*3, 1, 1, 1, 0, None, None, None, None])
    return dict(schema="mining-road-view/1", origin=[10000, 20000, 300], points=points,
                sections=rows, gaps=[], groups=[dict(key="surface", faces=[
                    1, 2, 4, 2, 5, 4, 4, 5, 7, 5, 8, 7])])


class _Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {k: str(self.root) for k in
                                 ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE")}))
        self.enterContext(patch.object(tempfile, "tempdir", str(self.root)))
        self.enterContext(patch.object(subprocess, "Popen", side_effect=AssertionError("No native process")))
        self.convert = self.enterContext(patch.object(plot, "dwg", side_effect=AssertionError("No DWG conversion")))
        self.work = self.root / "work"
        self.work.mkdir()
        self.out = self.work / "工作台导出"
        self.host = desk_api.Desk(self.work)
        self.addCleanup(self.host.close)
        self.pit = pit_model()
        self.mine = mine_state()
        self.road = road_data()
        self.project = "教学项目"
        self.workspace = nav.workspace_id(self.work)
        self.refs = dict(pit=dict(type="pit", name=self.project, pin="c"*64),
                         mine=dict(type="mine", name=self.mine["session"], pin=self.mine["revision"], airway=1),
                         road=dict(type="road", name="运输道路", pin="b"*64, index=1))
        self.home = dict(workspace_id=self.workspace,
                         projects=[dict(name=self.project, lesson="pit", view="bundle", modelStamp=self.refs["pit"]["pin"],
                                        sessions=[self.mine["session"]], roads=["运输道路"])],
                         sessions=[dict(session=self.mine["session"], revision=self.mine["revision"])],
                         roads=[dict(name="运输道路", sha256="b"*64)])
        self.enterContext(patch.object(self.host, "home", return_value=self.home))
        self.enterContext(patch.object(cad.S, "status", return_value=self.mine))
        self.enterContext(patch.object(cad.R, "Road", side_effect=self.road_reader))

    def road_reader(self):
        def open_road(work, name, digest):
            self.assertEqual((work, name, digest), (self.work, "运输道路", "b"*64))
            return dict(info=dict(sha256=digest, station_count=3, open_ends=len(self.road['gaps']),
                                  triangles=4, ground_checked=bool(self.road['gaps'])))
        return SimpleNamespace(open=open_road, data=gzip.compress(json.dumps(self.road).encode()))

    def args(self, kind="mine", **changes):
        return dict(dict(kind="cad_sheet", task="preview", workspace_id=self.workspace,
                         source=deepcopy(self.refs[kind]), project=self.project, page=0, mono=False), **changes)

    def call(self, args):
        if isinstance(args.get("source"), dict) and args["source"].get("type") == "pit":
            with patch.object(self.host, "request", return_value=self.pit):
                return self.host.export(args)
        return self.host.request("export", args)


class SheetRequests(_Fixture):
    def test_request_contract_and_stale_sources(self):
        for changes in (dict(page=True), dict(page=-1), dict(page=512), dict(mono=1),
                        dict(project="../mine"), dict(target="x"), dict(task="bundle"), dict(book=True),
                        dict(workspace_id="stale"), dict(project="other"), dict(source=None),
                        dict(source={}), dict(source=dict(type="unknown"))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call(self.args(**changes))
        for kind, changes in (("pit", dict(pin="f"*64)), ("pit", dict(pin="text")),
                              ("mine", dict(pin="d"*64)), ("mine", dict(airway=True)),
                              ("mine", dict(name="unknown")), ("road", dict(index=False)),
                              ("road", dict(pin="0"*64)), ("road", dict(path="input.dxf"))):
            with self.subTest(kind=kind, changes=changes), self.assertRaises(ValueError):
                self.call(self.args(kind, source=dict(self.refs[kind], **changes)))
        for changes in (dict(dwg=True, book=True), dict(ticket="invalid"), dict(dwg=1), dict(book=1)):
            args = self.args(task="publish", ticket="d"*64, book=False, dwg=False)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call(dict(args, **changes))
        self.assertFalse(self.out.exists())

    def test_unstable_or_unknown_mine_never_renders(self):
        for change in (dict(state="dirty"), dict(pending=True), dict(settling=True), dict(revision="c"*64)):
            with patch.dict(self.mine, change), self.assertRaises(ValueError):
                self.call(self.args())
        with self.assertRaises(ValueError):
            self.call(self.args(source=dict(self.refs["mine"], airway=999)))
        self.assertFalse(self.out.exists())

    def test_model_data_and_topology(self):
        features = cad_pit.extract_plan(self.pit)
        for kind in ("crest", "toe"):
            self.assertEqual([f["tier"] for f in features if f["kind"] == kind], list(range(1, 8)))
        rows = self.mine["model"]["segments"]
        self.assertEqual([r["airway_id"] for r in cad._drift_context(rows, rows[0])], [1, 2, 3])

    def test_road_profile_indices(self):
        self.assertEqual(cad._road_profile(self.road, 1)[1], [10000, 20050, 301])
        self.road["sections"][0][1] = len(self.road["points"])
        with self.assertRaises(ValueError):
            self.call(self.args("road"))


@unittest.skipUnless(find_spec("reportlab") and find_spec("PIL"), "Preview and PDF libraries are not installed")
class Publication(_Fixture):
    @classmethod
    def setUpClass(cls):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest("Install the portable font pack") from exc

    def preview(self, args, codes):
        result = self.call(args)
        self.assertEqual([row["code"] for row in result["pages"]], codes)
        png = base64.b64decode(result["preview"], validate=True)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertLessEqual(len(png), 130000)
        self.assertEqual(result["page"], args["page"])
        self.assertEqual(result["mono"], args["mono"])
        self.assertRegex(result["ticket"], "^[a-f0-9]{64}$")
        return dict(args, task="publish", ticket=result["ticket"], book=False, dwg=False)

    def publish(self, args, codes):
        result = self.call(args)
        self.assertEqual(result["pages"], len(codes))
        folder = Path(result["folder"])
        self.assertEqual(folder.parent, self.out)
        self.assertFalse(any(f.name.startswith(".cad-") for f in self.out.iterdir()))
        manifest = Path(result["manifest"])
        self.assertEqual(manifest.parent, folder)
        raw = manifest.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), result["manifest_sha256"])
        data = json.loads(raw)
        self.assertFalse(data["production_approval"])
        self.assertEqual(data["source"], args["source"])
        self.assertEqual(data["source_sha256"], result["source_sha256"])
        self.assertEqual(data["monochrome"], args["mono"])
        self.assertEqual(data["dwg_requested"], args["dwg"])
        self.assertEqual([p["code"] for p in data["sheets"]], codes)
        self.assertEqual(data["files"], {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                                        for f in folder.iterdir() if f != manifest})
        self.assertEqual(result["bytes"], sum(f.stat().st_size for f in folder.iterdir()))
        pdf = Path(result["pdf"])
        self.assertEqual(pdf, folder / data["pdf"])
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))
        if find_spec("pypdf"):
            from pypdf import PdfReader
            pages = PdfReader(pdf).pages
            self.assertEqual(len(pages), len(codes))
            for page in pages:
                self.assertAlmostEqual(float(page.mediabox.width)*25.4/72, 420, 2)
                self.assertAlmostEqual(float(page.mediabox.height)*25.4/72, 297, 2)
        for page in data["sheets"]:
            dxf = (folder / page["drawing"]).read_bytes()
            self.assertEqual(plot.compare(dxf), page["dxf"])
            self.assertGreater(page["dxf"]["types"]["TEXT"], 0)
            self.assertEqual(page["dxf"]["units"], "mm" if page["code"]=="RD-03" else "m")
        self.assertEqual(result["file"], None if args["book"] else str(folder/data["sheets"][0]["drawing"]))
        return result

    def test_seven_bench_plan_and_repeat_publication(self):
        request = self.preview(self.args("pit"), ["OP-01"])
        self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            self.call(dict(request, book=True))
        first = self.publish(request, ["OP-01"])
        raw = Path(first["file"]).read_bytes()
        second = self.publish(request, ["OP-01"])
        self.assertNotEqual(first["folder"], second["folder"])
        self.assertEqual(raw, Path(first["file"]).read_bytes())
        self.assertEqual(raw, Path(second["file"]).read_bytes())
        self.assertIn(b"BENCH_CREST", raw)
        self.assertIn(b"BENCH_TOE", raw)
        self.convert.assert_not_called()

    def assert_single_and_book(self, kind, codes, mark):
        pub = self.preview(self.args(kind, mono=True, page=1), codes)
        self.publish(dict(pub, book=True), codes)
        single = self.publish(pub, [codes[1]])
        raw = Path(single["file"]).read_bytes()
        self.assertIn(mark, raw)

    def test_underground_book(self):
        self.assert_single_and_book("mine", ["UG-02", "UG-01", "UG-03"], b"FOCUS_AXIS")

    def test_normal_profile_is_measurable_in_model_space(self):
        request = self.preview(self.args(page=2), ["UG-02", "UG-01", "UG-03"])
        result = self.publish(request, ["UG-03"])
        raw = Path(result['file']).read_bytes()
        items = [p for style, p in plot._records(raw)[0].values() if style[:2] == ('SECTION_PROFILE','LWPOLYLINE')]
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0]), 8)
        for value, expected in zip(items[0], [-1.5,1.5,1.5,-1.5,0.,0.,2.4,2.4]):
            self.assertAlmostEqual(value, expected, places=8)
        page = json.loads(Path(result['manifest']).read_bytes())['sheets'][0]
        self.assertAlmostEqual(page['normal_section']['area_m2'], 7.2)
        self.assertAlmostEqual(page['normal_section']['perimeter_m'], 10.8)
        self.assertEqual(page['normal_section']['axes'], ['U','V'])
        self.assertEqual(page['airway'], 1)
        bundle = self.publish(dict(request,book=True), ["UG-02", "UG-01", "UG-03"])
        for page in json.loads(Path(bundle['manifest']).read_bytes())['sheets'][:2]:
            self.assertEqual(page['measure_section_on'], 'UG-03')
            self.assertEqual(page['inset_scale_denominator'], 60)

    def test_no_section_is_invented_when_contour_missing(self):
        self.mine['model']['segments'][0].pop('section_xy_mm')
        self.preview(self.args(), ["UG-02","UG-01"])
        self.assertIsNone(cad.normal_sheet(self.mine, 1))
        with self.assertRaises(ValueError):
            self.call(self.args(page=2))

    def test_shared_xy_different_level_and_id_are_not_junctions(self):
        rows=self.mine["model"]["segments"][:3]
        self.mine["model"]["segments"]=rows
        for node,z in [(60,110),(2,110),(60,80),(None,80),(2,80)]:
            rows[2].update(start_m=[100,0,z],end_m=[150,0,z],start_node=node,end_node=61)
            sheet=cad.mine_sheet(self.mine,1,False)
            raw=plot.dxf(sheet)
            points=sorted((round(p[0],6),round(p[1],6)) for style,p in plot._records(raw)[0].values()
                          if style[0]=='JUNCTION')
            expect=[(50,0),(100,0)] if node==2 and z==80 else [(50,0)]
            self.assertEqual(points,expect)

    def test_minor_elevations_keep_separate_ticks(self):
        for i in range(3):
            self.road["points"][9*i+2]=.001*i
        data,summary=cad._road_model(self.work,self.refs["road"]["name"],self.refs["road"]["pin"])
        sheet=cad.road_sheet(data,summary,'教学道路','b'*64,0)
        marks=[op["value"] for op in sheet["ops"] if op["layer"]=="PROFILE_TEXT"][::2]
        self.assertEqual(len(set(marks)),5)
        profile=next(op["xy"] for op in sheet["ops"] if op["layer"]=="PROFILE_TRACE")
        self.assertLess(abs(profile[-1][1]-profile[0][1]),.15)

    def test_centre_reading_is_measured_independently_of_endpoints(self):
        for design, ground, expected in [(301, 336.185, "+35.185"), (301, 280.25, "-20.750"),
                                          (301, 300.9999, "0.000")]:
            data = road_data()
            data["check"] = {"ground_checked": True, "station_count": 3}
            data["gaps"] = [[50, "right", 3.834]]
            data["sections"][1][6:] = [[[0, ground], [-4, 300.9]], [[0, ground], [4, 304.734]], 0., 3.834]
            original = deepcopy(data)
            sheet = cad.cross_sheet(data, "教学道路", "a"*64, 1)
            values = [o["value"] for o in sheet["ops"] if o["layer"] == "TABLE_TEXT"]
            self.assertIn(f"{design:.3f}", values)
            self.assertIn(f"{ground:.3f}", values)
            self.assertEqual(values[values.index("中桩高差 / m")+1], expected)
            self.assertIn("+3.834", values)
            self.assertIn("中桩 ΔZ "+expected+" m", sheet["detail"])
            self.assertEqual(sheet["cross"]["status"], ["已对照", "待核"])
            layers = {o["layer"] for o in sheet["ops"]}
            self.assertEqual("CENTER_GROUND" in layers, expected != "0.000")
            self.assertEqual("CENTER_DIFFERENCE" in layers, expected != "0.000")
            self.assertEqual(data, original)

    def test_missing_oblique_or_unverified_centres_are_not_reconstructed(self):
        for left, right, verified, count in [
                ([], [[0, 303]], True, 3), ([[0, 303]], [], True, 3),
                ([[0, 303]], [[0, 303.000001]], True, 3),
                ([[-.00001, 303]], [[0, 303]], True, 3),
                ([[0, 303]], [[0, 303]], False, 3),
                ([[0, 303]], [[0, 303]], True, 2)]:
            data = road_data()
            data["check"] = {"ground_checked": verified, "station_count": count}
            data["sections"][1][6:] = [left, right, .1, .2]
            sheet = cad.cross_sheet(data, "教学道路", "b"*64, 1, series=True)
            self.assertIn("中桩 ΔZ 缺测", sheet["detail"])
            self.assertEqual(sheet["code"], "RD-02-0002")
            self.assertFalse(any(o["layer"] in {"CENTER_DIFFERENCE", "CENTER_GROUND", "CENTER_READING"}
                                 for o in sheet["ops"]))
            self.assertEqual(sheet["cross"]["gaps"], [.1, .2])

    def test_centre_badges_yield_to_protected_lines_and_dimensions(self):
        h = cad.Sheet("RD-02", "横断面", "教学道路", "b"*64, "道路", True)
        h.extent = (40, 50, 270, 240)
        original = len(h.ops)
        args = (h, 140, 65, 210, "中桩 ΔZ +16.234 m")
        self.assertFalse(cad._centre_note(h, 140, 65, 81, "短间距"))
        h.protect([(140, 60), (140, 225)], 1.)
        self.assertFalse(cad._centre_note(*args))
        h.obstacles.clear()
        h.blocked.append((120, 60, 160, 225))
        self.assertFalse(cad._centre_note(*args))
        self.assertEqual(len(h.ops), original)
        h.blocked.clear()
        self.assertTrue(cad._centre_note(*args))
        self.assertEqual([o["layer"] for o in h.ops[-2:]], ["LABEL_BOX", "CENTER_READING"])
        self.assertEqual(h.ops[-1]["value"], args[-1])

    def test_station_cursor_matches_real_book_order(self):
        values = [[0, "right", .03], [100, "left", -.02], [0, "left", .41]]
        self.road["sections"][0][8:10] = [.41, .03]
        self.road["sections"][2][8:10] = [-.02, None]
        self.road["gaps"] = values
        road = self.refs["road"]
        with patch.object(cad, "BATCH_SIZE", 1):
            for page in (0, 1, 2):
                result = self.call(self.args("road", page=page))
                cursor = result["road_position"]
                self.assertEqual((cursor["index"], cursor["station"], cursor["label"]), (1, 50, "K0+050.000"))
                self.assertIsNone(cursor["current"])
                self.assertEqual(result["pending_book"]["total"], 2)
                self.assertNotIn("position", result["pending_book"])
                for name, batch, index in (("before", 0, 0), ("after", 1, 2)):
                    marker = cursor[name]
                    self.assertEqual((marker["batch"], marker["page"], marker["index"]), (batch, 0, index))
                    ref = dict(road, batch=marker["batch"])
                    ref.pop("index")
                    book = self.call(self.args("road", source=ref, page=marker["page"]))
                    self.assertEqual(book["road_position"], {k: marker[k] for k in ("index", "label", "station")})
                    self.assertEqual(book["pages"][0]["code"], "RD-02-"+str(index+1).zfill(4))
                    self.assertNotIn("position", book["pending_book"])
            current = self.call(self.args("road", source=dict(road, index=2)))["road_position"]
            self.assertEqual(current["current"], cursor["after"])
            self.assertIsNone(current["after"])
        self.assertFalse(self.out.exists())

    def test_station_cursor_boundary_and_duplicate_rounded_labels(self):
        data = dict(sections=[[float(i)] for i in range(104)])
        data["sections"][49][0] = 49.0001
        data["sections"][50][0] = 49.0004
        ids = list(range(103))
        left = cad._road_position(data, ids, 49)
        right = cad._road_position(data, ids, 50)
        self.assertEqual(left["after"], right["current"])
        self.assertEqual(left["current"], right["before"])
        self.assertEqual(left["label"], right["label"])
        self.assertNotEqual(left["station"], right["station"])
        self.assertEqual((left["current"]["batch"], left["current"]["page"]), (0, 49))
        self.assertEqual((right["current"]["batch"], right["current"]["page"]), (1, 0))
        last = cad._road_position(data, ids, 103)
        self.assertIsNone(last["current"])
        self.assertIsNone(last["after"])
        self.assertEqual((last["before"]["batch"], last["before"]["page"]), (2, 2))
        blank = cad._road_position(data, [], 0)
        self.assertTrue(all(blank[k] is None for k in ("current", "before", "after")))

    def test_road_review_book_has_one_row_per_station(self):
        import csv
        ref = dict(self.refs["road"], batch=0)
        ref.pop("index")
        sel = self.args("road", source=ref)
        with self.assertRaises(ValueError):
            self.call(sel)
        self.road["sections"][0][8:10] = [.41, -.02]
        self.road["sections"][2][8:10] = [None, .016]
        self.road["gaps"] = [[100, "right", .016], [0, "left", .41], [0, "right", -.02],
                             [100, "left", None]]
        for change in (dict(batch=True), dict(batch=-1), dict(batch=1), dict(index=0)):
            with self.assertRaises(ValueError):
                self.call(dict(sel, source=dict(ref, **change)))
        codes = ["RD-02-0001", "RD-02-0003"]
        a = self.preview(sel, codes)
        with self.assertRaises(ValueError):
            self.call(dict(a, source=self.refs["road"]))
        with patch.object(cad, "BATCH_SIZE", 1):
            view = self.call(dict(sel, source=dict(ref, batch=1)))
            self.assertEqual(view["pages"][0]["code"], codes[1])
            self.assertEqual(view["pending_book"]["total"], 2)
            self.assertEqual(view["pending_book"]["volumes"], 2)
            with self.assertRaises(ValueError):
                self.call(a)
        result = self.publish(dict(a, book=True), codes)
        data = Path(result["csv"]).read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(data.decode("utf-8-sig").splitlines()))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(len(row) == 13 for row in rows))
        self.assertEqual([r[1] for r in rows[1:]], codes)
        self.assertEqual([float(r[4]) for r in rows[1:]], [0, 100])
        self.assertEqual(rows[1][8:12], ["待核", "0.41", "待核", "-0.02"])
        self.assertEqual(rows[2][8:12], ["缺地面", "", "待核", "0.016"])
        folder = Path(result["folder"])
        self.assertTrue(all((folder / r[-1]).is_file() for r in rows[1:]))

    def test_road_book(self):
        self.assert_single_and_book("road", ["RD-01", "RD-02", "RD-03"], b"DESIGN_LINE")

    def test_recomputed_ticket_binds_geometry_options_and_workspace(self):
        pub = self.preview(self.args(), ["UG-02", "UG-01", "UG-03"])
        for edit in (dict(ticket="0"*64), dict(mono=True), dict(page=1),
                     dict(source=dict(pub["source"], airway=2))):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.call(dict(pub, **edit))
        self.mine["model"]["segments"][0]["start_m"][0] += 2
        with self.assertRaises(ValueError):
            self.call(pub)
        self.host.work = self.root / "second"
        with self.assertRaises(ValueError):
            self.call(pub)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.host.work.exists())

    def test_workspace_switch_or_revision_change_during_write_discards_files(self):
        pub = self.preview(self.args(), ["UG-02", "UG-01", "UG-03"])
        render = plot.pdf

        def switch(*args):
            raw = render(*args)
            self.host.work = self.root / "second"
            return raw

        with patch.object(plot, "pdf", side_effect=switch), self.assertRaises(ValueError):
            self.call(pub)
        self.assertFalse(self.host.work.exists())
        self.assertEqual(list(self.out.iterdir()), [])
        self.host.work = self.work

        def revise(*args):
            raw = render(*args)
            self.mine["revision"] = "2"*64
            return raw

        with patch.object(plot, "pdf", side_effect=revise), self.assertRaises(ValueError):
            self.call(pub)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_duplicate_road_owner_blocks_preview_and_mid_export_changes(self):
        pub = self.preview(self.args("road"), ["RD-01", "RD-02", "RD-03"])
        duplicate = dict(name="Other", roads=["运输道路"])
        render = plot.pdf

        def claim(*args):
            data = render(*args)
            self.home["projects"].append(duplicate)
            return data

        with patch.object(plot, "pdf", side_effect=claim), self.assertRaisesRegex(ValueError, "唯一项目"):
            self.call(pub)
        self.assertEqual(list(self.out.iterdir()), [])
        with self.assertRaisesRegex(ValueError, "唯一项目"):
            self.call(self.args("road"))
        self.home["projects"].remove(duplicate)
        self.home["roads"].append(dict(self.home["roads"][0]))
        with self.assertRaisesRegex(ValueError, "唯一项目"):
            self.call(self.args("road"))

    def test_dxf_review_line_limit_preserves_files_without_offering_broken_archive(self):
        pub = self.preview(self.args("road", page=2), ["RD-01", "RD-02", "RD-03"])
        audit = dict(entities=2000)
        for count, separator in [(159998, b"\r\n"), (160000, b"\r\n"), (160002, b"\n")]:
            raw = (b"0"+separator+b"TAG"+separator)*(count//2-1)+b"0"+separator+b"EOF"+separator
            with self.subTest(lines=count), patch.object(plot,"dxf",return_value=raw), \
                    patch.object(plot,"compare",return_value=audit):
                result = self.call(dict(pub, zip=True))
                self.assertEqual(result["review_oversize"],count >= 160000)
                self.assertEqual(bool(result["zip_warning"]),count >= 160000)
                self.assertEqual(bool(result["zip"]),count < 160000)
                self.assertEqual(Path(result["file"]).read_bytes(), raw)
                self.assertTrue(Path(result["pdf"]).is_file())

    def test_partial_or_unverified_road_output_is_not_published(self):
        pub = self.preview(self.args("road"), ["RD-01", "RD-02", "RD-03"])
        with patch.object(plot, "pdf", side_effect=OSError("mocked write failure")), self.assertRaises(OSError):
            self.call(pub)
        self.assertEqual(list(self.out.iterdir()), [])
        with patch.object(cad.S, "tree", return_value={}), self.assertRaises(ValueError):
            self.call(pub)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_unavailable_road_dwg_leaves_checked_dxf_and_pdf_only(self):
        pub = self.preview(self.args("road", page=1), ["RD-01", "RD-02", "RD-03"])
        self.convert.side_effect = subprocess.TimeoutExpired("mocked", 1)
        result = self.publish(dict(pub, dwg=True), ["RD-02"])
        self.convert.assert_called_once()
        self.assertFalse(result["dwg_verified"])
        self.assertIsNone(result["dwg"])
        self.assertIn("DWG", result["warning"])
        folder = Path(result["folder"])
        self.assertEqual(sorted(f.suffix for f in folder.iterdir()), [".dxf", ".json", ".pdf"])


if __name__ == "__main__":
    unittest.main()
