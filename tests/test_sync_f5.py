"""Exercise the workbench F5 exchange on synthetic 4.0 tables, never an engine claim."""
import hashlib
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/"src/skills").is_dir():
    ROOT = ROOT/"src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control", "hintcad-control"):
    sys.path.insert(0, str(ROOT/"skills"/skill/"scripts"))

import desk_api
import mine_link as L
import mine_mcp
import native_exchange as X
import sync_f5 as F
import sync_store as S
import sync_model as M
import vent_bridge as V


def triangle():
    base = M.example()
    points = {"A": (10,10,840), "B": (50,10,840), "C": (50,40,840)}
    nodes = [dict(id=k,x=x,y=y,z=z) for k,(x,y,z) in points.items()]
    links = [dict(id=i, name="L"+str(i), width=4, height=3, k=.015, **{"from":a,"to":b})
             for i,(a,b) in enumerate([("A","B"),("C","B"),("C","A")],1)]
    links[0]["fixed_flow_m3s"] = 10.
    base["spec"] = dict(name="TEST", surface_elevation_m=900, nodes=nodes, airways=links)
    base["placement"]["up_by_id"] = {}
    base["pin"] = M.digest([base["spec"],base["placement"]])
    return base


def sample(saved=False):
    spec = triangle()["spec"]
    xyz = M.xyz(spec)
    cols = list(dict.fromkeys([*V.ventsim.COLUMNS,*V.EXTRA,"Resistance Type","Pressure Fan","Fan Power","Resistance Total"]))
    lines = ["4.0\tTEST", "HEATPHYSICALS", "Description", "\t900"+"\t0"*26, "END\tHEATPHYSICALS",
             "MAIN\t"+"\t".join(cols)+"\t"]
    for e in spec["airways"]:
        i, a, b = e["id"], e["from"], e["to"]
        if i == 2 and saved:
            a,b = b,a
        length = math.dist(xyz[a],xyz[b])
        loss = .015*length*14/(12**3)
        q = 10 if saved else 0
        r = {k:0 for k in cols}
        r.update({"Unique No":i, "Branch Name":e["name"], "Entry Node":a, "Exit Node":b,
                  "Length":length, "GUID":"00000000-0012-4000-8000-00000000000"+str(i),
                  "Quantity":q, "QuantityFix":e.get("fixed_flow_m3s",0), "Pressure Branch":-loss*q*q,
                  "Width":4, "Height":3, "Area":12, "Perimeter":14, "kFactor":.015, "Resistance":loss,
                  "Resistance Total":loss if saved else 0, "Branch Flags":261 if i==1 else 257,
                  "Show Flag":1, "Secondary Layer":1})
        for j,n in enumerate((a,b),1):
            r.update({key+str(j):val for key,val in zip("XYZ",xyz[n])})
        lines.append("\t"+"\t".join(str(r[k]) for k in cols))
    return ("\n".join(lines+["END\tMAIN","ENDFILE"])+"\n").encode()


