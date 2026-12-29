"""Offline report picks must resolve to the original, unchanged drift session."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
from traceback import walk_tb
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT/'skills'/mod/'scripts'))

import desk_api
import desk_linxi
import desk_studies
import mine_link as L
import project_shelf as shelf
import report_chain
import sync_store as S


class LocateStage(unittest.TestCase):
    name = '井巷阶段'

    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.enterClassContext(patch.dict(os.environ, {k: str(root) for k in
                              ('LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE')}))
        cls.enterClassContext(patch.object(tempfile, 'tempdir', str(root)))
        vent = L.mod('vent_bridge')
        cls.enterClassContext(patch.object(vent, 'template', side_effect=vent.VError('offline')))
        cls.enterClassContext(patch.object(L.mod('drift_solid'), '_engine', return_value=(None, 'offline')))
        work = cls.work = root/'work'
        sample = desk_linxi.create(work)
        args = dict(project=cls.name, report=sample['combined'], combined=True, drifts=sample['drifts'],
                    systems=sample['systems'], vent_settings=sample['vent_settings'], batch='批次')
        plan = report_chain.preview(work, **args)
        # The wizard turns some exceptions into partial results. Record only code
        # locations and error types, never exception text or project paths.
        errors = []

        def observe(step, original):
            def call(*pos, **kw):
                try:
                    return original(*pos, **kw)
                except (Exception, SystemExit) as exc:
                    sites = [(frame.f_globals['__name__'], line) for frame, line in walk_tb(exc.__traceback__)
                             if frame.f_globals.get('__name__') in ('native_project', 'mining_suite', 'mine_link', 'mine_gis')]
                    errors.append(dict(step=step, error=type(exc).__name__, winerror=getattr(exc, 'winerror', None),
                                       site=sites[-1] if sites else None))
                    raise
            return call

        suite = L.mod('mining_suite')
        with patch.object(L.native_project, 'prepare', observe('native_project.prepare', L.native_project.prepare)), \
                patch.object(suite, 'build', observe('suite.build', suite.build)):
            built = report_chain.build(work, dict(args, input_sha256=plan['input_sha256']))
        if 'linked' not in built:
            # A LinkError note can contain arbitrary data. Show only known prefixes.
            prefixes = ('已保留本轮查缺成果', '本轮仍有优先复核项', '本轮未能生成井巷专题',
                        '联用步骤未完成', '未能保存最近项目记录')
            notes = [next((p for p in prefixes if note.startswith(p)), '<redacted>')
                     for note in built.get('notes', [])]
            raise AssertionError(f"Missing linked batch: ok={built.get('ok')} reached={built.get('reached')} "
                                 f"report.stage={built.get('report', {}).get('stage')} plan={'plan' in built} "
                                 f"notes={notes} errors={errors}")
        # The offline wizard stops before session creation. Record the real first revision.
        cls.ref = S.create(work, '原版', batch=args['batch'], expected_sha256=built['linked']['sha256'])
        cls.path = report_chain.shelf(work)/built['record']
        cls.record = dict(desk_studies.record(work, built['record']), session='原版',
                          revision=cls.ref['revision'], requested='session', reached='session')
        S.write(cls.path, cls.record)
        cls.native = L.native_project._target(work/cls.name)
        cls.bundle = work/shelf.ROOT/cls.name
        cls.enterClassContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected launch')))
        cls.desk = desk_api.Desk(work)
        cls.addClassCleanup(cls.desk.close)

    def pick(self, project=None, layer='U_UG_SOL_001'):
        home = self.desk.home()
        owner = next(p for p in home['projects'] if p['name'] == (project or self.name))
        stage = owner['reportStages'][0] if project else owner
        stamp = stage['brief']['stamp']
        model = (stage['stamp'] if project else owner['modelStamp']) if owner['view']=='bundle' else 'native:'+stamp
        return dict(workspace_id=home['workspace_id'], project=owner['name'], stage=self.name,
                    stamp=stamp, modelStamp=model, layer=layer)

    def locate(self, body):
        return self.desk.request('desk_nav', dict(stage_locate=body))

    def preview(self, project=None, **options):
        body = self.pick(project)
        del body['layer'], body['modelStamp']
        return self.desk.request('desk_nav', dict(stage_preview=dict(body, **options)))

    def edited(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=self.work.parent))
        self.work = shutil.copytree(self.work, Path(tmp)/'work')
        self.path = report_chain.shelf(self.work)/self.path.name
        self.bundle = self.work/shelf.ROOT/self.name
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)
        return S.apply(self.work, '原版', self.ref['revision'], mode='edit',
                       changes=[dict(airway_id=1, field='k_kg_m3', value=.023)])

    def check(self, body, source, group, ids):
        expected = dict(body, sourceLayer=source, sessionName='原版', sessionRevision=self.ref['revision'],
                        displayGroup=group, airwayIds=ids)
        self.assertEqual(self.locate(body), expected)

    def test_native_picks_are_read_only(self):
        self.assertFalse(self.bundle.exists())
        body = self.pick()
        before = {p:p.stat().st_mtime_ns for p in self.work.rglob('*') if p.is_file()}
        with patch.object(L, '_verified', side_effect=AssertionError), patch.object(S, 'version', side_effect=AssertionError):
            self.assertNotIn('edition', self.preview())
        self.check(body, 'UG_SOL_001', '巷道实体', [1, 2, 3, 4])
        self.check(dict(body, layer='U_UG_CUT_001'), 'UG_CUT_001', '巷道断面', [1, 2, 3, 4])
        self.check(dict(body, layer='DRIFT_001'), 'DRIFT_001', '巷道中心线', [5])
        self.assertEqual(before, {p:p.stat().st_mtime_ns for p in self.work.rglob('*') if p.is_file()})

    def test_newer_session_is_comparable_but_never_locatable(self):
        updated = self.edited()
        expected = dict(session='原版', revision=updated['revision'], first=self.ref['revision'], no=2)
        before = {p:p.stat().st_mtime_ns for p in self.work.rglob('*') if p.is_file()}
        with patch.object(shelf, '_report_layers', side_effect=AssertionError):
            answer = self.preview()
        self.assertTrue(answer['model']['native'])
        self.assertEqual(answer['edition'], expected)
        self.assertEqual(before, {p:p.stat().st_mtime_ns for p in self.work.rglob('*') if p.is_file()})
        with self.assertRaises(ValueError):
            self.locate(self.pick())
        with self.assertRaises(ValueError):
            self.preview(edition=expected)
        shutil.copytree(self.native/'drifts', self.bundle/'3DMine')
        self.assertEqual(self.preview()['edition'], expected)
        with self.assertRaises(ValueError):
            self.locate(self.pick(layer='ACCESS'))

    def test_edition_requires_visible_clean_session_and_original_source(self):
        updated = self.edited()
        working = Path(updated['working'])
        root = working.parent
        model = desk_studies._model(self.work, self.name, self.record['baseline_sha256'],
                                    self.record['native_sha256'], 'overview', preview=True)
        self.enterContext(patch.object(desk_studies, '_model', return_value=model))

        def omitted():
            result = self.preview()
            self.assertTrue(result['model']['layers'])
            self.assertNotIn('edition', result)

        with patch.object(L, '_verified', side_effect=AssertionError):
            for tab in ('mine', 'plans', 'history'):
                with self.subTest(tab=tab), patch.object(shelf.NAV, 'preferences', return_value=dict(hide=[tab])):
                    omitted()
            with patch.object(shelf.NAV, 'project_bar', return_value=dict(hidden=[self.name])):
                omitted()
            (root/S.MARK).write_bytes(b'{}')
            omitted()
            (root/S.MARK).unlink()
        first = S.location(root, self.ref['history'][0]['key'])
        batch = L._dest(self.work, self.record['batch'])
        for path in (working/'geometry.3dp', first/'回执.json', Path(updated['folder'])/'model.json',
                     batch/'shared/model.json', root/S.SEED/'basis.json'):
            original = path.read_bytes()
            try:
                path.write_bytes(original+b'!')
                with self.subTest(path=path):
                    omitted()
            finally:
                path.write_bytes(original)
        S.write(self.path, dict(self.record, revision='a'*64))
        omitted()
        S.write(self.path, self.record)
        S.save(self.path.with_name('20991231-235959-0123456789.json'), self.record)
        omitted()

    def test_edition_disappears_on_save_during_final_catalog_refresh(self):
        updated = self.edited()
        working = Path(updated['working'])/'geometry.3dp'
        home = self.desk.home
        body = self.pick()
        del body['layer'], body['modelStamp']
        calls = 0

        def refresh(**kwargs):
            nonlocal calls
            result = home(**kwargs)
            calls += 1
            if calls == 2:
                working.write_bytes(working.read_bytes()+b' ')
            return result

        with patch.object(self.desk, 'home', side_effect=refresh):
            result = self.desk.request('desk_nav', dict(stage_preview=body))
        self.assertEqual(calls, 2)
        self.assertNotIn('edition', result)
        self.assertTrue(result['model']['native'])

    def test_edition_checks_intermediate_receipts_and_skips_peer_previews(self):
        second = self.edited()
        third = S.apply(self.work, '原版', second['revision'], mode='restore', revision_no=1)
        other = dict(self.record, project='初勘', stage='needs_inputs', reached='project', native_sha256=None)
        for field in ('session', 'revision', 'batch', 'batch_sha256'):
            del other[field]
        S.save(self.path.with_name('20991231-235959-0123456789.json'), other)
        registry = self.work/'工作台导出'/'项目归属'/'项目分组.json'
        registry.parent.mkdir(exist_ok=True)
        pins = [dict(project=n, baseline_sha256=self.record['baseline_sha256']) for n in (self.name, '初勘')]
        S.save(registry, dict(schema='desk-project-groups/1',
                              projects=[dict(name='矿区', reports=pins, sessions=[])]))
        self.assertEqual(self.preview('矿区')['edition'],
                         dict(session='原版', revision=third['revision'], first=self.ref['revision'], no=3))
        with patch.object(S, 'version', side_effect=AssertionError):
            peer = dict(stage='初勘', stamp=S.M.digest(other), modelStamp='')
            self.assertNotIn('edition', self.preview('矿区', peer=peer))
        (Path(second['folder'])/'回执.json').write_bytes(b'{}')
        answer = self.preview('矿区')
        self.assertNotIn('edition', answer)
        self.assertTrue(answer['model']['native'])

    def test_bundle_and_project_regrouping(self):
        native = self.pick()
        shutil.copytree(self.native/'drifts', self.bundle/'3DMine')
        self.addCleanup(self.bundle.rename, self.work/'parked')
        with self.assertRaises(ValueError):
            self.locate(native)
        standalone = self.pick(layer='ACCESS')
        self.check(standalone, 'ACCESS', '巷道中心线', [1, 2, 3, 4])
        path = self.work/'工作台导出'/'项目归属'/'项目分组.json'
        path.parent.mkdir(exist_ok=True)
        pin = dict(project=self.name, baseline_sha256=self.record['baseline_sha256'])
        S.save(path, dict(schema='desk-project-groups/1',
                          projects=[dict(name='矿区', reports=[pin], sessions=[])]))
        self.addCleanup(path.unlink)
        with self.assertRaises(ValueError):
            self.locate(standalone)
        grouped = self.pick('矿区', 'UG_SOL_001')
        self.check(grouped, 'UG_SOL_001', '巷道实体', [1, 2, 3, 4])
        with self.assertRaises(ValueError):
            self.locate(dict(grouped, layer=native['layer']))

    def test_hidden_tabs_and_invalid_picks(self):
        body = self.pick()
        for tab in ('mine', 'report', 'full'):
            self.desk.request('desk_nav', dict(project=self.name, tabs=dict(show=[], hide=[tab])))
            try:
                with self.subTest(tab=tab), self.assertRaises(ValueError):
                    self.locate(body)
            finally:
                self.desk.request('desk_nav', dict(project=self.name, tabs=dict(show=[tab], hide=[])))
        for change in (dict(workspace_id='a'*64), dict(stamp='b'*64), dict(modelStamp='c'*64),
                       dict(stage='其他阶段'), dict(project='..'), dict(layer='UG_SOL_001'),
                       dict(layer='U_UG_NODES'), dict(layer='SEC_PTS'), dict(layer=['DRIFT_001']),
                       dict(sessionName='原版'), dict(airwayIds=[1])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.locate(dict(body, **change))
        with self.assertRaises(ValueError):
            self.desk.request('desk_nav', dict(stage_locate=body, view={}))

    def test_changed_pending_or_ambiguous(self):
        body = self.pick()
        for path in (self.native/'overview'/'geometry.3dp', Path(self.ref['working'])/'geometry.3dp'):
            raw = path.read_bytes()
            try:
                path.write_bytes(raw+b' ')
                with self.subTest(path=path), self.assertRaises(ValueError):
                    self.locate(body)
            finally:
                path.write_bytes(raw)
        duplicate = self.path.with_name('20991231-235959-0123456789.json')
        S.save(duplicate, self.record)
        self.addCleanup(duplicate.unlink)
        with self.assertRaises(ValueError):
            self.locate(self.pick())

    def test_changed_overview_faces_with_correct_layer_name(self):
        body = self.pick()
        data = desk_studies._model(self.work, self.name, self.record['baseline_sha256'],
                                   self.record['native_sha256'], 'overview', preview=True)
        row = next(r for r in data['layers'] if r['layer']==body['layer'])
        mesh = row['solids'][0]
        mesh[1] = tuple(reversed(mesh[1]))
        with patch.object(desk_studies, '_model', return_value=data), self.assertRaises(ValueError):
            self.locate(body)

    def test_save_during_final_catalog_refresh(self):
        body = self.pick()
        path = Path(self.ref['working'])/'geometry.3dp'
        raw = path.read_bytes()
        self.addCleanup(path.write_bytes, raw)
        home = self.desk.home
        calls = 0

        def refresh(**kwargs):
            nonlocal calls
            result = home(**kwargs)
            calls += 1
            if calls == 2:
                # An external save changes the working copy without advancing the revision.
                path.write_bytes(raw+b' ')
            return result

        with patch.object(self.desk, 'home', side_effect=refresh), self.assertRaises(ValueError):
            self.locate(body)
        self.assertGreaterEqual(calls, 2)


if __name__ == '__main__':
    unittest.main()
