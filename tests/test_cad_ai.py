"""Offline CAD tool checks. All writes use temporary per-test preferences and empty projects."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').exists():
    ROOT /= 'src'
CAD = ROOT / 'skills/mining-cad/scripts'
MINE = ROOT / 'skills/3dmine-control/scripts'
sys.path[:0] = [str(CAD), str(MINE)]
import cad_ai as ai
import cad_appearance as ink
import cad_style_transfer as transfer
import cad_styles_store as store

QUERY, PREVIEW, SAVE = 'cad_standards', 'cad_style_preview', 'cad_style_save_as'
STYLE = dict(sheet='RD-02', scope='layers', name='道路甲', data_json='{"DESIGN_LINE":{"color":"#AAccFF"}}')
REFERENCE = {'DESIGN_LINE': {'width': 70, 'dash': 'solid'}, 'CENTER_LINE': {'dash': 'axis'}}
RUNTIME = [sys.executable, '-I', '-B', '-X', 'utf8']


def synthetic(sheet=None):
    if sheet is None:
        return dict(sheets=[dict(sheet='RD-02', label='道路横断面')])
    return dict(sheet=sheet, schema='mining-cad-standards/1', version='example', rules=[], width_unit='0.01 mm',
                layer_keys=['DESIGN_LINE', 'CENTER_LINE', 'ENDPOINT'], legend_keys=['DESIGN_LINE', 'SELECTED'],
                symbol_layers=['ENDPOINT'], symbol_legends=['SELECTED'], recommended_layers=REFERENCE)


def save_args(params, view):
    return dict(params, revision=view['revision'], preview_sha256=view['preview_sha256'], confirm=True)


def save(params):
    return ai.process(SAVE, save_args(params, ai.process(PREVIEW, params)), allow_save=True)


class Isolated(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.local = self.root / 'prefs'
        self.work, self.lessons = self.root / 'work', self.root / 'lessons'
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.local), APPDATA=str(self.root / 'app'),
                         HOME=str(self.root), USERPROFILE=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    def contents(self):
        return {p.relative_to(self.local): p.read_bytes() for p in self.local.rglob('*') if p.is_file()}

    def tearDown(self):
        self.assertFalse(self.work.exists() or self.lessons.exists())


class Tools(Isolated):
    def setUp(self):
        super().setUp()
        module = types.ModuleType('cad_standards')
        module.catalog = synthetic
        module.FAMILIES = ('RD-02', 'UG-02')
        mock = patch.dict(sys.modules, cad_standards=module)
        mock.start()
        self.addCleanup(mock.stop)

    def test_only_catalog(self):
        with patch.object(store, 'service', side_effect=AssertionError()) as access:
            self.assertEqual(ai.process(QUERY, {}), synthetic())
            self.assertEqual(ai.process(QUERY, {'sheet': 'RD-02'}), synthetic('RD-02'))
            for args in [{'sheet': None}, {'sheet': 'RD-02-0001'}, {'project': 'P'}, {'path': 'x'}]:
                with self.assertRaises(ai.RequestError):
                    ai.process(QUERY, args)
            access.assert_not_called()
        self.assertFalse(self.local.exists())

    def test_explicit_override_preserves_other_base_differences_and_single_import(self):
        save(dict(STYLE, name='原始', data_json='{"DESIGN_LINE":{"color":"#001122","width":9,"dash":"dot"}}'))
        initial = self.contents()
        params = dict(STYLE, base_name='原始', use_reference=True,
                      data_json='{"DESIGN_LINE":{"width":50},"CENTER_LINE":{"dash":"dash"}}')
        row = ai.process(PREVIEW, params)
        self.assertEqual(row['data']['DESIGN_LINE'], dict(color='#001122', width=50, dash='dot'))
        self.assertEqual(row['changes'], [dict(path='CENTER_LINE.dash', before=None, after='dash'),
                                         dict(path='DESIGN_LINE.width', before=9, after=50)])
        self.assertEqual(row['deviations'], [dict(path='CENTER_LINE.dash', reference='axis', actual='dash'),
                                            dict(path='DESIGN_LINE.dash', reference='solid', actual='dot'),
                                            dict(path='DESIGN_LINE.width', reference=70, actual=50)])
        self.assertEqual(row['comparison']['retained_base_deviations'], ['DESIGN_LINE.dash'])
        self.assertEqual(row['comparison']['filled_from_reference'], [])
        self.assertEqual(transfer.inspect('layers', row['import_json'])['data'], row['data'])
        self.assertEqual(row, ai.process(PREVIEW, params))
        self.assertFalse(row['name_conflict'])
        self.assertEqual(initial, self.contents())

    def test_reference_fills_only_missing_fields_and_can_be_restored(self):
        save(dict(STYLE, name='原始', data_json='{"DESIGN_LINE":{"width":35}}'))
        params = dict(STYLE, base_name='原始', use_reference=True)
        row = ai.process(PREVIEW, params)
        self.assertEqual(row['data']['DESIGN_LINE'], dict(color='#aaccff', width=35, dash='solid'))
        c = row['comparison']
        self.assertEqual(c['status'], 'complete')
        self.assertEqual(c['filled_from_reference'], ['CENTER_LINE.dash', 'DESIGN_LINE.dash'])
        self.assertEqual(c['retained_base_deviations'], ['DESIGN_LINE.width'])
        self.assertEqual(c['compared_paths'], ['CENTER_LINE.dash', 'DESIGN_LINE.dash', 'DESIGN_LINE.width'])
        self.assertEqual(c['compared_count'], c['reference_count'])
        self.assertEqual(c['deviation_count'], 1)
        self.assertEqual(row['deviations'], [dict(path='DESIGN_LINE.width', reference=70, actual=35)])
        self.assertEqual(row['changes'], [dict(path='CENTER_LINE.dash', before=None, after='axis'),
                                         dict(path='DESIGN_LINE.color', before=None, after='#aaccff'),
                                         dict(path='DESIGN_LINE.dash', before=None, after='solid')])
        # Omitting the base or explicitly overriding its field both restore the reference group.
        fresh = ai.process(PREVIEW, dict(STYLE, use_reference=True, data_json='{}'))
        explicit = ai.process(PREVIEW, dict(params, data_json='{"DESIGN_LINE":{"width":70}}'))
        for view in (fresh, explicit):
            self.assertEqual(view['data'], REFERENCE)
            self.assertEqual(view['deviations'], [])
            self.assertEqual(view['comparison']['status'], 'complete')
            self.assertEqual(view['comparison']['retained_base_deviations'], [])
        self.assertEqual(fresh['comparison']['filled_from_reference'], c['compared_paths'])
        self.assertEqual(explicit['comparison']['filled_from_reference'], c['filled_from_reference'])
        self.assertNotEqual(fresh['preview_sha256'], explicit['preview_sha256'])
        ai.process(SAVE, save_args(params, row), allow_save=True)
        items = store.service({'op': 'list'}, ink.validate)['items']
        self.assertEqual(items[0]['data'], {'DESIGN_LINE': {'width': 35}})
        self.assertEqual(items[1]['data'], row['data'])

    def test_partial_comparison_paths_in_both_directions(self):
        row = ai.process(PREVIEW, dict(STYLE, data_json='{"DESIGN_LINE":{"width":70},"ENDPOINT":{"width":9}}'))
        c = row['comparison']
        self.assertEqual(row['deviations'], [])
        self.assertEqual(c['status'], 'partial')
        self.assertEqual((c['style_count'], c['reference_count'], c['compared_count']), (2, 3, 1))
        self.assertEqual(c['compared_paths'], ['DESIGN_LINE.width'])
        self.assertEqual(c['missing_in_style'], ['CENTER_LINE.dash', 'DESIGN_LINE.dash'])
        self.assertEqual(c['missing_in_reference'], ['ENDPOINT.width'])
        self.assertEqual(c['filled_from_reference'], [])
        self.assertEqual(c['width_unit'], '0.01 mm')

    def test_no_comparison_is_distinct_from_zero_deviations(self):
        for params, reason in [(dict(STYLE, scope='frame', data_json='{"width":70}'), 'not_layers'),
                               (dict(STYLE, scope='legend', data_json='{"items":{"DESIGN_LINE":{"width":70}}}'),
                                'not_layers'), (STYLE, 'no_shared_fields')]:
            row = ai.process(PREVIEW, params)
            c = row['comparison']
            self.assertEqual(row['deviations'], [])
            self.assertEqual((c['status'], c['reason']), ('not_compared', reason))
            self.assertEqual((c['compared_count'], c['compared_paths']), (0, []))
            self.assertIn('签字', row['notice'])
        with patch.dict(REFERENCE, clear=True):
            args = dict(STYLE, use_reference=True, data_json='{"DESIGN_LINE":{"width":35}}')
            c = ai.process(PREVIEW, args)['comparison']
            self.assertEqual((c['status'], c['reason']), ('not_compared', 'no_reference'))
            self.assertEqual(c['missing_in_reference'], ['DESIGN_LINE.width'])
            self.assertEqual(c['filled_from_reference'], [])
            with self.assertRaises(ai.RequestError):
                ai.process(PREVIEW, dict(args, data_json='{}'))

    def test_only_named_scope_can_be_read(self):
        save(dict(STYLE, name='Private', data_json='{"DESIGN_LINE":{"color":"#fedabc"}}'))
        save(dict(STYLE, name='Private', scope='frame', data_json='{"accent":"#124578"}'))
        for params in [STYLE, dict(STYLE, name='private')]:
            result = ai.process(PREVIEW, params)
            self.assertEqual(result['name_conflict'], params['name'] == 'private')
            self.assertEqual(result['data']['DESIGN_LINE']['color'], '#aaccff')
            for secret in ['Private', '#fedabc', '#124578', str(self.local)]:
                self.assertNotIn(secret, str(result))
        with self.assertRaises(ai.RequestError):
            ai.process(PREVIEW, dict(STYLE, base_name='private'))
        row = ai.process(PREVIEW, dict(STYLE, base_name='Private', data_json='{}'))
        self.assertEqual(row['data']['DESIGN_LINE']['color'], '#fedabc')
        self.assertNotIn('#124578', str(row))
        saved = save(STYLE)
        self.assertNotIn('items', saved)
        self.assertNotIn('Private', str(saved))

    def test_supported_symbols_legend_and_frame(self):
        for scope, data in [('layers', {'ENDPOINT': {'symbol': 'square'}}),
                            ('legend', {'items': {'SELECTED': {'symbol': 'diamond', 'sync': True}}}),
                            ('frame', {'border': 'corner', 'color': '#abcdef'})]:
            args = dict(STYLE, scope=scope, data_json=json.dumps(data))
            self.assertEqual(ai.process(PREVIEW, args)['data'], data)
            self.assertTrue(save(args)['saved'])
        self.assertEqual(len(store.service({'op': 'list'}, ink.validate)['items']), 3)

    def test_only_native_legend_items_may_request_larger_type(self):
        allowed = dict(STYLE, scope='legend', data_json='{"items":{"DESIGN_LINE":{"size":110}}}')
        self.assertEqual(ai.process(PREVIEW, allowed)['data']['items']['DESIGN_LINE']['size'],110)
        for scope, payload in [('frame', dict(size=110)), ('legend', dict(size=105)),
                               ('layers', {'DESIGN_LINE': dict(size=110)})]:
            with self.subTest(scope=scope), self.assertRaisesRegex(ai.RequestError, '字号'):
                ai.process(PREVIEW, dict(STYLE, scope=scope, data_json=json.dumps(payload)))
        with self.assertRaisesRegex(ai.RequestError, '字号'):
            ai._targets('legend', json.loads(allowed['data_json']), synthetic('REPORT'))

    def test_reject_unknown_or_unsafe_before_writing(self):
        invalid = ['{}', 'null', '[]', '{"BAD":{}}', '{"BAD":{"width":35}}',
                   '{"DESIGN_LINE":{"symbol":"circle"}}', '{"DESIGN_LINE":{"width":35,"width":50}}',
                   '{"DESIGN_LINE":{"width":NaN}}', '{"DESIGN_LINE":{"width":true}}',
                   '{"DESIGN_LINE":{"width":71}}', '{"DESIGN_LINE":{"constructor":{}}}',
                   '{"DESIGN_LINE":{"extra":1}}', '{"DESIGN_LINE":{"dash":"n/a"}}', 'x' * (ai.LIMIT + 1)]
        others = [dict(name='../x'), dict(scope='sheets'), dict(use_reference=1), dict(scope='frame', use_reference=True),
                  dict(scope='legend', data_json='{"items":{"OTHER":{}}}'),
                  dict(scope='legend', data_json='{"items":{"DESIGN_LINE":{"symbol":"square"}}}'),
                  dict(scope='frame', data_json='{"banner":"<bad>"}'), dict(scope='frame', data_json='{"items":{}}'),
                  dict(sheet='OTHER'), dict(sheet=None, scope='frame', data_json='{"width":50}'),
                  dict(base_name='missing'), dict(replace=False), dict(workspace='P')]
        for bad in [dict(data_json=text) for text in invalid] + others:
            with self.subTest(fields=list(bad)), self.assertRaises(ai.RequestError):
                ai.process(PREVIEW, dict(STYLE, **bad))
        self.assertFalse(self.local.exists())

    def test_save_needs_unchanged_preview_and_explicit_confirmation(self):
        params = dict(STYLE, use_reference=True)
        args = save_args(params, ai.process(PREVIEW, params))
        with self.assertRaises(ai.RequestError):
            ai.process(SAVE, args)
        for mismatch in [dict(confirm=False), dict(confirm=1), dict(confirm='true'), dict(name='另一个'),
                         dict(sheet='UG-02'), dict(use_reference=False), dict(replace=True), dict(revision='f'*64),
                         dict(preview_sha256='a'*64), dict(data_json=STYLE['data_json'].lower())]:
            with self.assertRaises(ai.RequestError):
                ai.process(SAVE, dict(args, **mismatch), allow_save=True)
        for key in args:
            with self.assertRaises(ai.RequestError):
                ai.process(SAVE, {k: v for k, v in args.items() if k != key}, allow_save=True)
        with patch.dict(REFERENCE['DESIGN_LINE'], width=35):
            with self.assertRaises(ai.RequestError):
                ai.process(SAVE, args, allow_save=True)
        self.assertFalse(self.local.exists())
        saved = ai.process(SAVE, args, allow_save=True)
        self.assertNotEqual(saved['revision'], args['revision'])
        initial = self.contents()
        with self.assertRaises(ai.RequestError):
            ai.process(SAVE, args, allow_save=True)
        with self.assertRaises(ai.RequestError):
            save(dict(STYLE, data_json='{"CENTER_LINE":{"width":25}}'))
        self.assertEqual(self.contents(), initial)

    def test_recheck_legacy_base_against_this_sheet(self):
        # The general-purpose library may contain valid fields for a different sheet.
        for name, data in [('异图种', {'OTHER': {'width': 50}}),
                           ('点形', {'DESIGN_LINE': {'symbol': 'square'}})]:
            rev = store.service({'op': 'list'}, ink.validate)['revision']
            store.service(dict(op='save', revision=rev, name=name, data=data, scope='layers',
                               replace=False), ink.validate)
            initial = self.contents()
            with self.assertRaises(ai.RequestError):
                ai.process(PREVIEW, dict(STYLE, base_name=name))
            self.assertEqual(initial, self.contents())

    def test_race_after_verification_uses_store_revision_and_no_replace(self):
        args = save_args(STYLE, ai.process(PREVIEW, STYLE))
        real = store.service

        def race(request, *a, **kw):
            if request['op'] == 'save':
                self.assertIs(request['replace'], False)
                real(dict(request, data={'CENTER_LINE': {'width': 50}}), *a, **kw)
            return real(request, *a, **kw)

        with patch.object(store, 'service', race), self.assertRaisesRegex(ai.RequestError, '另一窗口'):
            ai.process(SAVE, args, allow_save=True)
        self.assertEqual(real({'op': 'list'}, ink.validate)['items'][0]['data'], {'CENTER_LINE': {'width': 50}})

    def test_corruption_and_errors_do_not_expose_paths_or_reset_library(self):
        save(STYLE)
        path = self.local / 'MiningCAD/CadStyles/library.json'
        path.write_bytes(b'private damaged record')
        before = self.contents()
        with self.assertRaisesRegex(ai.RequestError, '损坏'):
            ai.process(PREVIEW, STYLE)
        for error in (OSError(str(path)), ValueError(str(path))):
            with patch.object(store, 'service', side_effect=error), self.assertRaises(ai.RequestError) as ctx:
                ai.process(PREVIEW, STYLE)
            self.assertNotIn(str(path), str(ctx.exception))
        self.assertEqual(before, self.contents())


class Integration(Isolated):
    def command(self, entry, *args, raw):
        result = subprocess.run([*RUNTIME, str(entry), *args], cwd=self.root, input=raw,
                                capture_output=True, timeout=35,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertFalse(result.stderr, result.stderr.decode('utf8', errors='replace'))
        return result

    def cli(self, name, params, *, fail=False):
        raw = json.dumps(dict(tool=name, arguments=params)).encode()
        result = self.command(CAD / 'cad_ai.py', raw=raw)
        self.assertEqual(result.returncode, int(fail), result.stdout)
        return json.loads(result.stdout)

    def mcp(self, script, calls):
        # One real stdio session per batch. Nothing in the request selects a project.
        messages = [dict(id=1, method='initialize',
                         params=dict(protocolVersion='2025-11-25', capabilities={},
                                     clientInfo=dict(name='offline-cad', version='1'))),
                    dict(method='notifications/initialized'), dict(id=2, method='tools/list')]
        for i, (name, args) in enumerate(calls, 3):
            messages.append(dict(id=i, method='tools/call', params=dict(name=name, arguments=args)))
        raw = b''.join(json.dumps(dict(m, jsonrpc='2.0')).encode() + b'\n' for m in messages)
        result = self.command(script, '--workspace', str(self.work), '--practice-root', str(self.lessons), raw=raw)
        self.assertEqual(result.returncode, 0)
        responses = [json.loads(line)['result'] for line in result.stdout.splitlines()]
        self.assertEqual(len(responses), len(calls) + 2)
        tools = {t['name']: t for t in responses[1]['tools']}
        for name in (QUERY, 'cad_style_assess', PREVIEW, SAVE):
            self.assertIs(tools[name]['annotations']['readOnlyHint'], name != SAVE)
            self.assertIs(tools[name]['inputSchema']['additionalProperties'], False)
        self.assertEqual(tools[SAVE]['inputSchema']['properties']['confirm']['enum'], [True])
        for name in (PREVIEW, SAVE):
            field = tools[name]['inputSchema']['properties']['use_reference']
            self.assertIn('只补缺项', field['description'])
            self.assertIs(field['default'], False)
        return responses[2:]

    def test_real_catalog_and_allowed_symbols(self):
        import cad_standards as standards
        self.assertEqual(ai.process(QUERY, {}), standards.catalog())
        self.assertEqual(len(standards.FAMILIES), 10)
        for sheet in standards.FAMILIES:
            rules = ai.process(QUERY, dict(sheet=sheet))
            self.assertEqual(rules, standards.catalog(sheet))
            for key in rules['layer_keys']:
                args = dict(STYLE, sheet=sheet, data_json=json.dumps({key: {'symbol': 'diamond'}}))
                if key in rules['symbol_layers']:
                    self.assertIn(key, ai.process(PREVIEW, args)['data'])
                else:
                    with self.assertRaises(ai.RequestError):
                        ai.process(PREVIEW, args)
            for key in rules['legend_keys']:
                args = dict(STYLE, sheet=sheet, scope='legend',
                            data_json=json.dumps({'items': {key: {'symbol': 'square'}}}))
                if key in rules['symbol_legends']:
                    self.assertIn(key, ai.process(PREVIEW, args)['data']['items'])
                else:
                    with self.assertRaises(ai.RequestError):
                        ai.process(PREVIEW, args)
            if rules['recommended_layers']:
                args = dict(STYLE, sheet=sheet, data_json='{}', use_reference=True)
                self.assertEqual(ai.process(PREVIEW, args)['data'], rules['recommended_layers'])
        self.assertFalse(self.local.exists())

    def test_cli_query_preview_and_reject_write_or_path(self):
        self.assertEqual(self.cli(QUERY, {}), ai.process(QUERY, {}))
        row = self.cli(PREVIEW, STYLE)
        self.assertEqual(row, ai.process(PREVIEW, STYLE))
        self.assertFalse(self.cli(SAVE, save_args(STYLE, row), fail=True)['ok'])
        self.assertFalse(self.cli(QUERY, {'path': 'unexpected.json'}, fail=True)['ok'])
        self.assertNotEqual(self.command(CAD / 'cad_ai.py', 'unexpected.json', raw=b'{}').returncode, 0)
        self.assertFalse(self.local.exists())

    def test_exchange_assessment_cli_and_both_real_services(self):
        import cad_standards
        from test_cad_pick import cad, road
        original = cad.cross_sheet(road(), '隐藏路线名称', 'a'*64, 1, series=True)
        config = {'legend': {'items': {'GAP_LINE': {'sync': True, 'color': '#bb0000'}}}}
        reviewed = cad_standards.review(ink.apply(original, config), mono=True, original=original, config=config)
        reviewed['page'] = dict(number=2, total=3, family_count=3, scope='family')
        doc = dict(schema=transfer.SCHEMA, scope='layers', name='临时建议', data={'ENDPOINT': {'color': '#113355'}})
        def wire(data):
            return json.dumps(data, ensure_ascii=False, separators=(',', ':'))
        tool = 'cad_style_assess'
        args = dict(check_json=wire(reviewed), preset_json=wire(doc))
        expected = ai.process(tool, args)
        self.assertTrue(expected['applicable'])
        self.assertIn('partial', expected['changes'][0]['flags'])
        self.assertIn('monochrome', expected['changes'][0]['flags'])
        self.assertNotIn('隐藏路线名称', wire(expected))
        self.assertNotIn('临时建议', wire(expected))
        self.assertEqual(self.cli(tool, dict(args, check_json=json.dumps(reviewed, indent=2))), expected)
        self.assertFalse(self.cli(tool, dict(args, path='example'), fail=True)['ok'])
        for script in (MINE / 'mine_mcp.py', CAD / 'suite_mcp.py'):
            reply, invalid, extra = self.mcp(script, [(tool, args), (tool, dict(args, check_json='{}')),
                                                     (tool, dict(args, confirm=True))])
            self.assertFalse(reply['isError'], str(reply)[:600])
            self.assertEqual(reply['structuredContent'], expected)
            self.assertTrue(invalid['isError'] and extra['isError'])
            self.assertNotIn('临时建议', str(invalid))
        self.assertFalse(self.local.exists())

    def test_both_stdio_endpoints_cli_ticket_private_library_and_replay(self):
        save(dict(STYLE, name='基础组', data_json='{"DESIGN_LINE":{"width":35}}'))
        for number, script in enumerate((MINE / 'mine_mcp.py', CAD / 'suite_mcp.py')):
            with self.subTest(script=script.name):
                params = dict(STYLE, name='道路甲' + str(number), base_name='基础组', use_reference=True)
                ticket = self.cli(PREVIEW, params)
                self.assertEqual(ticket['comparison']['retained_base_deviations'], ['DESIGN_LINE.width'])
                self.assertIn('DESIGN_LINE.dash', ticket['comparison']['filled_from_reference'])
                self.assertEqual(ticket['data']['DESIGN_LINE']['width'], 35)
                args = save_args(params, ticket)
                results = self.mcp(script, [(QUERY, {}), (QUERY, dict(sheet='RD-02')), (PREVIEW, params),
                                            (SAVE, dict(args, confirm=False)), (SAVE, dict(args, replace=True)),
                                            (SAVE, args), (SAVE, args), (PREVIEW, params)])
                self.assertEqual([x['isError'] for x in results], [False, False, False, True, True, False, True, False])
                self.assertEqual(results[0]['structuredContent'], ai.process(QUERY, {}))
                self.assertEqual(results[1]['structuredContent'], ai.process(QUERY, dict(sheet='RD-02')))
                self.assertEqual(results[2]['structuredContent'], ticket)
                self.assertTrue(results[5]['structuredContent']['saved'])
                self.assertTrue(results[-1]['structuredContent']['name_conflict'])
                self.assertNotIn(str(self.root), str(results))
                if number:
                    self.assertNotIn('道路甲0', str(results))
                items = store.service({'op': 'list'}, ink.validate)['items']
                self.assertEqual(len(items), number + 2)
                self.assertEqual(items[0]['data'], {'DESIGN_LINE': {'width': 35}})
                self.assertEqual(items[-1]['data'], ticket['data'])


if __name__ == '__main__':
    unittest.main()
