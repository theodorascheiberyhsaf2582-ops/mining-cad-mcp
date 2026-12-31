"""Offline CAD preview tests. Only synthetic sheets, no application or project I/O."""
from copy import deepcopy
from importlib.util import find_spec
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
sys.path.insert(0, str(ROOT / 'tests'))
from test_cad_sheets import mine_state, road_data, pit_model
import cad_plot as plot
import cad_sheet as cad


def path(layer, xy, **kwargs):
    return dict(dict(type='path', layer=layer, xy=xy, color='#204a7d',
                     fill=None, dash=[], width=.25, closed=False), **kwargs)


def tick(x,y,word,align):
    return dict(type='text', layer='GRID_TEXT', x=x, y=y, value=word, size=3.,
                align=align, bold=False, color='#204a7d')


def plan():
    return dict(code='UG-02', unit='平面坐标 / m', ratio='1 : 500', world=(100, 400, .5),
                ops=[path('GRID_BORDER', [(34, 42), (305, 42), (305, 248), (34, 248)], closed=True),
                     path('FOCUS_AXIS', [(50, 100), (56, 92)]),
                     tick(14,39,'N / m','start'),tick(305,260,'E / m','end'),
                     tick(50,253.6,'125','middle'),tick(100,253.6,'150','middle'),
                     tick(31.4,101,'350','end'),tick(31.4,151,'325','end')])


def marker(layer, x=50, y=100):
    return dict(type='circle', layer=layer, x=x, y=y, radius=.92,
                width=.35, color='#204a7d', fill='#ffffff')


def project(m, p):
    x, y, u = m['world']
    return [x + p[0]*u, y - p[1]*u]


def vertices(m, layer):
    return [project(m, p) for g in m['snap'] if g['layer']==layer for p in g['points']]


