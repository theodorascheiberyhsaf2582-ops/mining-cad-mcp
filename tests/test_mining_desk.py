"""Exercise the bundled app resource, working-directory guards and a fully synthetic PM/3DR pair."""
from pathlib import Path
import sys, os, tempfile, json, gzip, shutil, hashlib, math, time
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir():ROOT=ROOT/'src'
for mod in ("3dmine-control","ventsim-control","solidcraft-control","hintcad-control","mining-cad"):
    sys.path.insert(0,str(ROOT/"skills"/mod/"scripts"))
import desk_api as A
import mine_mcp as rpc
import mine_link as L
import sync_store as S
import sync_model as M
import sync_roads as roads
import native_geometry as ng
import native_cab as cab

class Interface(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.base=Path(home.name)
        self.work=self.base/'模型快照'
        self.s=rpc.Server(self.work,self.base/"练习",service="mining-cad")
        self.addCleanup(lambda:self.s.desk and self.s.desk.close())
        self.s.request(dict(jsonrpc="2.0",id=1,method="initialize",params=dict(
            protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="local-test",version="1.0"))))
        self.s.request(dict(jsonrpc="2.0",method="notifications/initialized"))
    def ui(self,action,ok=True,**args):
        r=self.s.call("mining_desk_request",dict(action=action,body=json.dumps(args,ensure_ascii=False)))
        self.assertEqual(not r["isError"],ok,r['content'][0]['text'][:160])
        self.assertNotIn("structuredContent",r)
        if ok:return r["_meta"]["desk"]
    def test_mcp_app_is_local_and_has_no_implicit_writes(self):
        self.assertEqual(self.s.catalog["mining_desk_request"]['_meta']['ui']['visibility'],["app"])
        meta=self.s.catalog["open_mining_desk"]['_meta']
        self.assertEqual({k["type"] for k in meta['openai/ui']['entrypoints']},{"global","thread"})
        uri=meta['ui']['resourceUri']
        self.assertEqual(meta["openai/outputTemplate"],uri)
        def request(method,params):
            return self.s.dispatch(dict(jsonrpc="2.0",id=20,method="resources/"+method,params=params))
        self.assertTrue(self.s.call("open_mining_desk",{})["structuredContent"]["ok"])
        self.assertEqual(uri,request("list",{})["result"]["resources"][0]["uri"])
        self.assertIn("error",request("read",dict(uri=uri+"?stale")))
        card=request("read",dict(uri=uri))["result"]["contents"][0]
        self.assertEqual(card["mimeType"],"text/html;profile=mcp-app")
        self.assertEqual(card["_meta"]["ui"]["csp"]["connectDomains"],[])
        text=card["text"]
        self.assertIn(hashlib.sha256(text.encode()).hexdigest()[:12],uri)
        self.assertIn("ui/notifications/initialized",text)
        self.assertNotIn("{{desk.",text)
        self.assertLess(len(text.encode()),2*1024**2)
        self.assertNotIn(str(self.work),text)
        self.assertFalse(self.ui("home")["sessions"])
        self.assertEqual(len(self.ui("preview")["model"]["segments"]),12)
        self.assertFalse(self.work.exists())
        for k in ["workspace","choose_road","legacy","reveal","run"]:
            self.ui(k,False,target="workspace",tool="project",name="x")
        for name in ("../escape","C:/outside","a:b","道路三维","实时联用","工作台导出"):
            self.ui("state",False,session=name)
        self.assertFalse(self.work.exists())
    def test_offline_markup_keeps_text_out_of_script(self):
        data="</script><img src=x>\"<>"
        page=A.html(snapshot={"name":data})
        self.assertNotIn(data,page)
        self.assertIn(r"\u003c/script\u003e",page)
    def test_workspaces_are_independent(self):
        desk=A.Desk(self.work,desktop=True)
        self.addCleanup(desk.close)
        candidate=self.base/"不同的项目"
        candidate.mkdir()
        self.assertEqual(desk.switch(candidate)["workspace"],str(candidate))
        sealed=candidate/'封存'
        sealed.mkdir()
        (sealed/'联动清单.json').write_text("{}","utf8")
        with self.assertRaises(ValueError):desk.switch(sealed)
        self.assertEqual(desk.work,candidate)
    def prepare(self):
        inputs=self.work/"输入"
        inputs.mkdir(parents=True)
        source=inputs/"测试.PM"
        source.write_text("HINTCAD5.83_PM_SHUJU_PM\n1 NULL NULL 0\n0 0 0 0 200 100\n"
              "0 0 20 0 0 0 1\n200 100 0 0 220 100 0 0\n0 20 0 0\n","ascii")
        rows=["HINTCAD5.83_HDM_SHUJU"]
        for station in (0,10,20):
            h=100+station/10
            rows.extend([str(station),f"4 0 {h} 0 {h} -3 {h-.05} -4 {h-.09}",
                         f"4 0 {h} 0 {h} 3 {h-.05} 4 {h-.09}"])
        source.with_suffix(".3DR").write_text("\n".join(rows)+"\n","ascii")
        return source
    def test_road_from_files_through_server(self):
        source=self.prepare()
        before={f.name:f.read_bytes() for f in source.parent.iterdir()}
        result=self.s.call("hint_surface_build",dict(project="输入/测试.PM",name="教学线路"))
        self.assertFalse(result["isError"],result['content'][0]['text'][:250])
        self.assertEqual(before,{f.name:f.read_bytes() for f in source.parent.iterdir()})
        item,=self.ui("home")["roads"]
        self.assertEqual(item['stations'],3)
        self.assertEqual(item['length'],20)
        self.assertIsNone(item["gaps"])
        info=self.ui('open_road',**item)
        self.assertEqual(info['info']['triangles'],16)
        self.assertFalse(info['info']['closed_solid'])
        import base64,struct
        buf=b''
        while len(buf)<info["bytes"]:
            chunk=self.ui('road_chunk',key=info["key"],size=123,offset=len(buf))
            buf+=base64.b64decode(chunk['base64'])
        self.assertEqual(hashlib.sha256(buf).hexdigest(),info["key"])
        data=json.loads(gzip.decompress(buf))
        self.assertEqual(data['check']['shared_vertices'],15)
        self.assertEqual(len(data['sections']),3)
        self.assertEqual(data['sections'][1][0],10)
        self.assertEqual(data['sections'][1][2:4],[2,2])
        self.ui("road_chunk",False,key=info["key"],size=1,offset=len(buf))
        self.ui("road_chunk",False,key=info["key"],size=10**7,offset=0)
        export=self.ui("export",kind="road",**item)
        self.assertEqual(L.sha(Path(export["file"])),export["sha256"])
        folder=Path(info['info']['folder'])
        self.assertTrue((folder/'3DMine/geometry.3dp').is_file())
        glb=(folder/'road.glb').read_bytes()
        self.assertEqual(struct.unpack('<4sII',glb[:12]),(b'glTF',2,len(glb)))
        self.assertTrue(self.s.call("hint_surface_build",dict(project="输入/测试.PM",name="教学线路"))["isError"])
        (folder/'附加.txt').write_bytes(b'changed')
        self.ui('open_road',False,**item)
        self.ui("export",False,kind="road",**item)
    def test_refuse_missing_survey_and_unsupported_turn(self):
        source=self.prepare()
        source.write_text(source.read_text().replace('0 0 20 0 0 0 1','0 0 20 0 0 0 2'),'ascii')
        self.ui("build_road",False,name="不应创建",project="输入/测试.PM")
        self.assertFalse((self.work/'道路三维/不应创建').exists())
        source.with_suffix('.3DR').rename(source.with_suffix('.bak'))
        self.ui("build_road",False,name="不应创建",project="输入/测试.PM")
        self.assertFalse(roads.catalog(self.work))

if __name__=="__main__":unittest.main()
