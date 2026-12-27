"""Bounded file bridge for the local Ventsim DESIGN service. No connection to equipment."""
from __future__ import annotations
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory
import ventsim
import drift_network
import vent_controls as VC

SCRIPT=Path(__file__).resolve().parent
DEFAULT=Path(r"C:\Program Files\Ventsim DESIGN 6")
APPLICATION="83c1c2895eb1e9147fc3864b0da5be6db66928c8279d0af5d8f9441a32fd55dc"
TEMPLATE="e5ab534843deaeacdd9a94f503f1e13b1214e4acce23d50da73749712230b322"
MIB=1024*1024
BANNER="只用于 Ventsim DESIGN 离线模拟。未向真实设备发送指令，未证明原厂重算、收敛或生产适用性。"
EXTRA=("QuantityFix","Branch Flags","Perimeter","kFactor","Resistance","Shape Type",
       "GUID","Show Flag","Primary Layer","Secondary Layer","Branch Flags2","Fan Type","Fan Numbers",
       "shock factor","Pressure From","Pressure To","Calc Sim Pressure","Pressure Fix")
class VError(ValueError):pass

def require(test,msg):
    if not test:raise VError(msg)

def _script(key):
    require(key in ("solve-network","build-model","check-solution"),"未知程序。")
    path=SCRIPT/(key+".py")
    spec=importlib.util.spec_from_file_location(key.replace("-","_"),path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def _asset(path,pin):
    try:
        if os.name!="nt" or len(path.drive)!=2 or not path.is_absolute() or ".." in path.parts:return False
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor)!=3:return False
        if any(getattr(p.lstat(),"st_file_attributes",0)&0x400 for p in (path,*path.parents)):return False
        return path.is_file() and 0<path.stat().st_size<256*MIB and ventsim.sha256(path)==pin
    except (OSError,RuntimeError,ValueError):
        return False

def home():
    return Path(os.environ.get("VENTSIM_DESIGN_HOME","").strip() or DEFAULT)

def template():
    path=home()/"examples/DemoMine.vsm"
    require(_asset(path,TEMPLATE),"未找到已核对的 DemoMine.vsm，保留几何清单。请检查本机 VENTSIM_DESIGN_HOME。")
    return path

def status():
    exe=home()/"VVentsim.exe"
    t=_asset(home()/"examples/DemoMine.vsm",TEMPLATE)
    app=_asset(exe,APPLICATION)
    return dict(product="Ventsim DESIGN 6",application_match=app,version="6.0.1.8" if app else None,
                program=str(exe) if app else None,template_match=t,can_create_vsm=t,
                can_read_saved=True,license_checked=False,native_solver_verified=False,device_control=False,
                f5_available=None, blocked_editions=["Viewer","查看器"],
                preflight="实机核实帮助 → 关于的版本类型和运行、另存菜单。Viewer 不能验收 F5。"
                          "用 vent_f5_prepare 取零初值副本，核对焦点、解算、另存与重开。",note=BANNER)

def _file(p,data):
    with p.open("xb") as fp:fp.write(data)

