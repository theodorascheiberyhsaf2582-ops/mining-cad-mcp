"""A3 road binding, picking, and model coordinates. Synthetic sheets only."""
from copy import deepcopy
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_road_pens import cad, ink, keys, layer, model, page, plot, route


MAIN = [(30, 10), (410, 10), (410, 287), (30, 287)]
OUTER = [(28, 8), (412, 8), (412, 289), (28, 289)]


def make_pages():
    data, summary = route()
    return [s for scope in (dict(index=0), dict(batch=0)) for s in
            cad._road_drawings(data, summary, dict(name='合成路线', **scope), 'c'*64)]


def view(p, config):
    resolver = ink.pick_resolver(p, config, ink.describe(p))
    data = plot.preview_vectors(ink.apply(p, config), pick=resolver)
    picks = data['pick']
    targets = [picks['targets'][k] if k >= 0 else None for k in picks['index']]
    return data.get('measure'), targets


def text_span(o):
    width = plot.text_width(o['value'], o['size'], o['bold'])
    start = o['x']-width*dict(start=0, middle=.5, end=1)[o['align']]
    return start, start+width


class Binding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = False
        if find_spec('reportlab'):
            try:
                plot._fonts()
                cls.fonts = True
            except ValueError:
                pass
        if not cls.fonts:
            cls.enterClassContext(patch.object(plot, 'text_width', lambda s, size, bold=False: len(s)*size*.65))
        cls.pages = make_pages()

    def test_real_binding_border_and_notes(self):
        for p in self.pages:
            with self.subTest(code=p['code']):
                self.assertEqual(layer(p, 'FRAME')[0]['xy'], MAIN)
                self.assertEqual(sum(o['closed'] for o in layer(p, 'FRAME')), 1)
                for op in p['ops']:
                    if op['type'] == 'text':
                        left, right = text_span(op)
                        self.assertGreaterEqual(left, 30, op)
                        self.assertLessEqual(right, 410, op)
                        if op['layer'] == 'NOTES' and op['y'] > 263:
                            self.assertLess(right, 234, op)
                        if op['layer'] == 'TITLE' and op['value'] == p['title']:
                            self.assertEqual(op['x'], 38)
                    elif op['type'] == 'path':
                        self.assertTrue(all(30 <= x <= 410 and 10 <= y <= 287 for x, y in op['xy']), op)
                    else:
                        self.assertGreaterEqual(op['x']-op['radius'], 30)
                self.assertEqual([o['value'] for o in layer(p, 'TITLE') if o.get('y') == 259.7],
                                 ['比例', p['ratio'], p['unit']])
        arrow = layer(self.pages[0], 'NORTH')
        self.assertLess(max(y for o in arrow if o['type'] == 'path' for x, y in o['xy']), 42)

    def test_plan_label_backdrops_keep_surface_edges_visible(self):
        p = self.pages[0]
        boxes, outlines = layer(p, 'LABEL_BOX'), layer(p, 'PAVEMENT_EDGE')
        self.assertTrue(boxes and outlines)
        for op in outlines:
            points = op['xy']+op['xy'][:int(op['closed'])]
            for a, b in zip(points, points[1:]):
                x1, x2 = sorted((a[0], b[0]))
                y1, y2 = sorted((a[1], b[1]))
                for box in boxes:
                    left, top = box['xy'][0]
                    right, bottom = box['xy'][2]
                    self.assertTrue(x2 < left or right < x1 or y2 < top or bottom < y1)

    def test_optional_outer_strokes_only_append_with_picks(self):
        for p in self.pages:
            saved = deepcopy(p)
            measure, original = view(p, {})
            self.assertEqual(len(original), len(p['ops']))
            self.assertEqual(original[0], ['frame', '', 'border'])
            for border, count in [('single', 0), ('double', 1), ('corner', 4)]:
                with self.subTest(code=p['code'], border=border):
                    config = dict(frame=dict(border=border))
                    styled = ink.apply(p, config)
                    n = len(p['ops'])
                    self.assertEqual(styled['ops'][:n], p['ops'])
                    extra = styled['ops'][n:]
                    self.assertEqual(len(extra), count)
                    if border == 'double':
                        self.assertEqual(extra[0]['xy'], OUTER)
                        self.assertTrue(extra[0]['closed'])
                    if border == 'corner':
                        self.assertCountEqual([o['xy'][1] for o in extra], OUTER)
                        self.assertTrue(all(not o['closed'] for o in extra))
                    current, picks = view(p, config)
                    self.assertEqual(current, measure)
                    self.assertEqual(picks, original+[['frame', '', 'border']]*count)
                    for e in keys.entries(p):
                        if e['layer']:
                            self.assertEqual(picks[e['text']], ['legend', e['key'], 'label'])
            self.assertEqual(p, saved)

    def test_legacy_and_bound_axes_do_not_accept_each_others_labels(self):
        with patch.object(cad.RoadSheet, 'frame_left', 10), patch.object(cad.RoadSheet, 'double_frame', True):
            prior = make_pages()
        for left, group in ((34, prior), (54, self.pages)):
            for p in group:
                m, _ = view(p, {})
                if p['code'] == 'RD-03':
                    self.assertIsNone(m)
                    self.assertNotIn('world', p)
                    continue
                plan = p['code'] == 'RD-01'
                self.assertEqual(m['box'], [left, 42, 169 if plan else 305, 248])
                changed = deepcopy(p)
                v = next(o for o in layer(changed, 'GRID_TEXT') if o['y'] == 39)
                self.assertEqual(v['x'], left-20)
                v['x'] = 14 if left == 54 else 34
                self.assertIsNone(plot._preview_measure(changed, changed['ops']))

    def test_profile_extremes_preserve_axis_datum_and_selected_column(self):
        for stations in ([0, .001], list(range(-110, 111, 20)), list(range(0, 2201, 200))):
            for i in (0, len(stations)//2, len(stations)-1):
                p = page(model([(s, 1200+k, 1202+k) for k, s in enumerate(stations)]), i)
                q = p['longitudinal']
                curve = layer(p, 'PROFILE_TRACE')[0]['xy']
                self.assertAlmostEqual((curve[0][0]+curve[-1][0])/2, 170)
                self.assertGreaterEqual(curve[0][0], 60-1e-9)
                self.assertLessEqual(curve[-1][0], 280+1e-9)
                current = next(o for o in layer(p, 'PROFILE_SELECTED') if o['type'] == 'text')
                self.assertEqual((current['x'], current['y']), (curve[i][0], 50))
                self.assertGreater(text_span(current)[0], 50)
                table = layer(p, 'STATION_TABLE')
                self.assertIn(cad.label_station(stations[i]), [o['value'] for o in table if o['bold']])
                for y in {o['y'] for o in table}:
                    row = sorted(text_span(o) for o in table if o['y'] == y)
                    self.assertTrue(all(a[1] < b[0] for a, b in zip(row, row[1:])), row)

    def test_dxf_viewport_paper_and_model(self):
        for p in self.pages:
            for border in ('single', 'double', 'corner'):
                cfg = dict(frame=dict(border=border, color='#014678', width=50))
                rows, _, units, viewport = plot._records(plot.dxf(ink.apply(p, cfg)))
                _, _, w, h, cx, cy, height = viewport
                self.assertEqual((w, h), (420, 297))
                u = height/297
                self.assertAlmostEqual(u, p.get('world', (0, 0, 1))[2])

                def paper(x, y):
                    return (round(210+(x-cx)/u, 6), round(148.5-(y-cy)/u, 6))

                def vertices(coords):
                    n = len(coords)//2
                    return list(zip(coords[:n], coords[n:], strict=True))

                frames = [[paper(x, y) for x, y in vertices(points)] for tag, points in rows.values()
                          if tag[:2] == ('FRAME', 'LWPOLYLINE')]
                self.assertEqual(frames[0], MAIN)
                if border == 'double':
                    self.assertEqual(frames[1:], [OUTER])
                elif border == 'corner':
                    self.assertCountEqual([o[1] for o in frames[1:]], OUTER)
                else:
                    self.assertEqual(len(frames), 1)
                title = {paper(*points[:2]): tag[3] for tag, points in rows.values()
                         if tag[:2] == ('TITLE', 'TEXT')}
                self.assertEqual(title[320, 26.6], p['code'])
                self.assertEqual(title[365, 259.7], p['unit'])
                self.assertEqual(title[357.8, 259.7], p['ratio'])
                curves = {tag[0]: vertices(points) for tag, points in rows.values() if tag[1] == 'LWPOLYLINE'}
                if p['code'] == 'RD-03':
                    self.assertEqual(units, 4)
                    q = p['longitudinal']
                    for (x, _), row in zip(curves['PROFILE_TRACE'], route()[0]['sections'], strict=True):
                        self.assertAlmostEqual(x, 170+(row[0]-(q['start']+q['end'])/2)*1000/q['horizontal'])
                elif p['code'] == 'RD-01':
                    self.assertEqual(units, 6)
                    self.assertEqual(curves['ALIGNMENT'], [(900, 1000), (910, 1000), (925, 1000), (930, 1000)])
                else:
                    self.assertEqual(units, 6)
                    z = p['cross']['center'][2]
                    self.assertEqual(curves['DESIGN_LINE'], [(-4, z-.5), (0, z), (4, z-.5)])

    @unittest.skipUnless(find_spec('pypdf'), 'pypdf unavailable')
    def test_pdf_real_paths_in_mm_and_identity(self):
        if not self.fonts:
            self.skipTest('portable fonts unavailable')
        from pypdf import PdfReader
        for border in ('single', 'double', 'corner'):
            pages = [ink.apply(p, dict(frame=dict(border=border))) for p in self.pages]
            pdf = PdfReader(BytesIO(plot.pdf(pages)))
            for p, printed in zip(pages, pdf.pages, strict=True):
                self.assertAlmostEqual(float(printed.mediabox.width)*25.4/72, 420, places=3)
                self.assertAlmostEqual(float(printed.mediabox.height)*25.4/72, 297, places=3)
                self.assertIn(p['code'], printed.extract_text())
                paths = []
                for values, cmd in printed.get_contents().operations:
                    if cmd == b'cm' and values[0] != 1:
                        self.assertAlmostEqual(float(values[0]), 72/25.4, places=5)
                        self.assertEqual(values[0], values[3])
                    elif cmd == b'm':
                        paths.append([])
                    if cmd in (b'm', b'l'):
                        paths[-1].append((float(values[0]), 297-float(values[1])))
                self.assertEqual(paths[0], MAIN)
                if border == 'double':
                    self.assertEqual(paths[-1], OUTER)
                elif border == 'corner':
                    self.assertCountEqual([o[1] for o in paths[-4:]], OUTER)

    @unittest.skipUnless(shutil.which('pdftoppm') and find_spec('PIL'), 'optional PDF raster check')
    def test_pdf_printed_margins(self):
        if not self.fonts:
            self.skipTest('portable fonts unavailable')
        from PIL import Image
        # Render from memory at 4 pixels/mm. Account for half the 0.70 mm
        # frame stroke and raster rounding on each side of the centre line.
        for p in self.pages:
            result = subprocess.run([shutil.which('pdftoppm'), '-singlefile', '-scale-to', '1680', '-gray', '-'],
                                    input=plot.pdf([p], mono=True), check=True, capture_output=True, timeout=30,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            with Image.open(BytesIO(result.stdout)) as raster:
                bounds = raster.point(lambda v: 255 if v < 200 else 0).getbbox()
                for edge, mm in zip(bounds, (30, 10, 410, 287), strict=True):
                    self.assertLessEqual(abs(edge-4*mm), 2, (p['code'], bounds))


if __name__ == '__main__':
    unittest.main()
