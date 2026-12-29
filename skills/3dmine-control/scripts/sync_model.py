"""Canonical ENZ geometry for versioned mine working copies. No connection to field equipment."""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
import math
from pathlib import Path
import re
import shutil
from types import SimpleNamespace

import design_drifts as dr
import mine_link as L
from mine_link import need
import shared_model as shared
import solid_return
import vent_placement

EPS = 1e-7
EXPORT = {"3dmine":"shared/mine/geometry.3dp", "strings":"shared/mine/geometry.3ds",
          "ventsim":"ventsim/model/initial.vsm", "solidcraft":"shared/assembly/mine.sc"}
NAMES = {"3dmine":"geometry.3dp","strings":"geometry.3ds","ventsim":"network.vsm","solidcraft":"mine.sc"}
LABEL = {"3dmine":"3DMine 工程","strings":"3DMine 点线","ventsim":"Ventsim","solidcraft":"SolidCraft",
         "desk":"工作台","restore":"版本恢复","reset":"恢复副本","open":"创建","merge":"合并","fork":"另建方案"}
FLOW_NOTE = "独立试算只用于检查输入。VSM 的存档读数未证明本次原厂解算、收敛或生产适用性。"
digest = shared._digest

# Match the content digest of the training basis, never a user editable name or
# an airway number alone. Only the ENZ inputs travel with the skill. Saved F5
# values and file identities belong to the particular scenario that produced them.
YUNXIU = {
    "yunxiu_physical": ("51c03c85829a3a6d2eaa87bf74429e8df084fc537dcb1a2187c710f7c48076a6",
                        "1f6eb52e6bf2ffac811880862b0e7265c5a98253c485d12ea6a9d31fe753161e"),
    "yunxiu_air": ("0b844666f0f04b560de32d8b52e4311577b4f343583e40f5e7b82770a40d4198",
                   "d47bf5b5c858e809cd5c5051121acba8b3a9eb0422f9d142da364002e4145f00"),
}


def training_id(head):
    if head.get("teaching") is True and head.get("kind")=="network":
        return next((key for key,(pin,_) in YUNXIU.items() if head.get("source_sha256")==pin),None)


def check_training(key,base):
    need(isinstance(key,str) and key in YUNXIU,"请选择云岫实体井巷或通风教学。")
    pin,expected=YUNXIU[key]
    # Forks record their parents separately without changing the original inputs.
    need(isinstance(base,dict) and digest({k:v for k,v in base.items() if k!="forked_from"})==expected
         and base.get("pin")==pin and digest([base["spec"],base["placement"]])==pin,
         "教学模型来源与内置版不一致，请检查原始资料。")


def training(key):
    need(isinstance(key,str) and key in YUNXIU,"请选择云岫实体井巷或通风教学。")
    data=L.data(Path(__file__).resolve().parents[1]/"assets"/(key+".json"),128*1024)
    check_training(key,data)
    need("forked_from" not in data,"内置教学数据不能含分支来源。")
    return data


def example():
    """Two symmetric branches plus a return gallery and two editable terminal drifts."""
    info = dict(schema="mine-vent-placement/1",units="m",axes="ENZ",crs="星岚教学局部坐标系",
                z_datum="教学相对高程",axis_position="centre",up=[0,0,1],
                up_by_id={"1":[0,1,0],"9":[0,1,0]},teaching=True,
                source="虚拟教学风网。轴线取断面中心，竖井断面向北。不可作为实际矿山参数。")
    pts = dict(A=(-48,0,132), B=(-48,0,105), C=(-18,0,105), D=(8,24,111),
               E=(8,-24,99), F=(34,0,105), G=(56,0,105), H=(56,0,132),
               I=(4,-42,137), J=(34,24,111), K=(34,-24,99))
    nodes = [dict(id=k,x=x,y=y,z=z) for k,(x,y,z) in pts.items()]
    lines = [('AB','Intake shaft'),('BC','Intake'),('CD','North ramp'),('DF','North gallery'),
             ('CE','South ramp'),('EF','South gallery'),('FG','Return'),('HI','Upper return'),
             ('GH','Return shaft'),('IA','Upper link'),('DJ','North end'),('EK','South end')]
    ways = [dict(id=i,name=name,**{"from":p[0],"to":p[1]},width=4.,height=3.,k=.012)
            for i,(p,name) in enumerate(lines,1)]
    ways[0]['fixed_flow_m3s']=20.
    spec=dict(name="Xinglan training galleries",nodes=nodes,airways=ways)
    return dict(kind="network", name="星岚教学矿 · 井巷与风网",teaching=True,placement=info,
                spec=spec,source="内置矩形教学风网",pin=digest([spec,info]))


