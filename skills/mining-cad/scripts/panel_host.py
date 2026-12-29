"""Temporary, loopback-only Codex side panel for a session lacking the MCP App.

There is no HTTP service in the desktop app or stdio MCP. Run this file explicitly
to open one local panel. Only the one-time fragment link can start a session.
"""
from __future__ import annotations
import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time

HERE=Path(__file__).resolve().parent
if str(HERE) not in sys.path:sys.path.insert(0,str(HERE))
import desk_api as A

ACTIONS=frozenset(("home","desk_nav","project_create","project_attach","project_transfer","preview","open_road","road_chunk","state","audit","watch","new",
                   "apply","build_road","export","plan","compare","comparison_export","fork","lesson","self_check",
                   "share_preview","share_fork","study","air_preview","air_template","air_fork",
                   "f5_recent","f5_prepare","f5_check","f5_accept","quantities","quantity_export",
                   "route_step","route_lesson","route_open","live_guide","live_state","live_controls","live_preview","live_edit","live_undo","live_publish","live_reset"))
TIMEOUT=240

def page():
    source=A.html()
    bridge=(HERE/"panel_client.js").read_text("utf8")
    assert "</script" not in bridge and source.count("connect-src 'none'")==1
    source=source.replace("connect-src 'none'","connect-src 'self'")
    source=source.replace("<body>","<body><script>"+bridge+"</script>",1)
    return source.encode("utf8")

def follow_target(name,axis):
    if name is None and axis is None:return None
    if axis is None:axis=88
    A.need(type(axis) is int and 1<=axis<=238,"请选择对应的实体井巷编号。")
    A.L.single(name)
    A.need(not name.startswith("."),"请指定已有会话。")
    return dict(session=name,airway_id=axis)


class Panel(ThreadingHTTPServer):
    allow_reuse_address=False
    daemon_threads=False

    def __init__(self,work,*,follow=None,airway=None,live=False):
        self.initial=follow_target(follow,airway)
        if live:
            A.need(self.initial is not None,"请指定联动会话。")
            self.initial["live"]=True
        self.engine=A.Desk(work)
        self.gate=threading.Lock()
        self.code=secrets.token_urlsafe(32)
        self.session=None
        self.clients=threading.BoundedSemaphore(8)
        self.html=page()
        self.finishing=False
        self.timeout=.4
        self.last=time.monotonic()
        super().__init__(("127.0.0.1",0),Endpoint)
        self.host="127.0.0.1:"+str(self.server_port)
        self.origin="http://"+self.host

    def handle_error(self,*_):
        # Requests never go to logs. A disconnected tab does not abort a transaction.
        pass

    def verify_request(self,sock,addr):
        return addr[0]=="127.0.0.1" and self.clients.acquire(blocking=False)

    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.clients.release()

    def run_panel(self):
        try:
            while not self.finishing:
                if self.gate.acquire(blocking=False):
                    try:
                        if time.monotonic()-self.last>TIMEOUT:
                            self.finishing=True
                            break
                    finally:self.gate.release()
                self.handle_request()
        finally:
            self.server_close()
            self.engine.close()

    def command(self,key,request):
        with self.gate:
            if self.finishing or type(request)!=dict or set(request)!={"action","args"}:
                return 400,None
            action,args=request["action"],request["args"]
            if type(action)!=str or type(args)!=dict or not re.fullmatch("[A-Za-z0-9_-]{43}",key):
                return 400,None
            if action=="connect":
                if not self.code or not hmac.compare_digest(self.code,key):return 403,None
                self.code=None
                self.session=secrets.token_urlsafe(32)
                self.last=time.monotonic()
                return 200,dict(key=self.session)
            if not self.session or not hmac.compare_digest(self.session,key):return 403,None
            if action=="close_panel":
                self.finishing=True
                self.session=None
                return 200,dict(ok=True)
            if action=="ping":
                self.last=time.monotonic()
                return 200,dict(ok=True)
            if action not in ACTIONS:return 403,None
            try:
                data=self.engine.request(action,args)
                if action=="home" and self.initial is not None:data["initial_follow"]=self.initial
                return 200,data
            except (Exception,SystemExit) as exc:
                return 422,dict(error=A.public_error(exc))
            finally:self.last=time.monotonic()

