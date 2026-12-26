"""Build the multi-format underground mine scene from the same two verified networks."""
from pathlib import Path
import argparse, csv, sys, json, math, hashlib, os
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from assemble import connect
from network import site, checks, spec_of, dump, PHYSICAL, AIR
from fabric import Scene
import roads, surface, underground

def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def table(path,header,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        csv.writer(f).writerows([header,*rows])


def collect(out):
    model=site()
    stats=checks(model)
    for mode in ("physical","air"):
        spec,placement=spec_of(model,mode)
        assert read(out/"工况"/mode/"network.json")==spec
        assert read(out/"工况"/mode/"placement.json")==placement
    analysis=read(out/"工况/air/independent.json")
    links,rs=roads.generate()
    rr=read(out/"道路源表/道路核查.json")
    assert rs["samples"]==rr["samples"] and rs["total_m"]==rr["total_m"]
    s=Scene()
    underground.add_underground(s,model,analysis)
    terrain=surface.add_surface(s,links)
    return s,dict(mine=stats,roads=rs,layout=s.stats(),routes=model["routes"],nodes=model["nodes"],
                  system=model["info"],boundary=model["boundary"],case="云岫铜矿 · 虚构案例",
                  air={k:analysis[k] for k in ("max_flow_residual_m3s","max_passive_cycle_residual_pa","passive_cycles")},
                  stope_states=underground.STATES,physical=PHYSICAL,aircase=AIR,
                  roadList=[dict(code=r["code"],name=r["code"]+"-"+r["name"]) for r in links])


def filtered(label):
    if label=="总图":return lambda m:m["group"] not in ("green","groundwork")
    if label=="井下":return lambda m:m["medium"]=="ug" and m["group"]!="body"
    if label=="工业广场":return lambda m:m["medium"]=="surface" and m["group"]!="terrain"
    if label=="地表":return lambda m:m["medium"]=="surface"
    if label=="道路":return lambda m:m["group"]=="road"
    if label=="开拓":return lambda m:m.get("axis") is not None
    if label=="地质采场":return lambda m:m["group"] in ("body","stope","raise","shaft","access")
    if label.startswith("中段"):
        z=int(label[2:])
        return lambda m:m["level"]==z and m["group"]!="body"
    raise ValueError(label)


def emit_cad(s,folder,key,dwg=False):
    import native_geometry as ng, mine_cad as cad
    obj=s.cad(filtered(key))
    d=folder/key
    if d.exists():raise FileExistsError(d)
    d.mkdir(parents=True)
    check=cad.build(obj,d/"CAD",dwg=dwg)
    source=d/"CAD/mine.dxf"
    a=ng.build(source,d/"3DMine")
    v=ng.verify(source,d/"3DMine")
    assert v["ok"]
    check.update(dx_sha256=sha(source),dp_sha256=sha(d/"3DMine/geometry.3dp"),name=key)
    dump(d/"验证.json",dict(cad=check,native=v))
    print(key,check["status"],check["layers"],"layers",check["meshes"],"meshes",check["faces"],"faces",
          flush=True)
    return check


def geometry(s,model,out,folder):
    folder.mkdir(parents=True,exist_ok=True)
    size=s.glb(folder/"云岫铜矿.glb")
    for key in ["井下","地表","道路","地质采场"]:
        s.glb(folder/(key+".glb"),filtered(key))
    dump(folder/"模型摘要.json",model)
    print("Exported GLB",size,model["layout"],flush=True)
    assets=[ob.meta for ob in s.items]
    table(folder/"全矿对象.csv",["代号","名称","分组","图层","标高组","最小东","最小北","最低点","最大东","最大北","最高点","三角面"],
          [[m["id"],m["name"],m["group"],m["layer"],m.get("level") or "",*m["bounds"][0],*m["bounds"][1],m["faces"]]
           for m in (t.metadata() for t in s.items)])
    table(folder/"井巷与风路.csv",["轴号","图层","名称","起点","终点","起点东","起点北","起点高","终点东","终点北","终点高",
          "轴长m","宽m","高m","实体总装代号","共用风路","独立风量m³每秒","独立风速m每秒","沿轴压损Pa"],
          [[m["id"],m["layer"],m["name"],*m["nodes"],*m["a"],*m["b"],round(m["length"],5),m["width"],m["height"],
            "S%04d"%m["axis"],m["axis"] if m["q"] is not None else "",
            *(round(m[k],7) if m[k] is not None else "" for k in ("q","speed","loss"))]
           for m in assets if "axis" in m])
    table(folder/"场地设施.csv",["编号","名称","分区","东","北","基点高","用途"],
          [[m["id"],m["name"],m["caption"],*m["p"],m["note"]] for m in assets if "foot" in m])
    table(folder/"中段与采场.csv",["采场编号","名称","底部东","底部北","底部高","顶部东","顶部北","顶部高","状态","等效风路"],
          [[m["id"],m["name"],*m["a"],*m["b"],m["state"],m["airway"]] for m in assets if "state" in m])
    table(folder/"道路里程.csv",["编号","名称","平距m","宽m","最大纵坡百分数","半径m","横断面数"],
          [[m["id"],m["name"],round(m["length"],4),m["width"],round(m["grade"]*100,4),m["radius"] or "",len(m["profile"])]
           for m in assets if m["group"]=="road"])
    table(folder/"路径索引.csv",["路径","轴长m","起点","终点","节点序列","轴号序列"],
          [[r["name"],round(r["length"],4),r["nodes"][0],r["nodes"][-1]," / ".join(r["nodes"]),
            " / ".join(map(str,r["segments"]))] for r in model["routes"]])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--skills", type=Path, default=here.parents[1]/"skills")
    parser.add_argument("--cad", nargs="+")
    parser.add_argument("--dwg", action="store_true")
    parser.add_argument("--folder", type=str, default="设计文件")
    args=parser.parse_args()
    out=args.out.resolve()
    connect(args.skills.resolve())
    s,model=collect(out)
    folder=out/args.folder
    if args.cad:
        for key in args.cad:
            emit_cad(s,folder,key,args.dwg)
    else:
        geometry(s,model,out,folder)


if __name__=="__main__":main()
