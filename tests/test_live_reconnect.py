"""Restart only the saved-file reader. No desktop UI or native application input."""
import json
import os
import unittest
from unittest.mock import patch

import test_live_files as fx
import mine_link as L
import sync_live_api as API
import sync_live_files as B
import sync_live_resume as C
import sync_model as M
import sync_store as S


class Restart(unittest.TestCase):
    call = fx.LocalTemplate.call
    edit = fx.LocalTemplate.edit
    wait = fx.LocalTemplate.wait

    def setUp(self):
        fx.LocalTemplate.setUp(self)
        self.enterContext(patch.object(B, "IDLE", .04))
        self.enterContext(patch.object(B, "STABLE", .04))

    def run_files(self, mode, **kw):
        return self.call("files", mode=mode, live_revision=self.room.snapshot()[0]["live_revision"], **kw)

    def reopen(self):
        self.hub.close()
        self.hub = API.Hub(self.root, desktop=True)
        self.addCleanup(self.hub.close)
        self.room = self.hub.select(**self.ref)
        info = self.call("state")["files"]
        self.assertFalse(info["active"] or info.get("can_resume"))
        self.assertTrue(info["can_review"])
        self.assertNotIn("ticket", info)

    def first(self):
        self.run_files("start", airway_id=3, endpoint="end")
        svc = self.hub.files
        self.wait(svc, "following")
        self.group = svc.pair.home
        self.h, self.v = (c.path for c in svc.pair.copies)
        self.view = next(iter(svc.pair.views))
        self.cp = C._path(self.room)
        self.reopen()

    def preview(self):
        before = self.cp.read_bytes()
        state = self.room.snapshot()[0]
        out = self.run_files("review")
        self.assertEqual(before, self.cp.read_bytes())
        self.assertEqual(state, self.room.snapshot()[0])
        self.assertFalse(self.hub.active())
        review = out["review"]
        self.assertEqual(self.group.name,review["group"])
        self.assertFalse(review["native_window_write"] or review["native_solver_verified"])
        return review

    def connect(self, review, number, phase="following"):
        self.run_files("reconnect", ticket=review["ticket"])
        summary = self.wait(self.hub.files, phase, number)
        self.assertEqual(self.hub.files.pair.home, self.group)
        return summary

    def test_both_old_windows_after_three_restarts(self):
        self.first()
        fx.put_d(self.h,112)
        fx.v_save(self.v,width=5)
        review = self.preview()
        self.assertEqual((review["fields"], review["pending"], review["conflict_count"]), (2,2,0))
        self.assertEqual(review["changed"], [3,4,11])
        one = self.connect(review,2)
        self.assertEqual(one["latest"]["focus"],[3,4,11])
        self.assertEqual((one["received"],one["last"]["fields"]),(2,2))
        self.reopen()
        idle = self.preview()
        self.assertEqual((idle["pending"],idle["received"]),(0,2))
        same = self.connect(idle,2)
        self.assertEqual(one["latest"], same["latest"])
        self.reopen()
        # Both windows still edit edition 1. Their own baselines now differ.
        fx.put_d(self.h,113)
        fx.v_save(self.v,width=5.5)
        two = self.connect(self.preview(),3)
        self.assertEqual((two["received"],two["last"]["fields"]),(4,2))
        state, spec = self.room.snapshot(verify=True)
        self.assertEqual((state["seq"], M.xyz(spec)["D"][2], M.ways(spec)[3]["width"]),(2,113,5.5))
        self.reopen()
        fx.put_d(self.h,111)
        fx.v_save(self.v,width=4)
        self.connect(self.preview(),4)
        self.assertEqual(self.room.snapshot()[0]["delta"],{})

    def test_same_field_conflict_has_distinct_ticket(self):
        self.first()
        fx.put_d(self.h,112)
        fx.v_save(self.v,z=114,width=5)
        a = self.preview()
        self.assertEqual((a["conflict_count"],a["fields"]),(1,1))
        b = self.connect(a,1,"conflict")
        self.assertNotEqual(a["ticket"],b["ticket"])
        self.assertEqual(self.room.snapshot()[0]["seq"],0)
        with self.assertRaises(L.LinkError):
            self.run_files("keep_ventsim",ticket=a["ticket"])
        self.run_files("keep_3dmine",ticket=b["ticket"])
        self.wait(self.hub.files,"following",2)
        self.reopen()
        self.assertEqual(self.preview()["pending"],0)
        _,spec = self.room.snapshot()
        self.assertEqual((M.xyz(spec)["D"][2],M.ways(spec)[3]["width"]),(112,5))

    def test_draft_moves_while_offline_and_user_confirmation_is_scoped(self):
        self.first()
        a = self.preview()
        self.reopen()
        with self.assertRaisesRegex(L.LinkError,"同一连接"):
            self.run_files("reconnect",ticket=a["ticket"])
        a = self.preview()
        self.edit(5)
        with self.assertRaisesRegex(L.LinkError,"复核"):
            self.run_files("reconnect",ticket=a["ticket"])
        b = self.preview()
        self.assertTrue(b["draft_changed"])
        fx.put_d(self.h,113)
        with self.assertRaisesRegex(L.LinkError,"复核"):
            self.run_files("reconnect",ticket=b["ticket"])
        self.assertFalse(self.hub.active())
        self.connect(self.preview(),2)
        self.assertEqual(M.ways(self.hub.files.pair.copies[-1].spec)[3]["width"],5)

    def test_new_save_between_confirmation_and_worker_does_not_commit(self):
        self.first()
        fx.put_d(self.h,112)
        a = self.preview()
        start = B.Service.start
        def mutate(s, **kw):
            fx.put_d(self.h,116)
            return start(s,**kw)
        with patch.object(B.Service,"start",mutate):
            out = self.connect(a,1,"error")
        self.hub.files.stop()
        self.assertFalse(out["can_resume"])
        self.assertRegex(out["message"],"复核")
        self.assertEqual(self.room.snapshot()[0]["seq"],0)
        self.connect(self.preview(),2)
        self.assertEqual(M.xyz(self.room.snapshot()[1])["D"][2],116)

    def test_receipt_and_view_and_identity_must_match(self):
        self.first()
        for file in (self.view,self.h.parent/"核对.json",self.cp):
            old = file.read_bytes()
            file.write_bytes(old+b"!")
            with self.assertRaises((ValueError,RuntimeError)):
                self.run_files("review")
            file.write_bytes(old)
        fx.v_save(self.v, extra={"GUID":"2d10b810-132e-4237-8687-f4ea78fc5104"})
        with self.assertRaisesRegex(L.LinkError,"GUID"):
            self.run_files("review")
        self.assertFalse(self.hub.active())
        self.assertEqual(self.room.snapshot()[0]["seq"],0)

    def test_record_is_data_not_an_input_path(self):
        self.first()
        original = self.cp.read_bytes()
        for path,x in [(("group",),"../other"),(("editions",0,"token"),"../reference"),
                       (("editions",0,"ids"),["0"*32]*12), (("focus",),[False]),
                       (("editions",0,"issued"),{"edge:3:width":-5}),
                       (("editions",0,"saved"),{"view":{}}), (("volume",),C.LIMIT+1)]:
            obj = json.loads(original)
            obj.pop("digest")
            at = obj
            for key in path[:-1]:
                at = at[key]
            at[path[-1]] = x
            S.write(self.cp,dict(obj,digest=M.digest(obj)))
            with self.assertRaises((ValueError,RuntimeError)):
                self.run_files("review")
        S.write(self.cp,dict(phase="writing"))
        with self.assertRaisesRegex(L.LinkError,"发布中中断"):
            self.run_files("review")
        self.cp.write_bytes(original)
        for extra in ({"path":"other"},{"airway_id":3,"endpoint":"end"},{"ticket":"0"*64}):
            with self.assertRaises(L.LinkError):
                self.run_files("review",**extra)
        self.assertEqual(self.preview()["pending"],0)

    def test_old_owner_cannot_overwrite_subsequent_group(self):
        self.first()
        old = self.hub
        self.connect(self.preview(),1)
        old.files.stop()
        peer = API.Hub(self.root,desktop=True)
        self.addCleanup(peer.close)
        peer.request("live_files",dict(self.ref,mode="start",live_revision=self.zero))
        self.wait(peer.files,"following")
        with self.assertRaisesRegex(L.LinkError,"其他连接"):
            self.run_files("review")
        peer.files.stop()
        with self.assertRaisesRegex(L.LinkError,"复核"):
            self.run_files("resume")
        self.assertFalse(self.call("state")["files"].get("can_resume"))
        review = self.run_files("review")["review"]
        self.assertEqual(review["group"],peer.files.pair.home.name)
        self.assertNotEqual(review["group"],self.group.name)
        self.assertTrue(self.h.exists())

    def test_compare_saved_editors_only_and_pin_old_directory(self):
        self.first()
        fx.put_d(self.h,112)
        fx.v_save(self.v,width=5)
        latest = self.connect(self.preview(),2)["latest"]
        pin = self.room.snapshot()[0]
        data = self.run_files("compare",edition=1)["comparison"]
        self.assertEqual(data["counts"],{"3dmine":0,"ventsim":1})
        self.assertEqual(data["rows"],[dict(app="ventsim",field="节点 D 的坐标",kind="node",
                         saved=[8,24,111],draft=[8,24,112],airways=[3,4,11],unit="m")])
        self.assertEqual(data["tokens"],[data["token"],latest["token"]])
        self.assertFalse(data["native_window_read"] or data["native_window_write"])
        self.assertEqual(self.run_files("compare",edition=2)["comparison"]["total"],0)
        self.assertEqual(self.room.snapshot()[0],pin)
        for extra in ({"edition":0},{"edition":True},{"edition":3},{"offset":0},
                      {"edition":1,"offset":1},{"edition":1,"ticket":"a"*64}):
            with self.assertRaises(L.LinkError):
                self.run_files("compare",**extra)
        with patch.object(API.os,"startfile",create=True) as show:
            req = dict(self.ref,edition=1,token=data["token"],head=data["head"])
            self.hub.request("live_files_folder",req)
            show.assert_called_once_with(self.h.parent,"explore")
            for bad in ({"edition":False},{"token":data["head"]},{"head":data["token"]},{"path":"."}):
                with self.assertRaises(L.LinkError):
                    self.hub.request("live_files_folder",{**req,**bad})
            with self.assertRaises(L.LinkError):
                self.hub.request("live_files_folder",req,tool=True)
        with patch.object(B,"STABLE",5):
            fx.put_d(self.h,116)
            with self.assertRaises(L.LinkError):
                self.run_files("compare",edition=1)
            self.hub.files.stop()
        with self.assertRaises(L.LinkError):
            self.run_files("compare",edition=1)

    def test_compare_pages_only_include_fields_the_file_can_hold(self):
        self.first()
        self.connect(self.preview(),1)
        self.call("edit",live_revision=self.zero,changes=[
            dict(airway_id=i,field=field,value=value) for i in range(1,9)
            for field,value in (("width_m",5.75),("height_m",4.35))])
        self.wait(self.hub.files,"following",2)
        a = self.run_files("compare",edition=1)["comparison"]
        self.assertEqual((a["total"],len(a["rows"]),a["next_offset"]),(16,12,12))
        b = self.run_files("compare",edition=1,offset=a["next_offset"])["comparison"]
        self.assertEqual((b["total"],len(b["rows"]),b["next_offset"]),(16,4,None))
        self.assertEqual(len({v["field"] for v in a["rows"]+b["rows"]}),16)
        self.assertEqual(b["counts"],{"3dmine":0,"ventsim":16})

    def test_no_record_or_reparseable_path_from_browser(self):
        with self.assertRaisesRegex(L.LinkError,"还没有"):
            self.run_files("review")
        with self.assertRaisesRegex(L.LinkError,"桌面"):
            self.hub.request("live_files",dict(self.ref,mode="review",live_revision=self.zero))
        self.first()
        link = self.root/"outside"
        try:
            os.link(self.h,link)
        except OSError:
            self.skipTest("hard links unavailable")
        with self.assertRaises((ValueError,RuntimeError)):
            self.run_files("review")
        self.assertFalse(self.hub.active())


if __name__ == "__main__":
    unittest.main()
