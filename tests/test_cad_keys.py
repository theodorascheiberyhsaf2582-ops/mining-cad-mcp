"""Legend and layer bindings tested on synthetic sheets. No project access."""
from copy import deepcopy
from pathlib import Path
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

import cad_keys as keys
import cad_longitudinal
import cad_pit_section
import cad_report
import cad_sheet as cad
import design_geometry as geo
from test_cad_pit_section import surface
from test_cad_report import open_model
from test_cad_sheets import mine_state, pit_model, road_data


def underground():
    m = geo.Model(dict(
        mode='underground', name='example', crs='demo', z_datum='teaching', zmin=0, zmax=100,
        boundary=[[0,0],[500,0],[500,500],[0,500]],
        blocks=[dict(id='A', x=250, y=250, z=15, dx=15, dy=15, dz=10, material='ore', grade_pct=12),
                dict(id='B', x=270, y=250, z=15, dx=15, dy=15, dz=10, material='waste'),
                dict(id='C', x=230, y=250, z=15, dx=15, dy=15, dz=10)],
        underground=dict(levels=[15], width=4, height=3,
                         access=[[50,50,40],[100,250,15]],
                         drifts=[dict(id='D1', path=[[100,250,15],[250,250,15]])],
                         stopes=[dict(id='S1', zmin=10, zmax=30, ring=[[200,200],[300,200],[300,300],[200,300]])])))
    rings = m.underground()
    m.choose()
    m.section(rings)
    return m


def road():
    data = road_data()
    data.update(check=dict(ground_checked=True, station_count=3),
                contours=[[-5, 20, 0, 5, 20, 0]], gaps=[[50, 'left']])
    data['sections'][1][6:] = [[[0, 302], [-4, 301.9]], [[0, 302], [4, 300.9]], 1, 0]
    return data


def plan(data):
    summary = dict(stations=3, ground=True, sides=[1, 0], flagged=1, worst=None)
    return cad.road_sheet(data, summary, '路线', 'a'*64, 1)


def bindings(sheet, layer):
    linked = keys.linked(sheet)
    return [linked.get(i) for i, o in enumerate(sheet['ops']) if o['layer'] == layer]


