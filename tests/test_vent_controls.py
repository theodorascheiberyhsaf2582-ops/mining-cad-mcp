"""Ventilation control tests with an analytic split, a desk session and private files."""
import csv
import gzip
import unittest
from unittest.mock import patch

import test_live_room as fixture
import test_live_files as files
import mine_link as L
import sync_live as R
import sync_model as M
import sync_store as S
import sync_native_files as F

V=L.mod("vent_bridge")
VC=V.VC


def control(kind="door",state="closed",value=.06,pos=.35):
    return dict(kind=kind,state=state,resistance_ns2_m8=value,position=pos,basis="受控算例")


def branches():
    # A->B imposes 12. B-C-A and B-D-A each have two 5 m legs with R=5.
    coords={"A":(0,0),"B":(6,0),"C":(3,4),"D":(3,-4)}
    nodes=[dict(id=n,x=x,y=y,z=0) for n,(x,y) in coords.items()]
    ways=[dict(id=i,name=u+v,width=1,height=1,k=.25,**{"from":u,"to":v})
          for i,(u,v) in enumerate(("AB","BC","CA","BD","DA"),1)]
    ways[0]["fixed_flow_m3s"]=12.
    return dict(name="Split",nodes=nodes,airways=ways)


class Balance(unittest.TestCase):
    def solve(self,item):
        spec=branches()
        if item is not None:spec["airways"][1]["control"]=item
        V.validate(spec,solve=True)
        res=V._script("solve-network").solve(spec)
        self.assertLess(res["max_flow_residual_m3s"],1e-8)
        self.assertLess(res["max_passive_cycle_residual_pa"],1e-6)
        return res["airways"]

    def test_analytic_split_four_quadratic_losses(self):
        for kind,state in (("door","closed"),("stopping","leaky"),("regulator","throttled"),("curtain","lowered")):
            with self.subTest(kind=kind):
                a=self.solve(control(kind,state,30))
                for x,q in zip(a,(12,4,4,8,8)):
                    self.assertAlmostEqual(x["flow_m3s"],q,places=7)
                self.assertAlmostEqual(a[1]["control"]["extra_drop_pa"],480,places=5)
                self.assertAlmostEqual(a[1]["friction_drop_pa"],80,places=5)
                self.assertAlmostEqual(a[1]["total_drop_pa"],560,places=5)

    def test_open_raised_and_ideal_seal(self):
        for kind,state in (("door","open"),("regulator","open"),("curtain","raised")):
            self.assertEqual([round(x["flow_m3s"],6) for x in self.solve(control(kind,state,0))],[12,6,6,6,6])
        a=self.solve(control("stopping","sealed",0))
        self.assertEqual([x["flow_m3s"] for x in a],[12,0,0,12,12])
        self.assertIsNone(a[1]["total_drop_pa"])
        self.assertIsNone(a[1]["control"]["total_resistance_ns2_m8"])
        self.assertAlmostEqual(abs(a[1]["node_delta_pa"]),1440)

    def test_door_type_labels_are_independent_of_state_and_loss(self):
        for state,value in (("open",0),("closed",30)):
            original=control(state=state,value=value)
            baseline=self.solve(original)
            self.assertNotIn("door_type",baseline[1]["control"])
            self.assertIn("门型待核",baseline[1]["control"]["label"])
            for code,name in (("ordinary","普通风门"),("automatic","自动风门"),("regulating","调节风门")):
                with self.subTest(state=state,door_type=code):
                    item=dict(original,door_type=code)
                    a=self.solve(item)
                    details=a[1]["control"]
                    self.assertEqual(details.pop("door_type"),code)
                    self.assertIn(name,details["label"])
                    details["label"]=baseline[1]["control"]["label"]
                    self.assertEqual(a,baseline)
                    edge=dict(branches()["airways"][1],control=item)
                    self.assertEqual(VC.native_name(edge),"Door002")
                    self.assertEqual(VC.note(edge),VC.note(dict(edge,control=original)))
        self.assertNotIn("门型",VC.caption(control("regulator","throttled",.5)))

    def test_door_type_validation_and_copy_recovery(self):
        for value in ("unknown","",True,None,[],{},"Automatic","regulator"):
            self.assertFalse(VC.valid(dict(control(),door_type=value)))
        for kind,state in (("stopping","leaky"),("curtain","lowered"),("regulator","throttled")):
            self.assertFalse(VC.valid(dict(control(kind,state),door_type="ordinary")))
        original=dict(control(),door_type="automatic")
        bare=control()
        for current,issued in ((original,bare),(bare,original),(original,dict(bare,door_type="ordinary"))):
            with self.subTest(current=current,issued=issued):
                edge=dict(branches()["airways"][1],control=dict(current,resistance_ns2_m8=.22))
                row={"Resistance Type":"3","Notes":VC.note(edge)}
                info={"control_presets":{3:dict(name="Door002",resistance_ns2_m8=.06)}}
                with self.assertRaisesRegex(ValueError,"门型"):
                    VC.saved_control(edge,info,row,issued=issued)
                with self.assertRaisesRegex(ValueError,"门型"):
                    VC.at_position(current,issued,.71,"V002")

    def test_bad_properties_and_ambiguous_units(self):
        for item in [None,[],{},dict(control(),foo=0),control(value=True),control(value=-1),
                     control("stopping","sealed",1),control("door","open",.5),control("unknown"),
                     control(value=0),control(pos=0),control(pos=1),control(pos=float("nan")),
                     control(value=float("inf")),control(pos="0.8"),dict(control(),basis=" a"),
                     dict(control(),basis=""),dict(control(),basis="x\ty"),dict(control(),basis="a"*97)]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                VC.validate(item)
        self.assertFalse(VC.valid(control(pos=1)))
        self.assertTrue(VC.valid(None))

    def test_seal_marker_retained_and_resaved(self):
        edge=dict(branches()["airways"][1],control=control("stopping","sealed",0))
        row={"Resistance Type":"1","Quantity":"0","Notes":VC.note(edge),"iconpos":".35","Resistance":1.e9}
        for r in (1.e9,1000):
            VC.verify_native(edge,{},dict(row,Resistance=r))
        for k,x in [("Resistance Type",0),("Quantity",.1),("Resistance",5),("iconpos",.8),("Notes","")]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                VC.verify_native(edge,{},dict(row,**{k:x}))

    def test_endpoint_reversal_maps_location_once_and_rejects_drift(self):
        edge=dict(branches()["airways"][1],control=control("regulator","throttled",.15,.31))
        info={"control_presets":{10:{"name":VC.native_name(edge),"resistance_ns2_m8":.15}}}
        sent={"Resistance Type":"10","Notes":VC.note(edge),"Length":5,"Resistance":5.15}
        row=dict(sent,iconpos=".69")
        with self.assertRaises(ValueError):VC.verify_native(edge,info,row)
        VC.reverse_position(edge,row)
        self.assertAlmostEqual(float(row["iconpos"]),.31)
        VC.verify_native(edge,info,row)
        for bad in ("0","1","nan",""):
            with self.assertRaises(ValueError):VC.reverse_position(edge,dict(sent,iconpos=bad))
        drift=dict(row,iconpos=".68")
        VC.reverse_position(edge,drift)
        with self.assertRaises(ValueError):VC.verify_native(edge,info,drift)
        self.assertEqual(VC.point([0,0,0],[100,0,0],.31),VC.point([100,0,0],[0,0,0],.69))

    def test_foreign_preset_or_linear_term_rejected(self):
        table={}
        text="10\tDoor003\t.08\t0\t0\tFalse\t\t0\t1.2\t.08\tid\tFalse"
        VC.preset_record(table,text)
        self.assertEqual(table[10]["resistance_ns2_m8"],.08)
        with self.assertRaises(ValueError):VC.preset_record(table,text)
        for field,value in [(3,"1"),(4,"3"),(5,"True"),(6,"label"),(7,".1"),(8,"2.4"),(9,".3"),(11,"True")]:
            parts=text.split("\t")
            parts[field]=value
            with self.subTest(k=field),self.assertRaises(ValueError):
                VC.preset_record({},"\t".join(parts))

    def test_resistance_editor_requires_a_full_display_permutation(self):
        rows={1:None,9:None,10:dict(name="Door003",resistance_ns2_m8=.06)}
        self.assertFalse(VC.verified_grid(rows,["0","0","0"]))
        self.assertTrue(VC.verified_grid(rows,["3","1","2"]))
        for order in [["3","1"],["3","1","0"],["1","1","2"],["1","2","4"],
                      ["1","2",None],["1","2","3.0"],["1","2","03"]]:
            with self.subTest(order=order),self.assertRaises(ValueError):
                VC.verified_grid(rows,order)

    def test_grid_seal_marker_cannot_stand_in_for_a_stopping(self):
        edge=dict(id=6,control=control("stopping","sealed",0),**{"from":"A"})
        row={"Resistance Type":"1","Resistance":"7.500001E+08","Resistance Total":"750000100",
             "iconpos":".35","Quantity":"0","Notes":VC.note(edge)}
        info={"resistance_grid_numbered":True}
        VC.verify_native(edge,info,row)
        with self.assertRaises(ValueError):VC.verify_native(edge,{},row)
        for field,value in [("Resistance Total","0"),("Resistance Total","nan"),("Resistance","750000101"),
                            ("Quantity","1e-12"),("Resistance Type","0"),("Notes","")]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                VC.verify_native(edge,info,{**row,field:value})

    def test_seal_does_not_allow_nonzero_measurement(self):
        spec=branches()
        spec["airways"][1]["control"]=control("stopping","sealed",0)
        with self.assertRaisesRegex(ValueError,"密闭"):
            M.check_observation(spec,{1:12,2:.001,3:.001,4:11.999,5:11.999})


