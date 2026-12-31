"""Offline appearance regressions on synthetic A3 sheets and a private preferences directory."""
import base64
from copy import deepcopy
import hashlib
from importlib.util import find_spec
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_sheets import _Fixture, cad, desk_api, plot
import test_cad_pit_section as pit_section
import test_cad_report as report
import test_cad_vent as vent
import cad_appearance as ink
import cad_keys as keys
import cad_longitudinal


RED = '#cc2244'
BLUE = '#1144bb'
GREEN = '#128935'


def ops(sheet, layer):
    return [o for o in sheet['ops'] if o['layer'] == layer]


def texts(sheet):
    return [o['value'] for o in sheet['ops'] if o['type'] == 'text']


def legend(sheet, key):
    return next(e for e in keys.entries(sheet) if e['key'] == key)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Appearance(_Fixture):
    def require_fonts(self):
        try:
            plot._fonts()
        except ValueError as exc:
            self.skipTest(str(exc))

    def preview(self, args):
        self.require_fonts()
        result = self.call(dict(args, vectors=True))
        self.assertTrue(base64.b64decode(result['preview'], validate=True).startswith(b'\x89PNG\r\n\x1a\n'))
        self.assertEqual(result['vectors']['format'], 'cad-preview/1')
        ElementTree.fromstring(result['vectors']['svg'])
        return result

    def publish_args(self, args, result, book=False):
        return dict(args, task='publish', ticket=result['ticket'], book=book, dwg=False)

    def publish(self, args, result, codes):
        output = self.call(self.publish_args(args, result, book=len(codes) > 1))
        folder = Path(output['folder'])
        self.assertEqual(folder.parent, self.out)
        manifest = json.loads(Path(output['manifest']).read_bytes())
        self.assertEqual(manifest['source'], args['source'])
        self.assertEqual([p['code'] for p in manifest['sheets']], codes)
        self.assertFalse(manifest['production_approval'])
        self.assertEqual(manifest['files'], {p.name: sha(p.read_bytes()) for p in folder.iterdir()
                                             if p != Path(output['manifest'])})
        for page in manifest['sheets']:
            self.assertEqual(plot.compare((folder / page['drawing']).read_bytes()), page['dxf'])
        self.assertTrue(Path(output['pdf']).read_bytes().startswith(b'%PDF-'))
        self.convert.assert_not_called()
        return folder, manifest

    def assert_geometry(self, before, after):
        self.assertEqual({k: v for k, v in before.items() if k != 'ops'},
                         {k: v for k, v in after.items() if k != 'ops'})
        def geometry(s):
            return [{k: op[k] for k in ('layer', 'type', 'x', 'y', 'xy', 'closed', 'value') if k in op}
                    for op in s['ops'] if op['layer'] not in ink.LOCKED]
        self.assertEqual(geometry(before), geometry(after))

    def test_catalog_source_and_noop_styles_are_backward_compatible(self):
        args = self.args()
        plain = self.preview(args)
        self.assertNotIn('appearance', plain)
        empty = self.preview(dict(args, styles={'UG-02': {'legend': {'items': {}}}}))
        self.assertEqual(plain['ticket'], empty['ticket'])
        self.assertNotIn('pick', plain['vectors'])
        self.assertEqual(empty['vectors']['pick']['format'], 'cad-pick/1')
        self.assertEqual(plain['vectors'], {k: v for k, v in empty['vectors'].items() if k != 'pick'})
        catalog = empty['appearance']
        self.assertEqual(catalog['family'], 'UG-02')
        self.assertTrue(catalog['framed'])
        self.assertFalse(ink.LOCKED.intersection(row['key'] for row in catalog['layers']))
        styled = self.preview(dict(args, styles={'UG-02': {'layers': {'FOCUS_AXIS': {'color': RED}}}}))
        self.assertEqual(styled['appearance'], catalog)
        self.assertNotEqual(styled['ticket'], plain['ticket'])
        self.assertEqual(styled['vectors']['measure'], plain['vectors']['measure'])
        self.assertIn(RED, styled['vectors']['svg'])

    def test_frame_alone_preserves_captions_geometry_and_warning(self):
        original = cad._load(self.host, self.args())[0][0]
        saved = deepcopy(original)
        for border, extra in [('single', 0), ('double', 0), ('corner', 4)]:
            with self.subTest(border=border):
                frame = dict(color=RED, width=70, dash='dot', border=border, banner='Frame A',
                             reference='DOC-01', textColor=GREEN, accent=BLUE, panel='#ffffef')
                s = ink.apply(original, {'frame': frame})
                self.assert_geometry(saved, s)
                self.assertEqual(original, saved)
                self.assertEqual(ops(s, 'LEGEND'), ops(saved, 'LEGEND'))
                self.assertEqual(ops(s, 'LEGEND_TEXT'), ops(saved, 'LEGEND_TEXT'))
                self.assertEqual(len(ops(s, 'FRAME')), len(ops(saved, 'FRAME')) + extra)
                self.assertEqual(s['ops'][0]['color'], RED if border == 'double' else None)
                for o in ops(s, 'FRAME')[1:]:
                    self.assertEqual((o['color'], o['width'], o['dash']), (RED, .7, [.5, 1.2]))
                for value in ('Frame A', 'DOC-01', '教学复核', 'UG-02'):
                    self.assertIn(value, texts(s))
                for o in ops(saved, 'TITLE'):
                    if o.get('value') == '教学复核' or o.get('y', 0) > 280:
                        self.assertIn(o, ops(s, 'TITLE'))
                self.assertTrue(any(o.get('fill') == '#ffffef' for o in ops(s, 'PANEL')))
                self.assertTrue(any(o.get('color') == BLUE for o in ops(s, 'TITLE')))

    def test_reference_only_replaces_paper_size_cell_even_if_project_name_matches(self):
        name = self.mine['session'] = '420 x 297 mm'
        original = cad.mine_sheet(self.mine, 1, True)
        result = ink.apply(original, dict(frame=dict(reference='X100')))
        self.assertEqual(texts(result).count('X100'), 1)
        self.assertEqual(texts(result).count(name), 2)
        self.assertEqual([(o['x'], o['y']) for o in ops(result, 'TITLE') if o.get('value') == 'X100'],
                         [(365, 271.7)])

    def test_legend_and_layer_precedence_without_colour_matching(self):
        s = cad._load(self.host, self.args())[0][0]
        mark = legend(s, 'FOCUS_AXIS')
        i = mark['mark'][0]
        other = legend(s, 'LEVEL_AXIS')['mark'][0]
        s['ops'][other]['color'] = s['ops'][i]['color']
        saved = deepcopy(s)
        layers = {'FOCUS_AXIS': dict(color=BLUE, width=50, dash='axis')}
        inherited = ink.apply(s, {'layers': layers})
        self.assertEqual(inherited['ops'][i]['color'], BLUE)
        self.assertEqual(inherited['ops'][i]['dash'], [6., 1.5, 1., 1.5])
        for sync in (False, True):
            rule = dict(color=RED, label='Focus X', sync=sync, textColor=GREEN, point=140)
            spec = dict(heading='Mine key', sample='short', items={'FOCUS_AXIS': rule})
            result = ink.apply(s, dict(layers=layers, legend=spec))
            self.assertEqual(result['ops'][i]['color'], RED)
            self.assertEqual(result['ops'][i]['width'], .5)
            self.assertEqual(result['ops'][i]['xy'][-1][0], 330.)
            self.assertEqual(result['ops'][mark['text']]['value'], 'Focus X')
            self.assertEqual(result['ops'][mark['text']]['color'], GREEN)
            self.assertIn('Mine key', texts(result))
            self.assertEqual(result['ops'][other]['color'], saved['ops'][other]['color'])
            self.assertEqual(ops(result, 'FRAME'), ops(saved, 'FRAME'))
            self.assertEqual(ops(result, 'LEVEL_AXIS'), ops(saved, 'LEVEL_AXIS'))
            for key in ('FOCUS_AXIS', 'FOCUS_BOUNDARY', 'FOCUS_NODE'):
                rows = ops(result, key)
                self.assertTrue(rows)
                if sync or key == 'FOCUS_AXIS':
                    self.assertTrue(all(o['color'] == (RED if sync else BLUE) for o in rows))
                else:
                    self.assertEqual(rows, ops(saved, key))
            self.assert_geometry(saved, result)
            self.assertEqual(s, saved)

    def test_combined_pit_key_and_absent_layers_never_recolour_nearby_objects(self):
        s = cad.pit_sheet(self.pit, self.project, 'a'*64)
        for key in ('INDUSTRY_AND_MINERAL', 'ROAD_EDGE'):
            entry = legend(s, key)
            self.assertEqual(entry['layer'], '')
            result = ink.apply(s, dict(legend=dict(items={key: dict(color=RED, sync=True)})))
            changed = [i for i, o in enumerate(result['ops']) if o != s['ops'][i]]
            self.assertEqual(changed, entry['mark'])

    def test_pit_section_heading_and_legend_sync_use_the_section_template(self):
        s = pit_section.build(pit_section.surface())
        self.assertEqual(s['code'], 'OP-02')
        entry = legend(s, 'PIT_SEC_SLOPE')
        spec = dict(heading='Section X', items={'PIT_SEC_SLOPE': dict(color=RED, sync=True)})
        result = ink.apply(s, dict(legend=spec))
        self.assert_geometry(s, result)
        self.assertTrue(ops(result, 'PIT_SEC_SLOPE'))
        self.assertTrue(all(o['color'] == RED for o in ops(result, 'PIT_SEC_SLOPE')))
        self.assertEqual(result['ops'][entry['mark'][0]]['color'], RED)
        self.assertIn('Section X', texts(result))
        self.assertNotIn('剖面交线', texts(result))

    def test_book_and_single_sheet_apply_only_their_own_families(self):
        profiles = {'UG-02': dict(frame=dict(banner='Local X')),
                    'UG-01': dict(frame=dict(banner='Global Y')),
                    'RD-01': dict(frame=dict(banner='Other Z'))}
        args = self.args(styles=profiles)
        sheets, _, _ = cad._load(self.host, args)
        for s, expected in zip(sheets, [{'Local X'}, {'Global Y'}, set()], strict=True):
            self.assertEqual(set(texts(s)) & {'Local X', 'Global Y', 'Other Z'}, expected)
        result = self.preview(args)
        _, single = self.publish(args, result, ['UG-02'])
        self.assertEqual(single['styled_families'], ['UG-02'])
        folder, book = self.publish(args, result, ['UG-02', 'UG-01', 'UG-03'])
        self.assertEqual(book['styled_families'], ['UG-01', 'UG-02'])
        for p, title in zip(book['sheets'], [b'Local X', b'Global Y', None], strict=True):
            raw = (folder / p['drawing']).read_bytes()
            for caption in (b'Local X', b'Global Y', b'Other Z'):
                self.assertEqual(caption in raw, caption == title)
        self.assertNotEqual(single['appearance_sha256'], book['appearance_sha256'])

    def test_serial_cross_sections_keep_real_indices_and_only_mark_the_open_endpoint(self):
        self.road['sections'][0][8:10] = [.4, .0]
        self.road['sections'][2][8:10] = [.0, .04]
        self.road['gaps'] = [[0, 'left', .4], [100, 'right', .04]]
        ref = dict(self.refs['road'], batch=0)
        del ref['index']
        profiles = {'RD-02': dict(legend=dict(items={'GAP_LINE': dict(color=RED, sync=True)})),
                    'RD-01': dict(frame=dict(banner='Plan only'))}
        args = self.args('road', source=ref, styles=profiles)
        originals = cad._load(self.host, dict(args, styles={}))[0]
        sheets = cad._load(self.host, args)[0]
        for original, s, endpoint in zip(originals, sheets, [0, 1], strict=True):
            self.assert_geometry(original, s)
            self.assertNotIn('Plan only', texts(s))
            self.assertEqual(ops(s, 'ENDPOINT')[endpoint]['color'], RED)
            self.assertEqual(ops(s, 'ENDPOINT')[1-endpoint], ops(original, 'ENDPOINT')[1-endpoint])
            self.assertEqual(ops(s, 'GAP_POINT')[0]['color'], RED)
        view = self.preview(args)
        self.assertEqual(view['appearance']['family'], 'RD-02')
        _, book = self.publish(args, view, ['RD-02-0001', 'RD-02-0003'])
        self.assertEqual(book['styled_families'], ['RD-02'])
        self.assertEqual([p['cross']['index'] for p in book['sheets']], [0, 2])
        with patch.object(cad, 'BATCH_SIZE', 1):
            first = self.preview(args)
            other = dict(args, source=dict(ref, batch=1))
            self.assertEqual(self.preview(other)['road_position']['index'], 2)
            with self.assertRaises(ValueError):
                self.call(self.publish_args(other, first))

    def test_profile_ground_and_design_marks_are_distinct_from_the_current_station_line(self):
        self.road['sections'][1][6:] = [[[0, 302], [-4, 301.9]], [[0, 302], [4, 300.9]], 1, 0]
        rules = {key: dict(sync=True, color=colour, fill=colour) for key, colour in
                 [('PROFILE_TRACE', RED), ('PROFILE_GROUND', BLUE), ('PROFILE_SELECTED', GREEN)]}
        rules['PROFILE_GROUND']['label'] = '实测地面高程'
        for known in (True, False):
            original = cad_longitudinal.longitudinal_sheet(self.road, {'stations': 3, 'ground': known},
                                                           '路线', 'a'*64, 1)
            result = ink.apply(original, dict(legend=dict(items=rules)))
            self.assert_geometry(original, result)
            marks = ops(result, 'PROFILE_SELECTED')
            self.assertEqual(marks[0]['color'], GREEN)
            self.assertEqual(marks[1], ops(original, 'PROFILE_SELECTED')[1])
            self.assertEqual([o['color'] for o in marks if o['type'] == 'circle'],
                             [BLUE, RED] if known else [RED])
            self.assertEqual(marks[-1]['fill'], RED)
            key = next(r for r in ink.describe(original)['legend'] if r['key'] == 'PROFILE_GROUND')
            self.assertEqual(key['fixed'], not known)
            if known:
                self.assertIn('实测地面高程', texts(result))
            else:
                self.assertNotIn('实测地面高程', texts(result))
                self.assertIn('原地面缺测，未绘线', texts(result))
                self.assertFalse(ops(result, 'PROFILE_GROUND'))

    def vent_args(self):
        self.mine['model'] = vent.example()['model']
        door = dict(color=RED, sync=True, dash='axis', width=70, label='Door X')
        spec = dict(frame=dict(banner='Vent A', border='corner'),
                    legend=dict(heading='Vent key', items={'VENT_DOOR': door}))
        return self.args(source=dict(self.refs['mine'], vent=True), styles={'UG-04': spec})

    def test_ventilation_sync_changes_one_symbol_and_its_anchor_only(self):
        args = self.vent_args()
        segments = deepcopy(self.mine['model']['segments'])
        original = cad._load(self.host, dict(args, styles={}))[0][0]
        # The host adds a viewport warning even on an unstyled load of these synthetic axes.
        saved = deepcopy(self.mine)
        s = cad._load(self.host, args)[0][0]
        self.assertEqual(s['code'], 'UG-04')
        self.assertEqual(saved, self.mine)
        self.assertEqual(segments, self.mine['model']['segments'])
        self.assert_geometry(original, s)
        marks = legend(original, 'VENT_DOOR')['mark']
        self.assertGreater(len(marks), 1)
        self.assertTrue(all(s['ops'][i]['color'] == RED for i in marks))
        self.assertTrue(all(o['color'] == RED for o in ops(s, 'VENT_DOOR')))
        anchors = ops(s, 'VENT_ANCHOR')
        self.assertEqual(len(anchors), 4)
        self.assertEqual(anchors[:-1], ops(original, 'VENT_ANCHOR')[:-1])
        self.assertEqual(anchors[-1]['color'], RED)
        for key in ('VENT_REGULATOR', 'VENT_STOPPING', 'VENT_CURTAIN', 'VENT_FORWARD', 'VENT_REVERSE'):
            self.assertTrue(ops(s, key))
            self.assertEqual(ops(original, key), ops(s, key))
        self.assertIn('Vent key', texts(s))

    def test_ventilation_colour_survives_svg_dxf_and_pdf_and_respects_mono(self):
        args = self.vent_args()
        view = self.preview(args)
        self.assertEqual([p['code'] for p in view['pages']], ['UG-04'])
        svg = view['vectors']['svg']
        for token in (RED, 'Door X', 'Vent A', 'stroke-width="0.7"'):
            self.assertIn(token, svg)
        folder, manifest = self.publish(args, view, ['UG-04'])
        page = manifest['sheets'][0]
        self.assertEqual(manifest['styled_families'], ['UG-04'])
        self.assertEqual(page['vent'], json.loads(json.dumps(cad._load(self.host, args)[0][0]['vent'])))
        raw = (folder / page['drawing']).read_bytes()
        self.assertIn(b'Door X', raw)
        layer = raw.replace(b'\r', b'').split(b'\nVENT_DOOR\n', 1)[1].split(b'\n  0\n', 1)[0]
        self.assertIn(b'420\n13378116\n', layer)
        self.assertIn(b'MIN-AXIS', layer)
        self.assertIn(b'370\n70\n', layer)
        if find_spec('pypdf'):
            from pypdf import PdfReader
            pdf = PdfReader(folder / manifest['pdf'])
            self.assertEqual(len(pdf.pages), 1)
            p = pdf.pages[0]
            self.assertIn('Door X', p.extract_text())
            self.assertIn('Vent A', p.extract_text())
            colors = [tuple(round(float(c)*255) for c in values)
                      for values, op in p.get_contents().operations if op == b'RG']
            self.assertIn((204, 34, 68), colors)
        mono = self.preview(dict(args, mono=True))
        self.assertNotEqual(view['ticket'], mono['ticket'])
        self.assertNotIn(RED, mono['vectors']['svg'])
        self.assertIn('Door X', mono['vectors']['svg'])

    def test_ticket_cannot_swap_styles_pages_or_the_ventilation_source(self):
        args = self.vent_args()
        p = self.publish_args(args, self.preview(args))
        for edit in (dict(styles={}), dict(mono=True), dict(page=1), dict(book=True),
                     dict(source=self.refs['mine']), dict(source=dict(args['source'], airway=2)),
                     dict(styles={'UG-04': dict(frame=dict(banner='Another'))})):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.call(dict(p, **edit))
        ordinary = self.args(styles={'UG-01': {'layers': {'LEVEL_AXIS': dict(color=BLUE)}}})
        p = self.publish_args(ordinary, self.preview(ordinary), True)
        with self.assertRaises(ValueError):
            self.call(dict(p, styles={'UG-01': {'layers': {'LEVEL_AXIS': dict(color=RED)}}}))
        self.assertFalse(self.out.exists())

    def test_unprintable_custom_letters_are_rejected_before_preview_or_new_library_writes(self):
        self.require_fonts()
        old = {'banner': '⌀36'}
        self.assertEqual(ink.validate('frame', old), old)
        for scope, record, field in [('frame', old, '图签附注'), ('frame', {'reference': '☑'}, '图签编号'),
                                     ('legend', {'heading': '☑ 初核'}, '图例标题'),
                                     ('legend', {'items': {'FOCUS_AXIS': {'label': '⌀36'}}}, '图例条目')]:
            with self.subTest(scope=scope, field=field), self.assertRaisesRegex(ValueError, field+'.*PDF'):
                self.call(self.args(styles={'UG-02': {scope: record}}))
        lib = self.call(dict(kind='cad_style_library', op='list'))
        with self.assertRaisesRegex(ValueError, '直径可用 Φ'):
            self.call(dict(kind='cad_style_library', op='save', scope='frame', data=old,
                           name='检查', revision=lib['revision']))
        self.assertEqual(lib, self.call(dict(kind='cad_style_library', op='list')))
        self.assertFalse(self.out.exists())
        self.preview(self.args(styles={'UG-02': {'frame': {'banner': 'Φ36 初核'}}}))

    def test_invalid_requests_fail_before_publication(self):
        for value in (0, 1, False, None, 'true', True):
            with self.subTest(vent=value), self.assertRaises(ValueError):
                self.call(self.args(source=dict(self.refs['mine'], vent=value)))
        invalid = [None, [], {'UG-00': {}}, {'UG-01': {'unknown': {}}},
                   {'RD-02-0001': {}}, {'UG-02': {'frame': {'border': 'off'}}}]
        for key, value in [('width', True), ('width', 51), ('width', 50.), ('dash', 'none'),
                           ('color', '#xyz'), ('textColor', '#12345600'), ('size', 999), ('weight', None),
                           ('banner', '  '), ('banner', 'A%%u'), ('banner', 'A\nB'),
                           ('banner', '<path>'), ('reference', 'a'*15)]:
            invalid.append({'UG-02': {'frame': {key: value}}})
        for key in (*ink.LOCKED, 'external/path', 'lowercase'):
            invalid.append({'UG-02': {'layers': {key: {'color': RED}}}})
        invalid += [{'UG-02': {'legend': {'items': {'FOCUS_AXIS': {'sync': 1}}}}},
                    {'UG-02': {'legend': {'items': {f'K{i}': {} for i in range(65)}}}},
                    {'UG-02': {'layers': {f'L{i}': {} for i in range(193)}}}]
        for styles in invalid:
            with self.subTest(styles=styles), self.assertRaises(ValueError):
                self.call(self.args(styles=styles))
        self.assertFalse(self.out.exists())

    def test_library_shared_across_desks_and_separate_from_workspace_and_other_user(self):
        other = self.root / 'other'
        other.mkdir()
        desktop = desk_api.Desk(other, desktop=True)
        self.addCleanup(desktop.close)

        def request(desk, op='list', **data):
            return desk.request('export', dict(kind='cad_style_library', op=op, **data))

        initial = request(self.host)
        self.assertEqual(initial['items'], [])
        frame = dict(scope='frame', name='Frame 1', data=dict(border='corner', color='#CC2244'))
        saved = request(desktop, 'save', revision=initial['revision'], **frame)
        self.assertEqual(request(self.host), saved)
        self.assertEqual(saved['items'][0]['data']['color'], RED)
        with self.assertRaises(ValueError):
            request(self.host, 'save', revision=initial['revision'], **frame)
        second = request(self.host, 'save', revision=saved['revision'], scope='legend',
                         name='Frame 1', data=dict(heading='Key'))
        self.assertEqual(request(desktop), second)
        self.assertEqual(len(second['items']), 2)
        for changes in (dict(name='../other'), dict(data={'width': 52}),
                        dict(scope='layers', data={'TITLE': dict(color=RED)})):
            with self.assertRaises(ValueError):
                request(desktop, 'save', revision=second['revision'], **dict(frame, **changes))
        self.assertEqual(request(self.host), second)
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self.root / 'another-user')}):
            self.assertEqual(request(desktop), initial)
        self.assertEqual(request(self.host), second)
        final = request(self.host, 'remove', revision=second['revision'], scope='frame', name='frame 1')
        self.assertEqual(request(desktop), final)
        self.assertEqual([row['scope'] for row in final['items']], ['legend'])
        for directory in (other, self.work):
            self.assertFalse(list(directory.rglob('library.json')))

    def test_sealed_report_styles_preserve_original_svg_title_and_digest_checks(self):
        # Model and pages come from the actual generator. Stub only project discovery.
        model = report.open_model()
        examples = [('plan', 'P01', {}), ('section', 'A–A′', dict(section=True)),
                    ('planes/B01', 'B01', dict(plane=model.units[0])),
                    ('detail/00-block-section', 'M00', dict(section=True, detail=True)),
                    ('detail/01-block-plane', 'M01', dict(plane=15, detail=True))]
        folder = self.work / self.project
        prefix = Path(cad.L.GEO).parent
        records = {}
        for name, code, opts in examples:
            path = folder / prefix / (name + '.svg')
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = report.geo.plot(model, code=code, **opts).encode('utf8')
            path.write_bytes(raw)
            records[path.relative_to(folder).as_posix()] = dict(bytes=len(raw), sha256=sha(raw))
        baseline = json.dumps(dict(files=records)).encode('utf8')
        (folder / cad.L.project_check.BASELINE).write_bytes(baseline)
        pin = sha(baseline)
        record = dict(ok=True, baseline_sha256=pin, status='study')
        self.enterContext(patch.object(cad.L, '_source', return_value=(folder, record)))
        source = dict(type='report', name=self.project, pin=pin)
        style = dict(frame=dict(banner='New banner', reference='Ref B', color=RED),
                     legend=dict(heading='Report key', items={'BOUNDARY': dict(sync=True, color=BLUE, label='图例')}))
        args = self.args(source=source, styles={'PLAN': style})
        originals = cad._load(self.host, dict(args, styles={}))[0]
        sheets = cad._load(self.host, args)[0]
        self.assertEqual(sheets[1:], originals[1:])
        s = sheets[0]
        self.assert_geometry(originals[0], s)
        self.assertEqual(ops(originals[0], 'TITLE'), ops(s, 'TITLE'))
        self.assertNotIn('New banner', texts(s))
        self.assertTrue(ops(s, 'BOUNDARY'))
        self.assertTrue(all(o['color'] == BLUE for o in ops(s, 'BOUNDARY')))
        view = self.preview(args)
        self.assertEqual(view['appearance']['family'], 'PLAN')
        self.assertFalse(view['appearance']['framed'])
        _, manifest = self.publish(args, view, ['P01'])
        self.assertEqual(manifest['styled_families'], ['PLAN'])
        for name, saved in records.items():
            self.assertEqual(sha((folder / name).read_bytes()), saved['sha256'])
        plan = folder / prefix / 'plan.svg'
        plan.write_bytes(plan.read_bytes() + b' ')
        with self.assertRaises(ValueError):
            self.call(self.publish_args(args, view))
        self.assertEqual(texts(s).count('Report key'), 1)
        self.assertEqual(s['ops'][legend(originals[0], 'BOUNDARY')['text']]['value'], '图例')


if __name__ == '__main__':
    unittest.main()
