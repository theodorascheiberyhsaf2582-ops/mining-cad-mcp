"""Synthetic exports only. The packer must never scan a project or alter an old output."""
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch
import zipfile

from test_cad_sheets import _Fixture, cad


class ReviewZip(_Fixture):
    def request(self, kind='mine', **kwargs):
        req = self.args(kind, **kwargs)
        view = self.call(req)
        return dict(req, task='publish', book=False, dwg=False, ticket=view['ticket'])

    def check(self, out):
        source = Path(out['folder'])
        pack = Path(out['zip'])
        self.assertEqual(source.parent, pack.parent)
        self.assertEqual(source.name, '图纸')
        self.assertEqual(pack.parent.parent, self.out)
        self.assertEqual(set(pack.parent.iterdir()), {pack, source})
        self.assertEqual(out['zip_sha256'], hashlib.sha256(pack.read_bytes()).hexdigest())
        self.assertFalse(out['zip_warning'])
        m = json.loads(Path(out['manifest']).read_bytes())
        self.assertFalse(m['production_approval'])
        expected = dict(m['files'])
        expected['图纸清单.json'] = out['manifest_sha256']
        self.assertEqual({p.name for p in source.iterdir()}, set(expected))
        with zipfile.ZipFile(pack) as z:
            self.assertEqual(sorted(expected), z.namelist())
            self.assertIsNone(z.testzip())
            self.assertFalse(z.comment)
            for entry in z.infolist():
                name = entry.filename
                self.assertTrue(entry.flag_bits in (0, 0x800))
                self.assertEqual(entry.compress_type, zipfile.ZIP_DEFLATED)
                self.assertEqual(Path(name).name, name)
                self.assertEqual(z.read(entry), (source / name).read_bytes())
                self.assertEqual(hashlib.sha256(z.read(entry)).hexdigest(), expected[name])
        return m

    def test_pack_is_opt_in_extends_only_publish_and_does_not_accept_paths(self):
        args = self.request(page=2)
        for key, bad in [('zip', False), ('zip', 1), ('zip', None), ('zip', '包.zip'),
                         ('zip', {}), ('zip_path', '包.zip'), ('files', ['a.dxf'])]:
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                self.call(dict(args, **{key: bad}))
        with self.assertRaises(ValueError):
            self.call(self.args(zip=True))
        with self.assertRaises(ValueError):
            self.call(dict(args, zip=True, ticket='0' * 64))
        self.assertFalse(self.out.exists())
        plain = self.call(args)
        self.assertFalse(plain.get('zip'))
        self.assertEqual(Path(plain['folder']).parent, self.out)
        self.assertEqual({f.suffix for f in Path(plain['folder']).iterdir()}, {'.dxf', '.pdf', '.json'})

    def test_trusted_members_only_in_single_colour_and_grayscale_books(self):
        (self.work / '别的项目.txt').write_text('outside', encoding='utf-8')
        seen = set()
        for kind, page, book in [('road', 2, False), ('road', 0, True), ('mine', 2, True), ('pit', 0, False)]:
            args = self.request(kind, page=page, mono=book)
            out = self.call(dict(args, book=book, zip=True))
            m = self.check(out)
            self.assertEqual(len(m['sheets']), 3 if book else 1)
            self.assertEqual(m['monochrome'], book)
            if kind == 'road':
                self.assertIn('longitudinal', m['sheets'][-1])
                self.assertEqual(m['sheets'][-1]['dxf']['units'], 'mm')
            self.assertNotIn(out['zip'], seen)
            seen.add(out['zip'])
        self.assertEqual(len(list(self.out.iterdir())), 4)
        self.assertTrue(all(Path(p).is_file() for p in seen))

    def test_station_book_includes_its_csv_and_no_other_sheets(self):
        self.road['sections'][0][8:10] = [.41, -.02]
        self.road['sections'][2][8:10] = [None, .016]
        self.road['gaps'] = [[100, 'right', .016], [0, 'left', .41], [0, 'right', -.02],
                             [100, 'left', None]]
        ref = dict(self.refs['road'], batch=0)
        ref.pop('index')
        m = self.check(self.call(dict(self.request('road', source=ref), book=True, zip=True)))
        self.assertEqual(m['index_csv'], '断面索引.csv')
        self.assertIn(m['index_csv'], m['files'])
        self.assertEqual([p['code'] for p in m['sheets']], ['RD-02-0001', 'RD-02-0003'])

    def test_oversize_keeps_the_plain_verified_files_only(self):
        args = self.request(page=1)
        with patch.object(cad, '_ZIP_LIMIT', 1):
            result = self.call(dict(args, zip=True))
        self.assertTrue(result['ok'])
        self.assertIsNone(result['zip'])
        self.assertIsNone(result['zip_sha256'])
        self.assertIn('未生成 ZIP', result['zip_warning'])
        self.assertEqual(Path(result['folder']).parent, self.out)
        self.assertTrue(Path(result['pdf']).is_file())
        self.assertFalse(any(self.out.rglob('*.zip')))

    def test_changed_papers_or_injected_members_abort_publication(self):
        args = self.request()
        original = cad._review_archive
        for change in ['replace', 'inject', 'archive']:
            def alter(folder, names, dest):
                if change == 'replace':
                    (folder / '图纸清单.json').write_bytes(b'{}')
                sha = original(folder, names, dest)
                if change == 'inject':
                    (folder / 'extra.txt').write_text('outside', encoding='utf-8')
                if change == 'archive':
                    dest.write_bytes(b'changed')
                return sha
            with self.subTest(change=change), patch.object(cad, '_review_archive', side_effect=alter):
                with self.assertRaises(ValueError):
                    self.call(dict(args, zip=True))
                self.assertFalse(list(self.out.iterdir()))

    def test_native_reveal_opens_the_parent_but_checks_the_nested_manifest(self):
        self.host.desktop = True
        result = self.call(dict(self.request(), zip=True))
        self.check(result)
        args = dict(target='cad_output', digest=result['manifest_sha256'])
        with patch.object(os, 'startfile', create=True) as start:
            self.host.request('reveal', args)
            start.assert_called_once_with(Path(result['zip']).parent, 'explore')
            start.reset_mock()
            with self.assertRaises(ValueError):
                self.host.request('reveal', dict(args, path='other'))
            Path(result['manifest']).write_bytes(b'{}')
            with self.assertRaises(ValueError):
                self.host.request('reveal', args)
            start.assert_not_called()