class Draft(unittest.TestCase):
    setUp=fixture.WorkingCopy.setUp
    call=fixture.WorkingCopy.call
    edit=fixture.WorkingCopy.edit

    def batch(self,changes,pin=None,apply=True):
        args=dict(live_revision=pin or self.zero,changes=changes)
        p=self.call("controls",mode="preview",**args)
        if not apply:return p
        return self.call("controls",mode="apply",preview_sha256=p["preview_sha256"],**args)

    def test_annotation_only_preview_ticket_undo_and_legacy_update(self):
        legacy=dict(airway_id=3,**control())
        initial=self.batch([legacy])
        pin=initial["live_revision"]
        self.assertNotIn("door_type",initial["controls"][0])
        proposal=dict(legacy,door_type="automatic")
        args=dict(self.ref,live_revision=pin,changes=[proposal])
        p=self.hub.request("live_controls",dict(args,mode="preview"))
        self.assertEqual(p["trial_map"]["baseline"],p["trial_map"]["rates"])
        self.assertEqual(p["preview"]["affected_elsewhere"],0)
        row,=p["preview"]["rows"]
        self.assertIn("门型待核",row["before"]["label"])
        self.assertIn("自动风门",row["after"]["label"])
        self.assertEqual(row["after"],p["trial_map"]["controls"][0])
        with self.assertRaisesRegex(ValueError,"预览"):
            self.call("controls",changes=[dict(legacy,door_type="ordinary")],mode="apply",
                      preview_sha256=p["preview_sha256"],live_revision=pin)
        self.assertEqual(self.call("state")["live_revision"],pin)
        out=self.call("controls",changes=[proposal],mode="apply",
                      preview_sha256=p["preview_sha256"],live_revision=pin)
        self.assertEqual(out["controls"],p["trial_map"]["controls"])
        self.assertEqual(out["events"][-1]["values"][0]["after"]["door_type"],"automatic")
        old_client=dict(legacy,state="open",resistance_ns2_m8=0)
        opened=self.batch([old_client],out["live_revision"])
        self.assertNotIn("door_type",old_client)
        self.assertEqual(opened["controls"][0]["door_type"],"automatic")
        clear=dict(old_client,door_type="unknown")
        cleared=self.batch([clear],opened["live_revision"])
        self.assertEqual(clear["door_type"],"unknown")
        self.assertNotIn("door_type",cleared["controls"][0])
        self.assertNotIn("door_type",cleared["events"][-1]["values"][0]["after"])
        self.assertIn("门型待核",cleared["controls"][0]["label"])
        reopened=R.Room(self.root,**self.ref)
        self.assertEqual(reopened.describe()["controls"],cleared["controls"])
        undone=self.call("undo",live_revision=cleared["live_revision"])
        self.assertEqual(undone["controls"],opened["controls"])
        replacement=dict(airway_id=3,**control("regulator","open",0))
        swapped=self.batch([replacement],undone["live_revision"])
        self.assertNotIn("door_type",swapped["controls"][0])
        restored=self.batch([old_client],swapped["live_revision"])
        self.assertNotIn("door_type",restored["controls"][0])

    def test_annotation_is_optional_and_only_doors_accept_the_clear_token(self):
        import mine_mcp
        import sync_controls
        tool=sync_controls.schemas(mine_mcp,{}, {}, {})["sync_live_controls"]
        item=tool["inputSchema"]["properties"]["changes"]["items"]
        self.assertNotIn("door_type",item["required"])
        self.assertEqual(set(item["properties"]["door_type"]["enum"]),set(VC.DOOR_TYPES)|{"unknown"})
        door=dict(airway_id=3,**control())
        first=self.batch([dict(door,door_type="unknown")])
        self.assertNotIn("door_type",first["controls"][0])
        pin=first["live_revision"]
        for other in (dict(kind="remove"),control("stopping","leaky"),
                      control("curtain","lowered"),control("regulator","throttled")):
            for value in ("ordinary","unknown"):
                with self.subTest(other=other,door_type=value),self.assertRaises(ValueError):
                    self.batch([dict(other,airway_id=3,door_type=value)],pin)
        for value in ("",None,[],True,"regulator","AUTOMATIC"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.batch([dict(door,door_type=value)],pin)
        self.assertEqual(self.call("state")["live_revision"],pin)

    def test_preview_read_only_apply_persists_then_undo(self):
        c=[dict(airway_id=3,**control()),dict(airway_id=5,**control("curtain","lowered",.12))]
        p=self.batch(c,apply=False)
        self.assertFalse(p["applied"])
        self.assertEqual(p["preview"]["control_count"],2)
        self.assertFalse(self.room.file.exists())
        self.assertEqual(self.call("state")["seq"],0)
        self.assertTrue(any(abs(r["delta_m3s"])>1.e-4 for r in p["preview"]["rows"]))
        out=self.batch(c)
        self.assertEqual((out["affected"],out["seq"],out["control_count"]),([3,5],1,2))
        self.assertEqual(out["events"][-1]["source"],"facilities")
        self.assertFalse(out["native_solver_verified"] or out["production_approval"])
        another=R.Room(self.root,**self.ref)
        self.assertEqual(another.describe(airway_id=3)["segment"]["control"]["position"],.35)
        removed=self.batch([dict(airway_id=3,kind="remove")],out["live_revision"])
        self.assertEqual(removed["control_count"],1)
        back=self.call("undo",live_revision=removed["live_revision"])
        self.assertEqual(back["controls"],out["controls"])
        self.assertFalse(self.call("undo",live_revision=back["live_revision"])["dirty"])

    def test_complete_trial_map_is_view_only_and_matches_applied_network(self):
        batch=[dict(airway_id=3,**control()),dict(airway_id=5,**control("curtain","lowered",.12))]
        args=dict(self.ref,live_revision=self.zero,changes=batch)
        tool=self.batch(batch,apply=False)
        self.assertNotIn("trial_map",tool)
        first=self.hub.request("live_controls",dict(args,mode="preview"))
        self.assertEqual(first["preview_sha256"],tool["preview_sha256"])
        trial=first["trial_map"]
        self.assertEqual(len(trial["rates"]),first["preview"]["airways"])
        self.assertEqual(set(dict(trial["baseline"])),set(dict(trial["rates"])))
        for row in first["preview"]["rows"]+first["preview"]["largest"]:
            self.assertEqual(dict(trial["baseline"])[row["airway_id"]],row["before_m3s"])
        self.assertFalse(self.room.file.exists())
        applied=self.hub.request("live_controls",dict(args,mode="apply",preview_sha256=first["preview_sha256"]))
        self.assertNotIn("trial_map",applied)
        def check(data,result):
            rates={s["airway_id"]:s["independent_m3s"] for s in result["model"]["segments"]}
            self.assertEqual(dict(data["rates"]),rates)
            self.assertEqual(data["controls"],result["controls"])
        check(trial,applied)
        args.update(live_revision=applied["live_revision"],changes=[dict(airway_id=3,kind="remove")])
        second=self.hub.request("live_controls",dict(args,mode="preview"))
        self.assertEqual([c["airway_id"] for c in second["trial_map"]["controls"]],[5])
        self.assertEqual(second["trial_map"]["baseline"],trial["rates"])
        self.assertEqual(self.call("state")["control_count"],2)
        final=self.hub.request("live_controls",dict(args,mode="apply",preview_sha256=second["preview_sha256"]))
        check(second["trial_map"],final)

    def test_stale_preview_changes_or_basis_must_not_commit(self):
        c=[dict(airway_id=3,**control())]
        p=self.batch(c,apply=False)
        args=dict(mode="apply",live_revision=self.zero,preview_sha256=p["preview_sha256"])
        for key,v in (("position",.22),("resistance_ns2_m8",.21),("basis","另一组")):
            with self.assertRaisesRegex(ValueError,"预览"):
                self.call("controls",changes=[dict(c[0],**{key:v})],**args)
        self.edit(4.7)
        with self.assertRaisesRegex(ValueError,"更新"):self.call("controls",changes=c,**args)
        self.assertEqual(self.call("state")["seq"],1)

    def test_atomic_reject_incomplete_duplicate_driver_and_cut(self):
        c=dict(airway_id=3,**control())
        for changes in [[],[c,c],[c,dict(airway_id=7,kind="remove")],[dict(c,airway_id=True)],
                        [dict(c,airway_id=1)],[dict(c,basis="")],[dict(c,kind="remove")],
                        [dict(c,airway_id=9,state="sealed",kind="stopping",resistance_ns2_m8=0)],
                        [c,dict(c,airway_id=99)],[dict(c,kind="fan")],[dict(c,airway_id=3.0)]]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.batch(changes)
        self.assertFalse(self.room.file.exists())
        with patch.object(self.room,"external",{3}),self.assertRaisesRegex(ValueError,"边界"):
            self.batch([c])
        with self.assertRaisesRegex(ValueError,"边界"):
            with patch.object(self.room,"external",{3}):
                self.room.edit(self.zero,actor="ventsim",native={"edge:3:control":control()})

    def test_position_tracks_geometry_and_fork_keeps_original(self):
        out=self.batch([dict(airway_id=3,**control(),door_type="regulating")])
        after=self.edit([8,24,9],field="end_m",pin=out["live_revision"])
        self.assertNotEqual(out["controls"][0]["point_m"],after["controls"][0]["point_m"])
        self.assertEqual(after["controls"][0]["position"],.35)
        self.call("publish",live_revision=after["live_revision"],new_session="设施方案")
        alt=S.status(self.root,"设施方案",verify=True,inspect=True)["model"]
        self.assertEqual(alt["segments"][2]["control"]["kind"],"door")
        self.assertEqual(alt["segments"][2]["control"]["door_type"],"regulating")
        self.assertIn("调节风门",alt["segments"][2]["control"]["label"])
        self.assertEqual(alt["metrics"]["controls"],1)
        self.assertNotIn("control",self.room.doc["segments"][2])
        self.assertTrue(S.audit(self.root,"设施方案")["clean"])

    def test_legacy_receipt_and_model_stay_sealed_when_displaying_unverified_door(self):
        name="旧版设施"
        old_label="风门（关闭有漏风）"
        # Generate a genuine signed record through the normal offline branch
        # path, with only the derived wording from the earlier build.
        with patch.object(VC,"caption",return_value=old_label):
            out=self.batch([dict(airway_id=3,**control())])
            self.call("publish",live_revision=out["live_revision"],new_session=name)
            before=S.status(self.root,name,verify=True)
            self.assertEqual(before["model"]["segments"][2]["control"]["label"],old_label)
        folder=S.directory(self.root,S.ROOT,name)
        hashes=S.tree(folder)
        current=S.status(self.root,name,verify=True,inspect=True)
        history=S.status(self.root,name,revision_no=before["no"],verify=True)
        self.assertEqual(current["ticket"],before["ticket"])
        self.assertEqual(current["history"],before["history"])
        self.assertEqual(history["revision"],before["revision"])
        self.assertEqual(current["revision"],before["revision"])
        room=R.Room(self.root,name,before["revision"])
        initial=room.snapshot(verify=True)[0]["live_revision"]
        live=room.describe(airway_id=3,include=True)
        self.assertEqual(live["live_revision"],initial)
        self.assertFalse(live["dirty"])
        for view in (current,history,live):
            item=view["model"]["segments"][2]["control"]
            self.assertIn("门型待核",item["label"])
            self.assertNotIn("door_type",item)
            self.assertEqual(item,live["segment"]["control"])
            self.assertEqual(item,live["controls"][0])
        self.assertEqual(room.doc["segments"][2]["control"]["label"],old_label)
        self.assertNotIn("door_type",M.ways(room.spec)[3]["control"])
        self.assertTrue(S.audit(self.root,name)["clean"])
        self.assertEqual(S.tree(folder),hashes)

    def test_old_geometry_edit_preserves_control_but_same_field_conflicts(self):
        orig=self.room.spec
        a=self.room.patch(orig,{"edge:3:control":control()})
        b=self.room.patch(orig,{"edge:3:width":4.8})
        d,conflict=R.merge(orig,a,b)
        self.assertFalse(conflict)
        self.assertEqual(M.ways(self.room.patch(a,d))[3]["control"],control())
        c=self.room.patch(orig,{"edge:3:control":control(value=.4)})
        d,conflict=R.merge(orig,a,c)
        self.assertFalse(d)
        self.assertEqual(list(conflict),["edge:3:control"])


class WestLessons(unittest.TestCase):
    def setUp(self):
        import test_example_sessions as examples
        examples.BuiltInModels.setUp(self)
        self.call=lambda *a,**k:examples.BuiltInModels.call(self,*a,**k)
        made=self.call("sync_create",session="核对设施",example="yunxiu_west")
        self.pin=dict(session="核对设施",revision=made["revision"])
        self.head=self.call("sync_live_state",**self.pin)["live_revision"]

    def lesson(self,key="V01",success=True,**extra):
        out=self.call("sync_live_controls",success,service="mine3d",
                      **{**self.pin,"mode":"lesson","lesson":key,"live_revision":self.head,**extra})
        if not success:return
        self.assertFalse(out["applied"] or out["native_solver_verified"] or out["production_approval"])
        self.assertEqual(self.head,out["live_revision"])
        return out["lesson"]

    def apply(self,changes):
        args=dict(self.pin,changes=changes,live_revision=self.head)
        p=self.call("sync_live_controls",mode="preview",**args)
        self.head=self.call("sync_live_controls",mode="apply",preview_sha256=p["preview_sha256"],**args)["live_revision"]

    def test_west_reference_sets_do_not_cross_or_alter_student_work(self):
        for key,total in (("V01",4),("V02",8),("V03",8)):
            old=self.head
            start=self.lesson(key)
            self.assertEqual((start["correct"],start["total"],start["airways"]),(0,total,199))
            self.assertFalse(start["passed"])
            self.assertTrue(all(r["issues"]==["未布置"] for r in start["rows"]))
            self.apply([dict(r["target"],basis="本地教学练习") for r in start["rows"]])
            self.lesson(key,False,live_revision=old)
            graded=self.lesson(key)
            self.assertTrue(graded["passed"])
            self.assertEqual(graded["correct"],graded["total"])
            self.assertLess(graded["max_delta_m3s"],7e-6)
            self.assertFalse(self.lesson("V02" if key!="V02" else "V03")["passed"])
            done=self.call("sync_live_state",**self.pin)
            self.assertEqual(done["live_revision"],self.head)
            self.head=self.call("sync_live_undo",live_revision=self.head,**self.pin)["live_revision"]

    def test_west_v03_one_door_change_and_undo(self):
        self.apply([r["target"] for r in self.lesson("V02")["rows"]])
        draft=self.lesson("V03")
        self.assertEqual((draft["correct"],draft["total"]),(7,8))
        failed=[r for r in draft["rows"] if r["issues"]]
        self.assertEqual([(r["airway_id"],r["issues"]) for r in failed],[(64,["附加风阻"])])
        diff=draft["compare"]
        self.assertEqual(diff["baseline"],"V02")
        self.assertEqual(diff["initial"],[r["target"] for r in self.lesson("V02")["rows"]])
        self.assertAlmostEqual(diff["before_m3s"],2.83630287,places=6)
        self.assertAlmostEqual(diff["reference_m3s"],2.46539681,places=6)
        self.assertAlmostEqual(diff["current_m3s"],diff["before_m3s"],delta=1.e-5)
        self.assertLess(diff["abs_change_m3s"],0)
        self.assertGreater(diff["changed"],1)
        self.apply([failed[0]["target"]])
        done=self.lesson("V03")
        self.assertTrue(done["passed"])
        self.assertAlmostEqual(done["compare"]["current_m3s"],diff["reference_m3s"],delta=1.e-5)
        self.assertFalse(self.lesson("V02")["passed"])
        self.head=self.call("sync_live_undo",live_revision=self.head,**self.pin)["live_revision"]
        self.assertTrue(self.lesson("V02")["passed"])
        self.assertEqual(self.lesson("V03")["correct"],7)

    def test_extra_or_shifted_control_fails_even_when_all_flows_match(self):
        rows=[x["target"] for x in self.lesson()["rows"]]
        rows[0]["position"]=.3
        rows.append(dict(airway_id=58,**control("door","open",0)))
        self.apply(rows)
        graded=self.lesson()
        self.assertEqual(graded["rows"][0]["issues"],["位置"])
        self.assertEqual(graded["extra"],[58])
        self.assertLess(graded["max_delta_m3s"],7e-6)
        self.assertFalse(graded["passed"])

    def test_lesson_checks_scope_references_and_unchanged_baseline(self):
        import sync_controls
        self.lesson(success=False,changes=[])
        self.lesson("V04",False)
        with patch.object(sync_controls,"LESSON_DIGEST","0"*64):
            self.lesson(success=False)
        self.head=self.call("sync_live_edit",live_revision=self.head,**self.pin,
                            changes=[dict(airway_id=64,field="width_m",value=5.4)])["live_revision"]
        self.lesson(success=False)


class ControlFiles(unittest.TestCase):
    setUp=files.LocalTemplate.setUp
    call=fixture.WorkingCopy.call
    tick=files.LocalTemplate.tick
    batch=Draft.batch

    def first(self,**door):
        c=[dict(airway_id=3,**control(),**door),dict(airway_id=6,**control("stopping","sealed",0))]
        draft=self.batch(c)
        self.p=files.B.Pair(self.room,draft["live_revision"])
        result=self.tick()
        self.assertEqual(result["phase"],"following")
        return result["latest"]

    def test_ledger_coordinates_provenance_and_independent_notes(self):
        spec=branches()
        spec["airways"][1]["control"]=control(value=30,pos=.25)
        out=self.root/"ledger"
        with patch.object(V,"template",return_value=None):
            summary=V.create(spec,out,solve=True)
        self.assertEqual(summary["control_count"],1)
        self.assertFalse(summary["native_solver_verified"])
        with (out/"controls.csv").open(encoding="utf-8-sig",newline="") as f:
            row,=csv.DictReader(f)
        self.assertEqual((row["tag"],row["design_from"],row["design_to"],row["flow_source"]),
                         ("Door002","B","C","independent"))
        self.assertEqual([float(row[k]) for k in ("east_m","north_m","elevation_m")],[5.25,1.,0.])
        self.assertAlmostEqual(float(row["extra_drop_pa"]),480,places=5)
        raw,marked=out/"raw.vsm",out/"marked.vsm"
        files.synthetic_builder(V,spec,None,raw)
        solver=V._script("solve-network")
        solver.write_display(raw,marked,solver.solve(spec))
        lines=gzip.decompress(marked.read_bytes()).decode().splitlines()
        idx=next(i for i,l in enumerate(lines) if l.startswith("MAIN\t"))
        notes=lines[idx].split("\t").index("Notes")
        self.assertEqual(lines[idx+2].split("\t")[notes],VC.note(spec["airways"][1]))
        self.assertEqual(lines[idx+3].split("\t")[notes],solver.IDENTITY)

    def test_private_3dp_marks_without_extra_geometry_on_axis_copy(self):
        latest=self.first()
        self.assertEqual(latest["control_count"],2)
        self.assertEqual(latest["solids"],12)
        h,v=self.p.copies[:2]
        self.assertEqual(len(F.G._read_strings(h.path.read_bytes())),12)
        packed=F.G.cab.unpack((self.root/latest["files"]["view"]).read_bytes())
        symbols=F.G._read_strings(packed[F.G.cab.STRINGS])
        marks={s.layer for s in symbols if s.layer.startswith("CTRL_")}
        self.assertEqual(marks,{"CTRL_DOOR_V3_CLOSED","CTRL_STOPPING_V6_SEALED"})
        self.assertEqual(v.read(self.room,v.sha,initial=True),self.room.snapshot()[1])
        files.put_d(h.path,9)
        self.assertEqual(self.tick()["latest"]["control_count"],2)
        self.assertNotEqual(latest["controls"][0]["point_m"],self.p.latest["controls"][0]["point_m"])

    def test_saved_preset_change_reaches_h_view_and_does_not_echo(self):
        self.first()
        h,v=self.p.copies[:2]
        text=gzip.decompress(v.path.read_bytes()).decode("utf-8-sig").splitlines()
        p=next(i for i,x in enumerate(text) if "\tDoor003\t" in x)
        parts=text[p].split("\t")
        parts[2]=parts[9]="0.22"
        text[p]="\t".join(parts)
        m=next(i for i,x in enumerate(text) if x.startswith("MAIN\t"))
        keys=text[m].split("\t")
        j=next(i for i in range(m+1,m+13) if text[i].split("\t")[keys.index("Unique No")]=="3")
        row=text[j].split("\t")
        index=keys.index("Resistance")
        row[index]=str(float(row[index])-.06+.22)
        text[j]="\t".join(row)
        v.path.write_bytes(gzip.compress(("\r\n".join(text)+"\r\n").encode(),mtime=0))
        out=self.tick()
        self.assertEqual(out["phase"],"following")
        self.assertEqual(out["latest"]["version"],2)
        self.assertEqual(out["latest"]["controls"][0]["resistance_ns2_m8"],.22)
        self.assertEqual(self.tick()["latest"]["version"],2)
        self.assertEqual(self.room.describe()["events"][-1]["source"],"ventsim")

    def edited_grid(self,value,*,shock=0,duplicate=False):
        v=self.p.copies[1]
        text=gzip.decompress(v.path.read_bytes()).decode("utf-8-sig").splitlines()
        p=next(i for i,x in enumerate(text) if "\tDoor003\t" in x)
        a=next(i for i in range(p,-1,-1) if text[i].startswith("RESISTANCES"))
        for i in range(a+1,p+1):
            r=text[i].split("\t")
            r[4]=str(i-a if not duplicate or i!=p else 1)
            if i==p:
                old=float(r[2])
                r[2]=r[9]=str(value)
            text[i]="\t".join(r)
        m=next(i for i,x in enumerate(text) if x.startswith("MAIN\t"))
        keys=text[m].split("\t")
        # The minimal offline writer lacks the optional editor-only shock
        # selector. Model the numbered editor save, keeping real rows strict.
        if "shock Type" not in keys and text[a+1].startswith("2\ttest\t"):
            keys.insert(-1,"shock Type")
            text[m]="\t".join(keys)
            for i in range(m+1,m+13):
                text[i]+="\t1"
        for i in range(m+1,m+13):
            r=text[i].split("\t")
            self.assertEqual(r[keys.index("shock Type")],"1")
            uid=r[keys.index("Unique No")]
            if uid=="3":
                k=keys.index("Resistance")
                r[k]=str(float(r[k])-old+value)
            if uid=="6":
                r[keys.index("Resistance")]=r[keys.index("Resistance Total")]="7.500001E+08"
            if uid=="4":r[keys.index("shock factor")]=str(shock)
            text[i]="\t".join(r)
        v.path.write_bytes(gzip.compress(("\r\n".join(text)+"\r\n").encode(),mtime=0))

    def test_saved_editor_grid_changed_and_returned_to_issued_basis(self):
        self.first(door_type="regulating")
        issued=self.room.snapshot()[1]
        self.edited_grid(.12)
        out=self.tick()
        self.assertEqual(out["phase"],"following",out.get("message"))
        self.assertEqual(out["last"]["changed"],[3])
        item=M.ways(self.room.snapshot()[1])[3]["control"]
        self.assertEqual(item["resistance_ns2_m8"],.12)
        self.assertIn("待复核",item["basis"])
        self.assertEqual(item["door_type"],"regulating")
        self.edited_grid(.06)
        self.assertEqual(self.tick()["latest"]["version"],3)
        self.assertEqual(issued,self.room.snapshot()[1])
        self.assertEqual(self.tick()["latest"]["version"],3)

    def test_edited_preset_does_not_mask_unmodelled_shock(self):
        self.first()
        self.edited_grid(.12,shock=.05)
        result=self.tick()
        self.assertEqual(result["phase"],"blocked")
        self.assertIn("局部损失",result["message"])
        self.assertEqual(self.room.describe()["seq"],1)

    def test_corrupt_grid_number_never_overwrites_draft(self):
        self.first()
        self.edited_grid(.12,duplicate=True)
        self.assertEqual(self.tick()["phase"],"blocked")
        self.assertEqual(self.room.describe()["seq"],1)

    def test_corrupt_seal_not_accepted_as_an_edit(self):
        self.first()
        _,v=self.p.copies[:2]
        text=gzip.decompress(v.path.read_bytes()).decode("utf-8-sig")
        self.assertIn("MC Seal006 sealed",text)
        text=text.replace("MC Seal006 sealed","MC Seal006 leaky")
        v.path.write_bytes(gzip.compress(text.encode(),mtime=0))
        self.assertEqual(self.tick()["phase"],"blocked")
        self.assertEqual(self.room.describe()["seq"],1)


if __name__=="__main__":unittest.main()
