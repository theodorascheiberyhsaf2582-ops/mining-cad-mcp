"""Live desk and stdio API. All caller input is typed mine data, never a CAD command."""
from __future__ import annotations

import os
import threading
from contextlib import nullcontext

import mine_link as L
from mine_link import need
import sync_live as R
import sync_native_live as N
import sync_live_selection as X
import sync_live_joint as J
import sync_live_files as B
import sync_controls as Facilities


def schemas(a,pair,sha,axis,edits,reason):
    pin=dict(pair,live_revision=sha)
    fields = edits["items"]["properties"]
    names = [k for k in fields["field"]["enum"] if k!="length_m"]
    delta = dict(edits, items=dict(edits["items"], properties=dict(
        fields,field=dict(fields["field"],enum=names))))
    return {
        **X.schemas(a,pin,sha,axis),
        **J.schemas(a,pin,sha,axis),
        **B.schemas(a,pin,sha,axis),
        **Facilities.schemas(a,pin,sha,axis),
        "sync_live_state":a.tool("查看即时联动草稿",
            "核对会话与发布版，返回共享草稿、最近变动和本连接的原生状态。带 airway_id 看单段。"
            "可用 since=live_revision 只查更新。改动后不沿用存档风量。",
            dict(pair,airway_id=axis,since=sha),list(pair)),
        "sync_live_edit":a.tool("修改即时联动草稿",
            "按项目与草稿摘要修改风路的端点、宽高或摩擦系数。联动中的原生副本会跟随，不改已发布版本。",
            dict(pin,changes=delta),list(pin)+["changes"],writes=True),
        "sync_live_undo":a.tool("撤回上次联动修改",
            "撤回指定联动草稿的最后一步。当前连接的参数化副本也会跟随。",
            pin,list(pin),writes=True),
        "sync_live_publish":a.tool("将联动草稿另建方案",
            "以新会话保留当前草稿，重建工作副本。不继承旧存档风量。",
            dict(pin,new_session=a.NAME,reason=reason),list(pin)+["new_session"],writes=True),
        "sync_live_solidcraft":a.tool("连接或停止 SolidCraft 原生联动",
            "仅明确要求联动本机原生软件时使用。start 新建本轮专用桌面参数文档后连接官方 MCP。"
            "stop 停止跟随，不关闭软件。can_resume 时用 resume 复核同一进程和原标签并续接，不重新载入。"
            "发生冲突后用 keep_draft 或 keep_native 指定取值和 ticket。"
            "准备阶段只读，定期用 sync_live_state 查看，无心跳 120 秒暂停。",
            dict(pin,mode=a.string("连接方式",16,enum=["start","stop","resume","keep_draft","keep_native"]),
                 ticket=sha),list(pin)+["mode"],writes=True)
    }


