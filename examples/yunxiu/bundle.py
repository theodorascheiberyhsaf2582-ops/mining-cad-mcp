"""Compose a fully inline viewer. Only consumes the deterministic local example."""
import argparse, base64, hashlib, json, re, struct, shutil, sys
from pathlib import Path
here=Path(__file__).resolve().parent
ui=here.parents[1]/"skills/mining-cad/scripts/yunxiu"
NAME="云岫铜矿三维.html"


def stats(out, skills=None):
    info=json.loads((out/"设计文件/模型摘要.json").read_bytes())
    ref=here/"f5_reference.json"
    spec=json.loads((out/"工况/air/network.json").read_bytes())
    digest=hashlib.sha256(json.dumps(spec,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if ref.is_file():
        r=json.loads(ref.read_bytes())
        if r["spec_sha"]==digest:
            q={a["id"]:a["flow_m3s"] for a in json.loads((out/"工况/air/independent.json").read_bytes())["airways"]}
            assert set(map(int,r["stored_flow"]))==set(q) and r["flow_axis"]=="source"
            assert all(q[i]*r["stored_flow"][str(i)]>0 and abs(q[i]-r["stored_flow"][str(i)])<.000007 for i in q)
            info["reference"]=r
            sys.path.insert(0,str(here))
            try:
                from air_study import experiments
                info["experiments"]=experiments(skills or here.parents[1]/"skills",spec)
            finally:sys.path.pop(0)
    return info


def encode(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c")


def build(out,skills,library="local"):
    ui=skills/"mining-cad/scripts/yunxiu"
    vendor=skills/"mining-cad/scripts/vendor"
    mit=(vendor/"THREE-LICENSE.txt").read_text("utf-8")
    three=(vendor/"three.min.js").read_text("utf-8")
    assert "MIT" in mit and "THREE" in three
    info=stats(out,skills)
    glb=(out/"设计文件/云岫铜矿.glb").read_bytes()
    magic,ver,total,n,kind=struct.unpack("<5I",glb[:20])
    assert magic==0x46546c67 and ver==2 and total==len(glb) and kind==0x4e4f534a
    scene=json.loads(glb[20:20+n])
    assert len(scene["nodes"])==info["layout"]["objects"]
    blocks=[]
    def links(title,items):
        present=[i for i in items if (out/i[0]).is_file()]
        if present:blocks.append([title,present])
    links("导览与图集",[(i,i.split(".")[0],i.split(".")[-1].upper()) for i in ["使用说明.html","云岫铜矿导览.pdf"]]+[
        (i.relative_to(out).as_posix(),i.stem,"PNG") for i in sorted((out/"图集").glob("*.png"))])
    links("通风 · 三工况",[
        ("三工况/index.html","核对风量、断面与风速 · 4 道练习","HTML"),
        ("三工况/逐段核对.csv","199 条风路逐段核对","CSV"),
        ("三工况/三工况.json","原线、改线、加宽的轴线和风量","JSON"),
        ("加宽实算/工作台对比/index.html","工作台 · 改线与加宽的逐项差异","HTML")])
    links("三维场景 · GLB",[("设计文件/"+key+".glb",key,"GLB") for key in ["云岫铜矿","井下","地表","道路","地质采场"]])
    if library=="local":
        links("独立专题",[("工况/air/原生实算/实算工作台预览.html","实算存档与 199 风路","HTML"),("工况/air/原生实算/逐条对照.csv","原生 F5 与独立解算的逐条对照","CSV"),("工况/physical/工作台预览.html","井巷轴线联用","HTML"),("工况/air/工作台预览.html","通风网络联用","HTML"),
                         ("道路源表/风井联络路预览.html","风井联络路断面","HTML")])
        files={r["code"]:"工作区/道路三维/"+r["name"]+"/road.glb" for r in info["roadList"]}
        if all((out/k).is_file() for k in files.values()):info["roadfiles"]=files
    links("数据表 · UTF-8",[("设计文件/"+i.name,i.stem,"CSV") for i in sorted((out/"设计文件").glob("*.csv"))])
    for topic in ["总图","井下","地表","工业广场","地质采场","道路",*["中段"+str(z) for z in info["mine"]["levels"]]]:
        links(topic,[(f"设计文件/{topic}/"+p,topic+" · "+a,b) for p,a,b in [
            ("3DMine/geometry.3dp","3DMine","3DP"),("CAD/mine.dxf","交换图","DXF"),("CAD/mine.dwg","AutoCAD","DWG")]])
    info["library"]=blocks
    src=(ui/"viewer.html").read_text("utf-8")
    js=(ui/"viewer.js").read_text("utf-8")
    style=(ui/"viewer.css").read_text("utf-8")
    license_text="/*\n"+mit.strip().replace("*/","* /")+"\n*/\n"
    for key,value in [("/*__THEME__*/",style),("__METADATA__",encode(info)),
                      ("__MODEL__",base64.b64encode(glb).decode("ascii")),("/*__THREE__*/",license_text+three),
                      ("/*__PROGRAM__*/",js)]:
        assert src.count(key)==1 and not re.search(r'</script',value,re.I)
        src=src.replace(key,value)
    (out/NAME).write_bytes(src.encode("utf-8"))
    shutil.copyfile(vendor/"THREE-LICENSE.txt",out/"THREE-LICENSE.txt")
    print(NAME,(out/NAME).stat().st_size,"bytes",sum(len(x[1]) for x in blocks),"relative links")
    return src


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path)
    p.add_argument("--skills",type=Path,default=here.parents[1]/"skills")
    p.add_argument("--library",choices=["local","geometry"],default="local")
    arg=p.parse_args()
    build(arg.out,arg.skills,arg.library)
