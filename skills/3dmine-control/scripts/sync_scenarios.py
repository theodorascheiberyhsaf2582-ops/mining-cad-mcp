"""Read-only change calculations and isolated alternatives for a versioned mine model."""
from __future__ import annotations

from contextlib import contextmanager
import math
import os
import shutil

import mine_link as L
from mine_link import need
import sync_model as M
import sync_store as S

# Keep independent flows and observed file quantities on separate axes.
FIELDS = {
    "start_m": ("起点", "m"), "end_m": ("终点", "m"), "length_m": ("轴长", "m"),
    "width_m": ("通风宽度", "m"), "height_m": ("通风高度", "m"),
    "mesh_area_m2": ("实体断面积", "m²"), "vent_area_m2": ("通风断面积", "m²"),
    "prism_m3": ("直棱柱体积", "m³"), "k_kg_m3": ("摩擦系数", "kg/m³"),
    "resistance": ("矩形参考风阻", "N·s²/m⁸"), "fixed_flow_m3s": ("固定风量", "m³/s"),
    "independent_m3s": ("独立试算", "m³/s"), "saved_m3s": ("VSM 存档", "m³/s"),
    "profile_change": ("断面轮廓或朝向", ""), "name": ("风路名", ""),
}
CONTROLS = {
    "control_kind": ("设施类型", ""), "control_state": ("设施状态", ""),
    "control_position": ("设施位置（自设计起点起算）", "比例"),
    "control_point_m": ("设施坐标", "m"),
    "control_resistance_ns2_m8": ("设施附加风阻", "N·s²/m⁸"),
}
JOINTS = {
    "start_cut_normal": ("起点接头法向量", ""), "end_cut_normal": ("终点接头法向量", ""),
}
MEASURES = {
    "gross_m3":("分段毛量", "m³"), "exclusive_m3":("独占空间", "m³"),
    "deduction_m3":("分摊扣减", "m³"), "allocated_m3":("分摊后体积", "m³")
}
NOTES = [
    "直棱柱按轴长乘断面积，未处理斜接和相交。所有几何量均未核支护、超欠挖及其他采空空间。",
    "参考风阻按矩形通风断面计算。报告中的等效通风宽高仅用于风网。",
    "独立试算与 VSM 存档分列，缺值不当成零。未确认本次原厂 F5、收敛或生产适用性。"
]


@contextmanager
def _current(work,session,revision,*,writing=False,wait=0):
    root=S.directory(work,S.ROOT,session)
    with S.locked(root,wait=wait):
        h=S._record(root)
        need(h["history"][-1]["sha256"]==revision,"会话版本已更新，请刷新后重试。")
        def stable():
            need(not os.path.lexists(root/S.MARK) and S.scan(root,h)==h["copies"] and S._record(root)==h,
                 "有未交接的保存或版本变化，请先核对工作副本。")
        stable()
        seed,base=S.source(root,h)
        need(h['source_sha256']==base['pin'] and h['source']==base['source'],"会话与原始来源不一致。")
        cache={}
        def fetch(number=None):
            top=len(h["history"])
            if number is None:number=top
            need(type(number)==int and 1<=number<=top,"版本超出本会话范围。")
            if number not in cache:
                for i in range(min(cache,default=top)-1,number,-1):
                    S.receipt(root,h,i)
                _,doc=S.version(root,h,number)
                entry=h["history"][number-1]
                tag=dict(session=root.name,no=number,revision=entry["sha256"],head=revision,
                         source_sha256=base["pin"],at=entry["at"],flow_source=doc["flow_source"])
                cache[number]=(tag,doc)
            return cache[number]
        fetch()
        yield seed,base,fetch,stable
        if not writing:stable()


def _rows(doc):
    edges=M.ways(doc["spec"])
    rows={s["airway_id"]:s for s in doc["segments"]}
    need(set(rows)==set(edges) and len(rows)==len(doc["segments"])<=250,"井巷与风路未一一对应。")
    for i,s in rows.items():
        edge=edges[i]
        need((s["start_node"],s["end_node"])==(edge["from"],edge["to"]),"封存模型的支路方向不符。")
    return rows


def _values(s):
    out={k:s[k] for k in FIELDS if k in s}
    out["name"]=s["airway_name"]
    out["resistance"]=s["k_kg_m3"]*s["length_m"]*2*(s["width_m"]+s["height_m"])/s["vent_area_m2"]**3
    return out


