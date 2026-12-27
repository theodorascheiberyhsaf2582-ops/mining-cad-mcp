"""The optional sidebar has no effect on an MCP or desktop launch."""
from pathlib import Path
import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/mining-cad/scripts"))
import panel_host as P
import desk_api as A

class Sidebar(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work=Path(temp.name)/"工作区"
        self.s=P.Panel(self.work)
        self.t=threading.Thread(target=self.s.run_panel,daemon=True)
        self.t.start()
        self.addCleanup(self.finish)
    def finish(self):
        self.s.finishing=True
        self.t.join(timeout=4)
        self.assertFalse(self.t.is_alive())
    def ask(self,code="x"*43,action="home",args=None,extra=None,path="/panel",raw=None):
        client=http.client.HTTPConnection(self.s.host,timeout=5)
        try:
            headers={"Content-Type":"application/json","X-Mining-Panel":code,"Origin":self.s.origin}
            headers.update(extra or {})
            data=raw if raw is not None else A.encode(dict(action=action,args=args or {})).encode()
            client.request("POST",path,data,headers)
            r=client.getresponse()
            self.assertFalse(r.headers.get("Access-Control-Allow-Origin"))
            self.assertEqual(r.headers.get("Cache-Control"),"no-store")
            return r.status,json.loads(r.read())
        finally:client.close()
    def key(self):
        token=self.s.code
        status,auth=self.ask(token,"connect")
        self.assertEqual(status,200)
        self.assertNotEqual(auth["key"],token)
        self.assertEqual(403,self.ask(token,"connect")[0])
        self.assertEqual(403,self.ask(token)[0])
        return auth["key"]
    def test_initial_page_uses_no_data_and_only_loopback(self):
        self.assertEqual(self.s.server_address[0],"127.0.0.1")
        client=http.client.HTTPConnection(self.s.host,timeout=5)
        self.addCleanup(client.close)
        client.request("GET","/")
        r=client.getresponse()
        page=r.read().decode("utf8")
        self.assertEqual(r.status,200)
        self.assertEqual(r.headers.get("X-Frame-Options"),"DENY")
        self.assertIn("connect-src 'self'",page)
        self.assertIn("connect-src 'none'",A.html())
        self.assertNotIn("X-Mining-Panel",A.html())
        for value in [self.s.code,str(self.work),"{{desk."]:self.assertNotIn(value,page)
        for path,h in [("/panel",{}),("/other",{}),("/",{"Host":"test.invalid"})]:
            client.request("GET",path,headers=h)
            r=client.getresponse()
            self.assertEqual(404,r.status)
            self.assertEqual({},json.loads(r.read()))
        self.assertFalse(self.work.exists())
    def test_new_handshake_rejects_cross_origin_and_unsafe_requests(self):
        for h in [{"Host":"test.invalid"},{"Origin":"null"},{"Origin":"https://example.invalid"},
                {"Sec-Fetch-Site":"cross-site"},{"Content-Type":"text/plain"}]:
            self.assertEqual(self.ask(self.s.code,"connect",extra=h)[0],403)
        self.assertEqual(self.ask(self.s.code,"connect",path="/")[0],403)
        self.assertEqual(self.ask()[0],403)
        key=self.key()
        for total in (98305,99999,131072):
            self.assertEqual(self.ask(key,raw=b"x"*total)[0],413)
        self.assertEqual(self.ask(key,raw=b'{"action":"home","action":"new","args":{}}')[0],400)
        self.assertEqual(self.ask(key,raw=b'null')[0],400)
        for k in ("launch","legacy","choose_road","workspace","reveal","shell"):
            self.assertEqual(403,self.ask(key,k)[0])
        self.assertEqual(422,self.ask(key,"state",dict(session="../bad"))[0])
        self.assertFalse(self.work.exists())
    def test_authorized_panel_close_and_idle(self):
        k=self.key()
        self.assertEqual(self.ask(k,"home")[1]["workspace"],str(self.work))
        self.assertEqual(len(self.ask(k,"preview")[1]["model"]["segments"]),12)
        self.assertEqual(self.ask(k,"close_panel")[0],200)
        self.t.join(timeout=4)
        self.assertFalse(self.t.is_alive())
        self.assertFalse(self.work.exists())
    def test_route_session_and_lesson_actions_require_authorization(self):
        for action in ("route_lesson","route_step","route_open"):
            self.assertEqual(self.ask(action=action)[0],403)
        key=self.key()
        status,listing=self.ask(key,"route_lesson")
        self.assertEqual(status,200)
        self.assertEqual([v["code"] for v in listing["items"]],["G%02d"%i for i in range(1,9)])
        for action in ("route_step","route_open","route_lesson"):
            self.assertEqual(self.ask(key,action,dict(session="../bad"))[0],422)
        for action in ("route_save","route_move","route_apply"):
            self.assertEqual(self.ask(key,action)[0],403)
        self.assertFalse(self.work.exists())

    def test_follow_is_visible_only_in_authenticated_home_and_does_not_start_watcher(self):
        name = "测试全矿定位"
        self.s.initial = P.follow_target(name, None)
        self.assertNotIn(name.encode("utf8"), self.s.html)
        self.assertEqual(self.ask(action="home")[0], 403)
        data = self.ask(self.key(), "home")[1]
        self.assertEqual(data["initial_follow"], dict(session=name, airway_id=88))
        self.assertFalse(self.s.engine.watch.selected)
        for s, n in ((None, 1), ("../bad", 8), (name, 239), (name, True), (name, 0)):
            with self.assertRaises(ValueError):
                P.follow_target(s, n)
        self.assertFalse(self.work.exists())

    def test_inactive_panel_stops(self):
        with self.s.gate:self.s.last=time.monotonic()-P.TIMEOUT-1
        self.t.join(timeout=4)
        self.assertFalse(self.t.is_alive())
        self.assertFalse(self.work.exists())
