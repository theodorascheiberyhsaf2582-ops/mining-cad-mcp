"""Regression coverage for optional explicit grouping of legacy teaching data."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))
import project_shelf as shelf
import desk_navigation as nav


class ProjectTabs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        folder = self.work / '工作台导出' / '项目归属'
        folder.mkdir(parents=True)
        self.registry = folder / '项目分组.json'
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.work / 'local'))
        env.start()
        self.addCleanup(env.stop)
        self.sessions = [dict(session=n, source_sha256=str(i)*64, teaching=True)
                         for i, n in enumerate(['练习甲', '练习乙', '练习甲-独立'], 1)]
        self.data = dict(sessions=self.sessions, roads=[])
        self.pins = [dict(session=s['session'], source_sha256=s['source_sha256'])
                     for s in self.sessions[:2]]

    def write(self, *requests, **extras):
        if not requests:
            requests = [dict(name='练习矿', sessions=self.pins, reports=[])]
        profile = dict(schema='desk-project-groups/1', projects=requests, **extras)
        self.registry.write_text(json.dumps(profile), encoding='utf8')

    def groups(self):
        return {g['name']:g for g in shelf.catalog(self.work, self.data)}

    def test_opt_in_only_and_no_prefix_inference(self):
        original = self.groups()
        self.assertEqual(list(original)[-1], shelf.CLOUD)
        self.assertNotIn('练习矿', original)
        self.write()
        inside = self.groups()
        self.assertEqual(inside['练习矿']['sessions'], ['练习甲','练习乙'])
        self.assertEqual(inside['练习甲-独立'], original['练习甲-独立'])
        self.assertEqual(len(inside), 3)
        self.registry.write_text('{', encoding='utf8')
        self.assertEqual(original, self.groups())

    def test_replaced_source_or_nonteaching_never_captured(self):
        self.write()
        self.sessions[0]['teaching'] = False
        self.assertIn('练习甲', self.groups())
        self.assertEqual(self.groups()['练习矿']['sessions'], ['练习乙'])
        self.sessions[1]['source_sha256'] = '9'*64
        self.assertNotIn('练习矿', self.groups())
        self.assertIn('练习乙', self.groups())

    def test_overlap_and_duplicate_ownership(self):
        a = dict(name='练习矿', sessions=self.pins, reports=[])
        self.write(a, dict(a,name='同名矿'))
        self.assertNotIn('同名矿', self.groups())
        self.write(dict(a,sessions=self.pins*2))
        self.assertNotIn('练习矿', self.groups())
        self.write(dict(a,name='练习甲-独立'))
        self.assertIn('练习甲', self.groups())
        self.write(dict(a,name='../不合法'))
        self.assertIn('练习乙', self.groups())

    def test_name_collisions_and_reserved_alias(self):
        self.write()
        home = dict(self.data, projects=list(self.groups().values()))
        for name in ['练习乙','练习矿']:
            with self.assertRaises(ValueError):
                shelf.create(self.work, home, dict(name=name))
        (self.work / shelf.ROOT / '练习矿').mkdir(parents=True)
        self.assertNotIn('练习矿', self.groups())
        self.assertIn('练习甲', self.groups())

    def test_preserve_new_explicit_assignment(self):
        self.write()
        self.sessions[2]['teaching'] = False
        home = dict(self.data, projects=list(self.groups().values()))
        shelf.attach(self.work, home, dict(project='练习矿', name='练习甲-独立', pin='3'*64, kind='mine'))
        self.assertEqual(self.groups()['练习矿']['sessions'], ['练习甲','练习乙','练习甲-独立'])
        self.sessions[2]['source_sha256'] = '4'*64
        self.assertIn('练习甲-独立', self.groups())

    def test_quick_entry_needs_exact_source_and_valid_airway(self):
        self.sessions[2]['example'] = 'yunxiu_air'
        q = dict(session='练习甲-独立', source_sha256='3'*64, airway=88)
        self.write(quick=q)
        self.assertEqual(self.groups()[shelf.CLOUD]['quick']['airway'], 88)
        for bad in [dict(q,airway=True),dict(q,airway=-1),dict(q,source_sha256='0'*64)]:
            self.write(quick=bad)
            self.assertNotIn('quick', self.groups()[shelf.CLOUD])

    def test_nav_temp_fits_the_destination_directory(self):
        target = nav.location(self.work)
        save = nav.S.save
        def capture(temp, data):
            self.assertEqual(temp.parent, target.parent)
            self.assertLess(len(temp.name), len(target.name))
            save(temp, data)
        with patch.object(nav.S, 'save', side_effect=capture):
            nav._write(target, {'marker':1})
            nav._write(target, {'marker':2})
        self.assertEqual(json.loads(target.read_bytes()), {'marker':2})
        self.assertEqual(list(target.parent.glob('*.tmp')), [])

    def test_wind_view_scoped_position_and_legacy_chooser(self):
        class Engine:
            work = self.work
            def home(self):
                return dict(projects=[dict(name='练习矿', view='bundle', sessions=['风网一','报告'], roads=[])],
                            sessions=[dict(session='风网一',kind='network',revision='c'*64),
                                      dict(session='风网二',kind='network',revision='d'*64),
                                      dict(session='报告',kind='report',revision='a'*64)],
                            workspace_id=nav.workspace_id(self.work))
        e=Engine()
        wind=dict(project='练习矿',page='network',item='风网一')
        page=nav.request(e,dict(view=wind))
        point=dict(page_stamp=page['stamp'],view=wind,value=dict(pin='c'*64,airway=12))
        def push(p):
            return nav.request(e,dict(workspace_id=nav.workspace_id(e.work),position=p))
        push(point)
        self.assertEqual(nav.request(e,{})['position']['value'],point['value'])
        for wrong in ('报告','风网二','无关'):
            with self.assertRaises(ValueError):
                nav.request(e,dict(view=dict(wind,item=wrong)))
        self.assertTrue(push(dict(point,value=dict(pin='d'*64,airway=12)))['stale'])
        with self.assertRaises(ValueError):
            push(dict(point,value=dict(pin='c'*64,airway=12,frame='all')))
        chooser = dict(wind,item='')
        nav.request(e,dict(view=chooser))
        self.assertTrue(push(point)['stale'])
        current=nav.request(e,{})
        self.assertEqual(current['view'],chooser)
        self.assertNotIn('position',current)

    def test_model_selection_is_scoped(self):
        class Engine:
            work = self.work
            def home(self):
                return dict(projects=[dict(name='练习矿', modelStages=['阶段二','阶段三'],
                                          view='bundle', sessions=['通风组'], roads=[])])
        engine = Engine()
        for page in ['full','m-geology']:
            val = dict(project='练习矿', page=page, item='阶段二')
            nav.request(engine,dict(view=val))
            self.assertEqual(nav.request(engine,{})['view'],val)
            for other in ('通风组','../阶段三','阶段一'):
                with self.assertRaises(ValueError):
                    nav.request(engine,dict(view=dict(val,item=other)))
        with self.assertRaises(ValueError):
            nav.request(engine,dict(view=dict(val,page='mine')))

if __name__ == '__main__':
    unittest.main()