def _control_values(row):
    # Only compare design fields and the ENZ location. The basis may contain
    # private source names, and derived losses and flows are not settings.
    item=row.get("control")
    if not item:return dict.fromkeys(CONTROLS)
    name,_,states=L.mod("vent_bridge").VC.LABELS[item["kind"]]
    state=item["state"]
    return dict(control_kind=name,control_state=states[state],control_position=item["position"],
                control_point_m=item["point_m"],
                control_resistance_ns2_m8=None if state=="sealed" else item["resistance_ns2_m8"])


def _different(k,a,b):
    if a is None or b is None:return a is not b
    if k in ("start_m","end_m","control_point_m"):return not M.same(a,b)
    if k in CONTROLS:return a!=b
    if isinstance(a,str):return a!=b
    if k in ("saved_m3s","independent_m3s"):return abs(a-b)>1e-8
    return not M.same(a,b)


def _delta(k,a,b):
    if a is None or b is None or isinstance(a,str):return None
    if k in ("start_m","end_m","control_point_m"):return [j-i for i,j in zip(a,b)]
    return b-a


def _cut_planes(rows,kind):
    """Return only common bisector planes for successive pieces of one sweep."""
    if kind!="report":return {}
    routes={}
    for i,row in rows.items():
        routes.setdefault(row["route"],[]).append((i,row))
    def unit(v):
        size=math.hypot(*v)
        need(math.isfinite(size) and size>1e-12,"井巷轴线或接头方向无法确定。")
        return [x/size for x in v]
    planes={}
    for parts in routes.values():
        if len(parts)<2:continue
        parts.sort(key=lambda p:p[1]["segment"])
        origin=parts[0][1]["start_m"]
        def tangent(row):
            return unit([(b-o)-(a-o) for a,b,o in zip(row["start_m"],row["end_m"],origin)])
        for (i,left),(j,right) in zip(parts,parts[1:]):
            need(left["segment"]+1==right["segment"] and left["end_node"]==right["start_node"]
                 and M.same(left["end_m"],right["start_m"]),"巷道分段或共用端点不连续，不能核对接头。")
            t,w=tangent(left),tangent(right)
            normal=unit([a+b for a,b in zip(t,w)])
            planes.setdefault(i,{})["end_cut_normal"]=normal
            planes.setdefault(j,{})["start_cut_normal"]=normal
    return planes


