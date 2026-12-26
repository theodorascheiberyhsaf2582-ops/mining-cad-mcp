"""Synthetic local report, continuation, same-scene evidence and change guards."""
from __future__ import annotations
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for name in ("3dmine-control","ventsim-control","solidcraft-control","mining-cad"):
    sys.path.insert(0, str(ROOT/"skills"/name/"scripts"))

import desk_api
import desk_linxi
import desk_studies as ui
import mine_mcp
import mine_link as L
import report_chain as chain
import scene_evidence
import section_inputs as sec
import sync_store as S


class Guards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root/"workspace"
        self.work.mkdir()
        self.s = mine_mcp.Server(self.work,self.root/"lessons","mining-cad")
        self.addCleanup(lambda: self.s.desk and self.s.desk.close())
        (self.work/"input.txt").write_text("原件说明不应随预检返回。", "utf8")
        self.opts = dict(project="A01",report="input.txt",basic=True)

    def test_catalog_and_no_implicit_writes(self):
        self.assertTrue(self.s.catalog[chain.PREVIEW]["annotations"]["readOnlyHint"])
        self.assertFalse(self.s.catalog[chain.BUILD]["annotations"]["readOnlyHint"])
        r = self.s.call(chain.PREVIEW,self.opts)
        self.assertFalse(r["isError"])
        self.assertNotIn("原件说明", r["content"][0]["text"])
        self.assertNotIn(str(self.work), str(r))
        self.assertEqual(len(r["structuredContent"]["input_sha256"]),64)
        self.assertFalse(ui.recent(self.work)["rows"])
        self.assertEqual([q.name for q in self.work.iterdir()],["input.txt"])

    def test_preflight_pins_name_options_and_content(self):
        pin = chain.preview(self.work,**self.opts)["input_sha256"]
        for extra in (dict(project="A02"),dict(combined=True),dict(batch="A02"),dict(basic=False),
                      dict(grade="AS"),dict(session="A02")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                chain.build(self.work,dict(self.opts,**extra,input_sha256=pin))
        (self.work/"input.txt").write_text("已修订。","utf8")
        self.assertTrue(self.s.call(chain.BUILD,dict(self.opts,input_sha256=pin))["isError"])
        self.assertFalse((self.work/"A01").exists())

    def test_preflight_rejects_untargeted_and_unsafe_inputs(self):
        for extra in (dict(vent_settings="a.json"), dict(previous="P"), dict(existing=True),
                      dict(grade="x123"), dict(project="工作台资料"), dict(drifts="d.json",road="r.json"),
                      dict(report="../a.txt"), dict(report="~$doc.docx"),dict(report="密钥.txt"),
                      dict(expected_sha256="f"*64), dict(open_in_3dmine=True),
                      dict(batch="../bad"), dict(geo=["input.txt"]),dict(geo="input.txt")):
            with self.subTest(extra=extra):
                self.assertTrue(self.s.call(chain.PREVIEW,dict(self.opts,**extra))["isError"])
        self.assertTrue(self.s.call(chain.BUILD,self.opts)["isError"])
        self.assertTrue(self.s.call("open_mining_desk",{"project":"../outside"})["isError"])
        self.assertTrue(self.s.call("open_mining_desk",{"project":"P","session":"S"})["isError"])

    def test_only_explicit_file_selection_can_import(self):
        original = self.root/"source.txt"
        original.write_text("local data",encoding="utf8")
        files = ui._copy_selected(self.work,"report",[original])
        self.assertEqual(1,len(files))
        self.assertEqual((self.work/files[0]).read_bytes(),original.read_bytes())
        self.assertEqual(ui._copy_selected(self.work,"report",[self.work/files[0]]),files)
        with self.assertRaises(ValueError):
            ui._copy_selected(self.work,"drifts",[original])
        with self.assertRaises(ValueError):
            ui._copy_selected(self.work,"report",[original,original])
        desk = ui.Studies(self.work,False)
        for task in ("choose","reveal","run","shell","open","start_other"):
            with self.assertRaises(ValueError):
                desk.request(task,dict(file=str(original)))

    def test_scene_payload_bounds_and_desktop_size(self):
        desk = ui.Studies(self.work,False)
        self.assertIsNone(desk.request("recent",{})["current"])
        for args in (dict(key="f"*64,offset=0,size=1024),dict(key=None,offset=-1,size=0)):
            with self.assertRaises(ValueError):
                desk.piece(**args)
        page = desk_api.html(desktop=True)
        self.assertLess(len(page.encode("utf-16-le")),2*1024**2)
        self.assertNotIn("{{desk_",page)
        self.assertNotIn("{{report_scene",page)
        self.assertIn('id="repLaunch"',page)
        self.assertIn("reportScale",page)
        self.assertNotIn("connect-src 'self'",page)

    def test_run_ticket_blocks_double_launch_and_workspace_change(self):
        host = desk_api.Desk(self.work,desktop=True)
        self.addCleanup(host.close)
        started, release = threading.Event(), threading.Event()
        def hold(*_,**opts):
            opts["progress"]("测试")
            started.set()
            release.wait(6)
            return {"ok":True}
        args = dict(self.opts,input_sha256="a"*64)
        with patch.object(chain,"build",side_effect=hold):
            job = host.request("study",dict(task="start",args=args))
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(host.studies.poll(job["ticket"])["step"],"测试")
                self.assertEqual(host.studies.request("recent",{})["current"],
                                 dict(project=self.opts["project"],ticket=job["ticket"],done=False))
                with self.assertRaises(ValueError):
                    host.studies.launch(args)
                with self.assertRaises(ValueError):
                    host.studies.poll("invalid")
                with self.assertRaises(ValueError):
                    host.switch(self.root/"other")
            finally:
                release.set()

    def test_duplicate_boxes_never_choose_by_row_number(self):
        row = dict(x=33.2,y=6.0,z=7.3,dx=2.,dy=5.,dz=4.,id="A",grade_pct=1.5,density=2.9,material="ore")
        vertices = list(scene_evidence._box(row))
        unique = scene_evidence._block_index(dict(blocks=[row]))
        self.assertEqual(scene_evidence._block(vertices,unique,{})["id"],"A")
        dup = scene_evidence._block_index(dict(blocks=[row,dict(row,id="B")]))
        self.assertIsNone(scene_evidence._block(vertices,dup,{}))
        vertices[1] = (1,2,3)
        self.assertIsNone(scene_evidence._block(vertices,unique,{}))


class Linxi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)/"w"
        cls.example = desk_linxi.create(cls.work)
        cls.old = cls.run_study(project="A",report=cls.example["report"],basic=True,batch="A")
        cls.more = dict(project="B",previous="A",basis=[cls.example["basis"]],
                        drifts=cls.example["drifts"],systems=cls.example["systems"],
                        expected_sha256=cls.old["report"]["baseline_sha256"])
        cls.full = cls.run_study(**cls.more)
        cls.centerlines = cls.run_study(project="C0",report=cls.example["combined"],combined=True,basic=True)
        cls.path = cls.work/"B"

    def entries(self, name="C0", air=True):
        info=sec.process(self.work,dict(project=name))
        items=[]
        for row in info["routes"]:
            code=row["id"]
            r=dict(id=code)
            if not info["existing_drifts"]:
                r.update(shape="rectangle",width=4.,height=3.,anchor=[0,1.5],
                         up=[0,1,0] if code=="ACCESS" else [0,0,1],source="虚拟定位 A1")
            if air:
                r["k_kg_m3"]=.012
            items.append(r)
        args=dict(project=name,expected_sha256=info["expected_sha256"],routes=items)
        if air:
            args.update(vent_source="虚拟条件表 A3。仅供练习。")
        return args

    def test_build_new_attachments_after_read_only_review(self):
        args=self.entries()
        count=len(list((self.work/"工作台资料").iterdir()))
        preview=sec.process(self.work,args,illustrations=True)
        self.assertEqual(len(list((self.work/"工作台资料").iterdir())),count)
        self.assertEqual(preview["status"],"ready_initial")
        self.assertEqual(preview["metrics"]["total_length_m"],150)
        self.assertEqual(preview["metrics"]["cycles"],0)
        self.assertEqual(preview["overlaps"],7)
        self.assertFalse(preview["native_solver_verified"])
        self.assertEqual(len(preview["drawings"][0]["points"]),4)
        checked=dict(args,preview_sha256=preview["preview_sha256"])
        result=sec.process(self.work,checked,save=True)
        for key,path in result["attachments"].items():
            self.assertEqual(L.sha(self.work/path),preview["sha256"][key])
        self.assertEqual(L.data(self.work/result["attachments"]["drifts"])["design_sha256"],
                         self.example["design_sha256"])
        with self.assertRaises(ValueError):
            sec.process(self.work,dict(checked,vent_source="不同依据"),save=True)
        pre=chain.preview(self.work,**result["next"],project="C1",batch="C1",session="C1")
        self.assertEqual(pre["requested"],"session")
        self.assertEqual(pre["previous"],"C0")

    def test_sealed_geometry_only_accepts_friction(self):
        args=self.entries("B")
        preview=sec.process(self.work,args)
        self.assertEqual(set(preview["sha256"]),{"vent_settings"})
        result=sec.process(self.work,dict(args,preview_sha256=preview["preview_sha256"]),save=True)
        self.assertTrue(result["next"]["existing"])
        self.assertNotIn("drifts",result["next"])
        args["routes"][1]["height"]=6
        with self.assertRaises(ValueError):
            sec.process(self.work,args)

    def test_arched_profile_without_k_has_no_air_result(self):
        args=self.entries(air=False)
        row=args["routes"][1]
        row.pop("height")
        row.update(shape="three_center",spring_height=2.,rise=1.,side_radius=.4,segments_per_arc=6)
        r=sec.process(self.work,args)
        self.assertEqual(r["status"],"needs_conditions")
        self.assertEqual(set(r["sha256"]),{"drifts"})
        arch=next(t for t in r["profiles"] if t["shape"]=="three_center")
        self.assertGreater(arch["area_m2"],arch["mesh_area_m2"])
        self.assertEqual(arch["height_m"],3)
        self.assertTrue(r["missing"])

    def test_missing_or_parallel_directions_and_partial_k_fail(self):
        for changes in (dict(up=[0,0,1]),dict(anchor=[0,8]),dict(source=""),dict(k_kg_m3=-1),
                        dict(k_kg_m3=True),dict(unknown=9),dict(id="D2")):
            args=self.entries()
            args["routes"][0].update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                sec.process(self.work,args)
        args=self.entries()
        del args["routes"][0]["k_kg_m3"]
        with self.assertRaises(ValueError):
            sec.process(self.work,args)
        with self.assertRaises(ValueError):
            sec.process(self.work,dict(project="A"))

    @classmethod
    def run_study(cls, **args):
        preview = chain.preview(cls.work,**args)
        return chain.build(cls.work,dict(args,input_sha256=preview["input_sha256"]))

    def test_missing_basis_then_continue(self):
        self.assertEqual(self.old["report"]["stage"],"needs_inputs")
        self.assertFalse(self.old["complete"])
        self.assertFalse((self.work/L.FOLDER/"A").exists())
        self.assertGreater(self.old["report"]["urgent"],0)
        self.assertTrue(self.full["complete"])
        self.assertTrue(self.full["report"]["teaching"])
        self.assertEqual(self.full["report"]["stage"],"native_ready")
        self.assertEqual(self.full["report"]["balance"],"balanced")
        self.assertFalse(self.full["native_solver_verified"])
        self.assertEqual(self.full["report"]["native"]["block_count"],24)
        self.assertEqual(self.full["report"]["metrics"]["入选原矿"],[226800.0,"t"])
        self.assertEqual(L.sha(self.path/"成果/03_方案/design.json"),self.example["design_sha256"])
        self.assertEqual(L.sha(self.work/"A"/"移交基线.json"),self.old["report"]["baseline_sha256"])
        self.assertTrue((self.path/L.DRIFT).is_file())

    def test_prior_and_friction_versions_are_required(self):
        for change in (dict(previous="B",project="C",expected_sha256=self.full["report"]["baseline_sha256"]),
                       dict(project="C",expected_sha256="0"*64),dict(project="C",combined=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                chain.preview(self.work,**dict(self.more,**change))
        vent = self.work/"fresh.json"
        L.save(vent, dict(source="虚构核对", k_kg_m3=.013))
        opts = dict(existing=True,project="B",batch="new",session="new",vent_settings=vent.name)
        p = chain.preview(self.work,**opts)
        self.assertEqual(p["plan"]["total_segments"],8)
        vent.write_bytes((self.work/self.example["vent_settings"]).read_bytes())
        with self.assertRaises(ValueError):
            chain.build(self.work,dict(opts,input_sha256=p["input_sha256"]))
        self.assertFalse((self.work/L.FOLDER/"new").exists())
        self.assertFalse((self.work/S.ROOT/"new").exists())

    def test_receipt_and_manual_review_are_read_only(self):
        first = ui.report(self.work,key=self.full["record"])
        direct = ui.report(self.work,project="B",offset=12)
        self.assertEqual(first["report"]["baseline_sha256"],direct["report"]["baseline_sha256"])
        self.assertEqual(first["plan"]["total_segments"],8)
        self.assertFalse(first["native_solver_verified"])
        self.assertTrue(any(q["project"]=="B" for q in ui.recent(self.work)["rows"]))
        for wrong in (dict(key="../A"),dict(project="B",baseline_sha256="0"*64),
                      dict(project="A",key=self.full["record"]),dict(project="B",offset=True)):
            with self.assertRaises(ValueError):
                ui.report(self.work,**wrong)

    def test_scene_digest_and_report_coordinates(self):
        app = ui.Studies(self.work,False)
        args = dict(project="B",scene="overlay",baseline_sha256=self.full["report"]["baseline_sha256"],
                    native_sha256=self.full["report"]["native"]["native_sha256"])
        rec = app.open_scene(**args)
        chunks = [base64.b64decode(app.piece(key=rec["key"],offset=i,size=512)["base64"])
                  for i in range(0,rec["bytes"],512)]
        raw = b"".join(chunks)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),rec["key"])
        view = json.loads(gzip.decompress(raw))
        self.assertEqual(view["evidence"]["located"],24)
        self.assertEqual(view["totals"]["meshes"],32)
        blocks = {x["id"]:x for r in view["layers"] for x in r.get("properties",[])}
        self.assertEqual(blocks["K111"]["grade_pct"],40.)
        self.assertEqual(blocks["K111"]["in_situ_t"],10800.)
        self.assertEqual(blocks["K111"]["grade_pct_source"]["location"],"T004R002C010")
        self.assertEqual(blocks["K111"]["grade_pct_source"]["file"],"林溪地质报告.docx")
        solids = [r["object"] for r in view["layers"] if "UG_SOL" in r["layer"]]
        self.assertEqual(len(solids),5)
        self.assertEqual(sum(s["length_m"] for s in solids),150.)
        self.assertTrue(all(s["conditions"]=="井巷断面.json" for s in solids))
        with self.assertRaises(ValueError):
            app.piece(key=rec["key"],offset=0,size=1024*1024)
        with self.assertRaises(ValueError):
            app.open_scene(**dict(args,native_sha256="0"*64))

    def test_already_existing_batches_and_guarded_partial_outputs(self):
        opts=dict(project="B",existing=True,batch="denied")
        settings=chain.preview(self.work,**opts)
        with patch("mining_suite.build",side_effect=RuntimeError("PRIVATE")):
            partial=chain.build(self.work,dict(opts,input_sha256=settings["input_sha256"]))
        self.assertFalse(partial["complete"])
        self.assertFalse(partial["ok"])
        self.assertEqual(partial["reached"],"project")
        self.assertNotIn("PRIVATE",str(partial))
        self.assertTrue((self.path/"移交基线.json").is_file())
        S.directory(self.work,L.FOLDER,ensure=True)
        marker=self.work/L.FOLDER/opts["batch"]
        marker.mkdir()
        with self.assertRaises(ValueError):
            chain.preview(self.work,**opts)
        self.assertTrue(marker.is_dir())


if __name__ == "__main__":
    unittest.main()
