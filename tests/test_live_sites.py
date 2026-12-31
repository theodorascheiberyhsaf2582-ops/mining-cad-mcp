"""The dedicated positioning pair must keep the ordinary Axis / Network path strict."""
from copy import deepcopy
import gzip
import math
import unittest

import test_live_files as files
import test_live_reconnect as reconnect
import test_vent_controls as controls
import test_live_flows as flows
import sync_live_files as B
import sync_native_files as F
import sync_sites as P
import sync_model as M
import mine_link as L


def save_icon(path, uid, position, *, reverse=False, **other):
    text=gzip.decompress(path.read_bytes()).decode("utf8").splitlines()
    base=next(i for i,line in enumerate(text) if line.startswith("MAIN\t"))
    keys=text[base].split("\t")
    index=next(i for i in range(base+1,base+13) if text[i].split("\t")[keys.index("Unique No")]==str(uid))
    row=text[index].split("\t")
    row[keys.index("iconpos")]=str(position)
    for k,value in other.items():
        row[keys.index(k)]=str(value)
    if reverse:
        for a,b in (("Entry Node","Exit Node"),("X1","X2"),("Y1","Y2"),("Z1","Z2")):
            i,j=keys.index(a),keys.index(b)
            row[i],row[j]=row[j],row[i]
        row[keys.index("Branch Flags")]="257"
        row[keys.index("Quantity")]="0.23"
    text[index]="\t".join(row)
    path.write_bytes(gzip.compress(("\r\n".join(text)+"\r\n").encode(),mtime=0))


def save_tip(c, uid, ratio, error=None):
    pts=M.xyz(c.spec)
    edge=M.ways(c.spec)[uid]
    original=F.G._read_strings(c.path.read_bytes())
    label=P.label(edge,c.token)
    start,end=pts[edge["from"]],pts[edge["to"]]
    tip=tuple(x+(y-x)*ratio for x,y in zip(start,end))
    lines=[]
    for obj in original:
        if obj.layer==label:
            fixed=obj.vertices[0]
            if error=="lost":
                continue
            if error=="anchor":
                fixed=tuple(x+.1 for x in fixed)
            if error=="drift":
                tip=tuple(x+.2 for x in tip)
            if error=="duplicate":
                lines.append(obj)
            if error=="token":
                label=label[:-12]+"999900000001"
            if error=="rounded":
                tip=tuple(round(x,5) for x in tip)
            obj=F.G.String(label,(fixed,tip))
        lines.append(obj)
    raw=F.G._write_strings(F.G.Model(lines,[],{x.layer:(100,100,200) for x in lines},[]))
    c.path.write_bytes(raw)


