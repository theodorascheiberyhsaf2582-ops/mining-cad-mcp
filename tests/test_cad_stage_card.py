"""Report cards over temporary indices and synthetic native geometry."""
import base64
import csv
import gzip
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT/'skills'/mod/'scripts'))

import desk_api
import desk_navigation as nav
import desk_studies as studies
import native_geometry as ng
import project_summary as summary
import project_shelf as shelf
import sync_store as S


class StageCard(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {'LOCALAPPDATA': str(root)}))
        self.work = root/'work'
        self.index = studies.chain.shelf(self.work)
        self.index.mkdir(parents=True)
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)
        self.enterContext(patch.object(studies, 'report', side_effect=AssertionError))
        self.enterContext(patch.object(shelf.L, '_source', side_effect=AssertionError))
        self.enterContext(patch.object(shelf.L, '_verified', side_effect=AssertionError))
        self.enterContext(patch.object(shelf, '_report_layers', side_effect=AssertionError))
        self.enterContext(patch.object(S, 'status', side_effect=AssertionError))

    def record(self, name, number=1, **kwargs):
        doc = dict(schema='mine-study-index/1', project=name, created='2026-01-01',
                   teaching=True, stage='native_ready', reached='project', notes='私有',
                   baseline_sha256='a'*64, input_sha256='b'*64, folder='私有')
        doc.update(kwargs)
        path = self.index/f'20260101-000000-{number:010x}.json'
        S.write(path, doc)
        return path, doc

    def bundle(self, name, layer='轴线'):
        folder = self.work/shelf.ROOT/name/'3DMine'
        folder.mkdir(parents=True, exist_ok=True)
        xyz = ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.))
        model = ng.Model([ng.String(layer, xyz[:1]), ng.String(layer, xyz[1:])],
                         [ng.Mesh(layer, xyz, ((0, 1, 2),))], {layer: (127, 128, 129)}, [])
        files = ng._render(model)
        for filename, data in files.items():
            (folder/filename).write_bytes(data)
        S.write(folder/'manifest.json', ng._summary('a'*64, model, files))
        return folder

    def handoff(self, rows, *, header=summary.COLUMNS, teaching=True, status='study', extra_bytes=0):
        root = self.work/'甲'
        root.mkdir(exist_ok=True)
        stream = StringIO(newline='')
        csv.writer(stream).writerows([header, *rows])
        raw = stream.getvalue().encode('utf-8-sig')
        path = root/'复核任务.csv'
        path.write_bytes(raw)
        entry = dict(bytes=len(raw)+extra_bytes, sha256=hashlib.sha256(raw).hexdigest())
        baseline = root/'移交基线.json'
        S.write(baseline, dict(schema='3dmine-handoff/1', teaching=teaching, status=status,
                               files={path.name: entry}))
        self.record('甲', baseline_sha256=shelf.L.sha(baseline))
        return path, baseline

    @staticmethod
    def row(kind, title):
        return [kind, title, '私有数据', '秘密', '备注,私有\n第二行', 'C:/私有/原件', summary.FOLLOW[kind]]

    def group(self, *names):
        path = self.index.parent/'项目归属'/'项目分组.json'
        path.parent.mkdir(exist_ok=True)
        latest = {}
        for ref in sorted(self.index.glob('*.json')):
            h = studies.record(self.work, ref.name)
            latest[h['project']] = h['baseline_sha256']
        reports = [dict(project=n, baseline_sha256=latest[n]) for n in names]
        S.write(path, dict(schema='desk-project-groups/1',
                           projects=[dict(name='练习矿', reports=reports, sessions=[])]))

    def project(self, name):
        return next(p for p in self.desk.home()['projects'] if p['name'] == name)

    def body(self, project, stage=None):
        group = self.project(project)
        name = stage or project
        row = next(s for s in group.get('reportStages', [group]) if s['name'] == name)
        return dict(project=project, stage=name, workspace_id=nav.workspace_id(self.work),
                    stamp=row['brief']['stamp'])

    def preview(self, body):
        return self.desk.request('desk_nav', dict(stage_preview=body))

    def pair(self):
        for i, name in enumerate(('甲', '乙', '丙', '其他项目'), 1):
            self.record(name, i)
        self.bundle('甲', '地质_已显示')
        self.bundle('乙', '地质_对照')
        self.group('甲', '乙', '丙')
        first, second, third = self.project('练习矿')['reportStages']
        def pin(stage):
            return dict(stage=stage['name'], stamp=stage['brief']['stamp'], modelStamp=stage['stamp'])
        body = dict(workspace_id=nav.workspace_id(self.work), project='练习矿',
                    stage='乙', stamp=second['brief']['stamp'], peer=pin(first))
        return body, pin(second), pin(third)

    def test_stage_pins_ignore_branch_receipts_only_in_private_preview_catalog(self):
        body, _, _ = self.pair()
        expected = self.desk.home()
        with patch.object(shelf, '_branch_members', side_effect=AssertionError):
            preview = self.desk.home(report_preview=True)
            self.assertTrue(self.preview(body)['model'])
            with self.assertRaises(AssertionError):
                self.desk.request('home', {})
        self.assertTrue(preview['projects'])
        for group in preview['projects']:
            self.assertTrue(group['report'])
            full = next(item for item in expected['projects'] if item['name'] == group['name'])
            for key in ('name', 'view', 'brief', 'reportStages', 'tabs', 'modelStages', 'modelStamp'):
                self.assertEqual(group.get(key), full.get(key), key)

    def test_peer_checked_within_each_catalog_without_reloading_first_stage(self):
        body, second, no_model = self.pair()
        with patch.object(self.desk, 'home', wraps=self.desk.home) as home, \
             patch.object(shelf, 'model', wraps=shelf.model) as load, \
             patch.object(shelf, '_stage_review', wraps=shelf._stage_review) as review:
            answer = self.preview(body)
            self.assertEqual(home.call_count, 2)
            self.assertEqual(load.call_count, 1)
            self.assertEqual(load.call_args.args[2], dict(project='乙', session=None))
            self.assertEqual(review.call_count, 1)
            self.assertEqual(answer['peer'], body['peer'])
            self.assertEqual(answer['modelStamp'], second['modelStamp'])
            self.assertEqual(answer['model']['layers'][0]['layer'], '地质_对照')
        self.assertEqual(self.preview(dict(body, peer=no_model))['peer'], no_model)
        with patch.object(nav, 'preferences', return_value=dict(hide=['full'])), \
             patch.object(shelf, 'model', side_effect=AssertionError):
            with self.assertRaises(ValueError):
                self.preview(body)
            hidden = dict(body, peer=dict(body['peer'], modelStamp=''))
            self.assertEqual(self.preview(hidden), dict(hidden, modelStamp='', model=None, review=None))

    def test_reject_missing_extra_wrong_or_unrelated_peer_before_model_and_review(self):
        body, same, no_model = self.pair()
        first = body['peer']
        other = self.body('其他项目')
        invalid = [None, True, [], {}, same, dict(first, stage=3), dict(first, stage='../甲'),
                   dict(first, stamp=[]), dict(first, stamp='f'*64), dict(first, stamp=''),
                   dict(first, modelStamp=False), dict(first, modelStamp=''), dict(first, modelStamp='x'*129),
                   dict(first, modelStamp=same['modelStamp']), dict(first, project='练习矿'),
                   dict(no_model, modelStamp='1'), dict(stage='其他项目', stamp=other['stamp'], modelStamp='')]
        invalid.extend({k: v for k, v in first.items() if k != drop} for drop in first)
        with patch.object(shelf, 'model', side_effect=AssertionError), \
             patch.object(shelf, '_stage_review', side_effect=AssertionError):
            for value in invalid:
                with self.subTest(peer=value), self.assertRaises(ValueError):
                    self.preview(dict(body, peer=value))
            with patch.object(nav, 'preferences', return_value=dict(hide=['report'])):
                with self.assertRaisesRegex(ValueError, '隐藏'):
                    self.preview(body)

    def test_first_stage_changes_during_load_invalidate_comparison(self):
        load = shelf.model
        for change in ('model', 'index', 'owner'):
            body, _, _ = self.pair()

            def mutate(*args, **kwargs):
                result = load(*args, **kwargs)
                if change == 'model':
                    self.bundle('甲', '地质_已改变')
                elif change == 'index':
                    self.record('甲', notes='已改变')
                else:
                    self.group('乙', '丙')
                return result

            with self.subTest(change=change), patch.object(shelf, 'model', side_effect=mutate), \
                 self.assertRaises(ValueError):
                self.preview(body)

    def test_transfer_multiple_parts_and_block_other_navigation_requests(self):
        body, second, _ = self.pair()
        rng = random.Random(9)
        points = [[rng.randrange(100000000) for _ in range(3)] for _ in range(13000)]
        layer = dict(layer='轴线', paths=[[False, points]], solids=[])
        data = dict(layers=[layer], points=0, lines=1, meshes=0)
        request = dict(action='desk_nav', body=dict(stage_preview=body))
        raw = bytearray()
        with patch.object(shelf, 'model', return_value=data) as load:
            while True:
                part = self.desk.request('project_transfer', request)
                self.assertEqual(part['offset'], len(raw))
                raw.extend(base64.b64decode(part['base64'], validate=True))
                if len(raw) >= part['bytes']:
                    break
                request = dict(key=part['key'], offset=len(raw))
            self.assertGreater(part['offset'], 0)
            self.assertEqual(load.call_count, 1)
        self.assertEqual(len(raw), part['bytes'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), part['key'])
        self.assertEqual(json.loads(gzip.decompress(raw)),
                         dict(body, review=None, modelStamp=second['modelStamp'], model=data))
        view = dict(project='练习矿', page='report', item='乙')
        with patch.object(nav, 'request', side_effect=AssertionError):
            for bad in (None, [], {}, dict(view=view), dict(stage_preview=body, view=view),
                        dict(atlas={}), dict(outline={}), dict(project='练习矿', tabs=dict(show=[], hide=['report']))):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    self.desk.request('project_transfer', dict(action='desk_nav', body=bad))

    def test_report_navigation_only_remembers_stages_owned_by_visible_group(self):
        self.pair()
        def save(name):
            view = dict(project='练习矿', page='report', item=name)
            return self.desk.request('desk_nav', dict(view=view))

        for stage in ('甲', '丙', '', '乙'):
            saved = save(stage)
            self.assertEqual(saved['view'], dict(project='练习矿', page='report', item=stage))
            self.assertEqual(self.desk.request('desk_nav', {}), saved)
        for invalid in ('其他项目', '练习矿', '../甲'):
            with self.subTest(stage=invalid), self.assertRaises(ValueError):
                save(invalid)
        self.desk.request('desk_nav', dict(project='练习矿', tabs=dict(show=[], hide=['report'])))
        with self.assertRaises(ValueError):
            save('甲')
        self.assertEqual(self.desk.request('desk_nav', {}), saved)

    def test_latest_valid_brief_without_rereading_or_opening_report(self):
        self.record('普通', 1, session='甲')
        path, doc = self.record('普通', 2, teaching=False, stage='needs_inputs')
        self.record('普通', 3, stage='invalid')
        with patch.object(studies, 'record', wraps=studies.record) as read:
            group = self.project('普通')
            self.assertEqual(read.call_count, 3)
        self.assertNotIn('reportStages', group)
        self.assertEqual(group['brief'], dict(key=path.name, stamp=S.M.digest(doc), teaching=False,
                                             stage='needs_inputs', reached='project'))
        self.assertNotIn('私有', json.dumps(group, ensure_ascii=False))
        body = self.body('普通')
        with patch.object(shelf, 'model', side_effect=AssertionError):
            self.assertEqual(self.preview(body), dict(body, model=None, modelStamp='', review=None))

    def test_group_uses_only_the_requested_physical_stage(self):
        for i, n in enumerate(('甲', '乙', '丙')):
            self.record(n, i)
        self.bundle('甲')
        self.bundle('乙', '地质_剖面')
        self.group('丙', '甲', '乙')
        group = self.project('练习矿')
        self.assertNotIn('brief', group)
        self.assertEqual(group['modelStages'], ['甲', '乙'])
        self.assertEqual([s['name'] for s in group['reportStages']], ['丙', '甲', '乙'])
        for stage in group['reportStages']:
            self.assertEqual(stage['brief']['key'], stage['key'])
            self.assertEqual(stage['brief']['stamp'], S.M.digest(studies.record(self.work, stage['key'])))
        body = self.body('练习矿', '乙')
        answer = self.preview(body)
        self.assertEqual(dict(answer, model=None), dict(body, model=None, review=None,
                                                       modelStamp=group['reportStages'][2]['stamp']))
        model = answer['model']
        row, = model['layers']
        self.assertEqual(set(row), {'layer', 'module', 'paths', 'solids'})
        self.assertEqual((row['layer'], row['module']), ('地质_剖面', 'geology'))
        self.assertEqual(model, dict(layers=[row], points=1, lines=1, meshes=1))
        self.assertEqual(len(row['paths']), 2)
        self.assertEqual(len(row['solids']), 1)
        other = self.body('练习矿', '丙')
        with patch.object(shelf, 'model', side_effect=AssertionError):
            self.assertEqual(self.preview(other), dict(other, model=None, modelStamp='', review=None))
            for wrong in (dict(body, project='乙'), dict(body, stage='甲'), dict(body, stage='练习矿')):
                with self.assertRaises(ValueError):
                    self.preview(wrong)

    def test_exact_request_and_tabs_before_model_access(self):
        self.record('甲')
        self.bundle('甲')
        body = self.body('甲')
        self.assertEqual(self.preview(body)['model']['layers'][0]['layer'], '轴线')
        invalid = [None, [], {}, dict(body, project='乙'), dict(body, stage='乙'), dict(body, stage='../甲'),
                   dict(body, workspace_id='e'*64), dict(body, stamp='e'*64), dict(body, key='input'),
                   dict(body, stage=[]), dict(body, stamp=False)]
        with patch.object(shelf, 'model', side_effect=AssertionError):
            for item in invalid:
                with self.subTest(item=item), self.assertRaises(ValueError):
                    self.preview(item)
            with self.assertRaises(ValueError):
                self.desk.request('desk_nav', dict(stage_preview=body, view={}))
            with patch.object(nav, 'preferences', return_value=dict(hide=['full'])):
                self.assertEqual(self.preview(body), dict(body, model=None, modelStamp='', review=None))
            with patch.object(nav, 'preferences', return_value=dict(hide=['report'])):
                with self.assertRaisesRegex(ValueError, '隐藏'):
                    self.preview(body)

    def test_recheck_after_model_read(self):
        read = shelf.model
        for change in ('workspace', 'stamp', 'owner', 'model', 'duplicate'):
            self.desk.work = self.work
            self.record('甲')
            self.bundle('甲', '地质_轮廓')
            self.group('甲')
            body = self.body('练习矿', '甲')

            def mutate(*args, **kwargs):
                result = read(*args, **kwargs)
                if change == 'workspace':
                    self.desk.work = self.work.parent/'other'
                elif change == 'stamp':
                    self.record('甲', notes='已修改')
                elif change == 'owner':
                    self.group()
                elif change == 'duplicate':
                    self.record('甲', 2)
                else:
                    self.bundle('甲', '地质_新图层')
                return result

            with self.subTest(change=change), patch.object(shelf, 'model', side_effect=mutate):
                with self.assertRaises(ValueError):
                    self.preview(body)

    def test_minimal_fields_and_complete_response_budget(self):
        self.handoff([])
        self.bundle('甲')
        body = self.body('甲')
        expected = dict(body, modelStamp=self.project('甲')['modelStamp'], review=dict(tasks=0, urgent=0, items=[]))
        row = dict(layer='轮廓', module='geology', color='#002233', paths=[[False, [[0, 0, 0]]]], solids=[])
        private = dict(row, properties={'notes': '私有'}, label='私有', object=dict(id='私有'), displayName='私有')
        data = dict(layers=[private], lines=0, points=1, meshes=0, version='私有')
        with patch.object(shelf, 'model', return_value=data) as load:
            self.assertEqual(self.preview(body), dict(expected, model=dict(layers=[row], lines=0, points=1, meshes=0)))
            self.assertIs(load.call_args.kwargs['preview'], True)
            private['paths'][0][1] *= 140000
            self.assertEqual(self.preview(body), dict(expected, model=None, oversized=True))

    def test_verified_review_is_separate_from_geometry_and_never_echoes_case_names(self):
        rows = [self.row('复核', '核查提示'), self.row('异常', '私有项目 · 待核通路'),
                self.row('缺口', '原计划第 2 年加工'), self.row('待补', '井巷')]
        self.handoff(rows)
        self.bundle('甲')
        body = self.body('甲')
        expected = dict(tasks=4, urgent=2, items=[dict(kind='异常', title='配套工况 · 待核通路', urgent=True),
                                               dict(kind='缺口', title='原计划年度加工', urgent=True)])
        with patch.object(nav, 'preferences', return_value=dict(hide=['full'])), \
             patch.object(shelf, 'model', side_effect=AssertionError):
            self.assertEqual(self.preview(body), dict(body, model=None, modelStamp='', review=expected))
        self.handoff([self.row('阻断', '核查'), self.row('待补', 'C:/私有/项目名称')])
        result = self.preview(self.body('甲'))
        self.assertNotIn('私有', json.dumps(result, ensure_ascii=False))
        self.assertEqual(result['review'], dict(tasks=2, urgent=1, items=[
            dict(kind='阻断', title='核查', urgent=True), dict(kind='待补', title='详见复核任务表', urgent=False)]))

    def test_review_never_falls_back_to_other_stages_or_the_group(self):
        _, baseline = self.handoff([self.row('复核', '计量口径')])
        self.record('乙', 2, baseline_sha256=shelf.L.sha(baseline))
        self.group('甲', '乙')
        first = self.preview(self.body('练习矿', '甲'))
        self.assertEqual(first['review'], dict(tasks=1, urgent=0, items=[
            dict(kind='复核', title='计量口径', urgent=False)]))
        self.assertIsNone(self.preview(self.body('练习矿', '乙'))['review'])

    def test_unverified_review_never_means_zero_or_blocks_a_valid_model(self):
        self.bundle('甲')
        good = self.row('复核', '井巷接触')
        for rows, options in [([good], dict(teaching=False)), ([good], dict(status='partial')),
                              ([good], dict(header=['错列'])), ([good], dict(extra_bytes=1)),
                              ([good, good, good[:-1]], {}), ([['自定义', *good[1:]]], {}),
                              ([self.row('复核', '超'*513)], {}), ([good]*4097, {})]:
            self.handoff(rows, **options)
            with self.subTest(options=options, count=len(rows)):
                result = self.preview(self.body('甲'))
                self.assertIsNone(result['review'])
                self.assertIsNotNone(result['model'])
        for i in (0, 1):
            path = self.handoff([good])[i]
            raw = path.read_bytes()
            path.write_bytes(raw[:-1]+b' ')
            self.assertIsNone(self.preview(self.body('甲'))['review'])

    def test_invalid_native_bundle_fails_closed_without_paths(self):
        self.record('甲')
        folder = self.bundle('甲')
        (folder/'geometry.3ds').write_bytes(b'unverified')
        with self.assertRaises(ValueError) as raised:
            self.preview(self.body('甲'))
        self.assertNotIn(str(folder), str(raised.exception))


if __name__ == '__main__':
    unittest.main()
