"""No browser, Tk window, saved preferences or existing project required."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mining_desk as fixture
import desk_api as A
import project_shelf as shelf


class RoadOwnership(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {k: tmp.name for k in
                         ('LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'HOME')})
        env.start()
        self.addCleanup(env.stop)
        self.work = Path(tmp.name)/'测试'
        self.source = fixture.Interface.prepare(self)
        self.desk = A.Desk(self.work, desktop=True)
        self.addCleanup(self.desk.close)
        self.call = self.desk.request
        for name in ('A', 'B'):
            self.call('project_create', dict(name=name))
        self.args = dict(name='路01', project='输入/测试.PM', owner='A',
                         workspace_id=self.desk.home()['workspace_id'])

    def build(self, **changes):
        return self.call('build_road', dict(self.args, **changes))

    def native(self, choose, **changes):
        window = Mock()
        fake = SimpleNamespace(Tk=lambda: window, filedialog=SimpleNamespace(askopenfilename=choose))
        with patch.dict(sys.modules, {'tkinter': fake}):
            result = self.call('choose_road', dict(self.args, **changes))
        window.destroy.assert_called_once()
        return result

    def test_valid_publish_verify_and_reopen(self):
        before = {p: p.read_bytes() for p in self.source.parent.iterdir()}
        result = self.build()
        self.assertTrue(result['ownership_verified'], result)
        self.assertEqual(result['owner'], 'A')
        self.assertEqual(result['workspace_id'], self.args['workspace_id'])
        self.assertEqual(Path(result['folder']), self.work/A.R.ROOT/'路01')
        self.assertEqual(result['station_count'], 3)
        A.R.verify(self.work, '路01', result['sha256'])
        second = A.Desk(self.work)
        self.addCleanup(second.close)
        self.assertEqual(shelf.road_owner(second.home(), '路01', result['sha256']), 'A')
        link = shelf.linkpath(self.work, 'road', '路01')
        saved = link.read_bytes()
        with self.assertRaisesRegex(ValueError, '更换'):
            self.build(owner='B')
        self.assertEqual(saved, link.read_bytes())
        self.assertEqual(before, {p: p.read_bytes() for p in self.source.parent.iterdir()})

    def test_scoped_name_workspace_owner_and_unlisted_conflicts(self):
        orphan = shelf.linkpath(self.work, 'road', '旧记录')
        orphan.parent.mkdir(parents=True, exist_ok=True)
        orphan.write_bytes(b'{}')
        hidden = self.work/A.R.ROOT/'旧目录'
        hidden.mkdir(parents=True)
        with patch.object(A.R, 'from_work') as build:
            for name in ('B', 'b', shelf.CLOUD, '旧记录', '旧目录'):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, '更换'):
                    self.build(name=name)
            for args in (dict(owner='不存在'), dict(owner='a'), dict(owner=''), dict(name='../bad'),
                         dict(workspace_id='0'*64), dict(workspace_id=None)):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    self.build(**args)
            build.assert_not_called()
        self.assertEqual(orphan.read_bytes(), b'{}')
        self.assertEqual(list((self.work/A.R.ROOT).iterdir()), [hidden])

    def test_hidden_member_conflict_and_ambiguous_catalog(self):
        home = self.desk.home()
        home['projects'][0]['members'] = ['子项目']
        with self.assertRaisesRegex(ValueError, '更换'):
            shelf.road_target(self.work, home, '子项目', 'A', home['workspace_id'])
        home['roads'] = [dict(name='路01', sha256='pin')]
        home['projects'][0]['roads'] = ['路01']
        self.assertEqual(shelf.road_owner(home, '路01', 'pin'), home['projects'][0]['name'])
        with self.assertRaises(ValueError):
            shelf.road_owner(home, '路01', 'other')
        home['projects'][1]['roads'] = ['路01']
        with self.assertRaises(ValueError):
            shelf.road_owner(home, '路01', 'pin')

    def test_native_cancel_and_create(self):
        self.assertTrue(self.native(lambda **kw: '')['cancelled'])
        self.assertFalse((self.work/A.R.ROOT/'路01').exists())
        result = self.native(lambda **kw: str(self.source))
        self.assertTrue(result['ownership_verified'], result)
        self.assertEqual(result['owner'], 'A')

    def test_native_recheck_after_selection(self):
        def claim(**kwargs):
            self.call('project_create', dict(name='路01'))
            return str(self.source)

        def switch(**kwargs):
            self.desk.work = self.work.parent/'另一个工作区'
            return str(self.source)

        with patch.object(A.R, 'build') as build:
            with self.assertRaisesRegex(ValueError, '更换'):
                self.native(lambda **kw: self.fail('name already taken'), name='B')
            with self.assertRaisesRegex(ValueError, '更换'):
                self.native(claim)
            with self.assertRaisesRegex(ValueError, '切换'):
                self.native(switch, name='路02')
            build.assert_not_called()

    def test_concurrent_claim_after_checks_is_preserved(self):
        original = A.R.from_work

        def claim(*args):
            self.call('project_create', dict(name='路01'))
            return original(*args)

        with patch.object(A.R, 'from_work', side_effect=claim):
            result = self.build()
        self.assertFalse(result['ownership_verified'])
        self.assertTrue(result['ownership_warning'])
        self.assertEqual(result['owner'], '路01')
        self.assertTrue((Path(result['folder'])/'road.json').is_file())
        self.assertFalse(shelf.linkpath(self.work, 'road', '路01').exists())

    def test_standalone_does_not_adopt_late_manual_project(self):
        original = A.R.from_work

        def claim(*args):
            self.call('project_create', dict(name='路01'))
            return original(*args)

        with patch.object(A.R, 'from_work', side_effect=claim):
            result = self.build(owner=None)
        self.assertFalse(result['ownership_verified'])
        self.assertIn('同名项目', result['ownership_warning'])
        self.assertTrue((Path(result['folder'])/'road.json').is_file())

    def test_other_exclusive_link_wins(self):
        original = shelf.attach

        def claim(work, home, args):
            original(work, home, dict(args, project='B'))
            return original(work, home, args)

        with patch.object(shelf, 'attach', side_effect=claim):
            result = self.build()
        self.assertFalse(result['ownership_verified'])
        self.assertTrue(result['ownership_warning'])
        self.assertEqual(result['owner'], 'B')
        self.assertEqual(shelf.road_owner(self.desk.home(), '路01', result['sha256']), 'B')

    def test_refresh_failure_after_publication(self):
        home = self.desk.home()
        with patch.object(self.desk, 'home', side_effect=[home, OSError('busy'), OSError('busy')]):
            result = self.build()
        self.assertFalse(result['ownership_verified'])
        self.assertTrue(result['ownership_warning'])
        self.assertIsNone(result['owner'])
        self.assertTrue((Path(result['folder'])/'road.json').is_file())

    def test_current_name_standalone_and_legacy(self):
        same = self.build(name='A')
        self.assertTrue(same['ownership_verified'], same)
        other = self.build(owner=None)
        self.assertTrue(other['ownership_verified'], other)
        self.assertEqual(other['owner'], '路01')
        legacy = self.call('build_road', dict(name='独立旧版', project=self.args['project']))
        self.assertNotIn('ownership_verified', legacy)
        self.assertEqual(shelf.road_owner(self.desk.home(), '独立旧版', legacy['sha256']), '独立旧版')


if __name__ == '__main__':
    unittest.main()
