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