def _json(p,obj):
    _file(p,(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())

def _csv(p,fields,rows):
    with p.open("x",encoding="utf-8-sig",newline="") as fp:
        w=csv.DictWriter(fp,fieldnames=fields,extrasaction="ignore")
        w.writeheader()
        for row in rows:
            cells={}
            for k in fields:
                cell=row.get(k,"")
                if isinstance(cell,str) and cell.lstrip().startswith(("=","+","-","@")):
                    if not re.fullmatch(r"[-+]?\d+(?:\.\d*)?(?:[Ee][+-]?\d+)?",cell):cell="'"+cell
                cells[k]=cell
            w.writerow(cells)

def _name(value):
    return isinstance(value,str) and 0<len(value)<=200 and value==value.strip() and not re.search(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]",value)

def _num(v):
    return type(v) in (int,float) and -1e10<v<1e10 and math.isfinite(v)

def validate(spec, *, solve=False):
    require(isinstance(spec,dict) and {"name","nodes","airways"}<=spec.keys()<=
            {"name","nodes","airways","surface_elevation_m"} and _name(spec["name"]),
            "风网须指定名称、节点和风路，可另给有依据的地表标高 surface_elevation_m。")
    if "surface_elevation_m" in spec:
        z=spec["surface_elevation_m"]
        require(_num(z) and abs(z)<=1e9,"地表标高必须是矿区坐标系中以米计的有限数值。")
    nodes=spec["nodes"]; ways=spec["airways"]
    require(isinstance(nodes,list) and isinstance(ways,list) and 1<=len(ways)<= (250 if solve else 5000)
            and 2<=len(nodes)<=5001,"建模请提供 1～5000 条风路，独立试算限 250 条。")
    xyz={}; used=set(); seen=set()
    for n in nodes:
        require(isinstance(n,dict) and set(n)=={"x","y","z","id"} and _name(n["id"]) and n["id"] not in xyz,
                "节点 ID 须为不重复的非空字符串，坐标字段为 x、y、z。")
        value=tuple(n[a] for a in "xyz")
        require(all(_num(c) and abs(c)<=1e9 for c in value) and value not in used,"节点坐标重复或无效。")
        used.add(value);xyz[n["id"]]=value
    keys={"id","from","to","width","height","k","name"}
    links=set();graph={key:set() for key in xyz};fixed=0
    for a in ways:
        require(isinstance(a,dict) and keys<=a.keys()<=keys|{"fixed_flow_m3s","control"} and _name(a["name"]),
                "每段须有 id、name、from、to、width、height 和 k。可另给定风量边界或被动设施 control。")
        i=a["id"];u=a["from"];v=a["to"]
        require(type(i)==int and 0<i<=2147483647 and i not in seen and _name(u) and _name(v)
                and u in xyz and v in xyz and u!=v and frozenset((u,v)) not in links,
                "风路 ID、首尾节点冲突，或两节点间存在重复线段。")
        seen.add(i);links.add(frozenset((u,v)))
        require(all(_num(a[k]) and a[k]>0 for k in ("width","height","k")),"矩形断面和摩擦系数需有正的有限数值。")
        width,height,k=a["width"],a["height"],a["k"]
        area=width*height
        require(area>1e-12 and math.isfinite(k*math.dist(xyz[u],xyz[v])*2*(width+height)/area**3),
                "断面过小或风阻超出数值范围。")
        if "control" in a:
            require("fixed_flow_m3s" not in a, f"V{i:03d} 是定风量边界，不能设置设施。")
            try:VC.validate(a["control"])
            except ValueError as ex:raise VError(f"V{i:03d} {ex}") from ex
        if "fixed_flow_m3s" in a:
            q=a["fixed_flow_m3s"]
            require(_num(q) and q>0,"固定风量应为正数，方向由首尾节点决定。");fixed+=1
        if not solve or ("fixed_flow_m3s" not in a and not VC.blocked(a)):
            graph[u].add(v);graph[v].add(u)
    work=[next(iter(graph))];visited=set(work)
    while work:
        for n in graph[work.pop()]:
            if n not in visited:visited.add(n);work.append(n)
    require(not solve or fixed>0,"没有固定风量边界。请保留初始模型，不进行试算。")
    if solve and visited!=set(xyz) and any(VC.blocked(e) for e in ways):
        missing="、".join(sorted(set(xyz)-visited)[:6])
        raise VError(f"完全密闭切断了无源通路，节点 {missing} 等不再连通。请复核设施位置、漏风依据和边界。")
    require(visited==set(xyz),"要求风路连通。独立试算还要求去掉指定风量支路后各节点依然连通。")
    return dict(nodes=len(xyz),airways=len(ways),cycles=len(ways)-len(xyz)+1,fixed_branches=fixed)

def read(path,*,complete=False):
    """Only decode the named file. No model-supplied paths, expressions or embedded actions."""
    st=path.lstat()
    require(stat.S_ISREG(st.st_mode) and not getattr(st,"st_file_attributes",0)&0x400
            and st.st_nlink==1 and 0<st.st_size<=64*MIB,"需要本地普通 VSM 文件，限 64 MiB。")
    raw=path.read_bytes()
    packed=raw.startswith(b"\x1f\x8b")
    info=dict(sha256=hashlib.sha256(raw).hexdigest(),compressed=packed,static_configured=False,
              native_solver_verified=False,result_type="saved_state",note=BANNER)
    stream=gzip.GzipFile(fileobj=io.BytesIO(raw)) if packed else io.BytesIO(raw)
    fields=None; indexes=None;rows=[]; ids=set();main=False;closed=False;size=0;script=False
    env_next=None
    terminators=[]
    presets=None
    display_rows=[]
    reading_presets=False
    payload=hashlib.sha256() if complete else None
    final=False
    with stream:
        for seq in range(300000):
            part=stream.readline(2*MIB+1)
            if not part:break
            size+=len(part)
            require(len(part)<=2*MIB and size<=128*MIB,"VSM 解压内容超过上限。")
            line=part.rstrip(b"\r\n").decode("utf-8-sig")
            require("\x00" not in line,"VSM 内容包含空字符。")
            if complete:
                # Compare decoded records, independent of container headers, BOM and CRLF.
                payload.update(line.encode("utf-8")+b"\n")
                require(not final or not line.strip(),"VSM 文件结束后仍有数据。")
                if line=="ENDFILE":
                    require(closed and not main and not script,"VSM 结束标志异常。")
                    final=True
                    continue
                if line.startswith("END\t"):
                    require(0<len(line)<=192 and len(terminators)<4096,"VSM 表标记超限。")
                    terminators.append(line)
            if line=="HEATPHYSICALS":
                require(env_next is None, "环境设置重复。")
                env_next=seq+2
            elif env_next is not None and seq==env_next-1:
                if line!="Description":env_next=-1
            elif seq==env_next and info.get("format")=="4.0":
                env=line.split("\t")
                if len(env)==28 and env[0]=="":
                    level=float(env[1])
                    require(math.isfinite(level) and abs(level)<=1e9,"地表标高数值无效。")
                    info["stored_surface_m"]=level
            if seq==0:
                head=line.split("\t")
                require(len(head)>=2 and head[0] and len(head[1])<=500,"不支持此 VSM 文件头。")
                info.update(format=head[0][:32],title=head[1])
            if line=="RESISTANCES" and not script:
                require(presets is None and not main,"风阻预设表重复或位置错误。")
                presets={};reading_presets=True;continue
            if line=="END\tRESISTANCES" and reading_presets:
                try:info["resistance_grid_numbered"]=VC.verified_grid(presets,display_rows)
                except ValueError as ex:raise VError(str(ex)) from ex
                reading_presets=False;continue
            if reading_presets:
                require(len(line)<=65536 and not line.startswith(("END\t","MAIN\t","STATICSCRIPT")),
                        "风阻预设表未完整结束。")
                try:VC.preset_record(presets,line,display_rows=display_rows)
                except ValueError as ex:raise VError(str(ex)) from ex
                continue
            if line=="STATICSCRIPT":script=True;continue
            if line=="END\tSTATICSCRIPT":script=False;continue
            if script and line.strip():info["static_configured"]=True
            if line.startswith("MAIN\t"):
                require(fields is None,"MAIN 表重复。")
                fields=line.split("\t")
                require(len(fields)<=2048 and all(fields.count(f)==1 for f in ventsim.REQUIRED),
                        "MAIN 缺少唯一编号、名称、长度或风量。")
                extra=("Resistance Type","Pressure Fan","Fan Power","Resistance Total") if complete else ()
                indexes={f:fields.index(f) for f in (*ventsim.COLUMNS,*EXTRA,*extra,"Resistance Type",
                         "Orifice","regulatorType","regulatorOpening","regulatortargetflow",
                         "iconpos","Notes","Resistance Total","shock Type") if f in fields}
                if complete:
                    require(all(f in indexes for f in extra) and fields[-1]=="","VSM 主表字段与联用格式不符。")
                require(all(fields.count(f)==1 for f in indexes),"风路字段重复。")
                main=True;continue
            if not main:continue
            if line=="END\tMAIN":main=False;closed=True;continue
            row=line.split("\t")
            if complete:require(len(row)==len(fields)-1,"VSM 风路记录列数不完整。")
            require(len(row)>max(indexes.values()) and len(rows)<60000,"风路数据截断或超限。")
            values={k:row[j] for k,j in indexes.items()}
            uid=values["Unique No"]
            require(re.fullmatch("[0-9]{1,10}",uid) and int(uid)>0 and int(uid) not in ids,"风路唯一编号无效或重复。")
            for k,v in values.items():
                require(len(v)<=512,"风路字段过长。")
                if k in ("X1","Y1","Z1","X2","Y2","Z2","Quantity","Width","Height","Length","Area","Perimeter","kFactor"):
                    require(math.isfinite(float(v)),"风量或几何字段不是有限数值。")
            ids.add(int(uid));rows.append(values)
        else:raise VError("VSM 文件行数超过上限。")
    require(not reading_presets,"风阻预设表未完整结束。")
    if presets:info["control_presets"]={i:x for i,x in presets.items() if x}
    require(closed and rows and not main,"未找到完整的非空 MAIN 风路表。")
    if complete:
        require(final and info["format"]=="4.0" and "END\tMAIN" in terminators,
                "需要已写完的 VSM 4.0 文件，缺少结束标志或版本不兼容。")
        info["payload_sha256"]=payload.hexdigest()
        info["table_sha256"]=hashlib.sha256("\n".join(terminators).encode("utf8")).hexdigest()
    info.update(fields=list(indexes),airways=len(rows))
    return info,rows

def inspect(path,airway=None,offset=0,limit=12):
    info,rows=read(path)
    if airway is not None:
        rows=[r for r in rows if int(r["Unique No"])==airway]
        require(len(rows)==1,"未找到此 Unique No 风路。")
    return dict(**info,rows=rows[offset:offset+limit],next_offset=offset+limit if offset+limit<len(rows) else None)

def report(path,out):
    info,rows=read(path)
    out.mkdir(parents=True,exist_ok=False)
    _csv(out/"airways.csv",info["fields"],rows)
    _json(out/"saved.json",info)
    return dict(**info,files=["airways.csv","saved.json"])

def check_geometry(spec,path,*,exact=False):
    info,rows=read(path)
    return _geometry_rows(spec,info,rows,exact=exact)


def check_selection(edge,row):
    """Give a specific recovery hint only for the exact extra state seen in a paired Save As."""
    expected=261 if "fixed_flow_m3s" in edge else 257
    if int(row.get("Branch Flags","-1"))==expected+0x20000:
        raise VError(f"V{edge['id']:03d} 支路状态比约定值多 0x20000。"
                         "本机曾在属性栏选中时复现。请关闭风路属性栏、取消选择，"
                         "再另存到新文件重新核对。本次未接收。")
    return expected


def _geometry_rows(spec,info,rows,*,exact=False,site_origins=None):
    validate(spec)
    if "surface_elevation_m" in spec:
        require(abs(info.get("stored_surface_m",math.inf)-spec["surface_elevation_m"])<=.001,
                "另存件缺少可核对的地表标高，或与指定矿区基准不符。")
    xy={n['id']:tuple(n[k] for k in 'xyz') for n in spec["nodes"]}
    tab={int(r["Unique No"]):r for r in rows}
    require(len(rows)==len(spec["airways"]),"原始风路数与回件不一致。")
    maximum=0.
    for edge in spec["airways"]:
        r=tab.get(edge["id"])
        require(r is not None,"风路编号变化。")
        u,v=xy[edge["from"]],xy[edge["to"]]
        checks={"Width":edge["width"],"Height":edge["height"],"Length":math.dist(u,v),
                "Area":edge["width"]*edge["height"],"Perimeter":2*(edge["width"]+edge["height"]),
                "kFactor":edge["k"],"QuantityFix":edge.get("fixed_flow_m3s",0)}
        for j,point in enumerate((u,v),1):
            cur=tuple(float(r[axis+str(j)]) for axis in "XYZ")
            err=math.dist(cur,point)
            require(err<=(1e-8 if exact else 0.002),"同号风路对应的端点或方向已变化。")
            maximum=max(maximum,err)
        for label,want in checks.items():
            require(label in r and math.isclose(float(r[label]),want,rel_tol=1e-10 if exact else 1e-5,
                    abs_tol=(1e-10 if exact else {"Length":0.002,"kFactor":1e-8}.get(label,1e-5))),
                    "风路长度、断面、摩擦参数或固定风量与输入不一致。")
        require(float(r.get("shock factor","nan"))==0,"回件含未建模的局部损失。")
        require(float(r.get("Pressure Fix","nan"))==0 and float(r.get("Shape Type","nan"))==0,
                "回件含未建模的定压条件或断面形状变化。")
        require(int(r.get("Branch Flags","-1"))==check_selection(edge,r),
                "回件支路状态或定风量标志变化，请逐项复核。")
        require(all(float(r.get(k,0))==0 for k in ("Orifice","regulatorType","regulatorOpening","regulatortargetflow")),
                "存在当前方案未描述的原生孔口或调节曲线。")
        try:VC.verify_native(edge,info,r,issued_at=(site_origins or {}).get(edge["id"]))
        except (KeyError,ValueError) as exc:raise VError(str(exc)) from exc
        if exact:
            require(float(r["Quantity"])==0,
                    "初始风路状态不一致。")
    return dict(checked=len(rows),max_endpoint_error_m=maximum,model_sha256=info["sha256"])

def check(spec,path,flows=False):
    info,rows=read(path)
    geo=_geometry_rows(spec,info,rows)
    return _check_rows(spec,path,info,rows,geo,flows)


def _check_rows(spec,path,info,rows,geo,flows):
    data=dict(ok=True,geometry=geo,flow_tested=False,native_solver_verified=False,note=BANNER)
    if flows:
        validate(spec,solve=True)
        require(info["sha256"]==geo["model_sha256"],"回件在复查期间发生变化。")
        item=_script("check-solution").evaluate_rows(spec,rows,0.05,0.1,model=str(path),digest=info["sha256"])
        require(ventsim.sha256(path)==geo["model_sha256"],"回件在复查期间发生变化。")
        data.update(ok=item["checked_conditions_passed"],flow_tested=True,
                    fixed_and_continuity=item["fixed_flow_and_continuity_passed"],
                    max_node_residual_m3s=max(map(abs,item["node_residual_m3s"].values())),
                    max_loop_residual_pa=item["max_passive_loop_pressure_residual_pa"],
                    flow_tolerance_m3s=.05,pressure_tolerance_pa=.1)
    return data


def create(spec,out,solve=False):
    """Never infer a boundary from a drawing. Preserve the initial zero-flow state."""
    metrics=validate(spec,solve=solve)
    out.mkdir(exist_ok=False,parents=True)
    _json(out/"network.json",spec)
    try:
        tpl=template()
    except VError:
        tpl=None
    data=dict(metrics=metrics,native_solver_verified=False,note=BANNER,initial_verified=False,
              declared_surface_m=spec.get("surface_elevation_m"),environment_checked=False)
    if tpl:
        _script("build-model").build(spec,tpl,out/"initial.vsm",out/"axis.dxf")
        geometry=check_geometry(spec,out/"initial.vsm",exact=True)
        data.update(geometry=geometry,initial_verified=True,status="initial_ready",files=["network.json","axis.dxf","initial.vsm"])
    else:
        data.update(status="template_missing",files=["network.json"],action="装有匹配的本地模板后再生成 VSM。")
    if solve:
        module=_script("solve-network")
        result=module.solve(spec)
        _csv(out/"flows.csv",[k for k in result["airways"][0] if k not in
             ("control","node_delta_pa","total_drop_pa")],result["airways"])
        _json(out/"independent.json",result)
        data.update(status="independent_only",solver=result["solver"],max_flow_residual_m3s=result["max_flow_residual_m3s"],
                    max_cycle_residual_pa=result["max_passive_cycle_residual_pa"],
                    flows=[{"id":a["id"],"flow_m3s":a["flow_m3s"]} for a in result["airways"][:25]],
                    more=len(result["airways"])>25)
        data["files"]+=["flows.csv","independent.json"]
        if tpl:
            # The writer fills calculated fields only on the newly built, separately marked copy.
            marked={**spec,"name":spec["name"]+" [Independent airflow / 独立风网解算]"}
            with TemporaryDirectory(dir=out) as staging:
                init=Path(staging)/"marked.vsm"
                _script("build-model").build(marked,tpl,init)
                module.write_display(init,out/"independent.vsm",result)
            proof=check(spec,out/"independent.vsm",True)
            require(proof["ok"],"独立试算未通过连续性或回路复查。")
            data.update(status="independent_verified",independent_check=proof)
            data["files"].append("independent.vsm")
    if any("control" in e for e in spec["airways"]):
        points={n["id"]:[n[k] for k in "xyz"] for n in spec["nodes"]}
        flow={e["id"]:e["flow_m3s"] for e in result["airways"]} if solve else {}
        rows=[]
        for edge in spec["airways"]:
            if "control" not in edge:continue
            row=VC.summary(edge,points[edge["from"]],points[edge["to"]],flow.get(edge["id"]))
            x,y,z=row.pop("point_m")
            rows.append(dict(row,design_from=edge["from"],design_to=edge["to"],east_m=x,north_m=y,
                             elevation_m=z,tag=VC.native_name(edge),flow_source="independent" if solve else "none"))
        _csv(out/"controls.csv",["airway_id","tag","label","kind","state","design_from","design_to",
            "position","east_m","north_m","elevation_m","blocked","resistance_ns2_m8","total_resistance_ns2_m8",
            "flow_source","flow_m3s","extra_drop_pa","basis"],rows)
        data.update(control_count=len(rows),controls=rows[:25])
        data["files"].append("controls.csv")
    _json(out/"summary.json",data)
    return data

def from_mine(drifts,out,settings=None):
    net=drift_network.convert(drifts,settings)
    out.mkdir(parents=True,exist_ok=False)
    _json(out/"drift_map.json",net)
    _csv(out/"nodes.csv",["id","x","y","z","degree","component","reachable"],net["nodes"])
    headers=["id","route","segment","from","to","profile","shape","length_m","area_m2","perimeter_m",
             "k_kg_m3","model_k_kg_m3","reference_r_kg_m7","model_r_kg_m7","r_error_kg_m7","width_m","height_m","policy"]
    rows=[dict(e,**{k:(e["rectangle"] or {}).get(k) for k in ("width_m","height_m","policy")}) for e in net["airways"]]
    _csv(out/"airways.csv",headers,rows)
    pts={n["id"]:tuple(n[a] for a in "xyz") for n in net["nodes"]}
    drawing=["0","SECTION","2","ENTITIES"]
    for edge in net["airways"]:
        drawing+=["0","LINE","8","V_"+str(edge["id"])]
        for j,k in enumerate(("from","to")):
            for group,val in zip((10,20,30),pts[edge[k]]):
                drawing.extend((str(group+j),str(val)))
    _file(out/"axis.dxf",("\r\n".join(drawing+["0","ENDSEC","0","EOF",""])).encode("ascii"))
    base=dict(metrics=net["metrics"],section_policy=net["section_policy"],
              warnings=net["warnings"][:30],review=net["review"][:16],missing=net["missing"][:16],
              initial_verified=False,native_solver_verified=False,flow_tested=False,note=BANNER,
              status=net["status"],files=["nodes.csv","airways.csv","drift_map.json","axis.dxf"])
    if settings is not None:
        _json(out/"basis.json",settings)
    if net["spec"]:
        case=create(net["spec"],out/"model")
        base.update(initial_verified=case["initial_verified"],status=case["status"],geometry=case.get("geometry"))
        base["files"].extend("model/"+file for file in case["files"])
        if case.get("action"):base["warnings"].append(case["action"])
    if net["metrics"]["cycles"]==0:
        base["warnings"].append("当前仅是树形走向，缺少闭合回风环路，不能按闭合风网试算。")
    _json(out/"summary.json",base)
    return base

def reconcile(mapping,model,out):
    """Match by *both* stable IDs and checked end coordinates. Signed flow follows from→to."""
    require(mapping.get("status")=="ready_initial" and mapping.get("spec"),"需要有明确断面和阻力依据的原风网。")
    check=check_geometry(mapping["spec"],model)
    info,result=read(model)
    require(check["model_sha256"]==info["sha256"],"读取期间模型变化。")
    tab={int(x["Unique No"]):x for x in result}
    rows=[];balance={x["id"]:0.0 for x in mapping["nodes"]}
    for item in mapping["airways"]:
        cur=tab[item["id"]]
        q=float(cur["Quantity"])
        balance[item["from"]]-=q;balance[item["to"]]+=q
        rows.append({k:item[k] for k in ("route","segment","id","from","to","area_m2","length_m")}|{
            "saved_flow_m3s":q,"stored_branch_pressure":cur.get("Pressure Branch",""),
            "stored_fan_pressure":cur.get("Pressure Fan","")})
    out.mkdir(exist_ok=False,parents=True)
    _csv(out/"by_route.csv",list(rows[0]),rows)
    _csv(out/"balances.csv",["node","in_minus_out_m3s"],[dict(node=k,in_minus_out_m3s=v) for k,v in balance.items()])
    summary=dict(status="saved_state",geometry=check,static_configured=info["static_configured"],
                 nonzero=sum(abs(r["saved_flow_m3s"])>1e-9 for r in rows),
                 native_solver_verified=False,note="回读只映射同号、同方向、同断面的已存值。节点净流量仅供复查。"+BANNER,
                 files=["by_route.csv","balances.csv"])
    _json(out/"summary.json",summary)
    return summary


def static_run(model,scenario,out,expected_model,expected_scenario):
    """Run only a named, configured Ventsim DESIGN simulation. Never use a caller-selected executable."""
    info,rows=read(model)
    require(info["sha256"]==expected_model.lower() and ventsim.sha256(scenario)==expected_scenario.lower(),
            "静态情景或基础模型与指定摘要不一致。")
    require(info["static_configured"],"模型没有静态脚本设置。请用 Ventsim DESIGN 配置模拟、输出和工况模板后另存。")
    require(status()["application_match"],"需要核对过的本机 Ventsim DESIGN 6.0.1.8。")
    ids={int(row["Unique No"]) for row in rows}
    script=list(csv.reader(io.StringIO(scenario.read_text(encoding="utf-8-sig")),strict=True))
    require(2<=len(script)<=3001,"请使用 1 至 3000 行的 UTF-8 工况 CSV。")
    header=script[0]
    require(len(header)>2 and len(set(header))==len(header) and header[:2]==["Script","Unique No"]
            and set(header[2:])<={"Width","Height","kFactor","QuantityFix"},
            "工况仅接受 Script、Unique No 和已配置的 Width、Height、kFactor、QuantityFix 数值列。")
    pairs=set()
    for row in script[1:]:
        require(len(row)==len(header) and re.fullmatch(r"[1-9][0-9]{0,5}",row[0]) and re.fullmatch(r"[0-9]{1,10}",row[1])
                and int(row[1]) in ids and (int(row[0]),int(row[1])) not in pairs
                and all(re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,12})?",v) and 0<float(v)<=1e8 for v in row[2:]),
                "工况行含未知风路、重复参数或非正值。")
        pairs.add((int(row[0]),int(row[1])))
    from native_desktop import run_private
    out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="MineLink-Vent-") as tmp:
        tmp=Path(tmp)
        m=tmp/"base.vsm";src=tmp/"scenario.csv";result=tmp/"results.csv"
        _file(m,model.read_bytes());_file(src,scenario.read_bytes())
        require(ventsim.sha256(m)==expected_model.lower() and ventsim.sha256(src)==expected_scenario.lower(),
                "选择的文件在复制期间有变动。")
        r=run_private(home()/"VVentsim.exe",[str(m),"/staticin",str(src),"/staticout",str(result)],tmp,90)
        ok=False
        if result.is_file() and not result.is_symlink() and result.stat().st_nlink==1 and 0<result.stat().st_size<=32*MIB:
            _file(out/"vendor-result.csv",result.read_bytes())
            ok=(r.get("exit_code")==0 and not r.get("timed_out"))
    reply=dict(status="vendor_output_pending_review" if ok else "no_confirmed_output",
               input_model_sha256=expected_model.lower(),scenario_sha256=expected_scenario.lower(),
               operator_status=r,scenarios=len({i for i,j in pairs}),output_returned=ok,native_solver_verified=False,
               note="厂商静态命令已请求。返回文件仍需核实工况号、收敛信息、单位和字段。结果不能直接用于生产。")
    _json(out/"static.json",reply)
    return reply