class LegendBindings(unittest.TestCase):
    def inspect_sheet(self, sheet):
        before = deepcopy(sheet)
        pairs = keys.entries(sheet)
        by_key = {p['key']: p for p in pairs}
        self.assertEqual(len(pairs), len(by_key))
        linked = keys.linked(sheet)
        self.assertEqual(sheet, before)
        ops = sheet['ops']
        for op in ops:
            self.assertRegex(keys.label(op['layer']), '[一-龥]', op['layer'])
        self.assertEqual([i for i, op in enumerate(ops) if op['type'] == 'text'
                          and op['layer'] in ('LEGEND', 'LEGEND_TEXT') and op['value'] != '本图图例'],
                         [p['text'] for p in pairs])
        for p in pairs:
            self.assertRegex(p['key'], '^[A-Z][A-Z0-9_]*$')
            self.assertEqual(p['label'], ops[p['text']]['value'])
            self.assertTrue(p['mark'])
            for i in p['mark']:
                self.assertEqual(ops[i]['layer'], 'LEGEND')
                self.assertIn(ops[i]['type'], ('path', 'circle'))
                self.assertNotIn(i, linked)
            if p['layer']:
                self.assertTrue(any(ops[i]['layer'] == p['layer'] and k == p['key'] for i, k in linked.items()))
        for i, key in linked.items():
            self.assertIn(ops[i]['type'], ('circle', 'path'))
            self.assertNotIn(ops[i]['layer'], ('LEGEND', 'FRAME', 'TITLE', 'TABLE', 'SCALE', 'PANEL'))
            self.assertIn(key, by_key)
        return by_key

    def test_families_and_fill_labels(self):
        for code in ('OP-01', 'OP-02', 'UG-01', 'UG-02', 'UG-03', 'UG-04', 'RD-01', 'RD-02', 'RD-03'):
            self.assertEqual(keys.family(code), code)
        for code in ('RD-02-0001', 'RD-02-11111', 'RD-02-12345678'):
            self.assertEqual(keys.family(code), 'RD-02')
        for code, group in [('P01', 'PLAN'), ('A–A′', 'SECTION'), ('B01', 'BENCH'), ('L100', 'LEVEL'),
                            ('M00', 'BLOCK_SECTION'), ('M01', 'BLOCK_PLAN'), ('M122', 'BLOCK_PLAN')]:
            self.assertEqual(keys.family(code), group)
        for code in (None, 'B00', 'M1', 'M001', 'RD-02-1', 'RD-02-1A12', 'P02', 'A-A'):
            self.assertEqual(keys.family(code), 'OTHER')
        self.assertEqual(keys.label('FILL_FRAME'), keys.label('FRAME')+'填充')
        self.assertEqual(keys.label('NEW_LAYER'), 'NEW_LAYER')

    def test_pit_plan_and_cut(self):
        pairs = self.inspect_sheet(cad.pit_sheet(pit_model(), '露天', 'a'*64))
        self.assertEqual(len(pairs), 8)
        self.assertEqual(pairs['INDUSTRY_AND_MINERAL']['layer'], '')
        section = cad_pit_section.pit_section_sheet(surface(), '露天', 'a'*64)
        pairs = self.inspect_sheet(section)
        self.assertEqual(set(pairs), {'PIT_SEC_'+k for k in cad_pit_section._STYLE})
        self.assertTrue(all(p['layer'] for p in pairs.values()))

    def test_mine_axes_projection_and_normal_section(self):
        mine = mine_state()
        level_only = cad.mine_sheet(mine, 1, True)
        self.assertFalse(self.inspect_sheet(level_only)['RAMP_AXIS']['layer'])
        self.assertNotIn('RAMP_AXIS', keys.linked(level_only).values())
        rows = mine['model']['segments']
        rows[2]['end_m'][2] = rows[3]['start_m'][2] = rows[3]['end_m'][2] = 83
        for local in (False, True):
            sheet = cad.mine_sheet(mine, 1, local)
            entries = self.inspect_sheet(sheet)
            self.assertEqual(set(entries), {'FOCUS_AXIS', 'LEVEL_AXIS', 'RAMP_AXIS', 'DRIFT_BOUNDARY'})
            for layer in entries:
                self.assertEqual(set(bindings(sheet, layer)), {layer})
            self.assertEqual(bindings(sheet, 'FOCUS_NODE'), ['FOCUS_AXIS']*2)
            self.assertNotIn('LEVEL_AXIS', bindings(sheet, 'DRIFT_BOUNDARY'))
            self.assertTrue(all(x is None for x in bindings(sheet, 'VERTICAL')))
        sheet = cad.normal_sheet(mine, 1)
        self.assertEqual(self.inspect_sheet(sheet), {})
        self.assertEqual(keys.linked(sheet), {})

    def test_vent_multipart_legend_and_anchors(self):
        import cad_vent
        from test_cad_vent import example
        sheet = cad_vent.vent_sheet(example(), 1)
        pairs = self.inspect_sheet(sheet)
        self.assertEqual(list(pairs), list(cad_vent.LEGEND))
        for key, p in pairs.items():
            self.assertEqual(len(p['mark']), len(cad_vent.LEGEND[key][3]))
            self.assertEqual(key, p['layer'])
        self.assertEqual(bindings(sheet, 'VENT_ANCHOR'),
                         ['VENT_CURTAIN', 'VENT_STOPPING', 'VENT_REGULATOR', 'VENT_DOOR'])
        del sheet['ops'][pairs['VENT_DOOR']['mark'][0]]
        self.assertNotIn('VENT_DOOR', {p['key'] for p in keys.entries(sheet)})
        self.assertIsNone(bindings(sheet, 'VENT_ANCHOR')[-1])

    def test_plan_optional_items_and_point_symbols(self):
        for edge in (True, False):
            for contours in (True, False):
                d = road()
                if not edge:
                    del d['groups']
                if not contours:
                    del d['contours']
                sheet = plan(d)
                pairs = self.inspect_sheet(sheet)
                self.assertEqual('PAVEMENT_EDGE' in pairs, edge)
                self.assertEqual('TERRAIN_20M' in pairs, contours)
                for key in ('OPEN_END', 'SELECTED'):
                    self.assertEqual(sheet['ops'][pairs[key]['mark'][0]]['type'], 'circle')
                self.assertEqual(bindings(sheet, 'SELECTED'), ['SELECTED']*2)
                self.assertEqual(bindings(sheet, 'OPEN_END'), ['OPEN_END'])

    def test_individual_and_series_sections_only_link_flagged_side(self):
        for serial in (True, False):
            sheet = cad.cross_sheet(road(), '路线', 'a'*64, 1, series=serial)
            self.assertEqual(len(self.inspect_sheet(sheet)), 4)
            self.assertEqual(keys.family(sheet['code']), 'RD-02')
            self.assertEqual(bindings(sheet, 'ENDPOINT'), ['GAP_LINE', None])
            self.assertEqual(bindings(sheet, 'GAP_POINT'), ['GAP_LINE'])
            self.assertEqual(bindings(sheet, 'CENTER_GROUND'), ['EXISTING_GROUND'])
            self.assertEqual(bindings(sheet, 'CENTER_DIFFERENCE'), [None])
            del sheet['cross']
            self.assertEqual(bindings(sheet, 'ENDPOINT'), [None, None])
        empty = cad.cross_sheet(road_data(), '路线', 'a'*64, 0)
        pairs = self.inspect_sheet(empty)
        self.assertFalse(pairs['GAP_LINE']['layer'])
        self.assertFalse(pairs['EXISTING_GROUND']['layer'])

    def test_longitudinal_shared_selection_layer_and_missing_ground(self):
        for known, i in ((True, 1), (True, 0), (False, 1)):
            sheet = cad_longitudinal.longitudinal_sheet(road(), dict(stations=3, ground=known), '路线', 'a'*64, i)
            pairs = self.inspect_sheet(sheet)
            self.assertEqual(bool(pairs['PROFILE_GROUND']['layer']), known)
            self.assertEqual(pairs['PROFILE_GROUND']['label'], '中桩原地面高程' if known else '原地面缺测，未绘线')
            marks = ['PROFILE_GROUND'] if known and i == 1 else []
            self.assertEqual(bindings(sheet, 'PROFILE_SELECTED'), ['PROFILE_SELECTED', None, *marks, 'PROFILE_TRACE'])

    def test_sealed_reports_match_public_generator_in_both_modes(self):
        seen = set()
        for m in (open_model(), underground()):
            drawings = [('P01', {}), ('A–A′', dict(section=True)),
                        ('B01', dict(plane=m.units[0])) if m.open else ('L01', dict(plane=15)),
                        ('M00', dict(section=True, detail=True)), ('M01', dict(plane=15, detail=True))]
            pages = cad_report.read_sheets((code, geo.plot(m, code=code, **args).encode('utf8'))
                                           for code, args in drawings)
            for sheet in pages:
                pairs = self.inspect_sheet(sheet)
                self.assertTrue(pairs)
                self.assertTrue(all(p['layer'] for p in pairs.values()))
                self.assertNotIn('ACCESS' if m.open else 'ROAD', pairs)
                seen.update(pairs)
        self.assertEqual(seen, {'CONTACT', 'BOUNDARY', 'SECTION_AXIS', 'TOE', 'CREST', 'ROAD', 'STOPE',
                                'ACCESS', 'DRIFT', 'LEVEL', 'TERRAIN', 'PIT', 'CAP', 'CUT', 'ORE', 'SLICE',
                                'UNCLASSIFIED', 'WASTE'})

    def test_order_style_changes_and_unrecognised_pairs(self):
        for bad in (None, {}, dict(code='OP-01', ops=[None]), dict(code='RD-02', ops=None)):
            self.assertEqual(keys.entries(bad), [])
            self.assertEqual(keys.linked(bad), {})
        sheet = plan(road())
        pairs = keys.entries(sheet)
        ops = sheet['ops']
        reordered = [ops[i] for p in reversed(pairs) for i in [*p['mark'], p['text']]]
        rest = [o for o in ops if o['layer'] not in ('LEGEND', 'LEGEND_TEXT')]
        sheet['ops'] = rest + reordered
        for op in sheet['ops']:
            op['color'] = '#888888'
        found = self.inspect_sheet(sheet)
        self.assertEqual(list(found), [p['key'] for p in reversed(pairs)])
        reordered[1]['value'] = '新符号'
        reordered[2]['type'] = 'path'
        sheet['ops'].extend(reordered[-2:])
        self.assertEqual({p['key'] for p in keys.entries(sheet)}, {'TERRAIN_20M', 'PAVEMENT_EDGE'})
        sheet['code'] = 'UG-03'
        self.assertEqual(keys.entries(sheet), [])
        self.assertEqual(keys.linked(sheet), {})


if __name__ == '__main__':
    unittest.main()
