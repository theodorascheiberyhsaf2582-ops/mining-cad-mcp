"""Verified, no-overwrite exchange jobs shared by the GUI and the three local MCP services."""
from __future__ import annotations
import argparse
import csv
import hashlib
from html import escape
import importlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote
import native_project
from mine_publish import publish_folder
import native_view
import project_check
import project_inputs

BASE=Path(__file__).resolve().parents[2]
FOLDER="联合建模"
MANIFEST="联动清单.json"
VERSION="mine-link/1"
TARGET_NAMES={"cad":"AutoCAD 2026","gis":"QGIS 与 CloudCompare","solidcraft":"SolidCraft",
       "ventsim":"Ventsim DESIGN 6","hintcad":"纬地 / AutoCAD 2014"}
NAMES={"shared":"三软件联用",**TARGET_NAMES}
DRIFT="成果/06_井巷/drifts.json"
ROAD="成果/06_道路/road.json"
GEO="成果/03_方案/geometry/geometry.json"
HASH=r"[A-Fa-f0-9]{64}"
class LinkError(ValueError):pass

def need(test,why):
    if not test:raise LinkError(why)

def mod(name):
    owner={"mining_suite":"mining","drift_assembly":"solidcraft","vent_bridge":"ventsim","drift_solid":"solidcraft","hint_road":"hintcad",
           "hint_return":"hintcad","mine_cad":"autocad"}
    need(name in owner,"没有此适配器。")
    path=BASE/("mining-cad" if name=="mining_suite" else owner[name]+"-control")/"scripts"
    if str(path) not in sys.path:sys.path.insert(0,str(path))
    module=importlib.import_module(name)
    need(Path(module.__file__).resolve()==path/(name+".py"),"请完整安装当前版本的配套技能。")
    return module

def api():
    from mine_mcp import local,root,regular,relative,document,project_files,unique,invalid_constant
    from types import SimpleNamespace
    return SimpleNamespace(local=local,root=root,regular=regular,relative=relative,document=document,
                           project_files=project_files,unique=unique,invalid_constant=invalid_constant)

def folder(work):
    a=api()
    p=a.root(Path(work))
    need(p!=Path.home() and not p.is_relative_to(BASE) and not BASE.is_relative_to(p),
         "请选择技能和用户根目录之外的本机专用项目目录。")
    need(not any(os.path.lexists(q/n) for q in (p,*p.parents) for n in project_inputs.SEALS),
         "项目工作区应在移交、运行或交付目录之外。")
    return p

def single(name):
    need(type(name)==str and 0<len(name)<=80,"请用 1 至 80 个字符的单层目录名。")
    k=api().relative(name,single=True)
    need(k.name.casefold() not in project_inputs.RESERVED,"请勿将系统固定目录名用作项目或批次名。")
    return k

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def match(actual,expected):
    return expected is None or (isinstance(expected,str) and re.fullmatch(HASH,expected) and actual==expected.lower())

def data(path,limit=32*1024**2):
    a=api()
    raw=a.regular(path,limit).read_bytes()
    obj=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=a.unique,parse_constant=a.invalid_constant)
    need(isinstance(obj,dict),"需要一份结构完整的 JSON 对象。")
    return obj

def save(path,value):
    with path.open("x",encoding="utf8",newline="\n") as out:
        if isinstance(value,str):out.write(value)
        else:json.dump(value,out,ensure_ascii=False,allow_nan=False,indent=2)
        out.write("\n")

def _source(work,name,expected=None):
    a=api(); p=a.local(folder(work)/single(name))
    a.project_files(p)
    result=project_check.check(p,expected_sha256=expected)
    need(result["ok"] and result.get("baseline_sha256"),"报告移交文件或指定的基线已变化，未执行联动。")
    return p,result

