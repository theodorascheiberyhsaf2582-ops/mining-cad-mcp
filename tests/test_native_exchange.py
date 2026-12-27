"""File-only regression tests. Synthesized structures below are intentionally not native evidence."""
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/"src/skills").is_dir():
    ROOT = ROOT/"src"
sys.path.insert(0, str(ROOT/"skills/3dmine-control/scripts"))
import mine_link as link
import mine_mcp
import native_exchange as nx
from test_hint_road import _fixture

hint = link.mod("hint_return")
road = link.mod("hint_road")
vent = link.mod("vent_bridge")


def sample_jd(*, swap=False, start=10, last=22, radius=0, end="EP", dx=0):
    """Minimal 2-control parser fixture, no actual curve data. Do not distribute as a JD."""
    lines = ["HINTCAD5.83_PM_SHUJU_JD",f"2 {start}"]
    for label, x, s, code in [("BP", 10, 10, 0), (end, 22+dx, last, 10)]:
        coords = f"{x} 20" if swap else f"20 {x}"
        lines.extend([f"0 {label} {code} {coords}",f"0 0 9999 0 {radius} 0 0 0 0 9999 0 0",
                      f"{s} 0 0 0 0 {s} {s} {s} {s} {s}", "0"])
        for _ in range(3):
            lines.extend(["1 0 0 0 9999 9999 0", " ".join([coords]*4), f"{s} {s} 0 0"])
    return ("\n".join(lines)+"\n").encode("ascii")


