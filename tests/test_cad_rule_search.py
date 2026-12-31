"""Source-only drafting lookup and paper checks on synthetic sheets."""
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_assess import (cad, cad_ai, cad_standards as standards, cad_vent, encode,
                             example, model, plan, plot, profile, review, road, store)


ROAD = 'GB 50162-92'
COAL = 'GB/T 50593-2010'
SERIES = [13, 18, 25, 35, 50, 70, 100, 140, 200]


class Offline(unittest.TestCase):
    def setUp(self):
        for target in ('service', '_folder'):
            guard = self.enterContext(patch.object(store, target, side_effect=AssertionError('library access')))
            self.addCleanup(guard.assert_not_called)

    def preview(self, sheet, scope, **data):
        request = dict(sheet=sheet, scope=scope, name='初筛测试', data_json=json.dumps(data))
        with patch.object(cad_ai, '_library', return_value=dict(revision='c'*64, items=[])):
            return cad_ai.process('cad_style_preview', request)


class Search(Offline):
    def lookup(self, query, sheet=None):
        direct = standards.search(query, sheet)
        args = {'query': query}
        if sheet is not None:
            args['sheet'] = sheet
        self.assertEqual(cad_ai.process('cad_standards', args), direct)
        self.assertEqual(direct['sheet'], sheet)
        self.assertEqual(direct['version'], standards.catalog()['version'])
        self.assertEqual(direct['rule_count'], len(direct['rules']))
        return direct

    def test_sources_evidence_and_sheet_filter(self):
        for query, sheet, key, source, evidence in (
                ('风门', 'UG-04', 'vent-facility', 'KA 30-2026', '官方正文'),
                ('图例', 'UG-03', 'mine-legend', 'GB/T 50564-2010', '目录定位'),
                ('图框', 'RD-01', 'road-page', ROAD, '条文选读'),
                ('2.4.1', 'RD-02', 'road-pens', ROAD, '条文选读')):
            with self.subTest(query=query):
                result = self.lookup(query, sheet)
                rules = {row['id']: row for row in result['rules']}
                self.assertEqual((rules[key]['source'], rules[key]['evidence']), (source, evidence))
                self.assertTrue(rules[key]['clause'])
                spec = standards.catalog(sheet)
                self.assertEqual(set(result['sources']), {r['source'] for r in rules.values()})
                for name, meta in result['sources'].items():
                    self.assertEqual(meta, spec['sources'][name])
                    self.assertTrue(meta['url'].startswith(('http://', 'https://')))
                self.assertTrue(rules.keys() <= {r['id'] for r in spec['rules']})
        for query, sheet in [('风门', 'UG-03'), ('2.4.1', 'OP-02'), ('风门 2.4.1', None)]:
            result = self.lookup(query, sheet)
            self.assertEqual((result['rules'], result['sources']), ([], {}))

    def test_multiple_terms_normalized_and_results_isolated(self):
        result = self.lookup(' ｇＢ 50162—92  ２.４.１ ')
        self.assertEqual(result, self.lookup('GB 50162-92 2.4.1'))
        pens = next(r for r in result['rules'] if r['id'] == 'road-pens')
        self.assertEqual(pens['parameters']['series'], [v/100 for v in SERIES])
        pens['parameters']['series'].clear()
        result['sources'][ROAD]['label'] = '改写'
        current = self.lookup('2.4.1')
        self.assertNotEqual(current['sources'][ROAD]['label'], '改写')
        self.assertEqual(standards.width_series(current), SERIES)

    def test_coal_is_a_scope_only_reference(self):
        for query in (COAL, '煤炭矿井', '煤矿', '煤矿山'):
            with self.subTest(query=query):
                result = self.lookup(query)
                self.assertEqual(result['rules'], [])
                self.assertEqual(set(result['sources']), {COAL})
                self.assertIn('煤矿', result['sources'][COAL]['scope'])
                filtered = self.lookup(query, 'UG-04')
                self.assertEqual((filtered['rules'], filtered['sources']), ([], {}))
                if query == '煤矿':
                    self.assertIn('煤矿', result['scope_note'])
                    self.assertIn('煤矿', filtered['scope_note'])
        self.assertIn('mine-stage', {r['id'] for r in self.lookup('非煤矿山', 'UG-04')['rules']})

    def test_no_match_and_invalid_requests_do_not_echo_query_or_local_errors(self):
        private = 'Z:/synthetic-private/check.json'
        result = self.lookup(private)
        self.assertEqual((result['rules'], result['sources']), ([], {}))
        self.assertNotIn('synthetic-private', encode(result))
        for value in (None, False, 1, [], {}, '', '  ', '风\n门', '风\x00门', '甲'*65,
                      '一 二 三 四 五 六 七 八 九', private + '\t'):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    standards.search(value)
                with self.assertRaises(cad_ai.RequestError) as caught:
                    cad_ai.process('cad_standards', dict(query=value))
                self.assertNotIn('synthetic-private', str(caught.exception))
        for extra in (dict(sheet=None), dict(sheet=private), dict(path=private)):
            with self.assertRaises(cad_ai.RequestError) as caught:
                cad_ai.process('cad_standards', dict(query='图例', **extra))
            self.assertNotIn('synthetic-private', str(caught.exception))
        with patch.object(standards, '_reference', side_effect=OSError(private)):
            with self.assertRaises(cad_ai.RequestError) as caught:
                cad_ai.process('cad_standards', dict(query='图框'))
            self.assertNotIn('synthetic-private', str(caught.exception))

    def test_preview_cannot_exceed_catalog_even_with_valid_field_values(self):
        for sheet, scope, key, value, control in (
                ('REPORT', 'frame', 'border', 'double', 'UG-04'),
                ('UG-04', 'legend', 'sample', 'short', 'RD-02')):
            with self.subTest(sheet=sheet):
                allowed = cad_ai.process('cad_standards', dict(sheet=sheet))['style_fields']
                self.assertNotIn(key, allowed[scope])
                with self.assertRaises(cad_ai.RequestError):
                    self.preview(sheet, scope, **{key: value})
                self.assertTrue(self.preview(control, scope, **{key: value})['ok'])
                # An otherwise valid base from a different family must not
                # reintroduce a forbidden field after the initial patch check.
                base = dict(scope=scope, name='基础', data={key: value})
                patch_data = dict(color='#161616') if scope == 'frame' else dict(heading='符号')
                request = dict(sheet=sheet, scope=scope, name='叠加', base_name='基础',
                               data_json=json.dumps(patch_data))
                with patch.object(cad_ai, '_library', return_value=dict(revision='c'*64, items=[base])):
                    with self.assertRaises(cad_ai.RequestError):
                        cad_ai.process('cad_style_preview', request)


