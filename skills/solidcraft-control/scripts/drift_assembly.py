"""Assemble independently traced straight prisms in a single metric local frame."""
from __future__ import annotations
import math
from pathlib import Path
import drift_solid as ds

def _world_mm(t, origin):
    return [[t["u_axis"][i], t["v_axis"][i], t["t_axis"][i], (x-origin[i])*1000]
            for i,x in enumerate(t["start_m"])]

def _point(matrix, pt):
    return [math.fsum(a*b for a,b in zip(row, [*pt,1])) for row in matrix]

def plan(data, pairs):
    ds._check(0 < len(pairs) <= 250 and len(set(pairs)) == len(pairs), "总装需要 1 至 250 个不同的段。")
    prepared = [ds._prepare(data,*p) for p in pairs]
    # A fixed shift keeps national coordinates out of the millimetre CAD kernel.
    xyz = [t[k] for t,_ in prepared for k in ("start_m","end_m")]
    origin = [round((min(col)+max(col))/2,6) for col in zip(*xyz)]
    steps, index = [], []
    for i,(t,expected) in enumerate(prepared,1):
        name = f"S{i:04d}"
        length, sketch = f"Length_{name}", f"Section_{name}"
        matrix = _world_mm(t,origin)
        tip = _point(matrix,[0,0,expected["length_mm"]])
        ds._check(math.dist([a+b/1000 for a,b in zip(origin,tip)],t["end_m"]) < 1e-7, "总装端点转换不符。")
        cmds = ds._commands(t["section_xy_mm"],expected["length_mm"])["commands"][:7]
        cmds[0]["params"]["name"] = length
        cmds[1]["params"]["name"] = sketch
        cmds[6]["params"].update(operation="new", sketch=sketch, name=f"Prism_{name}",
                                 distance=length,body_name=name)
        steps.extend(cmds)
        if matrix != [[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,0.]]:
            steps.append(dict(command="solid.move",params=dict(bodies=[name],matrix=matrix,name=f"Place_{name}")))
        corners = [_point(matrix,[x,y,z]) for x,y in t["section_xy_mm"] for z in (0,expected["length_mm"])]
        bounds = {key:[op(col) for col in zip(*corners)] for key,op in (("min",min),("max",max))}
        target = dict(expected,bbox=bounds,center_of_mass=_point(matrix,expected["center_of_mass"]))
        index.append(dict(body=name,route=t["route"],segment=t["segment"],profile=t["profile"],
                          length_parameter=length,expected=target,local_to_assembly_mm=matrix))
    manifest = dict(schema="solidcraft-mine-assembly/1",crs=data["crs"],z_datum=data["z_datum"],
                    origin_m=origin,unit="mm",items=index,
                    to_mine="坐标以东、北、高为正向。总装 XYZ 毫米除以 1000 再加 origin_m，回到矿区坐标。",
                    limitations="逐段棱柱按原轴线装配。实体互相独立，交叉处可能重叠。未扣除交汇、斜接或支护。")
    return {"commands":steps}, manifest


def _check_bodies(report, manifest, native=False):
    items=manifest["items"]
    bodies={b["name"]:b for b in report["bodies"]}
    ds._check(len(items)==len(bodies)==report["body_count"]==len(report["bodies"])
              and set(bodies)=={i["body"] for i in items}, "总装实体编号或数量不符。")
    ds._check(not any(f.get(k) for f in report.get("timeline",[]) for k in
                      ("error","warning","suppressed","rolled_back")), "总装重建有警告或失效特征。")
    if native:
        params={p["name"]:p for p in report["params"]}
        ds._check(len(report["sketches"])==len(items)
                  and all(s["dof"]==0 and s["status"]=="solved" and s["wires_ok"]
                          and s["profiles"]==1 for s in report["sketches"]), "总装草图求解失败。")
        ds._check(sum(f["type"]=="ExtrudeFeature" for f in report["timeline"])==len(items),
                  "总装缺少分段拉伸特征。")
    for item in items:
        name=item["body"]
        ds._measure({"bodies":[bodies[name]],"total":report["total"],"body_count":1},item["expected"])
        if native:
            p=params[item["length_parameter"]]
            ds._check(not p["error"] and p["unit"]=="mm","总装参数单位或状态异常。")
            ds._same(p["value"],item["expected"]["length_mm"],name+" 轴长",ds.MM_TOL,0)
    return len(bodies)


