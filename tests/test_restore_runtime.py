"""Exercise the offline restore tool using only synthetic source trees and ZIPs."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
import zipfile

SOURCE = Path(__file__).resolve().parents[1] / 'tools' / 'restore_runtime.py'
spec = importlib.util.spec_from_file_location('restore_runtime', SOURCE)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

BASE = 'mining-cad-mcp-2.9.16-Win64'
RUNTIME = 'skills/3dmine-control/runtime/'
PYTHON = RUNTIME + 'python.exe'
DLL = RUNTIME + 'DLLs/test.dll'
EXAMPLE = '工作台示例.html'
FILES = {PYTHON: b'python', DLL: b'dll', RUNTIME + 'Lib/test.py': b'script',
         '矿山模型工作台.exe': b'desktop', 'WebView2-LICENSE.txt': b'license',
         'Microsoft.Web.WebView2.Core.dll': b'core', 'WebView2Loader.dll': b'loader',
         'Microsoft.Web.WebView2.WinForms.dll': b'forms', EXAMPLE: b'example'}


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None
            for p in root.rglob('*')}


class RestoreRuntime(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp).resolve() / '源码'
        self.runtime = self.root / RUNTIME
        self.runtime.parent.mkdir(parents=True)
        self.release = self.root.parent / 'bundle.zip'
        self.enterContext(mock.patch.object(tool, 'ROOT', self.root))
        self.enterContext(mock.patch.object(tool, 'print', create=True))
        self.write_manifest()
        self.bundle()

    def write_manifest(self, files=FILES):
        data = {'id': '3dmine-control', 'version': '2.9.16', 'patch': '2.9.16-r2',
                'files': {key: sha256(value).hexdigest() for key, value in files.items()}}
        (self.root / 'checksums.json').write_text(json.dumps(data), encoding='utf8')

    def bundle(self, name=BASE + '-Portable.zip', files=FILES, link=None):
        with zipfile.ZipFile(self.release, 'w') as archive:
            for key, value in files.items():
                info = zipfile.ZipInfo(BASE + '/' + key)
                if link == key:
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(info, value)
            archive.writestr(BASE + '/个人项目/报告.txt', b'unrelated')
        digest = sha256(self.release.read_bytes()).hexdigest()
        (self.root / 'SHA256SUMS.txt').write_text(f'{digest}  {name}\n', encoding='ascii')

    def reject(self):
        before = snapshot(self.root)
        with self.assertRaises((ValueError, KeyError, OSError, zipfile.BadZipFile)):
            tool.restore(self.release)
        self.assertEqual(snapshot(self.root), before)

    def complete(self):
        for key, value in FILES.items():
            self.assertEqual((self.root / key).read_bytes(), value)
        self.assertFalse((self.root / '个人项目').exists())

    def test_fresh_then_no_writes(self):
        tool.restore(self.release)
        self.complete()
        before = snapshot(self.root)
        with mock.patch.object(tool, 'extract') as extract, mock.patch.object(tool, 'publish') as publish:
            tool.restore(self.release)
            extract.assert_not_called()
            publish.assert_not_called()
        self.assertEqual(snapshot(self.root), before)

    def test_empty_runtime_complete_bundle(self):
        self.runtime.mkdir()
        self.bundle(BASE + '-Complete.zip')
        tool.restore(self.release)
        self.complete()

    def test_repair_single_dll_and_keep_unrelated_files(self):
        for key, data in FILES.items():
            if key != DLL:
                put(self.root / key, data)
        notes = self.runtime / 'DLLs' / '我的笔记.txt'
        put(notes, b'personal')
        put(self.root / 'manage.py', b'work in progress')
        before = snapshot(self.root)
        with mock.patch.object(tool, 'publish', wraps=tool.publish) as publish:
            tool.restore(self.release)
            publish.assert_called_once_with(mock.ANY, self.root / DLL)
        self.complete()
        self.assertEqual(snapshot(self.root), {**before, Path(DLL): FILES[DLL]})

    def test_modified_files_stop_entire_restore(self):
        for key in (DLL, EXAMPLE):
            with self.subTest(key=key):
                path = self.root / key
                put(path, b'modified')
                self.reject()
                path.unlink()

    def test_last_member_bad_or_missing(self):
        self.bundle(files={**FILES, EXAMPLE: b'bad'})
        self.reject()
        self.bundle(files={key: data for key, data in FILES.items() if key != EXAMPLE})
        self.reject()

    def test_update_wrong_version_and_modified_zip(self):
        for name in ('updates/mining-cad-mcp-2.9.16-r1-Win64-Update.zip',
                     BASE + '-Update.zip', 'mining-cad-mcp-2.9.15-Win64-Portable.zip'):
            with self.subTest(name=name):
                self.bundle(name)
                self.reject()
        self.bundle()
        with self.release.open('ab') as stream:
            stream.write(b'changed')
        self.reject()

    def test_invalid_manifest_paths(self):
        for suffix in ('../escape', 'DLLs/../../escape', r'..\escape', 'DLLs//x',
                       'file:stream', 'NUL.dll', 'python.exe/extra', 'PYTHON.EXE'):
            with self.subTest(suffix=suffix):
                files = {**FILES, RUNTIME + suffix: b'invalid'}
                self.write_manifest(files)
                self.bundle(files=files)
                self.reject()

    def test_runtime_is_a_regular_file(self):
        put(self.runtime, b'user data')
        self.reject()

    def test_directory_link(self):
        self.runtime.mkdir()
        outside = self.root.parent / 'outside'
        outside.mkdir()
        folder = self.runtime / 'DLLs'
        try:
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(outside), str(folder))
            else:
                folder.symlink_to(outside, target_is_directory=True)
        except PermissionError:
            self.skipTest('Host disallows creating a directory link in the test fixture')
        self.reject()
        self.assertEqual(list(outside.iterdir()), [])

    def test_existing_hardlink_to_matching_content(self):
        outside = self.root.parent / 'outside'
        put(outside, FILES[EXAMPLE])
        try:
            os.link(outside, self.root / EXAMPLE)
        except PermissionError:
            self.skipTest('Host disallows creating a hard link in the test fixture')
        self.reject()

    def test_zip_symlink(self):
        self.bundle(link=DLL)
        self.reject()

    def test_existing_file_changed_while_extracting(self):
        path = self.root / EXAMPLE
        put(path, FILES[EXAMPLE])
        extract = tool.extract

        def change(*args):
            result = extract(*args)
            path.write_bytes(b'edit')
            return result

        with mock.patch.object(tool, 'extract', change), self.assertRaises(ValueError):
            tool.restore(self.release)
        self.assertEqual(path.read_bytes(), b'edit')
        self.assertFalse(self.runtime.exists())

    def test_earlier_file_lost_during_last_publication(self):
        publish = tool.publish
        published = []

        def remove_earlier(part, path):
            publish(part, path)
            published.append(path)
            if len(published) == len(FILES):
                published[0].unlink()

        with mock.patch.object(tool, 'publish', side_effect=remove_earlier):
            with self.assertRaisesRegex(ValueError, '恢复后仍有文件缺失'):
                tool.restore(self.release)
        tool.print.assert_not_called()
        with mock.patch.object(tool, 'publish', wraps=publish) as retry:
            tool.restore(self.release)
            retry.assert_called_once_with(mock.ANY, published[0])
        self.complete()

    def test_concurrent_creation_at_publication(self):
        target = self.root / DLL
        for key, data in FILES.items():
            if key != DLL:
                put(self.root / key, data)
        operation = 'rename' if os.name == 'nt' else 'link'
        install = getattr(os, operation)

        def race(src, dst, *args, **kwargs):
            if Path(dst) == target:
                target.write_bytes(b'user content')
            return install(src, dst, *args, **kwargs)

        with mock.patch.object(os, operation, race), self.assertRaises(FileExistsError):
            tool.restore(self.release)
        self.assertEqual(target.read_bytes(), b'user content')


if __name__ == '__main__':
    unittest.main()
