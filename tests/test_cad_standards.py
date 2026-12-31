"""Read-only CAD checklist tests. Synthetic paper operations and a temporary desk only."""
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_pick import (_Fixture, cad, cad_pit_section, cad_report, cad_vent, example, geo,
                           ink, keys, mine_state, pit_model, plan, plot, road, surface, underground)
from test_cad_longitudinal import model, page as profile
import cad_standards as standards


def facts(report, rule, state=None):
    return [row for row in report['facts'] if row['rule'] == rule and
            (state is None or row['state'] == state)]


def refs(report, state=None):
    states = ('attention','difference') if state is None else (state,)
    return [row['ref'] for row in report['facts'] if row['ref'] and row['state'] in states]


class Catalog(unittest.TestCase):
    def test_index_links_each_family_to_its_sources_and_available_fields(self):
        index = standards.catalog()
        self.assertEqual(index['schema'], standards.SCHEMA)
        self.assertEqual([item['sheet'] for item in index['sheets']], list(standards.FAMILIES))
        self.assertTrue(index['limits'] and index['version'] and index['verified_on'])
        self.assertEqual(json.loads(json.dumps(index, allow_nan=False)), index)
        ids = set()
        for entry in index['sheets']:
            family = entry['sheet']
            with self.subTest(family=family):
                detail = standards.catalog(family)
                self.assertEqual(detail['label'], entry['label'])
                self.assertEqual(detail['version'], index['version'])
                self.assertEqual(json.loads(json.dumps(detail, allow_nan=False)), detail)
                rules = detail['rules']
                self.assertTrue(rules)
                self.assertEqual(len({r['id'] for r in rules}), len(rules))
                ids.update(r['id'] for r in rules)
                self.assertEqual(set(detail['sources']), {r['source'] for r in rules})
                for name, item in detail['sources'].items():
                    self.assertEqual(item, index['sources'][name])
                    self.assertTrue(item['url'].startswith('https://'))
                layers = set(detail['layer_keys'])
                self.assertTrue(layers | set(detail['legend_keys']) <= set(detail['labels']))
                self.assertTrue(set(detail['symbol_layers']) <= layers)
                self.assertTrue(set(detail['recommended_layers']) <= layers)
                fields = detail['style_fields']
                self.assertIn('sync', fields['legend_item'])
                self.assertEqual(set(fields['values']['width']), set(ink.WIDTHS))
                self.assertEqual(set(fields['values']['dash']), set(ink.DASH))
                self.assertEqual(bool(detail['reference_widths']), family.startswith('RD-'))
                for rule in detail['recommended_layers'].values():
                    self.assertIn(rule['width'], detail['reference_widths'])
                    self.assertIn(rule['dash'], ink.DASH)
        self.assertEqual(len(ids), index['rule_count'])

    def test_nested_results_are_isolated_and_invalid_selectors_are_rejected(self):
        for family in (None, 'RD-01'):
            result = standards.catalog(family)
            before = deepcopy(result)
            next(iter(result['sources'].values()))['label'] = '修改'
            if family:
                result['rules'][0]['text'] = '修改'
                result['recommended_layers']['ALIGNMENT']['width'] = -1
                result['style_fields']['values']['width'].clear()
            self.assertEqual(standards.catalog(family), before)
        for bad in ('', 'rd-01', 'RD-02-0001', '../REPORT', 1, True, [], {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                standards.catalog(bad)

    def test_modified_metadata_fails_closed_before_decoding(self):
        standards._reference.cache_clear()
        self.addCleanup(standards._reference.cache_clear)
        with patch.object(Path, 'read_bytes', return_value=b'{}'), self.assertRaises(ValueError):
            standards.catalog()
        self.assertTrue(standards.catalog()['sheets'])


@unittest.skipUnless(find_spec('reportlab'), 'Requires A3 font metrics')
class PaperReview(unittest.TestCase):
    def setUp(self):
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))

    def test_current_page_fields_hide_custom_text_and_accept_paste_example(self):
        import cad_style_transfer
        source = plan(road())
        source['title'] = 'secret-project-text'
        cfg = dict(frame=dict(banner='private', reference='private', color='#345678'),
                   legend=dict(heading='private', items=dict(ALIGNMENT=dict(label='private',width=50,sync=True))),
                   layers=dict(ALIGNMENT=dict(color='#a10010'), HIDDEN_LAYER=dict(width=50)))
        reviewed = standards.review(ink.apply(source,cfg), original=source,config=cfg)
        raw = json.dumps(reviewed,ensure_ascii=False)
        self.assertNotIn('secret-project',raw)
        self.assertNotIn('private',raw)
        self.assertNotIn('HIDDEN_LAYER',raw)
        guide = reviewed['editable']
        self.assertEqual(guide['frame']['style'],dict(color='#345678'))
        self.assertEqual(guide['layers']['ALIGNMENT']['style'],dict(color='#a10010'))
        self.assertNotIn('symbol',guide['layers']['ALIGNMENT']['base'])
        self.assertEqual(guide['legend']['items']['ALIGNMENT']['style'],dict(width=50,sync=True))
        item = cad_style_transfer.inspect('frame',json.dumps(guide['example'],ensure_ascii=False))
        self.assertTrue(item['ok'])
        self.assertEqual(item['data'],guide['example']['data'])
        self.assertEqual(reviewed['page_family'],'RD-01')
        self.assertIn('道路',reviewed['scope'])

    def test_sheet_variant_keeps_fixed_legends_and_unsupported_fields_out_of_ai_guide(self):
        s = profile(model([(0, 100, None),(50, 102, None)]),verified=False)
        editable = standards.review(s)['editable']
        self.assertNotIn('PROFILE_GROUND',editable['legend']['items'])
        self.assertNotIn('PROFILE_GROUND',editable['layers'])
        self.assertIn('PROFILE_TRACE',editable['layers'])
        p = cad.normal_sheet(mine_state(),1)
        r = standards.review(p)['editable']
        self.assertIn('symbol',r['layers']['SECTION_POINT']['base'])
        self.assertNotIn('symbol',r['layers']['SECTION_ORIGIN']['base'])
        self.assertEqual(r['legend']['items'],{})
        self.assertEqual(r['legend']['fields'],[])

    def test_binding_distinguishes_optional_decorations_and_missing_frame(self):
        page = plan(road())
        for border in ['single','double','corner']:
            cfg = dict(frame={'border':border})
            r = standards.review(ink.apply(page,cfg),original=page,config=cfg)
            row = next(f for f in r['facts'] if f['label']=='主框留边')
            self.assertEqual(row['state'],'observed' if border=='single' else 'difference')
            self.assertIn('30',row['value'])
            self.assertEqual(row['ref'],['frame','','border'])
        missing = deepcopy(page)
        missing['ops'] = [op for op in missing['ops'] if op['layer']!='FRAME']
        self.assertIn(['frame','','border'],refs(standards.review(missing),'attention'))

    def test_ventilation_scope_identifies_local_limits_and_supersession(self):
        ref = standards.catalog('UG-04')
        self.assertIn('局部',ref['scope'])
        self.assertEqual(ref['sources']['KA 30-2026']['effective_from'],'2026-03-01')
        self.assertEqual(len(ref['sources']['KA 30-2026']['replaces']),5)
        limits = next(r for r in ref['rules'] if r['id']=='vent-current')
        self.assertEqual(limits['clause'],'7.4')
        self.assertEqual(limits['parameters']['production_update_months'],3)
        self.assertEqual(limits['parameters']['construction_update_months'],1)
        self.assertTrue(limits['parameters']['local_check_only'])
        self.assertNotIn('KA 30-2026',standards.catalog('RD-01')['sources'])
        self.assertNotIn('GB/T 50593-2010',ref['sources'])

    def test_native_and_report_pages_use_the_right_rules_without_modifying_geometry(self):
        pages = [cad.pit_sheet(pit_model(), '露天', 'a'*64),
                 cad_pit_section.pit_section_sheet(surface(), '露天', 'a'*64),
                 cad.mine_sheet(mine_state(), 1, False), cad.mine_sheet(mine_state(), 1, True),
                 cad.normal_sheet(mine_state(), 1), cad_vent.vent_sheet(example(), 1),
                 plan(road()), cad.cross_sheet(road(), '路线', 'a'*64, 1, series=True),
                 profile(model([(0, 100, 101), (50, 102, 101)]))]
        mine = underground()
        pages += cad_report.read_sheets((code, geo.plot(mine, code=code, **opts).encode('utf8'))
                                        for code, opts in [('P01', {}), ('A–A′', dict(section=True)),
                                                           ('L01', dict(plane=15)),
                                                           ('M00', dict(section=True, detail=True)),
                                                           ('M01', dict(plane=15, detail=True))])
        seen = set()
        for page in pages:
            with self.subTest(code=page['code']):
                before = deepcopy(page)
                result = standards.review(page)
                self.assertEqual(page, before)
                family = result['sheet']
                seen.add(family)
                spec = standards.catalog(family)
                self.assertIn(keys.family(page['code']), spec['appearance_families'])
                self.assertEqual(result['rules'], spec['rules'])
                self.assertEqual(result['sources'], spec['sources'])
                self.assertEqual(result['reference'], spec['recommended_layers'])
                self.assertTrue(facts(result, 'sheet', 'observed'))
                self.assertTrue(facts(result, 'title', 'manual'))
                self.assertTrue(facts(result, 'scale', 'manual' if family == 'REPORT' else 'observed'))
                ids = {r['id'] for r in spec['rules']}
                for row in result['facts']:
                    self.assertIn(row['rule'], ids)
                    self.assertIn(row['state'], ('manual', 'observed', 'attention', 'difference'))
                    self.assertTrue(row['label'] and row['value'])
                if family != 'REPORT':
                    styles = ink.describe(page)
                    self.assertTrue({r['key'] for r in styles['layers']} <= set(spec['layer_keys']))
                    self.assertTrue({r['key'] for r in styles['legend']} <= set(spec['legend_keys']))
        self.assertEqual(seen, set(standards.FAMILIES))

    def test_review_uses_final_visible_operations_including_title_and_north(self):
        source = plan(road())
        page = deepcopy(source)
        for op in page['ops']:
            if op['layer'] == 'NORTH' or op['layer'] == 'TITLE' and op.get('value') == page['code']:
                op['color'] = None
        result = standards.review(page, original=source)
        self.assertTrue(facts(result, 'title', 'attention'))
        # The filled arrow still prints without an outline. Only removing both hides north.
        self.assertTrue(any(not r['ref'] for r in facts(result, 'road-plan', 'observed')))
        for op in page['ops']:
            if op['layer'] == 'NORTH':
                op['fill'] = None
        hidden = standards.review(page, original=source)
        self.assertTrue(any(not r['ref'] for r in facts(hidden, 'road-plan', 'attention')))
        self.assertFalse(facts(standards.review(source), 'title', 'attention'))

    def test_independent_and_synced_swatches_use_final_pen_and_actual_edit_scope(self):
        source = plan(road())
        before = deepcopy(source)
        recommended = standards.catalog('RD-01')['recommended_layers']
        for sync in (False, True):
            with self.subTest(sync=sync):
                style = dict(width=50, dash='dash', sync=sync, label='中线示意')
                config = dict(layers=recommended, legend=dict(items={'ALIGNMENT': style}))
                page = ink.apply(source, config)
                result = standards.review(page, original=source, config=config)
                expected = .50 if sync else recommended['ALIGNMENT']['width']/100
                self.assertEqual({op['width'] for op in page['ops'] if op['layer'] == 'ALIGNMENT'}, {expected})
                self.assertTrue(any(f'{expected:.2f} mm' in f['value'] for f in facts(result, 'road-plan')))
                if sync:
                    self.assertIn(['legend', 'ALIGNMENT', 'width'], refs(result))
                    self.assertEqual(sum(r[:2] == ['legend', 'ALIGNMENT'] for r in refs(result)), 1)
                else:
                    self.assertIn(['legend', 'ALIGNMENT', 'width'], refs(result))
                    self.assertFalse(any(r[:2] == ['layers', 'ALIGNMENT'] for r in refs(result)))
        self.assertEqual(source, before)
        # Only a synced property that actually deviates owns the correction.
        config = dict(layers={'ALIGNMENT': dict(width=50)},
                      legend=dict(items={'ALIGNMENT': dict(sync=True, color='#ffffff')}))
        result = standards.review(ink.apply(source, config), original=source, config=config)
        self.assertIn(['layers', 'ALIGNMENT', 'width'], refs(result))
        self.assertIn(['legend', 'ALIGNMENT', 'color'], refs(result))
        self.assertTrue(facts(result, 'road-pens', 'difference'))
        self.assertNotIn(['layers', 'ALIGNMENT', 'width'], refs(result, 'attention'))
        self.assertIn(['legend', 'ALIGNMENT', 'color'], refs(result, 'attention'))

    def test_synced_legend_can_restore_reference_pen_despite_a_nonstandard_underlying_layer(self):
        for page, layer in ((plan(road()), 'ALIGNMENT'),
                            (cad.cross_sheet(road(), '路线', 'a'*64, 1, series=True), 'DESIGN_LINE'),
                            (profile(model([(0, 100, 101), (50, 102, 101)])), 'PROFILE_GROUND')):
            with self.subTest(layer=layer):
                target = standards.catalog(keys.family(page['code']))['recommended_layers'][layer]
                config = dict(layers={layer: dict(width=50, dash='dash')})
                result = standards.review(ink.apply(page, config), original=page, config=config)
                self.assertIn(['layers', layer, 'width'], refs(result))
                config['legend'] = dict(items={layer: dict(target, sync=True)})
                result = standards.review(ink.apply(page, config), original=page, config=config)
                self.assertFalse(any(r[1] == layer for r in refs(result)))
                self.assertIn(['legend', layer, 'dash'], refs(result, 'observed'))

    def test_independent_legend_ref_picks_the_first_actual_pen_difference(self):
        source = plan(road())
        target = standards.catalog('RD-01')['recommended_layers']['ALIGNMENT']
        layers = {'ALIGNMENT': dict(target, color='#110000')}
        cases = [(dict(width=50), 'width'), (dict(dash='dot'), 'dash'),
                 (dict(width=50, dash='dot', color='#001100'), 'width'),
                 (dict(width=target['width'], dash='dot', color='#001100'), 'dash'),
                 (dict(target, color='#001100'), 'color')]
        for pen, field in cases:
            with self.subTest(pen=pen):
                config = dict(layers=layers, legend=dict(items={'ALIGNMENT': dict(pen, sync=False)}))
                result = standards.review(ink.apply(source, config), original=source, config=config)
                self.assertEqual([r for r in refs(result) if r[1] == 'ALIGNMENT'],
                                 [['legend', 'ALIGNMENT', field]])

    def test_colour_mismatch_disappears_only_when_final_greys_match(self):
        source = plan(road())
        config = dict(layers={'ALIGNMENT': dict(color='#110000')},
                      legend=dict(items={'ALIGNMENT': dict(color='#001100')}))
        page = ink.apply(source, config)
        for mono in (False, True):
            result = standards.review(page, original=source, config=config, mono=mono)
            self.assertIs(result['mono'], mono)
            self.assertEqual(['legend', 'ALIGNMENT', 'color'] in refs(result), not mono)

    def test_road_endpoints_report_missing_pending_and_checked_sides(self):
        data = road()
        for index, checked in ((0, False), (1, False), (1, True)):
            if checked:
                data['sections'][1][8:] = [0, 0]
                data['gaps'] = []
            page = cad.cross_sheet(data, '路线', 'a'*64, index, series=True)
            left, right = page['cross']['status']
            rows = facts(standards.review(page), 'road-earth', 'observed' if checked else 'attention')
            self.assertTrue(any(left in r['value'] and right in r['value'] for r in rows))

    def test_longitudinal_scale_and_missing_ground_are_read_from_the_page(self):
        for verified, middle, count in ((True, 104, 3), (True, None, 2), (False, 104, 0)):
            with self.subTest(verified=verified, middle=middle):
                page = profile(model([(0, 100, 101), (50, 102, middle), (100, 105, 106)]),
                               index=1, verified=verified)
                result = standards.review(page)
                rows = facts(result, 'road-long', 'observed' if count == 3 else 'attention')
                self.assertTrue(any(f'{count}/3' in row['value'] for row in rows))
                if count < 3:
                    self.assertIsNone(page['longitudinal']['ground'])
                scale = facts(result, 'scale')[0]['value']
                for axis in ('horizontal', 'vertical'):
                    self.assertIn(f"{page['longitudinal'][axis]:g}", scale)

    def test_vent_check_keeps_missing_conflicting_and_unlocated_data_distinct(self):
        state = example()
        segments = state['model']['segments']

        def report():
            return standards.review(cad_vent.vent_sheet(state, 1))

        def values(result, status):
            return ' '.join(row['value'] for row in facts(result, 'vent', status))

        saved = report()
        self.assertIn('VSM', values(saved, 'manual'))
        self.assertRegex(values(saved, 'attention'), r'缺测\s*1\b')
        segments[4]['saved_m3s'] = 1.5
        complete = report()
        self.assertTrue(facts(complete, 'vent', 'observed'))
        self.assertFalse(facts(complete, 'vent', 'attention'))
        segments[0]['control']['position'] = None
        self.assertIn('定位', values(report(), 'attention'))
        state['model']['flow_source'] = 'independent'
        independent = report()
        self.assertIn('独立', values(independent, 'manual'))
        self.assertRegex(values(independent, 'attention'), r'冲突\s*1\b')
        state['flow_source'] = 'saved'
        missing = report()
        self.assertNotIn('VSM', values(missing, 'manual'))
        self.assertRegex(values(missing, 'attention'), rf'缺测\s*{len(segments)}\b')

    def test_vent_direction_without_a_drawable_arrow_requires_attention(self):
        state = example()
        for i, row in enumerate(state['model']['segments']):
            row.update(start_m=[0, 0, 100], end_m=[0, 0, 20+10*i])
            row.get('control', {}).pop('point_m', None)
        page = cad_vent.vent_sheet(state, 1)
        self.assertFalse(any(r['arrow'] for r in page['vent']['rows']))
        self.assertTrue(any('箭头' in r['value'] for r in facts(standards.review(page), 'vent', 'attention')))


