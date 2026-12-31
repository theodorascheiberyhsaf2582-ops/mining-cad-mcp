"""Preview-only transport, immutable output and explicit offline review on synthetic sheets."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from test_cad_sheets import _Fixture, desk_api, plot


class ReviewFlow(_Fixture):
    def publish(self):
        src = self.call(self.args(vectors=True, page=2))
        return self.call(self.args(task='publish', page=2, ticket=src['ticket'], book=False, dwg=False))

    def test_vector_preview_uses_the_same_seal_and_writes_nothing(self):
        for kind, page in [('mine', 0), ('mine', 1), ('mine', 2), ('road', 0), ('road', 1)]:
            with self.subTest(kind=kind, page=page):
                old = self.call(self.args(kind, page=page))
                rich = self.call(self.args(kind, vectors=True, page=page))
                preview = rich.pop('vectors')
                self.assertEqual(rich, old)
                self.assertEqual(preview['format'], 'cad-preview/1')
                self.assertTrue(preview['svg'].startswith('<svg '))
                self.assertTrue(preview['measure']['snap'])
        self.assertFalse(self.out.exists())
        with patch.object(plot, 'preview_vectors', side_effect=ValueError('no geometry')):
            new = self.call(self.args(vectors=True))
        self.assertIsNone(new.pop('vectors'))
        self.assertEqual(new, self.call(self.args()))

    def test_no_vector_flags_on_writes_and_strict_preview_shape(self):
        for arg in [None, 1, False, {}, 'true']:
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                self.call(self.args(vectors=arg))
        ticket = self.call(self.args())['ticket']
        args = self.args(task='publish', ticket=ticket, vectors=True, book=False, dwg=False)
        with self.assertRaises(ValueError):
            self.call(args)
        for body in [args, self.args(), self.args(task='write', vectors=True),
                     dict(self.args(vectors=True), kind='road'),
                     self.args(vectors=1), self.args(vectors=True, extra='unexpected'), None]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.host.project_transfer(dict(action='export', body=body))
        self.assertFalse(self.out.exists())

    def test_multichunk_side_response_matches_the_local_contract(self):
        args = self.args(vectors=True)
        # Force an incompressible payload larger than a chunk without a real model.
        filler = base64.b64encode(os.urandom(193000)).decode('ascii')
        with patch.object(plot, 'preview_vectors', return_value=dict(svg=filler, measure=None)):
            original = self.call(args)
            head = self.host.request('project_transfer', dict(action='export', body=args))
        self.assertGreater(head['bytes'], 128 * 1024)
        raw = bytearray()
        while len(raw) < head['bytes']:
            part = self.host.project_transfer(dict(key=head['key'], offset=len(raw)))
            self.assertEqual(part['offset'], len(raw))
            raw.extend(base64.b64decode(part['base64'], validate=True))
        with self.assertRaises(ValueError):
            self.host.project_transfer(dict(key=head['key'], offset=3))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), head['key'])
        self.assertEqual(json.loads(gzip.decompress(raw)), original)
        self.assertFalse(self.out.exists())

    def test_active_chunks_refresh_their_cache_entry_without_retaining_more_than_three(self):
        args = self.args(vectors=True)
        with patch.object(self.host, 'request', side_effect=[{'n':n} for n in range(4)]):
            def fetch():
                return self.host.project_transfer(dict(action='export', body=args))['key']
            a,b,c = fetch(),fetch(),fetch()
            self.host.project_transfer(dict(key=a, offset=0))
            with self.assertRaises(ValueError):
                self.host.project_transfer(dict(key=b, offset=3))
            d = fetch()
            self.assertEqual(list(self.host.transfers), [c,a,d])
            with self.assertRaises(ValueError):
                self.host.project_transfer(dict(key=b, offset=0))

    def test_sidebar_may_copy_the_tool_path_but_cannot_open_it(self):
        with patch.object(os, 'startfile', create=True) as start:
            r = self.publish()
            self.assertFalse(r['review_oversize'])
            path = Path(r['inspector']['path'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), r['inspector']['sha256'])
            self.assertFalse(path.is_relative_to(self.work))
            self.assertEqual({x.suffix for x in Path(r['folder']).iterdir()}, {'.json', '.pdf', '.dxf'})
            with self.assertRaises(ValueError):
                self.host.request('reveal', dict(target='cad_inspector', digest=r['manifest_sha256']))
            start.assert_not_called()

    def test_native_opens_the_fixed_reader_only_for_the_last_matching_output(self):
        self.host.desktop = True
        with patch.object(os, 'startfile', create=True) as start:
            with self.assertRaises(ValueError):
                self.host.request('reveal', dict(target='cad_inspector', digest='e'*64))
            r = self.publish()
            args = dict(target='cad_inspector', digest=r['manifest_sha256'])
            for body in [dict(args, path='file.html'), dict(args, digest='0'*64),
                         dict(args, url='https://invalid.example/')]:
                with self.assertRaises(ValueError):
                    self.host.request('reveal', body)
            with patch.object(self.host, 'work', self.root), self.assertRaises(ValueError):
                self.host.request('reveal', args)
            start.assert_not_called()
            self.assertTrue(self.host.request('reveal', args)['ok'])
            start.assert_called_once_with(Path(r['inspector']['path']), 'open')
            start.reset_mock()
            Path(r['manifest']).write_bytes(b'{}')
            with self.assertRaises(ValueError):
                self.host.request('reveal', args)
            start.assert_not_called()

    def test_invalid_missing_or_changed_tool_does_not_block_normal_export(self):
        original = desk_api._inspector().read_bytes()
        folder = self.root / 'kit' / 'skills' / 'mining-cad' / 'scripts'
        folder.mkdir(parents=True)
        self.host.desktop = True
        html = folder / 'cad_review.html'
        with patch.object(desk_api, 'HERE', folder), patch.object(os, 'startfile', create=True) as start:
            self.assertIsNone(desk_api._review_link())
            r = self.publish()
            self.assertTrue(r['ok'])
            self.assertIsNone(r['inspector'])
            fallback = folder.parents[2] / 'inspector' / 'mining-cad-inspector-zip.html'
            fallback.parent.mkdir()
            fallback.write_bytes(original)
            self.assertEqual(desk_api._inspector(), fallback)
            html.write_bytes(original)
            r = self.publish()
            self.assertEqual(Path(r['inspector']['path']), html)
            for blob in (b'changed', bytes(256 * 1024 + 1)):
                html.write_bytes(blob)
                self.assertIsNone(desk_api._review_link())
                with self.assertRaises((ValueError, OSError)):
                    self.host.request('reveal', dict(target='cad_inspector', digest=r['manifest_sha256']))
            start.assert_not_called()


if __name__ == '__main__':
    unittest.main()
