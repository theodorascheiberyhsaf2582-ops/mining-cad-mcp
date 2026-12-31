"""Synthetic A3 point-to-style bindings. No external project or CAD process."""
import base64
from copy import deepcopy
import gzip
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_sheets import _Fixture, cad, mine_state, pit_model, plot
from test_cad_keys import geo, plan, road, surface, underground
from test_cad_vent import example
import cad_appearance as ink
import cad_keys as keys
import cad_longitudinal
import cad_pit_section
import cad_report
import cad_vent


def picked(view):
    data = view['pick']
    return [None if i == -1 else data['targets'][i] for i in data['index']]


def render(page, config=None, mono=False):
    config = config or {}
    return plot.preview_vectors(ink.apply(page, config), mono,
                                pick=ink.pick_resolver(page, config, ink.describe(page)))


def by_layer(page, view, layer):
    # For native pages without extra or suppressed frame operations only.
    return [t for o, t in zip(page['ops'], picked(view), strict=True) if o['layer'] == layer]


@unittest.skipUnless(find_spec('reportlab'), 'PDF font metrics')
class PickTargets(unittest.TestCase):
    def setUp(self):
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))

    def check_index(self, page, view):
        data = view['pick']
        self.assertEqual(set(data), {'format', 'targets', 'index'})
        self.assertEqual(data['format'], 'cad-pick/1')
        svg = ET.fromstring(view['svg'])
        self.assertTrue(svg[0].tag.endswith('}rect'))
        self.assertEqual(len(svg)-1, len(data['index']))
        self.assertTrue(all(n.tag.rsplit('}', 1)[1] in {'text', 'path', 'circle'} for n in svg[1:]))
        self.assertEqual(set(data['index'])-{-1}, set(range(len(data['targets']))))
        self.assertEqual(len({tuple(t) for t in data['targets']}), len(data['targets']))
        spec = ink.describe(page)
        families = {s: {r['key']: r for r in spec[s]} for s in ('layers', 'legend')}
        for scope, key, field in data['targets']:
            if scope == 'frame':
                self.assertEqual(key, '')
                allowed = {'color', 'textColor'}
                if spec['framed']:
                    allowed.update({'accent', 'panel', 'border', 'banner', 'reference'})
                self.assertIn(field, allowed)
            elif scope == 'legend' and not key:
                self.assertTrue(spec['heading'])
                self.assertEqual(field, 'heading')
            else:
                row = families[scope][key]
                self.assertFalse(row.get('fixed'))
                if field and not (scope == 'legend' and field == 'label'):
                    self.assertIn(field, row['source'])

    def test_native_and_report_families(self):
        m = underground()
        pages = [cad.pit_sheet(pit_model(), '露天', 'a'*64),
                 cad_pit_section.pit_section_sheet(surface(), '露天', 'a'*64),
                 cad.mine_sheet(mine_state(), 1, False), cad.mine_sheet(mine_state(), 1, True),
                 cad.normal_sheet(mine_state(), 1), cad_vent.vent_sheet(example(), 1),
                 plan(road()), cad.cross_sheet(road(), '路线', 'a'*64, 1, series=True),
                 cad_longitudinal.longitudinal_sheet(road(), dict(stations=3, ground=False), '路线', 'a'*64, 1)]
        pages += cad_report.read_sheets((code, geo.plot(m, code=code, **opts).encode('utf8'))
                                        for code, opts in [('P01', {}), ('A–A′', dict(section=True)),
                                                           ('L01', dict(plane=15)),
                                                           ('M00', dict(section=True, detail=True)),
                                                           ('M01', dict(plane=15, detail=True))])
        for page in pages:
            with self.subTest(code=page['code']):
                before = deepcopy(page)
                catalog = ink.describe(page)
                settings = {'legend': {'heading': 'V999 说明', 'items': {
                    row['key']: {'label': '同名', 'sync': True, 'color': '#337733'}
                    for row in catalog['legend']}}}
                config = ink.normalize({catalog['family']: settings})[catalog['family']]
                for mono in (True, False):
                    view = render(page, config, mono)
                    self.check_index(page, view)
                    if catalog['heading']:
                        self.assertIn(['legend', '', 'heading'], picked(view))
                    for row in catalog['legend']:
                        self.assertEqual(picked(view).count(['legend', row['key'], 'label']), int(not row['fixed']))
                    pick = view.pop('pick')
                    self.assertEqual(view, plot.preview_vectors(ink.apply(page, config), mono))
                    if mono:
                        gray = pick
                    else:
                        self.assertEqual(pick, gray)
                self.assertEqual(page, before)

    def test_frame_suppression_append_and_safety_notes(self):
        page = cad.mine_sheet(mine_state(), 1, True)
        first = picked(render(page))
        self.assertEqual(first[0], ['frame', '', 'border'])
        self.assertEqual(first[1], ['frame', '', 'color'])
        self.assertEqual(first[2], ['frame', '', 'accent'])
        self.assertIn(['frame', '', 'panel'], first)
        self.assertIn(['frame', '', 'reference'], first)
        self.assertIn(['frame', '', 'textColor'], first)
        self.assertEqual(len(first), len(page['ops']))
        for i, op in enumerate(page['ops']):
            if (op['layer'] == 'LABEL_BOX' or op['layer'] == 'TITLE' and op['type'] == 'text' and
                    (op['value'] == '教学复核' or op['y'] > 280)):
                self.assertIsNone(first[i])
            if op['layer'] == 'PANEL_TEXT' and op['value'].startswith('V001 '):
                self.assertIsNone(first[i])
        self.assertEqual(picked(render(page, {'frame': {'border': 'single'}})), first[1:])
        view = render(page, {'frame': dict(border='corner', banner='样图', reference='A',
                                           accent='#234567', panel='#cccccc')})
        self.assertEqual(picked(view), first[1:] + [['frame', '', 'border']]*4 + [['frame', '', 'banner']])
        self.assertEqual(ET.fromstring(view['svg'])[-1].text, '样图')

    def test_split_report_fill_order_and_read_only(self):
        shape = dict(type='path', color='#112244', fill='#774422', width=.25, dash=[], closed=True,
                     xy=[(5, 5), (20, 5), (5, 20)])
        page = dict(code='P01', ops=[dict(shape, layer='PAPER'), dict(shape, layer='FRAME', color=None),
                                    dict(shape, layer='GRID', fill=None), dict(shape, layer='ORE'),
                                    dict(shape, layer='WASTE', color=None), dict(shape, layer='LEGEND'),
                                    dict(shape, layer='LABEL_BOX')])
        view = render(page)
        self.check_index(page, view)
        self.assertEqual(picked(view), [['layers', 'ORE', 'fill'], ['layers', 'WASTE', 'fill'], None,
                                        ['layers', 'GRID', 'color'], ['layers', 'ORE', 'color'], None, None])

    def test_logical_circle_and_synced_legend_are_separate(self):
        page = plan(road())
        e = next(e for e in keys.entries(page) if e['key'] == 'SELECTED')
        for sync in (False, True):
            settings = dict(layers={'SELECTED': dict(symbol='cross')},
                            legend=dict(items={'SELECTED': dict(symbol='square', sync=sync)}))
            view = render(page, settings)
            expected = ['legend' if sync else 'layers', 'SELECTED', 'symbol']
            self.assertEqual(by_layer(page, view, 'SELECTED'), [expected]*2)
            self.assertEqual(picked(view)[e['mark'][0]], ['legend', 'SELECTED', 'symbol'])
            self.assertEqual(picked(view)[e['text']], ['legend', 'SELECTED', 'label'])
            self.assertTrue(ET.fromstring(view['svg'])[e['mark'][0]+1].tag.endswith('}path'))
            self.assertEqual(view['measure'], plot.preview_vectors(page)['measure'])

    def test_shared_layers_and_per_primitive_sync(self):
        mine = cad.mine_sheet(mine_state(), 1, True)
        cfg = {'legend': {'items': {'FOCUS_AXIS': dict(sync=True, dash='axis')}}}
        view = render(mine, cfg)
        self.assertIn(['legend', 'FOCUS_AXIS', 'dash'], by_layer(mine, view, 'FOCUS_AXIS'))
        self.assertEqual(by_layer(mine, view, 'FOCUS_NODE'), [['layers', 'FOCUS_NODE', 'symbol']]*2)
        cfg['legend']['items']['FOCUS_AXIS']['width'] = 50
        self.assertEqual(by_layer(mine, render(mine, cfg), 'FOCUS_NODE'), [['legend', 'FOCUS_AXIS', 'width']]*2)
        # An imported point-only property has no field on this line sample.
        cfg['legend']['items']['FOCUS_AXIS'] = dict(sync=True, point=120)
        self.assertEqual(by_layer(mine, render(mine, cfg), 'FOCUS_NODE'), [['legend', 'FOCUS_AXIS', '']]*2)
        for series in (False, True):
            page = cad.cross_sheet(road(), '路线', 'a'*64, 1, series=series)
            view = render(page, {'legend': {'items': {'GAP_LINE': dict(sync=True, color='#223344')}}})
            self.assertEqual(by_layer(page, view, 'ENDPOINT'), [['legend', 'GAP_LINE', 'color'],
                                                              ['layers', 'ENDPOINT', 'symbol']])
        page = cad_vent.vent_sheet(example(), 1)
        view = render(page, {'legend': {'items': {'VENT_DOOR': dict(sync=True, color='#224455')}}})
        self.assertEqual(by_layer(page, view, 'VENT_ANCHOR'),
                         [['layers', 'VENT_ANCHOR', 'symbol']]*3 + [['legend', 'VENT_DOOR', 'color']])
        for e in keys.entries(page):
            for i in e['mark']:
                self.assertEqual(picked(view)[i][:2], ['legend', e['key']])

    def test_ambiguous_legend_never_picks_an_arbitrary_row(self):
        page = plan(road())
        e = next(e for e in keys.entries(page) if e['key'] == 'SELECTED')
        page['ops'].extend([dict(page['ops'][i]) for i in [*e['mark'], e['text']]])
        view = render(page, {'legend': {'items': {'SELECTED': dict(sync=True, color='#224455')}}})
        self.check_index(page, view)
        self.assertEqual(picked(view)[-2:], [None, None])
        self.assertIsNone(picked(view)[e['text']])
        self.assertIsNone(picked(view)[e['mark'][0]])
        self.assertEqual(by_layer(page, view, 'SELECTED'), [['layers', 'SELECTED', 'symbol']]*2)

    def test_longitudinal_optional_ground_and_fixed_notice(self):
        for ground in (True, False):
            page = cad_longitudinal.longitudinal_sheet(road(), dict(stations=3, ground=ground), '路线', 'a'*64, 1)
            items = {key: dict(sync=True, color='#aabbcc', label='示例')
                     for key in ('PROFILE_GROUND', 'PROFILE_TRACE')}
            view = render(page, {'legend': {'items': items}})
            self.assertIsNone(view['measure'])
            extra = [['legend', 'PROFILE_GROUND', 'color']] if ground else []
            self.assertEqual(by_layer(page, view, 'PROFILE_SELECTED'),
                             [['layers', 'PROFILE_SELECTED', 'color'], ['layers', 'PROFILE_SELECTED', 'textColor'],
                              *extra, ['legend', 'PROFILE_TRACE', 'color']])
            if not ground:
                e = next(e for e in keys.entries(page) if e['key'] == 'PROFILE_GROUND')
                for i in [e['text'], *e['mark']]:
                    self.assertIsNone(picked(view)[i])

    def test_optional_pick_never_displaces_measure(self):
        page = plan(road())
        baseline = plot.preview_vectors(page)
        self.assertTrue(baseline['measure'])
        size = len(json.dumps(baseline, ensure_ascii=False, separators=(',', ':')).encode())
        with patch.object(plot, '_PREVIEW_LIMIT', size):
            self.assertEqual(render(page), baseline)
        with patch.object(plot, '_PREVIEW_SVG_LIMIT', 256):
            self.assertIsNone(render(page))


@unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'), 'PNG/SVG libraries')
class PickTransport(_Fixture):
    def test_only_rich_styles_preview_adds_pick_and_never_changes_ticket(self):
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))
        original = self.call(self.args(vectors=True))
        self.assertNotIn('pick', original['vectors'])
        view = self.call(self.args(vectors=True, styles={}))
        self.assertIn(['layers', 'FOCUS_NODE', 'symbol'], picked(view['vectors']))
        view['vectors'].pop('pick')
        family = view.pop('appearance')['family']
        self.assertEqual(view, original)
        styles = {family: {'frame': dict(border='corner', banner='测试'),
                           'legend': {'items': {'FOCUS_AXIS': dict(sync=True, width=50)}}}}
        rich = self.call(self.args(vectors=True, styles=styles))
        request = dict(action='export', body=self.args(vectors=True, styles=styles))
        buf = bytearray()
        while True:
            part = self.host.request('project_transfer', request)
            self.assertEqual(part['offset'], len(buf))
            chunk = base64.b64decode(part['base64'], validate=True)
            self.assertTrue(chunk)
            buf.extend(chunk)
            if len(buf) >= part['bytes']:
                break
            request = dict(key=part['key'], offset=len(buf))
        self.assertEqual(json.loads(gzip.decompress(buf))['vectors'], rich['vectors'])
        targets = picked(rich.pop('vectors'))
        self.assertIn(['legend', 'FOCUS_AXIS', 'width'], targets)
        self.assertIn(['frame', '', 'banner'], targets)
        self.assertEqual(rich, self.call(self.args(styles=styles)))
        self.assertFalse(self.out.exists())
        self.convert.assert_not_called()


if __name__ == '__main__':
    unittest.main()