def _model_identity(rows):
    """Per-airway identity survives a simple Save As. Missing or regenerated IDs need review."""
    import uuid
    result = {}
    for r in rows:
        try:
            key = uuid.UUID(r.get("GUID", ""))
        except (TypeError, ValueError, AttributeError) as error:
            raise VError("缺少可核对的风路 GUID，请单独核实另存过程。") from error
        require(key.int and key not in result, "风路 GUID 为空或重复。")
        result[key] = int(r["Unique No"])
    return result


def _independent(title):
    return "independent airflow" in title.casefold() or "独立风网解算" in title


def _basic_case(rows):
    for r in rows:
        require(all(float(r.get(k,"nan")) == 0 for k in
                    ("Fan Type","Fan Numbers","Branch Flags2","Calc NVP Pressure")),
                "含风机、附加分支状态或自然风压，超出闭合教学风网核对范围。")
        require(all(math.isfinite(float(r.get(k, "nan"))) for k in
                    ("Resistance", "Resistance Total", "Pressure Branch", "Pressure Fan", "Dry Massflow",
                     "Pressure From", "Pressure To", "Calc Sim Pressure", "Fan Power")),
                "风阻、压力、质量流量或功率字段缺失或无效。")


def f5_input(spec, initial):
    """Read only the zero-quantity initial state, never the independent replay model."""
    metrics = validate(spec, solve=True)
    info, rows = read(initial)
    require(not info["static_configured"] and not _independent(info["title"]) and info["title"] == spec["name"],
            "请使用同一风网的零风量初始模型，不可使用独立解算件或已配置情景脚本的模型。")
    _model_identity(rows)
    _basic_case(rows)
    require(all(float(r[k]) == 0 for r in rows for k in
                ("Pressure Branch", "Pressure Fan", "Resistance Total", "Dry Massflow", "Calc Sim Pressure")),
            "初始文件含已存的计算值，请重新生成不含结果的模型。")
    geometry = check_geometry(spec, initial, exact=True)
    require(info["sha256"] == geometry["model_sha256"], "检查期间初始模型已变化。")
    warnings = []
    if any(r.get("Show Flag") != "1" or r.get("Secondary Layer") == "0" for r in rows):
        warnings.append("存在可能被旧视图隐藏的风路。核对后用 End 全部显示，再按 Home 显示全图。")
    origin = [n["id"] for n in spec["nodes"] if n["x"] == n["y"] == 0]
    if "surface_elevation_m" not in spec:
        warnings.append("未指定矿区地表标高，模板环境值不能作为设计依据。请先核对地表基准。")
    if origin:
        warnings.append("存在平面原点节点。实机曾出现首段显示异常，请逐端核对连通性，切勿擅改坐标。")
    return dict(**metrics, source_sha256=info["sha256"], title=info["title"], start_nonzero=0,
                declared_surface_m=spec.get("surface_elevation_m"), stored_surface_m=info.get("stored_surface_m"),
                length_m=math.fsum(float(r["Length"]) for r in rows), origin_node_count=len(origin),
                fixed=[dict(id=e["id"], target_m3s=e["fixed_flow_m3s"])
                       for e in spec["airways"] if "fixed_flow_m3s" in e], warnings=warnings)


