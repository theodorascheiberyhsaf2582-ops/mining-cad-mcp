"""OP-02 uses public in-memory terrain formulae, never an installed project."""
import base64
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from itertools import pairwise
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))

import cad_pit_section as pit
import cad_plot as plot
import native_cab as cab
import native_geometry as geom


def surface():
    spec = spec_from_file_location('pit_formula', ROOT / 'examples/dual/terrain.py')
    terrain = module_from_spec(spec)
    spec.loader.exec_module(terrain)
    layers = []
    for key, raw in terrain.generate().items():
        folder = key.split('/')[0]
        module = {'采场': 'pit', '地质': 'geology'}.get(folder, 'other')
        for name, vertices, faces in geom._read_meshes(cab.unpack(raw)[cab.MESHES]):
            layers.append(dict(module=module, label=name.removeprefix('教学_'), solids=[[vertices, faces]]))
    return dict(version='青峰露天矿 · 全矿模型', layers=layers)


def independent_segments(model):
    """Intersect each triangle directly; no inherited stitching or labels."""
    result = set()
    for row in model['layers']:
        if row['module'] != 'pit' and row['label'] not in ('缓坡草地', '山麓林地', '山脊'):
            continue
        (vertices, faces), = row['solids']
        for i, j, k in faces:
            hits = set()
            for u, v in ((i, j), (j, k), (k, i)):
                a, b = vertices[u], vertices[v]
                if a[1] == 1000:
                    hits.add((a[0], a[2]))
                elif min(a[1], b[1]) < 1000 < max(a[1], b[1]):
                    t = (1000-a[1])/(b[1]-a[1])
                    hits.add(tuple(a[n] + t*(b[n]-a[n]) for n in (0, 2)))
            if len(hits) == 2:
                result.add(tuple(sorted(hits)))
    return sorted(result)


def build(model):
    return pit.pit_section_sheet(model, '青峰露天矿', 'd'*64)


