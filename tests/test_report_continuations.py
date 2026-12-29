"""Read-only continuation grouping over actual report_chain handoffs in a disposable workspace."""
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
import desk_navigation as nav
import mine_link as L
import native_project
import project_shelf as shelf
import report_chain as chain
import sync_store as S


class Continuations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.enterClassContext(patch.dict(os.environ, {k: str(root) for k in
                              ('LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE')}))
        cls.enterClassContext(patch.object(tempfile, 'tempdir', str(root)))
        cls.enterClassContext(patch.object(native_project, 'open_model', side_effect=AssertionError))
        cls.fixture = work = root/'fixture'
        work.mkdir()
        cls.keys = {}

        def build(**args):
            pin = chain.preview(work, **args)['input_sha256']
            result = chain.build(work, dict(args, input_sha256=pin))
            cls.keys[args['project']] = result['record']

        for name in ('说明', '附件甲', '附件乙'):
            (work/(name+'.txt')).write_text('测试文本 '+name, encoding='utf8')
        build(project='A', report='说明.txt', basic=True)
        build(project='B', previous='A', support=['附件甲.txt'])
        build(project='C', previous='B', support=['附件乙.txt'])
        sample = desk_linxi.create(work)
        build(project='林溪', report=sample['combined'], combined=True, basic=True)
        vent = L.mod('vent_bridge')
        with patch.object(vent, 'template', side_effect=vent.VError('offline')), \
             patch.object(L.mod('drift_solid'), '_engine', return_value=(None, 'offline')):
            build(project='补件', previous='林溪', drifts=sample['drifts'], systems=sample['systems'],
                  vent_settings=sample['vent_settings'], batch='补件批次')
        shutil.copytree(native_project._target(work/'林溪')/'design', work/shelf.ROOT/'林溪'/'3DMine')
        cls.enterClassContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected launch')))

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.fixture.parent)))
        self.work = shutil.copytree(self.fixture, root/'work')
        self.index = chain.shelf(self.work)
        self.registry = self.index.parent/'项目归属'/'项目分组.json'
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)

    def record(self, name):
        return L.data(self.index/self.keys[name])

    def groups(self):
        full = {g['name']: g for g in self.desk.home()['projects'] if g['report']}
        self.assertEqual(full, {g['name']: g for g in self.desk.home(report_preview=True)['projects']})
        return full

    def group(self, name, member, pin=None):
        self.registry.parent.mkdir(exist_ok=True)
        ref = dict(project=member, baseline_sha256=pin or self.record(member)['baseline_sha256'])
        S.write(self.registry, dict(schema='desk-project-groups/1',
                                    projects=[dict(name=name, reports=[ref], sessions=[])]))

    def test_real_chains_preserve_root_model_and_native_preview_without_writes(self):
        def inventory():
            return {p: p.stat().st_mtime_ns for p in self.work.rglob('*')}
        before = inventory()
        with patch.object(L, '_source', side_effect=AssertionError), patch.object(S, 'status', side_effect=AssertionError):
            groups = self.groups()
        self.assertEqual(set(groups), {'A', '林溪'})
        group = groups['A']
        self.assertEqual(group['members'], ['A', 'B', 'C'])
        self.assertEqual(group['baseProject'], 'A')
        self.assertEqual(group['modelStages'], [])
        self.assertTrue(all(s['brief']['teaching'] is False for s in group['reportStages']))
        group = groups['林溪']
        self.assertEqual((group['view'], group['baseProject'], group['modelStages']), ('bundle', '林溪', ['林溪']))
        original, child = group['reportStages']
        self.assertTrue(original['model'])
        self.assertEqual(original['stamp'], group['modelStamp'])
        self.assertFalse(child['model'])
        self.assertEqual(child['stamp'], '')
        self.assertTrue(child['brief']['native'])
        for stage in (original, child):
            self.assertEqual(stage['key'], self.keys[stage['name']])
            selection = dict(workspace_id=nav.workspace_id(self.work), project='林溪',
                             stage=stage['name'], stamp=stage['brief']['stamp'])
            result = self.desk.request('desk_nav', dict(stage_preview=selection))
            self.assertTrue(result['model']['layers'])
            self.assertEqual(bool(result['model'].get('native')), stage is child)
        self.assertEqual(before, inventory())

    def test_explicit_owner_precedes_automatic_grouping_even_for_stale_claims(self):
        self.group('练习矿', '林溪')
        owner = self.groups()['练习矿']
        self.assertEqual(owner['members'], ['林溪', '补件'])
        self.assertEqual(owner['modelStages'], ['林溪'])
        self.group('其他矿', '补件')
        groups = self.groups()
        self.assertEqual(groups['其他矿']['members'], ['补件'])
        self.assertNotIn('reportStages', groups['林溪'])
        self.group('其他矿', '补件', '1'*64)
        self.assertIn('补件', self.groups())

    def test_exact_parent_required_and_ambiguity_does_not_adopt_descendants(self):
        original = self.record('B')
        for delta in (dict(previous='a'), dict(previous=None), dict(previous='B'),
                      dict(previous='C', prior_sha256=self.record('C')['baseline_sha256']),
                      dict(prior_sha256=None), dict(prior_sha256='1'*64), dict(teaching=True),
                      dict(baseline_sha256='2'*64)):
            with self.subTest(delta=delta):
                S.write(self.index/self.keys['B'], dict(original, **delta))
                self.assertTrue({'A', 'B', 'C'} <= self.groups().keys())
        S.write(self.index/self.keys['B'], original)
        S.write(self.index/'20260101-000000-0000000001.json', dict(original, previous='C'))
        self.assertTrue({'A', 'B', 'C'} <= self.groups().keys())

    def test_explicit_group_cannot_mask_a_cycle(self):
        self.group('练习矿', '林溪')
        S.write(self.index/self.keys['林溪'], dict(self.record('林溪'), previous='补件',
                                                 prior_sha256=self.record('补件')['baseline_sha256']))
        self.assertIn('补件', self.groups())

    def test_session_requires_batch_source_and_first_receipt_without_manual_owner(self):
        # The offline wizard cannot validate a vendor template. Open its generated
        # batch with the library and provide the same session pins as the wizard.
        h = self.record('补件')
        ref = S.create(self.work, '井巷', batch=h['batch'], expected_sha256=h['batch_sha256'])
        path = self.index/self.keys['补件']
        record = dict(h, session='井巷', revision=ref['revision'], requested='session', reached='session')
        S.write(path, record)
        self.assertEqual(self.groups()['林溪']['sessions'], ['井巷'])
        for delta in (dict(revision='1'*64), dict(batch_sha256='a'*64), dict(batch='失配')):
            with self.subTest(delta=delta):
                S.write(path, dict(record, **delta))
                self.assertIn('补件', self.groups())
        S.write(path, record)
        seed = self.work/S.ROOT/'井巷'/S.SEED/'basis.json'
        data = seed.read_bytes()
        seed.write_bytes(data+b' ')
        self.assertIn('补件', self.groups())
        seed.write_bytes(data)
        link = shelf.linkpath(self.work, 'mine', '井巷')
        link.parent.mkdir(exist_ok=True)
        S.write(link, dict(kind='mine', name='井巷', pin=h['batch_sha256'], project='手动'))
        self.assertIn('补件', self.groups())

    def test_changed_parent_or_child_inventory_leaves_both_visible(self):
        for stage in ('A', 'B'):
            for file in ('移交基线.json', '本轮资料.json'):
                path = self.work/stage/file
                raw = path.read_bytes()
                with self.subTest(stage=stage, file=file):
                    path.write_bytes(raw+b' ')
                    self.assertTrue({'A', 'B', 'C'} <= self.groups().keys())
                    path.write_bytes(raw)

    def test_new_pin_cannot_substitute_report_options_or_attachments(self):
        config = self.work/'C'/'本轮资料.json'
        seal = self.work/'C'/'移交基线.json'
        source = L.data(config)
        report, first, last = source['files']
        for delta in (dict(grade='AU'), dict(basic=False), dict(combined=True),
                      dict(files=[report, first]), dict(files=[report, last]),
                      dict(files=[dict(report, sha256='a'*64), first, last]),
                      dict(files=[report, dict(first, role='basis'), last]),
                      dict(files=[report, last, first]), dict(files=[report, first, first])):
            with self.subTest(delta=delta):
                S.write(config, dict(source, **delta))
                base = L.data(seal)
                base['files'] = {k:v for k,v in base['files'].items() if not k.startswith('资料/')}
                for row in delta.get('files', source['files']):
                    base['files']['资料/'+row['name']] = dict(bytes=row['bytes'], sha256=row['sha256'])
                base['files'][config.name] = dict(bytes=config.stat().st_size, sha256=L.sha(config))
                S.write(seal, base)
                S.write(self.index/self.keys['C'], dict(self.record('C'), baseline_sha256=L.sha(seal)))
                self.assertIn('C', self.groups())

    def test_existing_catalog_entries_and_preferences_take_priority(self):
        # Shared catalog membership only. No road files are read or generated.
        session = dict(session='B', source_sha256='3'*64, teaching=False)
        road = dict(name='B', sha256='4'*64)
        for sessions, roads in (([session], []), ([], [road])):
            rows = shelf.catalog(self.work, dict(sessions=sessions, roads=roads))
            self.assertIn('B', [g['name'] for g in rows])
        with patch.object(nav, 'project_bar', return_value=dict(pinned=['B'], hidden=['C'])):
            self.assertTrue({'B', 'C'} <= self.groups().keys())
        path = nav.pref_location(self.work, 'C')
        path.parent.mkdir(parents=True, exist_ok=True)
        S.write(path, dict(show=[], hide=['report']))
        self.assertIn('C', self.groups())
        folder = self.work/shelf.ROOT/'B'
        folder.mkdir()
        S.write(folder/'项目入口.json', dict(schema='desk-project/1', name='B'))
        self.assertTrue(self.groups()['B']['created'])
        shutil.copytree(self.work/shelf.ROOT/'林溪'/'3DMine', self.work/shelf.ROOT/'补件'/'3DMine')
        self.assertEqual(self.groups()['补件']['view'], 'bundle')


if __name__ == '__main__':
    unittest.main()
