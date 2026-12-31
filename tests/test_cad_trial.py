"""Preset trials on synthetic, sealed workbench previews. No library or native CAD."""
from copy import deepcopy
from importlib.util import find_spec
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_sheets import _Fixture, cad, plot
import cad_style_transfer as transfer
import cad_styles_store as store
import cad_trial


def preset(scope, data):
    return json.dumps(dict(schema=transfer.SCHEMA, scope=scope, name='试图样式', data=data),
                      ensure_ascii=False, allow_nan=False)


def replace_group(args, result):
    """Adopt the returned group only, without applying the incoming patch again."""
    adopted = deepcopy(args)
    family, scope = result['page_family'], result['scope']
    styles = adopted['styles']
    group = styles.setdefault(family, {})
    if result['group']:
        group[scope] = deepcopy(result['group'])
    else:
        group.pop(scope, None)
    if not group:
        del styles[family]
    return adopted


class ImpactSlots(unittest.TestCase):
    def test_only_bound_legend_slots_count_and_two_pass_fill_is_one_object(self):
        def caption(layer, value):
            return dict(type='text', layer=layer, value=value, color='#102030',
                        x=30, y=40, size=3, bold=False, align='start')

        mark = dict(type='path', layer='LEGEND', xy=[(30, 41), (40, 41)],
                    color='#102030', width=.18, dash=[], closed=False)
        area = dict(mark, layer='ORE', xy=[(0, 0), (1, 0), (1, 1)], fill='#102030', closed=True)
        ops = [caption('PANEL_TEXT', '图例'), caption('PANEL_TEXT', '位置'),
               mark, caption('LEGEND_TEXT', '设计横断线'), dict(mark), caption('LEGEND_TEXT', '附注'), area]
        before = dict(code='RD-02', ops=ops)
        after = dict(before, ops=[dict(op, color='#cccccc') for op in ops])
        after['ops'][-1]['fill'] = '#cccccc'
        group = cad_trial._impact_group(before, 'RD-02', 'layers')
        with patch.object(cad_trial.cad_keys, 'entries', wraps=cad_trial.cad_keys.entries) as entries:
            for mono in (False, True):
                parts = [0, 0, 0]
                count, _ = cad_trial._diff(before, after, mono, len(ops), group=group, impact=parts)
                self.assertEqual(parts, [4, 3, 0])
                self.assertEqual(count, sum(parts))
            entries.assert_called_once_with(before)


@unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'), 'Rendering libraries')
class Trial(_Fixture):
    def setUp(self):
        super().setUp()
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))
        for owner, method in ((store, 'service'), (store, '_folder'), (transfer, 'transfer'), (cad, '_save')):
            spy = self.enterContext(patch.object(owner, method, side_effect=AssertionError(method)))
            self.addCleanup(spy.assert_not_called)
        self.addCleanup(self.convert.assert_not_called)

    def tearDown(self):
        self.assertFalse(self.out.exists())
        super().tearDown()

    def request(self, styles=None, *, kind='road', **kwargs):
        return self.args(kind, review=True, vectors=True, styles=deepcopy(styles or {}), **kwargs)

    def batch(self, styles=None, page=0):
        # Only the first section has a readable ground centre. Both have one
        # flagged endpoint, on opposite sides, and belong to the same family.
        self.road['sections'][0][6:] = [[[0, 300.5], [-4, 300.3]], [[0, 300.5], [4, 299.9]], .4, 0]
        self.road['sections'][2][8:] = [0, .04]
        self.road['gaps'] = [[0, 'left', .4], [100, 'right', .04]]
        source = dict(self.refs['road'], batch=0)
        del source['index']
        return self.request(styles, page=page, source=source)

    def try_style(self, args, scope, data):
        prior = deepcopy(args)
        original = self.call(args)
        report = original['review']
        self.assertEqual(report['page_family'], original['appearance']['family'])
        self.assertEqual(report['page']['number'], args['page'] + 1)
        self.assertEqual(report['page']['total'], len(original['pages']))
        trial = dict(ticket=original['ticket'], preset_json=preset(scope, data))
        reply = self.call(dict(args, trial=trial))
        self.assertNotIn('impact', reply)
        self.assertEqual(args, prior)
        self.assertTrue(reply['ok'])
        self.assertEqual(reply['source_ticket'], original['ticket'])
        self.assertEqual(reply['scope'], scope)
        self.assertEqual(reply['page'], args['page'])
        self.assertEqual(reply['mono'], args['mono'])
        self.assertEqual(reply['range'], report['page'])
        self.assertEqual(reply['page_family'], report['page_family'])
        self.assertEqual(reply['assessment']['page_family'], report['page_family'])
        return original, reply

    def verify(self, args, scope, data, group, pages, counts=None):
        original, reply = self.try_style(args, scope, data)
        self.assertTrue(reply['assessment']['applicable'])
        self.assertEqual(reply['name'], '试图样式')
        self.assertEqual(reply['patch'], data)
        self.assertEqual(reply['group'], group)
        self.assertEqual(reply['changed_pages'], pages)
        self.assertEqual(reply['changed'], sum(r['count'] for r in reply['layers']))
        if counts is not None:
            self.assertEqual({r['key']: r['count'] for r in reply['layers']}, counts)
            self.assertEqual(reply['changed'], sum(counts.values()))
        for row in reply['layers']:
            self.assertTrue(row['label'] and row['count'] > 0)
            x, y = row['at']
            self.assertTrue(math.isfinite(x) and math.isfinite(y) and 0 <= x <= 420 and 0 <= y <= 297)
        # Independent ordinary previews must agree with the proposed sheet,
        # including other scopes and families in the entire sealed book.
        actual = self.call(replace_group(args, reply))
        self.assertEqual(reply['ticket'], actual['ticket'])
        self.assertEqual(reply['preview'], actual['preview'])
        self.assertEqual(reply['vectors']['svg'], actual['vectors']['svg'])
        self.assertNotIn('pick', reply['vectors'])
        self.assertNotIn('measure', reply['vectors'])
        visible = args['page'] + 1 in pages
        self.assertEqual(bool(reply['changed']), visible)
        self.assertEqual(original['preview'] != actual['preview'], visible)
        self.assertEqual(original['vectors']['svg'] != actual['vectors']['svg'], visible)
        return reply

    def unavailable(self, args, scope, data):
        _, reply = self.try_style(args, scope, data)
        self.assertFalse(reply['assessment']['applicable'])
        self.assertTrue(any(r['status'] == 'unavailable' for r in reply['assessment']['changes']))
        self.assertFalse(set(reply) & {'group', 'patch', 'preview', 'ticket', 'changed', 'changed_pages',
                                       'vectors', 'layers'})

    def test_layer_merge_preserves_other_fields_scopes_and_families(self):
        old = {'RD-01': dict(frame=dict(banner='A', reference='X-15'),
                             layers=dict(ALIGNMENT=dict(dash='axis', color='#773344'), SELECTED=dict(point=120)),
                             legend=dict(heading='图示', items=dict(ALIGNMENT=dict(label='自定路线')))),
               'RD-02': dict(frame=dict(banner='B')), 'UG-01': dict(frame=dict(banner='C'))}
        args = self.request(old)
        data = dict(ALIGNMENT=dict(color='#123456', width=90), SELECTED=dict(symbol='diamond'))
        expected = dict(ALIGNMENT=dict(color='#123456', dash='axis', width=90),
                        SELECTED=dict(point=120, symbol='diamond'))
        result = self.verify(args, 'layers', data, expected, [1])
        for text in ('A', 'X-15', '自定路线', '图示'):
            self.assertIn('>'+text+'</text>', result['vectors']['svg'])
        self.assertEqual(args['styles'], old)
        self.assertEqual(self.call(args)['ticket'], result['source_ticket'])

    def test_independent_trials_start_at_original_and_do_not_stack(self):
        args = self.request(kind='mine', page=2)
        one = self.verify(args, 'layers', dict(SECTION_POINT=dict(symbol='cross')),
                          dict(SECTION_POINT=dict(symbol='cross')), [3])
        two = self.verify(args, 'frame', dict(reference='D-09'), dict(reference='D-09'), [3], {'TITLE': 1})
        self.assertEqual(one['source_ticket'], two['source_ticket'])
        self.assertNotEqual(one['ticket'], two['ticket'])
        self.assertEqual(one['page_family'], 'UG-03')
        self.assertEqual(args['styles'], {})

    def test_unchanged_banner_not_counted_when_outer_decorations_move(self):
        for before, after, count in [('corner', 'double', 5), ('double', 'corner', 5),
                                     ('single', 'corner', 4), ('double', 'single', 1)]:
            with self.subTest(before=before, after=after):
                args = self.request({'RD-01': dict(frame=dict(banner='A', border=before))})
                self.verify(args, 'frame', dict(border=after), dict(banner='A', border=after),
                            [1], {'FRAME': count})

    def test_unchanged_title_size_does_not_create_a_false_trial_difference(self):
        args = self.request()
        same = self.verify(args, 'frame', dict(size=100), dict(size=100), [], {})
        self.assertEqual(same['changed'], 0)
        smaller = self.verify(args, 'frame', dict(size=95), dict(size=95), [1])
        self.assertGreater(smaller['changed'], 0)

    def test_different_endpoints_can_change_while_both_summaries_are_mixed(self):
        args = self.batch({'RD-02': dict(legend=dict(items=dict(GAP_LINE=dict(sync=True, color='#aa0000'))),
                                         layers=dict(ENDPOINT=dict(color='#0000cc')))}, 1)
        before = self.call(args)
        incoming = preset('layers', dict(ENDPOINT=dict(color='#00aa00')))
        trial = dict(ticket=before['ticket'], preset_json=incoming, display=dict(number=2, mono=False))
        result = self.call(dict(args, trial=trial))
        self.assertEqual(result['changed'], 1)
        self.assertEqual(result['layers'][0]['key'], 'ENDPOINT')
        self.assertEqual(result['printed'], [{'ENDPOINT.color': None}, {'ENDPOINT.color': None}])

    def test_monochrome_same_shade_and_fully_overridden_width_have_no_visible_change(self):
        styles = {'RD-01': dict(layers=dict(ALIGNMENT=dict(color='#112233')))}
        data = dict(ALIGNMENT=dict(color='#331122'))
        gray = self.verify(self.request(styles, mono=True), 'layers', data, data, [], {})
        self.assertIn('monochrome', gray['assessment']['changes'][0]['flags'])
        self.assertNotEqual(gray['source_ticket'], gray['ticket'])
        self.verify(self.request(styles), 'layers', data, data, [1])
        args = self.request({'RD-01': dict(legend=dict(items=dict(ALIGNMENT=dict(sync=True, width=70))))})
        shadowed = dict(ALIGNMENT=dict(width=90))
        result = self.verify(args, 'layers', shadowed, shadowed, [], {})
        self.assertIn('overridden', result['assessment']['changes'][0]['flags'])

    def test_same_family_partial_override_and_page_specific_layers(self):
        args = self.batch({'RD-02': dict(legend=dict(items=dict(GAP_LINE=dict(sync=True, color='#cc0011'))))}, 1)
        data = dict(ENDPOINT=dict(color='#222299'))
        result = self.verify(args, 'layers', data, data, [1, 2], {'ENDPOINT': 1})
        self.assertIn('partial', result['assessment']['changes'][0]['flags'])
        self.assertEqual(result['range'], dict(number=2, total=2, family_count=2, scope='family'))
        self.assertEqual(result['page_family'], 'RD-02')
        first = dict(args, page=0)
        left = self.call(first)
        adopted = self.call(replace_group(first, result))
        self.assertNotEqual(left['preview'], adopted['preview'])
        self.assertNotEqual(left['vectors']['svg'], adopted['vectors']['svg'])
        point = dict(CENTER_GROUND=dict(symbol='cross'))
        one = self.verify(first, 'layers', point, point, [1], {'CENTER_GROUND': 1})
        self.unavailable(args, 'layers', point)
        right = self.call(args)
        same = self.call(replace_group(args, one))
        self.assertEqual(right['preview'], same['preview'])
        self.assertEqual(right['vectors']['svg'], same['vectors']['svg'])

    def test_legend_unsync_merges_custom_text_and_preserves_explicit_release(self):
        rule = dict(ALIGNMENT=dict(sync=True, width=70, label='本线'), SELECTED=dict(label='选桩'))
        args = self.request({'RD-01': dict(legend=dict(heading='说明', items=rule))})
        data = dict(items=dict(ALIGNMENT=dict(sync=False)))
        expected = dict(heading='说明', items=dict(ALIGNMENT=dict(sync=False, width=70, label='本线'),
                                                      SELECTED=dict(label='选桩')))
        self.verify(args, 'legend', data, expected, [1], {'ALIGNMENT': 1})
        args = self.request({'RD-01': dict(legend=dict(items=dict(ALIGNMENT=dict(sync=True))))})
        off = self.verify(args, 'legend', data, data, [], {})
        self.assertEqual(replace_group(args, off)['styles'], {'RD-01':dict(legend=data)})
        self.assertNotEqual(off['ticket'], self.call(self.request())['ticket'])
        args = self.request({'RD-01': dict(frame=dict(banner='Demo'))})
        stored = self.verify(args, 'legend', data, data, [], {})
        self.assertNotEqual(stored['ticket'], stored['source_ticket'])
        noop = self.verify(replace_group(args, stored), 'legend', data, data, [], {})
        self.assertEqual(noop['ticket'], noop['source_ticket'])

    def test_mixed_unsupported_fields_refuse_the_entire_proposal(self):
        mine = self.request(kind='mine', page=2)
        road = self.request()
        cases = [
            (mine, 'layers', dict(SECTION_POINT=dict(symbol='cross'), SECTION_ORIGIN=dict(symbol='diamond'))),
            (mine, 'legend', dict(heading='图例')),
            (road, 'frame', dict(border='corner', size=105)),
            (road, 'layers', dict(ALIGNMENT=dict(color='#112233', symbol='diamond'))),
            (road, 'layers', dict(ALIGNMENT=dict(width=50), DESIGN_LINE=dict(dash='axis'))),
            (self.request(page=2), 'legend', dict(items=dict(PROFILE_GROUND=dict(label='改名')))),
        ]
        for args, scope, data in cases:
            with self.subTest(data=data):
                self.unavailable(args, scope, data)

    def test_seal_rechecks_page_colour_source_and_unrelated_family(self):
        args = self.batch(page=1)
        view = self.call(args)
        trial = dict(ticket=view['ticket'], preset_json=preset('frame', dict(width=70)))
        other = dict(self.refs['road'], index=0)
        for changes in (dict(page=0), dict(mono=True), dict(source=other),
                        dict(styles={'UG-04': dict(frame=dict(width=50))}),
                        dict(styles={'RD-02': dict(frame=dict(width=50))})):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, '更新预览'):
                self.call(dict(args, trial=trial, **changes))
        for invalid in (dict(page=-1), dict(page=True), dict(page=2), dict(workspace_id='stale'),
                        dict(source=dict(args['source'], pin='a'*64))):
            with self.subTest(request=invalid), self.assertRaises(ValueError):
                self.call(dict(args, trial=trial, **invalid))
        # Even a fixture with a constant source pin must re-seal all pages.
        self.road['sections'][0][6][0][1] = self.road['sections'][0][7][0][1] = 300.7
        with self.assertRaisesRegex(ValueError, '更新预览'):
            self.call(dict(args, trial=trial))

    def test_trial_requires_all_preview_flags_and_cannot_publish(self):
        args = self.request()
        view = self.call(args)
        trial = dict(ticket=view['ticket'], preset_json=preset('frame', dict(width=70)))
        body = dict(args, trial=trial)
        for field in ('styles', 'review', 'vectors', 'task'):
            with self.subTest(missing=field), self.assertRaises(ValueError):
                self.call({k: v for k, v in body.items() if k != field})
        for changes in (dict(review=1), dict(vectors=0), dict(styles=[]), dict(book=False),
                        dict(dwg=True), dict(ticket=view['ticket']), dict(group={}), dict(page_family='UG-01'),
                        dict(task='publish', book=False, dwg=False, ticket=view['ticket'])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call(dict(body, **changes))
        # Use the otherwise valid publication envelope, including the candidate
        # ticket and group. The extra trial request itself must be rejected.
        suggestion = self.call(body)
        publish = replace_group(args, suggestion)
        del publish['review'], publish['vectors']
        publish.update(task='publish', ticket=suggestion['ticket'], book=False, dwg=False, trial=trial)
        with self.assertRaises(ValueError):
            self.call(publish)

    def test_invalid_json_ticket_and_tampered_trial_metadata(self):
        args = self.request()
        token = self.call(args)['ticket']
        text = preset('frame', dict(color='#112233'))
        trial = dict(ticket=token, preset_json=text)
        invalid = [None, [], {}, dict(ticket=token), dict(preset_json=text), dict(trial, scope='layers'),
                   dict(trial, page=0), dict(trial, review={}), dict(trial, applicable=True)]
        invalid += [dict(trial, ticket=bad) for bad in ('0'*64, 'A'*64, '0'*63, 0, None)]
        invalid += [dict(trial, preset_json=bad) for bad in (
            None, {}, [text], '', '{', 'null', text+text, '['+text+']', ' '*transfer.LIMIT+text,
            '{"name":"duplicate",'+text[1:], preset('frame', {}), preset('layers', dict(FRAME=dict(width=50))),
            preset('frame', dict(width='50')), preset('frame', dict(color='#ABCDEF')),
            preset('legend', dict(items={'SELECTED': {'sync': 1}})), text.replace(transfer.SCHEMA, 'unknown'))]
        for i, bad in enumerate(invalid):
            with self.subTest(index=i), self.assertRaises(ValueError):
                self.call(dict(args, trial=bad))
        self.assertEqual(self.call(args)['ticket'], token)

    def test_other_colour_views_are_independent_of_mode_and_publish_ticket(self):
        styles = {'RD-01': dict(layers=dict(ALIGNMENT=dict(color='#112233')))}
        args = self.request(styles, mono=True)
        before = self.call(args)
        source = dict(ticket=before['ticket'], preset_json=preset('layers', dict(ALIGNMENT=dict(color='#331122'))))
        same = self.call(dict(args, trial=dict(source, display=dict(mono=True, number=0))))
        other = self.call(dict(args, trial=dict(source, display=dict(mono=False, number=1))))
        self.assertEqual(same['display'], dict(number=1, mono=True, eligible=[1], color_pages=[1], mono_pages=[]))
        self.assertEqual(same['impact'], other['impact'])
        self.assertEqual(same['impact']['rows'], [dict(number=1, color=[1, 1, 0], mono=[0, 0, 0])])
        self.assertNotIn('baseline', same)
        self.assertEqual(same['ticket'], other['ticket'])
        self.assertEqual(other['display']['number'], 1)
        self.assertEqual(other['changed_pages'], [1])
        self.assertEqual(other['baseline']['preview'], self.call(dict(args, mono=False))['preview'])
        self.assertEqual(other['preview'], self.call(dict(replace_group(args, same), mono=False))['preview'])
        self.assertEqual(same['printed'][0], same['printed'][1])
        self.assertEqual(other['printed'], [{'ALIGNMENT.color':'#112233'},{'ALIGNMENT.color':'#331122'}])
        self.assertNotEqual(other['preview'], same['preview'])
        self.assertEqual(self.call(args), before)

    def test_impact_uses_original_slots_across_missing_and_synced_ground(self):
        styles = {'RD-02': dict(legend=dict(items=dict(EXISTING_GROUND=dict(sync=True, color='#112233'))))}
        args = self.batch(styles)
        self.road['sections'][0][6:8] = [None, None]
        self.road['sections'][2][6:8] = [[[0, 302.5], [-4, 301.9]], [[0, 302.5], [4, 301.94]]]
        origin = self.call(args)
        # Only a colour is supplied. The existing link must still reach both
        # the ground trace and its centre dot on the second section.
        incoming = preset('legend', dict(items=dict(EXISTING_GROUND=dict(color='#331122'))))
        expected = dict(schema='mining-cad-impact/1', sheet='RD-02', page_family='RD-02', scope='legend',
                        origin=1, total=2, family_count=2, columns=['drawing', 'legend', 'frame'], rows=[
                            dict(number=1, color=[0, 1, 0], mono=[0, 0, 0]),
                            dict(number=2, color=[2, 1, 0], mono=[0, 0, 0])])
        for mono in (False, True):
            for number in (1, 2):
                with self.subTest(mono=mono, number=number):
                    display = dict(number=number, mono=mono)
                    trial = dict(ticket=origin['ticket'], preset_json=incoming, display=display)
                    reply = self.call(dict(args, trial=trial))
                    self.assertEqual(reply['impact'], expected)
                    self.assertEqual(reply['changed_pages'], [] if mono else [1, 2])
                    self.assertEqual(reply['changed'], sum(expected['rows'][number-1]['mono' if mono else 'color']))
                    self.assertEqual(reply['changed'], sum(r['count'] for r in reply['layers']))
                    if not mono and number == 2:
                        self.assertEqual({r['key'] for r in reply['layers']},
                                         {'EXISTING_GROUND', 'CENTER_GROUND', 'LEGEND'})

    def test_impact_classifies_frame_extras_and_original_legend_text(self):
        cases = [
            (self.request({'RD-01': dict(frame=dict(banner='A', border='corner'))}),
             'frame', dict(border='double'), [0, 0, 5]),
            (self.request({'RD-01': dict(legend=dict(heading='原说明'))}), 'legend',
             dict(heading='改说明', items=dict(ALIGNMENT=dict(label='路线'))), [0, 2, 0]),
            # This heading also changes layer from PANEL_TEXT to LEGEND_TEXT.
            (self.request(kind='mine'), 'legend', dict(heading='读图说明'), [0, 1, 0]),
            (self.request(page=1), 'frame', dict(reference='A-02'), [0, 0, 1]),
        ]
        for args, scope, data, expected in cases:
            with self.subTest(scope=scope, data=data):
                origin = self.call(args)
                number = args['page']+1
                trial = dict(ticket=origin['ticket'], preset_json=preset(scope, data),
                             display=dict(number=0, mono=False))
                reply = self.call(dict(args, trial=trial))
                self.assertEqual(reply['impact'], dict(
                    schema='mining-cad-impact/1', sheet=origin['review']['sheet'],
                    page_family=origin['review']['page_family'], scope=scope, origin=number,
                    total=len(origin['pages']), family_count=1, columns=['drawing', 'legend', 'frame'],
                    rows=[dict(number=number, color=expected, mono=expected)]))
                self.assertEqual(reply['changed'], sum(expected))

    def test_impact_omitted_when_protected_ground_is_unavailable(self):
        args = self.request(page=2)
        origin = self.call(args)
        data = dict(items=dict(PROFILE_GROUND=dict(label='改名')))
        trial = dict(ticket=origin['ticket'], preset_json=preset('legend', data),
                     display=dict(number=0, mono=False))
        reply = self.call(dict(args, trial=trial))
        self.assertFalse(reply['assessment']['applicable'])
        self.assertNotIn('impact', reply)

    def test_display_request_does_not_shift_the_target_or_authorize_another_family(self):
        args = self.batch(page=0)
        origin = self.call(args)
        source = dict(ticket=origin['ticket'], preset_json=preset('layers', dict(CENTER_GROUND=dict(symbol='cross'))))
        initial = self.call(dict(args, trial=dict(source, display=dict(mono=False, number=0))))
        other = self.call(dict(args, trial=dict(source, display=dict(mono=False, number=2))))
        self.assertEqual(initial['display']['eligible'], [1,2])
        self.assertEqual(other['display']['number'], 2)
        self.assertEqual(other['range']['number'], 1)
        self.assertEqual(other['page'], 0)
        self.assertEqual(other['changed'], 0)
        self.assertEqual(other['changed_pages'], [1])
        self.assertEqual(initial['impact'], other['impact'])
        self.assertEqual(other['impact']['rows'], [dict(number=1, color=[1, 0, 0], mono=[1, 0, 0]),
                                                   dict(number=2, color=[0, 0, 0], mono=[0, 0, 0])])
        self.assertEqual(other['baseline']['preview'], other['preview'])
        self.assertEqual(initial['ticket'], other['ticket'])
        self.assertEqual(initial['layers'][0]['points'][0],initial['layers'][0]['at'])
        self.assertEqual(self.call(replace_group(args, other))['ticket'], other['ticket'])
        ordinary = self.request()
        view = self.call(ordinary)
        for d in (True, [], None, {}, dict(number=1), dict(number=1, mono=0),
                  dict(number=True, mono=True), dict(number=-1, mono=True), dict(number=513, mono=False),
                  dict(number=2, mono=False), dict(number=0, mono=False, page=1)):
            with self.subTest(display=d), self.assertRaises(ValueError):
                self.call(dict(ordinary, trial=dict(ticket=view['ticket'], preset_json=preset('frame', dict(width=70)),
                                                    display=d)))

    def test_vector_fallback_keeps_the_trial_png_and_ticket(self):
        args = self.request()
        view = self.call(args)
        trial = dict(ticket=view['ticket'], preset_json=preset('frame', dict(banner='D-04')))
        with patch.object(plot, 'preview_vectors', side_effect=ValueError('No SVG')):
            result = self.call(dict(args, trial=trial))
        self.assertIsNone(result['vectors'])
        self.assertTrue(result['changed'])
        approved = self.call(replace_group(args, result))
        self.assertEqual(approved['ticket'], result['ticket'])
        self.assertEqual(approved['preview'], result['preview'])


if __name__ == '__main__':
    unittest.main()
