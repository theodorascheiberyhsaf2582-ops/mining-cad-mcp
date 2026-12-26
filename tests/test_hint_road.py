"""Offline, synthetic data only. Run with the bundled Python -I -B -X utf8."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills/hintcad-control/scripts/hint_road.py").is_file():
    ROOT = ROOT / "src"
sys.path.insert(0, str(ROOT / "skills" / "hintcad-control" / "scripts"))
import hint_formats
import hint_road as bridge


def _fixture(root, *, terrain=True, narrow=False, gap=False):
    """Straight 12 m plan, 13 m spatial length. Ground rises to the left."""
    coords, sections, profiles, faces = [], [], [], []
    for layer, y in (("ROAD_AXIS",20), ("ROAD_LEFT",22), ("ROAD_RIGHT",18)):
        for i, x in enumerate((10,22),1):
            coords.append([layer,1,"开线",i,x,y,3 if i == 1 else 8])
    if terrain:
        for i,(x,y) in enumerate([(9,18),(23,18),(23,21 if narrow else 22),(9,21 if narrow else 22)],1):
            coords.append(["DTM",1,"网格顶点",i,x,y,10+(y-20)/4])
        faces = [["DTM",1,1,2,3],["DTM",2,1,3,4]]
    for i,s in enumerate([0,6,12],1):
        z = 3+5*s/12
        for j,y in enumerate((18,20,22),1):
            coords.append(["ROAD_XS",i,"开线",j,s+10,y,z])
        sections.append([i,s,s+10,20,z,4,0 if terrain else 4,None,None])
        for k in range(2):
            for j,y in enumerate((18+2*k,20+2*k),1):
                profiles.append(["横断",i,s,k+1,j,y-20,z,10+(y-20)/4 if terrain else None,None,
                                 s+10,y,1,None,None])
    for i,(a,b) in enumerate(((0,6),(6,12)),1):
        for j,s in enumerate((a,b),1):
            profiles.append(["纵断",None,None,i,j,s,3+5*s/12,
                             10 if terrain and not (gap and i == 2) else None,None,s+10,20,1,None,None])
    files = {}
    for name,heading,rows in (
        ("coordinates.csv","图层,对象号,几何,点序,东坐标_m,北坐标_m,标高_m",coords),
        ("sections.csv","section,station_m,center_e,center_n,center_z,span_m,missing_m,cut_m2,fill_m2",sections),
        ("profiles.csv","类型,横断编号,中线里程_m,分片,端点,横轴_m,平台Z_m,地形Z_m,理想坑面Z_m,E_m,N_m,平台面,地形面,坑壳面",profiles),
        ("faces.csv","图层,面序,顶点1,顶点2,顶点3",faces)
    ):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(heading.split(","))
        writer.writerows(rows)
        blob = stream.getvalue().encode("utf-8-sig")
        (root/name).write_bytes(blob)
        files[name] = hashlib.sha256(blob).hexdigest()
    data = {"schema":"3dmine-road/2","units":"m","crs":"Test EN","z_datum":"Test height",
            "source":"Synthetic","road_width":4,"crossfall_assumed":False,"files":files,
            "metrics":{"horizontal_m":12,"along_m":13,"sections":3,
                       "centerline_missing_m":12 if not terrain else 6 if gap else 0},
            "segments":[{"segment":1,"start_m":0,"end_m":12,"along_m":13,"grade_pct":100*5/12}]}
    source = root/"road.json"
    source.write_text(json.dumps(data),encoding="utf-8")
    return source


class RoadBridgeTest(unittest.TestCase):
    def setUp(self):
        parent = ROOT/"qa"/"hint"
        parent.mkdir(exist_ok=True,parents=True)
        tmp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root/"new"

    def test_exchange_and_roundtrip(self):
        report = bridge.build(_fixture(self.root),self.out,start_station_m=1234.125)
        self.assertEqual(report,bridge.verify(self.out))
        self.assertFalse(report["native_verified"])
        self.assertEqual(report["scope"],"file_only")
        counts = report["summary"]
        self.assertEqual(counts["end_station_m"],1246.125)
        self.assertEqual((counts["along_m"],counts["horizontal_m"]),(13,12))
        self.assertEqual((counts["hdm_sections"],counts["stakeout_points"]),(3,9))
        raw = (self.out/"road.jdw").read_text(encoding="ascii").splitlines()
        self.assertEqual(raw[1].split(),["BP","20.000000000","10.000000000","0","0","0"])
        self.assertEqual(bridge.inspect_file(self.out/"road.zdm")["rows"][-1]["design_z_m"],8)
        self.assertEqual(bridge.inspect_file(self.out/"road.dmx")["rows"][-1]["ground_z_m"],10)
        self.assertIn("VERTEX",(self.out/"road.dxf").read_text("ascii"))
        hdm = bridge.inspect_file(self.out/"road.hdm")
        for section in hdm["rows"]:
            for side,dz in (("left",0.5),("right",-0.5)):
                self.assertAlmostEqual(sum(p[0] for p in section[side]),2)
                self.assertAlmostEqual(sum(p[1] for p in section[side]),dz)
        with self.assertRaises(FileExistsError):
            bridge.build(self.root/"road.json",self.out)
        self.assertEqual(report,bridge.verify(self.out))

    def test_no_ground_no_extrapolation(self):
        result = bridge.build(_fixture(self.root,terrain=False),self.out)
        for name in ("road.dmx","road.hdm"):
            self.assertNotIn(name,result["files"])
        self.assertEqual(result["summary"]["skipped_sections"],{"missing_center":3})
        self.assertEqual(result["summary"]["ground_points"],0)
        self.assertNotIn("DTM_LONG\n10\n",(self.out/"road.dxf").read_text("ascii"))

    def test_gap_suppresses_ground_files(self):
        result = bridge.build(_fixture(self.root,gap=True),self.out)
        self.assertEqual(result["summary"]["centerline_missing_m"],6)
        self.assertNotIn("road.dmx",result["files"])
        self.assertNotIn("road.hdm",result["files"])

    def test_partial_span(self):
        result = bridge.build(_fixture(self.root,narrow=True),self.out)
        self.assertIn("road.dmx",result["files"])
        self.assertNotIn("road.hdm",result["files"])
        self.assertEqual(result["summary"]["skipped_sections"],{"missing_span":3})

    def test_turn_is_ambiguous(self):
        runs,_,_,tangents = bridge._axis([(0,0,0),(2,0,0),(2,2,0)])
        self.assertIsNone(bridge._normal(2,runs,tangents))
        self.assertEqual(bridge._normal(0,runs,tangents),(0,1))
        self.assertEqual(bridge._normal(4,runs,tangents),(-1,0))

    def test_coincident_edge(self):
        a,b = (-1,0,0),(1,0,2)
        triangles = [(a,b,(0,1,1)),(b,a,(0,-1,1))]
        self.assertEqual(bridge._cut(triangles,(0,0,1),(1,0),1,1),[(-1,0),(0,1),(1,2)])

    def test_mixed_inputs(self):
        source = _fixture(self.root)
        (self.root/"profiles.csv").write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError,"profiles.csv"):
            bridge.build(source,self.out)
        self.assertFalse(self.out.exists())

    def test_reject_spatial_stationing(self):
        source = _fixture(self.root)
        data = json.loads(source.read_text("utf-8"))
        data["metrics"]["horizontal_m"] = 13
        source.write_text(json.dumps(data),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"水平里程"):
            bridge.build(source,self.out)
        self.assertFalse(self.out.exists())

    def test_bad_start(self):
        source = _fixture(self.root)
        for x in (-1,math.nan,math.inf,False,0.0004,"1"):
            with self.subTest(start=x),self.assertRaises(ValueError):
                bridge.build(source,self.out,start_station_m=x)

    def test_tampered_content_with_rewritten_hash(self):
        bridge.build(_fixture(self.root),self.out)
        payload = self.out/"road.jdw"
        payload.write_bytes(payload.read_bytes().replace(b"BP\t20.",b"BP\t21."))
        manifest = self.out/"bridge.json"
        obj = json.loads(manifest.read_text("utf-8"))
        obj["files"][payload.name] = hashlib.sha256(payload.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(obj),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"重新构造"):
            bridge.verify(self.out)

    def test_manifest_does_not_control_paths(self):
        bridge.build(_fixture(self.root),self.out)
        manifest = self.out/"bridge.json"
        obj = json.loads(manifest.read_text("utf-8"))
        obj["files"]["../sensitive"] = "0"*64
        manifest.write_text(json.dumps(obj),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"清单文件名"):
            bridge.verify(self.out)

    def test_link_metadata_rejected_before_open(self):
        p = self.root/"item.sta"
        p.write_bytes(b"HINTCAD5.84_STA_SHUJU\n0 1\n")
        # The sandbox blocks creation of hard links. Inject only lstat attributes.
        original = Path.lstat
        for target,attrs in [(p,dict(st_nlink=2)),
                             (p,dict(st_mode=stat.S_IFLNK)),
                             (self.root,dict(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT))]:
            def metadata(path):
                actual = original(path)
                if path != target:
                    return actual
                values = dict(st_mode=actual.st_mode, st_file_attributes=0, st_nlink=1)
                return SimpleNamespace(**(values | attrs))
            with self.subTest(attributes=attrs),mock.patch.object(Path,"lstat",metadata), \
                    mock.patch.object(Path,"open") as opened,self.assertRaises(ValueError):
                bridge.inspect_file(p)
            opened.assert_not_called()

    def test_prj_references_are_inert(self):
        p = self.root/"item.Prj"
        p.write_text("HINTCAD6.00_PRJ_SHUJU\n[断链]3\n401断链1 = 100 = 98\n[文件名]1\n"
                     "101交点 = .\\item.jd\n102地面线 = ..\\private.dmx\n103横断 = \\\\invalid\\share\\x.hdm\n"
                     "104空 = \n[STRING]4\n100 = other.dwg\n",encoding="gbk")
        with mock.patch.object(hint_formats,"read_local",wraps=hint_formats.read_local) as read:
            info = bridge.inspect_file(p)
            read.assert_called_once_with(p)
        self.assertEqual(info["summary"]["chain_breaks"],1)
        self.assertEqual(info["total"],3)
        self.assertEqual([r["simple_name"] for r in info["rows"]],[True,False,False])
        self.assertFalse(any(r["accessed"] for r in info["rows"]))

    def test_paging_and_station_prefixes(self):
        p = self.root/"item.STA"
        p.write_bytes(b"HINTCAD5.84_STA_SHUJU\nA98.000 1\nA100.000 3\nB98.000 2\n")
        info = bridge.inspect_file(p,offset=1,limit=1)
        self.assertEqual(info["next_offset"],2)
        self.assertEqual(info["rows"][0]["index"],3)
        self.assertEqual(info["summary"]["prefixes"],["A","B"])
        self.assertEqual(info["summary"]["non_increasing"],0)
        self.assertIsNone(bridge.inspect_file(p,offset=2)["next_offset"])
        for offset,limit in [(-1,20),(0,0),(0,101),(True,1)]:
            with self.assertRaises(ValueError):
                bridge.inspect_file(p,offset=offset,limit=limit)

    def test_reject_malformed_records(self):
        for ext,blob in [("hdm",b"HINTCAD5.83_HDM_SHUJU\n1\n2 1 1\n1 2 0\n"),
                         ("zdm",b"HINTCAD5.83_ZDM_SHUJU\n2\n0 100 0 0 0\n"),
                         ("sta",b"HINTCAD5.84_STA_SHUJU\nnan 1\n"),
                         ("dmx",b"HINTCAD5.83_DMX_SHUJU\n1 1e999\n"),
                         ("dmx",b"HINTCAD5.83_DMX_SHUJU\n1 \0\n"),
                         ("jdw",b"0\nBP 10 20 0 0 0\nEP 40 20 0 0 0 1\n")]:
            with self.subTest(ext=ext),self.assertRaises(ValueError):
                hint_formats.parse(ext,blob)


if __name__ == "__main__":
    unittest.main()
