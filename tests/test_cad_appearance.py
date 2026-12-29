"""Local CAD style persistence through the public workbench navigation route."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))

from desk_api import Desk
from desk_appearance import MAX_BYTES
import desk_navigation as nav
from mine_link import LinkError
import project_shelf


EMPTY = {'stamp': '', 'items': {}}
STYLES = {'巷道甲': dict(color='#a3BF02', opacity=5, width=1, wire=True, hidden=False, locked=True),
          '巷道乙': dict(opacity=100, width=6)}


def appearance(desk, spec, **changes):
    return desk.request('desk_nav', {'appearance': dict(spec, **changes)})


def init_writer(barrier):
    global writer_barrier
    writer_barrier = barrier


def competing_save(work, spec, width):
    with closing(Desk(work)) as desk:
        writer_barrier.wait(timeout=30)
        return appearance(desk, spec, items={'巷道甲': {'width': width}})


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in root.rglob('*')}


class CadAppearance(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.local = self.root / 'local'
        tmp = self.root / 'temp'
        for folder in (self.local, self.root / 'roam', tmp):
            folder.mkdir()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.local),
                                     APPDATA=str(self.root / 'roam'), TEMP=str(tmp),
                                     TMP=str(tmp), TMPDIR=str(tmp)))
        self.enterContext(patch.object(tempfile, 'tempdir', str(tmp)))
        self.desk = self.window('甲')
        self.spec = dict(workspace_id=self.desk.home()['workspace_id'], kind='mine', scope='练习方案')
        self.folder = nav.location(self.desk.work).parent / 'Appearance'
        self.assertTrue(self.folder.is_relative_to(self.local))

    def window(self, name):
        work = self.root / name / '教学工作区'
        if not work.exists():
            project = work / project_shelf.ROOT / '练习方案'
            project.mkdir(parents=True)
            record = dict(schema='desk-project/1', name=project.name)
            (project / '项目入口.json').write_text(json.dumps(record), encoding='utf8')
        return self.enterContext(closing(Desk(work)))

    def save(self, items=STYLES, stamp=''):
        return appearance(self.desk, self.spec, stamp=stamp, items=items)

    def test_reads_and_saves_leave_project_and_navigation_unchanged(self):
        before = snapshot(self.desk.work)
        local = snapshot(self.local)
        self.assertEqual(appearance(self.desk, self.spec), EMPTY)
        self.assertEqual(snapshot(self.local), local)
        view = dict(project='练习方案', page='about', item='')
        page = self.desk.request('desk_nav', dict(view=view))
        saved = self.save()
        self.assertRegex(saved['stamp'], r'^[0-9a-f]{32}$')
        self.assertEqual(saved['items'], STYLES)
        local = snapshot(self.local)
        self.assertEqual(appearance(self.window('甲'), self.spec), saved)
        self.assertEqual(self.desk.request('desk_nav', {}), page)
        self.assertEqual(snapshot(self.local), local)
        self.assertEqual(snapshot(self.desk.work), before)

    def test_same_named_workspaces_reject_foreign_reads_and_drafts(self):
        other = self.window('乙')
        other_id = other.request('home', {})['workspace_id']
        self.assertNotEqual(other_id, self.spec['workspace_id'])
        self.assertEqual(self.window('甲').home()['workspace_id'], self.spec['workspace_id'])
        first = self.save()
        second = dict(self.spec, workspace_id=other_id)
        self.assertEqual(appearance(other, second), EMPTY)
        for data in ({}, dict(stamp='', items=STYLES), dict(stamp=first['stamp'], items={})):
            with self.assertRaises(LinkError):
                appearance(other, self.spec, **data)
        saved = appearance(other, second, stamp='', items={'巷道乙': {'wire': True}})
        self.assertEqual(appearance(other, second), saved)
        self.assertEqual(appearance(self.desk, self.spec), first)

    def test_model_kind_and_scope_are_independent(self):
        first = self.save()
        for kind in ('road', 'case', 'overlay', 'report', 'bundle'):
            with self.subTest(kind=kind):
                self.assertEqual(appearance(self.desk, self.spec, kind=kind), EMPTY)
                appearance(self.desk, self.spec, kind=kind, stamp='', items=STYLES)
        self.assertEqual(appearance(self.desk, self.spec, scope='练习方案二'), EMPTY)
        self.assertEqual(appearance(self.desk, self.spec), first)

    def test_noop_keeps_stamp_and_does_not_rewrite_record(self):
        self.assertEqual(self.save({}), EMPTY)
        self.assertFalse(list(self.folder.glob('*.json')))
        saved = self.save()
        before = snapshot(self.folder)
        self.assertEqual(self.save(dict(reversed(STYLES.items())), saved['stamp']), saved)
        self.assertEqual(snapshot(self.folder), before)

    def test_clear_preserves_version_and_stale_saves_fail_even_for_equal_values(self):
        first = self.save()
        cleared = self.save({}, first['stamp'])
        self.assertEqual(cleared['items'], {})
        self.assertNotIn(cleared['stamp'], ('', first['stamp']))
        for stamp in ('', first['stamp']):
            for items in ({}, STYLES):
                with self.assertRaises(LinkError):
                    self.save(items, stamp)
        self.assertEqual(appearance(self.desk, self.spec), cleared)

    def test_empty_lock_after_interrupted_initialization(self):
        self.folder.mkdir(parents=True)
        lock = self.folder / 'lock.dat'
        lock.touch()
        inode = lock.stat().st_ino
        saved = self.save()
        self.assertEqual(lock.stat().st_ino, inode)
        self.assertEqual(appearance(self.desk, self.spec), saved)

    def test_two_processes_saving_one_revision_have_one_winner(self):
        # Independent processes exercise the file lock as well as the stamp check.
        spec = dict(self.spec, stamp=self.save()['stamp'])
        ctx = multiprocessing.get_context('spawn')
        gate = ctx.Barrier(2)
        winners = []
        with ProcessPoolExecutor(2, mp_context=ctx, initializer=init_writer, initargs=(gate,)) as pool:
            jobs = [pool.submit(competing_save, self.desk.work, spec, width) for width in (2, 3)]
            for width, job in zip((2, 3), jobs):
                try:
                    result = job.result(timeout=45)
                except LinkError as exc:
                    self.assertIn('另一窗口', str(exc))
                else:
                    self.assertEqual(result['items'], {'巷道甲': {'width': width}})
                    winners.append(result)
        self.assertEqual(len(winners), 1)
        self.assertNotEqual(winners[0]['stamp'], spec['stamp'])
        self.assertEqual(appearance(self.desk, self.spec), winners[0])

    def test_reject_malformed_requests(self):
        bad_specs = [None, [], {}, dict(self.spec, stamp=''), dict(self.spec, items={}),
                     dict(self.spec, path='extra.json'), dict(self.spec, workspace_id=None)]
        for field, values in [('kind', ([], None, 'unknown')), ('scope', ('', ' ', 1, 'a\nb', 'x'*769))]:
            bad_specs.extend(dict(self.spec, **{field: v}) for v in values)
        for spec in bad_specs:
            with self.subTest(spec=spec), self.assertRaises(LinkError):
                self.desk.request('desk_nav', {'appearance': spec})
        with self.assertRaises(LinkError):
            self.desk.request('desk_nav', dict(appearance=self.spec, tabs={}))
        for stamp in (None, 0, [], 'z'*32, '0'*31, '0'*33):
            with self.subTest(stamp=stamp), self.assertRaises(LinkError):
                self.save(stamp=stamp)
        self.assertEqual(appearance(self.desk, self.spec), EMPTY)

    def test_reject_bad_style_fields_types_and_bounds(self):
        invalid = dict(color=['#abc', 'ff0000', '#abcdef00', 123],
                       opacity=[4, 101, 80.0, '80'], width=[0, 7, True, 1.0],
                       hidden=[1], locked=['false'], wire=[None], geometry=[{}])
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(LinkError):
                    self.save({'巷道甲': {field: value}})
        for key in ('', ' ', 'a\nb', 'x'*521, '__proto__', 'constructor', 'prototype'):
            with self.subTest(key=key), self.assertRaises(LinkError):
                self.save({key: {'hidden': True}})
        for items in (None, [], {'a': []}, {'a': {}}, {str(i): {'width': 1} for i in range(6001)}):
            with self.assertRaises(LinkError):
                self.save(items)
        self.assertEqual(appearance(self.desk, self.spec), EMPTY)

    def test_failed_flush_removes_only_the_incomplete_temporary_record(self):
        previous = self.save()
        with patch.object(nav.os, 'fsync', side_effect=OSError('simulated disk failure')):
            with self.assertRaises(OSError):
                self.save({'甲': {'locked': True}}, previous['stamp'])
        self.assertEqual(list(self.folder.glob('nav-*.tmp')), [])
        self.assertEqual(appearance(self.desk, self.spec), previous)
        existing = self.folder / ('nav-' + 'a' * 32 + '.tmp')
        existing.write_bytes(b'other operation')
        with patch.object(nav.uuid, 'uuid4') as name:
            name.return_value.hex = 'a' * 32
            with self.assertRaises(FileExistsError):
                self.save({'甲': {'wire': True}}, previous['stamp'])
        self.assertEqual(existing.read_bytes(), b'other operation')
        self.assertEqual(appearance(self.desk, self.spec), previous)

    def test_serialized_size_limit_is_in_utf8_bytes(self):
        # A valid record may be much larger than a navigation page (8 KiB).
        items = {str(i) + '矿'*500: {'width': 1} for i in range(690)}
        saved = self.save(items)
        path, = self.folder.glob('*.json')
        self.assertGreater(path.stat().st_size, MAX_BYTES * .99)
        self.assertEqual(appearance(self.desk, self.spec), saved)
        oversized = dict(items)
        oversized.update({str(i) + '矿'*500: {'width': 1} for i in range(690, 700)})
        raw = json.dumps(oversized, ensure_ascii=False)
        self.assertLess(len(raw), MAX_BYTES)
        self.assertGreater(len(raw.encode()), MAX_BYTES)
        with self.assertRaises(LinkError):
            self.save(oversized, saved['stamp'])
        self.assertEqual(appearance(self.desk, self.spec), saved)
        self.assertEqual(self.save(STYLES, saved['stamp'])['items'], STYLES)

    def test_damaged_or_oversize_record_is_never_silently_replaced(self):
        saved = self.save()
        path, = self.folder.glob('*.json')
        raw = path.read_bytes()
        cases = dict(truncated=raw[:-1], empty=b'', invalid_utf8=b'\xff',
                     extra=json.dumps(dict(saved, path='bad')).encode(),
                     invalid_stamp=json.dumps(dict(saved, stamp='bad')).encode(),
                     invalid_style=json.dumps(dict(saved, items={'a': {'wire': 1}})).encode(),
                     duplicate=(b'{"stamp":"' + saved['stamp'].encode() +
                                b'","items":{"a":{"wire":false,"wire":true}}}'),
                     oversize=raw.ljust(MAX_BYTES+1))
        for reason, data in cases.items():
            with self.subTest(reason=reason):
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    appearance(self.desk, self.spec)
                for stamp in ('', saved['stamp']):
                    with self.assertRaises(ValueError):
                        self.save({}, stamp)
                self.assertEqual(path.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
