"""Offline checks for the portable, current-page pen metadata. No workspace or library."""
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_standards import cad, ink, keys, standards, plot, mine_state, road, plan, pit_model
from test_cad_standards import cad_vent, example, profile, model


def check(source, config=None, *, mono=False):
    config = config or {}
    before = deepcopy((source, config))
    catalog = ink.describe(source)
    styled = ink.apply(source, config)
    result = standards.review(styled, original=source, appearance=catalog, config=config, mono=mono)
    assert (source, config) == before
    assert result['schema'] == 'mining-cad-check/1'
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    return result['editable']


def rule(layer, legend):
    return dict(layers={layer: dict(color='#0000cc')},
                legend=dict(items={legend: dict(sync=True, color='#aa0000')}))


class MixedPens(unittest.TestCase):
    def test_dense_layer_sample_size_and_order_do_not_depend_on_draw_count(self):
        def line(index):
            return dict(type='path', layer='ROAD_AXIS', color='#%06x' % index, fill=None, closed=False,
                        width=.431+index/100000, dash=[6., 1.+index/100000, 1., 1.],
                        xy=[(1., 2.), (10., 12.)])

        def read(count, reverse):
            ids = range(count)
            source = dict(code='OP-01', title='synthetic', ratio='1:100', unit='m',
                          ops=[line(i) for i in (reversed(ids) if reverse else ids)])
            return check(source)['layers']['ROAD_AXIS']

        three = read(3, False)
        dense = read(4096, True)
        self.assertEqual(dense, read(4096, False))
        # The fourth and subsequent strokes can change the legacy control's mixed flag,
        # but the paper sample must stay bounded regardless of ordering or resolution.
        self.assertEqual(three['base']['width'], 40)
        self.assertIsNone(dense['base']['width'])
        self.assertEqual(dense['mixed'], three['mixed'])
        self.assertEqual(dense['mixed']['width_mm'], [.431, .43101, .43102])
        self.assertEqual(dense['original_mixed']['dash_mm'], dense['mixed']['dash_mm'])
        self.assertEqual(dense['bindings'], {'': ['color', 'dash', 'width']})
        self.assertNotIn('overrides', dense)