class RequestCompatibility(_Fixture):
    def test_review_is_a_strict_opt_in_for_styled_previews_only(self):
        invalid = [self.args(review=True), self.args(review=True, vectors=True),
                   self.args(task='publish', ticket='a'*64, book=False, dwg=False, styles={}, review=True)]
        invalid.extend(self.args(styles={}, review=bad) for bad in (False, 0, 1, None, 'true', {}))
        with patch.object(cad, '_save', side_effect=AssertionError('Publication not allowed')):
            for request in invalid:
                with self.subTest(request=request), self.assertRaises(ValueError):
                    self.call(request)
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'), 'PNG/SVG libraries')
    def test_review_is_optional_and_preserves_legacy_response_ticket_pixels_and_picks(self):
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))
        styles = {'RD-01': {'legend': {'items': {'ALIGNMENT': dict(sync=True, width=50)}}}}
        for options in ({}, {'vectors': True}):
            with self.subTest(options=options):
                with patch.object(standards, 'review', side_effect=AssertionError('Unexpected review')):
                    plain = self.call(self.args('road', **options))
                    empty = self.call(self.args('road', styles={}, **options))
                    styled = self.call(self.args('road', styles=styles, **options))
                for legacy in (plain, empty, styled):
                    self.assertNotIn('review', legacy)
                self.assertEqual(plain['ticket'], empty['ticket'])
                self.assertNotEqual(styled['ticket'], empty['ticket'])
                for config, baseline in (({}, empty), (styles, styled)):
                    args = self.args('road', styles=config, review=True, **options)
                    result = self.call(args)
                    review = result.pop('review')
                    self.assertEqual(result, baseline)
                    self.assertEqual(review['sheet'], 'RD-01')
                    self.assertEqual(['legend', 'ALIGNMENT', 'width'] in refs(review), bool(config))
                with patch.object(standards, 'review', side_effect=ValueError('Unavailable metadata')):
                    result = self.call(self.args('road', styles=styles, review=True, **options))
                self.assertIsNone(result.pop('review'))
                self.assertEqual(result, styled)
        self.assertFalse(self.out.exists())
        self.convert.assert_not_called()


if __name__ == '__main__':
    unittest.main()
