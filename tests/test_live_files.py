"""Save-driven 3DMine ↔ Ventsim bridge. Never open either application."""
import gzip
import math
from pathlib import Path
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import uuid

import test_live_room as fixture
import mine_link as L
import sync_live_api as API
import sync_live_files as B
import sync_native_files as F
import sync_model as M


def put_d(path, z, just_one=False):
    """Change the N,E,H triplet belonging to D, as a native string save would."""
    lines = path.read_bytes().decode("gbk").splitlines()
    n = 0
    for i, line in enumerate(lines):
        row = line.split(",")
        if len(row) == 5 and row[0] in ("3","4","11") and float(row[1]) == 24 and float(row[2]) == 8:
            row[3] = str(z)
            lines[i] = ",".join(row)
            n += 1
            if just_one:
                break
    assert n == (1 if just_one else 3)
    path.write_bytes(("\r\n".join(lines)+"\r\n").encode("gbk"))


def v_save(path, *, z=None, width=None, extra=None):
    """Change an independently encoded local VSM. No vendor model in tests."""
    lines = gzip.decompress(path.read_bytes()).decode("utf8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("MAIN\t"))
    cols = {name:i for i,name in enumerate(lines[start].split("\t")) if name}
    for i in range(start+1,start+13):
        r = lines[i].split("\t")
        def get(k):
            return r[cols[k]]
        def put(k,v):
            r[cols[k]] = str(v)
        uid = int(get("Unique No"))
        if z is not None:
            for j, col in enumerate(("Entry Node","Exit Node"),1):
                if get(col) == "D":
                    put("Z"+str(j),z)
        if uid == 3 and width is not None:
            put("Width",width)
        a,b = ([float(get(k+str(j))) for k in "XYZ"] for j in (1,2))
        length = math.dist(a,b)
        w,h,k = (float(get(name)) for name in ("Width","Height","kFactor"))
        put("Length",length)
        put("Perimeter",2*(w+h))
        put("Area",w*h)
        put("Resistance",k*length*2*(w+h)/(w*h)**3)
        if uid == 3 and extra:
            for field,value in extra.items():
                put(field,value)
        lines[i] = "\t".join(r)
    path.write_bytes(gzip.compress(("\r\n".join(lines)+"\r\n").encode("utf8"),mtime=0))


class Offline(unittest.TestCase):
    call = fixture.WorkingCopy.call
    setUp = fixture.WorkingCopy.setUp

    def test_cross_version_patch_and_no_silent_tie_break(self):
        base = self.room.spec
        def edit(z=111, width=4):
            return self.room.patch(base,{"node:D":[8,24,z],"edge:3:width":width})
        def ingest(app, token, z=111, width=4):
            return F.Copy(app,Path("."),token,"",base), "", edit(z,width)
        h = ingest(F.MINE,"a",112)
        v = ingest(F.VENT,"b",111,5)
        d, c, _ = B._merge(base,[h,v])
        self.assertFalse(c)
        self.assertEqual(self.room.patch(base,d),edit(112,5))
        d,c,_ = B._merge(edit(112,5),[h,v])
        self.assertFalse(d or c)
        v2 = ingest(F.VENT,"c",115,5)
        submissions = [h,v2]
        d,c,ways = B._merge(edit(114),submissions)
        self.assertEqual(d,{"edge:3:width":5})
        self.assertEqual(len(c),1)
        self.assertEqual(set(ways),{"draft",F.MINE,F.VENT})
        for src,z in (("draft",114),(F.VENT,115),(F.MINE,112)):
            d,_,_ = B._merge(edit(114),submissions,src)
            self.assertEqual(self.room.patch(edit(114),d),edit(z,5))
        _,_,ways = B._merge(base,[h,v2,ingest(F.VENT,"d",116)])
        self.assertNotIn(F.VENT,ways)

    def test_h_group_requires_all_ends_and_identity(self):
        path = self.root/"local.3ds"
        token = "192AB2A4FE5A"
        path.write_bytes(F.axes(self.room.spec,token))
        c = F.Copy(F.MINE,path,token,"",self.room.spec)
        self.assertEqual(c.read(self.room,c.digest(),initial=True),self.room.spec)
        put_d(path,112,just_one=True)
        with self.assertRaisesRegex(L.LinkError,"共点"):
            c.read(self.room,c.digest())
        put_d(path,112)
        self.assertEqual(M.xyz(c.read(self.room,c.digest()))["D"],[8,24,112])
        c.token = "BAD"
        with self.assertRaisesRegex(L.LinkError,"批号"):
            c.read(self.room,c.digest())
        c.token = token
        raw = path.read_bytes()
        a,b = b"3,0,-18,105,",b"3,24,8,112,"
        self.assertTrue(a in raw and b in raw)
        path.write_bytes(raw.replace(a,b"TEMP").replace(b,a).replace(b"TEMP",b))
        with self.assertRaisesRegex(L.LinkError,"方向"):
            c.read(self.room,c.digest())

    def test_noise_is_ignored_without_drifting(self):
        base = self.room.spec
        groups = {k:[p] for k,p in M.xyz(base).items()}
        groups["D"] = [[8.00045,24,111]]
        self.assertFalse(F._coordinates(F.VENT,groups,base))
        self.assertIn("node:D", F._coordinates(F.MINE,groups,base))
        groups["D"].append([8,24,111])
        with self.assertRaisesRegex(L.LinkError,"共点"):
            F._coordinates(F.VENT,groups,base)

    def test_permission_scope_and_template(self):
        q = dict(self.ref,live_revision=self.zero,mode="start")
        with self.assertRaises(L.LinkError):
            self.hub.request("live_files",q)
        with self.assertRaises(L.LinkError):
            self.hub.request("live_files",dict(q,path="x"),tool=True)
        with self.assertRaises(L.LinkError):
            self.hub.request("live_files_folder",dict(self.ref,token="fake"),tool=True)
        with self.assertRaises(L.LinkError):
            self.hub.request("live_files",dict(q,airway_id=3),tool=True)
        with self.assertRaises(self.vent.VError):
            self.hub.request("live_files",q,tool=True)
        self.assertFalse(self.hub.active())

    def test_lock_and_stale_start(self):
        with B.reserve(self.room):
            with self.assertRaisesRegex(L.LinkError,"已有"):
                with B.reserve(self.room):
                    self.fail("two writers")
        with B.reserve(self.room):
            with self.assertRaisesRegex(L.LinkError,"草稿"):
                B.Pair(self.room,"f"*64).tick()

    def test_peer_receipt_stale_after_crash_and_rejects_corruption(self):
        with B.reserve(self.room):
            report = B.Pair(self.room,self.zero)._brief("starting")
            key = B._report(self.room,report,None)
            remote = B.observe(self.room)
            self.assertTrue(remote["elsewhere"] and remote["observer"])
            self.assertEqual(B._report(self.room,report,key),key)
        self.assertEqual(B.observe(self.room)["phase"],"disconnected")
        self.assertFalse(B.observe(self.room)["elsewhere"])
        B._notice(self.room).write_bytes(b'{"phase":"following"}')
        self.assertEqual(B.observe(self.room)["phase"],"unreadable")


def synthetic_builder(vent, spec, template, out):
    """Tiny rectangular network for machines with no installed DESIGN examples."""
    fields = list(dict.fromkeys([*vent.ventsim.COLUMNS,*vent.EXTRA,"Resistance Type","Notes","iconpos"]))
    lines = ["4.0\t"+spec["name"],"RESISTANCES",
             "2\ttest\t1\t0\t0\tFalse\t\t0\t1.2\t1\t"+str(uuid.uuid4())+"\tFalse","END\tRESISTANCES"]
    assigned = vent.VC.native_presets(lines,spec["airways"])
    lines.append("MAIN\t"+"\t".join(fields)+"\t")
    xyz = M.xyz(spec)
    for e in spec["airways"]:
        a,b = e["from"],e["to"]
        length = math.dist(xyz[a],xyz[b])
        w,h,k = e["width"],e["height"],e["k"]
        q = e.get("fixed_flow_m3s",0)
        row = dict.fromkeys(fields,0)
        row.update({"Unique No":e["id"],"Branch Name":e["name"],"Entry Node":a,"Exit Node":b,
                    "Length":length,"GUID":str(uuid.uuid4()),"QuantityFix":q,
                    "Width":w,"Height":h,"Area":w*h,"Perimeter":2*(w+h),"kFactor":k,
                    "Resistance":vent.VC.native_r(e,length),"Resistance Type":assigned.get(e["id"],0),
                    "Notes":vent.VC.note(e) if "control" in e else "",
                    "iconpos":e.get("control",{}).get("position",.5),
                    "Branch Flags":261 if q else 257,"Show Flag":1,"Secondary Layer":1})
        for j,node in enumerate((a,b),1):
            row.update({key+str(j):val for key,val in zip("XYZ",xyz[node])})
        lines.append("\t"+"\t".join(str(row[k]) for k in fields))
    out.write_bytes(gzip.compress(("\n".join(lines+["END\tMAIN","ENDFILE"])+"\n").encode(),mtime=0))


class LocalTemplate(unittest.TestCase):
    call = fixture.WorkingCopy.call
    edit = fixture.WorkingCopy.edit

    def setUp(self):
        template = L.mod("vent_bridge").template
        fixture.WorkingCopy.setUp(self)
        try:
            template()
        except (self.vent.VError, OSError):
            # Only replace the output writer in unit tests. Still run both
            # native file readers and the full merge/locking/rebuild logic.
            original = self.vent._script
            stub = SimpleNamespace(build=lambda *a:synthetic_builder(self.vent,*a))
            self.enterContext(patch.object(self.vent,"_script",
                              side_effect=lambda k:stub if k=="build-model" else original(k)))
            template = lambda: None
        self.enterContext(patch.object(self.vent,"template",template))
        self.p = B.Pair(self.room,self.zero,focus=[3,4,11])

    def tick(self):
        return self.p.tick(force=True)

    def first(self):
        result = self.tick()
        self.assertEqual(result["phase"],"following")
        self.assertEqual(result["latest"]["focus"],[3,4,11])
        self.assertEqual(result["latest"]["solids"],12)
        self.assertEqual(result["latest"]["flow_source"],"zero_initial")
        return [c.path for c in self.p.copies]

    def check(self, z, width):
        state,spec = self.room.snapshot(verify=True)
        self.assertEqual(state["live_revision"],self.p.latest["live_revision"])
        self.assertEqual(M.xyz(spec)["D"],[8,24,z])
        self.assertEqual(M.ways(spec)[3]["width"],width)
        h,v = self.p.copies[-2:]
        for c in (h,v):
            self.assertFalse(M.diff(spec,c.read(self.room,c.sha,initial=True)))
        rows = self.vent.read(v.path,complete=True)[1]
        self.assertTrue(all(float(r["Quantity"])==0 for r in rows))

    def test_old_windows_save_with_partial_then_round_trip(self):
        h,v = self.first()
        view = next(iter(self.p.views))
        h0,v0 = h.read_bytes(),v.read_bytes()
        h.write_bytes(h0[:60])
        self.assertEqual(self.p.tick()["phase"],"saving")
        self.assertEqual(self.tick()["phase"],"blocked")
        self.assertEqual(self.p.accepted,0)
        h.write_bytes(h0)
        v_save(v,width=4.5)
        self.assertEqual(self.tick()["last"]["changed"],[3])
        self.check(111,4.5)
        self.assertEqual(h.read_bytes(),h0)
        put_d(h,113)
        self.assertEqual(self.tick()["last"]["changed"],[3,4,11])
        self.check(113,4.5)
        self.assertEqual(self.tick()["editions"],3)
        self.assertEqual(self.p.accepted,2)
        h.write_bytes(h0)
        v.write_bytes(v0)
        self.assertEqual(self.tick()["last"]["reads"],2)
        self.check(111,4)
        self.assertFalse(self.room.snapshot()[0]["delta"])
        self.assertEqual(self.p.views[view],self.p.latest["digests"]["view"])

    def test_recalculated_input_never_replaces_the_geometry_or_reuses_flow(self):
        h,v = self.first()
        v_save(v,extra={"Quantity":9})
        state = self.tick()
        self.assertEqual(state["last"]["changed"],[])
        self.assertEqual(state["latest_saved_inputs"],["ventsim"])
        self.assertEqual(state["editions"],1)
        self.assertEqual(self.room.snapshot()[0]["live_revision"],self.zero)
        put_d(h,112)
        self.assertEqual(self.tick()["latest_saved_inputs"],[])
        self.check(112,4)

    def test_conflict_stale_ticket_scope_and_direction(self):
        h,v = self.first()
        put_d(h,113)
        v_save(v,z=114,width=4.5)
        old = self.tick()
        self.assertEqual(old["phase"],"conflict")
        put_d(h,115)
        r = self.p.tick(choice=(old["ticket"],F.MINE),force=True)
        self.assertNotEqual(r["ticket"],old["ticket"])
        self.assertEqual(self.room.snapshot()[0]["live_revision"],self.zero)
        answer = self.p.tick(choice=(r["ticket"],F.VENT),force=True)
        self.assertEqual(answer["last"]["conflict_choice"],F.VENT)
        self.assertEqual(self.p.issued,2)
        self.check(114,4.5)
        self.assertEqual(self.tick()["phase"],"following")
        self.assertEqual(self.p.issued,2)

    def test_vsm_rejects_guid_swap_selection_and_altered_conditions(self):
        h,v = self.first()
        origin = v.read_bytes()
        put_d(h,113)
        self.tick()
        v.write_bytes(self.p.copies[-1].path.read_bytes())
        self.assertEqual(self.tick()["phase"],"blocked")
        for k,val in (("Pressure Fix",5),("QuantityFix",7),("Branch Flags",257+0x20000),
                      ("Resistance",37),("Shape Type",2),("Area",93)):
            v.write_bytes(origin)
            v_save(v,extra={k:val})
            self.assertEqual(self.tick()["phase"],"blocked",k)
            self.assertEqual(self.p.issued,2)
        v.write_bytes(origin)
        self.assertEqual(self.tick()["phase"],"following")
        view = next(iter(self.p.views))
        view.write_bytes(view.read_bytes()+b"x")
        with self.assertRaisesRegex(L.LinkError,"3DP"):
            self.tick()

    def test_interrupt_or_race_during_build_never_commits_old_values(self):
        h,v = self.first()
        put_d(h,112)
        original = F.build
        def race(*args,**kwargs):
            result = original(*args,**kwargs)
            v_save(v,width=5)
            return result
        with patch.object(F,"build",side_effect=race):
            self.assertEqual(self.tick()["phase"],"saving")
        with patch.object(B,"LIMIT",1), self.assertRaisesRegex(L.LinkError,"空间上限"):
            self.tick()
        with patch.object(B,"MAX_EDITIONS",1), self.assertRaisesRegex(L.LinkError,"上限"):
            self.tick()
        with self.assertRaisesRegex(L.LinkError,"已停止"):
            self.p.tick(force=True,stopping=lambda:True)
        self.assertEqual(self.room.snapshot()[0]["live_revision"],self.zero)
        self.assertEqual(self.p.issued,1)
        self.assertEqual(len(list(self.p.home.iterdir())),1)
        self.assertEqual(self.tick()["last"]["reads"],2)
        self.check(112,5)

    def wait(self, service, phase, editions=1):
        deadline = time.monotonic()+15
        while time.monotonic()<deadline:
            s = service.info(touch=False)
            if s["phase"]==phase and s.get("editions",0)>=editions:
                return s
            time.sleep(.04)
        self.fail(str(s))

    def test_worker_expiry_stop_resume_preserves_ancestor(self):
        with patch.object(B,"IDLE",.05), patch.object(B,"STABLE",.04):
            svc = B.Service(self.room,self.zero,lease=1.8)
            self.addCleanup(svc.stop)
            svc.start()
            first = self.wait(svc,"following")
            self.assertTrue(first["requires_save"] and first["active"])
            self.assertFalse(first["native_window_write"])
            self.wait(svc,"paused")
            svc.stop()
            put_d(svc.pair.copies[0].path,116)
            self.assertEqual(self.room.snapshot()[0]["live_revision"],self.zero)
            svc.start(resume=True)
            self.wait(svc,"following",2)
            svc.stop()
            self.assertTrue(svc.info()["can_resume"])
            self.assertEqual(M.xyz(self.room.snapshot()[1])["D"][2],116)

    def test_other_desk_can_watch_but_not_steal_the_listener_or_ticket(self):
        peer=API.Hub(self.root, desktop=True)
        self.addCleanup(peer.close)
        svc=B.Service(self.room,self.zero)
        self.addCleanup(svc.stop)
        def watch(phase):
            end=time.monotonic()+8
            while time.monotonic()<end:
                info=peer.request("live_state",self.ref)["files"]
                if info["phase"]==phase:
                    return info
                time.sleep(.05)
            self.fail(str(info))
        svc.start()
        self.wait(svc,"following")
        until=svc.deadline
        info=watch("following")
        self.assertTrue(info["elsewhere"])
        self.assertFalse(info["active"])
        self.assertNotIn("latest",info)
        with self.assertRaisesRegex(L.LinkError,"其他连接"):
            peer.request("live_files",dict(self.ref,live_revision=self.zero,mode="stop"))
        put_d(svc.pair.copies[0].path,113)
        v_save(svc.pair.copies[1].path,z=114)
        status=watch("conflict")
        self.assertNotIn("ticket",status)
        self.assertNotIn("choices",status)
        self.assertEqual(svc.deadline,until)
        self.assertTrue(svc.active())
        svc.stop()
        self.assertFalse(watch("stopped")["elsewhere"])

    def test_mcp_and_desktop_scope(self):
        with patch.object(B,"IDLE",.07), patch.object(B,"STABLE",.06):
            self.call("files",live_revision=self.zero,mode="start",airway_id=3,endpoint="end")
            svc = self.hub.files
            first = self.wait(svc,"following")
            self.assertEqual(first["latest"]["focus"],[3,4,11])
            self.assertEqual(first["lease_seconds"],120)
            self.assertEqual(self.call("state",since=self.zero)["files"]["latest"],first["latest"])
            with self.assertRaises(L.LinkError):
                self.call("files",live_revision=self.zero,mode="start")
            with self.assertRaises(L.LinkError):
                self.hub.select("other",self.ref["revision"])
            with patch.object(API.os,"startfile",create=True) as folder:
                args = dict(self.ref,token=first["latest"]["token"])
                with self.assertRaises(L.LinkError):
                    self.hub.request("live_files_folder",args)
                self.hub.desktop = True
                self.hub.request("live_files_folder",args)
                folder.assert_called_once_with(svc.pair.copies[0].path.parent,"explore")
                with self.assertRaises(L.LinkError):
                    self.hub.request("live_files_folder",dict(args,path="other"))
            put_d(svc.pair.copies[0].path,116)
            with self.assertRaises(L.LinkError):
                self.call("publish",live_revision=self.zero,new_session="未归并")
            self.wait(svc,"following",2)
            pin = self.room.snapshot()[0]["live_revision"]
            self.edit(4.2,pin=pin)
            self.wait(svc,"following",3)
            self.assertEqual(M.ways(svc.pair.copies[-1].spec)[3]["width"],4.2)
            self.call("files",live_revision=self.zero,mode="stop")
            self.assertFalse(self.hub.active())


if __name__ == "__main__":
    unittest.main()