class PreviewGeometry(unittest.TestCase):
    def test_calibration_and_zoom(self):
        src = plan()
        original = deepcopy(src)
        output = plot.preview_vectors(src)
        self.assertEqual(src, original)
        self.assertEqual(output['format'], 'cad-preview/1')
        root = ET.fromstring(output['svg'])
        self.assertEqual(root.get('viewBox'), '0 0 420 297')
        self.assertEqual(root.get('preserveAspectRatio'), 'xMidYMid meet')
        self.assertEqual((root.get('width'), root.get('height')), ('420mm', '297mm'))
        m = output['measure']
        self.assertEqual(m['box'], [34, 42, 305, 248])
        self.assertEqual(m['world'], [100, 400, .5])
        self.assertEqual(m['axes'], ['E', 'N'])
        self.assertEqual(vertices(m, 'FOCUS_AXIS'), [[125, 350], [128, 354]])
        for zoom in [.35, 1., 2.125, 12.]:
            pts = [((x*zoom + 14 - 14)/zoom, (y*zoom - 8 + 8)/zoom)
                   for x, y in m['snap'][0]['points']]
            self.assertAlmostEqual(math.dist(*map(lambda p: project(m, p), pts)), 5, places=10)

    def test_only_main_geometry_and_explicit_point_priority(self):
        src = plan()
        src['ops'].extend([marker('JUNCTION'), marker('FOCUS_NODE'), marker('VERTICAL'),
                           path('VERTICAL', [(48, 100), (52, 100)]),
                           path('SECTION_PROFILE', [(40, 50), (55, 60)]),
                           path('FOCUS_AXIS', [(302, 100), (320, 100)]),
                           marker('FOCUS_NODE', 311), marker('CONTROL'),
                           path('DIMENSION', [(40, 50), (60, 90)]),
                           path('ARROW', [(80, 110), (90, 120)]),
                           path('DRIFT_BOUNDARY', [(80, 90), (70, 90), (80, 100)],
                                color=None, fill='#264575', closed=True)])
        m = plot.preview_vectors(src)['measure']
        self.assertEqual([g['layer'] for g in m['snap']],
                         ['FOCUS_NODE', 'VERTICAL', 'FOCUS_AXIS', 'JUNCTION'])
        self.assertEqual(m['snap'][1]['points'], [[50, 100]])

    def test_untrusted_scale_units_or_frame_disable_measurement(self):
        for fields in [dict(code='P01'), dict(unit='图面毫米'), dict(unit='局部坐标 / m'),
                       dict(world=[]), dict(world=(0, 0, 0)), dict(world=(True, 0, 1)),
                       dict(world=(1, 1, math.inf)), dict(world=(1, math.nan, .5)),
                       dict(ratio='见图内'), dict(ratio='1:100')]:
            with self.subTest(fields=fields):
                result = plot.preview_vectors(dict(plan(), **fields))
                self.assertIsNone(result['measure'])
                self.assertIsNotNone(ET.fromstring(result['svg']))
        a, b, *tick_labels = plan()['ops']
        for ops in [[b], [a, a, b], [dict(a, closed=False), b],
                    [dict(a, xy=[(34, 42), (305, 43), (305, 248), (34, 248)]), b],
                    [marker('GRID_BORDER'), b], [a], [a, marker('FOCUS_NODE', 1, 1)]]:
            self.assertIsNone(plot.preview_vectors(dict(plan(), ops=ops+tick_labels))['measure'])

    def test_painter_order_dash_and_grayscale(self):
        src = plan()
        src['ops'].extend([path('ORE', [(40, 50), (50, 60), (90, 60)], closed=True,
                                dash=[3, 1.5, 1, 1.5], fill='#876521'), marker('FOCUS_NODE')])
        for mono in [False, True]:
            result = plot.preview_vectors(src, mono)
            root = ET.fromstring(result['svg'])
            nodes = list(root)[1:]  # first rectangle is blank A3 paper
            self.assertEqual(len(nodes), len(list(plot.primitives(src, mono))))
            self.assertNotIn('stroke', nodes[0].attrib)
            self.assertEqual(nodes[0].get('fill'), plot.style_color('#876521', mono, 'ORE', True))
            self.assertEqual(nodes[-2].get('stroke-dasharray'), '3 1.5 1 1.5')
            self.assertEqual(nodes[-2].get('d'), 'M40,50 50,60 90,60Z')
            self.assertEqual(nodes[-2].get('fill'), 'none')
            self.assertEqual(nodes[-1].get('r'), '0.92')
            for node, op in zip(nodes, plot.primitives(src, mono)):
                if op['type']=='text':
                    self.assertEqual(node.get('fill'), op['color'])
                    self.assertEqual(node.text, op['value'])
                    continue
                self.assertEqual(node.get('stroke'), op['color'])
                self.assertEqual(node.get('fill'), op['fill'] or 'none')
                if mono:
                    for color in [op['color'], op['fill']]:
                        if color:
                            self.assertEqual(color[1:3], color[3:5])
                            self.assertEqual(color[1:3], color[5:])

    def test_bounds_and_transport(self):
        src = plan()
        line = src['ops'][1]
        line['xy'] = [(50, 100), (56, 92)] * 12500
        out = plot.preview_vectors(src)
        self.assertEqual(len(out['measure']['snap'][0]['points']), 25000)
        with patch.object(plot, '_PREVIEW_LIMIT', 1000):
            self.assertIsNone(plot.preview_vectors(src)['measure'])
        line['xy'].append((51, 100))
        out = plot.preview_vectors(src)
        self.assertIsNone(out['measure'])
        self.assertLess(len(out['svg'].encode()), 2*1024**2)
        line['xy'] = [(50.123456789, 99.123456789)] * 100000
        self.assertIsNone(plot.preview_vectors(src))

    def test_reject_untrusted_attribute_values(self):
        for field, value in [('color', 'url(#paint)'), ('fill', 'red" onload="alert(1)'),
                             ('layer', 'FRAME"><image'), ('width', '1px'),
                             ('dash', ['1" onload="']), ('xy', [(35, 46), (math.nan, 40)])]:
            src = plan()
            src['ops'][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                plot.preview_vectors(src)


@unittest.skipUnless(find_spec('reportlab'), 'Requires the PDF font metrics')
class PreviewTextAndDrawings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest('Requires the portable font pack') from exc

    def test_xml_is_passive_and_text_uses_pdf_baseline_and_width(self):
        label = '中文  宽度 & "坡脚"  </text><script>1</script><image onload=\'x\'/>'
        ops = [dict(type='text', x=95, y=57, value=label, layer='NOTES',
                    align=a, size=3.7, bold=a=='middle', color='#264462')
               for a in ('start', 'middle', 'end')]
        out = plot.preview_vectors(dict(ops=ops, code='P01'))
        self.assertIsNone(out['measure'])
        svg = out['svg']
        root = ET.fromstring(svg)
        self.assertEqual([n.tag.split('}')[-1] for n in root], ['rect', 'text', 'text', 'text'])
        self.assertNotIn('<script', svg)
        self.assertIn('&lt;/text&gt;', svg)
        self.assertIn('&amp;', svg)
        self.assertIn('&quot;', svg)
        for n in root.iter():
            self.assertFalse(any(k.startswith('on') or 'href' in k or k=='style' for k in n.attrib))
        for n, op in zip(list(root)[1:], ops):
            self.assertEqual(n.text, label)
            self.assertEqual(n.get('text-anchor'), op['align'])
            self.assertEqual([n.get('x'), n.get('y')], ['95', '57'])
            self.assertEqual(n.get('font-weight'), '700' if op['bold'] else '400')
            self.assertEqual(n.get('lengthAdjust'), 'spacingAndGlyphs')
            self.assertAlmostEqual(float(n.get('textLength')), plot.text_width(label, 3.7, op['bold']), 8)

    def test_report_sheets_are_paper_only(self):
        import cad_report
        from test_cad_report import open_model, geo
        source = open_model()
        for code, options in [('P01', {}), ('A–A′', dict(section=True))]:
            raw = geo.plot(source, code=code, **options).encode('utf8')
            sheet = cad_report._sheet(raw, code, 'open', [120000, 500000])
            sheet.update(ratio='按原图签', unit='图面毫米')
            result = plot.preview_vectors(sheet)
            self.assertIsNone(result['measure'])
            self.assertEqual(len(ET.fromstring(result['svg'])) - 1,
                             len(list(plot.primitives(sheet, False))))

    def test_misaligned_axis_declarations_and_origin_markers(self):
        section = cad.normal_sheet(mine_state(), 1)
        cross = cad.cross_sheet(road_data(), '教学道路', 'b'*64, 1, True)
        for sheet, layer in [(section, 'SECTION_ORIGIN'), (cross, 'CENTER')]:
            with self.subTest(layer=layer):
                marker = next(o for o in sheet['ops'] if o['layer']==layer)
                rest = [o for o in sheet['ops'] if o['layer']!=layer]
                for ops in [rest,rest+[dict(marker,x=8,y=8)],sheet['ops']+[dict(marker,x=8,y=8)]]:
                    self.assertIsNone(plot.preview_vectors(dict(sheet,ops=ops))['measure'])
                self.assertIsNone(plot.preview_vectors(dict(sheet, ops=sheet['ops']+[marker]))['measure'])
                moved = deepcopy(sheet)
                next(o for o in moved['ops'] if o['layer']==layer)['x'] += 2
                self.assertIsNone(plot.preview_vectors(moved)['measure'])
                axis = next(o for o in sheet['ops'] if o['layer']=='GRID_TEXT'
                            and o['value'].endswith(' / m'))
                axis['value'] = 'E / m'
                self.assertIsNone(plot.preview_vectors(sheet)['measure'])


    def test_missing_or_shifted_tick_labels_disable_coordinate_readout(self):
        src = plan()
        self.assertIsNone(plot.preview_vectors(dict(src,world=(105,400,.5)))['measure'])
        self.assertIsNone(plot.preview_vectors(dict(src,world=(100,400.01,.5)))['measure'])
        swapped = deepcopy(src)
        swapped['ops'][2]['value'], swapped['ops'][3]['value'] = 'E / m', 'N / m'
        self.assertIsNone(plot.preview_vectors(swapped)['measure'])
        for index in range(2,8):
            ops = src['ops'][:index]+src['ops'][index+1:]
            self.assertIsNone(plot.preview_vectors(dict(src,ops=ops))['measure'])
        for edit in [dict(value='135'),dict(value='3…'),dict(align='end'),dict(x=53)]:
            bad = deepcopy(src)
            bad['ops'][4].update(edit)
            self.assertIsNone(plot.preview_vectors(bad)['measure'])

    def test_synthetic_main_views(self):
        mine = mine_state()
        road = road_data()
        summary = dict(ground=False, sides=[0, 0], flagged=0, worst=None)
        sheets = [cad.normal_sheet(mine, 1), cad.mine_sheet(mine, 1, True),
                  cad.mine_sheet(mine, 1, False), cad.pit_sheet(pit_model(), '青峰露天矿', 'a'*64),
                  cad.road_sheet(road, summary, '教学道路', 'b'*64, 1, True),
                  cad.cross_sheet(road, '教学道路', 'b'*64, 1, True),
                  cad.cross_sheet(road, '教学道路', 'b'*64, 1, True, series=True)]
        for sheet in sheets:
            with self.subTest(code=sheet['code']):
                result = plot.preview_vectors(sheet)
                self.assertLess(len(json.dumps(result, ensure_ascii=False).encode()), 4*1024**2)
                m = result['measure']
                self.assertIsNotNone(m)
                self.assertEqual(m['world'], list(sheet['world']))
                x0, y0, x1, y1 = m['box']
                self.assertTrue(all(x0<=x<=x1 and y0<=y<=y1 for g in m['snap'] for x,y in g['points']))
                self.assertEqual(m, plot.preview_vectors(sheet, True)['measure'])
                if sheet['code']=='UG-03':
                    self.assertEqual(m['axes'], ['U', 'V'])
                    self.assertEqual(m['snap'][0]['layer'], 'SECTION_POINT')
                    uv = vertices(m, 'SECTION_PROFILE')
                    for p, q in zip(uv, [(-1.5, 0), (1.5, 0), (1.5, 2.4), (-1.5, 2.4)]):
                        self.assertLess(math.dist(p, q), 1e-9)
                elif sheet['code'].startswith('RD-02'):
                    self.assertEqual(m['box'], [54, 42, 305, 248])
                    self.assertEqual(m['axes'], ['偏距', '高程'])
                    self.assertLess(math.dist(vertices(m, 'CENTER')[0], [0, 301]), 1e-9)
                elif sheet['code']=='RD-01':
                    self.assertEqual(m['box'], [54, 42, 169, 248])
                    self.assertFalse(any('PROFILE' in g['layer'] for g in m['snap']))
                    self.assertLess(math.dist(vertices(m, 'SELECTED')[0], [10000, 20050]), 1e-9)
                elif sheet['code'].startswith('UG-'):
                    self.assertAlmostEqual(math.dist(*vertices(m, 'FOCUS_AXIS')), 50)
                else:
                    self.assertIn('PIT_RIM', [g['layer'] for g in m['snap']])


if __name__ == '__main__':
    unittest.main()
