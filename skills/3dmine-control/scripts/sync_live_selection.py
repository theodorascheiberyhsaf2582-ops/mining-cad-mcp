"""Same-window selected-object exchange, without pretending to be a native event listener.

All observations come from the caller. There is no OS automation, command input, file
selection or trust in an unverified wind result. A connection-local anchor binds a
confirmed native selection to a specific draft. All coincident ends travel as one node.
"""
from __future__ import annotations

import math
import re
import time
import uuid
from copy import deepcopy

import sync_live as R
import sync_model as M
from mine_link import need

MODES = ("bind","review","accept","keep_draft","keep_native","release")
V_FIELDS = ("id","leaf","count","length","airway_id","index","name","start","end","width",
            "height","area","section","type","blockage","rotation","fill","parallel","editing")
LIMIT = 20


def schemas(a,pin,sha,axis):
    def obj(**props):
        return dict(type="object",properties=props,required=list(props),additionalProperties=False)
    def text(label):
        return a.string(label,160)
    num = dict(type="number")
    ix = dict(type="integer",minimum=0,maximum=2**52)
    xyz = dict(type="array",items=num,minItems=3,maxItems=3,description="东、北、高（米）。")
    window = dict(id=dict(ix,minimum=1),leaf=text("原生窗口文件名，不带目录。"))
    vent = obj(**window,count=ix,length=num,airway_id=axis,index=ix,name=text("风路名称"),
               start=text("入口名称"),end=text("出口名称"),width=num,height=num,area=num,
               section=text("风路断面形状"),type=text("巷道类型"),blockage=num,rotation=num,
               fill=num,parallel=ix,editing=a.flag("是否仍在属性编辑中。"))
    mine = obj(**window,node=text("要核对的共用节点编号"),axes=dict(type="array",minItems=1,
               maxItems=LIMIT,items=obj(airway_id=axis,start_m=xyz,end_m=xyz)))
    return {
        "sync_live_guide":a.tool("核对原生端点和断面",
            "列出单段在 3DMine 的共点清单、Ventsim 的矩形断面及本次基准。只读，不连接软件或读取屏幕。",
            dict(pin,airway_id=axis,endpoint=a.string("选择哪一端。",5,enum=["start","end"])),
            list(pin)+["airway_id","endpoint"]),
        "sync_live_selection":a.tool("所选线条或断面辅助往返",
            "需先在原生副本核对身份并独立复读两次。bind 绑定一致的当前选择，review 检查变化并列出待操作项。"
            "仅带本次 ticket 的 accept 或冲突取值修改草稿。原生编辑须在软件内执行并复读，工具本身不操作窗口。"
            "3DMine 按共点全部轴线填写，Ventsim 按唯一编号的单条已应用矩形属性填写。release 解除绑定。",
            dict(pin,app=a.string("原生程序。",8,enum=["ventsim","3dmine"]),
                 mode=a.string("操作。",16,enum=list(MODES)),ticket=sha,
                 readings=dict(type="array",minItems=2,maxItems=2,items=dict(anyOf=[vent,mine]))),
            list(pin)+["app","mode"],writes=True)
    }


def _point(pt):
    need(type(pt) is list and len(pt)==3 and all(M.finite(x) for x in pt),
         "需完整读取两个端点的东、北、高。")
    return [round(x,5) for x in pt]


def _roundtrip(value,places):
    return abs(value-round(value,places))<1e-9


def _label(value):
    return type(value) is str and 0<len(value)<=160 and value.strip()==value and value.isprintable()


def _envelope(record, app):
    need(type(record) is dict and type(record.get("id")) is int and 0<record["id"]<=2**52
         and _label(record.get("leaf")) and not re.search(r'[\\/:*?"<>|]',record["leaf"])
         and record["leaf"].lower().endswith((".3ds",".3dp") if app=="3dmine" else (".vsm",)),
         "窗口编号、文件名或软件类型无效。只接受当前副本的文件名。")


def _star(rows,node):
    return [r for r in rows if node in (r["start_node"],r["end_node"])]


def _axes(rows,node):
    star = _star(rows,node)
    need(0<len(star)<=LIMIT and all(s.get("role")!="external" for s in star),
         "只支持已核对的实体轴线共点，每个节点最多 20 根。请另核通风边界。")
    return [dict(airway_id=s["airway_id"],start_m=_point(s["start_m"]),end_m=_point(s["end_m"]),
                 end="start" if s["start_node"]==node else "end") for s in star]


