"""UG-04 tests using synthetic design axes, never a live working copy."""
from copy import deepcopy
from importlib.util import find_spec
from io import BytesIO
import json
import math
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    scripts = ROOT / 'skills' / mod / 'scripts'
    if scripts.is_dir():
        sys.path.insert(0, str(scripts))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cad_plot as plot
import cad_vent as vent
import cad_appearance as ink
import cad_keys as keys


def example():
    starts = [(0,0,115), (0,0,115), (125,20,118), (0,0,115), (125,20,118), (125,20,118), (0,0,115)]
    ends = [(125,20,118), (-90,35,97), (180,91,125), (-58,-78,111), (240,-42,115), (190,23,123), (30,86,110)]
    controls = [('door', 'closed'), ('regulator', 'throttled'), ('stopping', 'sealed'), ('curtain', 'lowered')]
    nodes = list(dict.fromkeys(starts + ends))
    segments = []
    for i, (a, b, q) in enumerate(zip(starts, ends, (4.21876, -2.34, 0., .000001, None, -1.e-8, 3.495))):
        r = dict(airway_id=i+1, start_m=list(a), end_m=list(b), start_node='N%02d'%nodes.index(a),
                 end_node='N%02d'%nodes.index(b), saved_m3s=q, independent_m3s=8.123)
        if i < len(controls):
            k, state = controls[i]
            ratio = [.25,.37,.64,.55][i]
            r['control'] = dict(kind=k, state=state, position=ratio, airway_id=i+1,
                                point_m=[x+(y-x)*ratio for x, y in zip(a,b)])
        segments.append(r)
    return dict(session='通风教学', revision='a'*64, state='clean', teaching=True,
                model=dict(flow_source='saved', saved_axes=dict(flow_axis='source', reversed_airways=[2]),
                           segments=segments))


def ops(sheet, layer):
    return [o for o in sheet['ops'] if o['layer'] == layer]


def read(sheet, i=1):
    return next(x for x in sheet['vent']['rows'] if x['id'] == i)