def from_batch(work,batch,expected,folder):
    need(isinstance(expected,str) and re.fullmatch(L.HASH,expected),"联用批次需提供保存的联动清单摘要。")
    root,meta,pin=L._verified(work,batch,expected,kind="shared")
    doc=L.data(root/"shared/model.json",64*1024**2)
    net=L.data(root/"ventsim/drift_map.json",128*1024**2)
    spec=net.get("spec")
    need(spec and 1<=len(doc["segments"])<=250,"须先补齐井巷的风阻条件和风路映射，再建立同步副本。")
    L.mod("vent_bridge").validate(spec)
    need(len(spec["airways"])==len(doc["segments"]),"原批次风路和分段数量不一致。")
    base=dict(name=doc["name"],teaching=bool(meta["teaching"]),spec=spec,source=batch,pin=pin)
    if meta["operation"]=="shared_from_vent":
        base.update(kind="network",placement=L.data(root/"shared/placement.json"))
    else:
        data=L.data(L.api().local(work/L.single(meta["project"]))/L.DRIFT,128*1024**2)
        if meta["operation"]=="shared_from_solid":
            previous,_,_=L._verified(work,meta['source_batch'],meta['source_sha256'],kind="shared")
            change=L.data(root/"shared/revision.json")
            derived,_=solid_return._derive(previous,data,change,change["basis"])
            need(derived['spec']==spec,"长度复核稿与原井巷的参数不一致。")
        base.update(kind="report",data=data)
        for key in ("shared/source.dxf","shared/mine/geometry.3dm","shared/mine/geometry.3dp",
                    "shared/mine/geometry.3ds","shared/mine/manifest.json","ventsim/drift_map.json"):
            target=folder/key
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/key,target)
            need(meta["files"][key]["sha256"]==L.sha(target),"来源在读取过程中发生变化。")
    # Preserve the first network's branch GUIDs so existing saved F5 files can be compared.
    key=doc.get("vsm")
    if key in ("ventsim/initial.vsm","ventsim/model/initial.vsm"):
        target=folder/"initial.vsm"
        shutil.copyfile(root/key,target)
        need(meta["files"][key]["sha256"]==L.sha(target),"原始 VSM 已变化。")
        L.mod("vent_bridge").check_geometry(spec,target,exact=True)
    need(pin==L.sha(root/L.MANIFEST),"读取时联动批次已变动。")
    return base


def xyz(spec):
    return {n["id"]:[n[d] for d in "xyz"] for n in spec["nodes"]}


def ways(spec):
    return {e["id"]:e for e in spec["airways"]}


def fields(spec):
    d={"node:"+k:pt for k,pt in xyz(spec).items()}
    d.update({f"edge:{e['id']}:{key}":e[key] for e in spec["airways"] for key in ("width","height","k")})
    d.update({f"edge:{e['id']}:control":e.get("control") for e in spec["airways"]})
    return d


def same(a,b):
    if a is None or b is None or isinstance(a,dict) or isinstance(b,dict):
        return a == b
    if isinstance(a,(list,tuple)):
        return isinstance(b,(list,tuple)) and len(a)==len(b)==3 and math.dist(a,b)<=EPS
    return math.isclose(a,b,abs_tol=1e-11,rel_tol=1e-10)


def finite(x):
    return type(x) in (float,int) and -1e9<=x<=1e9 and math.isfinite(x)


def describe(key):
    if key.startswith("node:"):return "节点 "+key[5:]+" 的坐标"
    _,i,f=key.split(":")
    return "风路 "+i+" 的"+{"width":"宽度","height":"高度","k":"摩擦系数","control":"通风设施"}[f]


def diff(a,b):
    old=fields(a)
    other=fields(b)
    need(old.keys()==other.keys(),"不支持增删节点、风路或修改拓扑。")
    return {k:v for k,v in other.items() if not same(old[k],v)}