class Hub:
    def __init__(self,work,desktop=False):
        self.work,self.desktop = work,desktop
        self.gate = threading.RLock()
        self.room = self.solid = self.files = self.files_review = None
        self.selections = X.Selections()
        self.joint = J.Joint()

    def active(self):
        return self.solid_active() or bool(self.files and self.files.active())

    def solid_active(self):
        return bool(self.solid and self.solid.worker.is_alive())

    def close(self):
        with self.gate:
            try:
                if self.files:
                    self.files.stop()
            finally:
                if self.solid:
                    self.solid.stop()

    def select(self, session, revision):
        if not self.room or (self.room.name,self.room.revision)!=(session,revision):
            need(not self.active(),"请先断开本窗口其他会话的原生联动。")
            self.room = R.Room(self.work,session,revision)
            self.solid = self.files = self.files_review = None
            self.selections = X.Selections()
            self.joint = J.Joint()
        return self.room

    def native(self):
        return self.solid.info() if self.solid else {"phase":"off"}

    def file_status(self):
        if self.files and self.files.active():
            return self.files.info()
        peer=B.observe(self.room)
        if peer and peer["elsewhere"]:
            return peer
        current = self.files and self.files.pair.checkpoint.current()
        result = self.files.info() if current else (peer or {"phase":"off","active":False})
        if B.C.available(self.room):
            result["can_review"] = True
        return result

    def open_files(self, room, args):
        # The client supplies only a generation token, never a filesystem path.
        basic={"session","revision","token"}
        need(self.desktop and self.files and (args.keys()==basic or args.keys()==basic|{"edition","head"}),
             "仅本机桌面版能打开本轮同步目录。")
        latest=self.file_status().get("latest")
        if "edition" in args:
            n=args["edition"]
            need(latest and args["head"]==latest["token"] and type(n) is int
                 and 1<=n<=latest["version"],"请先核对原副本组号。")
            with self.files.publishing(latest["live_revision"]):
                editor=self.files.pair.copies[n*2-2]
                need(args["token"]==editor.token,"副本组号和批号不符。")
                folder=R.S.local(editor.path).parent
        else:
            need(latest and args["token"]==latest["token"],"同步批次已更新，请重新查看。")
            folder=R.S.local(room.work/latest["files"]["3dmine"]).parent
        need(folder.is_dir() and folder.parent==self.files.pair.home and
             folder.is_relative_to(room.folder) and folder.is_relative_to(room.work),
             "批次目录发生变化。")
        os.startfile(folder,"explore")
        return dict(ok=True)

    def connect_files(self, room, pin, mode, ticket, focus=()):
        R._require_pin(pin)
        need(mode in B.MODES, "后台联动方式无效。")
        need(not self.file_status().get("elsewhere"),"本会话的后台同步正在其他连接运行，请在原连接控制。")
        previous, self.files_review = self.files_review, None
        if mode=="stop":
            need(ticket is None, "停止时不传冲突摘要。")
            if self.files:
                self.files.stop()
        else:
            need(room.snapshot(verify=True)[0]["live_revision"]==pin, "草稿已更新，请先核对。")
            if mode in ("start","start_sites","resume","review","reconnect"):
                need(not (self.files and self.files.active()), "已有后台同步。")
                if mode == "reconnect":
                    R._require_pin(ticket)
                    need(ticket == previous, "请先在同一连接复核上组。")
                else:
                    need(ticket is None, "此操作不接收核对摘要。")
                if mode != "resume":
                    if mode=="start_sites":
                        need(B.F.P.available(room.snapshot()[1]), "尚无通风设施。请在联动中先预览并应用风门、密闭、风窗或风帘。")
                    service = B.Service(room,pin,lease=180 if self.desktop else 120,focus=focus,
                                        sites=mode=="start_sites")
                    if mode in ("review","reconnect"):
                        review = service.review()
                        if mode == "review":
                            self.files_review = review["ticket"]
                            return dict(ok=True, review=review, files=self.file_status())
                        need(ticket == review["ticket"], B.C.STALE)
                    L.mod("vent_bridge").template()
                    self.files = service
                need(self.files, "同一连接没有可续接的后台同步。")
                self.files.start(resume=mode=="resume")
            else:
                R._require_pin(ticket)
                need(self.files, "没有待处理的冲突。")
                self.files.resolve(ticket,mode[5:])
        return dict(ok=True,files=self.file_status())

    def connect(self, room, pin, mode, ticket):
        R._require_pin(pin)
        if mode=="stop":
            need(ticket is None,"停止联动无需冲突摘要。")
            if self.solid:
                self.solid.stop()
        else:
            need(room.snapshot(verify=True)[0]["live_revision"]==pin,"草稿已更新，请先核对。")
            if mode=="start":
                need(ticket is None and not self.solid_active(),"此窗口已经有连接，或请求参数不符。")
                self.solid = N.Solid(room,pin,lease=180 if self.desktop else 120)
                self.solid.start()
            elif mode=="resume":
                need(ticket is None and self.solid and not self.solid_active(),"没有可续接的原窗口，或连接仍在运行。")
                self.solid.resume(pin)
            else:
                need(mode in ("keep_draft","keep_native") and self.solid_active(),"没有可处理的联动冲突。")
                self.solid.resolve(ticket,mode[5:])
        return dict(ok=True,solidcraft=self.native())

    def request(self,action,args,*,tool=False):
        with self.gate:
            req={"session","revision"}
            need(req<=args.keys(),"请先指定会话与发布版本。")
            if action=="live_preview":
                need(not tool and args.keys()==req|{"live_revision","changes"},
                     "仅在工作台按当前草稿摘要预览一组改动。")
                room=self.select(args["session"],args["revision"])
                return room.preview(args["live_revision"],args["changes"])
            room=self.select(args["session"],args["revision"])
            pin=args.get("live_revision")
            if action=="live_files_folder":
                need(not tool, "仅从桌面版打开本轮目录。")
                return self.open_files(room,args)
            if action=="live_guide":
                need(args.keys()==req|{"live_revision","airway_id","endpoint"},"请选择目标风路与端点。")
                pair=room.snapshot(verify=True)
                need(pin==pair[0]["live_revision"],"联动草稿已变化，请重新核对。")
                guide = X.guide(room,pair,args["airway_id"],args["endpoint"])
                node = guide["mine"]["node"]
                guide["joint"] = J.capability(room.project(*pair)["segments"],node,R.M.xyz(pair[1])[node])
                return guide
            if action=="live_joint":
                need(tool, "共点实读只通过本机 MCP 工具提交。")
                return self.joint.exchange(room,args)
            if action=="live_selection":
                need(tool,"原生读数只从明确的 MCP 核对工具接入。")
                return self.selections.exchange(room,args)
            if action in ("live_solidcraft","live_files"):
                focus=[]
                if action=="live_files" and args.get("mode") in ("flows","mark_flow","clear_flow","export_flows","grade_flow","flow_map","export_map"):
                    required=req|{"live_revision","mode","edition"}
                    if args["mode"]!="flows":
                        required=required|{"ticket"}
                        R._require_pin(args.get("ticket"))
                    R._require_pin(pin)
                    complete={"export_flows":"exported","grade_flow":"lesson",
                              "flow_map":"map","export_map":"exported"}
                    allowed=required if args["mode"] in complete else required|{"offset","airway_id"}
                    need((tool or self.desktop) and required<=args.keys()<=allowed
                         and all(v is not None for v in args.values()) and self.files and self.files.active(),
                         "请在当前同步连接内按已接收过 VSM 的组号核对风量。")
                    values=self.files.flows(pin,args["edition"],args.get("offset"),args.get("airway_id"),
                                            mode=args["mode"],ticket=args.get("ticket"))
                    key=complete.get(args["mode"],"flows")
                    return {"ok":True,key:values,"files":self.file_status()}
                if action=="live_files" and args.get("mode")=="compare":
                    required=req|{"live_revision","mode","edition"}
                    R._require_pin(pin)
                    need((tool or self.desktop) and required<=args.keys()<=required|{"offset"}
                         and self.files and self.files.active(),"请在当前同步连接内按副本组号对照。")
                    comparison=self.files.compare(pin,args["edition"],args.get("offset",0))
                    return dict(ok=True,comparison=comparison,files=self.file_status())
                if action=="live_files" and {"airway_id","endpoint"} & args.keys():
                    args=args.copy()
                    i,endpoint=args.pop("airway_id",None),args.pop("endpoint",None)
                    need(args.get("mode") in ("start","start_sites") and type(i) is int and i in room.index and endpoint in ("start","end"),
                         "仅启动时可同时指定高亮风路和端点。")
                    node=room.index[i][endpoint+"_node"]
                    focus=[n for n,s in room.index.items() if node in (s["start_node"],s["end_node"])]
                need((tool or self.desktop) and req|{"live_revision","mode"}<=args.keys()
                     <=req|{"live_revision","mode","ticket"},"请在桌面工作台或本机 MCP 工具连接原生软件。")
                if action=="live_files":
                    return self.connect_files(room,pin,args["mode"],args.get("ticket"),focus)
                return self.connect(room,pin,args["mode"],args.get("ticket"))
            if action=="live_publish":
                need(req|{"live_revision","new_session"}<=args.keys()<=req|{"live_revision","new_session","reason"},
                     "请给出另建方案的名称。")
                if self.solid_active():
                    status=self.native()
                    need(status["phase"]=="following" and status["live_revision"]==pin,
                         "原生副本还未跟上当前草稿，请先核对。")
                peer=self.file_status()
                if peer.get("elsewhere"):
                    need(peer["phase"]=="following" and peer["live_revision"]==pin,
                         "另一连接的后台同步正在处理保存或冲突，请稍后核对。")
                guard=self.files.publishing(pin) if self.files and self.files.active() else nullcontext()
                with guard:
                    result=room.publish(pin,args["new_session"],args.get("reason",""))
                result.pop("model",None)
                return result
            if action=="live_controls":
                out=Facilities.exchange(room,args,tool=tool)
            elif action=="live_state":
                need(args.keys()<=req|{"since","airway_id","include"},"草稿查询参数无效。")
                out=room.describe(since=args.get("since"),airway_id=args.get("airway_id"),
                                  include=not tool and args.get("include",False))
            else:
                allowed=req|{"live_revision"}
                if action=="live_edit":
                    need(args.keys()==allowed|{"changes"},"需提供当前草稿摘要和一组改动。")
                    pair=room.edit(pin,actor="mcp" if tool else "desk",changes=args["changes"])
                else:
                    need(action in ("live_undo","live_reset") and args.keys()==allowed,"不支持的草稿操作。")
                    pair=room.edit(pin,actor=action[5:])
                out=room.describe(pair,include=not tool)
            out.update(solidcraft=self.native(),files=self.file_status(),can_connect=bool(self.desktop or tool),
                       joint=self.joint.status(room,out["live_revision"]))
            return out
