"""Read-only, design-oriented flow overlays for an acknowledged editor save."""
from __future__ import annotations

import csv
import io
import math

import mine_link as L
from mine_link import need
import native_geometry as G
import sync_model as M
import sync_native_files as F
import sync_live_flows as Q
import sync_flow_report as report

SCHEMA="mine-saved-flow-map/1"
EPS=1.e-7
COLORS={"ZERO":(188,197,202),"SEALED":(243,94,92),
        "FWD":(19,190,161),"REV":(183,144,249),
        "UP":(255,153,112),"DN":(41,198,255),"EQ":(93,125,146)}


def overlay(pair,spec,data):
    """Keep design endpoints for identity. No file paths or executable content."""
    need(data["status"]=="compared" and data["file_checks_passed"]
         and data["flow_axis"]=="design" and 0<=data["max_abs_delta_m3s"]<=data["flow_tolerance_m3s"],
         "存档尚未通过独立核对，暂不能上图。")
    net=M.ways(spec)
    need(0<len(net)==data["total"]==len(data["rows"])<=250
         and [r["id"] for r in data["rows"]]==sorted(net),"风量上图需要完整且不重复的风路。")
    values=[]
    reference=data.get("reference")
    for row in data["rows"]:
        i=row["id"]
        edge=net[i]
        control=edge.get("control") or {}
        need(all(row.get(k)==control.get(k) for k in ("kind","state","door_type")),
             "存档设施、门型或开闭状态与本版风路不符。")
        q=row["saved_m3s"]
        base=row.get("reference_m3s")
        need(type(i) is int and edge["from"]==row["start"] and edge["to"]==row["end"]
             and M.finite(q) and (M.finite(base) if reference else base is None)
             and ((edge.get("control") or {}).get("state")!="sealed" or q==0),
             "存档风量、点号或密闭状态不匹配。")
        values.append([i,row["start"],row["end"],q,base])
    header={k:data[k] for k in ("version","token","head","live_revision","received","sha256","flow_sha256")}
    return dict(header,schema=SCHEMA,session=pair.room.name,revision=pair.room.revision,flow_axis="design",
                threshold_m3s=Q.CHANGE_EPS,reference=reference or None,values=values,
                native_solver_verified=False,native_window_write=False,production_approval=False)


def _symbol(q,ref,sealed):
    if sealed:
        need(q==0,"完全密闭风量应为零。")
        return "SEALED","SEALED"
    direction="ZERO" if abs(q)<=EPS else "FWD" if q>0 else "REV"
    if ref is None:
        return direction,direction
    change=abs(q)-abs(ref)
    return direction,"UP" if change>Q.CHANGE_EPS else "DN" if change < -Q.CHANGE_EPS else "EQ"


def _point(center,along,*axes):
    return tuple(round(c+sum(length*axis[k] for length,axis in (along,*axes)),9) for k,c in enumerate(center))


def _glyph(a,b,u,v,side,direction,fraction):
    """Arrow in two planes, centred on the axis. For zero flow use a ring."""
    length=math.dist(a,b)
    need(length>1.e-5,"轴线过短，无法标注风向。")
    tangent=tuple((y-x)/length for x,y in zip(a,b))
    longitudinal=min(length*.105,max(2.,side*1.15))
    radius=min(length*.055,max(.6,side*.32))
    center=tuple(x+(y-x)*fraction for x,y in zip(a,b))
    if direction in ("SEALED","ZERO"):
        for axis in (u,v):
            points=[_point(center,(s*radius,tangent),(t*radius,axis))
                    for s,t in ((1,0),(0,1),(-1,0),(0,-1),(1,0))]
            yield tuple(points)
        return
    sign=1 if direction=="FWD" else -1
    tip=_point(center,(sign*longitudinal/2,tangent))
    for axis in (u,v):
        ends=[_point(center,(-sign*longitudinal/2,tangent),(scale*radius,axis)) for scale in (-1,1)]
        yield ends[0],tip,ends[1]