def length_patch(row,value):
    need(row["length_editable"],"该段末端连接其他巷道，或属于多段路线。请在独立矩形风网中按节点调整。")
    need(finite(value) and 1e-5<=value<=100000,"长度须为米制正数并在建模范围内。")
    a,b=row['start_m'],row['end_m']
    return {"node:"+row['end_node']:[x+(y-x)*value/row["length_m"] for x,y in zip(a,b)]}


def manual(doc,items):
    need(type(items)==list and 1<=len(items)<=250,"请提供 1 至 250 个编辑项。")
    index={s["airway_id"]:s for s in doc["segments"]}
    result={}
    for item in items:
        need(type(item)==dict and set(item)=={"airway_id","field","value"} and type(item["airway_id"])==int
             and item["airway_id"] in index,"需指定本版风路号、字段与新值。")
        i,k,x=item['airway_id'],item['field'],item['value']
        row=index[i]
        if k=="length_m":p=length_patch(row,x)
        elif k in ("end_m","start_m"):
            need(type(x)==list and len(x)==3 and all(finite(i) for i in x),"坐标必须是东、北、高三个有限数值，单位 m。")
            p={"node:"+row[k[:-1]+"node"]:x}
        elif k in ("width_m","height_m","k_kg_m3"):
            need(finite(x) and x>0,"宽度、高度及摩擦系数须为正的有限数值。")
            p={f"edge:{i}:{k.split('_')[0]}":x}
        else:raise L.LinkError("不支持此同步字段。")
        for name,value in p.items():
            need(name not in result or result[name]==value,describe(name)+" 在同次输入中不一致。")
            result[name]=value
    constrained=[index[i['airway_id']] for i in items if i['field']=='length_m']
    for row in constrained:
        start="node:"+row['start_node']
        need(start not in result or same(result[start],row['start_m']),
             "同一段的起点和轴长不能同时修改。请分两次提交。")
    return result


def patch(base,spec,changes):
    """A node is atomic. Re-derive every incident airway. Never infer a new intersection."""
    out=deepcopy(spec)
    nodes={n['id']:n for n in out['nodes']}
    edge=ways(out)
    known=fields(out)
    for key,x in changes.items():
        need(key in known,"未知节点或属性。")
        if key.startswith('node:'):
            need(type(x)==list and len(x)==3 and all(finite(i) for i in x),"坐标必须是东、北、高三个有限数值，单位 m。")
            nodes[key[5:]].update(zip("xyz",x))
        else:
            _,i,k=key.split(':')
            if k=="control":
                e=edge[int(i)]
                need(base["kind"]=="network" and "fixed_flow_m3s" not in e,
                     "仅可在风网中的无源实际井巷上设置通风设施。")
                if x is None:
                    e.pop("control",None)
                else:
                    e["control"]=deepcopy(L.mod("vent_bridge").VC.validate(x))
                continue
            need(finite(x) and x>0,"宽度、高度及摩擦系数须为正的有限数值。")
            need(base['kind']=='network' or k=='k',"报告断面由井巷资料控制，不得把等效风路宽高当作开挖尺寸。")
            edge[int(i)][k]=x
    L.mod('vent_bridge').validate(out,solve=any("control" in e for e in out["airways"]))
    pts=xyz(out)
    origin=xyz(base["spec"])
    moved={k for k in pts if not same(pts[k],origin[k])}
    if moved:
        lines=[]
        for e in edge.values():
            u,v=e['from'],e['to']
            a,b=pts[u],pts[v]
            length=math.dist(a,b)
            need(1e-5<=length<=100000,"坐标导致轴线过短或过长。")
            lines.append(SimpleNamespace(a=a,b=b,length=length,nodes={u,v},id=e["id"]))
        for i,a in enumerate(lines):
            for b in lines[i+1:]:
                if moved & (a.nodes|b.nodes):
                    need(len(dr.axis_intersection(a,b))==len(a.nodes & b.nodes),
                         f"风路 {a.id} 与 {b.id} 的交点发生变化，须先在设计中重划节点。")
    if base["kind"]=="report":
        if "layout_origin" in base:
            import sync_layout
            sync_layout.check(base)
        else:_report_edits(base,out)
    return out