class Sites(unittest.TestCase):
    setUp=reconnect.Restart.setUp
    call=files.LocalTemplate.call
    wait=files.LocalTemplate.wait
    run_files=reconnect.Restart.run_files
    reopen=reconnect.Restart.reopen
    tick=files.LocalTemplate.tick
    batch=controls.Draft.batch

    def prepare(self,**door):
        pair=[dict(airway_id=3,**controls.control(),**door),dict(airway_id=6,**controls.control("stopping","sealed",0))]
        draft=self.batch(pair)
        self.initial=self.room.snapshot()[1]
        self.p=B.Pair(self.room,draft["live_revision"],sites=True)
        self.assertEqual(self.tick()["phase"],"following")
        return self.p.copies[:2]

    def positions(self):
        e=M.ways(self.room.snapshot(verify=True)[1])
        return [e[i]["control"]["position"] for i in (3,6)]

    def test_door_and_seal_bidirectional_restore(self):
        a,b=self.prepare()
        self.assertTrue(a.path.name.startswith("Sites_") and b.path.name.startswith("Icons_"))
        lines=F.G._read_strings(a.path.read_bytes())
        self.assertEqual(len(lines),14)
        self.assertEqual({c["layer"] for c in self.p.latest["controls"]},{x.layer for x in lines if x.layer.startswith("POS_")})
        self.assertEqual(self.p.latest["solids"],12)
        save_tip(a,3,.61)
        answer=self.tick()
        self.assertEqual(answer["last"]["changed"],[3])
        self.assertEqual(self.positions(),[.61,.35])
        h2,v2=self.p.copies[-2:]
        door=next(x for x in self.vent.read(v2.path,complete=True)[1] if x["Unique No"]=="3")
        self.assertAlmostEqual(float(door["iconpos"]),.61)
        self.assertIn("at 0.61 from",door["Notes"])
        save_icon(b.path,6,.47)
        self.assertEqual(self.tick()["last"]["changed"],[6])
        self.assertEqual(self.positions(),[.61,.47])
        view=B._compare(self.p,self.room.snapshot()[1],1,0)
        self.assertEqual(view["counts"],{"3dmine":1,"ventsim":1})
        self.assertEqual([r["kind"] for r in view["rows"]],["control","control"])
        current=self.p.copies[-2]
        seal=next(x for x in F.G._read_strings(current.path.read_bytes()) if x.layer.startswith("POS_S_V6_"))
        self.assertLess(math.dist(seal.vertices[1],self.p.latest["controls"][1]["point_m"]),1.e-8)
        save_tip(a,3,.35,"rounded")
        save_icon(b.path,6,.35)
        out=self.tick()
        self.assertEqual(out["phase"],"following",out.get("message"))
        self.assertEqual(self.room.snapshot()[1],self.initial)
        self.assertEqual(self.tick()["editions"],4)
        self.assertEqual((self.p.accepted,self.p.issued),(4,4))

    def test_coordinate_or_device_changes_block_the_whole_save(self):
        a,b=self.prepare()
        first=a.path.read_bytes()
        for ratio,err in ((0,None),(1,None),(1.1,None),(-.4,None),(.71,"drift"),(.65,"lost"),
                          (.71,"anchor"),(.56,"token"),(.67,"duplicate")):
            with self.subTest(ratio=ratio,err=err):
                a.path.write_bytes(first)
                save_tip(a,3,ratio,err)
                self.assertEqual(self.tick()["phase"],"blocked")
        a.path.write_bytes(first)
        files.put_d(a.path,113)
        self.assertEqual(self.tick()["phase"],"blocked")
        a.path.write_bytes(first)
        original=b.path.read_bytes()
        for pos,edits in ((1,{}),(-.1,{}),("nan",{}),(.57,{"Width":4.6}),(.6,{"Notes":"other"}),(.61,{"Resistance Type":0})):
            with self.subTest(pos=pos,edits=edits):
                b.path.write_bytes(original)
                save_icon(b.path,3,pos,**edits)
                self.assertEqual(self.tick()["phase"],"blocked")
        self.assertEqual(self.room.snapshot()[1],self.initial)
        self.assertEqual((self.p.accepted,self.p.issued),(0,1))

    def test_same_save_no_echo_and_conflict_requires_fresh_choice(self):
        a,b=self.prepare()
        save_tip(a,3,.61)
        save_icon(b.path,3,.610000007)
        self.assertEqual(self.tick()["phase"],"following")
        self.assertEqual(self.positions(),[.61,.35])
        save_tip(a,3,.71)
        save_icon(b.path,3,.66)
        disagree=self.tick()
        self.assertEqual(disagree["phase"],"conflict")
        self.assertEqual(disagree["conflict_count"],1)
        save_icon(b.path,3,.73)
        newer=self.p.tick(force=True,choice=(disagree["ticket"],F.MINE))
        self.assertNotEqual(newer["ticket"],disagree["ticket"])
        self.assertEqual(self.positions(),[.61,.35])
        self.p.tick(force=True,choice=(newer["ticket"],F.VENT))
        self.assertEqual(self.positions(),[.73,.35])
        self.assertEqual(self.tick()["editions"],3)

    def test_reversal_uses_design_origin_and_keeps_issued_note(self):
        _,b=self.prepare(door_type="ordinary")
        original=b.path.read_bytes()
        save_icon(b.path,3,.38,reverse=True)
        out=self.tick()
        self.assertEqual(out["phase"],"following",out.get("message"))
        self.assertEqual(self.positions(),[.62,.35])
        self.assertEqual(M.ways(self.room.snapshot()[1])[3]["control"]["door_type"],"ordinary")
        b.path.write_bytes(original)
        save_icon(b.path,3,.35)
        self.assertEqual(self.tick()["phase"],"following")
        self.assertEqual(self.room.snapshot()[1],self.initial)

    def test_binding_guide_and_verified_quantities_have_separate_checks(self):
        _,b=self.prepare()
        flows.store(b.path,self.vent,b.spec)
        save_icon(b.path,3,.42)
        self.assertEqual(self.tick()["phase"],"following")
        self.assertEqual(self.positions(),[.42,.35])
        values=self.vent.editor_values(b.spec,b.path,digest=b.sha,tables=b.tables,identity=b.identity,
                                       site_origins=b.issued_controls)
        self.assertTrue(values["file_checks_passed"],values["status"])
        with self.assertRaises(ValueError):
            self.vent.editor_values(b.spec,b.path,digest=b.sha,tables=b.tables,identity=b.identity)

    def test_stale_axis_and_changed_facility_rejected(self):
        a,b=self.prepare()
        save_tip(a,3,.71)
        edit=a.read(self.room,a.digest())
        for target in (self.room.patch(a.spec,{"node:D":[8,24,113]}),
                       self.room.patch(a.spec,{"edge:3:control":None}),
                       self.room.patch(a.spec,{"edge:3:control":dict(controls.control(),door_type="ordinary")}),
                       self.room.patch(a.spec,{"edge:3:control":controls.control(value=.25)})):
            with self.assertRaisesRegex(L.LinkError,"已经变化"):
                B._merge(target,[(a,a.digest(),edit)])
        self.assertEqual(self.positions(),[.35,.35])

    def test_position_copy_cannot_restore_cleared_or_replaced_door_type(self):
        a,b=self.prepare(door_type="automatic")
        save_tip(a,3,.64)
        save_icon(b.path,3,.54)
        for c in (a,b):
            incoming=c.read(self.room,c.digest())
            self.assertEqual(M.ways(incoming)[3]["control"]["door_type"],"automatic")
            for item in (controls.control(),dict(controls.control(),door_type="regulating")):
                target=self.room.patch(c.spec,{"edge:3:control":item})
                with self.subTest(app=c.app,item=item), self.assertRaisesRegex(L.LinkError,"已经变化"):
                    B._merge(target,[(c,c.digest(),incoming)],policy=c.app)
            # Even an intact native file cannot supply an annotation missing
            # from its issuance record. The original station remains intact.
            with self.subTest(app=c.app), self.assertRaises(ValueError):
                original=c.issued_controls
                try:
                    c.issued_controls={**original,3:controls.control()}
                    c.read(self.room,c.digest())
                finally:
                    c.issued_controls=original
        self.assertEqual(self.room.snapshot()[1],self.initial)

    def test_disabled_by_default(self):
        a,b=self.prepare()
        a.sites=b.sites=False
        with self.assertRaisesRegex(L.LinkError,"批号"):
            a.read(self.room,a.sha)
        save_icon(b.path,3,.73)
        with self.assertRaisesRegex(ValueError,"位置"):
            b.read(self.room,b.digest())

    def test_reconnect_actual_service_keeps_position_only(self):
        self.prepare()
        self.run_files("start_sites",airway_id=3,endpoint="end")
        svc=self.hub.files
        self.wait(svc,"following")
        h,v=svc.pair.copies[:2]
        self.reopen()
        save_icon(v.path,3,.63)
        prev=self.run_files("review")["review"]
        self.assertTrue(prev["sites"])
        self.assertEqual(prev["pending"],1)
        self.run_files("reconnect",ticket=prev["ticket"])
        self.wait(self.hub.files,"following")
        self.assertEqual(self.positions(),[.63,.35])
        self.reopen()
        save_tip(h,6,.55)
        after=self.run_files("review")["review"]
        self.assertEqual(after["changed"],[6])
        self.run_files("reconnect",ticket=after["ticket"])
        self.wait(self.hub.files,"following")
        self.assertEqual(self.positions(),[.63,.55])
        self.assertTrue(self.hub.files.pair.copies[-1].sites)
        self.assertEqual(self.hub.files.pair.accepted,2)

    def test_start_without_devices_rejected(self):
        with self.assertRaisesRegex(ValueError,"尚无通风设施"):
            self.run_files("start_sites")

    def test_vertical_anchor_and_exact_position_recovery(self):
        self.assertEqual(P.anchor([3,4,5],[3,4,105]),(12.,4.,55.))
        a,b=self.prepare()
        model=deepcopy(a.spec)
        first=M.ways(model)[3]
        item=first["control"]
        item["position"]=.4333333333333
        self.assertEqual(self.vent.VC.at_position(controls.control(), item,.43333334,"V003"), item)
        for value in (0,1,-1,.00000001,math.inf,math.nan):
            with self.assertRaises(ValueError):
                self.vent.VC.at_position(item,item,value,"V003")