def drawing(pair,spec,data):
    """Produce an independent H view, never a replacement for Axis or View."""
    room=pair.room
    overlay(pair,spec,data)
    external=set(room.external)
    net=M.ways(spec)
    pts=M.xyz(spec)
    doc,_,_=M._geometry(room.seed,room.base,spec)
    segments={int(seg["route"][1:]):seg for seg in doc["segments"]}
    need(set(segments)==set(net) and len(segments)==len(doc["segments"])
         and external<set(net),"风路与井巷位置不一致。")
    lines=[]
    layers={}
    F._markers(room,doc,spec,lines,layers,external)
    controls=len(layers)
    need(controls==len(data["control_ids"]),"设施位置不完整。")
    buf=io.StringIO(newline="")
    out=csv.writer(buf)
    out.writerow(["风路","设计起点","设计终点","上图","图层","符号","配色","存档 m³/s","参照 m³/s",
                  "风量大小变化 m³/s","设施","状态","设计轴设施位置","设计轴标记位置"])
    records=[]
    for r in data["rows"]:
        i=r["id"]
        q=r["saved_m3s"]
        prev=r.get("reference_m3s")
        c=net[i].get("control") or {}
        u,v=r["start"],r["end"]
        a,b=pts[u],pts[v]
        d,color=_symbol(q,prev,r["state"]=="sealed")
        fraction=layer=None
        if i not in external:
            segment=segments[i]
            need(M.same(segment["start"],a) and M.same(segment["end"],b),"流向图轴线端点不符。")
            fraction=.50
            if c and abs(c["position"]-.50)<.19:
                fraction=.77 if c["position"]<=.50 else .23
            amount=f"{abs(q):.6f}".replace(".","p")
            layer=G._check_layer(f"Q_V{i:03}_{d}_{amount}"+(f"_{color}" if prev is not None and d!=color else ""))
            need(layer not in layers and len(layers)<1000,"流向图层名称或数量有误。")
            layers[layer]=COLORS[color]
            lines.append(G.String(layer,(tuple(a),tuple(b))))
            for path in _glyph(a,b,segment["u_axis"],segment["v_axis"],min(net[i]["width"],net[i]["height"]),d,fraction):
                lines.append(G.String(layer,path))
        record=dict(id=i,from_node=u,to_node=v,start_m=a,end_m=b,layer=layer,direction=d,
                    color=color,fraction=fraction,saved_m3s=q,reference_m3s=prev,control=c or None)
        records.append(record)
        out.writerow([report._cell(value) for value in (
            f"V{i:03}",u,v,"是" if layer else "仅计算边界",layer,d,color,q,prev,r.get("magnitude_change_m3s"),
            report.facility_name(r["kind"],c.get("door_type")),report.STATES.get(r["state"]),c.get("position"),fraction)])
    total=len(net)-len(external)
    need(len(layers)==total+controls,"风量图层不完整。")
    export=G._render(G.Model(lines,[],layers,[]))
    project=export[G.cab.PROJECT]
    check=G.cab.unpack(project)
    need(G.cab.MESHES not in check and check[G.cab.STRINGS]==export[G.cab.STRINGS]
         and G._read_strings(check[G.cab.STRINGS])==lines,"流向图解包复读未通过。")
    index=dict(schema="mine-flow-drawing/1",design_axis=True,source_sha256=data["sha256"],
               flow_sha256=data["flow_sha256"],live_revision=data["live_revision"],
               total=len(net),physical=total,controls=controls,excluded_boundaries=sorted(external),
               threshold_m3s=Q.CHANGE_EPS,zero_tolerance_m3s=EPS,records=records,
               teaching_only=True,native_solver_verified=False,production_approval=False)
    colors=("按风量绝对值相对参照的变化上色。UP 橙色增加，DN 蓝色减少，EQ 灰蓝色为变化不超过 0.0001 m³/s。"
            if data.get("reference") else "未设参照。正向为青绿，反向为紫色，近零为灰色。")
    guide=(
        f"3DMine 流向图    第 {data['version']} 组    累计接收 {data['received']} 次\n\n"
        "在 3DMine 中单独打开 Flow.3dp。Flow.3ds 是同一份线图，只需选用一种。图中不带实体，体积与净空请查看对应 View 工程。\n"
        f"存档共 {len(net)} 条风路，图上 {total} 条物理井巷、{controls} 处设施。{len(external)} 条计算边界只列在索引中。\n"
        "Q_V 后是风路号。轴线端点保留设计顺序。FWD 箭头沿设计方向，REV 箭头反向。ZERO 表示绝对值不超过 0.0000001 m³/s。"
        "SEALED 为完全密闭，红色，风量必须为零。近零和密闭均以菱形代替箭头。数值取绝对值，p 代表小数点，按六位小数显示。精确带符号值见流向索引。\n"
        f"{colors}标记位置仅用于读图，设施仍按设计轴上的原位置表示。\n"
        "这是已接收教学存档的独立查看图。请勿替换联动副本，也不要据此判定 F5、收敛或实际工程状态。\n")
    return {"Flow.3dp":project,"Flow.3ds":export[G.cab.STRINGS],
            "流向索引.csv":buf.getvalue().encode("utf-8-sig"),"流向索引.json":report._json(index),
            "流向图说明.txt":guide.replace("\n","\r\n").encode("utf-8-sig")},index
