"""Route and slope operations on synthetic networks, including the public tool contract."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import desk_api
import mine_link as L
import mine_mcp
import sync_alignment as R
import sync_model as M
import sync_scenarios as C
import sync_store as S


def snapshot(root):
    return {p.relative_to(root): (sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


def sample():
    base = M.example()
    pts = M.xyz(base["spec"])
    rows = [dict(airway_id=q["id"], start_node=q["from"], end_node=q["to"],
                 start_m=pts[q["from"]], end_m=pts[q["to"]], width_m=q["width"], height_m=q["height"])
            for q in base["spec"]["airways"]]
    return base, dict(segments=rows, spec=base["spec"])


class RouteMath(unittest.TestCase):
    def setUp(self):
        self.base, self.doc = sample()

    def line(self, *nodes):
        return R.Alignment(self.base, self.doc, list(nodes))

    def test_forward_and_reverse_grade_and_azimuth(self):
        a = self.line("B", "C", "D").profile()
        b = self.line("D", "C", "B").profile()
        self.assertEqual(a["nodes"][1]["station_m"], 30)
        self.assertEqual(a["legs"][0]["azimuth_deg"], 90)
        self.assertEqual(b["legs"][1]["azimuth_deg"], 270)
        self.assertFalse(b["legs"][0]["forward"])
        self.assertAlmostEqual(a["length_m"], b["length_m"])
        self.assertAlmostEqual(a["overall_grade_pct"], -b["overall_grade_pct"])
        self.assertAlmostEqual(a["legs"][1]["grade_pct"], 600/math.hypot(26,24))
        self.assertNotEqual(a["horizontal_m"], a["length_m"])

    def test_vertical_leg_and_single_point_are_not_zero_grade(self):
        for names in [("C",), ("A","B"), ("A","B","C")]:
            a = self.line(*names)
            self.assertIsNone(a.profile()["overall_grade_pct"])
            with self.assertRaises(ValueError):
                a.amend("grade", {"grade_pct": 0})
        self.assertEqual(self.line("A","B").profile()["vertical"], [1])
        self.assertIsNone(self.line("A","B").profile()["legs"][0]["azimuth_deg"])
        self.assertEqual(self.line("A","B").profile()["length_m"],27)

    def test_curve_grade_is_cumulative_horizontal_station(self):
        a = self.line("B", "C", "D", "J")
        a.amend("grade", {"grade_pct": -2.5})
        edits, impact = a.edits()
        self.assertEqual(len(edits), 3)
        self.assertEqual(impact["moved"], ["C","D","J"])
        self.assertEqual(impact["affected"], [2,3,4,5,11])
        self.assertEqual(a.points["B"], [-48,0,105])
        for leg in a.profile()["legs"]:
            self.assertAlmostEqual(leg["grade_pct"], -2.5)

    def test_hold_both_ends_leaves_xy_and_reverses_exactly(self):
        seq = ["B","C","D","J"]
        a, b = self.line(*seq), self.line(*seq[::-1])
        for route in (a,b):
            route.amend("interpolate", {})
            edits, impact = route.edits()
            self.assertEqual(impact["moved"], ["C","D"])
            for n in seq:
                self.assertEqual(route.points[n][:2], route.original[n][:2])
            grades = [x["grade_pct"] for x in route.profile()["legs"]]
            for slope in grades:
                self.assertAlmostEqual(slope, grades[0])
        for n in seq:
            self.assertAlmostEqual(a.points[n][2], b.points[n][2])

    def test_multiple_nodes_and_new_profile_merge_with_previous_draft(self):
        a = self.line("D","J")
        a.amend("shift", {"delta_m": [1, -2, 0]})
        before, _ = a.edits()
        b = R.Alignment(self.base, self.doc, ["J","D"], before)
        b.amend("section", {"width_m": 4.5, "height_m":3})
        edits, impact = b.edits()
        self.assertEqual(len(edits),3)
        self.assertEqual(impact, dict(moved=["D","J"],resized=[11],affected=[3,4,11],external=[]))
        self.assertEqual(M.manual(self.doc, edits),
                         {"node:D":[9,22,111],"node:J":[35,22,111],"edge:11:width":4.5})
        b.amend("shift", {"delta_m": [-1,2,0]})
        self.assertEqual(b.edits()[0],[dict(airway_id=11,field="width_m",value=4.5)])

    def test_read_only_report_and_external_branches(self):
        self.base.update(kind="report")
        a = self.line("B","C")
        self.assertFalse(a.profile()["editable"])
        with self.assertRaises(ValueError):
            a.amend("shift", {"delta_m":[0,0,1]})
        self.base.update(kind="network",report_air=dict(variant="air",external_ids=[11]))
        self.doc["report_air"] = self.base["report_air"]
        self.doc["segments"][10]["role"] = "external"
        for nodes in [("D","J"),("J",)]:
            a = self.line(*nodes)
            self.assertFalse(a.profile()["editable"])
            with self.assertRaises(ValueError):
                a.amend("section", {"width_m":4})
        a = self.line("D")
        a.amend("shift", {"delta_m":[1,0,0]})
        self.assertEqual(a.edits()[1]["external"], [11])

    def test_reject_ambiguous_or_disconnected_orders(self):
        for vals in [(),("A","C"),("Z",),("D","C","D"),(1,),(["foo"],)]:
            with self.subTest(nodes=vals), self.assertRaises(ValueError):
                self.line(*vals)
        self.doc["segments"].append(dict(self.doc["segments"][1],airway_id=99))
        with self.assertRaises(ValueError):
            self.line("B","C")

    def test_strict_mixed_bad_values_and_prior(self):
        for mode,args in [("grade",{}), ("grade", {"grade_pct":True}), ("interpolate",{}),
                         ("shift",{"delta_m":[0,1]}), ("shift",{"delta_m":[1,None,0]}),
                         ("grade", {"grade_pct":3,"width_m":4}), ("shift",{"delta_m":[1,0,math.inf]}),
                         ("section",{}), ("section",{"height_m":0}), ("section",{"width_m":-1}),
                         ("section",{"width_m":float("nan")}), ("rotate",{})]:
            with self.subTest(mode=mode,args=args), self.assertRaises(ValueError):
                self.line("B","C").amend(mode,args)
        with self.assertRaises(ValueError):
            R.Alignment(self.base,self.doc,["C"],[dict(airway_id=1,field="k_kg_m3",value=.012)])
        with self.assertRaises(ValueError):
            R.Alignment(self.base,self.doc,["C"],[dict(airway_id=2,field="end_m",value=[2,3,4]),
                                                  dict(airway_id=3,field="start_m",value=[2,3,5])])


class PublishedRoute(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name).resolve()
        self.work = folder / "项目"
        self.work.mkdir()
        vent = L.mod("vent_bridge")
        for stub in (patch.object(vent,"template",side_effect=vent.VError("offline")),
                     patch.object(L.mod("drift_solid"),"_engine",return_value=(None,"offline"))):
            stub.start()
            self.addCleanup(stub.stop)
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)
        self.start = self.desk.request("new",dict(session="基准",demo=True))
        self.ref = dict(session="基准",revision=self.start["revision"])
        self.mcp = mine_mcp.Server(self.work,folder/"练习","mining-cad")
        self.addCleanup(lambda: self.mcp.desk and self.mcp.desk.close())

    def call(self,name,**args):
        result = self.mcp.call(name,args)
        self.assertFalse(result["isError"],result["content"][0]["text"][:220])
        return result["structuredContent"]

    def test_read_preview_fork_and_original_preserved(self):
        before = snapshot(self.work)
        node = self.call("sync_route",**self.ref,nodes=["D"])["route"]["nodes"][0]
        self.assertEqual([x["airway_id"] for x in node["neighbors"]],[3,4,11])
        draft = self.call("sync_route_preview",**self.ref,nodes=["D"],mode="shift",delta_m=[.75,0,0])
        self.assertTrue(draft["checked"])
        self.assertFalse(draft["native_solver_verified"])
        plan = self.call("sync_preview",**self.ref,changes=draft["edits"])
        self.assertEqual(plan["preview_sha256"], draft["preview_sha256"])
        self.assertEqual(plan["summary"], draft["summary"])
        self.assertEqual(snapshot(self.work), before)
        new = self.call("sync_fork",**self.ref,new_session="平移",changes=draft["edits"],
                        preview_sha256=draft["preview_sha256"])
        updated = self.call("sync_route",session=new["session"],revision=new["revision"],nodes=["D"])
        self.assertEqual(updated["route"]["nodes"][0]["enz_m"],[8.75,24,111])
        self.assertEqual(self.call("sync_route",**self.ref,nodes=["D"])["route"]["nodes"][0],node)
        self.assertTrue(all(snapshot(self.work).get(k) == v for k,v in before.items()))

    def test_step_preview_commit_then_history_and_stale(self):
        cmd = dict(**self.ref,nodes=["C","D","J"],mode="grade",grade_pct=1.25)
        local = self.desk.request("route_step",cmd)
        self.assertFalse(local["checked"])
        plan = self.call("sync_route_preview",**cmd)
        self.assertEqual(local["edits"],plan["edits"])
        with self.assertRaises(ValueError):
            self.desk.request("apply",dict(**self.ref,mode="edit",changes=local["edits"],preview_sha256="0"*64))
        new = self.call("sync_batch",**self.ref,changes=local["edits"],preview_sha256=plan["preview_sha256"])
        newref = dict(session=new["session"],revision=new["revision"],nodes=cmd["nodes"])
        self.assertEqual(self.call("sync_route",**newref,revision_no=1)["route"], plan["before"])
        now = self.call("sync_route",**newref)
        self.assertEqual(now["route"], plan["after"])
        self.assertAlmostEqual(now["route"]["overall_grade_pct"],1.25)
        self.assertTrue(self.mcp.call("sync_route_preview",cmd)["isError"])

    def test_intervening_save_blocks_all_route_actions(self):
        path = Path(self.start["working"])/self.start["inputs"]["strings"]
        path.write_bytes(b"pending native save")
        before = snapshot(self.work)
        cmd = dict(**self.ref,nodes=["D"],mode="shift",delta_m=[.75,0,0])
        with self.assertRaisesRegex(ValueError, "保存"):
            self.desk.request("route_step",cmd)
        self.assertTrue(self.mcp.call("sync_route_preview",cmd)["isError"])
        self.assertTrue(self.mcp.call("sync_route",dict(**self.ref,nodes=["D"]))["isError"])
        self.assertEqual(snapshot(self.work),before)

    def test_open_graph_from_tool_result_is_read_only_and_numeric_stable(self):
        old = snapshot(self.work)
        key = self.call("sync_route",**self.ref,nodes=["C","D"])["open_args"]
        opened = self.call("open_mining_desk",**key)
        self.assertTrue(opened["read_only"])
        self.assertEqual(self.desk.request("route_open",key)["edits"],[])
        plan = self.call("sync_route_preview",**self.ref,nodes=["D"],mode="shift",delta_m=[1.,0.,-0.])
        values = plan["edits"][0]["value"]
        self.assertEqual(values,[9,24,111])
        self.assertTrue(all(type(x) is int for x in values))
        args = deepcopy(plan["open_args"])
        args["alignment"]["delta_m"] = [1,0,0]
        result = self.call("open_mining_desk",**args)
        self.assertEqual(result["alignment"],args["alignment"])
        transient = self.desk.request("route_open",args)
        self.assertEqual(transient["edits"],plan["edits"])
        self.assertEqual(snapshot(self.work),old)

    def test_altered_handoff_is_rejected_before_open_and_after(self):
        cmd = dict(**self.ref,nodes=["C","D","J"],mode="grade",grade_pct=1.5)
        plan = self.call("sync_route_preview",**cmd)
        old = snapshot(self.work)
        for patch_data in [dict(grade_pct=3),dict(revision="a"*64),dict(preview_sha256="a"*64),
                           dict(delta_m=[1,2,3]),dict(mode="unknown"),dict(nodes=["X"])]:
            args = deepcopy(plan["open_args"])
            args["alignment"].update(patch_data)
            with self.subTest(change=patch_data):
                self.assertTrue(self.mcp.call("open_mining_desk",args)["isError"])
                with self.assertRaises(ValueError):
                    self.desk.request("route_open",args)
        mixed = dict(plan["open_args"],airway_id=3)
        self.assertTrue(self.mcp.call("open_mining_desk",mixed)["isError"])
        self.assertEqual(snapshot(self.work),old)
        new = self.call("sync_batch",**self.ref,changes=plan["edits"],preview_sha256=plan["preview_sha256"])
        self.assertTrue(self.mcp.call("open_mining_desk",plan["open_args"])["isError"])
        historic = self.call("sync_route",session="基准",revision=new["revision"],revision_no=1,nodes=["C","D"])
        self.assertNotIn("open_args",historic)

    def test_catalogue_draft_and_extra_edit(self):
        before = snapshot(self.work)
        q = self.call("sync_route_lesson")
        self.assertEqual([x["code"] for x in q["items"]],["G%02d"%n for n in range(1,9)])
        mark = dict(self.ref,code="G01")
        shown = self.call("sync_route_lesson",**mark)
        self.assertFalse(shown["grading"]["passed"])
        t = self.call("sync_route_preview",**self.ref,nodes=["D"],mode="shift",delta_m=[.75,0,0])
        correct = self.call("sync_route_lesson",**mark,changes=t["edits"])
        self.assertEqual(correct["preview_sha256"],t["preview_sha256"])
        self.assertTrue(correct["grading"]["passed"])
        wrong = self.call("sync_route_lesson",**mark,changes=t["edits"]+[dict(airway_id=6,field="k_kg_m3",value=.05)])
        self.assertFalse(wrong["grading"]["passed"])
        self.assertEqual(wrong["grading"]["extra"][0]["field"],"edge:6:k")
        self.assertEqual(snapshot(self.work),before)

    def test_aligned_lesson_can_be_scored_after_fork(self):
        draft = self.call("sync_route_preview",**self.ref,nodes=["C","D","J"],mode="interpolate")
        lesson = self.call("sync_route_lesson",code="G04",**self.ref,changes=draft["edits"])
        saved = self.call("sync_fork",**self.ref,new_session="已存练习",changes=draft["edits"],
                          preview_sha256=lesson["preview_sha256"])
        score = self.desk.request("route_lesson",dict(code="G04",session=saved["session"],revision=saved["revision"]))
        self.assertTrue(score["grading"]["passed"])
        self.assertEqual(score["stage"],"saved")
        self.assertEqual(score["quantities"]["segments"],12)
        self.assertEqual(len(score["quantity_sha256"]),64)

    def test_lesson_rejects_wrong_source_and_stale_head(self):
        before = snapshot(self.work)
        for args in [self.ref,dict(code="G99"),dict(self.ref,code="G08"),dict(self.ref,code="G07"),
                     dict(self.ref,code="G01",revision="0"*64),dict(code="G01",session="基准"),
                     dict(code="G01",revision=self.ref["revision"]),dict(self.ref,code="G02",extra=8)]:
            with self.subTest(args=args):
                self.assertTrue(self.mcp.call("sync_route_lesson",args)["isError"])
        self.assertEqual(before,snapshot(self.work))

    def test_error_path_no_write_on_collapse_or_bad_contract(self):
        before = snapshot(self.work)
        for args in [dict(nodes=["J"],mode="shift",delta_m=[-26,0,0]),
                     dict(nodes=["J"],mode="shift",delta_m=[0,0,0]),
                     dict(nodes=["J"],mode="shift",delta_m=[1,0,0],prior=[]),
                     dict(nodes=["D","J"],mode="interpolate"),
                     dict(nodes=["J","J"],mode="grade",grade_pct=1),
                     dict(nodes=["A","B"],mode="grade",grade_pct=1),
                     dict(nodes=["D","J"],mode="section",width_m=True),
                     dict(nodes=["D","J"],mode="grade",grade_pct=1,revision_no=1)]:
            with self.subTest(args=args):
                self.assertTrue(self.mcp.call("sync_route_preview",dict(**self.ref,**args))["isError"])
        self.assertEqual(before,snapshot(self.work))


if __name__ == "__main__":
    unittest.main()
