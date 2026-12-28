"""Exercise shared project ownership and model integrity without project data."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT/'skills'/mod/'scripts'))
import desk_api as A
import project_shelf as shelf
import mine_scene


class ProjectShelf(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.desk = A.Desk(self.work, desktop=True)
        self.addCleanup(self.desk.close)
        self.call = self.desk.request

    def test_create_and_reopen(self):
        self.call('project_create', {'name': '示例 A'})
        groups = self.desk.home()['projects']
        item = next(g for g in groups if g['name'] == '示例 A')
        self.assertTrue(item['created'])
        self.assertEqual(item['sessions'], [])
        self.assertTrue(any(g['view'] == 'yunxiu' for g in groups))
        for name in ('示例 a', shelf.CLOUD, '../越界', 'one/two', '.hidden', ' abc'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.call('project_create', {'name': name})

    def test_first_use_creates_missing_workspace_only_on_explicit_create(self):
        for desktop in (True, False):
            with self.subTest(desktop=desktop):
                work = self.work / str(desktop) / '首个工作区'
                desk = A.Desk(work, desktop=desktop)
                self.addCleanup(desk.close)
                self.assertTrue(any(p['view']=='yunxiu' for p in desk.home()['projects']))
                for invalid in ('../越界', shelf.CLOUD):
                    with self.assertRaises(ValueError):
                        desk.request('project_create', {'name': invalid})
                self.assertFalse(work.parent.exists())
                desk.request('project_create', {'name': '第一座矿'})
                marker = work / shelf.ROOT / '第一座矿' / '项目入口.json'
                self.assertEqual(json.loads(marker.read_bytes()),
                                 {'name': '第一座矿', 'schema': 'desk-project/1'})
                other = A.Desk(work, desktop=not desktop)
                self.addCleanup(other.close)
                self.assertEqual(other.home()['projects'], desk.home()['projects'])
                before = marker.read_bytes()
                with self.assertRaises(ValueError):
                    other.request('project_create', {'name': '第一座矿'})
                self.assertEqual(marker.read_bytes(), before)

    def test_shared_catalog_and_isolated_native_commands(self):
        app = A.Desk(self.work)
        self.addCleanup(app.close)
        app.request('project_create', {'name': '侧栏示例'})
        self.assertEqual(app.home()['projects'], self.desk.home()['projects'])
        self.call('project_create', {'name': '桌面示例'})
        self.assertEqual(app.home()['projects'], self.desk.home()['projects'])
        self.assertEqual(sum(g['created'] for g in app.home()['projects']), 2)
        with self.assertRaises(ValueError):
            app.request('workspace', {})
        for desktop in (False, True):
            self.assertIn('id="overlayShell"', A.html(desktop=desktop))
        self.assertNotIn('id="overlayShell"', A.html(snapshot=dict(name='离线')))

    def test_chunked_data_and_point_counts(self):
        import gzip
        import base64
        app = A.Desk(self.work)
        self.addCleanup(app.close)
        with self.assertRaises(ValueError):
            app.request('project_transfer', dict(action='project_create', body={'name':'禁止'}))
        with self.assertRaises(ValueError):
            app.request('project_transfer', dict(key='x', offset=0))
        with self.assertRaises(ValueError):
            app.request('project_transfer', dict(action='case_data', body={'path':'x'}))
        with self.assertRaises(ValueError):
            app.request('project_transfer', dict(action='case_data', body=[]))
        req = dict(action='case_data', body={})
        raw = bytearray()
        while True:
            part = app.request('project_transfer', req)
            self.assertEqual(part['offset'], len(raw))
            raw.extend(base64.b64decode(part['base64'], validate=True))
            if len(raw) >= part['bytes']:
                break
            req = dict(key=part['key'], offset=len(raw))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), part['key'])
        self.assertEqual(json.loads(gzip.decompress(raw)), self.call('case_data', {}))
        self.call('new', dict(session='教学模型', demo=True))
        model = app.request('project_model', dict(project='教学模型', session='教学模型'))
        self.assertGreater(model['points'], 0)
        self.assertEqual(sum(len(g['paths']) for g in model['layers']), model['points']+model['lines'])

    def test_ownership_is_bound_to_source(self):
        self.call('project_create', {'name': '示例'})
        data = dict(sessions=[dict(session='井巷', source_sha256='a'*64)],
                    roads=[dict(name='路线', sha256='b'*64)])
        def refresh():
            data['projects'] = shelf.catalog(self.work, data)
            return next(g for g in data['projects'] if g['name'] == '示例')
        refresh()
        for kind, name, digit in (('mine', '井巷', 'a'), ('road', '路线', 'b')):
            args = dict(project='示例', kind=kind, name=name, pin=digit*64)
            with self.assertRaises(ValueError):
                shelf.attach(self.work, data, dict(args, pin='c'*64))
            shelf.attach(self.work, data, args)
            refresh()
        self.assertEqual(refresh()['sessions'], ['井巷'])
        self.assertEqual(refresh()['roads'], ['路线'])
        data['roads'][0]['sha256'] = 'c'*64
        self.assertFalse(refresh()['roads'])
        self.assertEqual(refresh()['sessions'], ['井巷'])

    def test_read_only_matching_scene(self):
        root = self.work/shelf.ROOT/'示例'
        root.mkdir(parents=True)
        row = dict(key='LINE', name='主线', g='L100', paths=[[[1, 2, 3], [2, 3, 4]]],
                   meshes=[], links=[1])
        raw = json.dumps(dict(rows=[row])).encode()
        model = root/'全矿模型.json'
        model.write_bytes(raw)
        meta = dict(schema='mine-scene/1', project=root.name,
                    files={model.name: hashlib.sha256(raw).hexdigest()})
        header = root/'项目.json'
        header.write_text(json.dumps(meta), encoding='utf8')
        g = next(p for p in self.desk.home()['projects'] if p['name'] == root.name)
        args = dict(project=root.name, manifest_sha256=g['manifest_sha256'])
        self.assertEqual(self.call('project_scene', args)['scene']['rows'], [row])
        model.write_bytes(raw+b' ')
        with self.assertRaises(ValueError):
            self.call('project_scene', args)
        model.write_bytes(raw)
        header.write_text(json.dumps(meta, indent=1), encoding='utf8')
        with self.assertRaises(ValueError):
            self.call('project_scene', args)
        with self.assertRaises(ValueError):
            self.call('project_scene', dict(args, project='../示例'))

    def test_reject_bad_geometry_and_wrong_segments(self):
        row = dict(key='LINE', name='主线', g='belt', paths=[[[1, 2, 3], [2, 3, 4]]], meshes=[])
        for rows in ([row, row], [dict(row, links=[1, 2])], [dict(row, key='__proto__')],
                     [dict(row, paths=[[[0, 0, 0], [1, 1, float('nan')]]])],
                     [dict(row, meshes=[[[[0, 0, 0]]*3, [[0, 1, 3]]]])]):
            with self.assertRaises(ValueError):
                mine_scene.validate(dict(rows=rows))


if __name__ == '__main__':
    unittest.main()