def baseline(work,project,expected_sha256=None,native_sha256=None,*,native=False):
    p,check=_source(work,project,expected_sha256)
    ref=check["baseline_sha256"]
    ans=dict(ok=True,project=p.name,baseline_sha256=ref,native_sha256=None,teaching=check["teaching"],
             targets=[],scenes=[],segments=[],stage="needs_inputs",note="当前只有资料核查或缺项，请补充设计依据后另建一轮。")
    if check["status"]!="study":return p,ans,None
    need(data(p/"状态.json").get("balance")=="balanced",
         "矿量收支尚未通过核对。")
    geo=data(p/GEO,128*1024**2)
    need(geo["units"]=="m" and geo["crs"] and geo["z_datum"],"需明确米制坐标及高程基准。")
    ans.update(stage="native_pending",crs=geo["crs"],z_datum=geo["z_datum"],note="联动使用报告项目原件副本。原生场景缺失时先运行 native_prepare。")
    v=None
    if native or native_sha256 or native_project._target(p).is_dir():
        v=native_project.verify(p,ref,native_sha256)
        need(v["ok"],"原生件与本轮资料不一致。")
        ans.update(stage="native_ready",targets=["cad","gis"],native_sha256=v["native_sha256"],
                   scenes=[s["key"] for s in v["scenes"]]+(["block_surface"] if v["block_count"] else []),
                   note="几何来自本轮受核验的原生场景。路线与风网来自相应原始专题，批次不改变项目原件。")
    for src,targets in ((DRIFT,["solidcraft","ventsim"]),(ROAD,["hintcad"])):
        if (p/src).exists():
            d=data(p/src,128*1024**2)
            need(all(d[k]==geo[k] for k in ("crs","z_datum","units")),"专项坐标或高程基准与设计总图不一致。")
            ans["targets"].extend(targets)
            if src==DRIFT:
                ans["segments"]=[dict(route=s["route"],segment=s["segment"]) for s in d["segments"]]
    return p,ans,v

def status(work,project):
    return baseline(work,project)[1]

def _dest(work,batch):
    a=api(); root=a.local(folder(work)/FOLDER)
    for p in (root,*root.parents):
        if p.exists():
            need(p.is_dir() and not any(os.path.lexists(p/n) for n in (*project_inputs.SEALS,MANIFEST)),
                 "联合建模目录与现有项目冲突，请改用独立工作区。")
    return a.local(root/single(batch))

def _inventory(path):
    a=api()
    files={};total=0
    todo=[path]
    while todo:
        d=todo.pop()
        for x in a.local(d).iterdir():
            if x==path/MANIFEST:continue
            rel=x.relative_to(path).as_posix()
            p=a.local(x)
            if p.is_dir():
                need(len(x.relative_to(path).parts)<9 and len(todo)<10000,"批次目录过深或过多。")
                need(any(x.iterdir()),"批次目录出现未登记的空目录。")
                todo.append(x);continue
            p=a.regular(p,512*1024**2)
            n=p.stat().st_size; total+=n
            need(total<=3*1024**3 and len(files)<24000,"当前批次太大，请分批处理。")
            files[rel]=dict(bytes=n,sha256=sha(p))
    return dict(sorted(files.items()))

def _summary(val):
    if isinstance(val,float):return format(val,".7g")
    return str(val)

