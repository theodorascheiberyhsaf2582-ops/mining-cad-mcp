"""Road sheet pen defaults and editable A3 vector output, synthetic data only."""
from copy import deepcopy
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_longitudinal import model, layer, page
import cad_appearance as ink
import cad_keys as keys
import cad_plot as plot
import cad_sheet as cad


AXIS = (6, 1.5, 1, 1.5)
STANDARD = {(): 'CONTINUOUS', (3, 1.5): 'MIN-DASH', AXIS: 'MIN-AXIS', (.5, 1.2): 'MIN-DOTS'}
PENS = {
    'RD-01': {'ALIGNMENT': (.18, AXIS), 'PAVEMENT_EDGE': (.18, ()), 'TERRAIN_20M': (.18, ())},
    'RD-02': {'DESIGN_LINE': (.70, ()), 'CENTER_LINE': (.18, AXIS),
              'EXISTING_GROUND': (.18, ()), 'GAP_LINE': (.35, (2, 1))},
    'RD-03': {'PROFILE_TRACE': (.70, ()), 'PROFILE_GROUND': (.18, ()), 'PROFILE_SELECTED': (.18, AXIS)},
}


def route():
    data = model([(0, 101, 102), (10, 102, 103), (25, 102, None), (30, 101, 103)])
    data.update(contours=[[1, -2, 0, 25, 2, 0]],
                groups=[dict(key='surface', faces=[1, 2, 4, 4, 2, 5, 4, 5, 7, 7, 5, 8, 7, 8, 10, 10, 8, 11])])
    for row in data['sections']:
        if not row[6]:
            row[8:] = [None, None]
            continue
        design = data['points'][3*row[1]+2]+100-.5
        row[6][1][0], row[7][1][0] = -4, 4
        row[8:] = [side[1][1]-design for side in row[6:8]]
        data['gaps'].extend([[row[0], side, delta] for side, delta in zip(('left', 'right'), row[8:])])
    return data, dict(ground=True, stations=4, flagged=3, sides=[3, 3], worst=(3, 'right', 4.5))


def strokes(sheet):
    return [o for o in sheet['ops'] if o.get('color') and o['type'] in ('path', 'circle')]


def pen(op):
    return op['width'], tuple(op.get('dash', ()))


def signed_steps(dash):
    """The PDF alternates ink and gap. An odd array repeats twice per full period."""
    cycle = tuple(dash) * (2 if len(dash) % 2 else 1)
    return tuple(-value if i % 2 else value for i, value in enumerate(cycle))


def dxf_records(raw):
    """Read the actual output, retaining every signed LTYPE segment."""
    lines = iter(raw.decode('utf8').splitlines())
    records = []
    for code, value in zip(lines, lines, strict=True):
        code = int(code)
        if code == 0:
            records.append({})
        if records:
            if code in (49, 74):
                records[-1].setdefault(code, []).append(float(value))
            else:
                records[-1][code] = value
    return records


def dxf_pens(raw):
    """Resolve layer defaults and entity overrides before looking up LTYPE steps."""
    records = dxf_records(raw)
    patterns = {row[2].upper(): tuple(row.get(49, ())) for row in records if row[0] == 'LTYPE'}
    layers = {row[2]: row for row in records if row[0] == 'LAYER'}
    for row in records:
        if row[0] not in ('LINE', 'LWPOLYLINE', 'CIRCLE') or row.get(8) not in layers:
            continue
        style = layers[row[8]] | row
        kind = style[6].upper()
        yield row[8], int(style[370]), kind, patterns[kind]


