"""Independent SolidCraft protocol checks using synthetic reports, no native installation."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir(): ROOT=ROOT/'src'
for name in ('solidcraft-control','ventsim-control','3dmine-control'):
    sys.path.insert(0,str(ROOT/'skills'/name/'scripts'))
from solid_live import CadError
from live_sections import Chart, metric
from live_document import Document


def model():
    points = [dict(id=name,x=x,y=y,z=z) for name,x,y,z in (
        ('A',100,110,10),('B',103,114,22),('C',103,114,14),('D',103,114,44))]
    ways = [dict(id=i,**{'from':a,'to':b},width=4.,height=3.) for i,a,b in
            [(1,'A','B'),(2,'B','C'),(3,'C','D')]]
    rows = [dict(airway_id=w['id'],body='S%04d'%w['id'],start_node=w['from'],end_node=w['to'],
             section_xy_mm=[[-2000,-1500],[2000,-1500],[2000,1500],[-2000,1500]],width_m=4.,
             height_m=3.,shape='rectangle',equivalent=False) for w in ways]
    return dict(kind='network',origin_m=[100.,110.,10.],segments=rows),dict(nodes=points,airways=ways)


def fixture(chart,spec):
    # 3-4-12 triangle and two vertical axes. Coordinates below are in mm.
    measurements = [
        ([1500,2000,6000],[1600+10800/13+1500,1200+14400/13+2000,6000+7500/13],156.),
        ([3000,4000,8000],[2000,1500,4000],96.),
        ([3000,4000,19000],[2000,1500,15000],360.)]
    bodies=[]
    for i,(centre,span,volume) in enumerate(measurements,1):
        box={k:[c+sign*s for c,s in zip(centre,span)] for k,sign in [('min',-1),('max',1)]}
        bodies.append(dict(name='S%04d'%i,center_of_mass=centre,bbox=box,volume_mm3=volume*1e9,faces=6,
                 edges=12,vertices=8,face_types={'plane':6},closed=True))
    steps=[]; commands=[];params=[]
    for k,v in chart.parameters(spec).items():
        commands.append(dict(command='parameters.add',params=dict(name=k,expression=metric(v))))
        params.append(dict(name=k,unit='m',value=v*1000,error=False,model=False,expression=metric(v)))
    for j,desc in enumerate(chart.definitions(spec)):
        k=j%3
        title=['Drift_','Grade_','Place_'][k]+'V%03d'%(j//3+1)+('_MC_'+chart.stamp if not j else '')
        steps.append(dict(name=title,id=j+1,type='MoveFeature' if k else 'BoxFeature'))
        data=dict(desc,id=j+1,name=title,suppressed=False,type='move' if k else 'box')
        commands.append(dict(command='timeline.add',params=dict(feature=data)))
    return (dict(units='mm',truncated=False,bodies_truncated=False,timeline_truncated=False,
                 marker=9,timeline_total=9,timeline=steps,bodies_total=3,bodies=bodies,active_sketch=False,params=params),
            dict(omitted=[],path='',steps=len(commands),script=dict(commands=commands)))


class Client:
    def __init__(self,path,proof,history):
        self.items=[dict(path=str(path),document_id='station')]
        self.rev=90
        self.proof,self.history = proof,history
        self.drift=False
        self.writes=0

    def cmd(self,method,doc=None):
        if method=='document.list': return {'documents':self.items}
        if doc!='station': raise AssertionError('wrong document')
        if method=='document.revision':return dict(document_id=doc,revision=self.rev)
        if method=='timeline.export_script':
            if self.drift:self.rev+=1
            return self.history
        raise AssertionError('unsupported read '+method)

    def tool(self,name,**kwargs):
        if name=='inspect_design':return self.proof
        self.writes+=1
        raise AssertionError('unexpected write')


class NativeModel(unittest.TestCase):
    def setUp(self):
        self.mod,self.spec = model()
        self.chart=Chart.from_model(self.mod,'71331A5B98D0A002')
        self.report,self.hist=fixture(self.chart,self.spec)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/'test.sc'
        self.path.write_bytes(b'fixture')
        self.client=Client(self.path,self.report,self.hist)
        self.doc=Document(self.client,self.path,self.chart)

    def test_positive_independent_grade_and_vertical_geometry(self):
        self.doc.sample(self.spec,None,baseline=True)
        self.assertEqual(self.doc.proof['bodies'],3)
        self.assertEqual(self.doc.proof['parameters'],18)
        self.assertEqual(self.doc.proof['features'],9)
        self.assertLess(self.doc.proof['max_position_error_mm'],1.e-8)
        self.assertFalse(self.doc.changed())
        self.assertEqual(self.doc.write(self.spec,self.spec),0)

    def test_revision_race_and_replaced_document(self):
        self.doc.sample(self.spec,None,baseline=True)
        self.client.drift=True
        with self.assertRaisesRegex(CadError,'修改'):self.doc.sample(self.spec,None)
        with self.assertRaises(CadError):self.doc.write(self.spec,self.spec)
        self.assertEqual(self.client.writes,0)
        self.client.items*=2
        with self.assertRaises(CadError):self.doc.identify()
        self.client.items=self.client.items[:1]
        self.client.items[0]['document_id']='new'
        with self.assertRaises(CadError):self.doc.identify()
        self.client.items[0]={'document_id':'station','path':str(self.path.with_name('different.sc'))}
        with self.assertRaises(CadError):self.doc.identify()

    def test_corrupted_or_incomplete_geometry(self):
        for mutate in (
             lambda r:r.update(marker=8),lambda r:r.update(truncated=True),
             lambda r:r.update(timeline_truncated=True),lambda r:r.update(units='m'),
             lambda r:r['timeline'][2].update(suppressed=True),lambda r:r['timeline'][3].update(error=True),
             lambda r:r['bodies'][0].update(volume_mm3=156.001e9),
             lambda r:r['bodies'][0].update(edges=13),lambda r:r['bodies'][1].update(name='S0001'),
             lambda r:r['bodies'][1].update(center_of_mass=[0,0,float('nan')]),
             lambda r:r['bodies'][2]['bbox'].update(max=[3000,4000,15000])):
            r=deepcopy(self.report)
            mutate(r)
            with self.subTest(mutate=mutate),self.assertRaises(CadError):self.chart.verify(self.spec,r)

    def test_receive_independent_values_only(self):
        rows=self.report['params']
        values={x['name']:x for x in rows}
        values['E_B'].update(value=103500.,expression='103.5 m')
        values['W_V002'].update(value=4200.,expression='420 cm')
        delta=self.chart.read_parameters(self.spec,self.report)
        self.assertEqual(delta,{'edge:2:width':4.2,'node:B':[103.5,114.,22.]})
        for change in [dict(unit='ft'),dict(value=True),dict(expression='E_B / 2'),dict(expression='2+1'),
                       dict(value=float('inf')),dict(model=True),dict(error='warning'),dict(name='X')]:
            rec=deepcopy(self.report)
            rec['params'][0].update(change)
            with self.subTest(change=change),self.assertRaises(CadError):self.chart.read_parameters(self.spec,rec)
        for sub in (rows[:1]+rows,rows[:-1]):
            with self.assertRaises(CadError):self.chart.read_parameters(self.spec,{'params':sub})

    def test_formulas_can_never_be_imported_from_an_untrusted_export(self):
        self.hist['script']['commands'][-1]['params']['feature']['translate'][0]='0'
        with self.assertRaisesRegex(CadError,'公式'):self.doc.sample(self.spec,None)
        self.hist['script']['commands'][-1]['command']='file.save'
        with self.assertRaises(CadError):self.doc.sample(self.spec,None)
        self.assertEqual(self.client.writes,0)
        self.assertEqual(self.path.read_bytes(),b'fixture')

    def test_joint_interference_and_unrelated_crossing(self):
        data=dict(checked=3,truncated=False,unchecked=[],budget_exceeded=False,pairs_not_checked=0,
                  interferences=[{'a':'S0001','b':'S0002'},{'a':'S0001','b':'S0003'}],count=2)
        joint,other=self.chart.crossings(data)
        self.assertEqual(joint[0][:2],['S0001','S0002'])
        self.assertEqual(other,[['S0001','S0003']])
        with self.assertRaises(CadError):self.chart.crossings(dict(data,count=3))
        data['interferences'][1]={'a':'S0002','b':'S0001'}
        with self.assertRaises(CadError):self.chart.crossings(data)

    def test_adapter_scope_and_safe_names(self):
        with self.assertRaises(CadError):Chart.from_model(self.mod,'not valid')
        with self.assertRaises(CadError):Chart.from_model(self.mod,self.chart.stamp,[1,1])
        with self.assertRaises(CadError):Chart.from_model(self.mod,self.chart.stamp,[4])
        self.mod['segments'][0]['start_node']='入口1'
        ch=Chart.from_model(self.mod,self.chart.stamp)
        self.assertTrue(all(n.startswith('E_MC') for n,_,_ in ch.nodes.values()))
        self.mod['segments'][0]['equivalent']=True
        with self.assertRaises(CadError):Chart.from_model(self.mod,self.chart.stamp)
        self.mod['segments'][0]['equivalent']=False
        self.mod['segments'][0]['section_xy_mm'][1][0]+=2
        with self.assertRaises(CadError):Chart.from_model(self.mod,self.chart.stamp)


if __name__=='__main__':unittest.main()