def _page(meta,links):
    cards=[]
    for key,b in meta["results"].items():
        stats=[]
        for k,cn in (("status","状态"),("layers","图层"),("points","点"),("lines","线"),("faces","三角面"),
                     ("dwg_roundtrip_delta_m","重开最大坐标差 / m"),("cloud_points","点云数"),("horizontal_m","平距 / m"),
                     ("along_m","空间长 / m"),("stations","桩号数"),("hdm_sections","法向断面"),
                     ("verified_count","核验段数"),("requested","请求段数"),("volume_m3","单段棱柱 / m³"),
                     ("nodes","节点"),("airways","风路"),("cycles","回路数"),("total_length_m","总长 / m"),
                     ("max_flow_residual_m3s","最大节点残差 / m³/s"),("max_cycle_residual_pa","最大回路残差 / Pa"),
                     ("nonzero","非零已存风量"),("section_policy","断面策略")):
            v=b.get(k,b.get("summary",{}).get(k,b.get("metrics",{}).get(k)))
            if isinstance(v,(int,float,str)):
                if k=="status":
                    v={"dwg_verified":"DWG 重开通过","dxf_verified":"DXF 读回通过","dwg_unverified":"仅保留 DXF",
                       "needs_review":"需要复核","needs_conditions":"待补依据","verified":"读回通过","unverified":"待实机验证",
                       "file_verified":"交换文件已核对","initial_ready":"仅初始模型","saved_state":"文件已存结果",
                       "independent_verified":"独立试算已回读","template_missing":"缺原厂模板","independent_only":"独立试算"}.get(v,v)
                stats.append(f'<div><dt>{cn}</dt><dd>{escape(_summary(v))}</dd></div>')
        groups=[n for n in links if n.startswith(key+"/")]
        if key=="shared":
            groups.remove("shared/index.html")
            groups.insert(0,"shared/index.html")
        files=[]
        for n in groups:
            label={"shared/index.html":"查看逐段三维对照","shared/mine/geometry.3dp":"3DMine 井巷工程",
                   "shared/assembly/mine.sc":"SolidCraft 总装","shared/assembly/mine.step":"STEP 总装",
                   "shared/segments.csv":"巷道与风路对照表"}.get(n,n.split("/",1)[1])
            files.append(f'<a href="{quote(n)}">{escape(label)}</a>')
        cards.append(f'<section><h2>{escape(NAMES[key])}</h2><dl>{"".join(stats)}</dl>'
                     f'<p>{escape(b.get("note",""))}</p><div class="links">{"".join(files[:18])}</div>'+
                     (f'<details><summary>余下 {len(files)-18} 份文件</summary><div class="links">{"".join(files[18:])}</div></details>' if len(files)>18 else '')+'</section>')
    notes="".join("<li>"+escape(str(t))+"</li>" for t in meta["warnings"])
    p=escape(meta.get("project") or "独立模型")
    which=escape(meta["batch"])
    sub=" · ".join(escape(str(x)) for x in [meta.get("crs"),meta.get("z_datum"),meta.get("scene")] if x)
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>联合建模 · """+which+"""</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f5;color:#19353e;font:16px/1.65 "Microsoft YaHei UI",sans-serif}
main{max-width:1100px;margin:auto;padding:28px 5% 64px}header{background:#143d48;color:white;padding:28px;border-radius:14px}
h1,h2,dl,p{margin:8px 0}h1{font-size:clamp(24px,4vw,35px)}h2{font-size:21px}header small{color:#a3e4d7;letter-spacing:2px}
section,aside{margin:18px 0;background:white;padding:22px;border-radius:12px;border:1px solid #dce7e5}
aside{background:#fff8e9;color:#704616}p{font-size:14px}dl,.links{display:flex;flex-wrap:wrap;gap:8px}
dl div{padding:8px 14px;background:#eff6f5;border-radius:6px}dt{font-size:12px}dd{margin:0;font:600 17px/1.6 "Segoe UI",sans-serif}
a{color:#006659;text-underline-offset:3px;overflow-wrap:anywhere}.links a{padding:5px 10px;border:1px solid #d0dbda;border-radius:5px;font-size:14px}
a:hover{background:#d3f7f0}details{margin-top:12px}summary{cursor:pointer}li{margin:.3em 0}footer{font-size:14px}header,li,section{overflow-wrap:anywhere}
</style><main><header><small>矿山联合建模 · 2.7"""+(" · 教学数据" if meta.get("teaching") else "")+f"""</small><h1>{p}　/　{which}</h1><p>{sub}</p></header>
{('<aside><strong>使用前请复核</strong><ul>'+notes+'</ul></aside>') if notes else ''}{"".join(cards)}
<footer>以下文件只供交换与专业复核。请另复制工作件，保留本目录原状。 <a href="{quote(MANIFEST)}">查文件清单与来源摘要</a></footer></main></html>"""


def _response(dst,m,digest):
    return dict(ok=True,folder=str(dst),index=str(dst/"index.html"),sha256=digest,batch=m["batch"],
                **({"shared_index":str(dst/"shared/index.html")} if "shared" in m["results"] else {}),
                project=m.get("project"),status=m["status"],warnings=m["warnings"][:45],teaching=m.get("teaching",False),
                results=m["results"],files=len(m["files"]),baseline_sha256=m.get("baseline_sha256"),
                native_sha256=m.get("native_sha256"),note="文件校验不等于应用内操作、适用性或签审结论。")

def _publish(work,batch,fn):
    path=_dest(work,batch)
    need(not os.path.lexists(path),"已有同名批次，请核对原件或换用新批次名。")
    path.parent.mkdir(exist_ok=True,parents=True)
    need(_dest(work,batch)==path,"批次位置发生变化。")
    with TemporaryDirectory(dir=path.parent,prefix=".link-") as tmp:
        out=Path(tmp)/"data";out.mkdir()
        m=fn(out)
        m.update(schema=VERSION,batch=batch)
        m.setdefault("warnings",[])
        m.setdefault("status","complete")
        files=_inventory(out)
        need(files and "index.html" not in files and all(k.split("/")[0] in m["results"] for k in files),
             "批次缺少可核对的联动文件。")
        save(out/"index.html",_page(m,files))
        files["index.html"]=dict(bytes=(out/"index.html").stat().st_size,sha256=sha(out/"index.html"))
        m["files"]=files
        save(out/MANIFEST,m)
        digest=sha(out/MANIFEST)
        need(_inventory(out)==files and digest==sha(out/MANIFEST),"输出文件发生变化。")
        need(_dest(work,batch)==path and not os.path.lexists(path),"同名批次已生成，停止发布。")

        def recheck():
            need(_dest(work,batch)==path and _inventory(out)==files and
                 digest==sha(api().regular(out/MANIFEST,16*1024**2)),
                 "重试发布前批次位置或内容发生变化。")

        publish_folder(out,path,recheck)
    return _response(path,m,digest)

def _verified(work,batch,expected_sha256=None,*,kind=None,verify_source=True):
    root=_dest(work,batch)
    manifest=api().regular(root/MANIFEST,16*1024**2)
    code=sha(manifest)
    need(match(code,expected_sha256),"原批次的联动清单与独立摘要不符。")
    m=data(manifest,16*1024**2)
    need(m.get("schema")==VERSION and m.get("batch")==batch and isinstance(m.get("results"),dict)
         and m["results"] and set(m["results"])<=set(NAMES) and "index.html" in m["files"],
         "需要完整的联动批次。")
    need(not kind or kind in m['results'],"该批次不含所选软件的成果。")
    need(_inventory(root)==m["files"] and sha(manifest)==code,"联动批次出现缺失、额外文件或内容更改。")
    if m.get("project") and verify_source:
        need(re.fullmatch(HASH,m.get("baseline_sha256","")),"缺少报告来源摘要。")
        p,v=_source(work,m["project"],m["baseline_sha256"])
        need(v["status"]=="study","原项目尚未形成方案。")
        if m.get("native_sha256"):
            need(native_project.verify(p,m["baseline_sha256"],m["native_sha256"])["ok"],"原生清单未通过。")
    if "shared" in m["results"]:
        need("shared/model.json" in m["files"] and "shared/index.html" in m["files"] and
             {"solidcraft","ventsim"}<=m["results"].keys() and
             m.get("operation") in ("shared_from_report","shared_from_vent","shared_from_solid"),"联用批次不完整。")
        if m["operation"]=="shared_from_report":
            need(m.get("project") and m.get("native_sha256"),"联用项目来源不完整。")
        elif m["operation"]=="shared_from_solid":
            need(m.get("project") and m.get("native_sha256") and "shared/revision.json" in m["files"],
                 "SC 复核稿的来源记录不完整。")
            if verify_source:
                need(m.get("source_sha256") and m.get("source_batch"),"缺少父批次摘要。")
                _,previous,_=_verified(work,m["source_batch"],m["source_sha256"],kind="shared",verify_source=False)
                need(previous["operation"]=="shared_from_report" and
                     all(previous[k]==m[k] for k in ("project","native_sha256","baseline_sha256")),
                     "原报告联用批次发生变化。")
        elif verify_source:
            import vent_placement
            _,_,pin=vent_placement.checked_network(work,m["source_batch"],m["source_sha256"])
            if m.get("task"):
                task=m["task"]
                saved=vent_placement.observed(work,m["source_batch"],pin,task["run_id"],task["task_sha256"])
                need(saved["return_sha256"]==task["return_sha256"]==m["files"]["ventsim/F5.vsm"]["sha256"],
                     "原任务回件与联用件不一致。")
    if "hintcad" in m["results"]:
        need(mod("hint_road").verify(root/"hintcad")["ok"],"纬地输出不匹配。")
    return root,m,code

def verify(work,batch,*,expected_sha256=None,kind=None):
    try:
        root,m,code=_verified(work,batch,expected_sha256,kind=kind)
    except (KeyError,ValueError,RuntimeError,OSError,TypeError,ArithmeticError,IndexError):
        return dict(ok=False,batch=batch,status="not_verified",
                    note="批次或来源核对未通过。请检查名称、原项目、归档摘要以及是否增删、修改了交付件。")
    return dict(ok=True,batch=batch,sha256=code,folder=str(root),index=str(root/"index.html"),status=m["status"],
                targets=list(m["results"]),files=len(m["files"]),project=m.get("project"),
                pinned=expected_sha256 is not None,production_approval=False,
                note="批次目录和文件与清单相符。有关联报告时已复查其基线。请另行确认资料来源、专业结论及软件内回读。")

def build(work,project,batch,targets,*,scene="overview",route=None,segment=1,all_segments=False,
          vent_settings=None,dwg=False,start_station_m=0.,expected_sha256=None,native_sha256=None,run_id=None,shared=False,suite_info=None,vent_sha256=None):
    work=folder(work)
    need(isinstance(targets,list) and 1<=len(targets)<=len(TARGET_NAMES) and all(type(x)==str and x in TARGET_NAMES for x in targets)
         and len(set(targets))==len(targets),"请列出不重复的目标软件。")
    need(type(dwg)==bool and (not dwg or "cad" in targets),"需要 DWG 时请同时勾选 CAD。")
    need((not vent_settings or "ventsim" in targets) and (not start_station_m or "hintcad" in targets),
         "风路依据须配合 Ventsim 使用，起桩须配合纬地使用。")
    need(type(segment)==int and segment>0 and type(all_segments)==bool and not (all_segments and (route or segment!=1)),
         "请指定一段，或选择全段，不能同时指定。")
    need(type(shared)==bool and (not shared or (all_segments and {"solidcraft","ventsim"}<=set(targets))),
         "三软件联用需同时选择 SolidCraft 全段与 Ventsim。")
    use_geo=bool({"cad","gis"}.intersection(targets))
    need(use_geo or (not run_id and scene=="overview"),"场景或运行视图只适用于 CAD 或 GIS。")
    need("solidcraft" in targets or (not route and not all_segments and segment==1),"路线和井巷段号仅用于 SolidCraft。")
    need(type(start_station_m) in (float,int) and math.isfinite(start_station_m) and 0<=start_station_m<=1e9
         and abs(start_station_m-round(start_station_m,3))<1e-10,"起桩为米，最多三位小数。")
    p,base,pack=baseline(work,project,expected_sha256,native_sha256,native=use_geo or shared)
    need(base["stage"]!="needs_inputs" and set(targets)<=set(base["targets"]),
         "本轮缺少所选专题或原生场景，先查 link_status。补全依据后再另建批次。")
    need(not shared or "drifts" in base["scenes"],"请先在 3DMine 原生项目中生成井巷场景。")
    need(not use_geo or scene in base["scenes"],"未找到所选场景。")
    if "solidcraft" in targets:
        pairs=[(s["route"],s["segment"]) for s in base["segments"]]
        need((all_segments and 0<len(pairs)<=250) or (not all_segments and (route,segment) in pairs),
             "请使用 link_status 返回的路线和段号。全段一次最多 250 段。")
    settings=None;origin_hash=None
    need(vent_sha256 is None or (vent_settings and isinstance(vent_sha256,str) and re.fullmatch(HASH,vent_sha256)),
         "风路条件与预检摘要需配套提供。")
    if vent_settings:
        vf=api().document(work,vent_settings,(".json",))
        origin_hash=sha(vf)
        need(vent_sha256 is None or match(origin_hash,vent_sha256),"风路条件自预检后发生变化，请重新核对。")
        settings=data(vf,512*1024)
        need(sha(vf)==origin_hash,"风路条件已变化。")
    def create(out):
        results={};notes=[];partial=False
        meta=dict(project=project,teaching=base["teaching"],crs=base["crs"],z_datum=base["z_datum"],units="m",
                  baseline_sha256=base["baseline_sha256"],native_sha256=base["native_sha256"],
                  scene=scene if use_geo else None,source_run=run_id,settings_sha256=origin_hash,
                  results=results,warnings=notes)
        if suite_info is not None:
            meta["suite"]=suite_info
            notes.extend(suite_info["missing"])
            partial|=bool(suite_info["missing"])
            if suite_info["relative_station"]:notes.append("未给出起桩依据。纬地交换件从零起仅表示相对里程。")
        if use_geo:
            if run_id:
                import native_tools
                a=api();a.need=need
                req=native_tools._request(a,work,run_id)[1]
                view=native_view.replay(p,pack,scene,req)
                meta["selection"]=req.get("selection",{})
                notes.append("CAD 和 GIS 仅交换运行编号对应的原筛选范围。其他专题仍采用报告整轮资料。")
            else:
                view=native_view.render(p,pack,scene,"default",{})
            model=view.model
            need(model is not None,"观察块体可选 block_surface，原始 BLK 不直接转 CAD。")
            meta["source_geometry_sha256"]=view.source_hash
            if scene=="overview":notes.append("联合观察图为便于观察可能去掉地表和采坑封盖。体积复核请回到设计全图和矿量复算。")
            if "cad" in targets:
                cad=mod("mine_cad").build(model,out/"cad",dwg=dwg)
                results["cad"]=cad
                if dwg and not cad["dwg_verified"]:
                    partial=True;notes.append(cad["action"])
            if "gis" in targets:
                import mine_gis
                gisargs=dict(crs=base["crs"],z_datum=base["z_datum"],scene=scene)
                item=mine_gis.build(model,out/"gis",**gisargs)
                need(item["ok"] and mine_gis.verify(model,out/"gis",**gisargs)["ok"],"三维 GIS 文件未通过复查。")
                results["gis"]=dict(status="file_verified",summary=item["summary"],
                    note="保留原始坐标和标高，未指定 EPSG。竖直三角面以闭合三维边线单列。点云列见 coordinates.json。")
        if "hintcad" in targets:
            hint=mod("hint_road")
            h=hint.build(p/ROAD,out/"hintcad",start_station_m=start_station_m)
            need(h["ok"] and hint.verify(out/"hintcad")["ok"],"纬地交换件未通过回读。")
            results["hintcad"]=dict(status="file_verified",summary=h["summary"],native_verified=False,host="AutoCAD 2014",
                    note="按纬地交换格式核对。未调用纬地宿主。请在 2014 中复核交点、桩号、半径、纵横断和设计线。")
            notes.extend(str(s)[:380] for s in h["warnings"][:15])
        if {"ventsim","solidcraft"}.intersection(targets):
            source=data(p/DRIFT,128*1024**2)
            if "ventsim" in targets:
                vent=mod("vent_bridge")
                item=vent.from_mine(source,out/"ventsim",settings)
                results["ventsim"]=item
                partial|=not item["initial_verified"]
                notes.extend(str(n)[:380] for k in ("missing","review","warnings") for n in item[k][:8])
            if "solidcraft" in targets:
                solid=mod("drift_solid")
                if all_segments:
                    r=solid.build_many(source,pairs,out/"solidcraft")
                    values=dict(requested=r["requested"],verified_count=sum(s["status"]=="verified" for s in r["items"]))
                else:
                    r=solid.build(source,route,segment,out/"solidcraft")
                    values=dict(requested=1,verified_count=int(r["verified"]),route=route,segment=segment,
                                volume_m3=r["expected"]["volume_m3"])
                results["solidcraft"]=dict(status=r["status"],verified=r["verified"],**values,
                     note="断面离散多边形的单段直棱柱。局部毫米，定位矩阵见 transform.json。未扣斜接、交叉或重叠，不能把各段体积直接相加作为工程量。")
                if not r["verified"]:
                    notes.append("未确认匹配的 SolidCraft 引擎，仅交付断面和建模命令。");partial=True
                if "ventsim" in targets:notes.append("实体按分段离散轮廓生成。风网使用流通断面与指定等效策略，二者面积口径需分别核对。")
        if shared:
            import shared_model
            item=shared_model.from_project(p,out,source,base["teaching"])
            meta["results"]={"shared":item,**results}
            partial|=not item["verified"]
            meta["operation"]="shared_from_report"
        if settings is not None:need(sha(vf)==origin_hash,"风路条件在处理过程中发生改变。")
        final=project_check.check(p,expected_sha256=base["baseline_sha256"])
        need(final["ok"],"处理过程中报告文件已变化。")
        if use_geo or shared:need(native_project.verify(p,base["baseline_sha256"],base["native_sha256"])["ok"],"原生件发生变化。")
        meta["status"]="review" if partial else "complete"
        return meta
    return _publish(work,batch,create)