class Jobs(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.work = Path(td.name)/'教学'
        self.work.mkdir()
        self.road = mine_mcp.Server(self.work,self.work.parent/'练习','hintcad')
        self.vent = mine_mcp.Server(self.work,self.work.parent/'练习','ventsim')

    def call(self, key, reject=False, **params):
        client = self.road if key.startswith("hint_") else self.vent
        data = client.call(key, params)
        self.assertEqual(data["isError"],reject,str(data)[:480])
        return data["content"][0]["text"] if reject else data["structuredContent"]

    def road_job(self):
        inputs = self.work/"道路表"
        inputs.mkdir()
        src = _fixture(inputs)
        def files(folder):
            report = road.build(src,folder/'hintcad',start_station_m=10)
            return dict(results={"hintcad":dict(status="file_verified",summary=report["summary"])})
        saved=link._publish(self.work,"教学路",files)
        return dict(batch=saved["batch"],expected_sha256=saved["sha256"])

    @staticmethod
    def keys(task):
        return {k:task[k] for k in ("run_id","task_sha256")}

    def test_catalog_and_mode(self):
        self.assertIsNone(self.call('vent_status')['f5_available'])
        self.assertIsNone(self.call('hint_status')['can_import'])
        for key, svc in [('vent_f5', self.vent),('hint_native',self.road)]:
            self.assertFalse(svc.catalog[key+'_prepare']['annotations']['readOnlyHint'])
            self.assertTrue(svc.catalog[key+'_check']['annotations']['readOnlyHint'])
            self.call(key+'_prepare',True,batch="未附摘要")
            self.call(key+'_check',True,run_id='../return',task_sha256='a'*64)
            self.call(key+'_check',True,run_id='20260102-030405-0123456789ab',task_sha256='a'*64,native_verified=True)
        self.assertFalse((self.work/nx.EXCHANGE_RUNS).exists())

    def test_separate_runs_and_immutable_inputs(self):
        baseline=self.road_job()
        self.call('hint_native_prepare',True,**{**baseline,"expected_sha256":"a"*64})
        self.assertFalse((self.work/nx.EXCHANGE_RUNS).exists())
        a,b=[self.call("hint_native_prepare",**baseline) for _ in range(2)]
        self.assertNotEqual(a['folder'],b['folder'])
        self.assertEqual(a["summary"]["control_end_m"],22.)
        self.assertFalse(a['native_verified'] or a['ui_started'])
        self.call("hint_native_check",True,run_id=a['run_id'],task_sha256=b['task_sha256'])
        self.call("vent_f5_check",True,**self.keys(a))
        self.call("hint_native_check",True,**self.keys(a),observation="viewer")
        self.assertEqual("awaiting_return",self.call('hint_native_check',**self.keys(a))["status"])
        Path(a['entry']).write_bytes(b"changed")
        self.call("hint_native_check",True,**self.keys(a))
        self.assertTrue(self.call("hint_verify",**baseline)["ok"])
        with self.assertRaises(ValueError):
            link.folder(Path(a['folder'])/'nested')
        receipt=Path(b['folder'])/nx.EXCHANGE_SEAL
        receipt.write_bytes(receipt.read_bytes()+b" ")
        self.call("hint_native_check",True,**self.keys(b))

    def test_known_fields_do_not_certify_native_import(self):
        baseline=self.road_job()
        task=self.call("hint_native_prepare",**baseline)
        back=Path(task["save_as"])
        back.write_bytes(sample_jd())
        result=self.call("hint_native_check",**self.keys(task),observation="reopened")
        self.assertTrue(result["ok"] and result["file_checks_passed"])
        self.assertFalse(result["native_verified"] or result["production_approval"])
        self.assertTrue(result["details"]["polyline_chainage_checked"])
        other=self.call("hint_compare",returned=back.relative_to(self.work).as_posix(),**baseline)
        self.assertTrue(other["coordinate_match"] and not other["native_verified"])
        for stop in nx.STOPS["hintcad"]:
            blocked=self.call("hint_native_check",**self.keys(task),observation=stop)
            self.assertFalse(blocked["ok"])
            self.assertEqual(blocked["status"],"blocked_"+stop)
        (self.work/link.FOLDER/baseline['batch']/'hintcad/road.sta').write_bytes(b"edited")
        self.call("hint_native_check",True,**self.keys(task))

    def test_control_point_variations(self):
        task=self.call("hint_native_prepare",**self.road_job())
        q=Path(task['save_as'])
        for change in [dict(swap=True),dict(start=11),dict(last=21),dict(radius=30),dict(end="X"),dict(dx=.003)]:
            q.write_bytes(sample_jd(**change))
            result=self.call("hint_native_check",**self.keys(task))
            self.assertFalse(result["ok"],change)
            details=result["details"]
            if 'swap' in change:self.assertTrue(details['coordinate_details'][0]['axes_may_be_swapped'])
            if 'radius' in change:self.assertTrue(details['control_match'] and not details['curve_fields_match'])
            if 'last' in change:self.assertEqual(details['chainage_changes'],1)
        q.write_bytes(sample_jd(dx=.0002))
        self.assertTrue(self.call("hint_native_check",**self.keys(task))["file_checks_passed"])
        for corrupt in [Path(task["entry"]).read_bytes(),sample_jd()[:87],sample_jd().replace(b"20 10",b"NaN 10")]:
            q.write_bytes(corrupt)
            self.call("hint_native_check",True,**self.keys(task))

    def test_symlink_or_hard_link_rejected(self):
        task=self.call("hint_native_prepare",**self.road_job())
        q=Path(task['save_as'])
        src=self.work/"outside.jd"
        src.write_bytes(sample_jd())
        try:q.hardlink_to(src)
        except OSError:self.skipTest("filesystem does not support hardlinks")
        self.call("hint_native_check",True,**self.keys(task))

    def test_original_paired_example_if_installed(self):
        import hint_host
        if not hint_host.matched('hint80'): self.skipTest("local example requires pinned installation")
        p=hint_host.example("2","jd")
        baseline=hint_host.example("2","jdw")
        summary=hint.compare(baseline,p)
        if summary["return_sha256"]!="af6deeedf8413050aaf711da10ab5f10ae75fdb4e3663f856cc3a0d88513e42f" or \
           summary["source_sha256"]!="19812f528a2841c62adfd8ede13b31a486d5b2605bbf15b2a1d394acc6d2e8ee":
            self.skipTest("this installation uses different sample files")
        self.assertEqual(summary["total"],19)
        self.assertTrue(summary["coordinate_match"])
        self.assertFalse(summary["ok"])
        self.assertEqual([x["label"] for x in summary["curve_details"]],['4','5','6'])

    def vent_job(self):
        if not vent.status()["template_match"]:self.skipTest('requires local factory template')
        saved=self.call("vent_demo",batch="教学风网")
        args=dict(batch=saved['batch'],expected_sha256=saved['sha256'])
        job=self.call("vent_f5_prepare",**args)
        return job, Path(saved["folder"])/"ventsim"

    def test_vent_no_local_template(self):
        with mock.patch.dict("os.environ",{"VENTSIM_DESIGN_HOME":str(self.work/"unavailable")}):
            batch=self.call("vent_demo",batch="没有模板")
            self.call("vent_f5_prepare",True,batch=batch["batch"],expected_sha256=batch["sha256"])

    def test_vent_visibility_and_start_state(self):
        job,source=self.vent_job()
        self.assertEqual(job["summary"]["warnings"],[])
        self.assertEqual(job["summary"]["declared_surface_m"],100)
        self.assertEqual(job["summary"]["stored_surface_m"],100)
        self.assertEqual(job["summary"]["fixed"],[{"id":1,"target_m3s":20}])
        self.assertEqual(job["summary"]["start_nonzero"],0)
        info,rows=vent.read(Path(job["entry"]))
        self.assertEqual(info["airways"],7)
        self.assertTrue(all(x["Show Flag"]==x["Secondary Layer"]=="1" and float(x["Quantity"])==0 for x in rows))
        self.assertEqual(link.sha(source/"initial.vsm"),info["sha256"])
        self.assertFalse((Path(job["folder"])/"independent.vsm").exists())
        for obs in nx.STOPS['ventsim']:
            st=self.call("vent_f5_check",**self.keys(job),observation=obs)
            self.assertFalse(st["file_checks_passed"] or st["native_verified"])
            self.assertEqual(st["status"],"blocked_"+obs)

    def test_vent_replay_and_copied_input(self):
        job,source=self.vent_job()
        q=Path(job["save_as"])
        for file,expected in (("initial.vsm","unchanged_input"), ("independent.vsm","independent_replay")):
            q.write_bytes((source/file).read_bytes())
            result=self.call("vent_f5_check",observation="reopened",**self.keys(job))
            self.assertEqual(result["status"],expected)
            self.assertFalse(result["ok"] or result["native_solver_verified"])
        q.write_bytes(gzip.decompress((source/"initial.vsm").read_bytes()))
        self.assertEqual(self.call("vent_f5_check",**self.keys(job))["status"],"zero_flow")
        q.write_bytes(b"invalid")
        self.call("vent_f5_check",True,**self.keys(job))

    def _synthetic_rows(self, job, *, change=None, values=(20,10,10,10,10,20,20)):
        """Simulate the parser in memory. Never issue a synthetic VSM to a user."""
        fake = Path(job["save_as"])
        fake.write_bytes(b'regression fixture: this is not a VSM')
        read = vent.read
        header, rows = read(Path(job["entry"]))
        for row in rows:
            q=values[int(row["Unique No"])-1]
            row["Quantity"]=str(q)
            row["Resistance Total"]=row["Resistance"]
            row["Pressure Branch"]=str(-float(row["Resistance"])*q*abs(q))
        if change:rows[1].update(change)
        header.update(sha256=link.sha(fake))
        def simulated(path):
            return (header,rows) if Path(path)==fake else read(path)
        with mock.patch.object(vent, "read", side_effect=simulated):
            return self.call("vent_f5_check", observation="reopened", **self.keys(job))

    def test_balanced_numbers_never_certify_solver(self):
        job,_=self.vent_job()
        result=self._synthetic_rows(job)
        self.assertTrue(result["ok"] and result["file_checks_passed"])
        self.assertFalse(result["native_verified"] or result["production_approval"])
        self.assertFalse(result["details"]["native_solver_verified"] or result["details"]["convergence_verified"])
        self.assertEqual(result["details"]["changed_flows"],7)

    def test_both_optional_saved_results_share_one_batch_identity(self):
        job,_=self.vent_job()
        other=Path(job["reopen_as"])
        other.write_bytes(Path(job["entry"]).read_bytes())
        bad=self._synthetic_rows(job)
        self.assertEqual(bad["status"],"reopen_review")
        self.assertFalse(bad["ok"] or bad["native_reopen_verified"])
        self.assertEqual(bad["reopen"]["status"],"unchanged_input")
        original=vent.read
        header,rows=original(Path(job["entry"]))
        values=(20,10,10,10,10,20,20)
        for row in rows:
            q=values[int(row["Unique No"])-1]
            row["Quantity"]=str(q)
            row["Resistance Total"]=row["Resistance"]
            row["Pressure Branch"]=str(-float(row["Resistance"])*q*abs(q))
        other.write_bytes(b'regression fixture for a second simulated read')
        header.update(sha256=link.sha(other))
        def read(path):
            return (header,rows) if Path(path)==other else original(path)
        with mock.patch.object(vent,"read",side_effect=read):
            result=self._synthetic_rows(job)
        self.assertTrue(result["ok"])
        self.assertEqual(result["reopen"]["airways"],7)
        self.assertEqual(result["reopen"]["max_delta_m3s"],0)
        self.assertFalse(result["native_reopen_verified"] or result["native_solver_verified"])

    def test_independent_guards_for_identity_pressure_and_friction(self):
        job,_=self.vent_job()
        for change,status in [({"GUID":"33ed9831-5cc7-4c7f-8073-1b4232e70cb0"},"identity_review"),
                              ({"Pressure Branch":"0"},"pressure_review"),({"Pressure Branch":"-600"},"pressure_review"),
                              ({"Resistance":"0"},"resistance_review"),({"Resistance Total":"0"},"resistance_review")]:
            result=self._synthetic_rows(job,change=change)
            self.assertFalse(result["ok"] or result["native_verified"])
            self.assertEqual(result["status"],status)

    def test_loop_and_node_guards(self):
        job,_=self.vent_job()
        for values,balanced in [((20,10,11,10,10,20,20),False),((20,13,13,7,7,20,20),True)]:
            result=self._synthetic_rows(job,values=values)
            self.assertEqual(result["status"],"flow_mismatch")
            self.assertEqual(result["details"]["proof"]["fixed_and_continuity"],balanced)
            self.assertFalse(result["ok"] or result["native_verified"])

    def test_second_teaching_case_and_environment(self):
        self.call("vent_demo",True,batch="错误工况",variant="unknown")
        saved=self.call("vent_demo",batch="四倍南支",variant="south_x4")
        folder=Path(saved["folder"])/"ventsim"
        spec=json.loads((folder/"network.json").read_bytes())
        self.assertEqual(spec["surface_elevation_m"],100)
        self.assertEqual([e["k"] for e in spec["airways"]],[.012,.012,.012,.048,.048,.012,.012])
        summary=json.loads((folder/"summary.json").read_bytes())
        flows={e["id"]:e["flow_m3s"] for e in summary["flows"]}
        self.assertAlmostEqual(flows[2],40/3)
        self.assertAlmostEqual(flows[5],20/3)
        self.assertFalse(summary["native_solver_verified"])
        for bad in [None,False,"100",float("inf"),float("nan"),1e11]:
            with self.assertRaises(ValueError):
                vent.validate(dict(spec,surface_elevation_m=bad))
        if not summary["initial_verified"]:return
        initial=folder/"initial.vsm"
        self.assertAlmostEqual(vent.f5_input(spec,initial)["stored_surface_m"],100)
        with self.assertRaises(ValueError):vent.f5_input(dict(spec,surface_elevation_m=99.9),initial)
        del spec["surface_elevation_m"]
        self.assertTrue(vent.f5_input(spec,initial)["warnings"])
        self.assertNotIn("surface_elevation_m",spec)
