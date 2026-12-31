"""Closed, simulated networks only. No Ventsim run, no user directory access."""
import gzip
import time
import unittest
from unittest.mock import patch

import test_live_files as fx
import test_live_reconnect as restart
import mine_link as L
import sync_live_flows as Q


def store(path, vent, spec, *, zero=False, pressure=False, total=False, imbalance=False, stamp=1):
    """Encode a *synthetic* stationary result to exercise the untrusted file path."""
    solution = vent._script("solve-network").solve(spec)
    wanted = {r["id"]:r["flow_m3s"] for r in solution["airways"]}
    sealed = {e["id"] for e in spec["airways"] if vent.VC.blocked(e)}
    text = gzip.decompress(path.read_bytes()).decode("utf8").splitlines()
    start = next(i for i,s in enumerate(text) if s.startswith("MAIN\t"))
    cols = {key:i for i,key in enumerate(text[start].split("\t")) if key}
    for pos in range(start+1,start+len(wanted)+1):
        row = text[pos].split("\t")
        i = int(row[cols["Unique No"]])
        rate = 0. if zero else wanted[i]
        if imbalance and i==3:
            rate+=.25
        r = float(row[cols["Resistance"]])
        if i in sealed:
            r = vent.VC.SAVED_BLOCK
            row[cols["Resistance"]] = str(r)
        row[cols["Quantity"]] = str(rate)
        row[cols["Pressure Branch"]] = str(0 if pressure and i==3 else -r*rate*abs(rate))
        row[cols["Resistance Total"]] = str(0 if zero or total and i==3 else r)
        text[pos] = "\t".join(row)
    path.write_bytes(gzip.compress(("\r\n".join(text)+"\r\n").encode(),mtime=stamp))
    return wanted