def _axis_rows(spec,old,records):
    """Read passive Save-As reversals in the original coordinate order, never rewrite the file."""
    require(_model_identity(old)==_model_identity(records),"风路身份与本版初值不符。")
    ref={int(r["Unique No"]):r for r in old}
    require(set(ref)=={e["id"] for e in spec["airways"]},"初值风路与输入的编号不一致。")
    return _align_axes(spec,records,ref)


def _align_axes(spec,records,ref=None):
    """After checking identities, use either a zero file or the accepted design coordinates."""
    edges={e["id"]:e for e in spec["airways"]}
    require(set(edges)=={int(r["Unique No"]) for r in records},"回件风路编号有变化。")
    points={n["id"]:tuple(n[a] for a in "xyz") for n in spec["nodes"]}
    aligned=[]
    reversed_ids=[]
    for row in records:
        uid=int(row["Unique No"])
        edge=edges[uid]
        keys=("Entry Node","Exit Node")
        pair=edge["from"],edge["to"]
        if ref is not None:
            base=ref[uid]
            require(tuple(base[k] for k in keys)==pair and base["Branch Name"]==edge["name"],
                    "初值节点或风路名称与原始输入不符。")
        require(row["Branch Name"]==edge["name"], "风路名称与输入不符。")
        check_selection(edge,row)
        observed=tuple(row[k] for k in keys)
        if observed==pair:
            aligned.append(row)
            continue
        require(observed==pair[::-1],"风路节点编号已变化。")
        require("fixed_flow_m3s" not in edge and float(row["QuantityFix"])==0 and
                float(row["Quantity"])>1e-9 and int(row["Branch Flags"])==257,
                "只能归一原方向上反向流动的无源风路，不能翻转定风量或零风量支路。")
        require(all(float(row.get(k,"nan"))==0 for k in
                    ("Branch Flags2","Fan Type","Fan Numbers","Pressure Fan","Fan Power",
                     "Pressure Fix","Calc NVP Pressure","shock factor")),
                "反向风路带有未支持的风机、支路状态、局损或压力条件。")
        # Validate both endpoints independently. A name swap alone is never an axis reversal.
        for end,back in (("1","2"),("2","1")):
            point=tuple(float(row[a+end]) for a in "XYZ")
            if ref is not None:
                orig=tuple(float(base[a+back]) for a in "XYZ")
                other=tuple(float(base[a+end]) for a in "XYZ")
            else:
                orig,other=points[pair[int(back)-1]],points[pair[int(end)-1]]
            err=math.dist(point,orig)
            require(err<=.002 and err<math.dist(point,other),"反向风路端点同时发生位移或方向存在歧义。")
        adjusted=dict(row)
        for first,last in (keys,("X1","X2"),("Y1","Y2"),("Z1","Z2"),("Pressure From","Pressure To")):
            adjusted[first],adjusted[last]=row[last],row[first]
        for key in ("Quantity","Pressure Branch","Dry Massflow","Calc Sim Pressure"):
            adjusted[key]=str(-float(row[key]))
        VC.reverse_position(edge,adjusted)
        aligned.append(adjusted)
        reversed_ids.append(uid)
    return aligned,sorted(reversed_ids)


