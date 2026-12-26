"""Derive explicitly sourced profile and friction attachments from a checked underground study."""
from __future__ import annotations

import hashlib
import json
import math

import design_drifts
import mine_link as L
from mine_link import need
import report_chain as chain
from scene_evidence import _verified, PLAN

PREVIEW = "design_sections_preview"
SAVE = "design_sections_save"


def schemas(a):
    number = lambda label: dict(type="number",description=label)
    row = dict(id=a.string("沿用预检列出的原路线编号。",120),
               shape=a.string("矩形或对称三心拱。",24,enum=["rectangle","three_center"]),
               width=number("净宽 m。"),height=number("矩形高 m。"),
               spring_height=number("三心拱直墙高 m。"),rise=number("矢高 m。"),side_radius=number("侧弧半径 m。"),
               segments_per_arc=dict(type="integer",minimum=1,maximum=40),
               anchor=dict(type="array",minItems=2,maxItems=2,items=number("轴线在断面中的 U、V 坐标 m。")),
               up=dict(type="array",minItems=3,maxItems=3,items=number("初始参考方向的东、北、上分量。")),
               source=a.string("该路线的断面尺寸、定位及方向出处。",256),
               k_kg_m3=number("本路线有明确依据时才给出原断面 k，kg/m³。"))
    rows = dict(type="array",minItems=1,maxItems=300,items=dict(type="object",properties=row,required=["id"],additionalProperties=False))
    sha = a.string("对应复核步骤的完整 SHA-256。",64,pattern=chain.PIN)
    fields = dict(project=a.NAME,expected_sha256=sha,routes=rows,vent_source=a.string("摩擦系数和断面策略的出处与范围。",384),
                  section_policy=a.string("仅按明确依据选用等效断面。",32,enum=["exact","area_perimeter","area_resistance"]))
    return {
        PREVIEW:a.tool("复核井巷断面输入","指定地下报告项目，返回已核对的原路线和参考尺寸。再次提供基线及逐路线参数，"
                       "预演断面、锚点和初始风路。项目已有断面时只接受逐路线 k 值。只读，不代填条件。",fields,["project"]),
        SAVE:a.tool("生成井巷条件附件","提交与预演相同的参数和 preview_sha256，在工作台资料中新建 JSON 附件副本。"
                    "旧项目不写入，后续仍需预检并另建报告或联用批次。",
                    dict(fields,preview_sha256=sha),["project","expected_sha256","routes","preview_sha256"],writes=True)
    }


def _source(work, project, expected):
    p, check = L._source(work,project,expected)
    need(check["status"]=="study", "先补齐报告和设计条件，生成可核对的地下方案。")
    base = _verified(p/"移交基线.json",check["baseline_sha256"],8*1024**2)["files"]
    design = PLAN+"design.json"
    need(design in base, "缺少本轮设计文件。")
    pin = base[design]["sha256"]
    data = _verified(p/design,pin,128*1024**2)
    need(data["mode"] == "underground", "该表单只用于已有地下中心线的方案。")
    drift = _verified(p/L.DRIFT,base[L.DRIFT]["sha256"],128*1024**2) if L.DRIFT in base else None
    need(not drift or drift["design_sha256"]==pin, "井巷与设计版本不一致。")
    if not drift:
        need("本轮资料.json" in base, "旧轮次缺少复用资料记录，请先生成可续建的报告项目。")
        inputs = _verified(p/"本轮资料.json",base["本轮资料.json"]["sha256"],32*1024**2)
        need(not any(row["role"]=="drifts" for row in inputs["files"]),
             "原项目已登记尚未通过的断面条件，替换专题时请另外新建项目。")
    ug = data["underground"]
    paths = [("ACCESS",ug["access"])] + [(r["id"],r["path"]) for r in ug["drifts"]]
    routes = []
    for code,path in paths:
        need(len(path)>=2 and len(code)<=120,"路线首段缺少坐标或编号过长。")
        routes.append(dict(id=code,start_m=path[0],second_m=path[1],end_m=path[-1],segments=len(path)-1,
                           length_m=math.fsum(math.dist(a,b) for a,b in zip(path,path[1:]))))
    if drift:
        by_id = {r["route"]:r for r in drift["routes"]}
        profiles = {s["id"]:s for s in drift["profiles"]}
        need(set(by_id)=={r["id"] for r in routes},"已生成断面与原路线不对应。")
        for item in routes:
            r = by_id[item["id"]]
            profile = profiles[r["profile"]]
            item.update(profile=r["profile"],shape=profile["shape"],
                        width_m=profile["width_m"],height_m=profile["height_m"])
    summary = dict(ok=True,project=p.name,teaching=check["teaching"],expected_sha256=check["baseline_sha256"],
                   design_sha256=pin,existing_drifts=bool(drift),reference_width_m=ug["width"],
                   reference_height_m=ug["height"],routes=routes,crs=data["crs"],z_datum=data["z_datum"],
                   note="参考宽高只用于比对。断面、轴线锚点、朝向和摩擦系数均需另核出处。",
                   production_approval=False,native_solver_verified=False)
    return summary, data, drift


