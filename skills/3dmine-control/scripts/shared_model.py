"""Trace a single 3DMine centreline to its actual VSM row and assembled SC/STEP body."""
from __future__ import annotations
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re

import mine_link as L
from mine_link import need
import native_geometry as ng
import native_cab as cab

SCHEMA="mine-shared/1"
EPS=1e-6


def _index(rows,key,label):
    result={key(r):r for r in rows}
    need(len(rows)==len(result),label+" 编号冲突。")
    return result


def _pair(r):
    return r["route"],r["segment"]


def _digest(obj):
    return hashlib.sha256(json.dumps(obj,allow_nan=False,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=False).encode("utf8")).hexdigest()


def _mine_files(out):
    folder=out/"shared"
    mine=folder/"mine"
    ng.verify(folder/"source.dxf",mine)
    files=cab.unpack((mine/cab.PROJECT).read_bytes())
    axis=defaultdict(list)
    for obj in ng._read_strings(files[cab.STRINGS]):axis[obj.layer].append(obj.vertices)
    meshes=_index(ng._read_meshes(files[cab.MESHES]),lambda m:m.layer,"3DMine 实体层")
    return axis,{k:set(v.vertices) for k,v in meshes.items()}


def _mine_segment(axes,meshes,route,segment,t):
    layer=route["axis_layer"]
    cut,body=route["section_layer"],route["solid_layer"]
    need(len(axes[layer])==1 and body in meshes,"原生井巷轴线或实体图层不完整。")
    points=axes[layer][0]
    n=segment["segment"]
    need(1<=n<len(points) and len(axes[cut])==len(points),"原生里程顶点与剖切环数量不符。")
    delta=0.
    for j,k in ((n-1,"start"),(n,"end")):
        center=segment[k]
        delta=max(delta,math.dist(points[j],center))
        ring=axes[cut][j]
        outline=t["section_xy_mm"]
        need(len(ring)==len(outline)+1 and ring[0]==ring[-1],"3DMine 断面轮廓点数或闭合状态不符。")
        for p,xy in zip(ring,outline):
            need(p in meshes[body],"3DS 断面点未落在对应 3DM 网格的顶点上。")
            # A mitered end must agree after projection onto this segment's normal plane.
            uv=[math.fsum((c-o)*v for c,o,v in zip(p,center,t[k])) for k in ("u_axis","v_axis")]
            delta=max(delta,math.dist(uv,[q/1000 for q in xy]))
    need(delta<=EPS,"原生井巷轴线、断面投影与分段坐标不一致。")
    return delta


def _vent_records(out,net):
    v=L.mod("vent_bridge")
    folder=out/"ventsim"
    if (folder/"model").is_dir():folder=folder/"model"
    path=folder/"initial.vsm"
    if not path.is_file():
        independent={}
        if (folder/"independent.json").is_file():
            spec=L.data(folder/"network.json",16*1024**2)
            need(spec==net["spec"],"原风网参数不一致。")
            v.validate(spec,solve=True)
            checked=v._script("solve-network").solve(spec)
            stored=L.data(folder/"independent.json",32*1024**2)
            independent=_index(stored["airways"],lambda e:e["id"],"独立试算")
            need(len(independent)==len(checked["airways"]) and all(math.isclose(
                 independent[r["id"]]["flow_m3s"],r["flow_m3s"],rel_tol=1e-6,abs_tol=1e-5)
                 for r in checked["airways"]),"独立试算复算不符。")
        return None,{},independent
    spec=L.data(folder/"network.json",16*1024**2)
    need(spec==net["spec"],"井巷风路与 VSM 配套风网参数不一致。")
    v.check_geometry(spec,path,exact=True)
    _,rows=v.read(path)
    records=_index(rows,lambda a:int(a["Unique No"]),"VSM 风路")
    independent={}
    if (folder/"independent.json").is_file():
        need((folder/"independent.vsm").is_file() and v.check(
             spec,folder/"independent.vsm",True)["ok"],"独立试算回放件不匹配。")
        result=L.data(folder/"independent.json",32*1024**2)
        independent=_index(result["airways"],lambda e:e["id"],"独立解算")
        _,sim=v.read(folder/"independent.vsm")
        need(set(independent)==set(records) and all(math.isclose(
             independent[int(e["Unique No"])]["flow_m3s"],float(e["Quantity"]),rel_tol=1e-6,abs_tol=1e-5)
             for e in sim),"独立试算文件流量不一致。")
    return path.relative_to(out).as_posix(),records,independent


