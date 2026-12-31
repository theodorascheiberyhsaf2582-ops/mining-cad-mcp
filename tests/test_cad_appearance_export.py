"""Exercise CAD publication through desktop and sidebar requests using only synthetic projects."""
import base64
from copy import deepcopy
import csv
import gzip
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cad_sheets import _Fixture, cad, desk_api, plot
from test_cad_vent import example


def profile():
    return dict(layers={'DESIGN_LINE': dict(color='#AB24DE', width=70, dash='axis')},
                frame=dict(banner='Cross X', reference='DOC-07', textColor='#11ba44', weight='bold'))


def records(path):
    """Read group codes from the exported file, independently of the production reader."""
    lines = iter(path.read_text('utf8').splitlines())
    rows = []
    for code, value in zip(lines, lines, strict=True):
        if int(code) == 0:
            rows.append({})
        if rows:
            rows[-1][int(code)] = value
    return rows


@unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'), 'Rendering libraries not installed')
class AppearanceExport(_Fixture):
    @classmethod
    def setUpClass(cls):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest('Install the portable font pack') from exc

    def publication(self, args, view, **opts):
        return dict(dict(args, task='publish', ticket=view['ticket'], book=False, dwg=False), **opts)

    def publish(self, args, view, *, desk=None, **opts):
        result = (desk or self.host).request('export', self.publication(args, view, **opts))
        self.assertTrue(result['ok'])
        self.assertEqual(result['ticket'], view['ticket'])
        folder = Path(result['folder'])
        self.assertTrue(folder.is_relative_to(self.out))
        path = Path(result['manifest'])
        raw = path.read_bytes()
        self.assertEqual(result['manifest_sha256'], sha256(raw).hexdigest())
        manifest = json.loads(raw)
        self.assertEqual(manifest['source_sha256'], view['source_sha256'])
        for name, digest in manifest['files'].items():
            self.assertEqual(sha256((folder / name).read_bytes()).hexdigest(), digest)
        if opts.get('zip'):
            package = Path(result['zip'])
            self.assertEqual(sha256(package.read_bytes()).hexdigest(), result['zip_sha256'])
            with ZipFile(package) as archive:
                self.assertEqual(archive.namelist(), sorted([*manifest['files'], path.name]))
                for name in archive.namelist():
                    self.assertEqual(archive.read(name), (folder / name).read_bytes())
        return folder, manifest

    def test_legacy_ticket_round_trip_and_empty_catalog_do_not_style_output(self):
        args = self.args('road', page=1)
        legacy = self.call(args)
        self.assertNotIn('appearance', legacy)
        fresh = self.call(dict(args, vectors=True, styles={}))
        styled = self.call(dict(args, vectors=True, styles={'RD-02': profile()}))
        self.assertEqual(legacy['ticket'], fresh['ticket'])
        self.assertEqual(legacy['preview'], fresh['preview'])
        self.assertNotEqual(fresh['preview'], styled['preview'])
        self.assertNotEqual(fresh['ticket'], styled['ticket'])
        self.assertEqual(fresh['appearance'], styled['appearance'])
        self.assertEqual(fresh['appearance']['family'], 'RD-02')
        self.assertEqual(fresh['vectors']['measure']['axes'], ['偏距', '高程'])
        self.assertEqual(fresh['vectors']['measure'], styled['vectors']['measure'])
        for changes in (dict(styles={'RD-02': profile()}), dict(styles={'UG-04': dict(frame=dict(banner='X'))})):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call(self.publication(args, legacy, **changes))
        self.assertFalse(self.out.exists())
        _, first = self.publish(args, fresh)
        _, second = self.publish(args, legacy, styles={'RD-02': {'layers': {}}})
        self.assertEqual(first['files'], second['files'])
        for item in first, second:
            self.assertNotIn('appearance_sha256', item)
            self.assertNotIn('styled_families', item)

    def test_style_digest_is_independent_of_json_key_order_and_color_case(self):
        args = self.args('road', page=1, styles={'RD-02': profile()})
        original = self.call(args)
        other = json.loads(json.dumps(args, sort_keys=True))
        other['styles']['RD-02']['layers']['DESIGN_LINE']['color'] = '#ab24de'
        self.assertEqual(original['ticket'], self.call(other)['ticket'])
        _, a = self.publish(args, original)
        _, b = self.publish(other, original)
        self.assertEqual(a['files'], b['files'])
        self.assertEqual(a['appearance_sha256'], b['appearance_sha256'])

    def check_cross_dxf(self, path):
        rows = records(path)
        layers = {r[2]: r for r in rows if r[0] == 'LAYER'}
        lines = [r for r in rows if r.get(8) == 'DESIGN_LINE' and r[0] in ('LINE', 'LWPOLYLINE')]
        self.assertTrue(lines)
        for row in lines:
            effective = layers[row[8]] | row
            self.assertEqual((int(effective[420]), effective[370], effective[6]), (0xAB24DE, '70', 'MIN-AXIS'))
        captions = {r[1]: r for r in rows if r[0] == 'TEXT'}
        for key in ('Cross X', 'DOC-07'):
            text = captions[key]
            self.assertEqual((text[8], text[7]), ('TITLE', 'CN-B'))
            self.assertEqual(int((layers[text[8]] | text)[420]), 0x11BA44)

    def mixed_road(self):
        self.road['sections'][0][8:] = [.4, 0]
        self.road['sections'][2][8:] = [0, .04]
        self.road['gaps'] = [[0, 'left', .4], [100, 'right', .04]]
        styles = {'RD-02': profile(), 'RD-01': dict(frame=dict(banner='Plan Y')),
                  'RD-03': dict(frame=dict(banner='Profile Z')), 'UG-04': dict(frame=dict(banner='Unused'))}
        args = self.args('road', page=1, styles=styles)
        source = dict(args['source'], batch=0)
        del source['index']
        return args, dict(args, source=source, page=0)

    def test_rd02_style_survives_mixed_book_and_separate_station_volumes(self):
        args, pending = self.mixed_road()
        view = self.call(dict(args, vectors=True))
        svg = ElementTree.fromstring(view['vectors']['svg'])
        self.assertTrue(any(e.get('stroke') == '#ab24de' and e.get('stroke-width') == '0.7'
                            and e.get('stroke-dasharray') == '6 1.5 1 1.5' for e in svg.iter()))
        self.assertIn('Cross X', list(svg.itertext()))
        changed = deepcopy(args)
        changed['styles']['RD-03']['frame']['banner'] = 'Swapped'
        for wrong in (pending, changed, dict(args, page=0)):
            with self.assertRaises(ValueError):
                self.call(self.publication(wrong, view, book=True))
        folder, book = self.publish(args, view, book=True, zip=True)
        self.assertEqual(book['styled_families'], ['RD-01', 'RD-02', 'RD-03'])
        for page, caption in zip(book['sheets'], ['Plan Y', 'Cross X', 'Profile Z'], strict=True):
            path = folder / page['drawing']
            words = {r[1] for r in records(path) if r[0] == 'TEXT'}
            self.assertEqual(words & {'Plan Y', 'Cross X', 'Profile Z', 'Unused'}, {caption})
            if page['code'] == 'RD-02':
                self.check_cross_dxf(path)
        _, current = self.publish(args, view)
        with patch.object(cad, 'BATCH_SIZE', 1):
            first = self.call(pending)
            second = dict(pending, source=dict(pending['source'], batch=1))
            with self.assertRaises(ValueError):
                self.call(self.publication(second, first))
            for req, index in ((pending, 0), (second, 2)):
                preview = self.call(req)
                self.assertEqual(preview['appearance']['family'], 'RD-02')
                folder, volume = self.publish(req, preview, zip=True)
                self.assertEqual(volume['styled_families'], ['RD-02'])
                self.assertEqual(current['appearance_sha256'], volume['appearance_sha256'])
                page, = volume['sheets']
                self.assertEqual(page['cross']['index'], index)
                self.check_cross_dxf(folder / page['drawing'])
                with (folder / volume['index_csv']).open(encoding='utf-8-sig', newline='') as f:
                    _, row = csv.reader(f)
                self.assertEqual((row[1], row[-1]), (f'RD-02-{index+1:04d}', page['drawing']))

    @unittest.skipUnless(find_spec('pypdf'), 'PDF stream reader not installed')
    def test_pdf_pens_on_the_styled_page_only(self):
        from pypdf import PdfReader

        args, _ = self.mixed_road()
        for mono in (False, True):
            req = dict(args, mono=mono)
            folder, book = self.publish(req, self.call(req), book=True)
            pdf = PdfReader(folder / book['pdf'])
            self.assertEqual(len(pdf.pages), 3)
            for i, page in enumerate(pdf.pages):
                self.assertEqual('Cross X' in page.extract_text(), i == 1)
                ops = page.get_contents().operations
                hits = [j for j, (v, op) in enumerate(ops) if op == b'RG'
                        and [round(float(c)*255) for c in v] == [171, 36, 222]]
                self.assertEqual(bool(hits), i == 1 and not mono)
                for j in hits:
                    (width, w), (dash, d) = ops[j+1:j+3]
                    self.assertEqual((w, d), (b'w', b'd'))
                    self.assertAlmostEqual(float(width[0]), .7)
                    self.assertEqual([float(v) for v in dash[0]], [6, 1.5, 1, 1.5])

    def vent_request(self):
        self.mine['model'] = example()['model']
        return self.args(source=dict(self.refs['mine'], vent=True),
                         styles={'UG-04': dict(frame=dict(banner='Air X'),
                                               layers={'VENT_FOCUS': dict(width=90, color='#123456')})})

    def test_sidebar_vent_preview_to_desktop_and_old_flow_ticket(self):
        args = self.vent_request()
        desktop = self.peer()
        preview = self.call(args)
        # Simulate a changed saved reading even if the surrounding revision pin was retained.
        segment = self.mine['model']['segments'][0]
        segment['saved_m3s'] = -6.375
        with self.assertRaises(ValueError):
            desktop.export(self.publication(args, preview))
        self.assertFalse(self.out.exists())
        updated = self.call(args)
        self.assertNotEqual(preview['ticket'], updated['ticket'])
        folder, m = self.publish(args, updated, desk=desktop, zip=True)
        self.assertEqual(desktop.cad_folder[0:2], (self.work, folder))
        self.assertEqual(m['styled_families'], ['UG-04'])
        page, = m['sheets']
        self.assertEqual((page['code'], page['airway'], page['vent']['source']), ('UG-04', 1, 'saved'))
        first = next(r for r in page['vent']['rows'] if r['id'] == 1)
        self.assertEqual((first['q'], first['direction']), (-6.375, 'reverse'))
        rows = records(folder / page['drawing'])
        self.assertIn('Air X', [r[1] for r in rows if r[0] == 'TEXT'])
        focus = next(r for r in rows if r[0] == 'LAYER' and r[2] == 'VENT_FOCUS')
        self.assertEqual((int(focus[420]), focus[370]), (0x123456, '90'))

    def test_vent_vector_transfer_calibrates_real_axis(self):
        args = self.vent_request()
        request = dict(action='export', body=dict(args, vectors=True))
        buf = bytearray()
        while True:
            part = self.host.request('project_transfer', request)
            self.assertEqual(part['offset'], len(buf))
            body = base64.b64decode(part['base64'], validate=True)
            self.assertTrue(body)
            buf.extend(body)
            if len(buf) >= part['bytes']:
                break
            request = dict(key=part['key'], offset=len(buf))
        self.assertEqual(len(buf), part['bytes'])
        self.assertEqual(sha256(buf).hexdigest(), part['key'])
        view = json.loads(gzip.decompress(buf))
        self.assertEqual(view['ticket'], self.call(args)['ticket'])
        self.assertEqual(view['appearance']['family'], 'UG-04')
        self.assertIn('Air X', view['vectors']['svg'])
        measure = view['vectors']['measure']
        self.assertIsNotNone(measure)
        self.assertEqual(measure['axes'], ['E', 'N'])
        ox, oy, unit = measure['world']
        focus = next(r for r in measure['snap'] if r['layer'] == 'VENT_FOCUS')
        for (x, y), (e, n) in zip(focus['points'], [(0, 0), (125, 20)], strict=True):
            self.assertAlmostEqual(ox+x*unit, e)
            self.assertAlmostEqual(oy-y*unit, n)

    def test_flow_changed_while_rendering_never_promotes_an_archive(self):
        args = self.vent_request()
        view = self.call(args)
        original = plot.pdf

        def update_after_render(*a, **kw):
            pdf = original(*a, **kw)
            self.mine['model']['segments'][1]['saved_m3s'] = 7.25
            return pdf

        with patch.object(plot, 'pdf', side_effect=update_after_render) as render:
            with self.assertRaises(ValueError):
                self.call(self.publication(args, view, zip=True))
        render.assert_called_once()
        self.assertEqual(list(self.out.iterdir()), [])

    def peer(self):
        peer = desk_api.Desk(self.work, desktop=True)
        self.addCleanup(peer.close)
        self.enterContext(patch.object(peer, 'home', return_value=self.home))
        return peer

    def test_library_replacement_cannot_change_already_previewed_style(self):
        peer = self.peer()
        library = dict(kind='cad_style_library', op='list')
        initial = self.host.export(library)
        spec = dict(library, op='save', scope='frame', name='Shared')
        peer.export(dict(spec, revision=initial['revision'], data=dict(banner='Old X')))
        old = self.host.request('export', library)
        args = self.args(styles={'UG-02': dict(frame=old['items'][0]['data'])})
        view = self.call(args)
        peer.export(dict(spec, revision=old['revision'], data=dict(banner='New Y')))
        new = self.host.export(library)
        with self.assertRaises(ValueError):
            self.host.export(dict(spec, revision=old['revision'], data=dict(banner='Stale')))
        after = dict(args, styles={'UG-02': dict(frame=new['items'][0]['data'])})
        with self.assertRaises(ValueError):
            self.call(self.publication(after, view))
        self.assertFalse(self.out.exists())
        approved = self.call(after)
        self.assertNotEqual(view['ticket'], approved['ticket'])
        for req, preview, expected in ((args, view, 'Old X'), (after, approved, 'New Y')):
            folder, m = self.publish(req, preview, desk=peer)
            rows = records(folder / m['sheets'][0]['drawing'])
            words = {r[1] for r in rows if r[0] == 'TEXT'}
            self.assertEqual(words & {'Old X', 'New Y', 'Stale'}, {expected})
        self.assertEqual(peer.export(library), new)
        self.assertFalse(list(self.work.rglob('library.json')))
