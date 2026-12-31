"""Synthetic, isolated print and indexing checks. No native converter runs."""
import base64
from copy import deepcopy
from importlib.util import find_spec
import io
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_sheets import _Fixture, cad, plot
import cad_appearance as ink
import cad_keys as keys


def records(sheet, layer):
    return [o for o in sheet['ops'] if o['layer'] == layer]


def dots(sheet, layer):
    return [o for o in records(sheet, layer) if o['type'] == 'circle']


class Symbols(unittest.TestCase):
    def test_validation_and_protected_layers(self):
        for bad in [None, False, {}, [], 1, 'triangle', 'Diamond', 'path']:
            with self.assertRaises(ValueError):
                ink.validate('layers', {'SELECTED': {'symbol': bad}})
        with self.assertRaises(ValueError):
            ink.validate('frame', {'symbol': 'square'})
        for code, layer in [('RD-02-0001', 'CENTER'), ('UG-03', 'SECTION_ORIGIN'), ('UG-01', 'VERTICAL'),
                            ('UG-04', 'VENT_AXIS'), ('UG-04', 'VENT_FOCUS'),
                            ('RD-03', 'PROFILE_GROUND'), ('RD-03', 'PROFILE_SELECTED')]:
            s = self.page(code, layer)
            self.assertNotIn('symbol', ink.describe(s)['layers'][0]['source'])
            self.assertEqual(ink.apply(s, {'layers': {layer: {'symbol': 'cross'}}}), s)

    @staticmethod
    def page(code='UG-02', layer='JUNCTION'):
        op = dict(type='circle', x=71., y=39., radius=3., color='#752396', fill='#e7dab6',
                  width=.35, layer=layer)
        return dict(ops=[op], title='Symbols', code=code, world=(36000000., 2700000., .25))

    def test_shapes_are_closed_and_centred_in_svg_and_model_dxf(self):
        page = self.page()
        before = deepcopy(page)
        for symbol, count in [('circle', 0), ('square', 4), ('diamond', 4), ('cross', 12)]:
            rule = ink.validate('layers', {'JUNCTION': dict(symbol=symbol, point=120)})
            styled = ink.apply(page, {'layers': rule})
            self.assertEqual(dots(styled, 'JUNCTION')[0]['radius'], 3.6)
            for mono in (False, True):
                svg = ET.fromstring(plot.preview_vectors(styled, mono)['svg'])[-1]
                dxf = plot.dxf(styled, mono)
                audit = plot.compare(dxf, dxf)
                self.assertEqual(audit['max_delta'], 0)
                items = list(plot._records(dxf)[0].values())
                [(tag, positions)] = [(t,p) for t,p in items if t[0] == 'JUNCTION']
                self.assertEqual(len([t for t,p in items if t[0] == 'FILL_JUNCTION' and t[1] == 'HATCH']), 1)
                if not count:
                    self.assertTrue(svg.tag.endswith('}circle'))
                    self.assertEqual(tag[1], 'CIRCLE')
                    continue
                self.assertTrue(svg.tag.endswith('}path'))
                self.assertTrue(svg.attrib['d'].endswith('Z'))
                pts = [tuple(map(float,p.split(','))) for p in svg.attrib['d'][1:-1].split()]
                self.assertEqual(len(set(pts)), count)
                self.assertEqual((tag[1], tag[-1]), ('LWPOLYLINE', 1))
                self.assertEqual(len(positions), count*2)
                for i, (x,y) in enumerate(pts):
                    self.assertAlmostEqual(positions[i], 36000000+x*.25)
                    self.assertAlmostEqual(positions[i+count], 2700000-y*.25)
                    u,v = pts[(i+count//2)%count]
                    self.assertAlmostEqual((x+u)/2, 71)
                    self.assertAlmostEqual((y+v)/2, 39)
                self.assertEqual(pts[0], {'cross': (69.8,35.4), 'square': (67.4,35.4), 'diamond': (71.,35.4)}[symbol])
        self.assertEqual(page, before)

    @unittest.skipUnless(find_spec('pypdf') and find_spec('reportlab') and find_spec('PIL'), 'PDF/PNG libraries')
    def test_pdf_and_thumbnail_share_the_same_shape(self):
        from pypdf import PdfReader
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))
        images = set()
        for symbol, vertices in [('circle',0), ('square',4), ('diamond',4), ('cross',12)]:
            s = ink.apply(self.page(), {'layers': {'JUNCTION': dict(symbol=symbol)}})
            images.add(base64.b64decode(plot.thumbnail(s)))
            ops = PdfReader(io.BytesIO(plot.pdf([s]))).pages[0].get_contents().operations
            self.assertEqual(sum(op == b'l' for _,op in ops), max(0,vertices-1))
            self.assertEqual(any(op == b'c' for _,op in ops), not vertices)
            if vertices:
                self.assertIn(b'h', [op for _,op in ops])
        self.assertEqual(len(images), 4)


@unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'), 'Rendering libraries')
class SymbolSheets(_Fixture):
    def setUp(self):
        super().setUp()
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))
        self.road['sections'][0][8:10] = [.4, .0]
        self.road['gaps'] = [[0, 'left', .4]]

    def test_symbol_style_does_not_change_snap_centre_or_axis(self):
        seen = set()
        for mode in ('mine','road'):
            for page in cad._load(self.host, self.args(mode))[0]:
                if page['code'] == 'RD-03':
                    continue
                spec = ink.describe(page)
                changed = {r['key']: dict(symbol='cross', point=140) for r in spec['layers'] if 'symbol' in r['source']}
                s = ink.apply(page, {'layers': changed})
                before = plot.preview_vectors(page)['measure']
                self.assertIsNotNone(before)
                self.assertEqual(plot.preview_vectors(s)['measure'], before)
                seen.update(changed)
                if page['code'] in ('UG-01','UG-02'):
                    node = next(r for r in spec['layers'] if r['key'] == 'FOCUS_NODE')
                    self.assertIn('color', node['bindings']['FOCUS_AXIS'])
        self.assertTrue({'FOCUS_NODE','SECTION_POINT','OPEN_END','SELECTED','DESIGN_VERTEX'} <= seen)

    def test_road_marks_follow_layers_and_can_override_in_either_direction(self):
        page = cad._load(self.host, self.args('road'))[0][0]
        for key in ('OPEN_END','SELECTED'):
            entry = next(e for e in keys.entries(page) if e['key'] == key)
            i = entry['mark'][0]
            layer = {key: dict(symbol='square')}
            self.assertEqual(ink.apply(page, {'layers':layer})['ops'][i]['symbol'], 'square')
            for sync in (False, True):
                rule = {key: dict(symbol='diamond', sync=sync)}
                result = ink.apply(page, dict(layers=layer, legend=dict(items=rule)))
                self.assertEqual(result['ops'][i]['symbol'], 'diamond')
                self.assertEqual({o['symbol'] for o in dots(result,key)}, {'diamond' if sync else 'square'})

    def test_custom_heading_never_becomes_an_airway_identity(self):
        for page in cad._load(self.host,self.args())[0][:2]:
            s = ink.apply(page, dict(legend=dict(heading='V999 说明')))
            self.assertIn('V999 说明',[o['value'] for o in records(s,'LEGEND_TEXT')])
            identities = [o['value'] for o in records(s,'PANEL_TEXT') if o['value'].startswith('V')]
            self.assertTrue(identities and all(v.startswith('V001 ') for v in identities))
            tag, = [t for t,_ in plot._records(plot.dxf(s))[0].values() if 'V999 说明' in t]
            self.assertEqual(tag[0], 'LEGEND_TEXT')

    def test_shape_change_requires_fresh_preview_ticket(self):
        args = self.args('road', styles={'RD-01': dict(layers={'SELECTED': dict(symbol='square')})})
        first = self.call(dict(args,vectors=True))
        args['styles']['RD-01']['layers']['SELECTED']['symbol'] = 'cross'
        second = self.call(dict(args,vectors=True))
        self.assertNotEqual(first['ticket'], second['ticket'])
        self.assertEqual(first['vectors']['measure'], second['vectors']['measure'])
        self.assertNotEqual(first['vectors']['svg'], second['vectors']['svg'])
        with self.assertRaises(ValueError):
            self.call(dict(args,task='publish',ticket=first['ticket'],book=False,dwg=False))
        self.convert.assert_not_called()
