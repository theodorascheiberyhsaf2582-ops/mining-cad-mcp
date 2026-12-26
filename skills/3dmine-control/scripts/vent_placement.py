"""A bounded alternative source for shared models. Only explicitly dimensioned straight rectangles."""
from __future__ import annotations
import math
import re
from types import SimpleNamespace
from pathlib import Path

import mine_link as link
from mine_link import need
import native_exchange as nx
import native_geometry as native


def _up(value):
    need(isinstance(value,list) and len(value)==3 and all(type(x) in (float,int) and
         math.isfinite(x) and abs(x)<=1e6 for x in value) and math.hypot(*value)>1e-8,
         "须明确断面向上方向向量，竖井请按风路号给出水平向量。")
    return value


def placement(info, spec):
    required={"schema","units","axes","crs","z_datum","axis_position","up","source","teaching"}
    need(isinstance(info,dict) and required<=info.keys()<=required|{"up_by_id"}
         and info["schema"]=="mine-vent-placement/1" and info["units"]=="m"
         and info["axes"]=="ENZ" and info["axis_position"] in ("centre","floor_centre")
         and type(info["teaching"]) is bool, "需要米制 ENZ 定位依据，轴线取中心 centre 或底板中点 floor_centre。")
    for k in ("crs","z_datum","source"):
        s=info[k]
        need(type(s)==str and s.strip() and len(s)<=512 and s.isprintable(),"缺少坐标系、高程基准或定位依据。")
    _up(info["up"])
    custom=info.get("up_by_id",{})
    need(isinstance(custom,dict) and set(custom)<={str(e["id"]) for e in spec["airways"]},
         "断面方向的风路号与源风网不符。")
    for u in custom.values():_up(u)


def from_network(spec, info, design_sha, placement_sha):
    """Generate an in-memory prism source, not a fabricated geological report."""
    import design_drifts as dr
    import design_geometry as geo
    vent=link.mod("vent_bridge")
    metrics=vent.validate(spec)
    need(len(spec["airways"])<=250,"三软件联用一次最多 250 段。")
    placement(info,spec)
    nodes={p["id"]:[p[k] for k in "xyz"] for p in spec["nodes"]}
    cond=dict(schema="3dmine-drift-conditions/2",design_sha256=design_sha,routes=[],profiles=[])
    doc=dict(schema="3dmine-drifts/2",name=spec["name"],crs=info["crs"],z_datum=info["z_datum"],
             units="m",conditions=cond,design_sha256=design_sha,conditions_sha256=placement_sha,
             profiles=[],routes=[],segments=[],network=[],origin="explicit_rectangular_network")
    net=dict(nodes=spec["nodes"],airways=[],metrics=metrics,spec=spec)
    model=SimpleNamespace(world=lambda p:p,points=[("UG_NODES",p) for p in nodes.values()],
                          meshes=[],lines=[],tables={},metrics={})
    for edge in sorted(spec["airways"],key=lambda e:e["id"]):
        i=edge["id"]
        rid,pid=f"V{i}",f"P{i}"
        up=info.get("up_by_id",{}).get(str(i),info["up"])
        a,b=nodes[edge["from"]],nodes[edge["to"]]
        length=math.dist(a,b)
        w,h=edge["width"],edge["height"]
        area=w*h
        anchor=[0.,0. if info["axis_position"]=="floor_centre" else h/2]
        outline=[[-w/2,0.],[w/2,0.],[w/2,h],[-w/2,h]]
        xy=[(x-anchor[0],y-anchor[1]) for x,y in outline]
        # Do the orientation algebra locally to keep surveyed coordinates out of the CAD kernels.
        delta=tuple(y-x for x,y in zip(a,b))
        need(1e-5<=length<=1e5 and math.hypot(*dr.cross(dr.unit(up),dr.unit(delta)))>1e-6,
             f"风路 {i} 轴长超限或 up 与轴线平行。竖井须在 up_by_id 明确方向。")
        rings,frames,_=dr.stations([(0.,0.,0.),delta],xy,up,rid)
        _,u,v=frames[0]
        rings=[[tuple(x+y for x,y in zip(a,p)) for p in ring] for ring in rings]
        solid,_=geo.shell(rings,area*length)
        axis,mesh,cut="AX_"+rid,"SOL_"+rid,"CUT_"+rid
        model.lines.append((axis,[a,b],False))
        model.lines.extend((cut,ring,True) for ring in rings)
        model.meshes.append((mesh,solid))
        cond["routes"].append(dict(id=rid,profile=pid,anchor=anchor,up=up,source=info["source"]))
        cond["profiles"].append(dict(id=pid,shape="rectangle",width=w,height=h,source=info["source"]))
        doc["profiles"].append(dict(id=pid,shape="rectangle",points=outline,mesh_area_m2=area,
                                    true_area_m2=area,width_m=w,height_m=h))
        doc["routes"].append(dict(route=rid,profile=pid,axis_layer=axis,solid_layer=mesh,section_layer=cut,
                                  length_m=length,area_m2=area))
        doc["segments"].append(dict(route=rid,segment=1,start=a,end=b,from_m=0.,to_m=length,length_m=length,
                        u_axis=list(u),v_axis=list(v),normal_area_m2=area,prism_m3=area*length,
                        gross_m3=area*length,miter_delta_m3=0.))
        doc["network"].append(dict(route=rid,segment=1,start_node=edge["from"],end_node=edge["to"]))
        net["airways"].append({"id":i,"route":rid,"segment":1,"profile":pid,"from":edge["from"],"to":edge["to"],
             "area_m2":area,"length_m":length,"rectangle":dict(policy="exact",width_m=w,height_m=h,
             approximate=False,area_m2=area),"model_k_kg_m3":edge["k"],"name":edge["name"]})
    net["metrics"]["total_length_m"]=math.fsum(e["length_m"] for e in net["airways"])
    return doc,net,geo.Model.dxf(model)