def _solid_segment(out,item,body,t,target,origin):
    folder=item["folder"]
    need(re.fullmatch(r"S\d{4}",folder) and folder==body["body"],"分段与总装编号不符。")
    root=out/"solidcraft"/folder
    r=L.data(root/"report.json")
    need(L.sha(root/"report.json")==item["report_sha256"] and _pair(t)==_pair(item)==_pair(r)==_pair(body)
         and t==L.data(root/"transform.json") and r["expected"]==target and r["verified"]==(item["status"]=="verified"),
         "SolidCraft 分段参数、变换矩阵或报告不符。")
    if r["verified"]:
        for f in ("drift.sc","drift.step","transform.json"):
            need(r["files"][f]==L.sha(root/f),"分段实体或定位文件已变化。")
        for kind in ("native","step"):
            q=r["measured"][kind]
            need(q["closed"] and math.isclose(q["volume_m3"],target["volume_m3"],rel_tol=1e-7),
                 "重开实体的封闭性或分段棱柱体积不符。")
    err=0.
    for label,length in [("start_m",0.),("end_m",target["length_mm"])]:
        world=[o+(row[3]+row[2]*length)/1000 for o,row in zip(origin,body["local_to_assembly_mm"])]
        err=max(err,math.dist(world,t[label]))
    need(err<=EPS,"实体总装与原轴线的矿区坐标不一致。")
    return err


