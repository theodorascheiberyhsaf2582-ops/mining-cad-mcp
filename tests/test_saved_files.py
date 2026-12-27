"""Repeatable teaching-fixture tests. Vendor programs are never opened in a desktop window."""
from pathlib import Path
import sys, os, tempfile, json, gzip, shutil, hashlib, math, time
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir():ROOT=ROOT/'src'
for mod in ("3dmine-control","ventsim-control","solidcraft-control","hintcad-control","mining-cad"):
    sys.path.insert(0,str(ROOT/"skills"/mod/"scripts"))
import desk_api as A
import mine_mcp as rpc
import mine_link as L
import sync_store as S
import sync_model as M
import sync_roads as roads
import native_geometry as ng
import native_cab as cab

def move_end(f,layer,easting):
    raw=f.read_bytes()
    if f.suffix=='.3dp':
        parts=cab.unpack(raw)
        raw=parts[cab.STRINGS]
    lines=ng._read_strings(raw)
    obj,=[s for s in lines if s.layer==layer]
    point=(easting,*obj.vertices[-1][1:])
    lines[lines.index(obj)]=ng.String(layer,obj.vertices[:-1]+(point,))
    strings=ng._write_strings(ng.Model(lines,[],{s.layer:(255,201,0) for s in lines},[]))
    if f.suffix=='.3dp':
        parts[cab.STRINGS]=strings
        return cab.pack(parts)
    return strings

def vsm(f,way,updates):
    raw=f.read_bytes()
    if raw.startswith(b'\x1f\x8b'):raw=gzip.decompress(raw)
    rows=raw.decode('utf-8-sig').splitlines()
    at,=[j for j,x in enumerate(rows) if x.startswith('MAIN\t')]
    cols=rows[at].split('\t')
    for j in range(at+1,len(rows)):
        if rows[j]=='END\tMAIN':raise ValueError("airway")
        fields=rows[j].split('\t')
        if int(fields[cols.index('Unique No')])!=way:continue
        for k,v in updates.items():fields[cols.index(k)]=str(v)
        break
    rows[j]='\t'.join(fields)
    return gzip.compress(('\r\n'.join(rows)+'\r\n').encode(),mtime=0)

class SavedFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.root.cleanup)
        cls.fixture=Path(cls.root.name)/'教学'
        cls.name='通风复核'
        cls.da=L.mod("drift_assembly")
        # The main tests must also work on a fresh machine with no installed CAD.
        cls.block=patch.object(cls.da.ds,"_engine",return_value=(None,"模拟缺少本机引擎"))
        cls.block.start()
        cls.addClassCleanup(cls.block.stop)
        cls.initial=S.create(cls.fixture,cls.name,demo=True)

    def setUp(self):
        location=tempfile.TemporaryDirectory()
        self.addCleanup(location.cleanup)
        self.work=Path(location.name)/'项目'
        shutil.copytree(self.fixture,self.work)
        self.root_path=self.work/S.ROOT/self.name
        self.wd=self.root_path/S.WORK
        self.three=self.wd/'geometry.3dp'
        self.lines=self.wd/'geometry.3ds'
        self.network=self.wd/'network.vsm'
    def state(self):return S.status(self.work,self.name,inspect=True,verify=True)
    def edit(self,field,value):
        return S.apply(self.work,self.name,self.initial["revision"],mode='edit',
            changes=[dict(airway_id=11,field=field,value=value)])
    def publish(self,state,**kw):
        return S.apply(self.work,self.name,state['revision'],ticket=state['ticket'],**kw)
    def test_axis_then_stale_and_rollback(self):
        v1=self.state()
        old=move_end(self.lines,"AX_V12",40)
        self.three.write_bytes(move_end(self.three,"AX_V11",36))
        state=self.state()
        self.assertEqual(state["state"],"ready")
        result=self.publish(state)
        self.assertEqual(result["model"]["segments"][10]["length_m"],28)
        self.assertNotEqual(result["model"]["generation"],v1["model"]["generation"])
        self.lines.write_bytes(old)
        self.assertEqual(self.state()["state"],"blocked")
        with self.assertRaises(ValueError):self.publish(self.state())
        result=self.publish(self.state(),mode="reset")
        self.assertTrue(any(f.read_bytes()==old for f in (self.root_path/S.TX).glob('*/changes/geometry.3ds')))
        taken=S.apply(self.work,self.name,result["revision"],mode="restore",revision_no=1)
        self.assertEqual(taken["model"]["segments"][10]["length_m"],26)
        self.assertEqual(S.audit(self.work,self.name)['checked'],4)
    def test_conflict_ticket_and_explicit_resolution(self):
        self.three.write_bytes(move_end(self.three,"AX_V11",36))
        self.lines.write_bytes(move_end(self.lines,"AX_V11",37))
        p=self.state()
        self.assertEqual(p['state'],'conflict')
        self.assertEqual(set(p['conflicts']),{'node:J'})
        with self.assertRaises(ValueError):self.publish(p)
        self.lines.write_bytes(move_end(self.lines,"AX_V11",38))
        with self.assertRaises(ValueError):self.publish(p,mode="resolve",choice="strings")
        r=self.publish(self.state(),mode="resolve",choice="strings")
        self.assertAlmostEqual(r["model"]["segments"][10]["length_m"],30)
        with self.assertRaises(ValueError):self.edit('length_m',28)
    def test_dependency_and_audit(self):
        doc=self.initial["model"]
        with self.assertRaises(ValueError):
            M.manual(doc,[dict(airway_id=11,field='length_m',value=30),
                          dict(airway_id=11,field='start_m',value=[9,24,111])])
        with self.assertRaises(ValueError):self.edit("k_kg_m3",float("nan"))
        with self.assertRaises(ValueError):self.edit("end_m",[8,24,111])
        a=self.edit("k_kg_m3",.016)
        self.assertEqual(a["model"]["generation"],doc["generation"])
        self.assertFalse(a["native_solver_verified"])
        self.assertFalse(a['components']['solidcraft'])
        r=S.status(self.work,self.name,revision_no=1)
        (Path(r["folder"])/"model.json").write_bytes(b"bad")
        with self.assertRaises(ValueError):S.audit(self.work,self.name)
    def test_idle_polls_do_not_keep_reopening_unchanged_siblings(self):
        watch=S.Watcher(self.work)
        self.addCleanup(watch.close)
        with patch.object(S.time,"monotonic",return_value=20) as clock:
            start=watch.poll(self.name)
            self.assertEqual(start["state"],"clean")
            payload=move_end(self.three,"AX_V11",36)
            fixture=move_end(self.lines,"AX_V11",39)
            opened=[]
            original=Path.open
            def record(p,*args,**kwargs):
                if p.parent==self.wd:opened.append(p.name)
                return original(p,*args,**kwargs)
            with patch.object(Path,'open',record):
                self.assertEqual(watch.poll(self.name)['ticket'],start['ticket'])
                self.assertEqual(opened,[])
                tmp=self.wd/'first.tmp'
                tmp.write_bytes(payload)
                os.replace(tmp,self.three)
                opened.clear()
                self.assertEqual(watch.poll(self.name)['pending'],['3dmine'])
                self.assertTrue(watch.poll(self.name)['settling'])
                self.assertEqual(opened,[])
                tmp.write_bytes(fixture)
                os.replace(tmp,self.lines)
                opened.clear()
                clock.return_value=20.21
                self.assertEqual(set(watch.poll(self.name)['pending']),{'3dmine','strings'})
                clock.return_value=20.37
                self.assertTrue(watch.poll(self.name)['settling'])
                self.assertEqual(opened,[])
                clock.return_value=21
                fresh=watch.poll(self.name)
                self.assertFalse(fresh.get('settling'))
                self.assertIn(self.lines.name,opened)
                self.assertEqual(fresh['ticket'],self.state()['ticket'])
        self.assertEqual(self.state()['state'],'conflict')
        self.assertEqual(S._record(self.root_path)['history'][-1]['no'],1)

    def test_poll_hints_expire_and_never_authorize_a_write(self):
        watch=S.Watcher(self.work)
        self.addCleanup(watch.close)
        old=watch._stamps(self.root_path,S._record(self.root_path))
        with patch.object(watch,'_stamps',return_value=old),patch.object(S.time,'monotonic',return_value=10) as clock:
            initial=watch.poll(self.name)
            unchanged_size=bytearray(self.lines.read_bytes())
            unchanged_size[-1]^=1
            self.lines.write_bytes(unchanged_size)
            self.assertEqual(watch.poll(self.name)['ticket'],initial['ticket'])
            with self.assertRaises(ValueError):self.edit("length_m",42)
            self.assertEqual(self.state()['pending'],['strings'])
            clock.return_value=16
            self.assertEqual(watch.poll(self.name)['pending'],['strings'])
        self.assertEqual(S._record(self.root_path)['history'][-1]['no'],1)

    def test_watch_prevents_two_writers_and_waits_for_stable_file(self):
        watch=S.Watcher(self.work,interval=.04,settle=.45)
        other=S.Watcher(self.work)
        self.addCleanup(other.close)
        self.addCleanup(watch.close)
        watch.start(self.name)
        if os.name=='nt':
            with self.assertRaises(ValueError):other.start(self.name)
        chunk=move_end(self.lines,"AX_V11",39)
        self.lines.write_bytes(chunk[:120])
        time.sleep(.18)
        self.assertEqual(S._record(self.root_path)['history'][-1]['no'],1)
        self.lines.write_bytes(chunk)
        end=time.monotonic()+25
        while S._record(self.root_path)['history'][-1]['no']==1 and time.monotonic()<end:time.sleep(.1)
        watch.pause()
        self.assertEqual(self.state()["model"]["segments"][10]["length_m"],31)
        self.assertEqual(self.state()["no"],2)
        self.assertTrue(other.start(self.name)['enabled'])
    def test_failed_write_and_damaged_backup(self):
        original=self.three.read_bytes()
        move=S._newmove
        def interrupt(src,dest,root):
            move(src,dest,root)
            if dest==self.three:raise RuntimeError("simulated interruption")
        with patch.object(S,"_newmove",interrupt),patch.object(S,"recover",return_value=None):
            with self.assertRaises(RuntimeError):self.edit("length_m",29)
        state=self.state();self.assertEqual(state['state'],'interrupted')
        backup,=list((self.root_path/S.TX).glob("*/before/geometry.3dp"))
        backup.write_bytes(b'damaged')
        recovered=S.apply(self.work,self.name,state["revision"],mode='recover')
        self.assertEqual(recovered['state'],'clean')
        self.assertEqual(self.three.read_bytes(),original)
        self.assertTrue(S.audit(self.work,self.name)['clean'])
    def test_unavailable_zero_byte_save_and_offline_export(self):
        self.lines.write_bytes(b'')
        state=self.state()
        self.assertEqual(state['state'],'blocked')
        desk=A.Desk(self.work)
        self.addCleanup(desk.close)
        with self.assertRaises(ValueError):desk.export(dict(session=self.name,revision=state['revision']))
        data=self.publish(state,mode="reset")
        receipt=desk.export(dict(session=self.name,revision=data['revision']))
        html=Path(receipt['file']).read_text('utf8')
        self.assertIn("Length_S0011",html)
        self.assertNotIn(str(self.work),html)
        self.assertEqual(L.sha(Path(receipt['file'])),receipt["sha256"])
    def test_partial_and_replayed_vsm(self):
        if not self.network.exists():self.skipTest("No local verified VSM template")
        raw=self.network.read_bytes()
        def balanced(north):
            self.network.write_bytes(raw)
            rates=[20,20,north,north,20-north,20-north,20,20,20,20,0,0]
            for way,value in enumerate(rates,1):
                self.network.write_bytes(vsm(self.network,way,dict(Quantity=value)))
            return self.network.read_bytes()
        valid=balanced(11)
        self.network.write_bytes(raw)
        partial=vsm(self.network,2,dict(Quantity=11))
        content=gzip.decompress(valid)
        bad=gzip.compress(content[:content.index(b'END\tMAIN')]+b'END\tMAIN\r\n')
        for invalid in (partial,bad,raw[:11],vsm(self.network,11,{'Resistance':10}),vsm(self.network,11,{'Fan Power':9,'Quantity':32})):
            self.network.write_bytes(invalid)
            self.assertEqual(self.state()['state'],'blocked')
        for value in [11,13]:
            balanced(value)
            self.assertEqual(self.state()['state'],'ready')
            data=self.publish(self.state())
            self.assertEqual([s["saved_m3s"] for s in data["model"]["segments"]],
                             [20,20,value,value,20-value,20-value,20,20,20,20,0,0])
            self.assertFalse(data['native_solver_verified'])
        self.network.write_bytes(raw)
        self.assertEqual(self.state()['state'],'blocked')
        for copy in (valid,gzip.compress(content,mtime=222),content):
            self.network.write_bytes(copy)
            self.assertEqual(self.state()['state'],'blocked')
            self.assertEqual(self.state()['no'],3)
    def test_unmapped_changes_require_human_review(self):
        if not self.network.exists():self.skipTest("No local verified VSM template")
        self.network.write_bytes(vsm(self.network,2,{'Primary Layer':33}))
        self.assertEqual(self.state()["state"],"no_change")
        self.lines.write_bytes(move_end(self.lines,"AX_V11",36))
        state=self.state()
        self.assertEqual(state["state"],"review")
        self.assertEqual(state["unmapped"],["ventsim"])
    def test_offline_without_vendor_runtime(self):
        with patch.object(L.mod('vent_bridge'),"home",return_value=self.work/'no-template'):
            result=S.create(self.work,"单机",demo=True)
            self.assertEqual(set(result["inputs"]),{"strings","3dmine"})
            self.assertFalse(result["model"]["verified"])
            self.assertEqual(result["model"]["segments"][2]["independent_m3s"],10)
            self.assertTrue(S.audit(self.work,"单机")['clean'])

if __name__=="__main__":unittest.main()