def axis_snapshot(spec,initial,returned,*,complete=False):
    """Check a named row set against an immutable initial copy and return canonical readings."""
    source,old=read(initial)
    info,records=read(returned,complete=complete)
    require(not info["static_configured"] and not source["static_configured"] and
            source["title"]==info["title"]==spec["name"] and not _independent(info["title"]),
            "不能把其他工况、回放件或含脚本的模型识别为当前另存结果。")
    _geometry_rows(spec,source,old,exact=True)
    rows,flips=_axis_rows(spec,old,records)
    geo=_geometry_rows(spec,info,rows)
    require(source["sha256"]==ventsim.sha256(initial) and info["sha256"]==ventsim.sha256(returned),
            "核对风路方向时文件发生变化。")
    geo["reversed_airways"]=flips
    return info,rows,geo


def f5_compare(spec, initial, returned):
    """File diagnostics for a saved VSM. Only an observed native run can establish F5 provenance."""
    source = f5_input(spec, initial)
    before, old = read(initial)
    after, rows = read(returned)
    require(source["source_sha256"] == before["sha256"], "初值在对照期间发生变化。")
    out = dict(ok=False, scope="saved_file", native_solver_verified=False, convergence_verified=False,
               declared_surface_m=spec.get("surface_elevation_m"), before_surface_m=before.get("stored_surface_m"),
               after_surface_m=after.get("stored_surface_m"),
               surface_changed=before.get("stored_surface_m")!=after.get("stored_surface_m"),
               surface_needs_review="surface_elevation_m" not in spec,
               source_sha256=before["sha256"], return_sha256=after["sha256"],
               status="pending", file_checks_passed=False, note=BANNER)
    if before["sha256"] == after["sha256"]:
        return {**out, "status":"unchanged_input", "note":"回件与零初值逐字节相同。没有可核对的新结果。"}
    if _independent(after["title"]):
        return {**out, "status":"independent_replay", "note":"这是有独立解算标志的回放件，不能作为 F5 回件。"}
    if after["title"]!=before["title"]:
        return {**out, "status":"title_review", "note":"模型内部标题发生变化。请核对本次另存对象及来源。"}
    if after["static_configured"]:
        return {**out, "status":"scripted_case", "note":"检测到静态脚本，须按独立的工况和输出核对。"}
    if _model_identity(old) != _model_identity(rows):
        return {**out, "status":"identity_review", "note":"风路 GUID 和 Unique No 对应关系已变，需核实模型来源。"}
    _basic_case(rows)
    canonical, reversed_ids = _axis_rows(spec, old, rows)
    result = _saved_values(spec, returned, after, rows, canonical, reversed_ids, out)
    require(ventsim.sha256(initial) == before["sha256"], "前后文件在复查期间发生变化。")
    return result