def guide(room,pair,airway_id,endpoint):
    state,spec = pair
    need(type(airway_id) is int and airway_id in room.index and endpoint in ("start","end"),
         "请选择当前模型中的风路和起点或终点。")
    rows = room.project(state,spec)["segments"]
    row = next(s for s in rows if s["airway_id"]==airway_id)
    node = row[endpoint+"_node"]
    star = _star(rows,node)
    mine = 0<len(star)<=LIMIT and all(s.get("role")!="external" for s in star)
    dimensions = [row[k] for k in ("width_m","height_m")]
    vent = row.get("role")!="external" and all(_roundtrip(v,2) for v in dimensions)
    def xy(s):
        return sorted(tuple(_point(s[k])[:2]) for k in ("start_m","end_m"))
    projection = xy(row)
    peers = [dict(airway_id=s["airway_id"],z_m=s["start_m"][-1]) for s in rows
             if s["airway_id"]!=airway_id and xy(s)==projection]
    flipped = airway_id in (room.doc.get("saved_axes") or {}).get("reversed_airways",[])
    return dict(ok=True,session=room.name,revision=room.revision,live_revision=state["live_revision"],
        seq=state["seq"],airway_id=airway_id,endpoint=endpoint,mode="assisted",native_write=False,
        mine=dict(available=mine,same_plan=peers,node=node,axes=_axes(rows,node) if mine else [],count=len(star),
            instruction="编辑线对象 → 两端坐标，核齐全部共点后切换对象复读。" if mine
            else "该端包含通风边界或超出一次共点核对范围。"),
        ventsim=dict(available=vent,saved_reversed=flipped,airway_id=airway_id,name=row["airway_name"],start=row["start_node"],
            end=row["end_node"],length_m=row["length_m"],width_m=dimensions[0],height_m=dimensions[1],
            area_m2=row["vent_area_m2"],instruction="按唯一编号选择一条方形自定义断面。先应用，再退出输入框复读。"
            if vent else "通风边界或显示精度不足，请另建方案核对。"),
        production_approval=False,native_solver_verified=False)


def _mine(rows,record):
    need(record.keys()=={"id","leaf","node","axes"} and _label(record["node"])
         and type(record["axes"]) is list and 0<len(record["axes"])<=LIMIT,
         "请给出原生线条所在窗口、共点编号和全部相邻轴线。")
    node = record["node"]
    targets = _axes(rows,node)
    by_id = {s["airway_id"]:s for s in targets}
    seen = {}
    anchors = []
    for line in record["axes"]:
        need(type(line) is dict and line.keys()=={"airway_id","start_m","end_m"} and
             type(line["airway_id"]) is int and line["airway_id"] in by_id and line["airway_id"] not in seen,
             "3DMine 线条重复、改号或不是该共点的轴线。")
        i = line["airway_id"]
        target = by_id[i]
        end = target["end"]
        outside = target["end_m" if end=="start" else "start_m"]
        a,b = _point(line["start_m"]),_point(line["end_m"])
        need(a==line["start_m"] and b==line["end_m"] and a!=b and outside in (a,b),
             f"V{i:03d} 另一端、坐标精度或线方向无法核对。请重新选线，读取五位小数。")
        seen[i] = b if outside==a else a
        anchors.append((i,outside,"end" if outside==a else "start"))
    missing = sorted(by_id.keys()-seen.keys())
    need(not missing,"共点缺少 "+", ".join(f"V{i:03d}" for i in missing)+"，不接收单边改动。")
    value = next(iter(seen.values()))
    need(all(pt==value for pt in seen.values()),"相邻线的共点坐标不一致，未接收。请检查 "+
         "、".join(f"V{k:03d}" for k in sorted(seen))+" 并逐根重选复读。")
    # Matching, unordered lines in the same model cannot be attributed by screen position.
    for i,other,_ in anchors:
        current = by_id[i][by_id[i]["end"]+"_m"]
        for s in rows:
            if s["airway_id"]!=i:
                u,v = _point(s["start_m"]),_point(s["end_m"])
                need(not ((other==u and v in (current,value)) or (other==v and u in (current,value))),
                     f"V{i:03d} 与其他线两端坐标重合，无法唯一定位。")
    ident = [record["id"],record["leaf"],node,sorted(anchors)]
    return ident,{"node:"+node:value},[dict(airway_id=i,endpoint=side) for i,_,side in sorted(anchors)]


def _vent(rows,record):
    r = record
    need(r.keys()==set(V_FIELDS) and r["editing"] is False and
         all(type(r[k]) is int for k in ("count","index","airway_id","parallel")) and
         r["count"]==r["parallel"]==1 and 0<=r["index"]<len(rows) and
         r["section"]=="方形" and r["type"]=="自定义" and
         all(M.finite(r[k]) and r[k]==0 for k in ("blockage","rotation","fill")),
         "须单选一条无阻塞、旋转或充填的自定义方形风路。应用后退出编辑框再复读。")
    i = r["airway_id"]
    row = next((s for s in rows if s["airway_id"]==i),None)
    need(row and row.get("role")!="external" and all(_label(r[k]) for k in ("start","end","name"))
         and row["airway_name"]==r["name"] and
         {r["start"],r["end"]}=={row["start_node"],row["end_node"]},
         "所选风路的唯一编号、名称、两端或类型不符。请勿用编号索引代替唯一编号。")
    w,h = r["width"],r["height"]
    need(all(M.finite(r[k]) and r[k]>0 for k in ("width","height","length","area")) and
         all(_roundtrip(x,2) for x in (w,h,row["width_m"],row["height_m"])) and
         abs(r["area"]-w*h)<=.050001 and abs(r["length"]-row["length_m"])<=.050001,
         "显示精度、长度或断面积不符。应用断面后再核对，不把未提交的输入当结果。")
    ident = [r[k] for k in ("id","leaf","airway_id","index","name","start","end","length")]
    # Do not let rounding hide a simultaneous desk change to the end coordinates.
    ident += [row["start_m"],row["end_m"]]
    return ident,{f"edge:{i}:width":w,f"edge:{i}:height":h},[dict(airway_id=i)]