def correlate(out,source,net,assembly,saved=None):
    solid=L.mod("drift_solid")
    axes,meshes=_mine_files(out)
    base=L.data(out/"solidcraft/batch.json")
    path,actual,independent=_vent_records(out,net)
    routes=_index(source["routes"],lambda a:a["route"],"路线")
    segments=_index(source["segments"],_pair,"井巷")
    profiles=_index(source["profiles"],lambda a:a["id"],"断面")
    refs=_index(source["network"],_pair,"连通关系")
    parts=_index(base["items"],_pair,"单段实体")
    bodies=_index(assembly["items"],_pair,"总装")
    edges=_index(net["airways"],_pair,"风路")
    ids=_index(net["airways"],lambda a:a["id"],"风路号")
    nodes=_index(net["nodes"],lambda a:str(a["id"]),"风网节点")
    need(segments and segments.keys()==refs.keys()==parts.keys()==bodies.keys()==edges.keys(),
         "三软件分段不一一对应。分段中途有额外风路分点时请先同步轴线。")
    need(not path or actual.keys()==ids.keys(),"VSM 风路集合与源数据不一致。")
    declared={e["id"]:e for e in (net.get("spec") or {}).get("airways",[])}
    returned={}
    if saved:
        returned=_index(saved["flows"],lambda a:a["id"],"回件")
        need(path and returned.keys()==ids.keys(),"另存结果与当前风路集合不一致。")
    rows=[]
    for key,seg in segments.items():
        r=routes[key[0]]
        t,expected=solid._prepare(source,*key)
        edge,ref,part,body=edges[key],refs[key],parts[key],bodies[key]
        pf=profiles[r["profile"]]
        way=edge["id"]
        need(str(ref["start_node"])==edge["from"] and str(ref["end_node"])==edge["to"]
             and r["profile"]==edge["profile"] and math.isclose(edge["length_m"],seg["length_m"],abs_tol=EPS)
             and math.isclose(pf["true_area_m2"],edge["area_m2"],rel_tol=1e-7),
             "风路方向、桩距、断面或实际轮廓面积不符。")
        dm=_mine_segment(axes,meshes,r,seg,t)
        ds=_solid_segment(out,part,body,t,expected,assembly["origin_m"])
        row=actual.get(way)
        dv=0.
        for i,(node,label) in enumerate((("from","start"),("to","end")),1):
            dv=max(dv,math.dist([nodes[edge[node]][k] for k in "xyz"],seg[label]))
            if row:
                dv=max(dv,math.dist([float(row[k+str(i)]) for k in "XYZ"],seg[label]))
        need(dv<=EPS,"Ventsim 坐标与矿区轴线不符。")
        rect=edge.get("rectangle")
        if row:
            need(rect and all(math.isclose(float(row[k]),v,rel_tol=1e-7,abs_tol=1e-9)
                 for k,v in (("Area",edge["area_m2"]),("Width",rect["width_m"]),("Height",rect["height_m"]),
                            ("kFactor",edge["model_k_kg_m3"]))),"实际 VSM 断面或阻力参数与源数据不符。")
        shape=dict(route=key[0],segment=key[1],start_m=seg["start"],end_m=seg["end"],
                   profile=pf["id"],shape=pf["shape"],section_xy_mm=t["section_xy_mm"],
                   u_axis=t["u_axis"],v_axis=t["v_axis"],length_m=seg["length_m"])
        sim=independent.get(way,{})
        obs=returned.get(way,{})
        rows.append(dict(**shape,geometry_sha256=_digest(shape),axis_layer=r["axis_layer"],
                mesh_layer=r["solid_layer"],section_layer=r["section_layer"],from_m=seg["from_m"],to_m=seg["to_m"],
                start_node=edge["from"],end_node=edge["to"],airway_id=way,
                airway_name=(row or {}).get("Branch Name") or declared.get(way,{}).get("name") or edge.get("name"),
                guid=row.get("GUID") if row else None,vsm_checked=bool(row),
                vent_area_m2=edge["area_m2"],mesh_area_m2=pf["mesh_area_m2"],
                equivalent=bool(rect and rect["approximate"]),width_m=rect["width_m"] if rect else None,
                height_m=rect["height_m"] if rect else None,k_kg_m3=edge.get("model_k_kg_m3"),
                fixed_flow_m3s=declared.get(way,{}).get("fixed_flow_m3s"),
                saved_m3s=obs.get("saved_m3s"),pressure_pa=obs.get("branch_pressure_pa"),
                independent_m3s=sim.get("flow_m3s"),body=body["body"],length_parameter=body["length_parameter"],
                sc_checked=part["status"]=="verified",prism_m3=expected["volume_m3"],
                mine_error_m=dm,solid_error_m=ds,airway_error_m=dv))
    return path,rows