def _pair(first,second,kind):
    left,old=first
    right,new=second
    need(all(old[key]==new[key] for key in ("kind","crs","z_datum","teaching")),
         "项目类型、教学标识、平面坐标系或高程基准不一致，不能直接比较。")
    a,b=_rows(old),_rows(new)
    need(a.keys()==b.keys(),"两个方案的风路编号不一致。")
    cuts_a,cuts_b=_cut_planes(a,old["kind"]),_cut_planes(b,new["kind"])
    changed=[]
    summary=dict(airways=len(a),changed=0,geometry=0,parameters=0,independent=0,saved=0,
                 max_move_m=0.,max_independent_delta_m3s=None,max_saved_delta_m3s=None)
    measure_a,measure_b=old.get("quantity"),new.get("quantity")
    def excluded(mapping,stats):
        return set(stats["skipped"]) if stats else {i for i,r in mapping.items() if r.get("role")=="external"}
    external=excluded(a,measure_a)
    need(external==excluded(b,measure_b),
         "两个方案中的外部计算支路不一致，不能混算实体量。")
    if external:summary["external_ids"]=sorted(external)
    for field in ("length_m","prism_m3"):
        x,y=(math.fsum(u[field] for i,u in rows.items() if i not in external) for rows in (a,b))
        summary[field]=dict(before=x,after=y,delta=y-x)
    summary["quantity"]=0
    if measure_a and measure_b:
        summary["quantity_scope"]=[measure_a["scope"],measure_b["scope"]]
        if measure_a["verified"] and measure_b["verified"]:
            for k in ("gross_m3","deduction_m3","union_m3","pairs","touches_or_thin"):
                x,y=measure_a[k],measure_b[k]
                summary[k]=dict(before=x,after=y,delta=y-x)
        else:
            summary["quantity_review"]=[r["reason"] for r in (measure_a,measure_b) if not r["verified"]]
    for i in sorted(a):
        x,y=a[i],b[i]
        need(all(x[k]==y[k] for k in ("start_node","end_node","route","segment","axis_layer","body")),
             f"风路 {i} 的端点、图层或实体映射有变化，需先核对分段和方向。")
        before,after=_values(x),_values(y)
        if x.get("control") or y.get("control"):
            before.update(_control_values(x))
            after.update(_control_values(y))
        fields={}
        for key,p in before.items():
            q=after[key]
            if _different(key,p,q):
                fields[key]=dict(before=p,after=q,delta=_delta(key,p,q))
        # An unchanged axis can still acquire a different cut when a neighbour moves.
        for key,p in cuts_a.get(i,{}).items():
            q=cuts_b.get(i,{}).get(key)
            need(q is not None,"两个方案的接头映射不一致。")
            if max(abs(u-v) for u,v in zip(p,q))>1e-10:
                fields[key]=dict(before=p,after=q,delta=[v-u for u,v in zip(p,q)])
        # Equal areas do not imply identical section shape, position or orientation.
        def frame(s):
            return [s["shape"],s["section_xy_mm"],s["u_axis"],s["v_axis"],s["equivalent"]]
        fa,fb=M.digest(frame(x)),M.digest(frame(y))
        if fa!=fb:
            def caption(row,key):
                return (row["profile"] or row["shape"])+" · "+key[:12]
            fields["profile_change"]=dict(before=caption(x,fa),after=caption(y,fb),delta=None)
        if "union_m3" in summary and i not in external:
            for key in MEASURES:
                p,q=(m["per_segment"][i][key] for m in (measure_a,measure_b))
                if abs(p-q)>1.e-7:
                    fields[key]=dict(before=p,after=q,delta=q-p)
        groups=[]
        geometry=bool(set(fields)&{"start_m","end_m","mesh_area_m2","prism_m3","length_m","profile_change"})
        parameters=bool(set(fields)&{"width_m","height_m","k_kg_m3","fixed_flow_m3s","vent_area_m2"})
        for tag,hit in (("geometry",geometry),("parameters",parameters),("controls",bool(fields.keys() & CONTROLS.keys())),
                        ("joints",bool(fields.keys() & JOINTS.keys())),
                        ("quantity",bool(fields.keys() & MEASURES.keys())),
                        ("independent","independent_m3s" in fields),("saved","saved_m3s" in fields)):
            if hit:
                summary[tag]=summary.get(tag,0)+1
                groups.append(tag)
        for name in ("saved","independent"):
            key=name+"_m3s"
            if before[key] is not None and after[key] is not None:
                label="max_"+name+"_delta_m3s"
                summary[label]=max(summary[label] or 0.,abs(after[key]-before[key]))
        if not fields:continue
        coords=("start_m","end_m")
        moved=max(math.dist(x[k],y[k]) for k in coords)
        summary['max_move_m']=max(summary['max_move_m'],moved)
        changed.append(dict(airway_id=i,route=x["route"],segment=x["segment"],name=x["airway_name"],
                            body=x["body"],axis_layer=x["axis_layer"],nodes=[x["start_node"],x["end_node"]],
                            groups=groups or ["name"],fields=fields,before_axis=[x[k] for k in coords],
                            after_axis=[y[k] for k in coords],moved_m=moved))
        if "controls" in groups:
            # A change to the state or resistance alone still needs a type
            # and a location on the map. Do not include private references.
            changed[-1]["facility"] = dict(label=after["control_kind"] or before["control_kind"],
                                           before=before["control_point_m"],after=after["control_point_m"])
    summary["changed"]=len(changed)
    report=dict(ok=True,schema="mine-comparison/1",mode=kind,base=left,target=right,summary=summary,
                crs=old["crs"],z_datum=old["z_datum"],teaching=old["teaching"],kind=old["kind"],
                changes=changed,labels={**FIELDS,**MEASURES},notes=list(NOTES),native_solver_verified=False,
                axes=[[i,a[i]["start_m"],a[i]["end_m"]] for i in sorted(a)],
                production_approval=False)
    if summary.get("joints"):
        report["labels"].update(JOINTS)
        report["notes"].append("同一条井巷的连续分段共用接头。法向量依次列东、北、高分量，接头变化按受影响的巷段计数。")
    if summary.get("controls"):
        report["labels"].update(CONTROLS)
        report["notes"].append("设施位置按设计起点到终点的比例计，坐标依次为东、北、高。完全密闭按零通流处理，不列有限附加风阻。")
    if measure_a and measure_b:
        report["quantity_basis"]=[measure_a["basis"],measure_b["basis"]]
    if external:
        report["notes"].insert(0,"轴长和直棱柱合计仅含实体。外部计算支路 "+ "、".join("V"+str(i) for i in sorted(external))+" 仅列参数和风量变化，几何为示意。")
        for row in changed:
            if row["airway_id"] in external:row["role"]="external"
    if old["spec"].get("surface_elevation_m")!=new["spec"].get("surface_elevation_m"):
        raise L.LinkError("两方案使用的地表标高条件不同，请先核实高程基准。")
    if left["source_sha256"]!=right["source_sha256"]:
        report["notes"].insert(0,"来源摘要不同。按坐标基准、风路编号及分段映射配对，请复核两个来源。")
    if "union_m3" in summary:
        note="合并体积按每处空间一次计算。相交空间按覆盖段数均摊，邻段调整也会使分摊变化。仅供几何复核。"
        if "network" in summary["quantity_scope"]:
            report["notes"].insert(0,"含未声明计量范围的通风网络。须自行核对等效风路与外部边界。")
        if "yunxiu_air" in summary["quantity_scope"]:
            report["notes"].insert(0,"云岫通风版只覆盖 196 段共用实体井巷。全矿几何请选 238 段实体版。")
        if any(summary["touches_or_thin"][k] for k in ("before","after")):
            report["notes"].insert(0,"接触和低于容差的薄交叠单列待核，未按正体积扣减。")
        report["notes"].insert(0,("A 为封存 3DMine 断面，B 为内存 DXF 预览。" if kind=="draft" else
                                   "A、B 均读取封存 3DMine 断面。")+note)
    if summary.get("quantity_review"):
        report["notes"].insert(0,"合并体积待核。"+" ".join(summary["quantity_review"]))
    if kind=="draft":
        report["notes"].insert(0,"未写入模型或启动原生软件。提交时将重新构建并检查可用的工作副本。")
    report["comparison_sha256"]=M.digest(report)
    return report