def _report_edits(base,spec):
    source=base["data"]
    parts=Counter(s["route"] for s in source["segments"])
    degree=Counter(e[d] for e in spec["airways"] for d in ("from","to"))
    links={shared._pair(e):e for e in source['network']}
    by_nodes={(e["from"],e["to"]):e for e in spec["airways"]}
    pts=xyz(spec)
    edits=[]
    for s in source["segments"]:
        n=links[shared._pair(s)]
        u,v=str(n["start_node"]),str(n["end_node"])
        a,b=pts[u],pts[v]
        need(same(a,s['start']),"报告井巷起点不可移动。请在设计参数中重定路线。")
        if same(b,s['end']):continue
        need(degree[v]==1 and parts[s["route"]]==1,"报告仅允许单一直段的自由末端改长。")
        tip=math.dist(a,b)
        want=[p+(q-p)*tip/s['length_m'] for p,q in zip(s['start'],s['end'])]
        need(same(b,want),"报告井巷须沿原轴向改长，不允许偏移、反向或改变断面。")
        edits.append(dict(route=s['route'],segment=s['segment'],airway_id=by_nodes[(u,v)]['id'],
                          end_node=v,before_end_m=s["end"],after_end_m=b,after_m=tip))
    return edits

def _geometry(seed,base,spec):
    if base["kind"]=="network":
        place=base["placement"]
        return vent_placement.from_network(spec,place,digest(spec),digest(place))
    if "layout_origin" in base:
        import sync_layout
        return sync_layout.geometry(seed,base,spec)
    edits=_report_edits(base,spec)
    data=deepcopy(base['data'])
    if edits:
        net,dxf=solid_return._derive(seed,data,dict(model_sha256=digest(spec),changes=edits),"同步几何复核稿")
    else:
        net=L.data(seed/"ventsim/drift_map.json",128*1024**2)
        dxf=(seed/"shared/source.dxf").read_bytes()
    need(xyz(net["spec"])==xyz(spec),"复核几何与风路端点不符。")
    return data,net,dxf


def mark_control(row, edge):
    """Use the design axis even when a native save has reversed the flow."""
    row.pop("control",None)
    if "control" in edge:
        value=row.get("saved_m3s")
        if value is None:value=row.get("independent_m3s")
        row["control"]=L.mod("vent_bridge").VC.summary(edge,row["start_m"],row["end_m"],value)


def _segments(folder,data,net,spec,assembly,vr,flow,saved):
    if folder is not None:axes,meshes=shared._mine_files(folder)
    bodies=shared._index(assembly['items'],shared._pair,'总装编号')
    routes=shared._index(data["routes"],lambda x:x['route'],'井巷号')
    edges=shared._index(net['airways'],shared._pair,'风路')
    degree=Counter(e[k] for e in spec['airways'] for k in ('from','to'))
    sizes=Counter(s["route"] for s in data['segments'])
    airs,coords=ways(spec),xyz(spec)
    ds=L.mod("drift_solid")
    rows=[]
    for s in data['segments']:
        pair=shared._pair(s)
        route=routes[s['route']]
        t,want=ds._prepare(data,*pair)
        body=bodies[pair]
        i=edges[pair]["id"]
        e=airs[i]
        need(e['from']==edges[pair]['from'] and e['to']==edges[pair]['to'] and
             math.dist(coords[e['from']],s['start'])<EPS and math.dist(coords[e['to']],s['end'])<EPS,
             "井巷与风网三维坐标不匹配。")
        # Draft calculations do not read, generate or certify a native project.
        error=shared._mine_segment(axes,meshes,route,s,t) if folder is not None else None
        local=body['local_to_assembly_mm']
        for z,tag in [(0,"start"),(want['length_mm'],"end")]:
            world=[o+(u[3]+u[2]*z)/1000 for o,u in zip(assembly['origin_m'],local)]
            need(math.dist(world,s[tag])<EPS,"总装与矿区坐标不一致。")
        record=vr.get(i,{})
        possible=degree[e['to']]==1 and sizes[s['route']]==1 and abs(s["miter_delta_m3"])<1e-6
        rows.append(dict(airway_id=i,airway_name=e['name'],guid=record.get("GUID"),
            start_node=e['from'],end_node=e['to'],start_m=s["start"],end_m=s["end"],
            route=pair[0],segment=pair[1],length_m=s['length_m'],shape=t['shape'],
            profile=t['profile'],axis_layer=route['axis_layer'],mesh_layer=route['solid_layer'],
            section_layer=route['section_layer'],body=body['body'],length_parameter=body['length_parameter'],
            length_editable=possible,width_m=e['width'],height_m=e['height'],k_kg_m3=e['k'],
            fixed_flow_m3s=e.get('fixed_flow_m3s'),independent_m3s=flow.get(i),saved_m3s=saved.get(i),
            mesh_area_m2=s['normal_area_m2'],vent_area_m2=e['width']*e['height'],
            equivalent=bool(edges[pair]['rectangle'].get('approximate')),u_axis=t['u_axis'],v_axis=t['v_axis'],
            section_xy_mm=t['section_xy_mm'],prism_m3=want['volume_m3'],mine_error_m=error))
        mark_control(rows[-1],e)
    need(len(rows)==len(airs)==len({s['airway_id'] for s in rows}) and (not vr or set(vr)==set(airs)),
         "总装、图层与风路未形成一一对应。")
    return rows