def _check_vertices(step, data, manifest):
    """Read only files written by the pinned 0.72.0 exporter, grouped by BREP."""
    import re
    text=step.read_text("utf8")
    ds._check("SI_UNIT(.MILLI.,.METRE.)" in text,"总装 STEP 单位不符。")
    points=dict(re.findall(r"#(\d+)=CARTESIAN_POINT\('',\(([^)]+)\)\);",text))
    lookup={i["body"]:i for i in manifest["items"]}
    start=0
    count=0
    maximum=0.
    for match in re.finditer(r"#\d+=MANIFOLD_SOLID_BREP\('(S\d+)',#\d+\);",text):
        item=lookup.pop(match[1],None)
        ds._check(item is not None,"STEP 总装体名称重复或未知。")
        t,exp=ds._prepare(data,item["route"],item["segment"])
        refs=re.findall(r"#\d+=VERTEX_POINT\('',#(\d+)\);",text[start:match.start()])
        start=match.end()
        corners=[_point(item["local_to_assembly_mm"],[x,y,z]) for x,y in t["section_xy_mm"]
                 for z in (0.,exp["length_mm"])]
        ds._check(len(refs)==len(corners),"STEP 各段端面顶点数不符。")
        for ref in refs:
            point=[float(c) for c in points[ref].split(",")]
            nearest=min(corners,key=lambda p:math.dist(p,point))
            error=math.dist(nearest,point)
            ds._check(error<=ds.MM_TOL,"STEP 端面顶点偏离矿区坐标。")
            maximum=max(maximum,error)
            corners.remove(nearest)
            count+=1
    ds._check(not lookup,"STEP 缺少分段总装体。")
    return dict(verified_vertices=count,max_vertex_error_mm=maximum)


def build(data,pairs,out,*,cli=None,live=False,generation=None):
    out=Path(out)
    script,index=plan(data,pairs)
    if generation is not None:
        import re
        ds._check(live and re.fullmatch("[A-F0-9]{16}",generation),"总装几何代号无效。")
        feature=script["commands"][6]["params"]
        ds._check(feature["name"]=="Prism_S0001","无法确认首段拉伸特征。")
        feature["name"]+="_MC_"+generation
        index["generation"]=generation
    out.mkdir(exist_ok=False,parents=True)
    cli,reason=ds._engine(cli)
    raw=ds._json(script)
    ds._new(out/"assembly-commands.json",raw)
    result=dict(verified=False,requested=len(pairs),reason=reason,verified_count=0,**index)
    if cli is not None:
        if not live:ds._run(cli,out,"--version")
        opts=("--validation","each_step","--fail-on-import-warnings")
        args=("run","-",*opts,"--param-check","strict")
        if not live:_check_bodies(ds._run(cli,out,*args,script=raw),index)
        sc,step=out/"mine.sc",out/"mine.step"
        measured=ds._run(cli,out,*args,"--save",sc.name,"--out",step.name,script=raw)
        _check_bodies(measured,index)
        before=ds._sha(sc),ds._sha(step)
        def reopen(f):
            report=ds._run(cli,out,"eval",f.name,*opts)
            _check_bodies(report,index,native=f==sc)
        if live:
            # Both independent loads must pass before these new files can be published.
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(2) as pool:list(pool.map(reopen,(sc,step)))
        else:
            for path in (sc,step):reopen(path)
        result.update(_check_vertices(step,data,index))
        ds._check(before==(ds._sha(sc),ds._sha(step)),"重开期间总装发生改变。")
        result.update(verified=True,verified_count=len(pairs),sc_sha256=before[0],step_sha256=before[1])
    ds._new(out/"assembly.json",ds._json(result))
    return result
