"""Typed, reversible changes to passive controls on the shared ventilation graph."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import mine_link as L
from mine_link import need
import sync_model as M

LIMIT = 48


def schemas(a,pin,sha,axis):
    fields = dict(airway_id=axis,kind=a.string("设施类型或拆除",12,
        enum=["door","stopping","regulator","curtain","remove"]),
        door_type=a.string("仅风门可填。ordinary 普通风门、automatic 自动风门、regulating 调节风门。"
                           "省略保留原门型，unknown 清除记录。门型不参与求解。",10,
                           enum=["ordinary","automatic","regulating","unknown"]),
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
        "设置时给齐六个必填字段。风门可另记 door_type，未记录时门型待核，不能由开关或风阻推断。"
        "拆除只给 airway_id 和 kind=remove。仅修改草稿，不控制现场设备或执行 F5。"
        "西翼教学练习用 mode=lesson 和 lesson=V01、V02 或 V03，只读核对当前草稿，省略 changes 与预览摘要。",
        dict(pin,mode=a.string("核对练习或先预览再写入",7,enum=["lesson","preview","apply"]),
             lesson=a.string("西翼设施练习",3,enum=["V01","V02","V03"]),
             changes=changes,preview_sha256=sha),list(pin)+["mode"],writes=True)}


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
        previous=edges[i].get("control")
        if item.get("kind")=="remove":
            need(item.keys()=={"kind"} and "control" in edges[i],f"V{i:03d} 无设施可拆或携带多余字段。")
            item=None
        else:
            if item.get("kind")=="door":
                # Keep old clients lossless. The explicit clear token belongs
                # only to changes, never the model, summaries or undo history.
                if item.get("door_type")=="unknown":
                    del item["door_type"]
                elif "door_type" not in item and previous and previous["kind"]=="door" and "door_type" in previous:
                    item["door_type"]=previous["door_type"]
            vc.validate(item)
        if not M.same(previous,item):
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
    summary=dict(rows=detail,affected_elsewhere=len(other),largest=[flow(i) for i in other[:8]],
                      airways=len(edges),control_count=sum("control" in e for e in new.values()),
                      before_check=check0,after_check=check1,flow_source="independent",
                      basis="两次独立试算均采用当前风网边界。正负号按设计方向，完全密闭无通流。"
                            "门型仅作记录，不改变试算。风窗仅计等效附加风阻。实施与实际选型须另行复核。")
    # Carry the full signed solution to the viewport. The ranking is intentionally
    # partial and cannot be used to infer unchanged flows on unlisted branches.
    trial=dict(rates=[[i,q1[i]] for i in sorted(q1)],baseline=[[i,q0[i]] for i in sorted(q0)],
               controls=[control(new[i],q1[i]) for i in sorted(q1) if "control" in new[i]])
    return patch,summary,trial


# Native references are sanitized, signed by design direction and indexed by airway UID.
# Compute the student's answers independently. Never fill their Q fields from the reference.
LESSON_DIGEST = "4f64248417adf41de15c8727e22444428d61b6723853b07ac7de10a3f9992ed2"


def _west_controls():
    data=json.loads(Path(__file__).with_name("west_controls.json").read_bytes())
    need(M.digest(data)==LESSON_DIGEST,"风路练习参照已变化，请核对软件版本。")
    base=M.training("yunxiu_air")
    west=M.patch(base,base["spec"],{"node:T21":[-231,40,841.635],"node:J2":[-187,40,842.295],
                                    "edge:88:width":5.6})
    need(M.digest(west)==data["baseline_sha256"],"西翼练习基准已更新，请核对软件版本。")
    return west,data["lessons"]


def _without_controls(spec):
    neutral=deepcopy(spec)
    for e in neutral["airways"]:
        e.pop("control",None)
    return neutral


def grade_saves(room,spec,reference,report):
    """V04 grades two explicitly compared saves, not an assumed native run."""
    need(room.control_lesson and reference and report.get("change"),
         "请从西翼 V02 存档记下参照，保持连接，完成 V03 后核对 V04。")
    west,lessons=_west_controls()
    _,before,saved=reference
    need(_without_controls(spec)==west==_without_controls(before),
         "请在西翼调坡加宽练习中操作，保留几何、边界和摩擦系数。")
    current={r["id"]:r["saved_m3s"] for r in report["rows"]}
    def conditions(model,key):
        expect={c["airway_id"]:c for c in lessons[key]["expected"]}
        present={e["id"]:e["control"] for e in model["airways"] if "control" in e}
        return present.keys()==expect.keys() and all(
            M.same(c[k],expect[i][k]) if k in ("position","resistance_ns2_m8") else c[k]==expect[i][k]
            for i,c in present.items() for k in ("kind","state","position","resistance_ns2_m8"))
    def residual(rates,key):
        target={int(k):v for k,v in lessons[key]["native_m3s"].items()}
        need(len(target)==199 and rates.keys()==target.keys(),"西翼练习风路不完整。")
        return max(abs(rates[i]-target[i])for i in rates)
    err0,err1=residual(saved,"V02"),residual(current,"V03")
    change=report["change"]
    tolerance=1.e-4
    criteria=[
        ("参照为 V02 八态，V064 风门附加风阻 0.08",conditions(before,"V02")),
        ("当前为 V03，只改 V064 至 0.12",conditions(spec,"V03") and
         set(M.diff(before,spec))=={"edge:64:control"}),
        ("两组各 199 条存档风量与对应教学记录相符",max(err0,err1)<=tolerance),
        ("V074 两次完全密闭且风量为零",all((M.ways(s)[74].get("control") or {}).get("state")=="sealed"
              and abs(q[74])<=1.e-9 for s,q in ((spec,current),(before,saved)))),
        ("V088 设计方向均为负，风量大小减小",saved[88]<current[88]<0),
        ("按设计方向有 195 条超过变化阈值，未发生实际换向",change["count"]==195 and change["reversals"]==0
         and change["larger"]==161 and change["smaller"]==34 and change["threshold_m3s"]==tolerance)]
    count=sum(ok for _,ok in criteria)
    return dict(id="V04",title="两次存档的全网风量核对",correct=count,total=len(criteria),
                passed=count==len(criteria),rows=[dict(label=label,passed=ok)for label,ok in criteria],
                tolerance_m3s=tolerance,max_delta_m3s=[err0,err1],flow_sha256=report["flow_sha256"],
                native_solver_verified=False,production_approval=False,applied=False,
                note="只核对两次已保存的数值。没有执行 F5 或修改模型。")


def _lesson(room,args):
    need(args.keys()=={"session","revision","live_revision","mode","lesson"} and
         args["lesson"] in ("V01","V02","V03") and room.control_lesson,
         "设施练习须在西翼调坡加宽教学会话选 V01、V02 或 V03。")
    state,spec=room.snapshot(verify=True)
    head=state["live_revision"]
    need(args["live_revision"]==head,"草稿已更新，请重新核对本题。")
    west,lessons=_west_controls()
    # Permit harmless integer/float differences. No edited dimensions, k, coordinates or drivers.
    neutral=_without_controls(spec)
    need(neutral==west,"请另开「云岫 · 西翼调坡加宽」教学风网。练习只改设施，需保留原始几何、摩擦和边界。")
    sample=lessons[args["lesson"]]
    targets={c["airway_id"]:c for c in sample["expected"]}
    actual={e["id"]:e["control"] for e in spec["airways"] if "control" in e}
    vent=L.mod("vent_bridge")
    q,metrics=_solution(vent,spec)
    reference={int(k):v for k,v in sample["native_m3s"].items()}
    need(q.keys()==reference.keys() and len(q)==199,"全网练习的风路编号不完整。")
    errors={i:abs(value-reference[i]) for i,value in q.items()}
    worst=max(errors,key=errors.get)
    rows=[]
    for i,c in targets.items():
        found=actual.get(i)
        diff=[]
        if found is None:
            diff.append("未布置")
        else:
            if found["kind"]!=c["kind"]:diff.append("设施")
            if found["state"]!=c["state"]:diff.append("状态")
            if not M.same(found["position"],c["position"]):diff.append("位置")
            if not M.same(found["resistance_ns2_m8"],c["resistance_ns2_m8"]):diff.append("附加风阻")
        rows.append(dict(airway_id=i,target=c,label=vent.VC.caption(c),issues=diff,
                         flow_m3s=q[i],reference_m3s=reference[i]))
    extra=sorted(actual.keys()-targets.keys())
    count=sum(not x["issues"] for x in rows)
    tolerance=1.e-4
    passed=count==len(rows) and not extra and errors[worst]<=tolerance and q[74]==0
    compare=None
    if args["lesson"]=="V03":
        before=lessons["V02"]["native_m3s"]
        delta={i:abs(reference[i])-abs(before[str(i)]) for i in q}
        compare=dict(baseline="V02",initial=lessons["V02"]["expected"],
                     airway_id=64,before_m3s=before["64"],reference_m3s=reference[64],
                     current_m3s=q[64],abs_change_m3s=delta[64],
                     changed=sum(abs(d)>tolerance for d in delta.values()))
    need(room.snapshot()[0]["live_revision"]==head,"核对期间草稿已变化，请重试。")
    return dict(ok=True,applied=False,session=room.name,revision=room.revision,live_revision=head,
                seq=state["seq"],native_solver_verified=False,production_approval=False,
                lesson=dict(id=args["lesson"],title=sample["title"],passed=passed,rows=rows,
                            correct=count,total=len(rows),extra=extra,airways=len(q),metrics=metrics,
                            source_sha256=sample["source_sha256"],worst_id=worst,compare=compare,
                            max_delta_m3s=errors[worst],tolerance_m3s=tolerance,
                            basis="当前草稿独立试算与本题原生教学存档对照。本次没有执行 F5。"))


def exchange(room,args,*,tool):
    if args.get("mode")=="lesson":
        return _lesson(room,args)
    keys={"session","revision","live_revision","mode","changes"}
    mode=args.get("mode")
    need(mode in ("preview","apply") and args.keys()==(keys if mode=="preview" else keys|{"preview_sha256"}),
         "请先预览。应用时带回相同的修改和预览摘要。")
    state,spec=room.snapshot(verify=True)
    head=state["live_revision"]
    need(args["live_revision"]==head,"草稿已更新，请重新预览设施。")
    delta,summary,trial=_preview(room,spec,args["changes"])
    ticket=M.digest(["vent-controls/3",room.name,room.revision,head,args["changes"],summary,trial])
    if mode=="apply":
        need(ticket==args["preview_sha256"],"设施、依据或试算结果已经变化，请重新预览。")
        pair=room.edit(head,actor="facilities",native=delta)
        result=room.describe(pair,include=not tool)
    else:
        need(room.snapshot()[0]["live_revision"]==head,"试算期间草稿已更新，请重新预览。")
        result=dict(ok=True,session=room.name,revision=room.revision,live_revision=head,
                    seq=state["seq"],native_solver_verified=False,production_approval=False)
        if not tool:
            result["trial_map"]=trial
    return dict(result,applied=mode=="apply",preview_sha256=ticket,preview=summary)
