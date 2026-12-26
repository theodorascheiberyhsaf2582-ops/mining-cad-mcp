"""Offline format and failure checks. Run with the bundled Python -I -B -X utf8."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = next((d for d in (ROOT / "skills/3dmine-control/scripts",
                             ROOT / "src/skills/3dmine-control/scripts")
                if (d / "native_geometry.py").is_file()), None)
if SCRIPTS is not None:
    sys.path.insert(0, str(SCRIPTS))

import native_geometry as native
import native_cab as cab


def pairs(*args):
    return "".join(f"{v}\n" for v in args)


def document(body):
    return pairs(0, "SECTION", 2, "ENTITIES") + body + pairs(0, "ENDSEC", 0, "EOF")


POINT = pairs(0, "POINT", 8, "钻孔", 10, "320000.000000001", 20, "-1100000.125", 30, "55.00001234")
LINE = pairs(0, "LINE", 8, "A", 10, 3, 20, 0, 11, 7, 21, 4, 31, -2)
LW = pairs(0, "LWPOLYLINE", 8, "A", 70, 1, 90, 3, 38, 5, 10, 0, 20, 0,
           10, 0, 20, 4, 10, 4, 20, 4)
FACE = pairs(0, "3DFACE", 8, "网", 10, 3, 20, 1, 11, 5, 21, 1,
             12, 4, 22, 3, 32, 1, 13, 4, 23, 3, 33, 1)
NODES = [(0, 0, 0), (1, 0, 0), (1, 1, 2), (0, 1, 3)]


def tin(first=1, count=2, coords=NODES):
    body = pairs(0, "POLYLINE", 8, "网", 66, 1, 70, 64, 71, len(coords), 72, count)
    for x, y, z in coords:
        body += pairs(0, "VERTEX", 8, "网", 70, 192, 10, x, 20, y, 30, z)
    for a, b, c in [(first, -2, 3), (3, 4, 1)]:
        body += pairs(0, "VERTEX", 8, "网", 70, 128, 71, a, 72, b, 73, c)
    return body + pairs(0, "SEQEND", 8, "网")


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "source-id.dxf"
        self.out = self.root / "new" / "model"

    def source(self, body):
        self.path.write_text(document(body), encoding="utf-8", newline="\n")

    def build(self, body):
        self.source(body)
        result = native.build(self.path, self.out)
        self.assertEqual(result, native.verify(self.path, self.out))
        return result

    def test_geometry_and_independent_wire_order(self):
        result = self.build(POINT+LINE+LW+tin()+tin()+FACE)
        self.assertEqual([result[k] for k in ("points", "lines", "closed", "faces", "meshes", "layers")],
                         [1, 2, 1, 5, 3, 3])
        self.assertEqual(result["closed_flag_string_ids"], [3])
        self.assertEqual(result["repeated_endpoint_string_ids"], [3])
        self.assertEqual(result["bounds_xyz"], [[0., -1100000.125, -2.], [320000.000000001, 4., 55.00001234]])
        self.assertEqual(json.loads((self.out/"manifest.json").read_text("utf8")), result)
        for file, digest in result["files"].items():
            raw = (self.out/file).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            self.assertNotIn(self.path.name.encode(), raw)
        strings = (self.out/cab.STRINGS).read_bytes().decode("gbk")
        self.assertIn("Continuous,钻孔\r\n", strings)
        self.assertIn("1,-1100000.125,320000.000000001,55.00001234,\r\n", strings)
        self.assertIn("0,0.000,0.000,0.000,-1,CONTINUOUS,1.000,-1.00,-1.00,-1.00,6\r\n", strings)
        self.assertEqual(strings.count("2,0.0,0.0,5.0,\r\n"), 2)
        mesh = (self.out/cab.MESHES).read_bytes()
        self.assertTrue(mesh.startswith(b"\x0f3DMine_2011_Bin\0\0\0\0\x08AcDbFace"))
        self.assertIn(struct.pack("<dddB", 0, 1, 3, 0), mesh)
        self.assertEqual(mesh.count(struct.pack("<10I", 10, 8, 3, 0, 1, 2, 3, 2, 3, 0)), 2)
        self.assertEqual(mesh[-4:], b"\xff"*4)
        project = cab.unpack((self.out/cab.PROJECT).read_bytes())
        self.assertEqual(set(project), {cab.CONFIG, cab.STRINGS, cab.MESHES})
        self.assertEqual(len(project[cab.CONFIG]), 93)
        self.assertEqual(project[cab.MESHES], mesh)
        self.assertEqual(project[cab.STRINGS], strings.encode("gbk"))

    def test_h_string_rounding_and_mesh_comparison(self):
        self.build(POINT+tin())
        strings, meshes = self.out/cab.STRINGS, self.out/cab.MESHES
        with self.assertRaises(ValueError):
            native.compare_native(self.path, strings)
        exact = native.compare_native(self.path, strings, meshes)
        self.assertEqual(exact["max_coordinate_delta"], 0)
        original = strings.read_bytes()
        strings.write_bytes(original.replace(b"55.00001234", b"55.00001"))
        rounded = native.compare_native(self.path, strings, meshes)
        self.assertAlmostEqual(rounded["max_coordinate_delta"], 2.34e-6, places=10)
        strings.write_bytes(original.replace(b"55.00001234", b"55.00002"))
        with self.assertRaises(ValueError):
            native.compare_native(self.path, strings, meshes)

    def test_h_rounding_cannot_collapse_edges(self):
        self.build(pairs(0, "LINE", 8, "X", 10, 0, 20, 0, 11, 0.000004, 21, 0))
        path = self.out/cab.STRINGS
        path.write_bytes(path.read_bytes().replace(b"0.000004", b"0.0"))
        with self.assertRaisesRegex(ValueError, "顶点合并"):
            native.compare_native(self.path, strings=path)

    def test_large_coordinate_view_uses_local_xy_only(self):
        report = self.build(pairs(0, "POINT", 10, 321234.125, 20, 2869456.25, 30, 75.5))
        self.assertEqual(report["view_offset_xy"], [320000, 2860000])
        files = cab.unpack((self.out/cab.PROJECT).read_bytes())
        self.assertEqual(struct.unpack_from("<3f", files[cab.CONFIG], 12), (1234.125, 9456.25, 75.5))
        self.assertIn(b"1,2869456.25,321234.125,75.5,", files[cab.STRINGS])

    def test_point_only_and_repeatability(self):
        report = self.build(POINT)
        self.assertEqual(set(report["files"]), {cab.STRINGS, cab.PROJECT})
        self.assertEqual(native.build(self.path, self.root/"other"), report)

    def test_mesh_only_and_multiple_blocks(self):
        report = self.build(tin()*350)
        self.assertEqual(set(report["files"]), {cab.MESHES, cab.PROJECT})
        self.assertEqual(report["meshes"], 350)
        self.assertGreater((self.out/cab.MESHES).stat().st_size, 65536)

    def test_bad_models_leave_no_output(self):
        invalid = [
            pairs(0, "TEXT", 1, "label"), pairs(0, "CIRCLE", 40, 1), pairs(0, "INSERT", 2, "block"),
            POINT.replace("钻孔", "bad,layer"), POINT.replace("钻孔", "😀"),
            POINT.replace("钻孔", "水"*72), POINT.replace("钻孔", "a")+LINE,
            POINT+pairs(67, 1), POINT+pairs(210, -1), POINT+pairs(10, 7),
            POINT+pairs(11, 4), POINT+pairs(38, 9), FACE.replace("13\n4\n", ""),
            LW+pairs(42, "0.1"), LW+pairs(43, 2), LW.replace("90\n3", "90\n5"),
            LINE.replace("11\n7", "11\n3").replace("21\n4", "21\n0").replace("31\n-2", "31\n0"),
            FACE.replace("33\n1", "33\n4"), tin(first=7), tin(first=0), tin(first=2),
            tin(coords=NODES + [(0, 0, 7)]), tin(coords=[*NODES[:2], (3, 0, 0), NODES[-1]]),
            tin(count=1), tin().split("0\nSEQEND")[0], pairs(0, "POINT", 10, 1),
            *(POINT.replace("55.00001234", value) for value in ("inf", "nan", "-1e44", "1e-70", "1e-999", "1000000001")),
        ]
        for body in invalid:
            with self.subTest(body=body[-70:]):
                self.source(POINT+body)
                with self.assertRaises(ValueError):
                    native.build(self.path, self.out)
                self.assertFalse(self.out.exists())

    def test_truncation_and_extra_entities_after_eof(self):
        for source in (document(POINT)[:-3], document(POINT)+POINT, document(""), "\x00"):
            self.path.write_bytes(source.encode())
            with self.assertRaises(ValueError):
                native.build(self.path, self.out)
            self.assertFalse(self.out.exists())

    def test_existing_directory_is_never_overwritten(self):
        self.source(POINT)
        self.out.mkdir(parents=True)
        marker = self.out/cab.PROJECT
        marker.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            native.build(self.path, self.out)
        self.assertEqual(marker.read_bytes(), b"original")

    def test_readback_is_sensitive_to_each_file_and_source(self):
        self.build(POINT+tin())
        for path in (*self.out.iterdir(), self.path):
            with self.subTest(file=path.name):
                before = path.read_bytes()
                altered = before[:-1] if path != self.path else before.replace(b"55.", b"56.")
                path.write_bytes(altered)
                with self.assertRaises(ValueError):
                    native.verify(self.path, self.out)
                self.assertEqual(path.read_bytes(), altered)
                path.write_bytes(before)
        (self.out/"untracked").write_text("unexpected")
        with self.assertRaises(ValueError):
            native.verify(self.path, self.out)

    def test_wrong_order_and_geometry_fail_even_with_valid_document(self):
        self.build(POINT+tin())
        path = self.out/cab.STRINGS
        path.write_bytes(path.read_bytes().replace(b"-1100000.125,320000.000000001", b"320000.000000001,-1100000.125"))
        with self.assertRaisesRegex(ValueError, "3DS"):
            native.verify(self.path, self.out)

    def test_tampered_indices_and_path_in_cabinet(self):
        self.build(tin())
        data = (self.out/cab.MESHES).read_bytes()
        with self.assertRaises(ValueError):
            native._read_meshes(data[:-8]+struct.pack("<I", 99)+data[-4:])
        raw = (self.out/cab.PROJECT).read_bytes()
        with self.assertRaises(ValueError):
            cab.unpack(raw.replace(b"geometry.3dm", b"../other.3dm"))
        with self.assertRaises(ValueError):
            cab.unpack(raw+b"junk")
        with self.assertRaises(ValueError):
            cab.pack({cab.CONFIG: b"x"*93, cab.MESHES: data, "foreign": b"x"})

    def test_changed_source_aborts_staging(self):
        self.source(LINE)
        original = native._verify

        def change_source(*args):
            result = original(*args)
            self.source(POINT)
            return result

        with patch.object(native, "_verify", change_source):
            with self.assertRaisesRegex(ValueError, "DXF"):
                native.build(self.path, self.out)
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.out.parent.iterdir()), [])

    def test_file_hardlink_rejected(self):
        self.source(POINT)
        try:
            os.link(self.path, self.root/"another.dxf")
        except OSError:
            # Restricted environments can prohibit creation of a real hard link.
            # Exercise the link-count check explicitly in that case.
            linked = SimpleNamespace(st_mode=self.path.stat().st_mode, st_nlink=2)
            with patch.object(Path, "lstat", return_value=linked):
                with self.assertRaisesRegex(ValueError, "普通文件"):
                    native.build(self.path, self.out)
            return
        with self.assertRaises(ValueError):
            native.build(self.path, self.out)


if __name__ == "__main__":
    unittest.main()