def editor_values(spec, path, *, digest, tables, identity, site_origins=None):
    """Read one acknowledged live VSM. No zero file, F5 run or convergence is implied."""
    info,rows=read(path,complete=True)
    require(info["sha256"]==digest and info["table_sha256"]==tables and _model_identity(rows)==identity,
            "已接收的 VSM 或风路身份已变化，请等待本轮复核。")
    require(info["title"]==spec["name"] and not _independent(info["title"]) and not info["static_configured"],
            "不能对照其他工况、独立回放件或静态脚本。")
    _basic_case(rows)
    aligned,flips=_align_axes(spec,rows)
    return _saved_values(spec,path,info,rows,aligned,flips,dict(
        scope="saved_editor",native_solver_verified=False,convergence_verified=False,
        return_sha256=digest),site_origins=site_origins)


def _saved_values(spec, returned, after, rows, canonical, reversed_ids, out, *, site_origins=None):
    geo = _geometry_rows(spec, after, canonical, site_origins=site_origins)
    geo["reversed_airways"] = reversed_ids
    proof = _check_rows(spec, returned, after, canonical, geo, True)
    require(after["sha256"] == proof["geometry"]["model_sha256"], "保存件在复查期间发生变化。")
    # Check the recorded resistance, independently of the loop check which computes it from geometry.
    suspect = []
    pressure_review = []
    max_pressure_error = 0.
    flows = []
    edges = {e["id"]:e for e in spec["airways"]}
    for row in rows:
        uid = int(row["Unique No"])
        edge = edges[uid]
        is_sealed = VC.blocked(edge)
        r = VC.saved_block_marker(after,row) if is_sealed else VC.loss(edge,float(row["Length"]))
        flow = float(row["Quantity"])
        if (not math.isclose(r, float(row["Resistance"]), rel_tol=2e-4, abs_tol=1e-8) or
                (is_sealed or abs(flow)>1e-9) and not math.isclose(
                    r,float(row["Resistance Total"]),rel_tol=2e-4,abs_tol=1e-8)):
            suspect.append(uid)
        stored = float(row["Pressure Branch"])
        expected = r*flow*abs(flow)
        require(math.isfinite(expected), "保存风量和风阻导致压差溢出。")
        if "fixed_flow_m3s" not in edge and abs(flow) > 1e-9:
            # Constant reference density with the declared quadratic controls only.
            # A different convention/density needs review, not an automatic rejection of the engine.
            error = abs(abs(stored)-abs(expected))
            max_pressure_error = max(max_pressure_error, error)
            if not stored or not math.isclose(abs(stored), abs(expected), rel_tol=.001, abs_tol=.1):
                pressure_review.append(uid)
        sign = -1 if uid in reversed_ids else 1
        flows.append(dict(id=uid, saved_m3s=sign*flow, file_quantity_m3s=flow,
                          file_axis_reversed=sign<0, initial_m3s=0. if out["scope"]=="saved_file" else None, branch_pressure_pa=stored,
                          reference_loss_pa=None if is_sealed else abs(expected), fixed_target_m3s=edge.get("fixed_flow_m3s")))
    moved = sum(abs(f["saved_m3s"]) > 1e-9 for f in flows)
    ok = bool(moved and proof["ok"] and not suspect and not pressure_review)
    state = ("zero_flow" if not moved else "resistance_review" if suspect else
             "flow_mismatch" if not proof["ok"] else "pressure_review" if pressure_review else
             "saved_values_match")
    out.update(ok=ok, file_checks_passed=ok, status=state, proof=proof, changed_flows=moved,
               reversed_airways=reversed_ids, flow_axis="source",
               pressure_review=pressure_review, max_passive_pressure_error_pa=max_pressure_error,
               resistance_review=suspect, airways=len(flows), flows=sorted(flows, key=lambda f:f["id"]),
               note="已按风路号和 GUID 对照另存值。还需查看原厂运行、收敛和重开证据。" if ok else
                    "请核对定风量、节点守恒、风阻及压差。无源风路按恒定密度及已记录的附加风阻对照压差绝对值，差异需复查。")
    return out