def checked_network(work,source_batch,expected_sha256):
    need(isinstance(expected_sha256,str) and re.fullmatch(link.HASH,expected_sha256),
         "请选择源风网批次并提供原清单摘要。")
    root,meta,code=link._verified(work,source_batch,expected_sha256,kind="ventsim",verify_source=False)
    need(not meta.get("project") and meta.get("operation") in
         ("vent_build","vent_solve","vent_demo","desktop_test_inputs")
         and set(meta["results"])=={"ventsim"} and "ventsim/network.json" in meta["files"]
         and meta["results"]["ventsim"].get("initial_verified") is ("ventsim/initial.vsm" in meta["files"]),
         "请选择由 vent_build、vent_solve 或 vent_demo 形成的独立矩形风网。井巷生成的等效断面请从原报告生成。")
    return root,meta,code


def observed(work,batch,code,run_id,task_sha256):
    if run_id is None and task_sha256 is None:return None
    need(run_id and task_sha256,"需同时提供原生任务编号和独立任务摘要。")
    receipt=nx.check(work,"ventsim",run_id,task_sha256,"unknown")
    need(receipt["batch"]==batch and receipt["batch_sha256"]==code and receipt["file_checks_passed"],
         "复测任务与源批次不同或回件未通过。")
    return dict(run_id=run_id,task_sha256=task_sha256.lower(),return_sha256=receipt["return_sha256"],
                flows=receipt["details"]["flows"],scope="file_only",native_solver_verified=False)


def build(work,batch,source_batch,expected_sha256,placement,run_id=None,task_sha256=None):
    import shared_model as shared
    root,meta,code=checked_network(work,source_batch,expected_sha256)
    base=root/"ventsim"
    spec=link.data(base/"network.json",16*1024**2)
    place=link.api().document(work,placement,(".json",))
    stamp=link.sha(place)
    info=link.data(place,512*1024)
    doc,net,dxf=from_network(spec,info,link.sha(base/"network.json"),stamp)
    saved=observed(work,source_batch,code,run_id,task_sha256)
    vent=link.mod("vent_bridge")
    if (base/"initial.vsm").is_file():
        vent.check_geometry(spec,base/"initial.vsm",exact=True)
    if (base/"independent.vsm").is_file():
        need(vent.check(spec,base/"independent.vsm",True)["ok"],"独立试算回放值与原风网不符。")
    def create(out):
        target=out/"ventsim"
        target.mkdir()
        for name in ("initial.vsm","network.json","independent.json","independent.vsm","axis.dxf","flows.csv","summary.json"):
            path=base/name
            if path.is_file():
                with (target/name).open("xb") as f:f.write(path.read_bytes())
                need(link.sha(target/name)==meta["files"]["ventsim/"+name]["sha256"],"风网副本与原件不符。")
        link.save(target/"drift_map.json",net)
        if saved:
            link.save(target/"checked-return.json",saved)
            src=nx._root(work,run_id)/nx.OUTPUT["ventsim"]
            with (target/"F5.vsm").open("xb") as f:f.write(link.api().regular(src,64*1024**2).read_bytes())
            need(link.sha(target/"F5.vsm")==saved["return_sha256"],"另存回件已经变化。")
        folder=out/"shared"
        folder.mkdir()
        with (folder/"source.dxf").open("xb") as f:f.write(dxf)
        with (folder/"placement.json").open("xb") as f:f.write(place.read_bytes())
        need(link.sha(folder/"placement.json")==stamp,"定位条件已变化。")
        native.build(folder/"source.dxf",folder/"mine")
        pairs=[(s["route"],s["segment"]) for s in doc["segments"]]
        solid=link.mod("drift_solid").build_many(doc,pairs,out/"solidcraft")
        notes=["由独立矩形风网还原的几何示意。未推断真实开挖轮廓、井筒朝向或地质条件。请核对定位依据。"]
        if saved:notes.append("另存风量按原任务和文件回读。未在本轮触发 F5。")
        if not (target/"initial.vsm").is_file():notes.append("原批次没有已回读的 VSM，只保留可核对的几何及已有独立试算。")
        result=shared.integrate(out,doc,net,saved=saved,teaching=bool(meta.get("teaching") or info["teaching"]))
        results=dict(shared=result,ventsim=meta["results"]["ventsim"],
                     solidcraft=dict(status=solid["status"],verified=solid["verified"],requested=len(pairs),
                     verified_count=sum(s["status"]=="verified" for s in solid["items"]),
                     note="独立矩形分段。总装及坐标转换见三软件联用页。"))
        checked_network(work,source_batch,code)
        need(link.sha(place)==stamp and saved==observed(work,source_batch,code,run_id,task_sha256),
             "生成期间定位依据或回件已变化。")
        return dict(operation="shared_from_vent",results=results,source_batch=source_batch,source_sha256=code,
                    task=None if not saved else {k:saved[k] for k in ("run_id","task_sha256","return_sha256")},
                    placement_sha256=stamp,crs=info["crs"],z_datum=info["z_datum"],units="m",
                    teaching=bool(meta.get("teaching") or info["teaching"]),warnings=notes,
                    status="complete" if result["verified"] else "review")
    return link._publish(work,batch,create)
