"""Offline junction exchange with independent measurements and a real shared draft."""
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_live_room as T
import sync_live_joint as J
import sync_live_api as API
import mine_link as L
import sync_store as S


class JointTest(unittest.TestCase):
    setUp = T.WorkingCopy.setUp
    call = T.WorkingCopy.call
    edit = T.WorkingCopy.edit
    node = "D"

    def sample(self, z=111, x=8, y=24, flip=False, node="D"):
        axes, branches = [], []
        dest = [x,y,z]
        for i, row in self.room.index.items():
            a,b = row["start_node"],row["end_node"]
            if node not in (a,b):
                continue
            p = dest if a==node else row["start_m"]
            q = dest if b==node else row["end_m"]
            axes.append(dict(airway_id=i, start_m=list(q if flip else p), end_m=list(p if flip else q)))
            flat = math.dist(p[:2],q[:2])
            slope = (q[2]-p[2])*100/flat if flat else 0
            branches.append(dict(airway_id=i, index=i-1, name=row["airway_name"], start=b if flip else a,
                                 end=a if flip else b, length=round(math.dist(p,q),1),
                                 slope=round(-slope if flip else slope,1), fixed=False))
        h = dict(id=101,leaf="Case.3ds",node=node,axes=axes)
        v = dict(id=202,leaf="Case.vsm",node=node,total=len(self.room.index),point_m=dest,branches=branches)
        return {"mine":[h,deepcopy(h)],"ventsim":[v,deepcopy(v)]}

    def begin(self,**kw):
        return self.call("joint",mode="bind",live_revision=self.zero,**(kw or self.sample()))

    def step(self,last,mode="follow",**kw):
        return self.call("joint",mode=mode,live_revision=last["live_revision"],cursor=last["cursor"],**kw)

    def test_shared_receipt_and_both_directions(self):
        start = self.begin()
        self.assertEqual(start["phase"],"aligned")
        self.assertFalse(start["background"] or start["native_write"])
        self.assertTrue(start["receipt_saved"])
        self.assertEqual(start["airways"],[3,4,11])
        h = self.step(start,mine=self.sample(114)["mine"])
        self.assertEqual(h["seq"],1)
        self.assertEqual(h["affected"],[3,4,11])
        self.assertEqual(h["plans"][0]["delta_m"],[0,0,3])
        self.assertEqual(h["plans"][0]["app"],"ventsim")
        still = self.step(h,ventsim=self.sample()["ventsim"])
        self.assertFalse(still["changed"])
        self.assertEqual(still["phase"],"pending")
        self.assertEqual(h["live_revision"],still["live_revision"])
        peer = self.desk.request("live_state",dict(self.ref,since=h["live_revision"]))
        self.assertTrue(peer["same"])
        self.assertFalse(peer["joint"]["this_connection"])
        self.assertEqual(peer["joint"]["phase"],"pending")
        self.assertNotIn("cursor",peer["joint"])
        matched = self.step(still,ventsim=self.sample(114)["ventsim"])
        self.assertEqual(matched["phase"],"aligned")
        v = self.step(matched,ventsim=self.sample(115.1,9,25.2)["ventsim"])
        self.assertEqual(v["source"],"ventsim")
        self.assertEqual(v["plans"][0]["delta_m"],[1,1.2,1.1])
        self.assertEqual([a["row"] for a in v["plans"][0]["axes"]],[2,1,1])
        end = self.step(v,mine=self.sample(115.1,9,25.2)["mine"])
        self.assertEqual(end["phase"],"aligned")
        self.assertEqual(end["seq"],2)
        self.assertTrue(self.call("state")["joint"]["this_connection"])
        release = self.step(end, "release")
        self.assertNotIn("cursor",release)
        self.assertEqual(self.call("state")["joint"]["phase"],"released")
        with self.assertRaises(ValueError):
            self.step(end, "release")

    def test_reversed_axes_and_ventilation_flow(self):
        a = self.begin(**self.sample(flip=True))
        b = self.step(a,ventsim=self.sample(113,flip=True)["ventsim"])
        self.assertEqual([r["row"] for r in b["plans"][0]["axes"]],[1,2,2])
        with self.assertRaisesRegex(ValueError,"方向"):
            self.step(b,mine=self.sample(113)["mine"])
        c = self.step(b,mine=self.sample(113,flip=True)["mine"])
        d = self.step(c,mine=self.sample(111,flip=True)["mine"])
        self.assertLess(d["plans"][0]["branches"][0]["slope_percent"],0)
        self.assertFalse(self.call("state")["dirty"])

    def test_two_edits_conflict_and_resolution_requires_fresh_pair(self):
        a = self.begin()
        b = self.step(a,mine=self.sample(113)["mine"])
        c = self.step(b,ventsim=self.sample(114)["ventsim"])
        self.assertEqual((c["phase"],c["plans"],c["seq"]),("conflict",[],1))
        with self.assertRaises(ValueError):
            self.step(c,ventsim=self.sample(113)["ventsim"])
        with self.assertRaises(ValueError):
            self.step(c,"resolve",choice="ventsim",ventsim=self.sample(114)["ventsim"])
        d = self.step(c,"resolve",choice="ventsim",mine=self.sample(113)["mine"],
                      ventsim=self.sample(114)["ventsim"])
        self.assertEqual((d["seq"],d["target_m"],d["source"]),(2,[8,24,114],"ventsim"))
        e = self.step(d,mine=self.sample(114)["mine"])
        self.assertFalse(e["changed"])
        self.assertEqual(e["phase"],"aligned")

    def test_no_partial_axis_or_identity_change_can_pass(self):
        a = self.begin()
        for field,value in [("id",203),("leaf","Other.vsm"),("total",14),("total",True),
                            ("node","C"),("point_m",[8,24,111.02])]:
            samples = self.sample()["ventsim"]
            for v in samples:
                v[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.step(a,ventsim=samples)
        for k,v in (("fixed",True),("index",0),("name","name"),("end","Z"),("airway_id",12),
                    ("length",2),("slope",2),("slope",False),("index",-1),("index",3)):
            samples = self.sample()["ventsim"]
            for s in samples:
                s["branches"][0][k] = v
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):
                self.step(a,ventsim=samples)
        h = self.sample()["mine"]
        for r in h:
            r["axes"][0]["end_m"][2] = 110
        with self.assertRaisesRegex(ValueError,"共点坐标不一致"):
            self.step(a,mine=h)
        with self.assertRaises(ValueError):
            self.step(a,mine=self.sample(111.01)["mine"])
        with self.assertRaises(ValueError):
            self.step(a,ventsim=[self.sample()["ventsim"][0],self.sample(112)["ventsim"][1]])
        self.assertEqual(self.call("state")["seq"],0)
        b = self.step(a,ventsim=self.sample()["ventsim"])
        with self.assertRaisesRegex(ValueError,"回执"):
            self.step(a,mine=self.sample()["mine"])
        self.assertNotEqual(a["cursor"],b["cursor"])
