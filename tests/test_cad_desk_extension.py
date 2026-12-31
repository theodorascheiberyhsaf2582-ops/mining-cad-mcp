"""Local workbench UI extensions. Tests are self-contained and never touch user projects."""
import csv
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))
import desk_api as api
import desk_navigation as nav
import project_shelf


class DeskExtension(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root/'local')))
        self.work = self.root/'教学副本'
        self.work.mkdir()
        self.workspace = nav.workspace_id(self.work)
        self.h = dict(workspace_id=self.workspace,
                      projects=[dict(name='甲矿', roads=['运输道路'], sessions=['已有风网'])],
                      roads=[dict(name='运输道路', stations=101, sha256='a'*64)],
                      sessions=[dict(session='已有风网', revision='b'*64)])
        self.host = SimpleNamespace(work=self.work, home=lambda:self.h)
    def call(self,**args):
        return nav.request(self.host,args)
    def page(self,page='road'):
        view=dict(project='甲矿',page=page,item={'road':'运输道路','mine':'已有风网','about':''}[page])
        record=self.call(view=view)
        return dict(view=view,page_stamp=record['stamp'])
    def test_theme_is_local_scoped_and_guarded(self):
        self.assertEqual(nav.desk_theme(self.work),'light')
        self.call(workspace_id=self.workspace,theme='dark')
        self.assertEqual(nav.desk_theme(self.work),'dark')
        self.assertEqual(nav.desk_theme(self.root/'另一工作区'),'light')
        for kw in [dict(workspace_id='bad',theme='dark'),dict(workspace_id=self.workspace,theme='auto'),
                   dict(workspace_id=self.workspace,theme='dark',extra=True)]:
            with self.assertRaises(ValueError):self.call(**kw)
        self.assertFalse(list(self.work.iterdir()))
        self.call(workspace_id=self.workspace,theme='light')
        self.assertEqual(nav.desk_theme(self.work),'light')
    def test_focus_is_separate_and_ignored_after_changing_page(self):
        slot=self.page()
        original=nav.location(self.work).read_bytes()
        point=dict(slot,value=dict(pin='a'*64,index=54,profile='route'))
        saved=self.call(workspace_id=self.workspace,position=point)
        self.assertEqual(nav.location(self.work).read_bytes(),original)
        self.assertEqual(self.call()['position'],saved)
        mine=self.page('mine')
        self.assertNotIn('position',self.call())
        self.assertTrue(self.call(workspace_id=self.workspace,position=point)['stale'])
        value=dict(airway=88,pin='b'*64)
        self.call(workspace_id=self.workspace,position=dict(mine,value=value))
        self.assertEqual(self.call()['position']['value'],value)
        self.assertFalse(list(self.work.iterdir()))
        nav._spot_path(nav.location(self.work)).write_bytes(b'bad')
        self.assertEqual(self.call()['view'],mine['view'])
        self.assertNotIn('position',self.call())
    def test_explicit_road_framing_is_optional_and_replayable(self):
        page=self.page()
        value=dict(index=54,pin='a'*64,profile='route')
        def save(data):
            return self.call(workspace_id=self.workspace,position=dict(page,value=data))
        old=save(value)
        self.assertEqual(self.call()['position']['value'],value)
        for frame in ('station','all','station'):
            selection=dict(value,frame=frame)
            current=save(selection)
            self.assertNotEqual(old['stamp'],current['stamp'])
            self.assertEqual(self.call()['position']['value'],selection)
            self.assertEqual(old['page_stamp'],current['page_stamp'])
            old=current
        for invalid in (None,True,[],{},'focus','url','file','',0,1):
            with self.assertRaises(ValueError):save(dict(value,frame=invalid))
        self.assertEqual(self.call()['position'],old)
        self.assertTrue(save(dict(value,frame='station',pin='f'*64))['stale'])
        self.assertTrue(save(dict(value,frame='all',index=101))['stale'])
        mine=self.page('mine')
        with self.assertRaises(ValueError):
            self.call(workspace_id=self.workspace,
                      position=dict(mine,value=dict(pin='b'*64,airway=88,frame='station')))
        self.assertTrue(save(dict(value,frame='all'))['stale'])
        self.assertNotIn('position',self.call())
        self.assertFalse(list(self.work.iterdir()))

    def test_invalid_and_stale_positions_do_not_replace_valid_selection(self):
        slot=self.page()
        value=dict(pin='a'*64,index=45,profile='cross')
        call=lambda v:self.call(workspace_id=self.workspace,position=dict(slot,value=v))
        saved=call(value)
        for bad in [dict(index=-1),dict(index=True),dict(index=2.2),dict(pin='bad'),dict(profile='file'),
                    dict(extra='x'),dict(airway=5)]:
            with self.assertRaises(ValueError):call(dict(value,**bad))
        for change in [dict(index=101),dict(pin='b'*64)]:
            self.assertTrue(call(dict(value,**change))['stale'])
        self.h['projects'][0]['tabs']={'hide':['road']}
        self.assertTrue(call(value)['stale'])
        self.assertEqual(self.call()['position'],saved)
        with self.assertRaises(ValueError):
            self.call(workspace_id='d'*64,position=dict(slot,value=value))
    def test_pit_lesson_needs_explicit_marker_and_layers(self):
        folder=self.work/'全矿项目'/'试验露天矿'
        folder.mkdir(parents=True)
        (folder/'项目入口.json').write_text(json.dumps(dict(schema='desk-project/1',name=folder.name)),'utf8')
        marker=folder/'教学示例.json'
        valid=dict(schema='desk-teaching/1',name=folder.name,fictional=True,kind='pit')
        def group():
            rows=project_shelf.catalog(self.work,dict(sessions=[],roads=[]))
            return next(g for g in rows if g['name']==folder.name)
        marker.write_text(json.dumps(valid),'utf8')
        self.assertNotIn('lesson',group())
        with patch.object(project_shelf.PM,'overview',side_effect=lambda b,g:g.update(modules=[dict(id='pit',count=1)],view='bundle')):
            self.assertEqual(group().get('lesson'),'pit')
            for item in [dict(name='不同项目'),dict(unknown='xyz'),dict(kind='mine'),dict(fictional=1)]:
                marker.write_text(json.dumps(dict(valid,**item)),'utf8')
                self.assertNotIn('lesson',group())
            marker.write_text('broken','utf8')
            self.assertEqual(group()['view'],'bundle')
            self.assertNotIn('lesson',group())
    def test_export_reads_sealed_rows_only_after_checking_bounds_and_revision(self):
        rows=[dict(station=ch,side=side,offset=2 if side=='right' else -2,
                   design_z=100,ground_z=100+gap,gap_m=gap)
              for ch,side,gap in [(10,'right',1),(-2,'left',2),(8,'left',-3),(3,'left',.5)]]
        sha='5'*64
        args=dict(workspace_id=self.workspace,kind='road_ends',name='道路',sha256=sha,side='left',
                  sign='all',order='magnitude',count=3)
        folder=self.work/'工作台导出'
        with patch.object(api.R,'verify') as verify,patch.object(api.R,'metadata',return_value=(None,dict(ground_checked=True,open_ends=rows),sha)):
            for change in [dict(count=True),dict(sha256='3'*64),dict(side='in'),dict(sign='x'),dict(count=2),
                           dict(order='name'),dict(workspace_id='d'*64),dict(path='other.csv')]:
                with self.assertRaises(ValueError):api._export_road_ends(self.work,dict(args,**change))
                self.assertFalse(folder.exists())
            saved=api._export_road_ends(self.work,args)
            verify.assert_called_with(self.work,'道路',sha)
            out=Path(saved['file'])
            self.assertEqual(out.parent,folder)
            self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(),saved['sha256'])
            with out.open('r',encoding='utf-8-sig',newline='') as f:doc=list(csv.reader(f))
            self.assertEqual(len(doc),4)
            self.assertEqual([r[0] for r in doc[1:]],['K0+008.000','−K0+002.000','K0+003.000'])
            self.assertEqual([float(r[-2]) for r in doc[1:]],[-3.,2.,.5])
            self.assertTrue(all(r[2]=='左' and r[-1]==sha for r in doc[1:]))
            rows[0]['ground_z']+=1
            with self.assertRaises(ValueError):api._export_road_ends(self.work,args)
            self.assertEqual(list(folder.iterdir()),[out])

    def test_plan_samples_match_exact_indices_and_keep_alert_bounds(self):
        from copy import deepcopy
        count=4528
        card=dict(station_count=count,open_ends=2,ground_checked=True,triangles=321)
        points=[v for i in range(count) for v in (i-10,2*i,10 if i==123 else -23 if i==521 else 0)]
        rows=[[i/2,i,0,0,0,1,[],[],0.,0.] for i in range(count)]
        rows[39][8]=None;rows[120][9]=-2.
        doc=dict(schema="mining-road-view/1",origin=[35000000,3100000,1000],points=points,sections=rows,
                 gaps=[[19.5,'left',None],[60,'right',-2.]])
        before=deepcopy(doc)
        result=nav._plan_summary(doc,card)
        idx=[i[0] for i in result['points']]
        self.assertEqual(doc,before)
        self.assertLessEqual(len(idx),720)
        self.assertEqual(idx,sorted(set(idx)))
        self.assertTrue({0,39,120,123,521,count-1}<=set(idx))
        self.assertEqual(result['worst'],[120,'right',-2.])
        self.assertEqual(result['unknown'],1)
        self.assertEqual(result['sides'],[1,1])
        self.assertEqual(result['low'],521);self.assertEqual(result['high'],123)
        for i,x,e,n,z,mask in result['points']:
            self.assertEqual([e,n,z-1000],points[3*i:3*i+3])
            self.assertEqual(x,rows[i][0])
            self.assertEqual(mask,{39:1,120:2}.get(i,0))
        for key,value in [('gaps',[[19.5,'left',None]]*2),('points',[None]),
                          ('origin',[0,float('nan'),0]),('schema','other')]:
            with self.assertRaises(ValueError):nav._plan_summary(dict(doc,**{key:value}),card)
        rows[2][0]=rows[1][0]
        with self.assertRaises(ValueError):nav._plan_summary(doc,card)

    def test_plan_only_reads_the_verified_road_in_the_selected_project(self):
        import gzip, sync_roads
        query=dict(sha256='a'*64,project='甲矿',name='运输道路',workspace_id=self.workspace)
        doc=dict(schema='mining-road-view/1',points=[0,0,1],sections=[[0,0,0,0,0,0,[],[],None,None]],
                 gaps=[],origin=[1,2,3])
        with patch.object(sync_roads,'Road') as road:
            for changes in [dict(sha256='b'*64),dict(name='外部文件'),dict(project='乙矿'),
                            dict(workspace_id='0'*64),dict(path='local')]:
                with self.assertRaises(ValueError):self.call(road_outline=dict(query,**changes))
            self.h['projects'][0]['tabs']={'hide':['road']}
            with self.assertRaises(ValueError):self.call(road_outline=query)
            self.h['projects'][0].pop('tabs')
            road.assert_not_called()
            r=road.return_value
            r.open.return_value={'info':dict(station_count=1,open_ends=None,triangles=5,ground_checked=False)}
            r.data=gzip.compress(json.dumps(doc).encode())
            before=list(self.work.iterdir())
            plan=self.call(road_outline=query)
            self.assertEqual(plan['points'],[[0,0,0,0,4,0]])
            self.assertFalse(plan['ground']);self.assertIsNone(plan['worst'])
            self.assertEqual(list(self.work.iterdir()),before)
            r.open.assert_called_once_with(self.work,'运输道路','a'*64)
            r.data=b'not gzipped'
            with self.assertRaises(ValueError):self.call(road_outline=query)

if __name__=='__main__':
    unittest.main()
