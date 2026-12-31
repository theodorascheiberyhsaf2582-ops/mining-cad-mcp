"""Offline checklist and single-preset assessment with synthetic sheets only."""
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_pick import (cad, cad_pit_section, cad_report, cad_vent, example, geo, ink,
                           mine_state, pit_model, plan, plot, road, surface, underground)
from test_cad_longitudinal import model, page as profile
from test_cad_report import open_model
import cad_ai
import cad_assess
import cad_standards
import cad_style_transfer as transfer
import cad_styles_store as store


def encode(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)


def preset(scope='frame', **data):
    return encode(dict(schema=transfer.SCHEMA, name='私人名称', scope=scope, data=data))


def review(page, mono=False, **config):
    return cad_standards.review(ink.apply(page, config), original=page, config=config, mono=mono)


def assess(doc, scope='frame', **data):
    return cad_assess.assess(encode(doc), preset(scope, **data))


def fields(result):
    return {r['path']: r['status'] for r in result['changes']}


@unittest.skipUnless(find_spec('reportlab'), 'A3 font metrics')
class Assessment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from None
        cls.page = cad.cross_sheet(road(), '合成路线', 'a'*64, 1, series=True)
        cls.guide = review(cls.page)

    def setUp(self):
        for target in ('service', '_folder'):
            guard = self.enterContext(patch.object(store, target, side_effect=AssertionError('library access')))
            self.addCleanup(guard.assert_not_called)

    def documented_requests(self, tool):
        guide = Path(__file__).resolve().parents[1] / 'docs' / 'drawing-review.md'
        lines = guide.read_text(encoding='utf8').splitlines()
        items = [json.loads(line) for start, marker in enumerate(lines, 1) if marker == '```jsonl'
                 for line in lines[start:lines.index('```', start)] if line.strip()]
        self.assertEqual({item['tool'] for item in items}, {'cad_standards', 'cad_style_preview'})
        return [item for item in items if item['tool'] == tool]

    def sparse(self, active=True):
        original = dict(self.page, ops=[o for o in self.page['ops'] if o['layer'] != 'EXISTING_GROUND'])
        style = dict(width=25)
        if active:
            style['sync'] = True
        doc = review(original, legend={'items': {'EXISTING_GROUND': style}})
        doc['page'] = dict(number=2, total=6, family_count=3, scope='family')
        row = doc['editable']['legend']['items']['EXISTING_GROUND']
        self.assertIn('color', row['fields'])
        self.assertNotIn('sync', row['fields'])
        self.assertNotIn('sync', row['style'])
        return doc

    def test_sample_only_page_retains_family_sync_information_without_granting_sync(self):
        doc = self.sparse()
        self.assertEqual(doc['editable']['legend']['family_sync'], ['EXISTING_GROUND'])
        patch = {'EXISTING_GROUND': {'color':'#ee0000'}}
        answer = assess(doc, 'legend', items=patch)
        self.assertTrue(answer['applicable'])
        self.assertEqual(answer['legend_effects'], [])
        path = 'items.EXISTING_GROUND.color'
        self.assertEqual(fields(answer), {path:'family_link'})
        self.assertEqual(answer['review_scope'],
                         dict(checked_page=2, total=6, family_count=3, includes_all=False,
                              family_sync=['EXISTING_GROUND'], possible_links=[path]))
        self.assertIn('主图', ''.join(answer['warnings']))
        self.assertFalse(assess(doc, 'legend', items={'EXISTING_GROUND':dict(sync=True)})['applicable'])
        for sample in (self.sparse(False), dict(doc,page=dict(number=2,total=6,family_count=1,scope='family'))):
            checked = assess(sample, 'legend', items=patch)
            self.assertEqual(checked['review_scope']['possible_links'], [])
            self.assertNotIn('family_link', checked['changes'][0]['flags'])
        text = assess(doc,'legend',items={'EXISTING_GROUND':dict(weight='bold')})
        self.assertEqual(text['review_scope']['possible_links'], [])

    def test_earlier_sample_with_no_link_information_cannot_exclude_sibling_changes(self):
        doc = self.sparse()
        doc['editable']['legend'].pop('family_sync')
        doc.pop('page')
        answer = assess(doc,'legend',items={'EXISTING_GROUND':dict(width=35)})
        self.assertIsNone(answer['review_scope']['family_sync'])
        self.assertIsNone(answer['review_scope']['checked_page'])
        self.assertFalse(answer['review_scope']['includes_all'])
        self.assertEqual(answer['changes'][0]['status'],'legacy_link')
        self.assertIn('旧核对表', ''.join(answer['warnings']))

    def test_family_summary_accepts_only_known_unique_consistent_keys_and_filters_private_data(self):
        for suspect in ('EXISTING_GROUND',None,42,[],['DESIGN_LINE','DESIGN_LINE'],['PRIVATE_LINK'],[['DESIGN_LINE']]):
            doc = review(self.page,legend=dict(items={'DESIGN_LINE':dict(sync=True,width=35)}))
            doc['editable']['legend']['family_sync'] = suspect
            with self.assertRaisesRegex(ValueError,'核对表'):
                assess(doc,width=25)
        doc = self.sparse()
        doc['page']['local'] = 'PRIVATE_LINK'
        self.assertNotIn('PRIVATE_LINK', encode(assess(doc,width=25)))

    def test_documented_rule_queries_are_scoped_and_read_only(self):
        requests = self.documented_requests('cad_standards')
        expected = [
            ('GB 50162-92 2.4.1', None, 'road-pens', 'GB 50162-92'),
            ('净距', 'RD-02', 'road-clear', 'GB 50162-92'),
            ('风门', 'UG-04', ('vent-facility','vent-door-type'), ('KA 30-2026','GB/T 50564-2010')),
            ('煤矿', None, None, 'GB/T 50593-2010'),
        ]
        self.assertEqual(len(requests), len(expected))
        for request, (query, code, rule, standard) in zip(requests, expected):
            with self.subTest(query=query):
                self.assertEqual(request['arguments']['query'], query)
                result = cad_ai.process(**request)
                self.assertEqual(result['sheet'], code)
                ids = list(rule) if isinstance(rule, tuple) else ([rule] if rule else [])
                self.assertEqual([r['id'] for r in result['rules']], ids)
                self.assertEqual(set(result['sources']), set(standard) if isinstance(standard, tuple) else {standard})

    def test_drawing_review_documented_previews_import_and_apply_to_their_pages(self):
        requests = self.documented_requests('cad_style_preview')
        self.assertEqual([(req['arguments']['sheet'], req['arguments']['scope']) for req in requests],
                         [('RD-02', 'layers'), ('UG-03', 'layers'), ('RD-02', 'frame'), ('UG-04', 'legend')])
        pages = {'RD-02': self.page, 'UG-03': cad.normal_sheet(mine_state(), 1),
                 'UG-04': cad_vent.vent_sheet(example(), 1)}

        def preview(request, page):
            args = request['arguments']
            self.assertEqual(request['tool'], 'cad_style_preview')
            # Keep the public request and import path real. Supply only an empty
            # catalog for the optional name-conflict check, never a local library.
            with patch.object(cad_ai, '_library', return_value=dict(revision='a'*64, items=[])) as library:
                result = cad_ai.process(**request)
                library.assert_called_once_with({'op': 'list'})
            self.assertTrue(result['ok'])
            self.assertFalse(result['name_conflict'])
            text = result['import_json']
            record = transfer.inspect(args['scope'], text)
            self.assertEqual(record['name'], args['name'])
            self.assertEqual(record['data'], result['data'])
            doc = review(page)
            checked = cad_ai.process('cad_style_assess', dict(check_json=encode(doc), preset_json=text))
            self.assertTrue(checked['ok'] and checked['applicable'], checked['changes'])
            self.assertEqual(checked['page_family'], args['sheet'])
            self.assertEqual(checked['scope'], args['scope'])
            applied = ink.apply(page, {record['scope']: record['data']})
            changed = [(a, b) for a, b in zip(page['ops'], applied['ops'], strict=True) if a != b]
            return result, fields(checked), changed

        for request in requests:
            args = request['arguments']
            sheet, scope = args['sheet'], args['scope']
            page = pages[sheet]
            with self.subTest(sheet=sheet, scope=scope):
                result, states, changed = preview(request, page)
                data = result['data']
                layers = {a['layer'] for a, b in changed}
                if sheet == 'RD-02' and scope == 'layers':
                    self.assertTrue(result['use_reference'])
                    self.assertEqual(result['deviations'],
                                     [dict(path='DESIGN_LINE.width', reference=70, actual=50)])
                    self.assertEqual(states['DESIGN_LINE.width'], 'adjustable')
                    self.assertEqual(data['CENTER_LINE']['dash'], 'axis')
                    self.assertEqual(layers, {'DESIGN_LINE', 'LEGEND'})
                    self.assertTrue(all(b['width'] == .50 for a, b in changed))
                elif sheet == 'UG-03':
                    self.assertEqual(layers, {'SECTION_POINT'})
                    self.assertEqual(data, dict(SECTION_POINT=dict(color='#7342b3', fill='#7342b3', point=140, symbol='square')))
                    for a, b in changed:
                        self.assertEqual(b, dict(a, color='#7342b3', fill='#7342b3', symbol='square', radius=a['radius']*140/100.))
                elif scope == 'frame':
                    self.assertEqual(data, dict(border='single', color='#164262', width=70))
                    self.assertEqual(layers, {'FRAME'})
                    self.assertTrue(all(b['color'] == '#164262' and b['width'] == .70 for a, b in changed))
                else:
                    self.assertNotIn('sample', json.loads(args['data_json']))
                    self.assertNotIn('sample', review(page)['editable']['legend']['fields'])
                    self.assertEqual(data, dict(items=dict(VENT_DOOR=dict(color='#14548c', sync=False))))
                    self.assertEqual(states, {'items.VENT_DOOR.color': 'adjustable',
                                              'items.VENT_DOOR.sync': 'adjustable'})
                    self.assertEqual(layers, {'LEGEND'})
                    self.assertTrue(all(b == dict(a, color='#14548c') for a, b in changed))
                    # Exercise the opt-in synchronization described immediately below the examples.
                    synced = deepcopy(data)
                    synced['items']['VENT_DOOR']['sync'] = True
                    variant = dict(request, arguments=dict(args, data_json=json.dumps(synced)))
                    _, states, changed = preview(variant, page)
                    self.assertEqual(states['items.VENT_DOOR.color'], 'sync')
                    self.assertEqual({a['layer'] for a, b in changed}, {'LEGEND', 'VENT_DOOR', 'VENT_ANCHOR'})
                    self.assertTrue(all(b == dict(a, color='#14548c') for a, b in changed))

    def test_native_and_report_families_accept_their_exchange_example(self):
        pages = [cad.pit_sheet(pit_model(), '露天', 'a'*64),
                 cad_pit_section.pit_section_sheet(surface(), '露天', 'a'*64),
                 cad.mine_sheet(mine_state(), 1, False), cad.mine_sheet(mine_state(), 1, True),
                 cad.normal_sheet(mine_state(), 1), cad_vent.vent_sheet(example(), 1),
                 plan(road()), self.page, profile(model([(0, 100, 101), (50, 102, 101)]))]
        for mine in (underground(), open_model()):
            section = ('B01', dict(plane=mine.units[0])) if mine.open else ('L01', dict(plane=15))
            pages += cad_report.read_sheets((code, geo.plot(mine, code=code, **opts).encode('utf8'))
                                            for code, opts in [('P01', {}), ('A–A′', dict(section=True)),
                                                               section, ('M00', dict(section=True, detail=True)),
                                                               ('M01', dict(plane=15, detail=True))])
        for page in pages:
            with self.subTest(code=page['code']):
                doc = review(page)
                text = encode(doc)
                result = cad_assess.assess(text, encode(doc['editable']['example']))
                self.assertTrue(result['ok'] and result['applicable'])
                self.assertEqual(result['sheet'], doc['sheet'])
                self.assertEqual(result['page_family'], doc['page_family'])
                self.assertEqual(fields(result), {'color': 'adjustable'})
                if result['sheet'] == 'REPORT':
                    self.assertFalse(assess(doc, border='double')['applicable'])
                    item = next(iter(doc['editable']['legend']['items']), None)
                    if item:
                        self.assertFalse(assess(doc, 'legend', items={item: dict(size=110)})['applicable'])

    def test_no_skipped_or_reflected_fields_even_for_unknown_targets_and_partial_input(self):
        result = assess(self.guide, 'layers', PRIVATE_LAYER=dict(width=50, color='#ce0044'),
                        DESIGN_LINE=dict(width=35, symbol='circle'), ENDPOINT=dict(symbol='diamond'))
        self.assertTrue(result['ok'])
        self.assertFalse(result['applicable'])
        self.assertEqual(len(result['changes']), 5)
        self.assertEqual(fields(result)['DESIGN_LINE.width'], 'adjustable')
        self.assertEqual(fields(result)['DESIGN_LINE.symbol'], 'unavailable')
        self.assertEqual(fields(result)['ENDPOINT.symbol'], 'adjustable')
        self.assertEqual(sum(r['status'] == 'unavailable' for r in result['changes']), 3)
        self.assertNotIn('PRIVATE_LAYER', encode(result))
        self.assertNotIn('#ce0044', encode(result))
        self.assertNotIn('私人名称', encode(result))
        self.assertFalse(assess(self.guide, size=105)['applicable'])
        result = assess(self.guide, 'legend', size=105, items={'DESIGN_LINE': dict(size=110)})
        self.assertEqual(fields(result), {'size': 'unavailable', 'items.DESIGN_LINE.size': 'adjustable'})

    def test_fixed_or_unlinked_symbols_do_not_accept_sync(self):
        doc = review(profile(model([(0, 100, None), (50, 102, None)]), verified=False))
        result = assess(doc, 'legend', items={'PROFILE_GROUND': dict(sync=True, width=50)})
        self.assertFalse(result['applicable'])
        self.assertEqual(list(fields(result).values()), ['unavailable', 'unavailable'])
        doc = review(cad.pit_sheet(pit_model(), '露天', 'a'*64))
        result = assess(doc, 'legend', items={'INDUSTRY_AND_MINERAL': dict(sync=True, color='#334455')})
        self.assertEqual(fields(result)['items.INDUSTRY_AND_MINERAL.sync'], 'unavailable')
        self.assertEqual(fields(result)['items.INDUSTRY_AND_MINERAL.color'], 'adjustable')

    def test_real_bindings_partial_and_full_overrides_approximation_and_grey_coexist(self):
        doc = review(self.page, mono=True, legend={'items': {'GAP_LINE': dict(sync=True, color='#123456')}})
        doc['page'] = dict(number=2, total=3, family_count=2, scope='family')
        result = assess(doc, 'layers', GAP_LINE=dict(color='#001122', dash='dash'),
                        ENDPOINT=dict(color='#112233', fill='#334455'))
        self.assertTrue(result['applicable'])
        flags = {r['path']: r['flags'] for r in result['changes']}
        self.assertEqual(flags['GAP_LINE.color'], ['overridden', 'monochrome'])
        self.assertIn('approximate', flags['GAP_LINE.dash'])
        self.assertEqual(flags['ENDPOINT.color'], ['partial', 'mixed', 'monochrome'])
        self.assertEqual(flags['ENDPOINT.fill'], ['monochrome'])
        self.assertIn('其他页', ''.join(result['warnings']))
        self.assertTrue(all(r['message'] and r['flags'][0] == r['status'] for r in result['changes']))

    def test_merge_respects_existing_sync_and_explicit_false(self):
        doc = review(self.page, legend={'items': {'DESIGN_LINE': dict(sync=True, color='#123456')}})
        result = assess(doc, 'legend', items={'DESIGN_LINE': dict(width=35)})
        self.assertEqual(fields(result), {'items.DESIGN_LINE.width': 'sync'})
        result = assess(doc, 'legend', items={'DESIGN_LINE': dict(width=35, sync=False)})
        self.assertEqual(fields(result), {'items.DESIGN_LINE.width': 'adjustable',
                                         'items.DESIGN_LINE.sync': 'adjustable'})
        result = assess(self.guide, 'legend', items={'DESIGN_LINE': dict(width=35, sync=True, label='文字')})
        self.assertEqual(fields(result)['items.DESIGN_LINE.width'], 'sync')
        self.assertEqual(fields(result)['items.DESIGN_LINE.label'], 'adjustable')

    def test_reference_links_use_our_catalog_and_not_titles_from_the_page(self):
        page = json.loads(encode(self.guide))
        for r in page['rules']:
            r.update(title='untrusted', clause='untrusted')
        result = assess(page, 'layers', DESIGN_LINE=dict(width=50, color='#ffffff'))
        self.assertTrue(result['applicable'])
        row = next(x for x in result['changes'] if x['path'] == 'DESIGN_LINE.width')
        self.assertEqual(row['reference'], dict(value=70, differs=True, unit='0.01 mm'))
        self.assertTrue({'linework','road-pens','road-cross'} <= set(row['rule_ids']))
        links = result['reference_index']
        self.assertEqual(set(links), {key for x in result['changes'] for key in x['rule_ids']})
        self.assertEqual(links['road-pens']['source'], 'GB 50162-92')
        self.assertEqual(links['linework']['source'], 'GB/T 17450-1998')
        self.assertNotIn('untrusted', encode(result))
        self.assertTrue(any('纯白' in v for v in result['warnings']))
        exact = assess(page, 'layers', DESIGN_LINE=dict(width=70))
        self.assertFalse(exact['changes'][0]['reference']['differs'])

    def test_road_effective_reference_follows_the_primary_stroke_and_its_alias(self):
        pen = dict(sync=True, width=35, dash='dot')
        preset_items = {'DESIGN_LINE': pen}
        result = assess(self.guide, 'legend', items=preset_items)
        self.assertTrue(result['legend_effects_complete'])
        changes = {r['path']: r for r in result['changes']}
        effects = {(r['layer'], r['field']): r for r in result['legend_effects']}
        self.assertEqual(set(effects), {('DESIGN_LINE', 'width'), ('DESIGN_LINE', 'dash'),
                                        ('DESIGN_VERTEX', 'width')})
        self.assertTrue(all(e['action'] == 'takeover' and e['scope'] == 'all' for e in effects.values()))
        actual = review(self.page, legend=dict(items=preset_items))
        for (layer, field), effect in effects.items():
            paper = actual['editable']['layers'][layer]['paper']
            if field == 'width':
                self.assertEqual(effect['after']/100, paper['width_mm'])
            else:
                self.assertEqual(list(ink.DASH[effect['after']]), paper['dash_mm'])
            ref = effect['effective_reference']
            if layer == 'DESIGN_VERTEX':
                self.assertIsNone(ref['reference'])
                self.assertIsNone(ref['differs'])
            else:
                self.assertEqual(ref, changes['items.DESIGN_LINE.'+field]['effective_reference'])
                self.assertEqual(ref['status'], 'known')
                self.assertEqual(ref['reference'], actual['reference'][layer][field])
                self.assertTrue(ref['differs'])
        # A layer preset matching the reference cannot displace the active legend.
        checked = assess(actual, 'layers', DESIGN_LINE=dict(width=70, dash='solid'))
        self.assertEqual(checked['legend_effects'], [])
        for row in checked['changes']:
            self.assertFalse(row['reference']['differs'])
            self.assertTrue(row['effective_reference']['differs'])
            self.assertEqual(row['effective_reference']['value'], pen[row['path'].split('.')[1]])

    def test_disabling_a_door_releases_every_control_including_omitted_width(self):
        page = cad_vent.vent_sheet(example(), 1)
        doc = review(page, legend=dict(items={'VENT_DOOR': dict(color='#223344', width=120, sync=True)}))
        result = assess(doc, 'legend', items={'VENT_DOOR': dict(color='#14548c', sync=False)})
        effects = {(e['layer'], e['field']): e for e in result['legend_effects']}
        self.assertEqual(set(effects), {(k, f) for k in ('VENT_ANCHOR', 'VENT_DOOR') for f in ('color', 'width')})
        self.assertTrue(all(e['action'] == 'release' for e in effects.values()))
        self.assertTrue(any('关闭同步' in text for text in result['warnings']))
        self.assertIn('关闭同步', next(c['message'] for c in result['changes'] if c['path'].endswith('.sync')))
        restored = review(page, legend=dict(items={'VENT_DOOR': dict(color='#14548c', width=120)}))
        actual = restored['editable']['layers']['VENT_DOOR']['paper']
        width = effects['VENT_DOOR', 'width']
        self.assertEqual((width['before'], width['after']), (120, 48))
        self.assertEqual(width['after']/100, actual['width_mm'])
        self.assertEqual(effects['VENT_DOOR', 'color']['after'], actual['color'])
        self.assertEqual(effects['VENT_ANCHOR', 'color']['scope'], 'partial')
        self.assertIsNone(effects['VENT_ANCHOR', 'color']['after'])
        self.assertNotIn('#14548c', encode(result))

    def test_sync_toggle_alone_retains_existing_pens_and_restores_layer_style(self):
        layer = dict(DESIGN_LINE=dict(width=50))
        for was in (False, True):
            doc = review(self.page, layers=layer, legend=dict(items={'DESIGN_LINE': dict(sync=was, width=35)}))
            result = assess(doc, 'legend', items={'DESIGN_LINE': dict(sync=not was)})
            primary = next(e for e in result['legend_effects'] if e['layer'] == 'DESIGN_LINE')
            self.assertEqual(primary['action'], 'release' if was else 'takeover')
            self.assertEqual((primary['before'], primary['after']), (35, 50) if was else (50, 35))
            self.assertEqual(primary['effective_reference']['reference'], 70)
            self.assertTrue(primary['effective_reference']['differs'])
            repeat = assess(doc, 'legend', items={'DESIGN_LINE': dict(sync=was, width=35)})
            self.assertEqual(repeat['legend_effects'], [])

    def test_sync_updates_per_field_without_changing_an_unlinked_endpoint(self):
        doc = review(self.page, mono=True, legend=dict(items={'GAP_LINE': dict(sync=True, color='#223344')}))
        result = assess(doc, 'legend', items={'GAP_LINE': dict(color='#335577', dash='dot', label='样例')})
        effects = {(e['layer'], e['field']): e for e in result['legend_effects']}
        self.assertEqual(set(effects), {('ENDPOINT', 'color'), ('GAP_POINT', 'color'),
                                        ('GAP_LINE', 'color'), ('GAP_LINE', 'dash')})
        row = effects['ENDPOINT', 'color']
        self.assertEqual((row['action'], row['scope']), ('update', 'partial'))
        self.assertEqual((row['before'], row['after']), ('#223344', '#335577'))
        self.assertEqual(row['effective_reference']['status'], 'partial')
        self.assertIsNone(row['effective_reference']['value'])
        self.assertEqual(effects['GAP_LINE', 'dash']['action'], 'takeover')
        self.assertIsNone(effects['GAP_LINE', 'dash']['before'])  # custom dash length
        self.assertNotIn('样例', encode(result))
        self.assertTrue(any('灰度' in w for w in result['warnings']))

    def test_old_check_does_not_claim_unlinked_pens_or_invent_aliases(self):
        doc = review(self.page, legend=dict(items={'DESIGN_LINE': dict(sync=True, width=35)}))
        edit = doc['editable']
        for row in [*edit['layers'].values(), *edit['legend']['items'].values()]:
            for key in ('bindings', 'overrides', 'controls', 'paper', 'mixed', 'approximate', 'original'):
                row.pop(key, None)
        released = assess(doc, 'legend', items={'DESIGN_LINE': dict(sync=False)})
        self.assertFalse(released['legend_effects_complete'])
        self.assertEqual([r['layer'] for r in released['legend_effects']], ['DESIGN_LINE'])
        effect = released['legend_effects'][0]
        self.assertEqual(effect['scope'], 'unknown')
        self.assertIsNone(effect['after'])
        checked = assess(doc, 'layers', DESIGN_LINE=dict(width=70))
        self.assertFalse(checked['legend_effects_complete'])
        effective = checked['changes'][0]['effective_reference']
        self.assertEqual(effective['status'], 'unknown')
        self.assertIsNone(effective['differs'])

    def test_effect_and_reply_bounds_reject_instead_of_silently_truncating(self):
        for name in ('_EFFECT_LIMIT', '_RESULT_LIMIT'):
            with patch.object(cad_assess, name, 1), self.assertRaises(ValueError) as exc:
                assess(self.guide, 'legend', items={'DESIGN_LINE': dict(width=35, sync=True)})
            self.assertEqual(str(exc.exception), cad_assess._TOO_MANY)

    def test_multiple_active_owners_do_not_create_a_fictitious_uniform_pen(self):
        page = cad_vent.vent_sheet(example(), 1)
        keys = ('VENT_CURTAIN', 'VENT_DOOR', 'VENT_REGULATOR', 'VENT_STOPPING')
        items = {k: dict(sync=True, color='#1234%02x'%i, width=70) for i, k in enumerate(keys)}
        doc = review(page, legend=dict(items=items))
        result = assess(doc, 'layers', VENT_ANCHOR=dict(width=50, color='#221122'))
        rows = {v['path']: v for v in result['changes']}
        self.assertEqual(rows['VENT_ANCHOR.width']['effective_reference']['value'], 70)
        colour = rows['VENT_ANCHOR.color']
        self.assertEqual(colour['status'], 'overridden')
        self.assertEqual(colour['effective_reference']['status'], 'unknown')
        self.assertIsNone(colour['effective_reference']['value'])
        changed = assess(doc, 'legend', items={k: dict(sync=False) for k in reversed(keys)})
        anchors = [r for r in changed['legend_effects'] if r['layer'] == 'VENT_ANCHOR']
        self.assertEqual(len(anchors), 2*len(keys))
        self.assertTrue(all(r['scope'] == 'partial' for r in anchors))
        self.assertEqual(changed, assess(doc, 'legend', items={k: dict(sync=False) for k in keys}))

    def test_unsupported_item_and_untrusted_exports_do_not_add_effects(self):
        doc = deepcopy(self.guide)
        doc['editable']['layers']['DESIGN_LINE']['dxf'] = dict(name='private-layer', width=25)
        with self.assertRaisesRegex(ValueError,'核对表'):
            assess(doc, 'legend', items=dict(DESIGN_LINE=dict(sync=True, width=70)))
        # Descriptive data is checked, never used as the local standard.
        doc['editable']['layers']['DESIGN_LINE']['dxf'] = dict(width_mm=.25)
        doc['reference']['DESIGN_LINE']['width'] = 25
        result = assess(doc, 'legend', items=dict(PRIVATE=dict(width=50, sync=True),
                                                  DESIGN_LINE=dict(sync=True, width=70, symbol='square')))
        self.assertFalse(result['applicable'])
        self.assertNotIn('private', encode(result).lower())
        self.assertTrue(result['legend_effects'])
        for e in result['legend_effects']:
            self.assertEqual((e['legend'], e['field']), ('DESIGN_LINE', 'width'))
            if e['layer'] == 'DESIGN_LINE':
                self.assertEqual(e['effective_reference']['reference'], 70)
                self.assertFalse(e['effective_reference']['differs'])

    def test_white_legend_captions_are_grouped_by_actual_colour_owner(self):
        altered = review(self.page, legend=dict(textColor='#ffffff',
                                                items={'DESIGN_LINE':dict(textColor='#ffffff')}))
        targets = [v['ref'] for v in altered['facts'] if v['rule']=='linework']
        self.assertEqual(sorted(targets), [['legend','','textColor'],['legend','DESIGN_LINE','textColor']])

    def test_check_version_and_multi_page_are_visible_at_assessment(self):
        page = dict(self.guide, page=dict(number=2, total=5, family_count=3, scope='family'),
                    version='2027.01.01.1')
        result = assess(page, border='single')
        self.assertTrue(result['applicable'])
        self.assertEqual(result['standards_version'], cad_standards.catalog()['version'])
        self.assertTrue(any('其他页' in v for v in result['warnings']))
        self.assertTrue(any('旧版' in v for v in result['warnings']))

    def test_paper_white_only_flags_newly_white_objects(self):
        self.assertFalse(any(r['rule']=='linework' and r['state']=='attention'
                             for r in self.guide['facts']))
        for key in ('color','textColor'):
            with self.subTest(field=key):
                altered = review(self.page, frame={key:'#ffffff'})
                rows = [v for v in altered['facts'] if v['rule']=='linework']
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['state'], 'attention')
                self.assertIn('白色', rows[0]['value'])
                self.assertIn(key, rows[0]['ref'])

    def test_legacy_without_paper_or_binding_samples_is_qualified(self):
        doc = deepcopy(self.guide)
        doc.pop('page', None)
        editable = doc['editable']
        for row in [*editable['layers'].values(), *editable['legend']['items'].values()]:
            for key in ('paper', 'mixed', 'approximate', 'original', 'original_mixed',
                        'bindings', 'overrides', 'controls'):
                row.pop(key, None)
        result = assess(doc, 'layers', DESIGN_LINE=dict(width=35))
        self.assertTrue(result['applicable'])
        self.assertIn('关联信息', ''.join(result['warnings']))

    def test_legend_typography_overrides_include_current_items_and_pending_changes(self):
        doc = review(self.page, legend={'items': {'DESIGN_LINE': dict(weight='bold')}})
        self.assertEqual(fields(assess(doc, 'legend', weight='regular'))['weight'], 'partial')
        legend = doc['editable']['legend']
        items = {key: dict(weight='bold') for key in legend['items'] if key != 'DESIGN_LINE'}
        # A report without a heading has no other text following the common style.
        legend['fields'] = [key for key in legend['fields'] if key != 'heading']
        result = assess(doc, 'legend', weight='regular', items=items)
        self.assertEqual(fields(result)['weight'], 'overridden')
        self.assertTrue(result['applicable'])
        result = assess(self.guide, 'legend', items={'GAP_LINE': dict(sync=True)})
        self.assertIn('单独开启同步', ''.join(result['warnings']))

    def test_inconsistent_binding_claims_fail_and_optional_coverage_can_be_inferred(self):
        doc = review(self.page, legend={'items': {'GAP_LINE': dict(color='#112233', sync=True)}})
        row = doc['editable']['layers']['ENDPOINT']
        row['overrides']['color']['scope'] = 'all'
        with self.assertRaises(ValueError):
            assess(doc, 'layers', ENDPOINT=dict(color='#222222'))
        row.pop('overrides')
        self.assertEqual(fields(assess(doc, 'layers', ENDPOINT=dict(color='#222222')))['ENDPOINT.color'],
                         'partial')

    def test_instructions_external_links_and_input_lettering_never_reach_output(self):
        doc = deepcopy(self.guide)
        result = assess(doc, banner='测试甲', reference='A1')
        doc.update(instructions='secret text', lookup={'tool': 'not-a-tool'}, label='private text')
        doc['rules'][0]['text'] = 'secret rule'
        doc['facts'][0]['value'] = 'secret note'
        next(iter(doc['sources'].values()))['url'] = 'file:///private'
        doc['editable']['note'] = 'secret guidance'
        doc['editable']['example']['name'] = 'secret example'
        self.assertEqual(assess(doc, banner='测试乙', reference='B2'), result)
        for token in ('测试甲', '测试乙', 'A1', 'B2', 'secret', 'private', 'http', '私人名称'):
            self.assertNotIn(token, encode(result))
        self.assertEqual(result, cad_assess.assess('\ufeff'+encode(doc), '\ufeff'+preset(banner='测试甲', reference='A1')))

    def test_malformed_or_forged_capabilities_cannot_authorise_input(self):
        for path, value in [
            ('schema', 'bad'), ('version', 'other'), ('sheet', 'UG-04'), ('page_family', 'REPORT'),
            ('mono', 1), ('editable', None), ('facts', []), ('rules', [{}]), ('sources', []),
            ('page', dict(number=2, total=1, family_count=1, scope='family')),
            ('editable.values.width', [42]), ('editable.size_max.default', 110),
            ('editable.layers.PRIVATE', {}), ('editable.layers.DESIGN_LINE.base.symbol', 'circle'),
            ('editable.layers.DESIGN_LINE.base.width', 42), ('editable.layers.DESIGN_LINE.style', {'width': True}),
            ('editable.layers.DESIGN_LINE.paper', {'width_mm': 'private'}),
            ('editable.layers.DESIGN_LINE.bindings', {'PRIVATE': ['width']}),
            ('editable.layers.DESIGN_LINE.overrides', {'width': {'scope': 'all', 'keys': ['PRIVATE']}}),
            ('editable.legend.items.DESIGN_LINE.controls', {'PRIVATE': ['color']}),
            ('editable.legend.items.DESIGN_LINE.fields', ['sync', 'label', 'symbol']),
            ('editable.frame.fields', ['color', 'PRIVATE'])
        ]:
            with self.subTest(path=path):
                doc = deepcopy(self.guide)
                obj, *tail = path.split('.')
                parent = doc
                for child in tail:
                    parent, obj = parent[obj], child
                parent[obj] = value
                with self.assertRaises(ValueError) as err:
                    assess(doc, width=50)
                self.assertEqual(str(err.exception), cad_assess._CHECK)

    def test_pretty_json_limits_are_utf8_byte_limits(self):
        def pad(text, n):
            return text + ' ' * (n - len(text.encode('utf8')))

        check = pad(encode(self.guide), 128*1024)
        style = pad(preset(color='#001122'), 58*1024)
        self.assertTrue(cad_assess.assess(check, style)['applicable'])
        for a, b in ((check+' ', style), (check, style+' ')):
            with self.assertRaises(ValueError):
                cad_assess.assess(a, b)

    def test_invalid_json_and_duplicate_keys_fail_without_exposing_content(self):
        check, style = encode(self.guide), preset(color='#001122')
        for bad in (None, {}, [], 'private.json', '"private.json"', 'NaN', '[1e9999]', b'{}',
                    '{"private":'+'['*3000+'0'+']'*3000+'}', '{"x":1,"x":1}', '\ud800'):
            for a, b in ((bad, style), (check, bad)):
                with self.assertRaises(ValueError) as err:
                    cad_assess.assess(a, b)
                self.assertNotIn('private', str(err.exception))
        for extra in ('"mono":false', '"extra":"\\u0000"', '"extra":"\\u007f"', '"extra":"\\ud800"',
                      '"extra":1e9999', '"extra":NaN', '"extra":'+'['*15+'0'+']'*15):
            with self.assertRaises(ValueError):
                cad_assess.assess('{'+extra+','+check[1:], style)
        with self.assertRaises(ValueError):
            cad_assess.assess(check, style.replace('"color":', '"color":"#000000","\\u0063olor":'))

    def test_invalid_presets_fail_before_any_partial_assessment(self):
        check = encode(self.guide)
        for text in (preset(), preset('layers', DESIGN_LINE={}), preset('layers', DESIGN_LINE=dict(width=35),
                     PRIVATE={}), preset('legend', items={'GAP_LINE': dict(sync=1)}),
                     preset(width=42), preset(width=True), preset(color='#AABBCC'), preset('frame', layers={}),
                     preset('layers', DESIGN_LINE=dict(width=35, PRIVATE=1)), preset(banner='private\nnote')):
            with self.assertRaises(ValueError) as err:
                cad_assess.assess(check, text)
            self.assertEqual(str(err.exception), cad_assess._PRESET)
        with patch.object(plot, 'require_plot_glyphs', side_effect=ValueError('private character')) as glyphs:
            with self.assertRaises(ValueError) as err:
                cad_assess.assess(check, preset(banner='文字'))
            glyphs.assert_called_once()
            self.assertEqual(str(err.exception), cad_assess._PRESET)


if __name__ == '__main__':
    unittest.main()
