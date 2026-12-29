"""Real H-native report previews in a disposable, offline Linxi teaching workspace."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT/'skills'/mod/'scripts'))

import desk_api
import desk_linxi
import desk_studies
import native_project
import project_shelf
import report_chain
import sync_store as S


class NativeStage(unittest.TestCase):
    name = '林溪教学阶段'

    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.enterClassContext(patch.dict(os.environ, {k: str(root) for k in
                              ('LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE')}))
        cls.enterClassContext(patch.object(tempfile, 'tempdir', str(root)))
        cls.enterClassContext(patch.object(native_project, 'open_model', side_effect=AssertionError))
        cls.fixture = root/'fixture'
        sample = desk_linxi.create(cls.fixture)
        args = dict(project=cls.name, report=sample['combined'], combined=True, basic=True)
        plan = report_chain.preview(cls.fixture, **args)
        built = report_chain.build(cls.fixture, dict(args, input_sha256=plan['input_sha256']))
        # Fixture generation invokes the library's h_grid.py validator. Preview must launch nothing.
        cls.enterClassContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected launch')))
        cls.key = built['record']
        cls.report = built['report']
        if cls.report['stage'] != 'native_ready' or cls.report['teaching'] is not True:
            raise AssertionError((cls.report['stage'], cls.report['teaching'], cls.report['step_status']))

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory(dir=self.fixture.parent))
        self.work = shutil.copytree(self.fixture, Path(folder)/'work')
        self.project = self.work/self.name
        self.native = native_project._target(self.project)
        self.index = report_chain.shelf(self.work)/self.key
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)
        self.enterContext(patch.object(native_project, 'prepare', side_effect=AssertionError))
        self.enterContext(patch.object(report_chain, 'build', side_effect=AssertionError))
        self.enterContext(patch.object(S, 'status', side_effect=AssertionError))

    def selection(self):
        home = self.desk.home()
        group = next(g for g in home['projects'] if g['name'] == self.name)
        brief = group['brief']
        return group, dict(workspace_id=home['workspace_id'], project=self.name, stage=self.name,
                           stamp=brief['stamp'])

    def preview(self, body):
        return self.desk.request('desk_nav', dict(stage_preview=body))

    def test_native_preview_has_only_verified_geometry_and_counts(self):
        self.assertFalse((self.work/project_shelf.ROOT/self.name).exists())
        group, body = self.selection()
        self.assertIs(group['brief'].get('native'), True)
        self.assertEqual(body['stamp'], S.M.digest(desk_studies.record(self.work, self.key)))
        before = {p: p.stat().st_mtime_ns for p in self.work.rglob('*') if p.is_file()}
        result = self.preview(body)
        self.assertEqual(result['modelStamp'], 'native:'+body['stamp'])
        self.assertNotIn(str(self.work), json.dumps(result, ensure_ascii=False).replace('\\\\', '\\'))
        self.assertEqual(result['review']['tasks'], self.report['tasks'])
        model = result['model']
        self.assertIs(model['native'], True)
        self.assertTrue(model['layers'])
        points = lines = meshes = 0
        for layer in model['layers']:
            self.assertFalse({'object', 'properties', 'meta', 'label', 'displayName', 'notes'} & layer.keys())
            self.assertTrue(layer['layer'])
            points += sum(len(path) == 1 for _, path in layer['paths'])
            lines += sum(len(path) > 1 for _, path in layer['paths'])
            meshes += len(layer['solids'])
        self.assertGreater(points+lines+meshes, 0)
        self.assertEqual((model['points'], model['lines'], model['meshes']), (points, lines, meshes))
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.work.rglob('*') if p.is_file()})

    def test_changed_handoff_native_file_or_digest_fails_closed_and_preserves_review(self):
        _, body = self.selection()
        for path in (self.project/'index.html', self.native/'overview'/'geometry.3dp', self.index):
            original = path.read_bytes()
            try:
                if path == self.index:
                    S.write(path, dict(desk_studies.record(self.work, self.key), native_sha256='1'*64))
                    _, body = self.selection()
                else:
                    path.write_bytes(original+b'changed')
                with self.subTest(file=path.name):
                    result = self.preview(body)
                    self.assertIsNone(result['model'])
                    self.assertIs(result.get('unavailable'), True)
                    self.assertEqual(result['review']['tasks'], self.report['tasks'])
                    self.assertEqual(result['review']['urgent'], self.report['urgent'])
                    self.assertNotIn(str(self.work), json.dumps(result, ensure_ascii=False).replace('\\\\', '\\'))
            finally:
                path.write_bytes(original)

    def test_nonready_or_unpinned_native_never_opens(self):
        original = desk_studies.record(self.work, self.key)
        with patch.object(native_project, 'verify', side_effect=AssertionError):
            for change in (dict(stage='native_pending'), dict(native_sha256=None)):
                S.write(self.index, dict(original, **change))
                group, body = self.selection()
                self.assertFalse(group['brief'].get('native'))
                result = self.preview(body)
                self.assertIsNone(result['model'])
                self.assertEqual(result['modelStamp'], '')

    def test_hidden_full_suppresses_native_and_existing_bundle_wins(self):
        with patch.object(native_project, 'verify', side_effect=AssertionError):
            self.desk.request('desk_nav', dict(project=self.name, tabs=dict(show=[], hide=['full'])))
            _, body = self.selection()
            hidden = self.preview(body)
            self.assertIsNone(hidden['model'])
            self.assertEqual(hidden['modelStamp'], '')
            self.assertEqual(hidden['review']['tasks'], self.report['tasks'])
            self.desk.request('desk_nav', dict(project=self.name, tabs=dict(show=['full'], hide=[])))
            shutil.copytree(self.native/'design', self.work/project_shelf.ROOT/self.name/'3DMine')
            group, body = self.selection()
            self.assertEqual(group['view'], 'bundle')
            result = self.preview(body)
            self.assertEqual(result['modelStamp'], group['modelStamp'])
            self.assertFalse(result['model'].get('native'))
            self.assertTrue(result['model']['layers'])


if __name__ == '__main__':
    unittest.main()