def preview():
    base=example()
    sp=base['spec']
    data,net,_=_geometry(None,base,sp)
    rows=[]
    for n,(s,e,r) in enumerate(zip(data['segments'],net['airways'],data['routes']),1):
        edge=ways(sp)[e['id']]
        rows.append(dict(airway_id=e['id'],airway_name=edge['name'],start_node=edge['from'],end_node=edge['to'],
            start_m=s['start'],end_m=s['end'],length_m=s['length_m'],width_m=edge['width'],height_m=edge['height'],
            k_kg_m3=edge['k'],axis_layer=r['axis_layer'],body=f'S{n:04d}',route=s['route'],segment=1,
            shape="rectangle",mesh_area_m2=s['normal_area_m2'],vent_area_m2=e['area_m2'],length_editable=n in (11,12),
            length_parameter=f'Length_S{n:04d}',u_axis=s['u_axis'],v_axis=s['v_axis'],
            section_xy_mm=[[-2000,-1500],[2000,-1500],[2000,1500],[-2000,1500]],
            fixed_flow_m3s=edge.get('fixed_flow_m3s')))
    return dict(segments=rows,name=base["name"],kind=base["kind"],teaching=True,metrics=net['metrics'],
                crs=data['crs'],z_datum=data['z_datum'],flow_source='none',components={})


def tagged_dxf(raw,tag):
    # The pre-existing node layer survives native saves. Keep all editable axis names unchanged.
    need(re.fullmatch("[A-F0-9]{16}",tag),"几何代号无效。")
    blob,n=re.subn(rb"(?m)^UG_NODES(?=\r?$)",b"UG_NODES_MC_"+tag.encode("ascii"),raw)
    need(n>0,"找不到联用节点层，不能识别软件保存来源。")
    return blob


def can_solve(base,spec,metrics):
    if base["kind"]!="network" or not metrics["cycles"] or not metrics["fixed_branches"]:return False
    try:L.mod("vent_bridge").validate(spec,solve=True)
    except ValueError:return False
    return True


def draft_pin(session,revision,spec):
    return digest(["mine-plan/1",session,revision,spec])


def check_observation(spec,values):
    """Reject resets, partial or inconsistent observations on the supported closed network."""
    need(set(values)==set(ways(spec)) and all(finite(q) for q in values.values()),
         "风量记录不完整或含无效值。")
    need(any(abs(q)>1e-8 for q in values.values()),"全零风量是初值，不能覆盖已保存的读数。")
    for edge in spec["airways"]:
        if (edge.get("control") or {}).get("state")=="sealed":
            need(abs(values[edge["id"]])<=1.e-9, f"V{edge['id']:03d} 完全密闭风路的风量应为零。")
    if not any("fixed_flow_m3s" in e for e in spec["airways"]):return
    balance=Counter()
    for edge in spec["airways"]:
        q=values[edge["id"]]
        fixed=edge.get("fixed_flow_m3s")
        if fixed is not None:
            need(q>0 and abs(q-fixed)<=min(.05,fixed*.01),
                 f"风路 {edge['id']} 的读数与指定风量不符，请核对边界并重新计算。")
        balance[edge["from"]]-=q
        balance[edge["to"]]+=q
    worst=max(balance,key=lambda n:abs(balance[n]))
    need(abs(balance[worst])<=.05,
         f"节点 {worst} 的风量不平衡量为 {abs(balance[worst]):.6g} m³/s，超过联用核对限值 0.05 m³/s。")