def _export(folder,doc):
    L.save(folder/"model.json",doc)
    with (folder/"segments.csv").open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(("路线","段号","长度_m","起东_m","起北_m","起高_m","终东_m","终北_m","终高_m",
           "3DMine轴层","实体层","断面层","断面号","网格面积_m2","风路号","起节点","终节点","风路面积_m2",
           "等效矩形","模型k_kg_m3","独立试算_m3s","另存风量_m3s","另存支路压差_Pa","SolidCraft体",
           "轴长参数","棱柱_m3","VSM已回读","SC和STEP已回读","定位最大差_m","分段几何SHA256"))
        for s in doc["segments"]:
            row=[s["route"],s["segment"],s["length_m"],*s["start_m"],*s["end_m"],s["axis_layer"],
                 s["mesh_layer"],s["section_layer"],s["profile"],s["mesh_area_m2"],s["airway_id"],
                 s["start_node"],s["end_node"],s["vent_area_m2"],"是" if s["equivalent"] else "否",
                 s["k_kg_m3"],s["independent_m3s"],s["saved_m3s"],s["pressure_pa"],s["body"],
                 s["length_parameter"],s["prism_m3"],s["vsm_checked"],s["sc_checked"],
                 max(s[k] for k in ("mine_error_m","solid_error_m","airway_error_m")),s["geometry_sha256"]]
            w.writerow(["'"+x if type(x)==str and x.lstrip().startswith(("=","+","-","@")) else x for x in row])
    template=Path(__file__).with_name("shared_view.html").read_text("utf8")
    need(template.count("__SHARED_MODEL__")==1,"联用页模板不符。")
    encoded=json.dumps(doc,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    L.save(folder/"index.html",template.replace("__SHARED_MODEL__",encoded))


def integrate(out,source,net,*,saved=None,teaching=False):
    folder=out/"shared"
    assembly=L.mod("drift_assembly").build(source,[_pair(s) for s in source["segments"]],folder/"assembly")
    vsm,rows=correlate(out,source,net,assembly,saved)
    metrics=net["metrics"]
    total=math.fsum(s["length_m"] for s in rows)
    need(math.isclose(total,metrics["total_length_m"],abs_tol=EPS*len(rows)),"路线总长度不符。")
    maximum=max(r[k] for r in rows for k in ("mine_error_m","solid_error_m","airway_error_m"))
    count=sum(bool(r["vsm_checked"] and r["sc_checked"] and assembly["verified"]) for r in rows)
    complete=count==len(rows)
    reasons=[]
    if not vsm:reasons.append("未生成 VSM。先补摩擦系数、断面处理依据或本机模板。")
    if not assembly["verified"]:reasons.append("缺少匹配的 SolidCraft 引擎，仅有分段与总装建模命令。")
    if not metrics["cycles"]:reasons.append("轴线没有闭合回路，不能据此进行闭合风网解算。")
    if any(s["equivalent"] for s in rows):reasons.append("拱形等断面按指定方式换算。风路面积与实体离散面积分别列示。")
    if saved:reasons.append("另存风量来自已核对的原任务回件，本次未触发 F5。")
    elif not any(s["independent_m3s"] is not None for s in rows):
        reasons.append("当前没有已核实的风量结果。留空表示未解算。")
    if source.get("origin")=="explicit_rectangular_network":reasons.append("按风网矩形和给定轴线定位，仅作几何示意。")
    if source.get("origin")=="solidcraft_revision":reasons.append("末端变更仅为复核稿，旧断面、风阻条件暂供对照。未复算设计、边界、交汇、采场或通风。")
    reasons.append("总装是分段直棱柱，未处理交汇扣重、弯道斜接或支护。不得按相加体积结算。")
    doc=dict(schema=SCHEMA,name=source["name"],teaching=teaching,units="m",axes="ENZ",crs=source["crs"],
          z_datum=source["z_datum"],design_sha256=source["design_sha256"],conditions_sha256=source["conditions_sha256"],
          source_kind=source.get("origin","report_drifts"),origin_m=assembly["origin_m"],
          geometry_sha256=_digest([source["crs"],source["z_datum"],sorted(s["geometry_sha256"] for s in rows)]),
          segments=rows,verified=complete,verified_count=count,assembly_verified=assembly["verified"],
          vertices_checked=assembly.get("verified_vertices",0),max_vertex_error_mm=assembly.get("max_vertex_error_mm"),
          max_position_error_m=maximum,vsm=vsm,metrics=metrics,
          flow_source="checked_return" if saved else "independent" if any(s["independent_m3s"] is not None for s in rows) else "none",
          f5_return_sha256=saved["return_sha256"] if saved else None,
          native_solver_verified=False,production_approval=False,warnings=reasons)
    _export(folder,doc)
    return dict(status="verified" if complete else "needs_review",verified=complete,requested=len(rows),
                verified_count=count,assembly_verified=doc["assembly_verified"],vertices_checked=doc["vertices_checked"],
                max_vertex_error_mm=doc["max_vertex_error_mm"],max_position_error_m=maximum,
                geometry_sha256=doc["geometry_sha256"],total_length_m=total,cycles=metrics["cycles"],
                flow_source=doc["flow_source"],native_solver_verified=False,production_approval=False,
                note="按路线和段号对照三款软件。几何联用和流量计算分别核验。详见逐段对照页。")


def from_project(p,out,source,teaching):
    path=L.native_project._target(p)/"drifts"
    folder=out/"shared"
    folder.mkdir()
    # Rebuild from the sealed source. A legacy camera can differ, never the geometry.
    with (folder/"source.dxf").open("xb") as f:
        f.write(L.api().regular((p/L.DRIFT).with_suffix(".dxf"),16*1024**2).read_bytes())
    ng.build(folder/"source.dxf",folder/"mine")
    for name in (cab.STRINGS,cab.MESHES):
        need(L.sha(path/name)==L.sha(folder/"mine"/name),"3DMine 联用副本与原生井巷文件不一致。")
    if L.sha(path/cab.PROJECT)!=L.sha(folder/"mine"/cab.PROJECT):
        # Authenticate both the prior file and its configuration against the source.
        sig, origin=ng._source(folder/"source.dxf")
        ng._verify(sig,origin,path)
        need(ng._render(origin,legacy_camera=True)[cab.PROJECT]==ng._bytes(path/cab.PROJECT,65*1024**2),
             "3DMine 井巷工程超出旧版视图兼容范围。")
    net=L.data(out/"ventsim/drift_map.json",128*1024**2)
    return integrate(out,source,net,teaching=teaching)


def build(work,batch,expected_sha256,*,project=None,native_sha256=None,vent_settings=None,
          source_batch=None,placement=None,run_id=None,task_sha256=None):
    work=L.folder(work)
    need(bool(project)!=bool(source_batch),"请选择报告项目或独立矩形风网批次中的一种。")
    need(type(expected_sha256)==str and re.fullmatch(L.HASH,expected_sha256),"需提供来源摘要。")
    if project:
        need(native_sha256 and not any(x is not None for x in (placement,run_id,task_sha256)),
             "报告联用需原生摘要，定位从原井巷读取。")
        return L.build(work,project,batch,["ventsim","solidcraft"],all_segments=True,
                       expected_sha256=expected_sha256,native_sha256=native_sha256,
                       vent_settings=vent_settings,shared=True)
    need(placement and native_sha256 is None and vent_settings is None,"风网联用需定位文件，不接受报告的额外设置。")
    import vent_placement
    return vent_placement.build(work,batch,source_batch,expected_sha256,placement,run_id,task_sha256)


def inspect(work,batch,expected_sha256,*,route=None,segment=None,airway_id=None,body=None,offset=0,limit=10):
    need(type(expected_sha256)==str and re.fullmatch(L.HASH,expected_sha256),"需提供联用批次摘要。")
    folder,meta,code=L._verified(work,batch,expected_sha256,kind="shared")
    doc=L.data(folder/"shared/model.json",64*1024**2)
    need(doc.get("schema")==SCHEMA,"联用清单版本不符。")
    need(type(offset)==int and offset>=0 and type(limit)==int and 1<=limit<=100,"分页参数错误。")
    filters={"route":route,"segment":segment,"airway_id":airway_id,"body":body}
    items=[s for s in doc["segments"] if all(v is None or s[k]==v for k,v in filters.items())]
    page=[{k:v for k,v in s.items() if k!="section_xy_mm"} for s in items[offset:offset+limit]]
    return dict(ok=True,batch=batch,sha256=code,**meta["results"]["shared"],crs=doc["crs"],z_datum=doc["z_datum"],
                origin_m=doc["origin_m"],segments=page,total_matches=len(items),warnings=doc["warnings"],
                next_offset=offset+limit if offset+limit<len(items) else None,
                index=str(folder/"shared/index.html"),teaching=meta.get("teaching",False))


def practice(work,batch):
    """One self-contained virtual exercise. Always separate the fixed demo from project data."""
    import link_mcp
    work=L.folder(work)
    target=L._dest(work,batch)
    source=L.single(batch+"-风网").name
    file=L.api().local(work/L.single(batch+"-定位.json"))
    need(not target.exists() and not file.exists() and not L._dest(work,source).exists(),
         "已有同名练习。请保留原成果，另建新练习。")
    import mine_mcp
    initial=link_mcp.invoke(mine_mcp,"vent_demo",work,batch=source,variant="south_x4")
    L.save(file,dict(schema="mine-vent-placement/1",units="m",axes="ENZ",crs="内置风网教学坐标系",
                  z_datum="内置相对高程",axis_position="centre",up=[0,0,1],
                  source="内置七风路虚拟练习。仅将矩形中心作为教学轴线。",teaching=True))
    return build(work,batch,initial["sha256"],source_batch=source,placement=file.name)
