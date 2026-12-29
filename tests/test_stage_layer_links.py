"""Only the recorded, current drift session can be reached through a report bundle."""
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
import project_shelf as shelf
import report_chain
import mine_link as L
import sync_store as S


class StageLayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.enterClassContext(patch.dict(os.environ, {k: str(root) for k in
                              ('LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP', 'TMPDIR')}))
        cls.enterClassContext(patch.object(tempfile, 'tempdir', str(root)))
        vent = L.mod('vent_bridge')
        cls.enterClassContext(patch.object(vent, 'template', side_effect=vent.VError('offline')))
        cls.enterClassContext(patch.object(L.mod('drift_solid'), '_engine', return_value=(None, 'offline')))
        work = cls.work = root/'work'
        sample = desk_linxi.create(work)
        args = dict(project='井巷阶段', report=sample['combined'], combined=True, drifts=sample['drifts'],
                    systems=sample['systems'], vent_settings=sample['vent_settings'], batch='批次')
        plan = report_chain.preview(work, **args)
        result = report_chain.build(work, dict(args, input_sha256=plan['input_sha256']))
        # Without a VSM template the wizard stops at the batch. Create its real,
        # unedited session separately and supply the same index fields as the wizard.
        cls.ref = S.create(work, '原版', batch=args['batch'], expected_sha256=result['linked']['sha256'])
        cls.path = report_chain.shelf(work)/result['record']
        cls.h = dict(desk_studies.record(work, result['record']), session='原版',
                     revision=cls.ref['revision'], requested='session', reached='session')
        S.write(cls.path, cls.h)
        cls.base = work/shelf.ROOT/args['project']
        native = L.native_project._target(work/args['project'])/'drifts'
        shutil.copytree(native, cls.base/'3DMine')
        # Even an identical copy in a named module must carry no navigation hints.
        shutil.copytree(native, cls.base/'地质'/'3DMine')
        cls.app = desk_api.Desk(work)
        cls.addClassCleanup(cls.app.close)

    def model(self, project='井巷阶段', **kwargs):
        return self.app.request('project_model', dict(project=project, session=None, **kwargs))

    def assert_read_only(self, model):
        self.assertTrue(model['layers'])
        self.assertNotIn('sessionName', model)
        self.assertNotIn('sessionRevision', model)
        for row in model['layers']:
            self.assertFalse({'displayName', 'displayGroup', 'airwayIds'} & row.keys())

    def assert_links(self, model):
        self.assertEqual((model['sessionName'], model['sessionRevision']), ('原版', self.ref['revision']))
        rows = {x['layer']: x for x in model['layers'] if 'airwayIds' in x}
        self.assertEqual(len(rows), 15)
        for key, role in [('ACCESS', '巷道中心线'), ('UG_CUT_001', '巷道断面'), ('UG_SOL_001', '巷道实体')]:
            row = rows[key]
            self.assertEqual(row['airwayIds'], [1, 2, 3, 4])
            self.assertEqual(row['displayGroup'], role)
            self.assertEqual(row['displayName'], 'ACCESS · 4 段')
        self.assertEqual(rows['DRIFT_002']['airwayIds'], [6])
        self.assertTrue(all(x['module']=='other' and x['airwayIds'] for x in rows.values()))

    def test_standalone_and_grouped_stage(self):
        self.assert_links(self.model())
        group = self.work/'工作台导出'/'项目归属'/'项目分组.json'
        group.parent.mkdir(exist_ok=True)
        report = dict(project=self.base.name, baseline_sha256=self.h['baseline_sha256'])
        S.save(group, dict(schema='desk-project-groups/1',
                           projects=[dict(name='矿区', reports=[report], sessions=[])]))
        self.addCleanup(group.unlink)
        with patch.object(L, '_verified', side_effect=AssertionError('unexpected report verification')):
            item = next(g for g in self.app.home()['projects'] if g['name']=='矿区')
            self.assertEqual(item['reportStages'][0]['reportLink']['key'], self.path.name)
            self.assert_read_only(self.model(module='geology'))
        self.assert_links(self.model('矿区'))
        self.assert_links(self.model())
        self.assertEqual(self.model(layer_link='UG_SOL_001'),
                         dict(sessionName='原版', sessionRevision=self.ref['revision'],
                              layer='UG_SOL_001', displayGroup='巷道实体', airwayIds=[1, 2, 3, 4]))
        with self.assertRaises(ValueError):
            self.model(layer_link='地质_ACCESS')

    def test_missing_changed_or_ambiguous_report(self):
        home = self.app.home()
        self.addCleanup(S.write, self.path, self.h)
        S.write(self.path, dict(self.h, created='changed'))
        self.assert_read_only(shelf.model(self.work, home, dict(project=self.base.name, session=None)))
        S.write(self.path, {k:v for k,v in self.h.items() if k not in ('session','revision')})
        self.assert_read_only(self.model())
        with self.assertRaises(ValueError):
            self.model(layer_link='ACCESS')
        S.write(self.path, self.h)
        other = self.path.with_name('20991231-235959-0123456789.json')
        S.save(other, self.h)
        self.addCleanup(other.unlink)
        self.assert_read_only(self.model())

    def test_changed_native_or_pending_copy(self):
        original = L.native_project._target(self.work/self.base.name)/'drifts'/'geometry.3dp'
        working = Path(self.ref['working'])/'geometry.3dp'
        for path in (original, working):
            with self.subTest(file=path):
                raw = path.read_bytes()
                try:
                    path.write_bytes(raw+b' ')
                    self.assert_read_only(self.model())
                    with self.assertRaises(ValueError):
                        self.model(layer_link='ACCESS')
                finally:
                    path.write_bytes(raw)

    def test_only_original_session_and_segments(self):
        current = S.status(self.work, '原版', verify=True)
        verified = L._verified(self.work, self.h['batch'], self.h['batch_sha256'], kind='shared')
        with patch.object(L, '_verified', return_value=verified):
            with patch.object(S, 'source', return_value=(None, dict(source='批次', pin='3'*64, kind='report'))):
                self.assert_read_only(self.model())
            rows = current['model']['segments']
            swapped = [dict(rows[0], airway_id=2), dict(rows[1], airway_id=1), *rows[2:]]
            for change in (dict(session='另建'), dict(no=2), dict(revision='1'*64),
                           dict(source_sha256='2'*64), dict(history=[dict(source='fork')]),
                           dict(model=dict(current['model'], segments=swapped)),
                           dict(state='interrupted')):
                with self.subTest(change=change), patch.object(S, 'status', return_value=dict(current, **change)):
                    self.assert_read_only(self.model())
            entry = next(g for g in self.app.home()['projects'] if g['name']==self.base.name)
            for name in ('ACCESS','UG_CUT_001','UG_SOL_001'):
                model = shelf.PM.combined(self.base, entry, shelf._standard_model)
                row = next(r for r in model['layers'] if r['layer']==name)
                if row['paths']:
                    row['paths'][0][1] = tuple(reversed(row['paths'][0][1]))
                else:
                    row['solids'][0][1] = tuple(reversed(row['solids'][0][1]))
                with self.subTest(layer=name), patch.object(shelf.PM, 'combined', return_value=model):
                    self.assert_read_only(self.model())


if __name__ == '__main__':
    unittest.main()