class Flow(unittest.TestCase):
    call = fx.LocalTemplate.call
    edit = fx.LocalTemplate.edit
    wait = fx.LocalTemplate.wait
    run_files = restart.Restart.run_files
    reopen = restart.Restart.reopen
    preview = restart.Restart.preview
    connect = restart.Restart.connect

    def setUp(self):
        restart.Restart.setUp(self)
        self.run_files("start")
        self.svc = self.hub.files
        self.wait(self.svc,"following")
        self.cp = restart.C._path(self.room)
        self.group = self.svc.pair.home
        self.v = self.svc.pair.copies[1].path
        self.ack = 0

    def save(self,**kw):
        desired = store(self.v,self.vent,self.room.spec,stamp=self.ack+1,**kw)
        self.ack += 1
        until = time.monotonic()+15
        while time.monotonic()<until:
            status = self.svc.info()
            self.assertNotIn(status['phase'],("blocked","error"),status.get('message'))
            if status["phase"]=="following" and status["received"]==self.ack:
                self.assertEqual(status["vent_editions"],[1])
                self.assertEqual(status["last"]["vent_saves"],[1])
                self.assertEqual(status["last"]["fields"],0)
                return desired
            time.sleep(.03)
        self.fail("save not acknowledged")

    def flows(self,**kw):
        return self.run_files("flows",edition=1,**kw)["flows"]

    def test_refresh_with_same_revision_and_no_new_edition(self):
        self.assertEqual(self.svc.info()["vent_editions"],[])
        with self.assertRaisesRegex(L.LinkError,"VSM"):
            self.flows()
        wanted = self.save()
        state = self.room.snapshot(verify=True)
        with patch.object(Q,"_diagnostic",wraps=Q._diagnostic) as evaluate:
            a = self.flows(airway_id=3)
            self.assertEqual(a["status"],"compared")
            self.assertEqual(a["selected"]["id"],3)
            self.assertTrue(a["file_checks_passed"])
            self.assertFalse(a["convergence_verified"] or a["native_solver_verified"] or a["native_window_write"])
            self.assertEqual({r["id"]:r["saved_m3s"] for r in a["rows"]},wanted)
            self.assertNotIn("path",a)
            a["rows"][0]["saved_m3s"]=1.e10
            b = self.flows(airway_id=1,offset=1)
            self.assertEqual(b["selected"]["saved_m3s"],wanted[1])
            self.assertEqual(len(b["rows"]),11)
            self.assertEqual(evaluate.call_count,1)
            self.save(zero=True)
            c = self.flows()
            self.assertEqual(c["status"],"zero_flow")
            self.assertEqual(c["rows"],[])
            self.assertNotIn("selected",c)
            self.assertNotEqual(c["sha256"],a["sha256"])
            self.assertEqual(evaluate.call_count,2)
        self.assertEqual(self.svc.info()["editions"],1)
        self.assertEqual(self.svc.info()["latest"]["flow_source"],"zero_initial")
        self.assertEqual(self.room.snapshot(verify=True),state)

    def test_bad_hydraulics_keep_geometry_and_hide_values(self):
        for key,expected in (("pressure","pressure_review"),("total","resistance_review"),("imbalance","flow_mismatch")):
            with self.subTest(key=key):
                self.save(**{key:True})
                c = self.flows(airway_id=3)
                self.assertFalse(c["file_checks_passed"] or c["rows"])
                self.assertNotIn("selected",c)
                self.assertEqual(c["status"],expected)
                self.assertEqual(self.room.snapshot()[0]["live_revision"],self.zero)

    def test_wrong_client_or_non_group_input(self):
        self.save()
        for arg in (dict(edition=True),dict(edition=2),dict(edition=1,offset=False),dict(edition=1,offset=12),
                    dict(edition=1,airway_id=False),dict(edition=1,airway_id=999),
                    dict(edition=1,offset=None),dict(edition=1,endpoint="end"),dict(edition=1,ticket="a"*64),
                    dict(edition=1,path="file.vsm")):
            with self.subTest(args=arg), self.assertRaises(L.LinkError):
                self.run_files("flows",**arg)
        with self.assertRaises(L.LinkError):
            self.hub.request("live_files",dict(self.ref,mode="flows",edition=1,live_revision=self.zero))
        self.reopen()
        with self.assertRaises(L.LinkError):
            self.flows()
        self.connect(self.preview(),1)
        self.assertEqual(self.flows()["status"],"compared")

    def test_different_input_must_not_show_old_flows(self):
        self.save()
        a = self.flows(airway_id=3)
        edit = self.edit(4.5)
        self.wait(self.svc,"following",2)
        with self.assertRaises(L.LinkError):
            self.call("files",mode="flows",live_revision=self.zero,edition=1)
        old = self.flows(airway_id=3)
        self.assertEqual(old["status"],"inputs_changed")
        self.assertEqual(old["changed_fields"],1)
        self.assertFalse(old["rows"] or old["file_checks_passed"])
        self.assertNotIn("selected",old)
        self.call("undo",live_revision=edit["live_revision"])
        self.wait(self.svc,"following",3)
        self.assertEqual(self.flows(airway_id=3)["selected"],a["selected"])

    def test_change_during_calculation_drops_response(self):
        self.save()
        target = self.svc.pair.copies[0].path
        real = Q._diagnostic
        def crossed(*args):
            result=real(*args)
            fx.put_d(target,112)
            return result
        with patch.object(Q,"_diagnostic",side_effect=crossed), self.assertRaisesRegex(L.LinkError,"核对期间"):
            self.flows()
        self.wait(self.svc,"following",2)
        self.assertEqual(self.flows()["status"],"inputs_changed")

    def test_reference_is_explicit_scoped_and_never_written_back(self):
        self.save()
        a = self.flows(airway_id=3)
        def change(mode,ticket):
            return self.run_files(mode,edition=1,airway_id=3,ticket=ticket)["flows"]
        initial = self.cp.read_bytes()
        with self.assertRaises(L.LinkError):
            change("mark_flow","f"*64)
        self.assertIsNone(self.flows()["reference"])
        b = change("mark_flow",a["sha256"])
        self.assertEqual(b["change"]["count"],0)
        self.assertEqual(b["selected"]["reference_m3s"],a["selected"]["saved_m3s"])
        self.assertEqual(b["selected"]["change_m3s"],0)
        with self.assertRaises(L.LinkError):
            change("mark_flow",a["sha256"])
        with self.assertRaises(L.LinkError):
            change("clear_flow","f"*64)
        self.assertEqual(self.cp.read_bytes(),initial)
        self.save(zero=True)
        zero = self.flows()
        self.assertFalse(zero["file_checks_passed"])
        self.assertNotIn("change",zero)
        self.assertNotIn("selected",zero)
        self.assertEqual(zero["reference"],b["reference"])
        result = change("clear_flow",a["sha256"])
        self.assertIsNone(result["reference"])
        with self.assertRaises(L.LinkError):
            change("mark_flow",zero["sha256"])
        self.save()
        change("mark_flow",self.flows()["sha256"])
        self.run_files("stop")
        self.assertIsNone(self.svc.pair.flow_reference)
        self.run_files("resume")
        self.wait(self.svc,"following")
        self.assertIsNone(self.flows()["reference"])
        self.assertEqual(self.room.snapshot(verify=True)[0]["live_revision"],self.zero)

    def test_multiple_design_directions_do_not_count_a_file_flip_as_a_flow_reversal(self):
        # Use a separate copy of the saved page to exercise threshold and axis logic.
        self.save()
        a = self.flows(airway_id=3)
        self.run_files("mark_flow",edition=1,ticket=a["sha256"])
        from copy import deepcopy
        pair = self.svc.pair
        with self.svc.cycle:
            meta,spec,before = deepcopy(pair.flow_reference)
            x = next(r for r in a["rows"] if abs(r["saved_m3s"])>.01)
            y = next(r for r in a["rows"] if r["id"]!=x["id"])
            before[x["id"]] = -x["saved_m3s"]
            before[y["id"]] -= .00009
            pair.flow_reference = meta,spec,before
        q = self.flows(airway_id=x["id"])
        self.assertEqual(q["change"]["reversals"],1)
        self.assertEqual(q["change"]["count"],1)
        self.assertEqual(q["change"]["max_id"],x["id"])
        self.assertAlmostEqual(q["selected"]["change_m3s"],2*x["saved_m3s"])
        self.assertEqual(q["selected"]["saved_m3s"],x["saved_m3s"])
        self.assertEqual(self.flows()["reference"]["sha256"],a["sha256"])

    def test_map_atomic_signed_values_reference_and_no_write(self):
        self.save()
        f=self.flows()
        def on_map(s):
            return self.run_files("flow_map",edition=1,ticket=s["flow_sha256"])["map"]
        source=self.v.read_bytes()
        a=on_map(f)
        self.assertEqual(a["schema"],"mine-saved-flow-map/1")
        self.assertEqual(a["session"],self.ref["session"])
        self.assertEqual(a["flow_sha256"],f["flow_sha256"])
        self.assertEqual(a["values"],[[r["id"],r["start"],r["end"],r["saved_m3s"],None] for r in f["rows"]])
        self.assertFalse(a["native_solver_verified"] or a["native_window_write"])
        self.assertIsNone(a["reference"])
        marked=self.run_files("mark_flow",edition=1,ticket=f["sha256"])["flows"]
        with self.assertRaises(L.LinkError):on_map(f)
        b=on_map(marked)
        self.assertEqual([r[-1]for r in b["values"]],[r[-2]for r in b["values"]])
        self.assertEqual(b["received"],1)
        self.assertEqual(source,self.v.read_bytes())
        self.assertFalse((self.root/"工作台导出").exists())
        self.save()
        with self.assertRaises(L.LinkError):on_map(marked)
        self.assertEqual(on_map(self.flows())["received"],2)

    def test_map_requires_checked_save_and_refuses_unverified_edges(self):
        import sync_flow_map as chart
        from copy import deepcopy
        self.save()
        f=self.flows()
        for mode in ("flow_map","export_map"):
            for args in ({},{"ticket":f["flow_sha256"],"offset":0},{"ticket":"b"*64}):
                with self.assertRaises(L.LinkError):self.run_files(mode,edition=1,**args)
        for k,value in (("status","difference"),("rows",f["rows"][:-1]),("file_checks_passed",False)):
            with self.assertRaises(L.LinkError):chart.overlay(self.svc.pair,self.room.spec,dict(f,**{k:value}))
        for key,value in (("saved_m3s",float("nan")),("start","foreign"),("id",99999)):
            bad=deepcopy(f)
            bad["rows"][0][key]=value
            with self.assertRaises(L.LinkError):chart.overlay(self.svc.pair,self.room.spec,bad)
        self.save(zero=True)
        with self.assertRaises(L.LinkError):self.run_files("export_map",edition=1,ticket=f["flow_sha256"])
        self.assertFalse((self.root/"工作台导出").exists())

    def test_flow_drawing_matches_unpacked_strings_and_direction(self):
        import json,hashlib,csv,math
        import native_geometry as G
        self.save()
        f=self.flows()
        marked=self.run_files("mark_flow",edition=1,ticket=f["sha256"])["flows"]
        saved={p:p.read_bytes()for p in self.group.rglob('*')if p.is_file()}
        r=self.run_files("export_map",edition=1,ticket=marked["flow_sha256"])["exported"]
        base=self.root/r["folder"]
        self.assertEqual(base.parent,self.root/"工作台导出")
        self.assertEqual(len(r["files"]),9)
        self.assertEqual(len(r["boundaries"])+r["physical"],12)
        self.assertFalse(r["native_window_write"] or r["native_solver_verified"])
        self.assertEqual({p:p.read_bytes()for p in self.group.rglob('*')if p.is_file()},saved)
        for k,h in r["files"].items():self.assertEqual(hashlib.sha256((base/k).read_bytes()).hexdigest(),h)
        data=json.loads((base/"流向索引.json").read_bytes())
        self.assertEqual(data["flow_sha256"],r["flow_sha256"])
        parts=G.cab.unpack((base/"Flow.3dp").read_bytes())
        self.assertNotIn(G.cab.MESHES,parts)
        self.assertEqual(parts[G.cab.STRINGS],(base/"Flow.3ds").read_bytes())
        lines=G._read_strings(parts[G.cab.STRINGS])
        self.assertEqual(len(lines),3*r["physical"])
        self.assertEqual(len(list(csv.reader((base/"流向索引.csv").read_text("utf-8-sig").splitlines()))),13)
        for e in data["records"]:
            if e["id"] in r["boundaries"]:
                self.assertIsNone(e["layer"])
                continue
            self.assertEqual(e["color"],"EQ")
            axis,a,b=[s.vertices for s in lines if s.layer==e["layer"]]
            self.assertEqual([list(p)for p in axis],[e["start_m"],e["end_m"]])
            if abs(e["saved_m3s"])<=data["zero_tolerance_m3s"]:
                self.assertTrue(a[0]==a[-1] and b[0]==b[-1])
                continue
            self.assertEqual(a[1],b[1])
            for tip in (a,b):
                for tail in (tip[0],tip[-1]):
                    dot=math.fsum((u-v)*(y-x) for u,v,x,y in zip(tip[1],tail,*axis))
                    self.assertGreater(dot*e["saved_m3s"],0)

    def test_airmap_presentation_uses_magnitude_and_keeps_vertical_sign(self):
        import sync_flow_map as chart
        self.assertEqual(chart._symbol(-2,-3,False),("REV","DN"))
        self.assertEqual(chart._symbol(3,-2,False),("FWD","UP"))
        self.assertEqual(chart._symbol(-1,1,False),("REV","EQ"))
        self.assertEqual(chart._symbol(0,3,True),("SEALED","SEALED"))
        self.assertEqual(chart._symbol(0,None,False),("ZERO","ZERO"))
        with self.assertRaises(L.LinkError):chart._symbol(1,None,True)
        for kind,sign in (("FWD",1),("REV",-1)):
            for a,t,b in chart._glyph((10,15,-45),(10,15,115),(1,0,0),(0,1,0),5,kind,.77):
                self.assertEqual(t[:2],(10,15))
                self.assertGreater((t[2]-a[2])*sign,0)
        with self.assertRaises(L.LinkError):
            list(chart._glyph((0,0,0),(0,0,0),(1,0,0),(0,1,0),3,"FWD",.23))

    def test_flow_map_guard_detects_concurrent_input_change(self):
        import sync_flow_map as chart
        self.save()
        a=self.flows()
        drawing=chart.drawing
        def save_during_render(*args):
            ppt=drawing(*args)
            fx.put_d(self.svc.pair.copies[0].path,112)
            return ppt
        with patch.object(chart,"drawing",side_effect=save_during_render), self.assertRaisesRegex(L.LinkError,"核对期间"):
            self.run_files("export_map",edition=1,ticket=a["flow_sha256"])
        self.assertEqual(list((self.root/"工作台导出").iterdir()),[])
        self.wait(self.svc,"following",2)
        self.assertEqual(self.flows()["status"],"inputs_changed")

    def test_report_requires_last_read_and_contains_every_airway(self):
        import csv
        import hashlib
        import json
        self.save()
        a = self.flows(airway_id=3)
        ticket=a["flow_sha256"]
        self.assertEqual(ticket,self.flows(offset=1)["flow_sha256"])
        marked=self.run_files("mark_flow",edition=1,ticket=a["sha256"])["flows"]
        self.assertNotEqual(ticket,marked["flow_sha256"])
        with self.assertRaises(L.LinkError):
            self.run_files("export_flows",edition=1,ticket=ticket)
        with self.assertRaises(L.LinkError):
            self.run_files("export_flows",edition=1,ticket=marked["flow_sha256"],offset=0)
        self.assertFalse((self.root/"工作台导出").exists())
        for key in ("export","repeat"):
            r = self.run_files("export_flows",edition=1,ticket=marked["flow_sha256"])["exported"]
            folder = (self.root/r["folder"]).resolve()
            self.assertEqual(folder.parent,self.root/"工作台导出")
            self.assertEqual(sorted(r["files"]),sorted(f.name for f in folder.iterdir()))
            for name,digest in r["files"].items():
                self.assertEqual(digest,hashlib.sha256((folder/name).read_bytes()).hexdigest())
            data=json.loads((folder/"风量数据.json").read_bytes())
            self.assertTrue(data["teaching_only"])
            self.assertFalse(data["native_solver_verified"] or data["convergence_verified"])
            self.assertNotIn("selected",data)
            self.assertEqual(data["change"]["count"],0)
            self.assertEqual(r["flow_sha256"],data["flow_sha256"])
            with (folder/"逐路风量.csv").open(encoding="utf-8-sig",newline="") as f:
                rows=list(csv.reader(f))
            self.assertEqual(len(rows),13)
            self.assertTrue(all(len(row)==len(rows[0]) for row in rows))
            self.assertEqual([float(row[13]) for row in rows[1:]], [r["saved_m3s"] for r in data["rows"]])
            html = (folder/"index.html").read_text("utf8")
            self.assertIn("带符号增减",html)
            self.assertEqual(html.count('data-id="'),12)
            self.assertNotIn(str(self.root),html)
        self.assertEqual(len(list((self.root/"工作台导出").iterdir())),2)

    def test_export_rechecks_saves_before_rename(self):
        import sync_flow_report as report
        self.save()
        a = self.flows()
        original=report.render
        def concurrent(data):
            fx.put_d(self.svc.pair.copies[0].path,112)
            return original(data)
        with patch.object(report,"render",side_effect=concurrent), self.assertRaisesRegex(L.LinkError,"核对期间"):
            self.run_files("export_flows",edition=1,ticket=a["flow_sha256"])
        self.assertEqual(list((self.root/"工作台导出").iterdir()),[])
        self.wait(self.svc,"following",2)
        self.assertEqual(self.flows()["status"],"inputs_changed")

    def test_door_annotation_only_changes_labels_and_reference_not_flow_or_axis(self):
        import csv, io, json
        from copy import deepcopy
        import sync_flow_report as report
        import sync_flow_map as chart
        self.save()
        data = self.flows(airway_id=3)
        pair = self.svc.pair
        current = deepcopy(self.room.spec)
        previous = deepcopy(current)
        def annotate(spec, name):
            control = dict(kind="door", state="open", position=.27,
                           resistance_ns2_m8=0, basis="虚构风门样例")
            if name is not None:
                control["door_type"] = name
            Q.M.ways(spec)[3]["control"] = control
        annotate(previous,"ordinary")
        values = {row["id"]:row["saved_m3s"] for row in data["rows"]}
        receipt = {k:data[k] for k in ("version","token","received","sha256")}
        editor = pair.copies[1]
        result = self.vent.editor_values(self.room.spec, editor.path, digest=editor.sha,
                                         tables=editor.tables, identity=editor.identity)
        for key,label in [(None,"风门（门型待核）"), ("ordinary","普通风门"),
                          ("automatic","自动风门"), ("regulating","调节风门")]:
            with self.subTest(door_type=key):
                annotate(current,key)
                # Reuse the synthetic checked readings. The open door adds no loss.
                with patch.object(self.vent,"editor_values",return_value=deepcopy(result)):
                    saved=Q._diagnostic(current,editor)
                self.assertEqual(saved["status"],"compared")
                row=next(item for item in saved["rows"] if item["id"]==3)
                self.assertEqual(row.get("door_type"),key)
                self.assertEqual(row["saved_m3s"],values[3])
                out=dict(deepcopy(data),**saved,selected=deepcopy(row))
                with patch.object(pair,"flow_cache",(None,saved)), patch.object(
                        pair,"flow_reference",(receipt,previous,values)):
                    Q.reference(pair,current,out,"flows",None)
                    self.assertEqual(out["selected"]["reference_door_type"],"ordinary")
                    self.assertEqual(out["change"]["count"],0)
                    full=report.report(pair,current,out)
                csv_rows=list(csv.reader(io.StringIO(report.table(full).decode("utf-8-sig"))))
                self.assertEqual(csv_rows[3][4],label+" · 开启")
                self.assertEqual(csv_rows[3][16],"普通风门 · 开启")
                self.assertIn(label+" · 开启",report.render(full).decode())
                files,book=chart.drawing(pair,current,out)
                idx=list(csv.reader(io.StringIO(files["流向索引.csv"].decode("utf-8-sig"))))
                self.assertEqual(idx[3][10:12],[label,"开启"])
                self.assertEqual(book["records"][2]["control"].get("door_type"),key)
                self.assertEqual(json.loads(files["流向索引.json"])["records"][2],book["records"][2])
                mismatch=deepcopy(out)
                mismatch["rows"][2]["door_type"]="ordinary" if key!="ordinary" else "automatic"
                with self.assertRaises(L.LinkError):
                    chart.overlay(pair,current,mismatch)

    def test_plain_export_quotes_cells_and_escapes_model_names(self):
        import csv
        import io
        import json
        import sync_flow_report as report
        self.save()
        a=self.flows()
        r=self.run_files("export_flows",edition=1,ticket=a["flow_sha256"])["exported"]
        data=json.loads((self.root/r["folder"]/"风量数据.json").read_bytes())
        data["session"]='</title><script>attack()</script>'
        data["rows"][0].update(name='＝HYPERLINK("a")',start="\t=2+3",end="</td><img onerror='x'>",basis="+8")
        html=report.render(data).decode()
        self.assertNotIn("<script>attack",html)
        self.assertNotIn("<img",html)
        self.assertNotIn("带符号增减",html)
        row=list(csv.reader(io.StringIO(report.table(data).decode("utf-8-sig"))))[1]
        self.assertTrue(all(row[i].startswith("'") for i in (1,2,7)))
        self.assertEqual(row[16:21],[""]*5)

    def test_identity_and_table_must_survive_even_with_valid_flows(self):
        self.save()
        editor = self.svc.pair.copies[1]
        for change in (dict(tables="b"*64),dict(digest="f"*64),dict(identity={})):
            with self.subTest(expected=change), self.assertRaises(ValueError):
                receipt=dict(tables=editor.tables,digest=editor.sha,identity=editor.identity)
                self.vent.editor_values(self.room.spec,self.v,**{**receipt,**change})


if __name__=="__main__":
    unittest.main()
