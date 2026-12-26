"""Create separate, auditable teaching sessions using the local Mining CAD MCP 2.9 runtime."""
from pathlib import Path
import argparse, sys, time, json, os, shutil
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import network as n


def connect(skills):
    for key in ["mining-cad","3dmine-control","ventsim-control","solidcraft-control","autocad-control"]:
        folder = skills/key/"scripts"
        if not folder.is_dir():
            raise FileNotFoundError(folder)
        sys.path.insert(0,str(folder))


def sessions(out, model, modes):
    import sync_store as S, sync_model as M, desk_api, mine_link as link
    work = out/"工作区"
    work.mkdir(exist_ok=True)
    for mode in modes:
        name = n.PHYSICAL if mode=="physical" else n.AIR
        spec,place=n.spec_of(model,mode)
        from time import perf_counter
        t=perf_counter()
        def prepare(seed):
            basis=dict(kind="network",name=name,teaching=True,placement=place,spec=spec,
                       source="云岫虚拟矿区 · 手工教学坐标",pin=M.digest([spec,place]))
            return basis,spec,"open","井上下教学案例",{}
        print("Building",name,len(spec["airways"]),"segments",flush=True)
        if not (work/S.ROOT/name).exists():
            result=S.new_session(work,name,prepare)
        else:
            result=S.status(work,name,verify=True)
        audit=S.audit(work,name)
        doc=json.loads((Path(result["folder"])/"model.json").read_bytes())
        assert audit["clean"] and result["state"]=="clean" and doc["spec"]==spec
        assert doc["teaching"] and len(doc["segments"])==len(spec["airways"])
        d=Path(result["folder"])
        save=out/"工况"/mode
        save.mkdir(parents=True,exist_ok=True)
        n.dump(save/"network.json",spec)
        n.dump(save/"placement.json",place)
        n.dump(save/"audit.json",dict(audit,metrics=doc["metrics"],components=doc["components"],
                                      flow_source=doc["flow_source"],fully_verified=doc["verified"]))
        print("checked",name,doc["metrics"],doc["components"],doc["flow_source"],
              round(perf_counter()-t,2),flush=True)
        if mode=="air":
            assert doc["flow_source"]=="independent"
            ind=json.loads((d/"ventsim/model/independent.json").read_bytes())
            n.dump(save/"independent.json",ind)
            assert ind["max_flow_residual_m3s"]<1e-7 and ind["max_passive_cycle_residual_pa"]<1e-7
        (save/"工作台预览.html").write_text(desk_api.offline_mine(work,name),"utf8")
        print("created",save,flush=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("out",type=Path)
    ap.add_argument("--skills",type=Path,default=HERE.parents[1]/"skills")
    ap.add_argument("--only",choices=["air","physical"])
    ns=ap.parse_args()
    out=ns.out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    connect(ns.skills.resolve())
    model=n.site()
    stats=n.checks(model)
    print(stats,flush=True)
    sessions(out,model,[ns.only] if ns.only else ["air","physical"])


if __name__=="__main__":
    main()
