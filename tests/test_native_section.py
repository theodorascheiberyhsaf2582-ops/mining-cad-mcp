"""Offline tests of native XYZ sections and H string/project round trips."""
from __future__ import annotations

from copy import deepcopy
from itertools import pairwise
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = next((d for d in (ROOT / "skills/3dmine-control/scripts",
                             ROOT / "src/skills/3dmine-control/scripts")
                if (d / "native_section.py").is_file()), None)
if SCRIPTS is not None:
    sys.path.insert(0, str(SCRIPTS))

import native_cab as cab
import native_geometry as geom
from native_section import section


def model(*objects):
    layers = dict.fromkeys((obj.layer for obj in objects), (17, 53, 251))
    return geom.Model([s for s in objects if isinstance(s, geom.String)],
                      [m for m in objects if isinstance(m, geom.Mesh)], layers, [])


def face(a, b, c, layer="岩层"):
    return geom.Mesh(layer, (a, b, c), ((0, 1, 2),))


def line(*pts, layer="岩层"):
    return geom.String(layer, pts)


def cube():
    pts = tuple((36542960+x, 2896000+y, -100+z) for z in (0, 10)
                for x, y in ((0, 0), (10, 0), (10, 10), (0, 10)))
    faces = []
    for a, b, c, d in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                       (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        faces.extend(((a, b, c), (a, c, d)))
    return geom.Mesh("岩层", pts, tuple(faces))


class Sections(unittest.TestCase):
    def checked(self, source, axis="z", level=0):
        before = deepcopy(source)
        out, info = section(source, axis, level)
        self.assertEqual(source, before)
        self.assertEqual(out.meshes, [])
        self.assertEqual(out.layers, {s.layer: source.layers[s.layer] for s in out.strings})
        self.assertEqual(info, json.loads(json.dumps(info, allow_nan=False)))
        self.assertEqual((info["axis"], info["coordinate"]), (axis, level))
        self.assertEqual(info["points"] + info["lines"], len(out.strings))
        self.assertEqual(info["string_vertices"], sum(len(s.vertices) for s in out.strings))
        self.assertEqual(info["segments"], info["string_vertices"] - len(out.strings))
        self.assertEqual(info["closed"], len(out.closures))
        self.assertEqual(out.closures, [i for i, (_, v) in enumerate(out.strings, 1)
                                      if len(v) > 1 and v[0] == v[-1]])
        edges = set()
        for name, v in out.strings:
            self.assertTrue(all(p["xyz".index(axis)] == level for p in v))
            for a, b in pairwise(v):
                self.assertNotEqual(a, b)
                edge = name, min(a, b), max(a, b)
                self.assertNotIn(edge, edges)
                edges.add(edge)
        files = geom._render(out)
        members = cab.unpack(files[cab.PROJECT])
        self.assertEqual(set(members), {cab.STRINGS, cab.CONFIG})
        self.assertEqual(files[cab.STRINGS], members[cab.STRINGS])
        self.assertEqual(geom._read_strings(members[cab.STRINGS]), out.strings)
        return out, info

    def test_cube_absolute_coordinates_and_three_normals(self):
        m = cube()
        reversed_mesh = m._replace(faces=tuple(f[::-1] for f in reversed(m.faces)))
        for i, low in enumerate(m.vertices[0]):
            with self.subTest(axis=i):
                axis, level = "xyz"[i], low + 2.5
                out, info = self.checked(model(m), axis, level)
                self.assertEqual(section(model(reversed_mesh), axis, level), (out, info))
                self.assertEqual((info["source_faces"], info["closed"], info["segments"]), (12, 1, 8))
                self.assertEqual(len(out.strings), 1)
                bounds = geom._bounds(model(m))
                bounds[0][i] = bounds[1][i] = level
                self.assertEqual(geom._bounds(out), bounds)
                self.assertAlmostEqual(sum(math.dist(a, b) for a, b in pairwise(out.strings[0].vertices)), 40)

    def test_coplanar_boundary_including_duplicate_reversed_and_alternate_diagonals(self):
        a, b, c, d = ((0, 0, 0), (3, 0, 0), (3, 3, 0), (0, 3, 0))
        out, info = self.checked(model(face(a, b, c), face(c, b, a), face(a, c, d),
                                       face(a, b, d), face(c, b, d)))
        self.assertEqual(out.strings, [line(a, d, c, b, a)])
        self.assertEqual((info["coplanar_faces"], info["internal_edges"]), (5, 2))
        out, info = self.checked(model(cube()), "z", -90)
        self.assertEqual((info["overlap_edges"], info["segments"], info["points"]), (4, 4, 0))
        self.assertEqual(out.closures, [1])

    def test_subdivided_internal_seam_and_no_spurious_gap_bridge(self):
        a, b, c, d, e = ((0, 0, 0), (1, 1, 0), (2, 2, 0), (0, 2, 0), (2, 0, 0))
        out, info = self.checked(model(face(a, c, d), face(a, e, b), face(e, c, b)))
        self.assertEqual(out.strings, [line(a, d, c, e, a)])
        self.assertEqual(info["internal_edges"], 3)
        f, g = (4, 4, 0), (5, 5, 0)
        out, info = self.checked(model(line(a, c), line(b, a), line(c, b), line(g, f)))
        self.assertEqual(out.strings, [line(a, b, c), line(f, g)])
        self.assertEqual(info["overlap_edges"], 2)

    def test_interpolated_lines_points_tangencies_and_layer_isolation(self):
        p, q, r = (0, 0, 0), (3, 6, 0), (6, 6, 0)
        low, high = (0, 0, -1), (9, 18, 2)
        source = model(line(low, high), line(high, low), line(q), line(p, r),
                       line(r, p), line(r, p, layer="对照"), line((0, 1, 2), layer="离面"),
                       face((10, 12, 0), low, (1, 1, -2)), face(r, low, (1, 1, -2)))
        source.layers["对照"] = (255, 0, 0)
        out, info = self.checked(source)
        self.assertEqual((info["points"], info["lines"]), (2, 2))
        self.assertEqual(out.strings, [line(q), line((10, 12, 0)), line(p, r), line(p, r, layer="对照")])
        self.assertNotIn("离面", out.layers)

    def test_single_triangle_vertex_on_plane_and_opposite_edge_cut(self):
        a = (4, 1, 0)
        b = (5, 3, -1)
        c = (8, 6, 2)
        out, info = self.checked(model(face(a, b, c), face(a, c, b)))
        self.assertEqual(out.strings, [line(a, (6, 4, 0))])
        self.assertEqual(info["overlap_edges"], 1)

    def test_opposing_edge_rounding_and_nearby_distinct_nodes(self):
        a = (83081110.5, -15, -0.1)
        b = (-9231234.5, 21, 0.9)
        c, d = (10, 99, -0.2), (20, -33, 0.05)
        first, info = self.checked(model(face(a, b, c), face(b, a, d)))
        self.assertEqual((info["lines"], info["segments"]), (1, 2))
        self.assertEqual(section(model(face(d, a, b), face(c, b, a)), "z", 0)[0], first)
        near = math.nextafter(1.0, 2.0)
        out, info = self.checked(model(line((1, 2, 0)), line((near, 2, 0))))
        self.assertEqual(info["points"], 2)

    def test_junctions_stop_tracing_but_leave_cycles_closed(self):
        a, b, c, d, e = ((0, 0, 0), (0, 1, 0), (1, 0, 0), (-1, 0, 0), (0, -1, 0))
        out, info = self.checked(model(line(a, b, c, a), line(d, a, e)))
        self.assertEqual((info["branch_nodes"], info["lines"], info["closed"]), (1, 3, 1))
        self.assertEqual(sorted(len(s.vertices) for s in out.strings), [2, 2, 4])

    def test_explicit_marker_at_vertex_and_five_place_rounding_risk(self):
        a, b, c = ((1, 1, 0), (1, 1.000001, 0), (10, 20, 0))
        source = model(line(b), line(a, b, c, a))._replace(closures=[2])
        out, info = self.checked(source)
        self.assertEqual(out.strings, [line(b), line(a, b, c, a)])
        self.assertEqual(info["rounding_collisions_5dp"], 1)
        self.assertEqual(out.closures, [2])

    def test_long_path_has_no_recursion_limit(self):
        pts = tuple((i, i % 2, 0) for i in range(2000))
        out, info = self.checked(model(line(*reversed(pts))))
        self.assertEqual(out.strings, [line(*pts)])

    def test_snap_only_the_normal_and_preserve_absolute_z(self):
        x = 36543000.0
        ulp = math.ulp(x)
        a, b = (x + ulp, 23, -17.5), (x - ulp, 25, -10)
        out, info = self.checked(model(line(a, b), line((x + 10*ulp, 99, 12))), "x", x)
        self.assertEqual(out.strings, [line((x, 23, -17.5), (x, 25, -10))])
        self.assertEqual(info["snapped_vertices"], 2)
        self.assertEqual(info["tolerance"], 4*ulp)

    def test_invalid_empty_degenerate_unwritable_and_out_of_range(self):
        good = model(cube())
        for axis, level in (("xy", 0), ("X", 0), (None, 0), ("z", True), ("x", "0"),
                            ("z", math.nan), ("z", math.inf), ("y", 1e9+1), ("x", 1e-80), ("x", -9)):
            with self.subTest(axis=axis, level=level), self.assertRaises(ValueError):
                section(good, axis, level)
        a, b, c = (0, 0, 0), (1, 0, 0), (2, 0, 0)
        for bad in (model(), model(line()), model(line(a, a)), model(line((1, 2))), model(line(None)),
                    model(line(a, b, c))._replace(closures=[1]), model(line(a))._replace(closures=[2]),
                    model(cube()._replace(faces=(None,))),
                    model(line((math.nan, 3, 4))), model(line((1e-40, 1, 0))),
                    model(line(a, (0, 0, 1e-10))), model(face(a, b, c)),
                    model(face(a, (1, 0, 1e-10), c)), model(cube()._replace(faces=((0, 1, 9),))),
                    model(cube()._replace(faces=((0, 1, 2, 3),))),
                    model(line(a), line(b, layer="bad,layer")), good._replace(layers={"岩层": (256, 0, 1)})):
            with self.subTest(source=bad), self.assertRaises(ValueError):
                section(bad, "z", 0)

    def test_bounded_both_directions(self):
        p = (0, 0, 0)
        star = line((1, 0, 0), p, (0, 1, 0), p, (-1, 0, 0), p, (0, -1, 0))
        with patch.object(geom, "_MAX_ITEMS", 7):
            with self.assertRaisesRegex(ValueError, "输入"):
                section(model(cube()), "z", -90)
            with self.assertRaisesRegex(ValueError, "点线顶点"):
                section(model(star), "z", 0)


if __name__ == "__main__":
    unittest.main()
