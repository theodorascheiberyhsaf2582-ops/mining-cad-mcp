"""Project navigation and native reads on generated in-memory line work."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/mining-cad/scripts'))
import desk_api
import desk_navigation as nav
import native_geometry as geometry
import project_modules as modules
import project_shelf as shelf


def sample(folder, index, standard=False):
    """Produce an independent native model with one synthetic polyline."""
    key = 'Layer' + str(index)
    line = geometry.String(key, ((0., 0., 0.), (10., float(index), 1.), (20., 5., 3.)))
    model = geometry.Model([line], [], {key: (128, 180, 240)}, [])
    files = geometry._render(model)
    if standard:
        target = folder / '3DMine'
        target.mkdir()
        for name, data in files.items():
            (target / name).write_bytes(data)
        summary = geometry._summary('0' * 64, model, files)
        (target / 'manifest.json').write_bytes(geometry._manifest(summary))
        return
    path = folder / 'sample.3dp'
    data = files['geometry.3dp']
    path.write_bytes(data)
    layer = dict(layer=key, group='测试分组', label=key, visible=False, color='#4080C0')
    source = dict(file=path.name, sha256=hashlib.sha256(data).hexdigest(), layers=[layer])
    manifest = dict(schema='desk-module/1', id=modules.MODULES[index][0], sources=[source],
                    views=[dict(name='检查视图', layers=[key])])
    (folder / modules.CONFIG).write_text(json.dumps(manifest), encoding='utf8')


class Modules(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        prefs = patch.dict(os.environ, {'LOCALAPPDATA': str(self.root / 'prefs')})
        prefs.start()
        self.addCleanup(prefs.stop)
        self.work = self.root / 'work'
        self.app = desk_api.Desk(self.work, desktop=True)
        self.addCleanup(self.app.close)
        self.req = self.app.request
        self.req('project_create', {'name': '甲'})
        self.project = self.work / shelf.ROOT / '甲'

    def test_independent_native_sources_and_legacy_manifest(self):
        for i, (_, folder) in enumerate(modules.MODULES):
            sample(self.project / folder, i, standard=(i == 6))
        body = dict(project='甲', session=None)
        with patch.object(modules, '_part', wraps=modules._part) as read:
            for i, (key, _) in enumerate(modules.MODULES):
                read.reset_mock()
                one = self.req('project_model', dict(body, module=key))
                self.assertEqual([row['module'] for row in one['layers']], [key])
                self.assertEqual(read.call_count, int(i != 6))
                if i != 6:
                    row = one['layers'][0]
                    self.assertEqual((row['group'], row['color'], row['visible']), ('测试分组', '#4080C0', False))
                    self.assertEqual(one['modules'][0]['views'][0]['name'], '检查视图')
        all_layers = self.req('project_model', body)['layers']
        self.assertEqual([row['module'] for row in all_layers], list(modules.NAMES))
        with self.assertRaises(ValueError):
            self.req('project_model', dict(body, module='../bad'))

    def test_bad_digest_does_not_affect_other_module(self):
        sample(self.project / '地质', 0)
        sample(self.project / '采场', 1)
        (self.project / '采场/sample.3dp').write_bytes(b'invalid')
        body = dict(project='甲', session=None)
        self.assertEqual(self.req('project_model', dict(body, module='geology'))['lines'], 1)
        for args in (body, dict(body, module='pit')):
            with self.assertRaises(ValueError):
                self.req('project_model', args)

    def test_side_panel_transfer_and_preferences(self):
        self.req('project_create', {'name': '乙'})
        self.assertEqual(len(nav.TABS), 18)
        self.assertIn('network', nav.TABS)
        self.assertIn('mine', nav.TABS)
        tabs = dict(show=['network', 'mine'], hide=['m-pit'])
        self.req('desk_nav', dict(project='甲', tabs=tabs))
        view = dict(project='甲', page='m-geology', item='')
        self.req('desk_nav', dict(view=view))
        other = desk_api.Desk(self.work)
        self.addCleanup(other.close)
        self.assertEqual(other.request('desk_nav', {})['view'], view)
        rows = {g['name']: g.get('tabs') for g in other.home()['projects']}
        self.assertEqual(rows['甲'], tabs)
        self.assertIsNone(rows['乙'])
        self.assertFalse(nav.preferences(self.root / 'other', '甲'))
        self.assertFalse(list(self.work.rglob('Tabs')))
        for invalid in [['about'], ['../bad'], ['mine', 'mine'], ['m-pit']]:
            with self.assertRaises(ValueError):
                self.req('desk_nav', dict(project='甲', tabs=dict(show=invalid, hide=['m-pit'])))
        sample(self.project / '地质', 0)
        args = dict(project='甲', session=None, module='geology')
        part = other.request('project_transfer', dict(action='project_model', body=args))
        data = json.loads(gzip.decompress(base64.b64decode(part['base64'])))
        self.assertEqual(data['layers'][0]['module'], 'geology')


if __name__ == '__main__':
    unittest.main()
