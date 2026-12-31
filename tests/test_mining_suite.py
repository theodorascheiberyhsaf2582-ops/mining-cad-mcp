"""Prove one endpoint and the compatible three-way split expose the same guarded operations."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
base=Path(__file__).resolve().parents[1]
if (base/"src/skills").exists():base=base/"src"
sys.path.insert(0,str(base/"skills/3dmine-control/scripts"))
import mine_link as link
import mine_mcp
import mcp_setup
suite=link.mod("mining_suite")


class Integrated(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.work=self.root/'work'
        self.practice=self.root/'lessons'
        self.d=dict(stage="native_ready",project="教学",teaching=True,baseline_sha256="a"*64,
                    native_sha256="b"*64,targets=["cad","gis"],scenes=["overview","design"],segments=[])

    def test_combined_identical(self):
        full=mine_mcp.Server(self.work,self.practice,"mining-cad")
        independent={}
        for name in mcp_setup.CATALOG:
            other=mine_mcp.Server(self.work,self.practice,name)
            self.assertTrue(independent.keys().isdisjoint(other.catalog))
            independent.update(other.catalog)
        self.assertEqual(full.catalog,independent)
        self.assertEqual(set(full.catalog),mcp_setup.PROFILES["mining-cad"])
        self.assertEqual(full.handlers.keys(),full.catalog.keys())
        self.assertEqual(len(full.catalog),99)
        for n,expected in {"suite_plan":True,"suite_build":False,"vent_inspect":True,
                           "cad_standards":True,"cad_style_assess":True,"cad_style_preview":True,"cad_style_save_as":False,
                           "hint_native_prepare":False,"link_solid_check":True,"link_solid_build":False,
                           "sync_live_guide":True,"sync_live_selection":False,"sync_live_joint":False,"sync_live_files":False,
                           "sync_live_state":True,"sync_live_controls":False,"sync_live_edit":False,"sync_live_undo":False,
                           "sync_live_solidcraft":False,"sync_live_publish":False}.items():
            self.assertIs(full.catalog[n]["annotations"]["readOnlyHint"],expected)

    def test_combined_isolation(self):
        server=mine_mcp.Server(self.work,self.practice,"mining-cad")
        self.assertFalse(server.call("practice_search",{"query":"P12"})["isError"])
        for name,args in [("suite_plan",{"project":"../outside"}),("suite_build",{"project":"x"}),
                ("hint_inspect",{"file":"../outside.jd"}),("vent_inspect",{"model":"../outside.vsm"})]:
            self.assertTrue(server.call(name,args)["isError"])
        self.assertFalse(self.work.exists())

    def test_install_choice(self):
        states={k:"absent" for k in mcp_setup.PROFILES}
        for other in [states,states|{"mining-cad":"active"},states|{"mining-cad":"disabled"}]:
            self.assertEqual(mcp_setup.choose_servers(other),("mining-cad",))
        for value in ("active","disabled","conflict"):
            self.assertEqual(mcp_setup.choose_servers(states|{"ventsim":value}),tuple(mcp_setup.CATALOG))
        with self.assertRaises(ValueError):mcp_setup.choose_servers(states|{"ventsim":"active","mining-cad":"active"})

    def test_missing_conditions(self):
        for stage,tool in [('needs_inputs','design_status'),('native_pending','native_prepare')]:
            v=suite.route(self.d|dict(stage=stage,native_sha256=None,targets=[],scenes=[]))
            self.assertFalse(v["ready"])
            self.assertEqual(v["targets"],[])
            self.assertTrue(v["missing"])
            self.assertEqual(v["next_tool"],tool)

    def test_road_only(self):
        plan=suite.route(self.d|dict(targets=["cad","gis","hintcad"]))
        self.assertFalse(plan["shared"])
        self.assertEqual(plan["scene"],"design")
        self.assertIn("纬地 8.0 / AutoCAD 2014",plan["applications"])
        self.assertIn("AutoCAD 2026",plan["applications"])
        self.assertNotIn("ventsim",plan["targets"])

    def test_underground_limits(self):
        d=self.d|dict(segments=[{}]*250,targets=["cad","gis","ventsim","solidcraft"],
                      scenes=["overview","design","drifts"])
        a=suite.route(d)
        self.assertTrue(a["shared"])
        self.assertEqual(a["scene"],"drifts")
        self.assertFalse(a["production_approval"])
        other=suite.route(d|dict(segments=[{}]*251))
        self.assertFalse(other["shared"])
        self.assertTrue(other["missing"])
        self.assertNotIn("solidcraft",other["targets"])

    def test_generation_guard(self):
        with mock.patch.object(suite,"plan",return_value=suite.route(self.d)),mock.patch.object(link,"build") as gen:
            for kw in ({"vent_settings":"no.json"},{"start_station_m":0},{"expected_sha256":"0"*64}):
                opt=dict(project="教学",batch="输出",expected_sha256="a"*64,native_sha256="b"*64)
                with self.assertRaises(ValueError):suite.build(self.work,**(opt|kw))
            gen.assert_not_called()

    def test_ui_shell_withdrawn(self):
        import tkinter as tk
        from tkinter import ttk
        import link_ui
        root=tk.Tk()
        root.withdraw()
        try:
            host=tk.Frame(root)
            for name in ("title","geometry","minsize","protocol"):
                setattr(host,name,mock.Mock())
            host.place(x=0,y=0,width=1100,height=740)
            w=link_ui.LinkWindow(host,suite=True)
            self.assertTrue(w.suite_btn.instate(["disabled"]))
            w.current=self.work/"教学"
            w.loaded(dict(ok=True,**self.d))
            w.sync()
            root.update_idletasks()
            self.assertTrue(w.suite_btn.instate(["!disabled"]))
            self.assertEqual(w.suite_plan["scene"],"design")
            self.assertGreater(w.suite_btn.winfo_width(),65)
            self.assertEqual(root.state(),"withdrawn")
            self.assertGreater(w.guide_btn.winfo_width(),45)
        finally:root.destroy()