def compare(work,session,revision,*,from_no=None,to_no=None,other_session=None,other_revision=None):
    need((other_session is None)==(other_revision is None),"请同时指定对比会话及其当前版本摘要。")
    import sync_quantities as Q
    with _current(work,session,revision) as (seed,base,fetch,_):
        if other_session is None:
            end=fetch(to_no)
            start=fetch(end[0]["no"]-1 if from_no is None else from_no)
            need(start[0]["no"]!=end[0]["no"],"请指定两个不同的版本。")
            return _pair(Q.attach(seed,base,start),Q.attach(seed,base,end),"versions")
        need(L.single(other_session).name.casefold()!=session.casefold(),"同一会话请选择历史版本对比。")
        with _current(work,other_session,other_revision) as (other,basis,pick,_):
            return _pair(Q.attach(seed,base,fetch(from_no)),Q.attach(other,basis,pick(to_no)),"sessions")


def _draft(seed,base,spec):
    """Use the same geometry, assembly plan and independent solver as a published revision, entirely in memory."""
    vent=L.mod('vent_bridge')
    metrics=vent.validate(spec)
    data,net,dxf=M._geometry(seed,base,spec)
    pairs=[M.shared._pair(s) for s in data['segments']]
    _,assembly=L.mod("drift_assembly").plan(data,pairs)
    flow={}
    check=None
    if M.can_solve(base,spec,metrics):
        result=vent._script("solve-network").solve(spec)
        flow={a["id"]:a["flow_m3s"] for a in result["airways"]}
        check={k:result[k] for k in ("max_flow_residual_m3s","max_passive_cycle_residual_pa")}
    rows=M._segments(None,data,net,spec,assembly,{},flow,{})
    M.mark_air(base,rows,metrics)
    import sync_quantities as Q
    result=dict(kind=base['kind'],spec=spec,segments=rows,teaching=base["teaching"],
                crs=data['crs'],z_datum=data['z_datum'],flow_source='independent' if flow else 'none',
                independent_check=check,origin_m=assembly['origin_m'],report_air=base.get("report_air"))
    result["quantity"]=Q.balance(base,result,dxf=dxf)
    return result


