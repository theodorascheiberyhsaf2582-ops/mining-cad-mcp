"""Live desk and stdio API. All caller input is typed mine data, never a CAD command."""
from __future__ import annotations

import threading

import mine_link as L
from mine_link import need
import sync_live as R
import sync_native_live as N
import sync_live_selection as X


def schemas(a,pair,sha,axis,edits,reason):
    pin=dict(pair,live_revision=sha)
    fields = edits["items"]["properties"]
    names = [k for k in fields["field"]["enum"] if k!="length_m"]
    delta = dict(edits, items=dict(edits["items"], properties=dict(
        fields,field=dict(fields["field"],enum=names))))
    return {
        **X.schemas(a,pin,sha,axis),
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
        self.room = self.solid = None
        self.selections = X.Selections()

    def active(self):
        return bool(self.solid and self.solid.worker.is_alive())

    def close(self):
        with self.gate:
            if self.solid:
                self.solid.stop()

    def select(self, session, revision):
        if not self.room or (self.room.name,self.room.revision)!=(session,revision):
            need(not self.active(),"请先断开本窗口其他会话的原生联动。")
            self.room = R.Room(self.work,session,revision)
            self.solid = None
            self.selections = X.Selections()
        return self.room

    def native(self):
        return self.solid.info() if self.solid else {"phase":"off"}

    def connect(self, room, pin, mode, ticket):
        R._require_pin(pin)
        if mode=="stop":
            need(ticket is None,"停止联动无需冲突摘要。")
            self.close()
        else:
            need(room.snapshot(verify=True)[0]["live_revision"]==pin,"草稿已更新，请先核对。")
            if mode=="start":
                need(ticket is None and not self.active(),"此窗口已经有连接，或请求参数不符。")
                self.solid = N.Solid(room,pin,lease=180 if self.desktop else 120)
                self.solid.start()
            elif mode=="resume":
                need(ticket is None and self.solid and not self.active(),"没有可续接的原窗口，或连接仍在运行。")
                self.solid.resume(pin)
            else:
                need(mode in ("keep_draft","keep_native") and self.active(),"没有可处理的联动冲突。")
                self.solid.resolve(ticket,mode[5:])
        return dict(ok=True,solidcraft=self.native())

    def request(self,action,args,*,tool=False):
        with self.gate:
            req={"session","revision"}
            need(req<=args.keys(),"请先指定会话与发布版本。")
            room=self.select(args["session"],args["revision"])
            pin=args.get("live_revision")
            if action=="live_guide":
                need(args.keys()==req|{"live_revision","airway_id","endpoint"},"请选择目标风路与端点。")
                pair=room.snapshot(verify=True)
                need(pin==pair[0]["live_revision"],"联动草稿已变化，请重新核对。")
                return X.guide(room,pair,args["airway_id"],args["endpoint"])
            if action=="live_selection":
                need(tool,"原生读数只从明确的 MCP 核对工具接入。")
                return self.selections.exchange(room,args)
            if action=="live_solidcraft":
                need((tool or self.desktop) and req|{"live_revision","mode"}<=args.keys()
                     <=req|{"live_revision","mode","ticket"},"请在桌面工作台或本机 MCP 工具连接原生软件。")
                return self.connect(room,pin,args["mode"],args.get("ticket"))
            if action=="live_publish":
                need(req|{"live_revision","new_session"}<=args.keys()<=req|{"live_revision","new_session","reason"},
                     "请给出另建方案的名称。")
                if self.active():
                    status=self.native()
                    need(status["phase"]=="following" and status["live_revision"]==pin,
                         "原生副本还未跟上当前草稿，请先核对。")
                result=room.publish(pin,args["new_session"],args.get("reason",""))
                result.pop("model",None)
                return result
            if action=="live_state":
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
            out.update(solidcraft=self.native(),can_connect=bool(self.desktop or tool))
            return out
