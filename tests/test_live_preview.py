"""Offline workbench previews, using only the built-in rectangular training network."""
from contextlib import closing
from copy import deepcopy
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT /= "src"
for name in ("3dmine-control","mining-cad","ventsim-control","solidcraft-control","hintcad-control"):
    sys.path.insert(0,str(ROOT/"skills"/name/"scripts"))

import mine_link as L
import sync_live_api as api
import sync_model as M
import sync_store as S


def edit(field,value,i=3):
    return dict(airway_id=i,field=field,value=value)


class LivePreview(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.hub = self.enterContext(closing(api.Hub(self.root)))
        vent = L.mod("vent_bridge")
        self.enterContext(patch.object(vent,"template",side_effect=vent.VError("offline")))
        self.enterContext(patch.object(L.mod("drift_solid"),"_engine",return_value=(None,"offline")))

    def start(self,axis="centre"):
        base = M.example()
        base["placement"]["axis_position"] = axis
        base["pin"] = M.digest([base["spec"],base["placement"]])
        new = S.new_session(self.root,axis,lambda seed:(base,base["spec"],"open","教学预览",{}))
        self.ref = dict(session=axis,revision=new["revision"])
        self.first = self.hub.request("live_state",dict(self.ref,include=True))
        self.room = self.hub.room
        self.pin = dict(self.ref,live_revision=self.first["live_revision"])
        self.assertEqual(self.first["model"]["axis_position"],axis)

    def files(self):
        return {p.relative_to(self.root):(p.stat().st_mtime_ns,L.sha(p)) if p.is_file() else None
                for p in self.root.rglob("*")}

    def test_elevation_profile_and_solve_match_edit(self):
        for axis,low in (("centre",-2125),("floor_centre",0)):
            with self.subTest(axis=axis):
                self.start(axis)
                end = [8,24,113]
                args = dict(self.pin,changes=[edit("end_m",end),edit("start_m",end,4),
                    edit("height_m",4.25),edit("width_m",5.5),edit("k_kg_m3",.015)])
                before = self.files()
                cache,states = self.room.cache,deepcopy(self.room.states)
                with patch.object(self.hub,"native",side_effect=AssertionError), \
                     patch.object(self.hub,"file_status",side_effect=AssertionError):
                    preview = self.hub.request("live_preview",args)
                model = preview["model"]
                self.assertEqual(preview,dict(self.pin,ok=True,preview=True,count=4,affected=[3,4,11],
                    model=model,native_solver_verified=False,production_approval=False))
                self.assertNotIn("live_revision",model)
                self.assertEqual(model["axis_position"],axis)
                rows = {s["airway_id"]:s for s in model["segments"]}
                self.assertEqual(len(rows),12)
                self.assertEqual(rows[3]["end_m"],end)
                self.assertEqual(rows[4]["start_m"],end)
                self.assertEqual(rows[11]["start_m"],end)
                self.assertAlmostEqual(rows[3]["length_m"],math.dist([-18,0,105],end))
                self.assertEqual(rows[3]["section_xy_mm"],[[-2750,low],[2750,low],
                                                          [2750,low+4250],[-2750,low+4250]])
                self.assertEqual(model["flow_source"],"independent")
                self.assertTrue(model["independent_check"])
                self.assertTrue(all(s["saved_m3s"] is None for s in rows.values()))
                self.assertEqual(self.files(),before)
                self.assertIs(self.room.cache,cache)
                self.assertEqual(self.room.states,states)
                self.assertEqual(self.hub.request("live_state",dict(self.ref,include=True)),self.first)
                saved = self.hub.request("live_edit",args)
                self.assertEqual(saved["seq"],1)
                self.assertEqual(saved["model"],dict(model,live_revision=saved["live_revision"]))

    def test_dirty_draft_relative_changes_restore_and_cold_cache(self):
        self.start()
        prior = self.hub.request("live_edit",dict(self.pin,changes=[edit("width_m",5,7)]))
        pin = dict(self.ref,live_revision=prior["live_revision"])
        before = self.files()
        cold = self.enterContext(closing(api.Hub(self.root,desktop=True)))
        partial = cold.request("live_preview",dict(pin,changes=[edit("width_m",5,7),edit("height_m",4)]))
        self.assertEqual((partial["affected"],partial["count"]),([3],1))
        self.assertEqual(partial["model"]["segments"][6]["width_m"],5)
        same = cold.request("live_preview",dict(pin,changes=[edit("width_m",5,7)]))
        self.assertEqual((same["affected"],same["count"]),([],0))
        self.assertEqual(prior["model"],dict(same["model"],live_revision=pin["live_revision"]))
        back = cold.request("live_preview",dict(pin,changes=[edit("width_m",4,7)]))
        self.assertEqual(back["affected"],[7])
        self.assertEqual(self.first["model"],dict(back["model"],live_revision=self.pin["live_revision"]))
        self.assertIsNone(cold.room.cache)
        self.assertFalse(cold.room.states)
        self.assertEqual(self.files(),before)
        self.assertEqual(self.hub.request("live_state",dict(self.ref,include=True)),prior)

    def test_stale_invalid_and_failed_rebuild(self):
        self.start()
        args = dict(self.pin,changes=[edit("width_m",5)])
        before = self.files()
        cache,states = self.room.cache,deepcopy(self.room.states)
        with self.assertRaises(L.LinkError):
            self.hub.request("live_preview",args,tool=True)
        for extra in (dict(reason="依据"),dict(revision="0"*64),dict(live_revision=None)):
            with self.subTest(extra=extra), self.assertRaises(L.LinkError):
                self.hub.request("live_preview",dict(args,**extra))
        for changes in ([],[edit("length_m",10)],[edit("control",{})],[edit("width_m",0)],
                        [edit("height_m",True)],[edit("k_kg_m3",float("nan"))],
                        [edit("start_m",[1,2])],[edit("end_m",[-18,0,105])],
                        [edit("end_m",[8,24,113]),edit("start_m",[8,24,114],4)]):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.hub.request("live_preview",dict(args,changes=changes))
        with patch.object(M,"_geometry",side_effect=L.LinkError("重建失败")), \
             self.assertRaisesRegex(L.LinkError,"重建失败"):
            self.hub.request("live_preview",args)
        self.assertIs(self.room.cache,cache)
        self.assertEqual(self.room.states,states)
        self.assertEqual(self.files(),before)
        self.hub.request("live_edit",args)
        before = self.files()
        with self.assertRaisesRegex(L.LinkError,"草稿已更新"):
            self.hub.request("live_preview",args)
        self.assertEqual(self.files(),before)


if __name__ == "__main__":
    unittest.main()