def _modified(base,doc,changes):
    spec=M.patch(base,doc["spec"],M.manual(doc,changes))
    need(M.diff(doc["spec"],spec),"输入与当前版本相同。")
    return spec


def preview(work,session,revision,changes):
    with _current(work,session,revision) as (seed,base,fetch,_):
        tag,doc=fetch()
        spec=_modified(base,doc,changes)
        draft=_draft(seed,base,spec)
        pin=M.draft_pin(session,revision,spec)
        import sync_quantities as Q
        result=_pair(Q.attach(seed,base,(tag,doc)),(dict(session=session,no=None,revision=pin,source_sha256=base['pin'],
                                     flow_source=draft['flow_source']),draft),"draft")
        result.update(preview_sha256=pin,independent_check=draft["independent_check"],
                      invalidates_saved=doc["flow_source"]=="saved")
        return result

def fork(work,session,revision,new_session,*,from_no=None,changes=None,reason="",preview_sha256=None):
    """Copy only the sealed source. Rebuild working files with new identifiers, without old sampled flows."""
    need(isinstance(reason,str) and len(reason)<=256 and (not reason or reason.isprintable()),"变更依据限单行 256 字。")
    need(L.single(new_session).name.casefold()!=session.casefold(),"另建方案需要一个新会话名。")
    with _current(work,session,revision,writing=True) as (seed,base,fetch,stable):
        tag,doc=fetch(from_no)
        if changes is not None:
            need(from_no is None or from_no==fetch()[0]['no'],"带修改的方案请先用当前版本预览。")
            need(base["teaching"] or reason.strip(),"实际项目调整须填写依据。")
            spec=_modified(base,doc,changes)
            need(preview_sha256==M.draft_pin(session,revision,spec),"参数与已核预览不符，请重新预览。")
        else:
            need(preview_sha256 is None,"带预览摘要时请同时提交修改项。")
            spec=doc["spec"]
        return _branch(work,new_session,seed,base,tag,doc,spec,reason,stable)


def _branch(work,new_session,seed,base,tag,doc,spec,reason,stable,*,shared_geometry=None):
    """Both ordinary forks and cross-session geometry transfers rebuild from the receiving base."""
    session=tag["session"]
    files=S.tree(seed)
    need(M.digest(files)==S._record(seed.parent)['seed'],"原始快照已变化。")
    old=M.fields(doc["spec"])
    delta={k:dict(label=M.describe(k),before=old[k],after=v) for k,v in M.diff(doc["spec"],spec).items()}
    def prepare(dest):
        for rel,pin in files.items():
            # VSM identifiers must be unique to this scenario, even on the first publication.
            if rel in ("basis.json","initial.vsm"):continue
            src=S.file(seed/rel,256*1024**2)
            copy=S.local(dest/rel)
            need(copy.is_relative_to(dest),"来源文件位置异常。")
            copy.parent.mkdir(parents=True,exist_ok=True)
            with src.open("rb") as r,copy.open("xb") as w:shutil.copyfileobj(r,w)
            need(L.sha(copy)==pin,"复制时来源已发生变化。")
        origin={k:tag[k] for k in ("session","no","revision")}
        if shared_geometry is not None:origin["shared_geometry"]=shared_geometry
        note=reason.strip() or f"以 {session} 第 {tag['no']} 版为基础另建方案"
        return dict(base,forked_from=origin),spec,"fork",note,delta
    def check(fresh):
        stable()
        need(S.tree(seed)==files,"来源快照已变化。")
        need(fresh["generation"]!=doc["generation"] and fresh["flow_source"]!="saved"
             and all(a["saved_m3s"] is None for a in fresh["segments"]),"新方案的工作副本未隔离。")
        old_ids={r["guid"] for r in doc["segments"] if r.get("guid")}
        need(not old_ids.intersection(r["guid"] for r in fresh["segments"]),"新方案仍使用原风路标识。")
        need(all(not x or fresh["components"][k] for k,x in doc["components"].items()),
             "新方案缺少原版已启用的组件，请恢复环境后重试。")
        need(fresh["spec"]==spec,"新方案重建后的输入与选定版本不一致。")
    return S.new_session(work,new_session,prepare,check)
