"""Exercise in-panel lessons over the real service and the standalone workbench boundary."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for name in ("3dmine-control","mining-cad"):
    sys.path.insert(0,str(ROOT/"skills"/name/"scripts"))

import desk_api as desk
import desk_check
import mine_mcp as rpc
import practice
import test_practice_h_return as sample


class Classroom(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home=self.root/"练习"
        self.work=self.root/"模型"
        self.server=rpc.Server(self.work,self.home)
        self.app=desk.Desk(self.work,desktop=True,practice_root=self.home)
        self.addCleanup(self.app.close)
        self.addCleanup(lambda:self.server.desk.close() if self.server.desk else None)

    def call(self,task,**params):
        data=self.server.call("mining_desk_request",dict(action="lesson",
                body=json.dumps(dict(task=task,args=params),ensure_ascii=False)))
        self.assertFalse(data["isError"],data)
        self.assertNotIn(str(self.home),str(data["content"]))
        return data["_meta"]["desk"]

    def test_isolated_search_no_side_effects(self):
        result=self.call("search",query="V06")
        self.assertEqual(result["items"][0]["code"],"V06")
        self.assertEqual(result["total"],1)
        self.assertNotIn("questions",result["items"][0])
        self.assertFalse(self.home.exists())

    def test_round_and_file_shared_with_mcp_and_desktop(self):
        r=self.call("start",code="V06")
        self.assertTrue(r["created"])
        self.assertTrue(Path(r["folder"]).is_relative_to(self.home))
        self.assertTrue(all(set(q)=={"label","unit"} for q in r["questions"]))
        f=Path(r["submission_folder"])/"课堂作业.3DS"
        f.write_bytes(sample.export(sample.contours()))
        ref=dict(code="V06",round_id=r["round_id"])
        result=self.call("submit",**ref,answers=[5,110,120],submission=f.name)
        self.assertEqual(result["status"],"双项通过")
        self.assertTrue(result["file_ok"])
        again=self.app.request("lesson",dict(task="start",args=dict(code="V06")))
        self.assertFalse(again["created"])
        self.assertEqual(again["progress"]["status"],"双项通过")
        f.write_bytes(b"changed")
        self.assertEqual(self.call("progress",code="V06")["items"][0]["status"],"待复核")
        r2=self.server.call("practice_start",dict(code="V06",redo=True))
        self.assertFalse(r2["isError"])
        self.assertNotEqual(self.call("start",code="V06")["round_id"],r["round_id"])
        self.assertEqual(self.call("progress",code="V06")["items"][0]["rounds"],2)

    def test_desk_denies_undeclared_capabilities(self):
        x=self.call("start",code="V06")
        ref=dict(code="V06",round_id=x["round_id"])
        with patch("os.startfile",create=True) as open_folder:
            for task,params in [
                ("reveal",dict(**ref,target="folder")),("solution",ref),
                ("start",dict(code="V06",path=str(self.work))),
                ("submit",dict(**ref,submission="../材料/V06_flat.dxf")),
                ("submit",dict(**ref,answers=[False,0,0])),
                ("submit",dict(**ref,submission="x.exe")),
                ("d01",dict(round_id="../bad")),
                ("submit",ref),("search",dict(query="V06",limit=2.5))]:
                msg=dict(action="lesson",body=json.dumps(dict(task=task,args=params)))
                self.assertTrue(self.server.call("mining_desk_request",msg)["isError"],task)
            open_folder.assert_not_called()
            self.app.request("lesson",dict(task="reveal",args=dict(**ref,target="submission")))
            open_folder.assert_called_once_with(Path(x["submission_folder"]),"explore")
        self.assertFalse(list((Path(x["folder"])/"记录").iterdir()))

    def test_builtin_diagnostics_are_separate_and_do_not_open_work(self):
        result=self.app.request("self_check",{})
        self.assertTrue(result["ok"],result)
        self.assertEqual(len(result["rows"]),4)
        self.assertFalse(result["native_solver_verified"] or result["production_approval"])
        self.assertFalse(self.home.exists() or self.work.exists())
        with self.assertRaises(ValueError):
            self.app.request("self_check",dict(path="x"))
        with patch.object(desk_check,"alternate",side_effect=ValueError("test-private")):
            failed=desk_check.run()
        self.assertFalse(failed["ok"])
        self.assertFalse(failed["rows"][-1]["passed"])
        self.assertNotIn("test-private",str(failed))


if __name__=="__main__":
    unittest.main()
