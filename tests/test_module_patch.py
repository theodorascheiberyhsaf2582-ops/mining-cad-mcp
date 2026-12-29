"""Offline patch transactions against miniature, disposable Windows releases."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
import zipfile


SOURCE = Path(__file__).resolve().parents[1] / 'tools' / 'apply_module_patch.py'
spec = importlib.util.spec_from_file_location('module_patch', SOURCE)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)

build_spec = importlib.util.spec_from_file_location('build_module_patch', SOURCE.with_name('build_module_patch.py'))
builder = importlib.util.module_from_spec(build_spec)
with mock.patch.object(sys, 'path', sys.path.copy()), mock.patch.dict(sys.modules, apply_module_patch=patcher):
    build_spec.loader.exec_module(builder)

VERSION = '2.9.16-r2'
BACKUP = 'module-backup-' + VERSION
MANIFEST = 'checksums.json'
DESK = 'skills/mining-cad/scripts/desk.js'
MOVE = 'skills/mining-cad/scripts/cad_move.js'
OTHER = 'skills/mining-cad/scripts/other.py'
PAYLOAD = {DESK: b'new desk', MOVE: b'new move'}


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode()


def hashes(files):
    return {name: sha256(data).hexdigest() for name, data in files.items()}


def populate(root, files):
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() if p.is_file() else None
            for p in root.rglob('*')}


class ModuleBuild(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = folder / '源码'
        self.release = folder / 'base.zip'
        sources = {'manage.py': b'manager', 'skills/3dmine-control/SKILL.md': b'skill',
                   DESK: b'old desk', OTHER: b'unchanged'}
        portable = dict(id='3dmine-control', version='2.9.16', files=hashes({
            **sources, '矿山模型工作台.exe': b'exe', 'skills/3dmine-control/runtime/python.exe': b'python'}))
        complete = encode({**portable, 'files': {**portable['files'], **hashes({'教程/课.txt': b'lesson'})}})
        with zipfile.ZipFile(self.release, 'w') as archive:
            archive.writestr(builder.RELEASE + '/checksums.json', complete)
        sums = sha256(self.release.read_bytes()).hexdigest() + '  ' + builder.RELEASE + '-Complete.zip\n'
        populate(self.root, {**sources, **PAYLOAD, builder.SCRIPT: SOURCE.read_bytes(),
                             'SHA256SUMS.txt': sums.encode('ascii')})
        bases = {sha256(encode(portable)).hexdigest(): 'Portable', sha256(complete).hexdigest(): 'Complete'}
        self.enterContext(mock.patch.multiple(patcher, PATHS=tuple(PAYLOAD), BASES=bases))

    def test_new_skill_sources_must_be_listed(self):
        for name in ('skills/mining-cad/scripts/new.js', 'skills/3dmine-control/assets/new/catalog.json',
                     'skills/mining-cad/references/.env.example'):
            with self.subTest(name=name):
                populate(self.root, {name: b'unlisted'})
                with self.assertRaisesRegex(ValueError, '未列入更新后的清单') as error:
                    builder.package(self.root, self.release)
                self.assertIn(name, str(error.exception))
                (self.root/name).unlink()

    def test_build_ignores_runtime_caches_and_local_projects(self):
        with mock.patch.object(builder, 'check_skill_sources'):
            clean = builder.package(self.root, self.release)
        self.assertEqual(builder.package(self.root, self.release), clean)
        self.assertEqual(json.loads(clean[MANIFEST])['files'][MOVE], hashes(PAYLOAD)[MOVE])
        populate(self.root, {'skills/3dmine-control/runtime/Lib/extra.py': b'runtime',
                             'skills/mining-cad/scripts/__pycache__/cache.pyc': b'cache',
                             'skills/mining-cad/scripts/.env': b'local',
                             'skills/mining-cad/scripts/work/copy.js': b'copy',
                             'skills/mining-cad/个人项目/report.json': b'personal',
                             'skills/3dmine-control/状态.json': b'state',
                             'skills/local-only/scripts/extra.py': b'local skill'})
        self.assertEqual(builder.package(self.root, self.release), clean)


class ModulePatch(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name).resolve()
        self.here = folder / '离线补丁'
        self.root = folder / 'Portable'
        self.complete = folder / 'Complete'
        populate(self.here / 'payload', PAYLOAD)
        bases, targets = {}, {}
        self.expected = {}
        for root in (self.root, self.complete):
            files = {'矿山模型工作台.exe': b'exe', 'manage.py': b'manager',
                     'skills/3dmine-control/runtime/python.exe': b'runtime',
                     DESK: b'old desk', OTHER: b'unrelated module'}
            if root == self.complete:
                files['教程/课程.txt'] = b'lesson'
            base = {'id': '3dmine-control', 'version': '2.9.16', 'files': hashes(files)}
            if root == self.complete:
                base.update(patch='2.9.16-r1', local_extension='project-tabs-1')
            original = encode(base)
            bases[sha256(original).hexdigest()] = root.name
            populate(root, {**files, MANIFEST: original, '我的笔记.txt': b'user data'})
            target = encode({'id': '3dmine-control', 'version': '2.9.16', 'patch': VERSION,
                             'files': hashes({**files, **PAYLOAD})})
            targets[root.name] = sha256(target).hexdigest()
            self.expected[root] = target
        metadata = encode({'version': VERSION, 'files': hashes(PAYLOAD), 'targets': targets})
        (self.here / 'patch.json').write_bytes(metadata)
        self.enterContext(mock.patch.object(patcher, 'print', create=True))
        self.enterContext(mock.patch.multiple(patcher, HERE=self.here, PATHS=tuple(PAYLOAD),
                                              BASES=bases, PATCH_SHA256=sha256(metadata).hexdigest()))

    def assertUnchanged(self, root, *, restore=False, dry_run=False, rejected=False):
        before = snapshot(root)
        with mock.patch.object(patcher, 'write', wraps=patcher.write) as write:
            if rejected:
                with self.assertRaises((ValueError, OSError)):
                    patcher.apply(root, restore, dry_run=dry_run)
            else:
                patcher.apply(root, restore, dry_run=dry_run)
            write.assert_not_called()
        self.assertEqual(snapshot(root), before)

    def test_apply_and_restore_both_editions(self):
        self.assertEqual(patcher.VERSION, VERSION)
        for root in (self.root, self.complete):
            with self.subTest(edition=root.name):
                before = snapshot(root)
                self.assertUnchanged(root, dry_run=True)
                patcher.apply(root)
                for name, data in {**PAYLOAD, MANIFEST: self.expected[root]}.items():
                    self.assertEqual((root / name).read_bytes(), data)
                for name in (MANIFEST, DESK):
                    self.assertEqual((root / BACKUP / name).read_bytes(), before[name])
                self.assertEqual((root / '我的笔记.txt').read_bytes(), b'user data')
                self.assertUnchanged(root)
                self.assertUnchanged(root, restore=True, dry_run=True)
                patcher.apply(root, restore=True)
                restored = {k: v for k, v in snapshot(root).items()
                            if k != BACKUP and not k.startswith(BACKUP + '/')}
                self.assertEqual(restored, before)
                self.assertUnchanged(root, restore=True)
                patcher.apply(root)
                self.assertEqual((root / MANIFEST).read_bytes(), self.expected[root])

    def test_untracked_new_file_conflict(self):
        for data in (b'user module', PAYLOAD[MOVE]):
            with self.subTest(data=data):
                (self.root / MOVE).write_bytes(data)
                self.assertUnchanged(self.root, rejected=True)

    def test_extra_skill_files_block_check_and_update_but_are_preserved(self):
        for rel in ('scripts/desk-copy.js', 'scripts/.patch-'+'1'*32,
                    'scripts/__pycache__/notes.txt', 'scripts/other.pyc', '__pycache__/other.pyc'):
            with self.subTest(rel=rel):
                name = 'skills/mining-cad/'+rel
                populate(self.root, {name: b'personal'})
                self.assertUnchanged(self.root, dry_run=True, rejected=True)
                with self.assertRaisesRegex(ValueError, '清单以外') as error:
                    patcher.apply(self.root)
                self.assertIn(name, str(error.exception))
                self.assertEqual((self.root/name).read_bytes(), b'personal')
                self.assertFalse((self.root/BACKUP).exists())
                (self.root/name).unlink()

    def test_cache_and_personal_files_outside_managed_trees_survive(self):
        additions = {'skills/mining-cad/scripts/__pycache__/other.cpython-314.pyc': b'cache',
                     'examples/notes.txt': b'notes', 'skills/my-skill/extra.py': b'local',
                     '.patch-'+'2'*32: b'left by an interrupted write'}
        populate(self.root, additions)
        self.assertUnchanged(self.root, dry_run=True)
        patcher.apply(self.root)
        populate(self.root/BACKUP, {'skills/mining-cad/scripts/notes.txt': b'backup note'})
        patcher.apply(self.root, restore=True)
        for name, data in additions.items():
            self.assertEqual((self.root/name).read_bytes(), data)
        self.assertEqual((self.root/BACKUP/'skills/mining-cad/scripts/notes.txt').read_bytes(), b'backup note')
        self.assertFalse((self.root/'skills/mining-cad/scripts/notes.txt').exists())

    def test_unknown_skill_file_blocks_recovery_and_restore(self):
        self.interrupt(False, 2)
        patcher.apply(self.complete)
        for root in (self.root, self.complete):
            with self.subTest(state=root.name):
                populate(root, {'skills/3dmine-control/runtime/extra.dll': b'personal'})
                for restore in (False, True):
                    self.assertUnchanged(root, restore=restore, rejected=True)
                    self.assertUnchanged(root, restore=restore, dry_run=True, rejected=True)

    def test_stage_at_release_root_even_during_restore_and_rollback(self):
        original = patcher.staging_file
        staged = []
        def observe(path):
            temp = original(path)
            self.assertEqual(temp.parent, self.root)
            staged.append(path.relative_to(self.root).as_posix())
            return temp
        with mock.patch.object(patcher, 'staging_file', side_effect=observe):
            patcher.apply(self.root)
            self.assertEqual(staged, [patcher.JOURNAL, DESK, MOVE, MANIFEST, patcher.JOURNAL])
            staged.clear()
            with mock.patch.object(patcher, 'verify', side_effect=[None, ValueError('post-check')]):
                with self.assertRaisesRegex(ValueError, 'post-check'):
                    patcher.apply(self.root, restore=True)
            self.assertEqual(staged, [patcher.JOURNAL, DESK, MANIFEST, MANIFEST, MOVE, DESK, patcher.JOURNAL])
            self.assertFalse(list(self.root.rglob('.patch-*')))
            patcher.apply(self.root, restore=True)

    def test_changed_or_missing_managed_files(self):
        for name in (DESK, OTHER, 'manage.py', '矿山模型工作台.exe',
                     'skills/3dmine-control/runtime/python.exe'):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(b'modified')
                self.assertUnchanged(self.root, rejected=True)
                path.unlink()
                self.assertUnchanged(self.root, rejected=True)
                path.write_bytes(original)

    def test_unknown_base_even_when_internal_hashes_match(self):
        path = self.root / MANIFEST
        path.write_bytes(path.read_bytes() + b' ')
        self.assertUnchanged(self.root, rejected=True)

    def test_modified_patch_or_payload(self):
        for path in (self.here / 'patch.json', self.here / 'payload' / DESK):
            with self.subTest(path=path.name):
                data = path.read_bytes()
                path.write_bytes(data + b' ')
                self.assertUnchanged(self.root, rejected=True)
                path.write_bytes(data)

    def test_corrupt_backup_blocks_restore(self):
        patcher.apply(self.root)
        for name in (DESK, MANIFEST):
            with self.subTest(name=name):
                path = self.root / BACKUP / name
                data = path.read_bytes()
                path.write_bytes(data + b' ')
                self.assertUnchanged(self.root, restore=True, rejected=True)
                path.write_bytes(data)

    def test_existing_unrelated_backup_is_never_replaced(self):
        populate(self.root / BACKUP, {DESK: b'someone else\'s backup'})
        self.assertUnchanged(self.root, rejected=True, dry_run=True)
        self.assertUnchanged(self.root, rejected=True)

    def test_busy_directory_blocks_update_and_restore(self):
        for restore in (False, True):
            with self.subTest(restore=restore):
                if restore:
                    patcher.apply(self.root)
                # Windows denies reads of the open delete-on-close lock.
                before = snapshot(self.root)
                with patcher.exclusive(self.root):
                    with self.assertRaises((ValueError, OSError)):
                        patcher.apply(self.root, restore)
                self.assertEqual(snapshot(self.root), before)

    def test_concurrent_edit_survives_rollback(self):
        root = self.root
        write = patcher.write
        original = (root / MANIFEST).read_bytes()

        def edit_after_write(path, data, expected):
            write(path, data, expected)
            if path == root / MANIFEST and data == self.expected[root]:
                (root / DESK).write_bytes(b'concurrent edit')

        with mock.patch.object(patcher, 'write', side_effect=edit_after_write):
            with self.assertRaises(ValueError):
                patcher.apply(root)
        self.assertEqual((root / DESK).read_bytes(), b'concurrent edit')
        self.assertEqual((root / BACKUP / DESK).read_bytes(), b'old desk')
        self.assertEqual((root / MANIFEST).read_bytes(), original)
        self.assertFalse((root / MOVE).exists())

    def test_local_edits_after_update_are_preserved(self):
        patcher.apply(self.root)
        for name in (DESK, MOVE, OTHER):
            with self.subTest(name=name):
                path = self.root / name
                data = path.read_bytes()
                path.write_bytes(b'user changes')
                self.assertUnchanged(self.root, restore=True, rejected=True)
                self.assertUnchanged(self.root, rejected=True)
                path.write_bytes(data)

    def test_busy_final_journal_retries_in_same_direction(self):
        root = self.root
        ledger = root / patcher.JOURNAL
        original = (root / MANIFEST).read_bytes()
        target = self.expected[root]
        write = patcher.write
        for restore, state, command in ((False, 'apply', 'Update.cmd'), (True, 'restore', 'Restore.cmd')):
            with self.subTest(restore=restore):
                pending = patcher.journal(original, target, state)

                def busy_on_finalize(path, data, expected):
                    if path == ledger and expected == pending:
                        raise PermissionError('file in use')
                    write(path, data, expected)

                with mock.patch.object(patcher, 'write', side_effect=busy_on_finalize):
                    with self.assertRaises(ValueError) as error:
                        patcher.apply(root, restore)
                self.assertIn(command, str(error.exception))
                self.assertIn('已还原' if restore else '已更新', str(error.exception))
                self.assertEqual(ledger.read_bytes(), pending)
                self.assertEqual((root / MANIFEST).read_bytes(), original if restore else target)
                self.assertEqual((root / DESK).read_bytes(), b'old desk' if restore else PAYLOAD[DESK])
                self.assertEqual((root / MOVE).exists(), not restore)
                patcher.apply(root, restore)
                self.assertEqual(patcher.read(ledger), None if restore else
                                 patcher.journal(original, target, 'installed'))
                self.assertUnchanged(root, restore=restore)

    def test_failed_manifest_commit_rolls_back_update_and_restore(self):
        root = self.root
        write = patcher.write
        for restore in (False, True):
            with self.subTest(restore=restore):
                if restore:
                    patcher.apply(root)
                before = snapshot(root)
                interrupted = False

                def fail_once(path, data, expected):
                    nonlocal interrupted
                    if path == root / MANIFEST and not interrupted:
                        interrupted = True
                        self.assertNotEqual((root / DESK).read_bytes(), before[DESK])
                        self.assertEqual((root / MOVE).exists(), not restore)
                        raise OSError('simulated disk error')
                    write(path, data, expected)

                with mock.patch.object(patcher, 'write', side_effect=fail_once):
                    with self.assertRaises(OSError):
                        patcher.apply(root, restore)
                self.assertTrue(interrupted)
                after = snapshot(root)
                if not restore:
                    # A validated backup can remain available for the retry.
                    after = {k: v for k, v in after.items()
                             if k != BACKUP and not k.startswith(BACKUP + '/')}
                self.assertEqual(after, before)



    def interrupt(self, restore, step):
        def terminate(root, before, after):
            changed = [name for name, data in after.items() if before[name] != data]
            for name in changed[:step]:
                patcher.write(root/name, after[name], before[name])
            raise OSError('abrupt termination')
        with mock.patch.object(patcher, 'transaction', side_effect=terminate):
            with self.assertRaises(OSError):
                patcher.apply(self.root, restore)
        self.assertTrue((self.root/patcher.JOURNAL).is_file())

    def test_partial_install_resume_and_return_to_base(self):
        original = (self.root/MANIFEST).read_bytes()
        for step, resume in ((1, False), (2, True), (3, True)):
            with self.subTest(after=step, resume=resume):
                self.interrupt(False, step)
                self.assertUnchanged(self.root, dry_run=True)
                self.assertUnchanged(self.root, restore=True, dry_run=True)
                if resume:
                    patcher.apply(self.root)
                    self.assertEqual((self.root/MANIFEST).read_bytes(), self.expected[self.root])
                    self.assertEqual((self.root/MOVE).read_bytes(), PAYLOAD[MOVE])
                patcher.apply(self.root, restore=True)
                self.assertEqual((self.root/MANIFEST).read_bytes(), original)
                self.assertFalse((self.root/MOVE).exists())
                self.assertFalse((self.root/patcher.JOURNAL).exists())

    def test_partial_restore_can_finish_or_return_to_updated_files(self):
        for step, again in ((1, False), (2, True), (3, False)):
            with self.subTest(after=step, reinstall=again):
                patcher.apply(self.root)
                self.interrupt(True, step)
                if again:
                    patcher.apply(self.root)
                    self.assertEqual((self.root/MOVE).read_bytes(), PAYLOAD[MOVE])
                patcher.apply(self.root, restore=True)
                self.assertEqual((self.root/DESK).read_bytes(), b'old desk')
                self.assertFalse((self.root/MOVE).exists())

    def test_unknown_bytes_block_both_recovery_directions(self):
        self.interrupt(False, 1)
        for name in (MOVE, DESK, OTHER, patcher.JOURNAL):
            with self.subTest(name=name):
                path = self.root/name
                original = patcher.read(path)
                path.write_bytes(b'locally changed')
                for rollback in (True, False):
                    self.assertUnchanged(self.root, restore=rollback, rejected=True)
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)

    def test_valid_backup_for_different_baseline_cannot_be_substituted(self):
        # Both distributions converge to the same target files.
        patcher.apply(self.root)
        archive = self.root/BACKUP
        first = json.loads((archive/MANIFEST).read_bytes())
        first['patch'] = '2.9.16-r1'
        raw = encode(first)
        (archive/MANIFEST).write_bytes(raw)
        with mock.patch.dict(patcher.BASES, {sha256(raw).hexdigest(): 'Portable'}):
            self.assertEqual(patcher.updated(raw, patcher.read_spec()), self.expected[self.root])
            self.assertUnchanged(self.root, restore=True, rejected=True)

    def test_last_moment_save_is_not_overwritten(self):
        for name, root in ((DESK, self.root), (MOVE, self.complete)):
            with self.subTest(name=name):
                dest = root/name
                def delayed_write(path, data, expected):
                    if path == dest:
                        def concurrent(_fd):
                            dest.write_bytes(b'personal file')
                        with mock.patch.object(patcher.os, 'fsync', side_effect=concurrent):
                            return original(path, data, expected)
                    return original(path, data, expected)
                original = patcher.write
                with mock.patch.object(patcher, 'write', side_effect=delayed_write):
                    with self.assertRaises(ValueError):
                        patcher.apply(root)
                self.assertEqual(dest.read_bytes(), b'personal file')
                self.assertFalse(list(root.rglob('.patch-*')))


if __name__ == '__main__':
    unittest.main()
