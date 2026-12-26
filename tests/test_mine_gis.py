"""Offline GeoPackage/XYZ tests with synthetic native_geometry.Model inputs."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = next(d for d in (ROOT/"skills/3dmine-control/scripts",
                            ROOT/"src/skills/3dmine-control/scripts")
               if (d/"mine_gis.py").is_file())
sys.path.insert(0, str(SCRIPTS))
try:
    import native_geometry as n
    import mine_gis as gis
finally:
    sys.path.pop(0)


CONTEXT = dict(crs="矿区独立平面坐标系", z_datum="原高程基准", scene="试验矿 'A'")
P = (496327.000000013, 2980123.098765432, -105.25)
Q = (496333., P[1], 10.)
R = (496331., 2980130., 9.)
S = (P[0], P[1], 50.)


def sample():
    return n.Model(
        strings=[n.String("测'点", (P,)), n.String("路线", (P,Q,R,P)), n.String("路线", (P,S))],
        meshes=[n.Mesh("三角网", (P,Q,R,S), ((0,1,2),(0,1,3)))],
        layers={"测'点":(238,70,0), "路线":(10,15,30), "三角网":(0,0,255)},
        closures=[2])


class MineGISTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"测试 01"/"交付"
        self.gpkg = self.path/"mine.gpkg"
        self.xyz = self.path/"points.xyz"
        self.sidecar = self.path/"coordinates.json"
        self.model = sample()

    def build(self):
        original = deepcopy(self.model)
        result = gis.build(self.model, self.path, **CONTEXT)
        self.assertEqual(original, self.model)
        self.assertTrue(result["ok"])
        self.assertEqual(result, gis.verify(self.model, self.path, **CONTEXT))
        self.assertEqual(set(result["files"]), {p.name for p in self.path.iterdir()})
        for name, digest in result["files"].items():
            self.assertEqual(sha256((self.path/name).read_bytes()).hexdigest(),digest)
        return result["summary"]

    def test_summary_and_catalogue(self):
        summary = self.build()
        self.assertEqual(summary, dict(points=1, lines=2, vertical_lines=1, faces=2,
                                      polygon_faces=1, vertical_faces=1, meshes=1,
                                      cloud_points=11, closed=1, layers=3,
                                      bounds_xyz=[list(P),[Q[0],R[1],S[2]]]))
        header = self.gpkg.read_bytes()[:100]
        self.assertEqual(header[:16],b"SQLite format 3\x00")
        self.assertEqual(header[68:72],b"GPKG")
        self.assertEqual(int.from_bytes(header[60:64],"big"),10300)
        with closing(sqlite3.connect(self.gpkg.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(),("ok",))
            self.assertFalse(list(db.execute("PRAGMA foreign_key_check")))
            self.assertEqual(set(db.execute("SELECT srs_id, organization FROM gpkg_spatial_ref_sys")),
                             {(-1,"NONE"), (0,"NONE"), (4326,"EPSG")})
            self.assertEqual(set(db.execute("SELECT * FROM gpkg_geometry_columns")),
                             {("points","geom","POINT",-1,1,0),("lines","geom","LINESTRING",-1,1,0),
                              ("faces","geom","POLYGON",-1,1,0),
                              ("vertical_faces","geom","LINESTRING",-1,1,0)})
            self.assertEqual(list(db.execute("SELECT DISTINCT srs_id, data_type FROM gpkg_contents")),
                             [(-1,"features")])
            self.assertEqual(list(db.execute("SELECT layer,source_id FROM points")), [("测'点",1)])
            self.assertEqual(list(db.execute("SELECT closed_flag,closed_xyz,vertical FROM lines ORDER BY fid")),
                             [(1,1,0),(0,0,1)])
            self.assertEqual(list(db.execute("SELECT source_id,face_id,v1,v2,v3 FROM vertical_faces")),
                             [(1,2,1,2,4)])

    def test_original_vertex_order_and_wkb_z(self):
        self.build()
        with closing(sqlite3.connect(self.gpkg.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            point = db.execute("SELECT geom FROM points").fetchone()[0]
            self.assertEqual(struct.unpack("<2sBBiBI3d",point),(b"GP",0,1,-1,1,1001,*P))
            face = db.execute("SELECT geom FROM faces").fetchone()[0]
            self.assertEqual(struct.unpack_from("<2sBBi6d",face),
                             (b"GP",0,5,-1,P[0],Q[0],P[1],R[1],P[2],Q[2]))
            self.assertEqual(struct.unpack_from("<BIII",face,56),(1,1003,1,4))
            self.assertEqual(list(struct.iter_unpack("<ddd",face[69:])), [P,Q,R,P])
            edge = db.execute("SELECT geom FROM vertical_faces").fetchone()[0]
            self.assertEqual(struct.unpack_from("<BII",edge,56),(1,1002,4))
            self.assertEqual(list(struct.iter_unpack("<ddd",edge[65:])),[P,Q,S,P])

    def test_ascii_color_ids_and_metadata(self):
        self.build()
        rows = [line.split() for line in self.xyz.read_text("ascii").splitlines()]
        self.assertEqual([tuple(map(float,r[:3])) for r in rows], [P,P,Q,R,P,P,S,P,Q,R,S])
        self.assertEqual(list(map(int,rows[0][3:])), [238,70,0,1,1,1,1])
        self.assertEqual(list(map(int,rows[-1][3:])),[0,0,255,3,3,1,4])
        meta = json.loads(self.sidecar.read_text("utf-8"))
        self.assertEqual(meta["gpkg_srs_id"],-1)
        self.assertEqual(meta["axes"],["E","N","H"])
        self.assertEqual([r["name"] for r in meta["layers"]],list(self.model.layers))
        for key, value in CONTEXT.items():
            self.assertEqual(meta[key], value)

    def test_single_point_no_empty_layers(self):
        self.model = n.Model([n.String("A",(P,))],[],{"A":(1,2,3)},[])
        self.assertEqual(self.build()["cloud_points"],1)
        with closing(sqlite3.connect(self.gpkg.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            self.assertEqual(list(db.execute("SELECT table_name FROM gpkg_contents")),[("points",)])

    def test_open_repeat_is_not_a_closed_flag(self):
        self.model.closures.clear()
        self.assertEqual(self.build()["closed"],0)
        with closing(sqlite3.connect(self.gpkg.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            self.assertEqual(db.execute("SELECT closed_flag,closed_xyz FROM lines WHERE fid=1").fetchone(),
                             (0,1))

    def test_bad_coordinates_and_topology(self):
        for value in (math.nan, math.inf, -math.inf, True, 1e10):
            self.model.strings[0] = n.String("路线",((0,0,value),))
            with self.subTest(value=value), self.assertRaises(ValueError):
                gis.build(self.model, self.path, **CONTEXT)
            self.assertFalse(self.path.exists())
        for vertices, faces in [((P,Q,S),((0,1,4),)), ((P,Q,S),((0,0,1),)),
                                (((0,0,0),(0,1,0),(0,2,0)),((0,1,2),))]:
            bad = sample()
            bad.meshes[0] = n.Mesh("三角网",vertices,faces)
            with self.assertRaises(ValueError):
                gis.build(bad, self.path, **CONTEXT)
        bad = sample()
        bad.closures.append(3)
        with self.assertRaises(ValueError):
            gis.build(bad,self.path,**CONTEXT)
        self.assertFalse(self.path.exists())

    def test_empty_metadata_and_model(self):
        for key in CONTEXT:
            with self.subTest(key=key), self.assertRaises(ValueError):
                gis.build(self.model,self.path,**{**CONTEXT,key:" "})
        with self.assertRaises(ValueError):
            gis.build(n.Model([],[],{},[]),self.path,**CONTEXT)
        self.assertFalse(self.path.exists())

    def test_existing_target_untouched_and_failed_build_not_published(self):
        with patch.object(gis,"_inspect",side_effect=ValueError("forced")):
            with self.assertRaisesRegex(ValueError,"forced"):
                gis.build(self.model,self.path,**CONTEXT)
        self.assertFalse(self.path.exists())
        self.path.mkdir()
        guard = self.path/"keep.txt"
        guard.write_text("keep",encoding="ascii")
        with self.assertRaises(FileExistsError):
            gis.build(self.model,self.path,**CONTEXT)
        self.assertEqual(list(self.path.iterdir()),[guard])
        self.assertEqual(guard.read_text(encoding="ascii"),"keep")

    def test_tampered_package_rejected_before_sqlite_decode(self):
        self.build()
        blob = bytearray(self.gpkg.read_bytes())
        blob[-1] ^= 1
        self.gpkg.write_bytes(blob)
        with patch.object(gis,"_inspect",side_effect=AssertionError("untrusted input")):
            with self.assertRaisesRegex(ValueError,"GeoPackage"):
                gis.verify(self.model,self.path,**CONTEXT)
        self.assertEqual(self.gpkg.read_bytes(),blob)

    def test_wrong_source_or_modified_companion(self):
        self.build()
        with self.assertRaises(ValueError):
            gis.verify(self.model,self.path,**{**CONTEXT,"z_datum":"另一基准"})
        changed = sample()
        changed.meshes[0] = n.Mesh("三角网",(P,Q,R,S),((0,2,1),(0,1,3)))
        with self.assertRaises(ValueError):
            gis.verify(changed,self.path,**CONTEXT)
        for path in (self.sidecar,self.xyz):
            original = path.read_bytes()
            path.write_bytes(original+b" ")
            with self.subTest(path=path), self.assertRaises(ValueError):
                gis.verify(self.model,self.path,**CONTEXT)
            path.write_bytes(original)
        (self.path/"unexpected").touch()
        with self.assertRaises(ValueError):
            gis.verify(self.model,self.path,**CONTEXT)


if __name__ == "__main__":
    unittest.main()
