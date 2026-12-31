"""Offline tests for the fictional pair. No GUI, installer or existing workspace."""
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).absolute().parents[1]
spec = importlib.util.spec_from_file_location('dual_lesson', ROOT/'examples/dual/start.py')
dual = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dual)
sys.path.insert(0, str(ROOT/dual.API))


def snapshot(folder):
    return {p.relative_to(folder): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in folder.rglob('*') if p.is_file()}


class DualLesson(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT/'tests', prefix='隔离-')
        self.addCleanup(temp.cleanup)
        self.app = Path(temp.name)
        self.work = self.app/dual.WORK
        self.source = dual.HERE/dual.PIT

    def test_launcher_recognizes_only_the_installed_patch_and_checks_its_files(self):
        keys = [dual.PY, dual.EXE, 'examples/dual/terrain.py',
                *(dual.API+'/'+x for x in ('desk_api.py', 'project_shelf.py', 'project_modules.py')),
                *('skills/3dmine-control/scripts/'+x for x in (
                    'sync_store.py', 'native_geometry.py', 'native_cab.py', 'view_dxf.py'))]
        data = {k:k.encode() for k in keys}
        for k,raw in data.items():
            dual.write(self.app/k, raw)
        manifest = self.app/'checksums.json'
        doc = dict(version='2.9.16', files={k:hashlib.sha256(v).hexdigest() for k,v in data.items()})
        for tag in ('2.9.16-r2', '2.9.16-r3', '2.9.16-r4', '2.9.16-r5', '2.9.16-r6', '2.9.16-r7', '2.9.16-r8', '2.9.16-r9', '2.9.16-r10', '2.9.16-r11', '2.9.16-r12', '2.9.16-r13', None):
            manifest.write_text(json.dumps(dict(doc, patch=tag)),encoding='utf-8')
            with self.subTest(tag=tag), self.assertRaises(dual.LessonError):
                dual.check_app(self.app)
        manifest.write_text(json.dumps(dict(doc, patch='2.9.16-r14')), encoding='utf-8')
        dual.check_app(self.app)
        (self.app/dual.EXE).write_bytes(b'other')
        with self.assertRaises(dual.LessonError):
            dual.check_app(self.app)

    def test_foreign_target(self):
        for i in range(4):
            base = self.app/str(i)
            base.mkdir()
            work = base/dual.WORK
            if i == 0:
                work.write_bytes(b'keep')
            elif i == 1:
                work.mkdir()
            elif i == 2:
                dual.write(work/dual.MARKER, b'other')
            else:
                dual.write(base/'全矿项目'/'other.json', b'keep')
            old = snapshot(base)
            with self.assertRaises(dual.LessonError):
                dual.prepare(base)
            self.assertEqual(old, snapshot(base))

    def test_only_readable_formulae_are_distributed(self):
        self.assertFalse(list(self.source.rglob('*.3dp')))
        first = dual.make_terrain()
        self.assertEqual(len(first), 4)
        self.assertEqual(dual.make_terrain(), first)
        with patch.object(dual, 'make_terrain', return_value={**first, 'other.3dp': b'other'}):
            with self.assertRaises(dual.LessonError):
                dual.seed(self.source)
        first[next(iter(first))] = b'changed'
        with patch.object(dual, 'make_terrain', return_value=first):
            with self.assertRaises(dual.LessonError):
                dual.seed(self.source)
        self.assertFalse(self.work.exists())

    def test_seed_allowlist_and_damage(self):
        folder = self.app/'seed'
        shutil.copytree(self.source, folder)
        (folder/'unknown.txt').write_bytes(b'ignore')
        self.assertEqual(len(dual.seed(folder)), 11)
        (folder/'教学示例.json').write_bytes(b'changed')
        with self.assertRaises(dual.LessonError):
            dual.prepare(self.app, folder)
        self.assertFalse(self.work.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows launcher')
    def test_concurrent_entry(self):
        with dual.start_guard(self.app):
            with self.assertRaisesRegex(dual.LessonError, dual.BUSY):
                with dual.start_guard(self.app):
                    self.fail('second starter admitted')
        with dual.start_guard(self.app):
            self.assertFalse(self.work.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows launcher')
    def test_normal_launch_waits_for_preparer(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        entered, ready = Event(), Event()

        def click():
            ready.set()
            with dual.start_guard(self.app, wait=True):
                entered.set()
                return self.work.exists()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with dual.start_guard(self.app):
                next_click = pool.submit(click)
                self.assertTrue(ready.wait(4))
                self.assertFalse(entered.wait(.15))
                self.work.mkdir()
            self.assertTrue(next_click.result(timeout=4))
            self.assertTrue(entered.is_set())

    def test_extractor_omitting_empty_settings_dir(self):
        dual.write(self.work/dual.MARKER, dual.encode(dual.STAMP))
        prefs = self.work/dual.SETTINGS
        with self.assertRaises(dual.LessonError):
            dual.existing(self.work)
        self.assertFalse(prefs.exists())
        for key in [dual.GROUP, '全矿项目/'+dual.PIT+'/教学示例.json',
                    *('实时联用/'+name+'/会话.json' for name in dual.EXAMPLES)]:
            dual.write(self.work/key, b'edited')
        before = snapshot(self.work)
        self.assertEqual(dual.existing(self.work), self.work)
        self.assertTrue(prefs.is_dir())
        self.assertEqual(before, snapshot(self.work))
        prefs.rmdir()
        prefs.write_bytes(b'conflict')
        with self.assertRaises(dual.LessonError):
            dual.existing(self.work)
        self.assertEqual(prefs.read_bytes(), b'conflict')

    @unittest.skipUnless(os.name == 'nt', 'Windows non-replacing rename')
    def test_racing_target(self):
        def late_conflict(stage, files):
            stage.mkdir()
            self.work.mkdir()
            (self.work/'other').write_bytes(b'keep')
        with patch.object(dual, 'create', side_effect=late_conflict):
            with self.assertRaises(dual.LessonError):
                dual.prepare(self.app)
        self.assertEqual((self.work/'other').read_bytes(), b'keep')
        self.assertFalse(list(self.app.glob('.dual-*')))

    @unittest.skipUnless(os.name == 'nt', 'Windows non-replacing rename')
    def test_failure_retry_and_persistent_edits(self):
        prev = dict(os.environ)
        with patch('desk_api.S.create', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                dual.prepare(self.app)
        self.assertFalse(self.work.exists())
        self.assertFalse(list(self.app.glob('.dual-*')))
        self.assertEqual(prev, dict(os.environ))
        self.assertEqual(dual.prepare(self.app), self.work)
        self.assertEqual(prev, dict(os.environ))
        with dual.isolated(self.work):
            dual.inspect_initial(self.work)
        for key, path in dual.environment(self.work).items():
            self.assertTrue(Path(path).is_relative_to(self.work), key)
        (self.work/'全矿项目'/dual.PIT/'读图练习.txt').write_bytes(b'notes')
        (self.work/dual.GROUP).write_bytes(b'changed')
        (self.work/dual.SETTINGS/'new.txt').write_bytes(b'preferences')
        before = snapshot(self.work)
        with patch.object(dual, 'seed', side_effect=AssertionError('seed reloaded')):
            self.assertEqual(dual.prepare(self.app), self.work)
        self.assertEqual(before, snapshot(self.work))


if __name__ == '__main__':
    unittest.main()
