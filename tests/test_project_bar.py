"""Project bar preferences use disposable local profiles and synthetic workspaces."""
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
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))
from desk_api import Desk
import desk_navigation as nav
import project_shelf as shelf


EMPTY = dict(stamp='', pinned=[], hidden=[])


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in root.rglob('*')}


def start_writer(barrier):
    global gate
    gate = barrier


def compete(work, spec, project):
    with closing(Desk(work)) as desk:
        # Both windows must have read the original stamp before either submits.
        home = desk.home()
        gate.wait(timeout=20)
        with patch.object(desk, 'home', return_value=home):
            return desk.request('desk_nav', dict(project_bar=dict(spec, pinned=[project])))


class ProjectBar(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.local = self.root / 'local'
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.local),
                                     APPDATA=str(self.root / 'roam')))
        self.desk = self.window('甲')
        self.scope = self.desk.home()['workspace_id']
        self.spec = dict(EMPTY, workspace_id=self.scope)
        self.path = self.local / 'MiningCAD' / 'Navigation' / 'ProjectBar' / (self.scope + '.json')

    def window(self, owner):
        work = self.root / owner / '工作区'
        if not work.exists():
            for name in ('北矿', '南矿', '东矿'):
                project = work / shelf.ROOT / name
                project.mkdir(parents=True)
                (project / '项目入口.json').write_text(
                    json.dumps(dict(schema='desk-project/1', name=name)), encoding='utf8')
        return self.enterContext(closing(Desk(work)))

    def save(self, **changes):
        return self.desk.request('desk_nav', dict(project_bar=dict(self.spec, **changes)))

    def test_empty_and_uninitialized_are_read_only(self):
        before = snapshot(self.root)
        self.assertEqual(self.desk.home()['project_bar'], EMPTY)
        self.assertEqual(self.save(), EMPTY)
        with closing(Desk(self.root / '空白')) as blank:
            home = blank.request('home', {})
            self.assertEqual(home['project_bar'], EMPTY)
            spec = dict(EMPTY, workspace_id=home['workspace_id'])
            self.assertEqual(blank.request('desk_nav', dict(project_bar=spec)), EMPTY)
        self.assertEqual(snapshot(self.root), before)

    def test_order_reopen_reorder_and_leave_other_settings_untouched(self):
        view = self.desk.request('desk_nav', dict(view=dict(project='北矿', page='about', item='')))
        self.desk.request('desk_nav', dict(project='北矿', tabs=dict(show=['mine'], hide=['road'])))
        before = snapshot(self.desk.work)
        tabs = self.desk.home()['projects']
        settings = snapshot(self.path.parent.parent / 'Tabs')
        first = self.save(pinned=['南矿', '北矿'], hidden=[shelf.CLOUD, '东矿'])
        self.assertRegex(first['stamp'], '^[0-9a-f]{32}$')
        self.assertEqual(first['pinned'], ['南矿', '北矿'])
        self.assertEqual(first['hidden'], [shelf.CLOUD, '东矿'])
        self.assertEqual(json.loads(self.path.read_bytes()), first)
        self.assertEqual(self.window('甲').home()['project_bar'], first)
        local = snapshot(self.local)
        self.assertEqual(self.save(**first), first)
        self.assertEqual(snapshot(self.local), local)
        changed = self.save(**dict(first, pinned=['北矿', '南矿']))
        self.assertNotEqual(changed['stamp'], first['stamp'])
        self.assertEqual(changed['pinned'], ['北矿', '南矿'])
        self.assertEqual(self.desk.request('desk_nav', {}), view)
        self.assertEqual(self.desk.home()['projects'], tabs)
        self.assertEqual(snapshot(self.path.parent.parent / 'Tabs'), settings)
        self.assertEqual(snapshot(self.desk.work), before)

    def test_user_and_workspace_isolation(self):
        saved = self.save(pinned=['南矿'])
        other = self.window('乙')
        second = other.home()
        self.assertEqual(second['project_bar'], EMPTY)
        with self.assertRaisesRegex(ValueError, '工作区'):
            other.request('desk_nav', dict(project_bar=dict(self.spec, pinned=['东矿'])))
        updated = other.request('desk_nav', dict(project_bar=dict(
            EMPTY, workspace_id=second['workspace_id'], hidden=['北矿'])))
        with patch.dict(os.environ, LOCALAPPDATA=str(self.root / 'other')):
            self.assertEqual(self.desk.home()['project_bar'], EMPTY)
            self.save(hidden=['南矿'])
        self.assertEqual(self.desk.home()['project_bar'], saved)
        self.assertEqual(other.home()['project_bar'], updated)

    def test_clear_retains_new_version_and_rejects_stale_noop(self):
        first = self.save(pinned=['东矿'], hidden=['北矿'])
        cleared = self.save(stamp=first['stamp'])
        self.assertNotIn(cleared['stamp'], ('', first['stamp']))
        self.assertEqual(cleared, dict(EMPTY, stamp=cleared['stamp']))
        for stamp in ('', first['stamp']):
            for names in ([], ['北矿']):
                with self.assertRaisesRegex(ValueError, '另一窗口'):
                    self.save(stamp=stamp, hidden=names)
        self.assertEqual(self.desk.home()['project_bar'], cleared)

    def test_absent_names_do_not_leak_or_disappear_on_unrelated_saves(self):
        first = self.save(pinned=['北矿', '南矿'], hidden=['东矿'])
        with patch.object(shelf, 'catalog', return_value=[dict(name='南矿'), dict(name=shelf.CLOUD)]):
            self.assertEqual(self.desk.home()['project_bar'],
                             dict(first, pinned=['南矿'], hidden=[]))
            with self.assertRaisesRegex(ValueError, '项目列表'):
                self.save(**first)
            changed = self.save(stamp=first['stamp'], pinned=[shelf.CLOUD], hidden=['南矿'])
            self.assertEqual(changed, dict(stamp=changed['stamp'], pinned=[shelf.CLOUD], hidden=['南矿']))
        self.assertEqual(self.desk.home()['project_bar'],
                         dict(changed, pinned=['北矿', shelf.CLOUD], hidden=['东矿', '南矿']))

    def test_conflicting_processes_only_one_commit(self):
        spec = dict(self.spec, stamp=self.save(hidden=['东矿'])['stamp'])
        ctx = multiprocessing.get_context('spawn')
        winners = []
        with ProcessPoolExecutor(2, mp_context=ctx, initializer=start_writer,
                                 initargs=(ctx.Barrier(2),)) as pool:
            jobs = [pool.submit(compete, self.desk.work, spec, n) for n in ('南矿', '北矿')]
            for job in jobs:
                try:
                    winners.append(job.result(timeout=30))
                except ValueError as exc:
                    self.assertIn('另一窗口', str(exc))
        self.assertEqual(winners, [self.desk.home()['project_bar']])
        self.assertNotEqual(winners[0]['stamp'], spec['stamp'])

    def test_invalid_requests_and_conflicts(self):
        for value in (None, [], {}, dict(self.spec, path='other.json'), dict(self.spec, workspace_id=None)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.desk.request('desk_nav', dict(project_bar=value))
        with self.assertRaises(ValueError):
            self.desk.request('desk_nav', dict(project_bar=self.spec, view={}))
        for stamp in (None, [], 0, 'x'*32, 'a'*31, 'a'*33):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.save(stamp=stamp)
        for values in ('南矿', None, {}, [[]], [1], [''], ['错矿'], ['../南矿'], ['南矿\\北矿'],
                       ['a'*81], ['\ud800'], ['南矿', '南矿']):
            for key in nav.BAR_LISTS:
                with self.subTest(key=key, values=values), self.assertRaises(ValueError):
                    self.save(**{key: values})
        with self.assertRaisesRegex(ValueError, '同时'):
            self.save(pinned=['南矿'], hidden=['南矿'])
        self.assertFalse(self.local.exists())

    def test_count_and_encoded_byte_limits(self):
        names = [str(i).zfill(3) + '矿'*77 for i in range(260)]
        with patch.object(shelf, 'catalog', return_value=[dict(name=n) for n in names]):
            first = self.save(pinned=names[:257])
            self.assertGreater(self.path.stat().st_size, nav.BAR_BYTES * .98)
            with self.assertRaisesRegex(ValueError, '60 KiB'):
                self.save(stamp=first['stamp'], pinned=names)
            with self.assertRaisesRegex(ValueError, '512'):
                self.save(stamp=first['stamp'], pinned=names, hidden=names)
            self.assertEqual(self.desk.home()['project_bar'], first)

    def test_corrupt_data_is_flagged_and_preserved(self):
        first = self.save(hidden=['东矿'])
        raw = self.path.read_bytes()
        cases = [b'', b'\xff', raw[:-1], raw.ljust(nav.BAR_BYTES+1), b'{"stamp":"",' + raw[1:],
                 b'[' * 1500 + b']' * 1500]
        cases.extend(json.dumps(dict(first, **change)).encode() for change in (
            dict(pinned=['东矿']), dict(hidden=['../北矿']), dict(stamp=''), dict(extra=True),
            dict(pinned=[{}]), dict(hidden=['北矿', '北矿']), dict(pinned=['\ud800'])))
        for i, data in enumerate(cases):
            with self.subTest(case=i):
                self.path.write_bytes(data)
                home = self.desk.home()
                self.assertEqual(home['project_bar'], dict(EMPTY, invalid=True))
                self.assertTrue(home['projects'])
                for stamp in ('', first['stamp']):
                    with self.assertRaisesRegex(ValueError, '损坏'):
                        self.save(stamp=stamp)
                self.assertEqual(self.path.read_bytes(), data)

    def test_hard_linked_preference_is_never_used(self):
        first = self.save(pinned=['南矿'])
        other = self.root / 'original.json'
        try:
            other.hardlink_to(self.path)
        except PermissionError:
            self.skipTest('当前环境禁止创建硬链接')
        self.assertEqual(self.desk.home()['project_bar'], dict(EMPTY, invalid=True))
        with self.assertRaises(ValueError):
            self.save(stamp=first['stamp'])
        self.assertTrue(self.path.samefile(other))
        self.assertEqual(json.loads(other.read_bytes()), first)

    def test_failed_commit_keeps_last_good_record(self):
        first = self.save(pinned=['北矿'])
        with patch.object(nav.os, 'fsync', side_effect=OSError('flush failed')):
            with self.assertRaises(OSError):
                self.save(stamp=first['stamp'])
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])
        self.assertEqual(self.desk.home()['project_bar'], first)


if __name__ == '__main__':
    unittest.main()