class PitSection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = surface()
        cls.rows = {r['label'].split()[0]: r for r in cls.model['layers']}

    def test_cut_preserves_every_source_segment(self):
        before = json.dumps(self.model)
        with patch.object(plot, 'text_width', return_value=1):
            sheet = build(self.model)
        self.assertEqual(before, json.dumps(self.model))
        self.assertEqual((sheet['code'], sheet['unit'], sheet['ratio']), ('OP-02', '剖面 E、Z / m', '1 : 4000'))
        self.assertIn('N=1000 m', sheet['detail'])
        self.assertIn('西向东', sheet['detail'])
        info = sheet['pit_section']
        self.assertEqual(json.loads(json.dumps(info, allow_nan=False)), info)
        self.assertEqual((info['north'], info['layers'], info['segments'], info['gaps'], info['touches']),
                         (1000, 14, 441, 0, 0))
        for name, value in [('east_min', 503.79865104), ('east_max', 1504.16518169),
                            ('z_min', 502), ('z_max', 621.87522280)]:
            self.assertAlmostEqual(info[name], value)
        ox, oy, scale = sheet['world']
        self.assertEqual(scale, 4)
        ops = sheet['ops']
        frame, = [o for o in ops if o['layer'] == 'GRID_BORDER']
        self.assertEqual(frame['xy'], [(34, 42), (305, 42), (305, 144), (34, 144)])
        geometry = [o for o in ops if o['layer'].startswith('PIT_SEC_')]
        self.assertEqual(len(geometry), 39)
        self.assertEqual({o['layer'] for o in geometry},
                         {'PIT_SEC_' + k for k in ('TERRAIN', 'SLOPE', 'BENCH', 'ROAD', 'FLOOR')})
        actual = []
        for op in geometry:
            self.assertFalse(op['closed'] or op['fill'])
            actual.extend(pairwise((ox+x*scale, oy-y*scale) for x, y in op['xy']))
        expected = independent_segments(self.model)
        self.assertEqual(len(actual), len(expected))
        for original, plotted in zip(expected, actual):
            for (e, z), (x, y) in zip(original, plotted):
                self.assertAlmostEqual(x, e, places=9)
                self.assertAlmostEqual(y, z, places=9)

    def test_missing_ambiguous_or_damaged_surface(self):
        for label in pit._SOURCE:
            row = self.rows[label]
            less = [r for r in self.model['layers'] if r is not row]
            with self.subTest(label=label):
                self.assertIsNone(build(dict(self.model, layers=less)))
                self.assertIsNone(build(dict(self.model, layers=less+[row, row])))
        self.assertIsNone(build(dict(self.model, version='其他模型')))
        for changes in [dict(module='road'), dict(solids=[]), dict(solids=[([], [])]),
                        dict(solids=[([(1, 1000, 1), (2, 1000, 2), (3, 1000, 1)], [(0, 1, 2)])])]:
            with patch.dict(self.rows['坑底'], changes):
                self.assertIsNone(build(self.model))

    def test_hole_and_touch_are_never_joined(self):
        # Remove one crossing triangle from the west ramp. Add an isolated touch.
        v, f = self.rows['螺旋坡道路基']['solids'][0]
        face = next(face for face in f if all(v[i][0] < 1000 for i in face) and
                    min(v[i][1] for i in face) < 1000 < max(v[i][1] for i in face))
        vertices = list(v) + [(705, 1000, 602), (707, 1001, 602), (706, 1001, 601)]
        faces = [tri for tri in f if tri != face] + [(len(v), len(v)+1, len(v)+2)]
        with patch.dict(self.rows['螺旋坡道路基'], solids=[[vertices, faces]]), \
             patch.object(plot, 'text_width', return_value=1):
            sheet = build(self.model)
        info = sheet['pit_section']
        self.assertEqual((info['gaps'], info['touches'], info['segments']), (1, 1, 440))
        warnings = [o for o in sheet['ops'] if o['layer'] == 'PIT_SECTION_WARN' and o['type'] == 'path']
        self.assertEqual(len(warnings), 4)
        traces = [o['xy'] for o in sheet['ops'] if o['layer'].startswith('PIT_SEC_')]
        gaps = [(a[-1][0], b[0][0]) for a, b in pairwise(traces) if a[-1] != b[0]]
        self.assertEqual(len(gaps), 1)
        left, right = gaps[0]
        self.assertLess(left, right)
        self.assertEqual([o['xy'][0][0] for o in warnings[:2]], [left, right])

    @unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'), 'Portable PDF/preview libraries required')
    def test_dxf_pdf_and_thumbnail(self):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest('Portable font pack required') from exc
        sheet = build(self.model)
        for mono in (False, True):
            entities, _, unit, view = plot._records(plot.dxf(sheet, mono))
            self.assertEqual((unit, view[6]), (6, 297*4))
            tags, = [t for t, _ in entities.values() if t[0] == 'PIT_SECTION_ID']
            self.assertEqual((tags[1], tags[3]), ('TEXT', 'N=1000 m'))
            edges = [(t, p) for t, p in entities.values() if t[0].startswith('PIT_SEC_')]
            self.assertEqual(sum(len(p)//2-1 for _, p in edges), 441)
            self.assertEqual({t[1] for t, _ in edges}, {'LINE', 'LWPOLYLINE'})
            measure = plot.preview_vectors(sheet, mono)['measure']
            self.assertEqual(measure['box'], [34, 42, 305, 144])
            self.assertEqual(measure['axes'], ['E', 'Z'])
            self.assertEqual(sum(len(g['points']) for g in measure['snap']), 480)
            self.assertTrue(all(g['layer'].startswith('PIT_SEC_') for g in measure['snap']))
            self.assertTrue(plot.pdf([sheet], mono).startswith(b'%PDF'))
            self.assertTrue(base64.b64decode(plot.thumbnail(sheet, mono)).startswith(b'\x89PNG'))


if __name__ == '__main__':
    unittest.main()
