"""Accept numeric axial edits from a copy of our own SC assembly, never executing its content."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import io
import json
import math
import re
import zipfile
import zlib

import mine_link as L
from mine_link import need
import shared_model as sm


def _read(blob):
    """Ignore every cache, read a bounded document.json into memory, never extract paths."""
    a=L.api()
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            info=z.getinfo("document.json")
            need(1<=len(z.infolist())<=5000 and sum(i.filename.casefold()=="document.json" for i in z.infolist())==1
                 and 0<info.file_size<=24*1024**2 and info.compress_type in (0,8) and not info.flag_bits&1,
                 "SC 文档清单重复、加密或超出读取上限。")
            j=json.loads(z.read(info).decode("utf8"),object_pairs_hook=a.unique,parse_constant=a.invalid_constant)
    except (KeyError,zipfile.BadZipFile,UnicodeError,RecursionError,zlib.error,EOFError,json.JSONDecodeError) as e:
        raise L.LinkError("需要本版 SolidCraft 总装副本。不能直接使用 STEP 或损坏的 SC。") from e
    need(isinstance(j,dict) and j.get("format")=="solidcraft/101" and j.get("units")=="mm"
         and isinstance(j.get("features"),list) and isinstance(j.get("params"),list),"SC 格式或单位不匹配。")
    return j


def _length(text):
    need(isinstance(text,str) and len(text)<=64 and re.fullmatch(
         r"\s*(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?\s*(?:mm)?\s*",text),
         "仅接受明确的正数长度（毫米），不能使用公式或其他单位。")
    mm=float(text.strip().removesuffix("mm").rstrip())
    need(math.isfinite(mm) and .01<=mm<=1e8,"长度参数超出总装范围。")
    return mm/1000


def changes(doc,original,returned):
    before,after=_read(original),_read(returned)
    old=sm._index(before.pop("params"),lambda p:p["name"],"原总装参数")
    new=sm._index(after.pop("params"),lambda p:p["name"],"回件参数")
    before.pop("name",None)
    after.pop("name",None)
    rows=doc["segments"]
    need(old.keys()==new.keys()=={s["length_parameter"] for s in rows} and sm._digest(before)==sm._digest(after),
         "总装特征、草图、定位或参数集合已变更。只接受原总装的 Length_Sxxxx 参数调整。")
    degree=Counter(n for s in rows for n in (s["start_node"],s["end_node"]))
    parts=Counter(s["route"] for s in rows)
    incompatible=[]
    proposed={}
    edits=[]
    for s in rows:
        key=s["length_parameter"]
        p,q=old[key],new[key]
        x,y=_length(p.pop("expr",None)),_length(q.pop("expr",None))
        need(p==q and p["unit"]=="mm" and math.isclose(s["length_m"],x,abs_tol=1e-8,rel_tol=1e-11),
             "原长度、单位或参数定义不一致。")
        if abs(y-x)<1e-9:continue
        endpoint=[a+(b-a)*y/s["length_m"] for a,b in zip(s["start_m"],s["end_m"])]
        if degree[s["end_node"]]!=1 or parts[s["route"]]!=1:
            incompatible.append(s["body"]+" 连接其他段或处在折线中。修改单段长度会影响共用节点。")
        proposed[s["body"]]=endpoint
        edits.append(dict(route=s["route"],segment=s["segment"],body=s["body"],axis_layer=s["axis_layer"],
                         airway_id=s["airway_id"],end_node=s["end_node"],before_m=s["length_m"],after_m=y,
                         delta_m=y-s["length_m"],before_end_m=s["end_m"],after_end_m=endpoint))
    if edits and not incompatible:
        import design_drifts as dr
        def segment(s):
            a=s["start_m"]
            b=proposed.get(s["body"],s["end_m"])
            return SimpleNamespace(a=a,b=b,length=math.dist(a,b),nodes={s["start_node"],s["end_node"]},body=s["body"])
        cells=[segment(s) for s in rows]
        for u in cells:
            if u.body not in proposed:continue
            for v in cells:
                if u.body==v.body:continue
                if len(dr.axis_intersection(u,v))!=len(u.nodes & v.nodes):
                    incompatible.append(f"{u.body} 与 {v.body} 的轴线交点改变。须重新划分节点。")
    if doc["source_kind"]!="report_drifts":incompatible.append("仅允许原报告井巷的直线末端另建对照稿。")
    if not doc["verified"]:incompatible.append("原批次不具备三端核验结果。")
    return dict(changes=edits,changed_count=len(edits),can_rebuild=bool(edits and not incompatible),
                blockers=incompatible[:25],native_solver_verified=False,production_approval=False,
                note=("未执行回件内容。参数和拓扑通过，可继续核对重建条件。" if edits and not incompatible
                      else "存在阻断项，不能另建。请核对调整范围和源项目。" if incompatible
                      else "轴长没有变化，无需另建。"))


def check(work,batch,expected_sha256,model):
    work=L.folder(work)
    need(isinstance(expected_sha256,str) and re.fullmatch(L.HASH,expected_sha256),"需提供联用批次清单摘要。")
    root,meta,code=L._verified(work,batch,expected_sha256,kind="shared")
    need("shared/assembly/mine.sc" in meta["files"],"原批次中没有可供比对的 SC 总装。")
    file=L.api().regular(L.api().document(work,model,(".sc",)),64*1024**2)
    need(not file.is_relative_to(root),"请将 SC 副本保存在原批次之外。")
    pin=L.sha(file)
    doc=L.data(root/"shared/model.json",64*1024**2)
    result=changes(doc,(root/"shared/assembly/mine.sc").read_bytes(),file.read_bytes())
    need(pin==L.sha(file) and code==L.sha(root/L.MANIFEST),"核对期间批次或回件已变化。")
    answer=dict(ok=True,batch=batch,sha256=code,model_sha256=pin,**result)
    if answer["can_rebuild"]:
        # Check the same closed shells, orientation and numerical limits as the writer.
        # Do not start the CAD kernel or parse any embedded model cache.
        need(meta["operation"]=="shared_from_report","只接受直接来自报告的联用成果。")
        data=L.data(L.api().local(work/L.single(meta["project"]))/L.DRIFT,128*1024**2)
        try:
            net,dxf=_derive(root,data,answer,"轴长预核")
            sm.ng._render(sm.ng._parse(dxf))
            L.mod("vent_bridge").validate(net["spec"])
            L.mod("drift_assembly").plan(data,[sm._pair(s) for s in data["segments"]])
        except (ValueError,ArithmeticError) as exc:
            reason=str(exc)[:160]
            answer.update(can_rebuild=False,blockers=["新几何预核失败。"+reason],
                          note="新长度无法通过重建预核，请复查单位、端点与断面。")
        else:
            answer["note"]="轴长、原拓扑和新几何预核通过。可另建几何复核稿，原报告不变。"
        need(pin==L.sha(file) and code==L.sha(root/L.MANIFEST),"预核期间批次或回件发生变化。")
    return answer


def _derive(root,source,receipt,basis):
    """Only change the free end of an isolated, single straight run. Re-use the verified start ring."""
    import design_geometry as geo
    axes,meshes=sm._mine_files(root)
    net=L.data(root/"ventsim/drift_map.json",128*1024**2)
    need(net["spec"] and not any("fixed_flow_m3s" in e for e in net["spec"]["airways"]),
         "原报告风网已有动力边界，不能沿用旧工况。")
    by=sm._index(receipt["changes"],sm._pair,"回件分段")
    routes={r["route"]:r for r in source["routes"]}
    airways=sm._index(net["airways"],sm._pair,"原风路")
    model=SimpleNamespace(world=lambda p:p,points=[],meshes=[],lines=[],tables={},metrics={})
    for s in source["segments"]:
        item=by.get(sm._pair(s))
        if not item:continue
        r=routes[s["route"]]
        e=airways[sm._pair(s)]
        length=item["after_m"]
        ratio=length/s["length_m"]
        old,end=s["end"],item["after_end_m"]
        need(e["id"]==item["airway_id"] and e["to"]==item["end_node"] and old==item["before_end_m"]
             and abs(s["miter_delta_m3"])<1e-6,"原末端坐标、接头或风路映射异常。")
        center=axes[r["axis_layer"]]
        cuts=axes[r["section_layer"]]
        need(len(center)==1 and len(center[0])==2 and len(cuts)==2,"变更限单一轴段。")
        axes[r["axis_layer"]]=[[s["start"],end]]
        cuts[1]=[tuple(x+(b-a) for x,a,b in zip(p,old,end)) for p in cuts[1]]
        for nodes in (net["nodes"],net["spec"]["nodes"]):
            n,=[n for n in nodes if str(n["id"])==e["to"]]
            n.update(zip("xyz",end))
        volume=s["normal_area_m2"]*length
        s.update(end=end,to_m=length,length_m=length,prism_m3=volume,gross_m3=volume,miter_delta_m3=0.)
        r.update(length_m=length,prism_m3=volume,gross_m3=volume)
        e.update(length_m=length,source_length_m=length,to_m=length)
        for key in ("reference_r_kg_m7","model_r_kg_m7","r_error_kg_m7"):
            if key in e:e[key]*=ratio
        for route in net["routes"]:
            if route["route"]==s["route"]:route["length_m"]=length
    for r in source["routes"]:
        model.lines.append((r["axis_layer"],axes[r["axis_layer"]][0],False))
        rings=[list(c[:-1]) for c in axes[r["section_layer"]]]
        model.lines.extend((r["section_layer"],p,True) for p in rings)
        triangles,_=geo.shell(rings,r["gross_m3"])
        model.meshes.append((r["solid_layer"],triangles))
    model.points=[("UG_NODES",tuple(n[k] for k in "xyz")) for n in net["nodes"]]
    total=math.fsum(e["length_m"] for e in net["airways"])
    net["metrics"].update(total_length_m=total,source_length_m=total)
    code=sm._digest([source["design_sha256"],receipt["model_sha256"],receipt["changes"],basis])
    source["origin"]="solidcraft_revision"
    source["name"]=net["name"]=source["name"]+" · 末端长度复核稿"
    source["design_sha256"]=source["conditions"]["design_sha256"]=net["design_sha256"]=code
    source["conditions_sha256"]=net["conditions_sha256"]=sm._digest(source["conditions"])
    net["spec"]["name"]="SC revision "+code[:12]+" - initial"
    net["warnings"]=["几何复核稿，旧断面和摩擦条件仅用于比对。须重查界线、交汇、采场关系和通风条件。"]
    return net,geo.Model.dxf(model)


def build(work,batch,previous,expected_sha256,model,model_sha256,basis):
    work=L.folder(work)
    need(isinstance(basis,str) and basis.strip() and len(basis)<=512 and basis.isprintable(),
         "需要本次调整的来源与用途。")
    receipt=check(work,previous,expected_sha256,model)
    need(model_sha256 and L.match(receipt["model_sha256"],model_sha256),"回件与核对时的摘要不符。")
    need(receipt["can_rebuild"],"没有可直接另建的末端长度变更。请先查看 link_solid_check。")
    root,meta,code=L._verified(work,previous,expected_sha256,kind="shared")
    need(meta["operation"]=="shared_from_report" and meta.get("project"),"只接受原报告联用批次。")
    p=L._source(work,meta["project"],meta["baseline_sha256"])[0]
    data=L.data(p/L.DRIFT,128*1024**2)
    net,dxf=_derive(root,data,receipt,basis)
    def create(out):
        folder=out/"shared"
        folder.mkdir()
        with (folder/"source.dxf").open("xb") as f:f.write(dxf)
        L.save(folder/"revision.json",dict(basis=basis,**receipt))
        sm.ng.build(folder/"source.dxf",folder/"mine")
        vent=L.mod("vent_bridge").create(net["spec"],out/"ventsim/model")
        L.save(out/"ventsim/drift_map.json",net)
        pairs=[sm._pair(s) for s in data["segments"]]
        parts=L.mod("drift_solid").build_many(data,pairs,out/"solidcraft")
        result=sm.integrate(out,data,net,teaching=meta["teaching"])
        need(result["verified"],"三软件未完成回读，未发布变更批次。")
        need(receipt==check(work,previous,code,model),"处理中回件或原联用批次发生变化。")
        return dict(operation="shared_from_solid",project=meta["project"],baseline_sha256=meta["baseline_sha256"],
                    native_sha256=meta["native_sha256"],teaching=meta["teaching"],units="m",
                    crs=data["crs"],z_datum=data["z_datum"],source_batch=previous,source_sha256=code,
                    model_sha256=receipt["model_sha256"],status="review",warnings=net["warnings"],
                    results=dict(shared=result,ventsim=vent,solidcraft=dict(verified=parts["verified"],
                                  status=parts["status"],requested=len(pairs),verified_count=len(pairs),
                                  note="改动记录见 shared/revision.json，原报告与旧批次保持不变。")))
    return L._publish(work,batch,create)