@unittest.skipUnless(find_spec('reportlab'), 'A3 font metrics')
class RoadScreen(Offline):
    @classmethod
    def setUpClass(cls):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from None
        cls.page = cad.cross_sheet(road(), '合成路线', 'a'*64, 1, series=True)
        cls.guide = review(cls.page)

    def evaluate(self, guide, preview):
        result = cad_ai.process('cad_style_assess', dict(check_json=encode(guide),
                                                         preset_json=preview['import_json']))
        self.assertTrue(result['ok'] and result['applicable'])
        self.assertEqual(result['standards_version'], preview['standards_version'])
        return result

    def test_dxf_series_and_house_reference_are_distinct(self):
        spec = standards.catalog('RD-02')
        self.assertEqual(spec['output_pens']['road_series'], SERIES)
        self.assertEqual(spec['reference_widths'], [70, 35, 18])
        self.assertIn(53, spec['output_pens']['dxf_widths'])
        for width, listed, differs, count in [(50, True, True, 4), (53, False, True, 4), (70, True, False, 3)]:
            with self.subTest(width=width):
                result = self.preview('RD-02', 'layers', DESIGN_LINE=dict(width=width))
                check = result['comparison']['width_check']
                self.assertEqual((check['source'], check['clause'], check['unit']), (ROAD, '2.4.1', '0.01 mm'))
                self.assertEqual(check['series'], SERIES)
                self.assertEqual(check['fields'], [dict(path='DESIGN_LINE.width', value=width, listed=listed)])
                self.assertEqual(bool(result['deviations']), differs)
                assessed = self.evaluate(self.guide, result)
                change, = assessed['changes']
                self.assertEqual(change['reference'], dict(value=70, unit='0.01 mm', differs=differs))
                self.assertEqual(change['width_check'], dict(value=width, listed=listed, source=ROAD,
                                                              clause='2.4.1', unit='0.01 mm'))
                self.assertEqual(change['effective_reference']['width_check'], change['width_check'])
                self.assertEqual(assessed['reference_index']['road-pens']['evidence'], '条文选读')
                rendered = review(self.page, layers=result['data'])
                metrics = rendered['road_metrics']
                self.assertEqual((metrics['unit'], metrics['series']), ('0.01 mm', SERIES))
                self.assertEqual((metrics['count'], metrics['preferred_count_max']), (count, 3))
                self.assertEqual(metrics['outside_mm'], [] if listed else [width/100])
                states = {r['state'] for r in rendered['facts'] if r['rule']=='road-pens'}
                self.assertEqual('difference' in states, differs)
                self.assertEqual('attention' in states, not listed or count > 3)

    def test_legend_takes_over_then_effective_screen_tracks_the_final_pen(self):
        for requested, actual in ((70, 53), (53, 70)):
            with self.subTest(requested=requested):
                legend = self.preview('RD-02', 'legend', items={'DESIGN_LINE': dict(width=actual, sync=True)})
                self.assertEqual(legend['comparison']['width_check']['fields'],
                                 [dict(path='items.DESIGN_LINE.width', value=actual, listed=actual==70)])
                takeover = self.evaluate(self.guide, legend)
                effect = next(e for e in takeover['legend_effects']
                              if e['layer']=='DESIGN_LINE' and e['field']=='width')
                self.assertEqual(effect['action'], 'takeover')
                guide = review(self.page, legend=legend['data'])
                preview = self.preview('RD-02', 'layers', DESIGN_LINE=dict(width=requested))
                change, = self.evaluate(guide, preview)['changes']
                self.assertEqual(change['status'], 'overridden')
                self.assertEqual(change['width_check']['listed'], requested==70)
                final = change['effective_reference']
                self.assertEqual(final, effect['effective_reference'])
                self.assertEqual((final['width_check']['value'], final['width_check']['listed']),
                                 (actual, actual==70))
                page = review(self.page, layers=preview['data'], legend=legend['data'])
                self.assertEqual(page['editable']['layers']['DESIGN_LINE']['paper']['width_mm'], actual/100)
                self.assertEqual(page['road_metrics']['outside_mm'], [] if actual==70 else [0.53])

    def test_previous_checklist_without_metrics_uses_local_rule_evidence(self):
        old = deepcopy(self.guide)
        old['version'] = '2027.01.01.2'
        del old['road_metrics']
        # Reconstruct the earlier RD-02 rule selection without loading another installation.
        previous = {'sheet', 'title', 'scale', 'cad', 'pen', 'lettering', 'linework', 'projection',
                    'cut-view', 'cut-area', 'road-page', 'road-font', 'road-clear', 'road-pens',
                    'road-cross', 'road-earth'}
        old['rules'] = [r for r in old['rules'] if r['id'] in previous]
        old['facts'] = [r for r in old['facts'] if r['rule'] in previous - {'road-clear'}]
        for row in old['rules']:
            for key in ('keywords', 'evidence'):
                row.pop(key, None)
            if row['id'] == 'road-pens':
                del row['parameters']['series']
        old['sources'][ROAD]['url'] = 'file:///synthetic-private'
        result = self.evaluate(old, self.preview('RD-02', 'layers', DESIGN_LINE=dict(width=50)))
        self.assertTrue(any('旧版' in text for text in result['warnings']))
        self.assertTrue(result['changes'][0]['width_check']['listed'])
        self.assertEqual(result['reference_index']['road-pens']['evidence'], '条文选读')
        self.assertNotIn('synthetic-private', encode(result))

    def test_clearance_threshold_tracks_final_paper_edges_and_ignores_dashes(self):
        page = deepcopy(self.page)
        for op in page['ops']:
            if op['layer'] == 'DESIGN_LINE':
                op['xy'] = [(90., 120.), (180., 120.)]
            elif op['layer'] == 'EXISTING_GROUND':
                op['xy'] = [(180., 121.14), (90., 121.14)]

        def screen(**pen):
            guide = review(page, legend=dict(items={'DESIGN_LINE': dict(sync=True, **pen)}))
            gap = guide['road_metrics']['clearance']
            self.assertEqual((gap['threshold'], gap['unit']), (0.7, 'mm'))
            facts = [r['state'] for r in guide['facts'] if r['rule'] == 'road-clear']
            self.assertIn('attention' if gap['near'] else 'manual', facts)
            return gap

        # Centreline distance 1.14 mm less the two half-widths gives 0.70 or 0.60 mm.
        edge = screen(width=70)
        self.assertEqual((edge['status'], edge['pairs'], edge['near'], edge['minimum_mm']),
                         ('sampled', 1, 0, 0.7))
        close = screen(width=90)
        self.assertEqual((close['pairs'], close['near'], close['minimum_mm']), (1, 1, 0.6))
        sample, = close['examples']
        self.assertEqual({sample['a'], sample['b']}, {'DESIGN_LINE', 'EXISTING_GROUND'})
        self.assertEqual(sample['gap_mm'], 0.6)
        dashed = screen(width=90, dash='dash')
        self.assertEqual((dashed['status'], dashed['pairs'], dashed['minimum_mm']), ('insufficient', 0, None))

    def test_metrics_follow_the_road_family_only(self):
        for page in (plan(road()), self.page, profile(model([(0, 100, 101), (50, 102, 103)]))):
            metrics = review(page)['road_metrics']
            self.assertEqual(metrics['series'], SERIES)
            self.assertLessEqual(metrics['clearance']['near'], metrics['clearance']['pairs'])
        vent = review(cad_vent.vent_sheet(example(), 1))
        self.assertEqual(vent['road_metrics'], {})
        preview = self.preview('UG-04', 'frame', width=53)
        self.assertNotIn('width_check', preview['comparison'])
        self.assertNotIn('width_check', self.evaluate(vent, preview)['changes'][0])


if __name__ == '__main__':
    unittest.main()