class Endpoint(BaseHTTPRequestHandler):
    timeout=5
    server_version="MiningPanel"
    sys_version=""
    def log_message(self,*args):pass
    def send_error(self,code,*args):self.answer(code)
    def answer(self,code,data=None):
        html=isinstance(data,bytes)
        body=data if html else A.encode(data if data is not None else {}).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type",("text/html" if html else "application/json")+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Cross-Origin-Opener-Policy","same-origin")
        self.send_header("Connection","close")
        self.end_headers()
        self.close_connection=True
        if self.command!="HEAD":self.wfile.write(body)

    def only(self,k):return (self.headers.get_all(k) or [])
    def do_GET(self):
        if self.only("Host")!=[self.server.host] or self.path!="/":return self.answer(404)
        self.answer(200,self.server.html)
    def reject(self,code):
        # Closing a socket with an unread POST body can make Winsock discard
        # even a complete 403/413. Reject first, then discard a bounded amount.
        # No rejected content may reach the JSON decoder or command dispatcher.
        self.answer(code)
        lengths=self.only("Content-Length")
        if self.only("Transfer-Encoding") or len(lengths)!=1 or not re.fullmatch("[0-9]{1,6}",lengths[0]):
            return
        size=int(lengths[0])
        if size>131072:return
        deadline=time.monotonic()+.25
        try:
            while size>0:
                remaining=deadline-time.monotonic()
                if remaining<=0:break
                self.connection.settimeout(remaining)
                part=self.rfile.read1(min(size,16384))
                if not part:break
                size-=len(part)
        except OSError:
            pass

    def do_POST(self):
        if self.path!="/panel" or self.only("Host")!=[self.server.host] or self.only("Origin")!=[self.server.origin]:
            return self.reject(403)
        if self.only("Sec-Fetch-Site") not in ([],["same-origin"]) or self.only("Transfer-Encoding"):
            return self.reject(403)
        if self.only("Content-Type")!=["application/json"] or len(self.only("X-Mining-Panel"))!=1:
            return self.reject(403)
        lengths=self.only("Content-Length")
        if len(lengths)!=1 or not re.fullmatch("[0-9]{1,6}",lengths[0]) or int(lengths[0])>98304:
            return self.reject(413)
        try:
            raw=self.rfile.read(int(lengths[0]))
            if len(raw)!=int(lengths[0]):return self.answer(400)
            data=A.decode(raw.decode("utf8"))
        except (Exception,SystemExit):return self.answer(400)
        code,reply=self.server.command(self.headers["X-Mining-Panel"],data)
        self.answer(code,reply)

def main():
    opt=argparse.ArgumentParser(description="按需开启一个临时的 Codex 本机侧栏。不要分享打开链接。")
    opt.add_argument("--workspace",type=Path,default=A.DEFAULT)
    opt.add_argument("--detach",action="store_true",help="隐藏窗口，输出一次性本机链接后返回。")
    opening=opt.add_mutually_exclusive_group()
    opening.add_argument("--follow",help="只读定位指定的云岫教学会话，不自动开启监听。")
    opening.add_argument("--live",help="仅打开指定联动草稿，不自动连接原生软件。")
    opt.add_argument("--airway",type=int,help="要定位的井巷编号，默认 88。")
    args=opt.parse_args()
    requested=args.live if args.live is not None else args.follow
    try:initial=follow_target(requested,args.airway)
    except (ValueError,TypeError):opt.error("请检查 --follow 会话名和 --airway 实体井巷号。")
    if args.detach:
        if os.name!="nt":opt.error("--detach 只用于 Windows")
        process=subprocess.Popen([sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),
             "--workspace",str(args.workspace.resolve())]+([("--live=" if args.live is not None else "--follow=")+initial["session"],"--airway",str(initial["airway_id"])] if initial else []),
             cwd=HERE,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
             stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,close_fds=True)
        with process.stdout as stream:link=stream.readline(256).decode("ascii").strip()
        if not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}/#[A-Za-z0-9_-]{43}",link):
            raise SystemExit("未能建立临时面板。请核对工作目录或改用桌面版。")
        print(link,flush=True)
        return
    panel=Panel(args.workspace,follow=requested,airway=args.airway,live=args.live is not None)
    print(panel.origin+"/#"+panel.code,flush=True)
    panel.run_panel()

if __name__=="__main__":main()