class RoundTrip(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()/"work"
        self.w = self.work/S.ROOT/"试验"
        bridge = L.mod("vent_bridge")
        original = bridge.create
        def create(spec,out,solve):
            result = original(spec,out,solve)
            (out/"initial.vsm").write_bytes(sample())
            return result
        for stub in [patch.object(bridge, "template", side_effect=bridge.VError("offline")),
                     patch.object(bridge, "create", side_effect=create),
                     patch.object(L.mod("drift_solid"),"_engine",return_value=(None,"offline"))]:
            stub.start()
            self.addCleanup(stub.stop)
        base = triangle()
        info = S.new_session(self.work,"试验",lambda d:(base,base["spec"],"open","软件测试",{}))
        self.pair = dict(session="试验",revision=info["revision"])
        self.task = F.prepare(self.work,**self.pair)
        self.args = dict(self.pair,run_id=self.task["run_id"],task_sha256=self.task["task_sha256"])
        self.path = Path(self.task["save_as"])
        self.head = S._record(self.w)

    def test_review_receipt_and_atomic_acceptance(self):
        self.assertEqual(self.task["summary"]["start_nonzero"],0)
        self.assertEqual(self.task["summary"]["stored_surface_m"],900.)
        self.assertEqual(F.check(self.work,**self.args)["status"],"awaiting_return")
        receipt = F.recent(self.work,**self.pair)
        self.assertEqual(receipt["tasks"][0]["task_sha256"],self.args["task_sha256"])
        self.assertTrue(Path(self.task["receipt"]).is_file())
        self.path.write_bytes(sample(True))
        before = F.check(self.work,**self.args)
        self.assertTrue(before["file_checks_passed"])
        self.assertEqual(before["reversed_airways"],[2])
        self.assertEqual([x["saved_m3s"] for x in before["flows"]],[10.,-10.,10.])
        self.assertLess(before["max_delta_m3s"],1.e-6)
        self.assertFalse(before["native_solver_verified"] or before["convergence_verified"])
        self.assertEqual(self.head,S._record(self.w))
        args = dict(self.args,review_sha256=before["review_sha256"])
        with self.assertRaises(ValueError):
            F.accept(self.work,**args,observation="reopened")
        after = F.accept(self.work,**args)
        self.assertEqual(after["no"],2)
        self.assertEqual(after["flow_source"],"saved")
        self.assertEqual(after["history"][0]["geometry_sha256"],after["history"][1]["geometry_sha256"])
        row = after["model"]["segments"][1]
        self.assertAlmostEqual(row["independent_m3s"],-10.)
        self.assertAlmostEqual(row["saved_m3s"],-10.)
        proof = after["history"][-1]["air_receipt"]
        self.assertEqual(proof["scope"],"file_only")
        self.assertEqual(proof["return_sha256"],hashlib.sha256(sample(True)).hexdigest())
        self.assertTrue(S.audit(self.work,"试验")["clean"])
        self.assertEqual((self.w/S.WORK/"network.vsm").read_bytes(),sample(True))
        self.assertEqual(Path(self.task["entry"]).read_bytes(),sample())
        with self.assertRaises(ValueError):
            F.accept(self.work,**args)
        new = F.prepare(self.work,session="试验",revision=after["revision"])
        Path(new["save_as"]).write_bytes(sample(True))
        r = F.check(self.work,**{k:new[k] for k in self.args})
        self.assertEqual(r["status"],"already_current")
        self.assertNotIn("review_sha256",r)

    def test_reopen_normalizes_axes_and_seals_both_files(self):
        self.path.write_bytes(sample(True))
        first=F.check(self.work,**self.args)
        self.assertIsNone(first["reopen"])
        other=Path(self.task["reopen_as"])
        self.assertEqual(other.parent,self.path.parent)
        # Second branch stored in original direction with a signed quantity.
        lines=sample(True).decode().splitlines()
        fields=lines[5].split("\t")
        row=lines[7].split("\t")
        for first_key,last_key in [("Entry Node","Exit Node"),("X1","X2"),("Y1","Y2"),("Z1","Z2")]:
            x,y=fields.index(first_key),fields.index(last_key)
            row[x],row[y]=row[y],row[x]
        row[fields.index("Quantity")]="-10"
        row[fields.index("Pressure Branch")]=str(-float(row[fields.index("Pressure Branch")]))
        lines[7]="\t".join(row)
        other.write_bytes(("\n".join(lines)+"\n").encode())
        before=F.check(self.work,**self.args)
        self.assertTrue(before["ok"] and before["reopen"]["ok"])
        self.assertEqual(before["reopen"]["status"],"values_match")
        self.assertFalse(before["native_reopen_verified"] or before["reopen"]["native_reopen_verified"])
        self.assertEqual(before["reopen"]["max_delta_m3s"],0.)
        self.assertEqual(before["reopen"]["reversed_airways"],[])
        self.assertNotEqual(before["review_sha256"],first["review_sha256"])
        self.assertEqual([r["reopened_m3s"] for r in before["flows"]],[10.,-10.,10.])
        self.assertTrue(F.recent(self.work,**self.pair)["tasks"][0]["has_reopen"])
        with self.assertRaises(ValueError):
            F.accept(self.work,**self.args,review_sha256=first["review_sha256"])
        after=F.accept(self.work,**self.args,review_sha256=before["review_sha256"])
        proof=after["history"][-1]["air_receipt"]
        self.assertEqual(proof["reopen"]["sha256"],L.sha(other))
        self.assertEqual(after["no"],2)
        self.assertEqual((self.w/S.WORK/"network.vsm").read_bytes(),sample(True))
        self.assertTrue(S.audit(self.work,"试验")["clean"])

    def test_identical_bytes_and_stale_review(self):
        self.path.write_bytes(sample(True))
        other=Path(self.task["reopen_as"])
        other.write_bytes(sample(True))
        first=F.check(self.work,**self.args)
        self.assertEqual(first["reopen"]["status"],"identical_bytes")
        self.assertTrue(first["reopen"]["same_bytes"])
        self.assertFalse(first["native_reopen_verified"])
        other.write_bytes(sample(True).replace(b"\n",b"\r\n"))
        with self.assertRaises(ValueError):
            F.accept(self.work,**self.args,review_sha256=first["review_sha256"])
        self.assertEqual(S._record(self.w),self.head)

    def test_second_model_or_changed_quantity_cannot_attest_to_first(self):
        self.path.write_bytes(sample(True))
        other=Path(self.task["reopen_as"])
        lines=sample(True).decode().splitlines()
        fields=lines[5].split("\t")
        row=lines[7].split("\t")
        row[fields.index("Quantity")]="10.0002"
        lines[7]="\t".join(row)
        for contents,status in ((sample(),"unchanged_input"),(sample(True).replace(b"0012-4000",b"0035-4000"),"identity_review"),
                                (("\n".join(lines)+"\n").encode(),"quantity_changed")):
            with self.subTest(status=status):
                other.write_bytes(contents)
                q=F.check(self.work,**self.args,observation="reopened")
                self.assertFalse(q["ok"] or q["file_checks_passed"] or q["native_reopen_verified"])
                self.assertEqual(q["status"],"reopen_review")
                self.assertEqual(q["reopen"]["status"],status)
                self.assertNotIn("review_sha256",q)
        self.assertEqual(S._record(self.w),self.head)

    def test_second_save_arriving_during_publish_is_detected(self):
        self.path.write_bytes(sample(True))
        q=F.check(self.work,**self.args)
        original=S._put_revision
        def race(*args,**kw):
            result=original(*args,**kw)
            Path(self.task["reopen_as"]).write_bytes(sample(True))
            return result
        with patch.object(S,"_put_revision",side_effect=race),self.assertRaisesRegex(ValueError,"重开对照件"):
            F.accept(self.work,**self.args,review_sha256=q["review_sha256"])
        self.assertEqual(S._record(self.w),self.head)
        self.assertTrue(S.audit(self.work,"试验")["clean"])

    def test_initial_replay_wrong_ids_and_stop_observations(self):
        for value,status in [(sample(),"unchanged_input"),
                             (sample(True).replace(b"4.0\tTEST",b"4.0\tTEST Independent airflow"),"independent_replay"),
                             (sample(True).replace(b"0012-4000",b"0035-4000"),"identity_review")]:
            self.path.write_bytes(value)
            r = F.check(self.work,**self.args)
            self.assertFalse(r["ok"])
            self.assertEqual(r["status"],status)
            self.assertNotIn("review_sha256",r)
        self.path.write_bytes(sample(True))
        for label in X.STOPS[X.VENT]:
            r = F.check(self.work,**self.args,observation=label)
            self.assertEqual(r["status"],"blocked_"+label)
            self.assertFalse(r["file_checks_passed"])
        self.assertEqual(S._record(self.w),self.head)

    def test_replaced_after_preview_and_corrupt_task_are_rejected(self):
        self.path.write_bytes(sample(True))
        checked = F.check(self.work,**self.args)
        args = dict(self.args,review_sha256=checked["review_sha256"])
        self.path.write_bytes(sample(True).replace(b"\n",b"\r\n"))
        with self.assertRaises(ValueError):
            F.accept(self.work,**args)
        self.path.write_bytes(sample(True))
        with self.assertRaises(ValueError):
            F.check(self.work,**dict(self.args,task_sha256="0"*64))
        Path(self.task["entry"]).write_bytes(sample(True))
        with self.assertRaises(ValueError):
            F.accept(self.work,**args)
        self.assertEqual(S._record(self.w),self.head)
        self.assertTrue(S.audit(self.work,"试验")["clean"])

    def test_incoming_save_while_publishing_keeps_current_version(self):
        self.path.write_bytes(sample(True))
        q = F.check(self.work,**self.args)
        original = S._put_revision
        def racing(*a,**kw):
            result = original(*a,**kw)
            self.path.write_bytes(sample())
            return result
        with patch.object(S,"_put_revision",side_effect=racing), self.assertRaises(ValueError):
            F.accept(self.work,**self.args,review_sha256=q["review_sha256"])
        self.assertEqual(S._record(self.w),self.head)
        self.assertTrue(S.audit(self.work,"试验")["clean"])

    def test_mcp_and_ui_recheck_the_same_review(self):
        self.path.write_bytes(sample(True))
        server = mine_mcp.Server(self.work,self.work.parent/"练习","mining-cad")
        page = server.call("sync_f5_check", dict(self.args,offset=1,limit=1))["structuredContent"]
        self.assertEqual(page["next_offset"],2)
        self.assertEqual(page["flows"][0]["saved_m3s"],-10.)
        desktop = desk_api.Desk(self.work)
        self.addCleanup(desktop.close)
        checked = desktop.request("f5_check",dict(self.args))
        self.assertEqual(page["review_sha256"],checked["review_sha256"])
        with self.assertRaises(ValueError):
            desktop.request("f5_folder",self.args)
        with self.assertRaises(ValueError):
            desktop.request("f5_accept",dict(self.args,review_sha256="1"*64))
        result = server.call("sync_f5_accept",dict(self.args,review_sha256=page["review_sha256"]))
        self.assertFalse(result["isError"])
        self.assertNotIn("model",result["structuredContent"])
        self.assertEqual(result["structuredContent"]["flow_source"],"saved")


if __name__ == "__main__":
    unittest.main()