def mark_air(base, rows, metrics):
    link = base.get("report_air")
    if not link:
        return
    virtual = set(link["external_ids"])
    for r in rows:
        i = r["airway_id"]
        original = link["original"].get(str(i))
        r["role"] = "external" if i in virtual else "retained" if original else "added"
        if original:
            r["source_route"], r["source_segment"] = original
    for role in ("retained", "added", "external", "physical"):
        group = [r for r in rows if (r["role"] != "external" if role == "physical" else r["role"] == role)]
        metrics[role+"_airways"] = len(group)
        metrics[role+"_length_m"] = math.fsum(r["length_m"] for r in group)
    need(metrics["retained_airways"] == len(link["original"]) and
         metrics["external_airways"] == (0 if link["variant"] == "physical" else len(virtual)),
         "原井巷或外部边界段数和补充表不符。")


def make(seed,base,spec,out,*,last=None,observation=None):
    """Materialize a fresh revision. No CAD document supplied by the editor is ever executed."""
    vent=L.mod("vent_bridge")
    controls=sum("control" in edge for edge in spec["airways"])
    metrics=vent.validate(spec,solve=bool(controls))
    if controls:metrics["controls"]=controls
    data,net,dxf=_geometry(seed,base,spec)
    pairs=[shared._pair(s) for s in data['segments']]
    folder=out/"shared"
    folder.mkdir()
    da=L.mod('drift_assembly')
    geom=digest([data['crs'],data['z_datum'],[(s['start'],s['end'],s['u_axis'],s['v_axis']) for s in data['segments']],
                 [p['points'] for p in data['profiles']]])
    prev=last[1] if last else {}
    same_geometry=bool(prev.get('generation') and prev.get('geometry_sha256')==geom)
    from uuid import uuid4
    generation=prev['generation'] if same_geometry else uuid4().hex[:16].upper()
    f=folder/"source.dxf"
    f.write_bytes(tagged_dxf(dxf,generation))
    shared.ng.build(f,folder/"mine")
    if same_geometry and prev["components"]["solidcraft"]:
        shutil.copytree(last[0]/'shared/assembly',folder/'assembly')
        assembly=L.data(folder/"assembly/assembly.json")
        need(assembly["sc_sha256"]==L.sha(folder/"assembly/mine.sc") and
             assembly["step_sha256"]==L.sha(folder/"assembly/mine.step"),"复用总装时发现变动。")
        _,index=da.plan(data,pairs)
        need(index["items"]==assembly["items"],"复用总装与几何参数不一致。")
    else:
        assembly=da.build(data,pairs,folder/"assembly",live=True,generation=generation)
    vdir=out/'ventsim/model'
    solve=can_solve(base,spec,metrics)
    if prev.get('spec')==spec and prev["components"]["ventsim"]:
        shutil.copytree(last[0]/'ventsim/model',vdir)
        verification=L.data(vdir/"summary.json")
    else:
        verification=vent.create(spec,vdir,solve=solve)
    if not last and "forked_from" not in base and (seed/"initial.vsm").is_file():
        # Known, pinned VSM from the sealed source. Preserve its GUIDs when comparing prior saves.
        initial=seed/"initial.vsm"
        info,_=vent.read(initial)
        need(not info["static_configured"],"不接受携带静态脚本的输入。")
        shutil.copyfile(initial,vdir/"initial.vsm")
        verification.update(initial_verified=True,geometry=vent.check_geometry(spec,vdir/"initial.vsm",exact=True))
        import json
        (vdir/"summary.json").write_text(json.dumps(verification,ensure_ascii=False,indent=2),"utf8")
    flow={}
    if solve:
        flow={row["id"]:row["flow_m3s"] for row in L.data(vdir/"independent.json")["airways"]}
    actual={}
    if (vdir/"initial.vsm").exists():
        vent.check_geometry(spec,vdir/"initial.vsm",exact=True)
        actual={int(a["Unique No"]):a for a in vent.read(vdir/"initial.vsm")[1]}
    components={"3dmine":True,"strings":True,"ventsim":bool(actual),"solidcraft":bool(assembly['verified'])}
    if last:
        need(all(not enabled or components[k] for k,enabled in prev["components"].items()),
             "原来可用的原生组件已不可用，保留上一版，待组件恢复再同步。")
    saved={}
    flips=[]
    if observation is not None:
        need(prev.get("spec")==spec and actual,"风量回件必须和当前未变更的参数对应。")
        copy=out/"ventsim/saved.vsm"
        copy.write_bytes(observation)
        info,table,returned=vent.axis_snapshot(spec,vdir/"initial.vsm",copy,complete=True)
        flips=returned["reversed_airways"]
        need(not info['static_configured'] and all(str(actual[int(a['Unique No'])]['GUID']).lower()==a['GUID'].lower()
             for a in table),"存档与本版风路标识不相符。")
        saved={int(a['Unique No']):float(a['Quantity']) for a in table}
        check_observation(spec,saved)
    rows=_segments(out,data,net,spec,assembly,actual,flow,saved)
    metrics.update(total_length_m=math.fsum(s['length_m'] for s in rows),vertices=assembly.get('verified_vertices',0))
    files={k:p for k,p in EXPORT.items() if components[k]}
    if observation is not None:files['ventsim']='ventsim/saved.vsm'
    note=[FLOW_NOTE]
    if controls:note.append(f"含 {controls} 处被动通风设施。位置从设计起点起算。密闭按零通流处理，风窗仅表达等效附加风阻。")
    if flips:
        note.append("Ventsim 另存时对调了 "+str(len(flips))+" 条无源风路的两端。存档读数已按原轴向带符号显示，保留原始文件。")
    if not actual:note.append("缺少匹配的 Ventsim 模板，仅生成网络数据。")
    if not assembly['verified']:note.append(assembly['reason']+"，仅生成 SolidCraft 建模命令。")
    if not solve:note.append("未进行独立试算，请核对边界、回路和通风条件。")
    if base["kind"]=="report" and "layout_origin" not in base:note.append("保留原报告。自由端改变后须复查边界、交汇、采场关系与通风条件。")
    doc=dict(schema="mine-sync-model/1",name=base['name'],kind=base['kind'],teaching=base["teaching"],
             source_kind="report_drifts" if base['kind']=="report" else "explicit_rectangular_network",
             crs=data["crs"],z_datum=data["z_datum"],origin_m=assembly["origin_m"],geometry_sha256=geom,
             segments=rows,spec=spec,generation=generation,metrics=metrics,components=components,files=files,verified=all(components.values()),
             flow_source="saved" if saved else "independent" if flow else "none",native_solver_verified=False,
             production_approval=False,warnings=note)
    if "layout_origin" in base:
        doc.update(source_kind="layout_study",layout_origin=base["layout_origin"])
        note.append("独立巷道设计方案。沿用报告断面，矿界、采场、净距与通风条件待复核。")
    if "report_air" in base:
        doc["report_air"]=base["report_air"]
        doc["source_kind"]="supplemented_report"
        mark_air(base,rows,metrics)
        if spec.get("surface_elevation_m") is None:
            note.append("未注明地表标高，VSM 模板环境不能用于项目。请回原会话补表再准备 F5。")
        if base["report_air"]["variant"]=="air":
            note.append("通风方案含计算条件，外部支路仅作示意。核对掘进长度请使用同组实体井巷。")
        else:
            note.append("实体井巷版排除外部支路及指定风量，不用于判断通风效果。")
    if saved:doc["saved_axes"]=dict(flow_axis="source",reversed_airways=flips,
                                    max_endpoint_error_m=returned["max_endpoint_error_m"])
    import sync_quantities as quantities
    metrics["quantity"]=quantities.confirm(base,doc,out,dxf)
    if not metrics["quantity"]["verified"]:
        note.append("井巷合并体积待核。"+metrics["quantity"]["reason"])
    L.save(out/"model.json",doc)
    return doc
