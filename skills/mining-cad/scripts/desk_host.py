"""UTF-8 stdio worker. No web server, socket, or background service is installed."""
from __future__ import annotations
from pathlib import Path
import argparse
import base64
import contextlib
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desk_api as A

def serve(inside,outside,work):
    engine=A.Desk(work,desktop=True)
    try:
        page=A.html(desktop=True).encode()
        if len(page.decode("utf8").encode("utf-16-le"))>=2*1024*1024:raise ValueError("工作台页面超过桌面版上限。")
        outside.write(b"HTML "+base64.b64encode(page)+b"\n")
        outside.flush()
        while line:=inside.readline(1048577):
            if len(line)>1048576:break
            # Private WinForms heartbeat. WebView messages are always JSON.
            # Renew only an existing listener while the owner is in the tray.
            if line==b"FILES\n":
                phase=engine.live.file_status()["phase"]
                outside.write(b"FILES "+phase.encode("ascii")+b"\n")
                outside.flush()
                continue
            ident=None
            try:
                packet=A.decode(line)
                ident=packet.get("id")
                A.need(type(ident)==int and 0<=ident<=2**53-1,"请求编号无效。")
                result=engine.request(packet["action"],packet.get("args",{}))
                response=A.encode(dict(id=ident,ok=True,data=result))
            except (Exception,SystemExit) as exc:
                response=A.encode(dict(id=ident,ok=False,error=A.public_error(exc)))
            outside.write(response.encode("utf8",errors="backslashreplace")+b"\n")
            outside.flush()
    finally:engine.close()

def start(tool):
    if tool in ("link","suite"):
        import link_ui
        link_ui.main(suite=tool=="suite")
    elif tool=="project":
        import project_ui
        project_ui.main()
    elif tool=="practice":
        import practice,practice_ui
        practice_ui.main(practice.DEF_HOME,"P12",practice.LOCAL)

def main():
    parser=argparse.ArgumentParser(description="矿山模型工作台 · 本地进程")
    parser.add_argument("--workspace",type=Path,default=A.DEFAULT)
    parser.add_argument("--launch",choices=["project","practice","link","suite"])
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if args.launch:return start(args.launch)
    if args.check:
        desk=A.Desk(args.workspace)
        try:
            assert len(desk.request("preview",{})["model"]["segments"])==12
            uri,page=A.resource()
            assert "{{desk." not in page and "window.THREE" in page
            print(A.encode(dict(ok=True,version=A.VERSION,resource=uri,bytes=len(page.encode()))))
        finally:desk.close()
        return
    out=sys.stdout.buffer
    try:
        with contextlib.redirect_stdout(None):
            serve(sys.stdin.buffer,out,args.workspace)
    except BrokenPipeError:pass

if __name__=="__main__":main()
