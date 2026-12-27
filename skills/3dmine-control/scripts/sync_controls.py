"""Typed, reversible changes to passive controls on the shared ventilation graph."""
from __future__ import annotations

import mine_link as L
from mine_link import need
import sync_model as M

LIMIT = 48


def schemas(a,pin,sha,axis):
    fields = dict(airway_id=axis,kind=a.string("设施类型或拆除",12,
        enum=["door","stopping","regulator","curtain","remove"]),
        state=a.string("与类型对应的通风状态",12,enum=[
            "open","closed","sealed","leaky","throttled","raised","lowered"]),
        position=dict(type="number",exclusiveMinimum=0,exclusiveMaximum=1,
                      description="从风路设计起点量起的位置比例。"),
        resistance_ns2_m8=dict(type="number",minimum=0,exclusiveMaximum=1e9,
                               description="双向等效附加风阻 N·s²/m⁸。完全密闭、全开、掀起填 0。"),
        basis=a.string("资料来源、工况或明确的教学假设。",96))
    changes=dict(type="array",minItems=1,maxItems=LIMIT,items=dict(type="object",
        properties=fields,required=["airway_id","kind"],additionalProperties=False))
    return {"sync_live_controls":a.tool("试算或修改通风设施",
        "先用 preview 试算一批设施，全网按同一边界对照。apply 须带同一组 changes 和返回的 preview_sha256。"
        "每条实际风路一处。风门 door 用 open/closed，密闭 stopping 用 sealed/leaky，"
        "调节风窗 regulator 用 open/throttled，风帘 curtain 用 raised/lowered。"
        "设置时给齐六个字段，拆除只给 airway_id 和 kind=remove。仅修改草稿，不控制现场设备或执行 F5。",
        dict(pin,mode=a.string("先预览再写入",7,enum=["preview","apply"]),
             changes=changes,preview_sha256=sha),list(pin)+["mode","changes"],writes=True)}


def _solution(vent,spec):
    vent.validate(spec,solve=True)
    result=vent._script("solve-network").solve(spec)
    values={e["id"]:e["flow_m3s"] for e in result["airways"]}
    M.check_observation(spec,values)
    return values,{k:result[k] for k in ("sweeps","max_flow_residual_m3s","max_passive_cycle_residual_pa")}


def _preview(room,spec,changes):
    need(room.base["kind"]=="network","请先将井巷补成含边界的风网，再布置设施。")
    need(type(changes) is list and 1<=len(changes)<=LIMIT, f"每批请修改 1～{LIMIT} 处通风设施。")
    vent=L.mod("vent_bridge")
    vc=vent.VC
    edges=M.ways(spec)
    patch={}
    ids=set()
    for c in changes:
        need(type(c) is dict and type(c.get("airway_id")) is int and c["airway_id"] in edges,
             "设施需指定本模型内的风路编号。")
        i=c["airway_id"]
        need(i not in ids,f"V{i:03d} 在本批出现两次。每条风路只能放置一处设施。")
        need(i not in room.external and "fixed_flow_m3s" not in edges[i],
             f"V{i:03d} 为计算边界，不能设置通风设施。")
        ids.add(i)
        item={k:v for k,v in c.items() if k!="airway_id"}
        if item.get("kind")=="remove":
            need(item.keys()=={"kind"} and "control" in edges[i],f"V{i:03d} 无设施可拆或携带多余字段。")
            item=None
        else:
            vc.validate(item)
        if not M.same(edges[i].get("control"),item):
            patch[f"edge:{i}:control"]=item
    need(patch,"设施与当前草稿完全相同。")
    updated=room.patch(spec,patch)
    q0,check0=_solution(vent,spec)
    q1,check1=_solution(vent,updated)
    points=M.xyz(spec)
    def control(edge,flow):
        if "control" in edge:
            return vc.summary(edge,points[edge["from"]],points[edge["to"]],flow)
    def flow(i):
        return dict(airway_id=i,name=edges[i]["name"],before_m3s=q0[i],after_m3s=q1[i],
                    delta_m3s=q1[i]-q0[i],direction_changed=q0[i]*q1[i]<0 and
                    min(abs(q0[i]),abs(q1[i]))>1e-7)
    other=sorted((i for i in q1 if i not in ids and abs(q1[i]-q0[i])>1.e-7),
                 key=lambda i:(-abs(q1[i]-q0[i]),i))
    new=M.ways(updated)
    detail=[dict(flow(i),before=control(edges[i],q0[i]),after=control(new[i],q1[i])) for i in sorted(ids)]
    return patch,dict(rows=detail,affected_elsewhere=len(other),largest=[flow(i) for i in other[:8]],
                      airways=len(edges),control_count=sum("control" in e for e in new.values()),
                      before_check=check0,after_check=check1,flow_source="independent",
                      basis="两次独立试算均采用当前风网边界。正负号按设计方向，完全密闭无通流。"
                            "风窗仅计等效附加风阻。实施与实际选型须另行复核。")


def exchange(room,args,*,tool):
    keys={"session","revision","live_revision","mode","changes"}
    mode=args.get("mode")
    need(mode in ("preview","apply") and args.keys()==(keys if mode=="preview" else keys|{"preview_sha256"}),
         "请先预览。应用时带回相同的修改和预览摘要。")
    state,spec=room.snapshot(verify=True)
    head=state["live_revision"]
    need(args["live_revision"]==head,"草稿已更新，请重新预览设施。")
    delta,summary=_preview(room,spec,args["changes"])
    ticket=M.digest(["vent-controls/1",room.name,room.revision,head,args["changes"],summary])
    if mode=="apply":
        need(ticket==args["preview_sha256"],"设施、依据或试算结果已经变化，请重新预览。")
        pair=room.edit(head,actor="facilities",native=delta)
        result=room.describe(pair,include=not tool)
    else:
        need(room.snapshot()[0]["live_revision"]==head,"试算期间草稿已更新，请重新预览。")
        result=dict(ok=True,session=room.name,revision=room.revision,live_revision=head,
                    seq=state["seq"],native_solver_verified=False,production_approval=False)
    return dict(result,applied=mode=="apply",preview_sha256=ticket,preview=summary)