class RoadPens(unittest.TestCase):
    def setUp(self):
        self.fonts = False
        if find_spec('reportlab'):
            try:
                plot._fonts()
                self.fonts = True
            except ValueError:
                pass
        if not self.fonts:
            self.enterContext(patch.object(plot, 'text_width', lambda s, size, bold=False: len(s)*size*.75))
        self.data, summary = route()
        self.pages = []
        for scope in (dict(index=0), dict(batch=0)):
            self.pages += cad._road_drawings(self.data, summary, dict(name='模拟路线', **scope), 'c'*64)

    def test_main_legend_and_numbered_sheets(self):
        self.assertEqual([p['code'] for p in self.pages],
                         ['RD-01', 'RD-02', 'RD-03', 'RD-02-0001', 'RD-02-0002', 'RD-02-0004'])
        for p in self.pages:
            with self.subTest(code=p['code']):
                self.assertEqual({o['width'] for o in strokes(p)}, {.18, .35, .70})
                self.assertTrue(all(not o['width'] for o in p['ops'] if not o['color']))
                marks = {e['key']: p['ops'][e['mark'][0]] for e in keys.entries(p)}
                for key, expected in PENS[keys.family(p['code'])].items():
                    paths = [o for o in layer(p, key) if o['type'] == 'path']
                    self.assertTrue(paths, key)
                    self.assertEqual({pen(o) for o in paths}, {expected})
                    self.assertEqual(pen(marks[key]), expected)
                    self.assertEqual(marks[key]['color'], paths[0]['color'])
        self.assertEqual(layer(self.pages[0], 'ALIGNMENT')[0]['xy'][0],
                         tuple(layer(self.pages[0], 'SELECTED')[0][k] for k in ('x', 'y')))

    def test_ground_gap_single_and_unknown(self):
        p = self.pages[2]
        self.assertEqual([o['type'] for o in layer(p, 'PROFILE_GROUND')], ['path', 'circle'])
        trace = layer(p, 'PROFILE_TRACE')[0]['xy']
        run, point = layer(p, 'PROFILE_GROUND')
        self.assertEqual([x for x, y in run['xy']], [x for x, y in trace[:2]])
        self.assertEqual((point['x'], point['width']), (trace[-1][0], .18))
        absent = page(self.data, verified=False)
        styled = ink.apply(absent, dict(legend=dict(items={'PROFILE_GROUND': dict(
            label='有地面', sync=True, color='#123abc', width=50, dash='axis')})))
        self.assertFalse(layer(styled, 'PROFILE_GROUND'))
        self.assertIn('原地面缺测，未绘线', [o['value'] for o in layer(styled, 'LEGEND_TEXT')])

    def test_layer_and_synced_legend_overrides_leave_measurement_unchanged(self):
        for p in self.pages:
            key = next(iter(PENS[keys.family(p['code'])]))
            original = deepcopy(p)
            snap = plot._preview_measure(p, p['ops'])
            if p['code'] == 'RD-03':
                self.assertIsNone(snap)
                self.assertNotIn('world', p)
            else:
                self.assertIn(key, [o['layer'] for o in snap['snap']])
                ox, oy, u = p['world']
                x, y = layer(p, key)[0]['xy'][0]
                self.assertAlmostEqual(ox+x*u, 900 if key == 'ALIGNMENT' else -4)
                self.assertAlmostEqual(oy-y*u, 1000 if key == 'ALIGNMENT' else p['cross']['center'][2]-.5)
            rule = dict(width=50, dash='dot', color='#345678')
            for style in (dict(layers={key: rule}), dict(legend=dict(items={key: dict(rule, sync=True)}))):
                styled = ink.apply(p, style)
                e = next(e for e in keys.entries(p) if e['key'] == key)
                sample = styled['ops'][e['mark'][0]]
                self.assertEqual(pen(sample), (.50, (.5, 1.2)))
                self.assertEqual(pen(layer(styled, key)[0]), pen(sample))
                self.assertEqual(plot._preview_measure(styled, styled['ops']), snap)
                self.assertEqual(p, original)

    def test_dxf_effective_group_370_and_linetype(self):
        for p in self.pages:
            for mono in (False, True):
                with self.subTest(code=p['code'], mono=mono):
                    for o, actual in zip(strokes(p), dxf_pens(plot.dxf(p, mono)), strict=True):
                        w, dash = pen(o)
                        layer_name, weight, kind, steps = actual
                        self.assertEqual((layer_name, weight, steps), (o['layer'], round(w*100), signed_steps(dash)))
                        if dash in STANDARD:
                            self.assertEqual(kind, STANDARD[dash])
                        else:
                            self.assertRegex(kind, r'^MIN-P-[A-F0-9]{20}$')

    @unittest.skipUnless(find_spec('pypdf'), 'pypdf unavailable')
    def test_each_pdf_stroke_and_dash_in_color_and_mono(self):
        if not self.fonts:
            self.skipTest('portable fonts unavailable')
        from pypdf import PdfReader
        for mono in (False, True):
            pdf = PdfReader(BytesIO(plot.pdf(self.pages, mono)))
            for p, printed in zip(self.pages, pdf.pages, strict=True):
                with self.subTest(code=p['code'], mono=mono):
                    ops = printed.get_contents().operations
                    widths = [float(v[0]) for v, op in ops if op == b'w']
                    patterns = [tuple(map(float, v[0])) for v, op in ops if op == b'd']
                    self.assertEqual(list(zip(widths, patterns, strict=True)), list(map(pen, strokes(p))))
                    actual = [(w/100, steps) for _, w, _, steps in dxf_pens(plot.dxf(p, mono))]
                    self.assertEqual(actual, list(zip(widths, map(signed_steps, patterns), strict=True)))


if __name__ == '__main__':
    unittest.main()