class VentSheet(unittest.TestCase):
    def test_recorded_door_types_are_independent_of_state_flow_and_window(self):
        status = example()
        row, window = status['model']['segments'][:2]
        window['control']['door_type'] = 'regulating'
        for kind, name in [('ordinary', '普通风门'), ('automatic', '自动风门'), ('regulating', '调节风门')]:
            for state, text, flow in [('closed', '关闭有漏风', -3.0), ('open', '开启', 0.0),
                                      ('throttled', '状态待核', None)]:
                with self.subTest(door=kind, state=state):
                    row['control'].update(door_type=kind, state=state)
                    row['saved_m3s'] = flow
                    before = deepcopy(status)
                    sheet = vent.vent_sheet(status, 1)
                    self.assertEqual(status, before)
                    expected = dict(ordinary=0, automatic=0, regulating=0, unknown=0)
                    expected[kind] = 1
                    self.assertEqual(sheet['vent']['door_types'], expected)
                    self.assertEqual(read(sheet)['door_type'], kind)
                    self.assertEqual(read(sheet)['q'], flow)
                    self.assertNotIn('door_type', read(sheet, 2))
                    facility = name+' · '+text
                    self.assertEqual(ops(sheet, 'VENT_REGISTER')[2]['value'], facility)
                    self.assertEqual(ops(sheet, 'VENT_DETAIL')[0]['value'], facility)
                    self.assertEqual(ops(sheet, 'VENT_LABEL')[0]['value'], 'V001   '+facility)
                    self.assertEqual(ops(sheet, 'VENT_REGISTER')[8]['value'], '调节风窗 · 调节中')
                    self.assertTrue(ops(sheet, 'VENT_REGULATOR'))
                    self.check_bounds(sheet)

    def test_unknown_type_never_guessed_or_copied_and_register_stays_legible(self):
        status = example()
        control = status['model']['segments'][0]['control']
        control.update(label='自动风门', memo='调节风门', resistance=42)
        for value in [None, 'automatic ', 'AUTO', 'regulator', '普通风门', True, 7, [], {'key': 'automatic'}]:
            with self.subTest(value=value):
                if value is not None:
                    control['door_type'] = value
                sheet = vent.vent_sheet(status, 1)
                self.assertEqual(read(sheet)['door_type'], 'unknown')
                self.assertEqual(sheet['vent']['door_types'], dict(ordinary=0, automatic=0, regulating=0, unknown=1))
                expected = '风门（门型待核） · 关闭有漏风'
                cell = ops(sheet, 'VENT_REGISTER')[2]
                self.assertEqual((cell['x'], cell['y'], cell['value']), (116, 196.8, expected))
                self.assertGreaterEqual(cell['size'], 3)
                self.assertLessEqual(plot.text_width(expected, cell['size'], cell['bold']), 45)
                self.assertEqual(ops(sheet, 'VENT_DETAIL')[0]['value'], expected)
                self.assertEqual(ops(sheet, 'VENT_LABEL')[0]['value'], 'V001   '+expected)
                self.assertNotIn('自动风门', str(sheet))
                self.assertNotIn('调节风门', str(sheet))
                self.check_bounds(sheet)

    def test_door_counts_are_for_the_local_register_even_when_position_is_unknown(self):
        status = example()
        rows = status['model']['segments']
        for row, kind in zip(rows, ('ordinary', 'automatic', 'regulating', None, 'automatic', 'ordinary', 'ordinary')):
            row['control'] = dict(kind='door', state='open', position=.5, door_type=kind)
        rows[0]['control']['position'] = None
        rows[4]['role'] = 'external'
        rows[5].update(start_node='unlinked-a', end_node='unlinked-b')
        status['report_air'] = dict(external_ids=[7])
        sheet = vent.vent_sheet(status, 1)
        self.assertEqual(sheet['shown'], [1, 2, 3, 4])
        self.assertEqual(sheet['vent']['control_count'], 5)
        self.assertEqual(sheet['vent']['excluded'], 2)
        self.assertEqual(sheet['vent']['door_types'], dict(ordinary=1, automatic=1, regulating=1, unknown=1))
        self.assertEqual(len(ops(sheet, 'VENT_ANCHOR')), 3)
        self.assertEqual(ops(sheet, 'VENT_LABEL')[0]['value'], 'V001')
        self.assertEqual(ops(sheet, 'VENT_REGISTER')[3]['value'], '位置待核')
        self.assertEqual(ops(sheet, 'VENT_DETAIL')[0]['value'], '普通风门 · 开启')
        self.assertIn('平面未定位', ops(sheet, 'VENT_DETAIL')[3]['value'])
        for row in rows:
            row.pop('control')
        empty = vent.vent_sheet(status, 1)['vent']
        self.assertEqual(empty['door_types'], dict(ordinary=0, automatic=0, regulating=0, unknown=0))
        self.assertFalse(any('door_type' in r for r in empty['rows']))

    def test_superposed_doors_keep_full_register_and_no_guessed_direction_arrows(self):
        status = example()
        for row in status['model']['segments']:
            row.update(start_m=[0, 0, 11], end_m=[0, 0, 19], start_node='A', end_node='B',
                       control=dict(kind='door', state='closed', position=.5))
        sheet = vent.vent_sheet(status, 1)
        self.assertFalse(any(s['arrow'] for s in sheet['vent']['rows']))
        self.assertEqual(sheet['vent']['door_types']['unknown'], 7)
        self.assertEqual([r['value'].split()[0] for r in ops(sheet, 'VENT_LABEL')],
                         ['V%03d' % i for i in sheet['shown']])
        self.assertEqual([r['value'] for r in ops(sheet, 'VENT_REGISTER')[2::6]], ['风门（门型待核） · 关闭有漏风']*7)
        self.check_bounds(sheet)

    def test_existing_door_style_stays_linked_and_does_not_restyle_regulator(self):
        status = example()
        status['model']['segments'][0]['control']['door_type'] = 'regulating'
        page = vent.vent_sheet(status, 1)
        entry, = [e for e in keys.entries(page) if e['key'] == 'VENT_DOOR']
        self.assertEqual(entry['label'], '风门')
        self.assertEqual(len(entry['mark']), 2)
        edited = ink.apply(page, dict(legend=dict(items=dict(VENT_DOOR=dict(sync=True, width=70, color='#441155')))))
        self.assertEqual(ops(page, 'VENT_REGULATOR'), ops(edited, 'VENT_REGULATOR'))
        self.assertEqual(ops(page, 'VENT_REGISTER'), ops(edited, 'VENT_REGISTER'))
        self.assertEqual(ops(page, 'VENT_LABEL'), ops(edited, 'VENT_LABEL'))
        self.assertEqual(page['vent'], edited['vent'])
        self.assertEqual(ops(edited, 'VENT_ANCHOR')[-1]['color'], '#441155')
        self.assertEqual(ops(page, 'VENT_ANCHOR')[:-1], ops(edited, 'VENT_ANCHOR')[:-1])
        for stroke in ops(edited, 'VENT_DOOR') + [edited['ops'][i] for i in entry['mark']]:
            self.assertEqual((stroke['width'], stroke['color']), (.7, '#441155'))
        for mono in (False, True):
            view = plot.preview_vectors(edited, mono)
            self.assertEqual(view['measure'], plot.preview_vectors(page, mono)['measure'])
            raw = plot.dxf(edited, mono)
            for text in ('调节风门 · 关闭有漏风', '调节风窗 · 调节中'):
                self.assertIn(text, view['svg'])
                self.assertIn(text.encode('utf8'), raw)
            self.assertEqual(plot.compare(raw, raw)['max_delta'], 0)

    @unittest.skipUnless(find_spec('pypdf'), 'PDF text reader unavailable')
    def test_colour_and_gray_pdf_preserve_all_three_door_descriptions(self):
        from pypdf import PdfReader
        for value, name in [('ordinary', '普通风门'), ('automatic', '自动风门'),
                            ('regulating', '调节风门'), (None, '风门（门型待核）')]:
            status = example()
            status['model']['segments'][0]['control']['door_type'] = value
            sheet = vent.vent_sheet(status, 1)
            for mono in (False, True):
                with self.subTest(door=value, mono=mono):
                    page, = PdfReader(BytesIO(plot.pdf([sheet], mono))).pages
                    text = page.extract_text()
                    self.assertEqual(text.count(name+' · 关闭有漏风'), 3)
                    self.assertIn('调节风窗 · 调节中', text)

    def test_design_geometry_and_source_are_unchanged(self):
        status = example()
        before = deepcopy(status)
        sheet = vent.vent_sheet(status, 1)
        self.assertEqual(status, before)
        self.assertEqual(sheet['selected'], 1)
        self.assertEqual(sheet['code'], 'UG-04')
        self.assertEqual(sheet['unit'], '平面坐标 / m')
        self.assertEqual(sheet['vent']['source'], 'saved')
        self.assertEqual(sheet['vent']['control_count'], 4)
        self.assertEqual(sheet['shown'], list(range(1, 8)))
        self.assertEqual(read(sheet)['q'], 4.21876)
        self.assertEqual(read(sheet)['point_m'], [31.25, 5., 115.75])
        self.assertEqual(read(sheet, 2)['direction'], 'reverse')
        self.assertEqual(read(sheet, 3)['direction'], 'zero')
        self.assertEqual(read(sheet, 4)['direction'], 'forward')
        self.assertEqual(read(sheet, 5)['direction'], 'missing')
        self.assertEqual(read(sheet, 6)['direction'], 'near')
        self.assertIsNone(read(sheet, 5)['q'])
        self.assertFalse(read(sheet, 6)['arrow'])
        ox, oy, scale = sheet['world']
        for p, expected in zip(ops(sheet, 'VENT_FOCUS')[0]['xy'], [(0, 0), (125, 20)]):
            self.assertAlmostEqual(ox+scale*p[0], expected[0])
            self.assertAlmostEqual(oy-scale*p[1], expected[1])
        anchor = ops(sheet, 'VENT_ANCHOR')[-1]
        self.assertAlmostEqual(ox+scale*anchor['x'], 31.25)
        self.assertAlmostEqual(oy-scale*anchor['y'], 5.)
        self.assertTrue(all(r['labelled'] for r in sheet['vent']['rows']))
        self.assertEqual(json.loads(json.dumps(sheet['vent'], allow_nan=False)), sheet['vent'])

    def test_arrows_follow_design_sign_once_and_only_for_nonzero(self):
        status = example()
        status['model']['segments'] = status['model']['segments'][:1]
        status['model']['saved_axes']['reversed_airways'] = [1]
        row = status['model']['segments'][0]
        for q in [5, -5, 2.e-7, -2.e-7, 0., -1.e-7, 1.e-7, None, float('nan'), True]:
            row['saved_m3s'] = q
            sheet = vent.vent_sheet(status, 1)
            trace = ops(sheet, 'VENT_FORWARD') + ops(sheet, 'VENT_REVERSE')
            if type(q) in (float, int) and abs(q) > 1.e-7:
                self.assertEqual(len(trace), 1 if q > 0 else 2)
                for op in trace:
                    a, tip, b = op['xy']
                    dx = tip[0]-(a[0]+b[0])/2
                    dy = tip[1]-(a[1]+b[1])/2
                    self.assertGreater((125*dx-20*dy)*q, 0)
                    self.assertAlmostEqual(125*dy+20*dx, 0)
            else:
                self.assertFalse(trace)
                self.assertFalse(read(sheet)['arrow'])
                if type(q) not in (float, int) or not math.isfinite(q):
                    self.assertIsNone(read(sheet)['q'])

    def test_facility_state_position_and_conflicts(self):
        status = example()
        row = status['model']['segments'][0]
        original = deepcopy(row['control'])
        for changes in (dict(position=None), dict(position=0.), dict(position=1), dict(position='0.4'),
                        dict(position=True), dict(point_m=[0, 0, 0]), dict(airway_id=2), dict(kind='other')):
            row['control'] = dict(original, **changes)
            sheet = vent.vent_sheet(status, 1)
            self.assertIsNone(read(sheet)['point_m'])
            self.assertIsNone(read(sheet)['position'])
            self.assertEqual(len(ops(sheet, 'VENT_ANCHOR')), 3)
            self.assertIn('位置待核', [o['value'] for o in ops(sheet, 'VENT_REGISTER')])
        for kind, (name, states) in vent._CONTROLS.items():
            for state, title in states.items():
                row['control'] = dict(kind=kind, state=state, position=.375, label='不得复制', flow_m3s=500)
                sheet = vent.vent_sheet(status, 1)
                caption = '风门（门型待核）' if kind == 'door' else name
                self.assertIn(caption+' · '+title, [o['value'] for o in ops(sheet, 'VENT_REGISTER')])
                self.assertNotIn('不得复制', str(sheet))
                self.assertEqual(read(sheet)['point_m'], [46.875, 7.5, 116.125])
                if state == 'sealed':
                    self.assertEqual(read(sheet)['direction'], 'conflict')
                    self.assertFalse(read(sheet)['arrow'])
        row['control'] = dict(original, state='throttled')
        self.assertIsNone(read(vent.vent_sheet(status, 1))['state'])

    def test_independent_missing_and_inconsistent_sources(self):
        status = example()
        model = status['model']
        model['flow_source'] = 'independent'
        sheet = vent.vent_sheet(status, 1)
        self.assertEqual(read(sheet)['q'], 8.123)
        self.assertEqual(sheet['vent']['source'], 'independent')
        status['flow_source'] = 'saved'
        sheet = vent.vent_sheet(status, 1)
        self.assertEqual(sheet['vent']['source'], 'none')
        self.assertTrue(all(r['q'] is None for r in sheet['vent']['rows']))
        model['flow_source'] = 'saved'
        model['saved_axes']['flow_axis'] = 'unknown'
        self.assertIsNone(read(vent.vent_sheet(status, 1))['q'])
        for row in model['segments']:
            row.pop('control', None)
            row['fixed_flow_m3s'] = 13.2
        self.assertIsNone(vent.vent_sheet(status, 1))
        model['saved_axes']['flow_axis'] = 'source'
        self.assertTrue(vent.vent_sheet(status, 1))

    def test_external_boundary_and_unusable_data(self):
        status = example()
        rows = status['model']['segments']
        rows[1]['role'] = 'external'
        rows[2]['airway_id'] = 239
        status['example'] = 'yunxiu_air'
        status['report_air'] = dict(external_ids=[7])
        sheet = vent.vent_sheet(status, 1)
        self.assertEqual(sheet['vent']['excluded'], 3)
        self.assertEqual(set(sheet['shown']), {1, 4, 5, 6})
        for i in (2, 239, 7, 900, 1.0, True):
            self.assertIsNone(vent.vent_sheet(status, i))
        for invalid in (None, {}, dict(status, state='pending'), dict(status, pending=['x']),
                        dict(status, settling=True)):
            self.assertIsNone(vent.vent_sheet(invalid, 1))
        rows[3]['start_m'][0] = float('inf')
        self.assertIsNone(vent.vent_sheet(status, 1))

    def test_overlapping_and_vertical_projections_have_no_guessed_arrows(self):
        status = example()
        rows = status['model']['segments']
        for i, row in enumerate(rows):
            row.update(start_m=[320860.7, 2510000., 100], start_node='N2',
                       end_m=[320860.7, 2510000., 20+10*i])
            if row.get('control'):
                row['control'].pop('point_m')
        sheet = vent.vent_sheet(status, 1)
        self.assertFalse(any(r['arrow'] for r in sheet['vent']['rows']))
        values = [o['value'] for o in ops(sheet, 'VENT_REGISTER')]
        self.assertIn('正向 · 下行', values)
        self.assertIn('反向 · 上行', values)
        self.check_bounds(sheet)
        rows[1]['end_m'][0] += 100
        rows[0]['end_m'][0] += 100
        sheet = vent.vent_sheet(status, 1)
        self.assertFalse(read(sheet)['arrow'])
        self.assertFalse(read(sheet, 2)['arrow'])

    def test_large_local_network_uses_ids_and_xyz(self):
        status = example()
        rows = status['model']['segments']
        rows[1]['start_m'][2] += .2
        rows[2]['start_node'] = 'Different'
        for i in range(8, 6001):
            rows.append(dict(airway_id=i, start_m=[0,0,115], end_m=[i, i % 37, 100],
                             start_node=rows[0]['start_node'], end_node=str(i), saved_m3s=2))
        rows[-1]['control'] = dict(kind='door', state='open', position=.9)
        sheet = vent.vent_sheet(status, 1)
        self.assertEqual(sheet['vent']['physical_count'], 6000)
        self.assertEqual(len(sheet['shown']), 7)
        self.assertIn(6000, sheet['shown'])
        self.assertNotIn(2, sheet['shown'])
        self.assertNotIn(3, sheet['shown'])
        self.assertEqual(sheet['shown'][0], 1)
        self.check_bounds(sheet)

    def test_clustered_facility_callouts(self):
        rng = random.Random(171)
        for _ in range(160):
            status = example()
            x, y = rng.uniform(1, 1.e6), rng.uniform(3.e6, 3.8e6)
            for row in status['model']['segments']:
                row.update(start_node='center', start_m=[x, y, 55],
                           end_m=[x+rng.uniform(-100, 100), y+rng.uniform(-100, 100), 65])
                if row.get('control'):
                    del row['control']['point_m']
                    row['control']['position'] = rng.uniform(.0001, .9999)
            sheet = vent.vent_sheet(status, 1)
            self.check_bounds(sheet)
            self.assertTrue(all(r['labelled'] for r in sheet['vent']['rows']))

    def check_bounds(self, sheet):
        self.assertTrue(list(plot.primitives(sheet, False)))
        boxes = []
        for op in ops(sheet, 'LABEL_BOX'):
            (x, y), _, (u, v), _ = op['xy']
            self.assertTrue(34 < x < u < 305 and 44 < y < v < 168)
            for a, b, c, d in boxes:
                self.assertTrue(u < a or c < x or v < b or d < y)
            boxes.append((x, y, u, v))
        texts = {}
        for op in sheet['ops']:
            if op['type'] != 'text':
                continue
            w = plot.text_width(op['value'], op['size'], op['bold'])
            x = op['x']-w*{'start':0, 'middle':.5, 'end':1}[op['align']]
            self.assertTrue(x >= 0 and x+w <= 420, op)
            for a,b in texts.setdefault(op['y'], []):
                self.assertTrue(x+w <= a or x >= b, op)
            texts[op['y']].append((x, x+w))

    def test_real_renderers_preserve_geometry_and_monochrome(self):
        sheet = vent.vent_sheet(example(), 1)
        self.check_bounds(sheet)
        before = deepcopy(sheet)
        for mono in (False, True):
            self.assertTrue(plot.preview_vectors(sheet, mono))
            self.assertTrue(plot.thumbnail(sheet, mono).startswith('iVBOR'))
            self.assertTrue(plot.pdf([sheet], mono).startswith(b'%PDF'))
            raw = plot.dxf(sheet, mono)
            self.assertIn(b'VENT_REVERSE', raw)
            self.assertIn(b'VENT_DOOR', raw)
            self.assertIn(b'UG-04', raw)
        self.assertEqual(before, sheet)


if __name__ == '__main__':
    unittest.main()