def _files(summary, entries, source, policy):
    codes = [r["id"] for r in summary["routes"]]
    by_id = {r["id"]:r for r in entries}
    need(len(codes)==len(entries)==len(by_id) and set(codes)==set(by_id),"主开拓和每条巷道均需列出且只能出现一次。")
    profiles, routes, factors = [], [], {}
    ids = {}
    for code in codes:
        row = dict(by_id[code])
        del row["id"]
        k = row.pop("k_kg_m3", None)
        if k is not None:
            need(k>0, "摩擦系数须为有来源的正数。")
            factors[code] = k
        if summary["existing_drifts"]:
            need(not row, "旧断面已封存，本轮只能按路线补录风路条件。")
            continue
        shape = row.get("shape")
        fields = {"height"} if shape=="rectangle" else {"spring_height","rise","side_radius","segments_per_arc"}
        need(shape and set(row)==fields|{"shape","width","source","up","anchor"},
             code+" 缺少断面尺寸、定位、方向或出处，或混入其他形状的字段。")
        anchor, up = row.pop("anchor"), row.pop("up")
        key = chain._digest(row)
        if key not in ids:
            ids[key] = "P%03d" % (len(ids)+1)
            profiles.append(dict(id=ids[key],**row))
        routes.append(dict(id=code,profile=ids[key],anchor=anchor,up=up,source=row["source"]))
    need(not factors or (source and source.strip() and len(factors)==len(codes)),
         "生成风路条件需要逐条给出 k 和可追溯的统一出处。仅做断面时请清空全部风路条件。")
    need(factors or (not source and not policy and not summary["existing_drifts"]),
         "需要提供每条路线的摩擦系数。")
    drift = dict(schema="3dmine-drift-conditions/2",design_sha256=summary["design_sha256"],
                 profiles=profiles,routes=routes) if routes else None
    vent = dict(source=source,k_by_route=factors,section_policy=policy or "exact") if factors else None
    return drift, vent


def _content(obj):
    return (json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf8")


def _model(data, drifts):
    pin = hashlib.sha256(_content(drifts)).hexdigest()
    study = design_drifts.Study(data,drifts,drifts["design_sha256"],pin)
    network = dict(schema="3dmine-drifts/2",name=study.model.name,crs=study.model.crs,z_datum=study.model.datum,
                   units="m",**study.digests,conditions=drifts,profiles=list(study.profiles.values()),
                   routes=study.summaries,segments=study.segments,nodes=study.network.nodes,network=study.network.links,
                   contacts=study.contacts,warnings=study.warnings,
                   metrics=dict(length_m=math.fsum(r["length_m"] for r in study.summaries)))
    return json.loads(_content(network))


def process(work, args, *, save=False, illustrations=False):
    import mine_mcp as api
    work = L.folder(work)
    name = SAVE if save else PREVIEW
    opts = api.arguments(name,dict(args),schemas(api))
    provided = opts.pop("preview_sha256",None)
    baseline = opts.get("expected_sha256")
    summary, data, old = _source(work,opts["project"],baseline)
    if "routes" not in opts:
        need(not opts.keys() - {"project","expected_sha256"}, "请同时提交路线与风路条件。")
        return summary
    need(baseline, "请先查阅路线并保留当前移交基线。")
    drifts, vent = _files(summary,opts["routes"],opts.get("vent_source"),opts.get("section_policy"))
    model = old or _model(data,drifts)
    net = L.mod("vent_bridge").drift_network.convert(model,vent)
    files = {key:_content(v) for key,v in (("drifts",drifts),("vent_settings",vent)) if v is not None}
    pins = {k:hashlib.sha256(raw).hexdigest() for k,raw in files.items()}
    check = chain._digest(dict(schema="mine-profile-inputs/1",work=str(work),project=summary["project"],
                         inputs=opts,files=pins,metrics=net["metrics"],network=net["status"]))
    result = {k:summary[k] for k in ("project","teaching","design_sha256","existing_drifts","expected_sha256",
                                     "production_approval","native_solver_verified")}
    result.update(ok=True,preview_sha256=check,sha256=pins,status=net["status"],metrics=net["metrics"],
                  route_count=len(summary["routes"]),segments=len(model["segments"]),
                  overlaps=sum(x["solid"]=="overlap" for x in model["contacts"]),
                  profiles=[dict(id=r["id"],shape=r["shape"],width_m=r["width_m"],height_m=r["height_m"],
                            area_m2=r["true_area_m2"],mesh_area_m2=r["mesh_area_m2"]) for r in model["profiles"]],
                  notes=[str(t)[:200] for t in (net["review"]+net["warnings"])[:12]],
                  missing=[str(t)[:200] for t in net["missing"][:6]],
                  note="只预演断面与轴线网络。相交体积未扣减，未设置通风动力或核实边界。")
    if not save:
        if illustrations:
            result["drawings"] = [{"id":r["id"],"points":r["points"]} for r in model["profiles"][:10]]
        return result
    need(L.match(check,provided), "几何条件或网络与预演版本不符，请重新复核。")
    L._source(work,summary["project"],baseline)
    names = {"drifts":"井巷断面-"+check[:8]+".json","vent_settings":"风路条件-"+check[:8]+".json"}
    def write(dest):
        for key,raw in files.items():
            path = dest/names[key]
            with path.open("xb") as out:
                out.write(raw)
            need(L.sha(api.regular(path))==pins[key], "写入附件与预演不一致。")
        return [names[k] for k in files]
    paths = chain.publish(work,"井巷条件",write)
    result["attachments"] = dict(zip(files,paths))
    result["next"] = dict(expected_sha256=baseline,**result["attachments"])
    if old:
        result["next"].update(existing=True,project=summary["project"])
    else:
        result["next"].update(previous=summary["project"])
    return result
