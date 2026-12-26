"""Rebuild the synthetic Yunxiu model and its drawings in a fresh directory."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
from assemble import connect,sessions
import network
import roads
import build_scene
import air_study
import bundle
import verify


def build(out,skills,working_copies=False,dwg=False):
    if not __debug__:
        raise RuntimeError("核查流程需要标准解释器，请勿使用 -O。")
    if out.exists() or out.is_symlink():
        raise FileExistsError("重建需使用一个全新目录。"+str(out))
    connect(skills)
    import vent_bridge as vent
    out.mkdir(parents=True,exist_ok=False)
    model=network.site()
    network.checks(model)
    if working_copies:
        sessions(out,model,["physical","air"])
    else:
        # No vendor process and no VSM template. Build only the inputs and the independent solution.
        for key in ("physical","air"):
            spec,layout=network.spec_of(model,key)
            p=out/"工况"/key
            p.mkdir(parents=True)
            network.dump(p/"network.json",spec)
            network.dump(p/"placement.json",layout)
            if key=="air":
                vent.validate(spec,solve=True)
                data=vent._script("solve-network").solve(spec)
                network.dump(p/"independent.json",data)
    roads.build(out)
    scene,meta=build_scene.collect(out)
    d=out/"设计文件"
    build_scene.geometry(scene,meta,out,d)
    for label in ["总图","井下","地表","地质采场","工业广场","道路",*["中段"+str(z) for z in meta["mine"]["levels"]]]:
        build_scene.emit_cad(scene,d,label,dwg)
    network.dump(out/"工况/air/实算参考.json",verify.read(BASE/"f5_reference.json"))
    air_study.generate(out/"三工况",skills)
    bundle.build(out,skills)
    result=verify.run(out,skills,"generated" if working_copies else "geometry")
    if not working_copies:
        result["roads"]=verify.roads({k:v[0] for k,v in verify.glb(d/"云岫铜矿.glb")[0].items()},meta,out)
    pin=verify.read(skills/"mining-cad/scripts/yunxiu/scene.json")["sha256"]
    result["matches_2_9_1"]=result["model_files"]["云岫铜矿"]["sha256"]==pin
    network.dump(out/"案例核查.json",result)
    print("井巷、通风、管线、道路和图件核对通过。")
    print("与配套工作台三维文件完全一致。" if result["matches_2_9_1"] else "几何文件摘要与内置案例不同。请核对生成环境和输入。")
    print("本次没有运行原生 F5，原生参考值只适用于同一基准模型。")
    print(out/bundle.NAME)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path,nargs="?",help="输出到一个新文件夹")
    cli.add_argument("--skills",type=Path,default=BASE.parents[1]/"skills")
    cli.add_argument("--with-sessions",action="store_true",help="另建工作台会话，会按本地安装情况调用专业软件接口")
    cli.add_argument("--dwg",action="store_true",help="额外调用本机 AutoCAD 核心控制台生成 DWG")
    opts=cli.parse_args()
    out=opts.output or Path.cwd()/("云岫重建-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    build(out.resolve(),opts.skills.resolve(),opts.with_sessions,opts.dwg)