def _read(rows,app,samples):
    need(type(samples) is list and len(samples)==2,"请对同一选择独立复读两次。")
    obs = []
    for sample in samples:
        _envelope(sample,app)
        obs.append((_mine if app=="3dmine" else _vent)(rows,sample))
    need(obs[0]==obs[1] and samples[0]==samples[1],"两次原生读数不一致，未接收。请完成编辑后再核对。")
    return obs[0]


def _display(values,app):
    return {k:_point(v) if app=="3dmine" else round(v,2) for k,v in values.items()}


def _split(common,draft,native):
    add,send,conflict = {},{},{}
    for k,base in common.items():
        d,n = draft[k],native[k]
        if d==n:
            continue
        if d==base:
            add[k]=n
        elif n==base:
            send[k]=d
        else:
            conflict[k]=dict(field=M.describe(k),base=base,draft=d,native=n)
    return add,send,conflict


class Selections:
    """An aid for comparing two confirmed observations. No claims of trusted telemetry."""
    def __init__(self):
        self.links = {}

    def exchange(self,room,args):
        app,mode = args.get("app"),args.get("mode")
        need(app in ("3dmine","ventsim") and mode in MODES,"请选择受支持的原生核对方式。")
        confirm = mode in ("accept","keep_native","keep_draft")
        required = {"session","revision","live_revision","app","mode"}
        if mode!="release":
            required.add("readings")
        if confirm:
            required.add("ticket")
        need(args.keys()==required and args["session"]==room.name and args["revision"]==room.revision,
             "选择核对参数不全、会话不符或带有额外参数。")
        R._require_pin(args["live_revision"])
        result = dict(ok=True,app=app,mode="assisted",native_write=False,project_saved=False,
                      native_solver_verified=False,production_approval=False,session=room.name,revision=room.revision)
        if mode=="release":
            self.links.pop(app,None)
            return dict(result,phase="released")
        pair = state,spec = room.snapshot(verify=True)
        need(args["live_revision"]==state["live_revision"],"联动草稿已变化，请按最新版重新复读。")
        model = room.project(*pair)
        ident,obs,items = _read(model["segments"],app,args["readings"])
        fields = M.fields(spec)
        draft = _display({k:fields[k] for k in obs},app)
        source = self.links.get(app)
        result.update(live_revision=state["live_revision"],seq=state["seq"],objects=items)
        if mode=="bind":
            need(not source,"同一连接已有选择，请先 release 后再绑定。")
            need(draft==obs,"首次绑定须与当前草稿一致。请先核对副本与读数。")
            self.links[app]=dict(ident=ident,base=obs,nonce=uuid.uuid4().hex)
            return dict(result,phase="bound",matched=True,baseline=deepcopy(obs))
        need(source and source["ident"]==ident and obs.keys()==source["base"].keys(),
             "原生窗口、文件、选择、相邻端点或方向已变化。请核对后重新绑定。")
        add,send,conflict = _split(source["base"],draft,obs)
        proof = M.digest([source["nonce"],room.name,room.revision,state["live_revision"],
                          app,ident,source["base"],obs,add,send,conflict])
        if confirm:
            ticket = source.get("ticket")
            need(ticket and args["ticket"]==ticket[0] and proof==ticket[1]
                 and time.monotonic()<=ticket[2],"复核已过期、读数变化或缺少本次取值凭据。")
            need((bool(conflict) and mode!="accept") or
                 (not conflict and mode=="accept" and add),"请按复核结果选择取值。")
            if conflict:
                for k in conflict:
                    if mode=="keep_native":
                        add[k]=obs[k]
                    else:
                        send[k]=draft[k]
            if add:
                state,spec = room.edit(state["live_revision"],actor=app,native=add)
                result.update(seq=state["seq"],live_revision=state["live_revision"],
                              changed=state["events"][-1]["changed"],invalidates_saved=bool(state["delta"]))
            source.pop("ticket",None)
            source["base"] = obs
            return dict(result,phase="outgoing" if send else "matched",matched=not send,
                        accepted=add,outgoing=send,requires_readback=bool(send))
        source.pop("ticket",None)
        if add or conflict:
            if not conflict:
                # Check geometry before offering to accept a candidate.
                room.patch(spec,add)
            key = M.digest([proof,uuid.uuid4().hex])
            source["ticket"] = key,proof,time.monotonic()+180
            return dict(result,phase="conflict" if conflict else "incoming",matched=False,
                        incoming=add,outgoing=send,conflicts=conflict,ticket=key,expires_seconds=180)
        source["base"]=obs
        return dict(result,phase="outgoing" if send else "matched",matched=not send,
                    outgoing=send,requires_readback=bool(send))
