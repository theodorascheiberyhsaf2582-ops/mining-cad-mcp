"""Offline draft, cross-process and assisted native round trips on training data only."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT/"src"
for skill in ("3dmine-control","mining-cad","ventsim-control","solidcraft-control"):
    sys.path.insert(0,str(ROOT/"skills"/skill/"scripts"))

import desk_api
import mine_link as L
import sync_model as M
import sync_live as R
import sync_native_live as N
import sync_live_api as API
import sync_store as S


class WorkingCopy(unittest.TestCase):
    def setUp(self):
        where = tempfile.TemporaryDirectory()
        self.addCleanup(where.cleanup)
        self.root = Path(where.name).resolve()
        self.vent = L.mod("vent_bridge")
        for item in (patch.object(self.vent,"template",side_effect=self.vent.VError("offline")),
                     patch.object(L.mod("drift_solid"),"_engine",return_value=(None,"offline"))):
            item.start()
            self.addCleanup(item.stop)
        self.desk = desk_api.Desk(self.root)
        self.addCleanup(self.desk.close)
        self.hub = API.Hub(self.root)
        self.addCleanup(self.hub.close)
        new = self.desk.request("new",dict(session="试验",demo=True))
        self.ref = dict(session=new["session"],revision=new["revision"])
        self.data = self.call("state",airway_id=3)
        self.room = self.hub.room
        self.zero = self.data["live_revision"]

    def call(self,action,**kw):
        return self.hub.request("live_"+action,dict(self.ref,**kw),tool=True)

    def edit(self,x,*,index=3,field="width_m",pin=None):
        return self.call("edit",live_revision=pin or self.zero,
                         changes=[dict(airway_id=index,field=field,value=x)])

    def test_atomic_edit_undo_fork_and_stale_version(self):
        published = S.status(self.root,"试验",verify=True,inspect=True)
        original = deepcopy(published["model"])
        a = self.edit(4.7)
        self.assertEqual(a["affected"],[3])
        self.assertEqual(a["seq"],1)
        with self.assertRaisesRegex(L.LinkError,"草稿已更新"):
            self.edit(3.5)
        b = self.desk.request("live_state",dict(self.ref,airway_id=3))
        self.assertEqual(b["segment"]["width_m"],4.7)
        self.assertIsNone(b["segment"]["saved_m3s"])
        self.assertEqual(b["live_revision"],a["live_revision"])
        self.assertTrue(self.call("state",since=a["live_revision"])["same"])
        self.call("publish",live_revision=a["live_revision"],new_session="衍生")
        self.assertEqual(S.status(self.root,"试验",verify=True,inspect=True)["model"],original)
        self.assertTrue(S.audit(self.root,"衍生")["clean"])
        c=self.call("undo",live_revision=a["live_revision"])
        self.assertEqual((c["seq"],c["affected"],c["dirty"]),(2,[],False))
        self.assertNotEqual(c["live_revision"],self.zero)
        with self.assertRaises(L.LinkError):
            self.call("undo",live_revision=c["live_revision"])

    def test_failed_rebuild_does_not_commit(self):
        first = self.edit(4.2)
        before = self.room.file.read_bytes()
        with patch.object(self.room,"project",side_effect=L.LinkError("试算未收敛")):
            with self.assertRaisesRegex(L.LinkError,"试算未收敛"):
                self.edit(4.3,pin=first["live_revision"])
        self.assertEqual(self.room.file.read_bytes(),before)
        with self.assertRaises(ValueError):
            self.edit([1.,True,2.],field="end_m",pin=first["live_revision"])
        self.assertEqual(self.call("state")["live_revision"],first["live_revision"])

    def test_corruption_fork_rewind_and_pending_source(self):
        a = self.edit(4.5)
        f = self.room.file
        old = f.read_bytes()
        self.edit(4.6,pin=a["live_revision"])
        newest = f.read_bytes()
        f.write_bytes(old)
        with self.assertRaisesRegex(L.LinkError,"回退"):
            self.call("state")
        f.write_bytes(newest)
        item = json.loads(newest)
        item["events"][-1]["source"]="invented"
        del item["live_revision"]
        S.write(f,R._signed(item))
        with self.assertRaisesRegex(L.LinkError,"事件"):
            R.Room(self.root,**self.ref).snapshot()
        f.write_bytes(newest)
        work = next(p for p in (self.room.root/S.WORK).rglob("*") if p.is_file())
        work.write_bytes(work.read_bytes()+b" changed")
        with self.assertRaises(L.LinkError):
            self.call("state")

    def test_history_bound_and_restore(self):
        pin = self.zero
        for i in range(27):
            r = self.edit(4.1+i/100,pin=pin)
            pin = r["live_revision"]
        saved,spec = R.Room(self.root,**self.ref).snapshot(verify=True)
        self.assertEqual((len(saved["events"]),len(saved["undo"])),(24,24))
        self.assertEqual(saved["events"][0]["seq"],4)
        self.assertAlmostEqual(M.fields(spec)["edge:3:width"],4.36,places=12)
        after=self.call("reset",live_revision=pin)
        self.assertFalse(after["dirty"])
        self.assertEqual(self.call("undo",live_revision=after["live_revision"])["affected"],[3])

    def test_other_process_temporarily_holds_lock(self):
        # A real file lock in a second interpreter previously stopped the native worker.
        hold=("import time,sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);"
              "import sync_store as S;lock=S.locked(Path(sys.argv[2]));lock.__enter__();"
              "print('OK',flush=True);time.sleep(.34);lock.__exit__(None,None,None)")
        flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
        with subprocess.Popen([sys.executable,"-IBX","utf8","-c",hold,str(Path(S.__file__).parent),
                              str(self.room.root)],creationflags=flags,stdout=subprocess.PIPE) as p:
            self.assertEqual(p.stdout.readline().strip(),b"OK")
            with self.assertRaises(S.SessionBusy):
                with S.locked(self.room.root):self.fail()
            self.assertEqual(self.edit(4.6)["seq"],1)
            self.assertEqual(p.wait(5),0)

    def sample(self,width=4.,height=3.):
        r=self.data["segment"]
        return dict(id=100,leaf="test.vsm",count=1,length=round(r["length_m"],1),airway_id=3,
                    index=2,name=r["airway_name"],start=r["start_node"],end=r["end_node"],
                    width=width,height=height,area=round(width*height,1),section="方形",type="自定义",
                    blockage=0,rotation=0,fill=0,parallel=1,editing=False)

    def apply(self,mode,obs,pin=None,**kw):
        return self.call("selection",app="3dmine" if "axes" in obs else "ventsim",
            mode=mode,live_revision=pin or self.zero,readings=[obs,deepcopy(obs)],**kw)

    def test_ventsim_rectangle_review_and_confirmation(self):
        sample = self.sample()
        self.assertEqual(self.apply("bind",sample)["phase"],"bound")
        a=self.edit(4.5)
        out=self.apply("review",sample,a["live_revision"])
        self.assertEqual(out["outgoing"],{"edge:3:width":4.5})
        self.assertTrue(out["requires_readback"])
        self.assertFalse(out["native_write"])
        obs=self.sample(4.5)
        self.assertTrue(self.apply("review",obs,a["live_revision"])["matched"])
        back=self.sample(4.5,3.1)
        review=self.apply("review",back,a["live_revision"])
        self.assertEqual(review["incoming"],{"edge:3:height":3.1})
        with self.assertRaisesRegex(L.LinkError,"凭据"):
            self.apply("accept",self.sample(4.5,3.2),a["live_revision"],ticket=review["ticket"])
        b=self.apply("accept",back,a["live_revision"],ticket=review["ticket"])
        self.assertEqual((b["seq"],b["changed"]),(2,[3]))
        self.assertEqual(self.call("state",airway_id=3)["segment"]["height_m"],3.1)
        with self.assertRaises(L.LinkError):
            self.apply("accept",back,b["live_revision"],ticket=review["ticket"])

    def test_ventsim_ambiguous_or_unapplied_observations(self):
        r=self.sample()
        for more in (dict(airway_id=2),dict(count=2),dict(editing=True),dict(area=6),dict(fill=2),
                     dict(width=4.001),dict(leaf="../sample.vsm"),dict(type="其他"),dict(index=-1),
                     dict(name="x"),dict(parallel=2),dict(blockage=True),dict(length=r["length"]+1)):
            with self.subTest(more=more),self.assertRaises(L.LinkError):
                self.apply("bind",dict(r,**more))
        with self.assertRaisesRegex(L.LinkError,"不一致"):
            self.call("selection",app="ventsim",mode="bind",live_revision=self.zero,
                      readings=[r,self.sample(4.5)])
        self.apply("bind",r)
        with self.assertRaises(L.LinkError):
            self.apply("review",dict(r,id=200))
        self.assertFalse(self.room.file.exists())

    def test_conflict_tokens_are_exact_and_short_lived(self):
        self.apply("bind",self.sample())
        pin=self.edit(4.5)["live_revision"]
        back=self.sample(4.8)
        conflict=self.apply("review",back,pin)
        self.assertEqual(conflict["phase"],"conflict")
        with self.assertRaisesRegex(L.LinkError,"取值"):
            self.apply("accept",back,pin,ticket=conflict["ticket"])
        again=self.apply("review",back,pin)
        with self.assertRaises(L.LinkError):
            self.apply("keep_draft",back,pin,ticket=conflict["ticket"])
        chosen=self.apply("keep_draft",back,pin,ticket=again["ticket"])
        self.assertEqual(chosen["outgoing"],{"edge:3:width":4.5})
        self.assertEqual(chosen["live_revision"],pin)
        self.apply("review",self.sample(4.5),pin)
        late=self.edit(4.6,pin=pin)["live_revision"]
        other=self.apply("review",back,late)
        self.hub.selections.links["ventsim"]["ticket"]=(other["ticket"],"0"*64,0)
        with self.assertRaises(L.LinkError):
            self.apply("keep_native",back,late,ticket=other["ticket"])
        valid=self.apply("review",back,late)
        got=self.apply("keep_native",back,late,ticket=valid["ticket"])
        self.assertEqual(got["accepted"],{"edge:3:width":4.8})

    def test_complete_coincident_group_only(self):
        result=self.call("guide",live_revision=self.zero,airway_id=3,endpoint="end")
        group=result["mine"]
        self.assertEqual([a["airway_id"] for a in group["axes"]],[3,4,11])
        axes=deepcopy(group["axes"])
        ends=[it.pop("end")+"_m" for it in axes]
        data=dict(id=110,leaf="geometry.3ds",node=group["node"],axes=axes)
        self.apply("bind",data)
        with self.assertRaisesRegex(L.LinkError,"缺少"):
            self.apply("review",dict(data,axes=axes[:-1]))
        axes[0][ends[0]][2]+=.25
        with self.assertRaisesRegex(L.LinkError,"不一致"):
            self.apply("review",data)
        for i in (1,2):
            axes[i][ends[i]][2]+=.25
        review=self.apply("review",data)
        self.assertIn("node:D",review["incoming"])
        accepted=self.apply("accept",data,ticket=review["ticket"])
        self.assertEqual(accepted["changed"],[3,4,11])
        f=self.call("state",airway_id=11)
        self.assertEqual(f["segment"]["start_m"][-1],111.25)
        self.assertEqual(f["events"][-1]["source"],"3dmine")

    def test_native_overlay_is_not_silently_accepted(self):
        for edge,flag in (({"id":64},257),({"id":64,"fixed_flow_m3s":12.},261)):
            with self.assertRaisesRegex(self.vent.VError,"V064.*0x20000"):
                self.vent.check_selection(edge,{"Branch Flags":str(flag+131072)})
            self.assertEqual(self.vent.check_selection(edge,{"Branch Flags":str(flag)}),flag)

    def test_resume_rejects_unrelated_or_absent_process(self):
        # A request cannot supply a document, executable or port.
        for mode,more in [("resume",{}),("resume",{"port":3344}),("resume",{"ticket":"a"*64})]:
            with self.subTest(more=more),self.assertRaises(L.LinkError):
                self.call("solidcraft",mode=mode,live_revision=self.zero,**more)
        link=N.Solid(self.room,self.zero)
        link.state['phase']='stopped'
        link.session=(type("Closed",(),{"poll":lambda self:0})(),None,None,None)
        self.assertFalse(link.info()['can_resume'])
        with self.assertRaisesRegex(L.LinkError,"续接"):
            link.resume(self.zero)
        self.assertFalse(link.worker.is_alive())

    def test_resume_keeps_same_origin_and_checks_pin(self):
        link=N.Solid(self.room,self.zero)
        link.state.update(phase="paused",note="test",conflict={"ticket":"old"})
        link.session=(type("App",(),{"poll":lambda self:None})(),None,None,None)
        self.hub.solid=link
        self.assertTrue(self.call("state")['solidcraft']['can_resume'])
        now=self.edit(4.1)
        with self.assertRaisesRegex(L.LinkError,"草稿"):
            self.call("solidcraft",mode="resume",live_revision=self.zero)
        with patch.object(link,"_link",side_effect=AssertionError("must not open new document")) as opening, \
             patch.object(link,"_resume",side_effect=RuntimeError("已更换标签")) as resume:
            self.call("solidcraft",mode="resume",live_revision=now["live_revision"])
            link.worker.join(2)
            self.assertFalse(link.worker.is_alive())
            self.assertIs(self.hub.solid,link)
            resume.assert_called_once()
            opening.assert_not_called()
            self.assertIsNone(link.info()["conflict"])
            self.assertEqual(link.info()['phase'],'paused')
            self.assertIn("已更换标签",link.info()['note'])
        self.assertEqual(self.call("state")['live_revision'],now['live_revision'])

    def test_cancel_during_read_keeps_both_peers_unmodified(self):
        room=self.room
        class Native:
            rev=99
            aborted=False
            def changed(self):return not self.aborted
            def sample(self,base,patch):
                self.aborted=True
                return patch(base,{"edge:3:width":4.8}),{"edge:3:width":4.8}
            def write(self,old,new):raise AssertionError("no write")
        doc=Native()
        pair=N.Pair(room,doc,room.snapshot(),lambda:doc.aborted)
        with self.assertRaisesRegex(L.LinkError,"停止"):pair.tick()
        self.assertFalse(self.room.file.exists())

    def test_solid_pair_merges_distinct_changes_and_requires_exact_ticket(self):
        room=self.room
        class Native:
            def __init__(self):
                self.rev=self.seen=500
                self.spec=room.spec
                self.proof={}
            def change(self,**delta):
                self.spec=room.patch(self.spec,delta)
                self.rev+=1
            def changed(self):
                return self.rev!=self.seen
            def sample(self,basis,patch):
                self.seen=self.rev
                return self.spec,M.diff(basis,self.spec)
            def write(self,old,new):
                self.spec=new
                self.rev+=1
                self.seen=self.rev
                return len(M.diff(old,new))
        doc=Native()
        p=N.Pair(room,doc,room.snapshot())
        self.assertFalse(p.tick())
        self.edit(4.3)
        doc.change(**{"edge:3:height":3.1})
        self.assertTrue(p.tick())
        self.assertEqual(p.summary()["direction"],"both")
        self.assertEqual(M.diff(room.spec,doc.spec),{"edge:3:width":4.3,"edge:3:height":3.1})
        self.edit(4.4,pin=p.record["live_revision"])
        doc.change(**{"edge:3:width":4.5})
        self.assertFalse(p.tick())
        ticket=p.problem["ticket"]
        doc.change(**{"edge:3:width":4.6})
        self.assertFalse(p.tick((ticket,"draft")))
        self.assertNotEqual(ticket,p.problem["ticket"])
        self.assertTrue(p.tick((p.problem["ticket"],"native")))
        self.assertEqual(self.call("state",airway_id=3)["segment"]["width_m"],4.6)
        self.assertFalse(p.tick())


if __name__=="__main__":
    unittest.main()