@unittest.skipUnless(find_spec('reportlab'), 'Requires the bundled A3 font metrics')
class EffectivePens(unittest.TestCase):
    def setUp(self):
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))

    def test_alias_overrides_only_the_fields_it_owns(self):
        p = cad.mine_sheet(mine_state(), 1, False)
        cfg = rule('FOCUS_NODE', 'FOCUS_AXIS')
        cfg['layers']['FOCUS_NODE'].update(symbol='diamond', point=120)
        e = check(p, cfg)
        node = e['layers']['FOCUS_NODE']
        self.assertEqual(node['style'], cfg['layers']['FOCUS_NODE'])
        self.assertEqual(node['paper']['color'], '#aa0000')
        self.assertEqual(node['paper']['symbol'], 'diamond')
        self.assertAlmostEqual(node['paper']['radius_mm'], 1.12*1.2)
        self.assertEqual(node['overrides'], dict(color=dict(scope='all', keys=['FOCUS_AXIS'])))
        item = e['legend']['items']['FOCUS_AXIS']
        self.assertEqual(item['controls']['FOCUS_NODE'], ['color'])
        self.assertEqual(item['controls']['FOCUS_BOUNDARY'], ['color'])
        cfg['legend']['items']['FOCUS_AXIS']['sync'] = False
        separate = check(p, cfg)
        self.assertEqual(separate['layers']['FOCUS_NODE']['paper']['color'], '#0000cc')
        self.assertNotIn('overrides', separate['layers']['FOCUS_NODE'])
        self.assertNotIn('controls', separate['legend']['items']['FOCUS_AXIS'])

    def test_pending_endpoint_partial_sync_keeps_the_unlinked_group(self):
        p = cad.cross_sheet(road(), '路线', 'a'*64, 1, series=True)
        cfg = rule('ENDPOINT', 'GAP_LINE')
        cfg['legend']['items']['GAP_LINE']['dash'] = 'axis'
        e = check(p, cfg)
        end = e['layers']['ENDPOINT']
        self.assertEqual(list(end['bindings']), ['', 'GAP_LINE'])
        self.assertEqual(end['bindings'][''], end['bindings']['GAP_LINE'])
        self.assertNotIn('dash', end['bindings'][''])
        self.assertEqual(end['overrides'], dict(color=dict(scope='partial', keys=['GAP_LINE'])))
        self.assertIsNone(end['paper']['color'])
        self.assertEqual(end['mixed']['color'], ['#0000cc', '#aa0000'])
        self.assertEqual(e['legend']['items']['GAP_LINE']['controls']['ENDPOINT'], ['color'])
        self.assertEqual(e['legend']['items']['GAP_LINE']['controls']['GAP_LINE'], ['color','dash'])
        # Same printed colour is not evidence of an identical source.
        gray = check(p, cfg, mono=True)['layers']['ENDPOINT']
        self.assertEqual(gray['paper']['color'], '#161616')
        self.assertNotIn('mixed', gray)
        self.assertEqual(gray['overrides'], end['overrides'])

    def test_nearest_control_is_not_the_original_stroke(self):
        sheet = cad.pit_sheet(pit_model(), '露天', 'a'*64)
        new = check(sheet, dict(layers=dict(ROAD_AXIS=dict(color='#00aabb'))))
        axis = new['layers']['ROAD_AXIS']
        expected = dict(width_mm=.43, dash_mm=[6, 1, 1, 1])
        self.assertEqual(axis['base']['width'], 40)
        self.assertEqual(axis['base']['dash'], 'axis')
        self.assertEqual(axis['approximate'], ['dash','width'])
        self.assertEqual(axis['original'], expected)
        self.assertEqual(axis['paper'], dict(expected, color='#00aabb'))
        item = new['legend']['items']['ROAD_AXIS']
        self.assertEqual(item['original'], expected)
        self.assertEqual(item['paper']['color'], '#00aabb')
        self.assertIn('切勿整组回填', new['note'])
        replaced = check(sheet, dict(layers=dict(ROAD_AXIS=axis['base'])))['layers']['ROAD_AXIS']
        self.assertEqual(replaced['original'], expected)
        self.assertEqual(replaced['paper']['width_mm'], .4)
        self.assertEqual(replaced['paper']['dash_mm'], [6, 1.5, 1, 1.5])

    def test_mono_colours_use_real_paper_ink_not_the_stored_rgb(self):
        p = plan(road())
        for rgb in ('#ff0000', '#0000ff'):
            cfg = dict(layers=dict(ALIGNMENT=dict(color=rgb)))
            e = check(p, cfg, mono=True)
            layer = e['layers']['ALIGNMENT']
            self.assertEqual(layer['style']['color'], rgb)
            self.assertEqual(layer['paper']['color'], '#161616')
            self.assertEqual(e['legend']['items']['ALIGNMENT']['paper']['color'], '#161616')
            self.assertNotIn('approximate', layer)
            self.assertNotIn('original', layer)
            self.assertNotIn('overrides', layer)

    def test_field_specific_coverage_on_mixed_lines_and_points(self):
        p = profile(model([(0, 100, 101), (50, 102, 101)]))
        cfg = dict(legend=dict(items={'PROFILE_SELECTED': dict(sync=True, dash='dot', width=60)}))
        selected = check(p, cfg)['layers']['PROFILE_SELECTED']
        self.assertEqual(selected['overrides']['dash']['scope'], 'all')
        self.assertEqual(selected['overrides']['width']['scope'], 'partial')
        self.assertEqual(selected['paper']['dash_mm'], [.5, 1.2])
        self.assertNotIn('symbol', selected['base'])

    def test_many_legend_owners_are_sorted_and_bounded(self):
        p = cad_vent.vent_sheet(example(), 1)
        owners = ['VENT_CURTAIN', 'VENT_DOOR', 'VENT_REGULATOR', 'VENT_STOPPING']
        styles = {key: dict(sync=True, color='#1234%02x'%i, width=70, dash='solid')
                  for i,key in enumerate(owners)}
        config = dict(legend=dict(items=dict(reversed(list(styles.items())))))
        guide = check(p, config)
        anchor = guide['layers']['VENT_ANCHOR']
        self.assertEqual(anchor['overrides']['color'], dict(scope='all', keys=owners))
        self.assertEqual(anchor['mixed']['color'], ['#123400', '#123401', '#123402'])
        self.assertEqual(anchor['paper']['width_mm'], .7)
        self.assertNotIn('dash', anchor['overrides'])
        self.assertEqual(list(anchor['bindings']), owners)
        self.assertEqual(json.dumps(guide), json.dumps(check(p, dict(legend=dict(items=styles)))))
        raw = json.dumps(standards.review(ink.apply(p, config), original=p, config=config),
                         ensure_ascii=False, indent=2).encode()
        self.assertLess(len(raw), 56 * 1024)

    def test_private_labels_and_source_identifiers_stay_local(self):
        page = plan(road())
        page['title'] = 'private-mine'
        page['path'] = 'private-file'
        page['ops'].append(dict(layer='PRIVATE_LAYER', type='path', color='#123456', width=.36,
                                dash=[], xy=[(187.123456, 72), (37, 41)]))
        cfg = dict(frame=dict(reference='private-id'),
                   legend=dict(heading='private-title', items=dict(ALIGNMENT=dict(
                       sync=True, color='#456789', label='private-caption', size=90))))
        guide = check(page, cfg)
        row = guide['legend']['items']['ALIGNMENT']
        self.assertEqual(row['paper']['color'], '#456789')
        self.assertAlmostEqual(row['paper']['size_mm'], 3.25*.9, places=5)
        self.assertTrue(row['controls'])
        payload = json.dumps(guide).lower()
        for secret in ('private', '187.123456', 'a'*64, '"xy"', '"path"', '"airway_id"'):
            self.assertNotIn(secret, payload)


if __name__ == '__main__':
    unittest.main()
