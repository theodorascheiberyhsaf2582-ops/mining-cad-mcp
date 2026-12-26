"""MCP schemas and narrow adapters. The client cannot choose an executable or an arbitrary output."""
from __future__ import annotations

from pathlib import Path
import json
import re

import h_session
import native_blocks
import native_flow
import native_geometry
import native_project as project
import native_return
import native_roundtrip
import native_subset
import native_view
import project_inputs

SCENES = r"^(?:overview|design|drilling|drifts|road|blocks|cut|model|block_surface|(?:base|cap)_[0-9]{3,5})$"
RUN_ID = r"^[0-9]{8}-[0-9]{6}-[a-f0-9]{12}$"
HASH = r"^[0-9a-fA-F]{64}$"


def schemas(api):
    field, flag, tool = api.string, api.flag, api.tool
    scene = field("使用本轮场景编号。overview 联合观察，design 完整总图。原块可选 model 属性 BLK 或 block_surface 按 MAT 着色的 3DP 外表面。", 20, pattern=SCENES)
    keys = dict(project=api.NAME,
                expected_sha256=field("项目移交基线摘要。", 64, pattern=HASH),
                native_sha256=field("独立保存的原生清单摘要。", 64, pattern=HASH))
    orientation = field("default 保留原视角，iso 正交轴测，plan 俯视，front 正面，side 侧面。BLK 仅接受 default。",
                        8, enum=["default","iso","plan","front","side"], default="default")
    receipt = field("由 design_run、native_open 或 native_view 返回的本机运行编号。",28,pattern=RUN_ID)
    additions = {k:api.REPORT[k] for k in (*project_inputs.MANY,*project_inputs.SPECIAL)}
    code = dict(type="integer", minimum=1, maximum=2147483647)
    codes = [code, dict(type="array", items=code, minItems=1, maxItems=128, uniqueItems=True)]
    filters = dict(material=dict(anyOf=codes,description="MAT 编号，单个整数或数组。"),
                   category=dict(anyOf=codes,description="CAT 编号，单个整数或数组。"))
    for name, label in (("min_grade","最低品位"),("max_grade","最高品位"),("min_z","最低质心 Z"),("max_z","最高质心 Z")):
        filters[name] = dict(type="number",description=label+"，含端点，使用原表的单位。")
    return {
        "design_run": tool("从报告到原生设计", "按已确认的来源新建一轮，生成报告核查、可计算方案、图册、矿量复算和 H 原生件。"
                           "资料不足时返回缺项，保留项目。明确要求实机演示或全流程时将 open_in_3dmine 设为真，启动 H 打开已核验的独立副本。",
                           dict(project=api.NAME, **api.REPORT, open_in_3dmine=flag("核验通过后打开联合观察场景。")),
                           ["project","report"], writes=True, **api.REPORT_RULES),
        "design_resume": tool("补资料后续建方案", "复查 previous 项目和原始副本，复用同一主报告和原选项。"
                              "仅追加缺少的资料，另建 project，继续计算、原生建模与核对。要替换旧附件或改变原有设计依据，请另用 design_run。",
                              dict(project=api.NAME, previous=api.NAME, expected_sha256=keys["expected_sha256"], **additions,
                                   open_in_3dmine=flag("核验通过后打开联合观察场景。")),
                              ["project","previous"], writes=True, anyOf=[dict(required=[k]) for k in additions], **api.REPORT_RULES),
        "native_status": tool("查询 H 版与运行记录", "只读检查已知版本的 EXE 和核心文件。提供 run_id 时核对本次副本和回执。未提供时不枚举其他工程。",
                              dict(run_id=receipt)),
        "design_status": tool("复查设计进度和待办", "按项目基线恢复状态，只读复查各阶段记录、矿量收支、工况缺口和已生成的原生包。"
                              "按页查看未完成或待复核事项，若调用中断先查此项。不会启动 H 版或新建项目。",
                              dict(**keys,offset=dict(type="integer",minimum=0,maximum=1000000,default=0),
                                   limit=dict(type="integer",minimum=1,maximum=30,default=12)),["project"]),
        "native_prepare": tool("生成原生工程", "从已核验的完整方案生成独立 3DP、3DS、3DM 和可用 BLK。已有同名成果只读复查。",
                               {k:v for k,v in keys.items() if k != "native_sha256"}, ["project"], writes=True),
        "native_check": tool("复核原生工程", "复核移交基线、逐图点线、网格坐标与面索引、工程包、年度场景和块体。",keys,["project"]),
        "native_inspect": tool("查询场景和块体属性", "只读核对项目和场景。几何返回实际图层、点线网与坐标范围。model 返回原块 MAT、CAT、品位列、质心高程分布。"
                               "仅描述本次交付数据，不读取桌面活动图。",
                               dict(**keys,scene=scene,offset=dict(type="integer",minimum=0,maximum=300000,default=0),
                                    limit=dict(type="integer",minimum=1,maximum=128,default=48)),["project","scene"]),
        "native_view": tool("按图层、剖面或块体条件生成视图", "核验后新建工作副本。几何按图层选取，可按坐标剖切或设视角。"
                            "model 和 block_surface 按 MAT、CAT、品位、质心高度交集筛块，保留原始网格位置。实机查看设 open_in_3dmine。"
                            "保留 run_id 供 native_compare 精确复查本次范围。",
                            dict(**keys,scene=scene,direction=orientation,**filters,
                                 layers=dict(type="array",items=field("实际图层全名。",128),minItems=1,maxItems=128,
                                             uniqueItems=True,description="只保留 native_inspect 中选定的层，区分大小写。"),
                                 section_axis=field("剖切平面的法向轴。x、y 为垂直剖面，z 为水平切片。",1,enum=["x","y","z"]),
                                 coordinate=dict(type="number",description="该轴上的绝对剖切坐标，与 section_axis 同时提供。"),
                                 open_in_3dmine=flag("同时用本机 H 版打开新副本。默认仅生成核对。")),
                            ["project","scene"],writes=True),
        "native_open": tool("在 H 版打开场景", "仅在需要原生软件时调用。先复查本轮，另存唯一工作副本，用已知 H 程序打开，返回运行编号。"
                            "不接管旧图。中断时先查运行记录，不自动重复启动。", dict(**keys, scene=scene, direction=orientation),
                            ["project","scene"], writes=True),
        "native_reopen": tool("核对后重开回件", "先用 native_compare 核对，再指定同一包外回件及其 SHA-256。"
                              "复核通过后，从 3DP 回件的实际点线和网格重建干净的 H 工程，另开副本。BLK 要求完全相同。"
                              "剖切或筛选需要原运行编号。不运行外来工程内容，不继承外部显示配置。",
                              dict(**keys,scene=scene,run_id=receipt,returned=field("原生回件相对路径，限 .3dp 或 .blk。"),
                                   return_sha256=field("核对通过时返回的 project_sha256 或 BLK sha256。",64,pattern=HASH)),
                              ["project","scene","returned","return_sha256"],writes=True),
        "native_compare": tool("核对 H 版回件和显示读数", "选择一类，交包外 3DP、完整 3DS / 3DM 组合，或用 model 交 BLK、回导质心 TXT 或 dblock 显示读数。"
                               "筛选件和剖面须带上 run_id。文件或读数吻合不能证明操作来源。",
                               dict(**keys,scene=scene,run_id=receipt, saved_project=field("包外 .3dp 相对路径。"), strings=field("包外 .3ds 相对路径。"),
                                    meshes=field("包外 .3dm 相对路径。"), block_model=field("包外 .blk 相对路径。"),
                                    h_export=field("H 版回导质心 TXT 相对路径，按本次所选 SLOT 逐格比对。"),
                                    grade_decimals=dict(type="integer", enum=[4], description="仅当已确认回导品位保留四位小数时提供。"),
                                    object_name=field("点浏览器显示的本次块体模型全名。",40),
                                    display_message=field("H 信息栏最后一条 dblock 结果，含块体个数和显示面数。",152)),
                               ["project","scene"], anyOf=[{"required":[n]} for n in
                                    ("saved_project","strings","meshes","block_model","h_export","display_message")])
    }


_brief = native_flow._brief


def _folder(api, work, name):
    p = api.local(work / api.relative(name, single=True))
    from project_inputs import RESERVED
    api.need(p.name.casefold() not in RESERVED,"此目录用于联合建模、原生交付或运行，请使用其他项目名。")
    return p


def _run(api, work, project_name, open_in_3dmine=False, *, previous_check=None, **args):
    p = _folder(api, work, project_name)
    # Existing projects must never be silently reused as new input.
    opts = api.report_args(work, project=project_name, **args)
    built = api.projects.build(opts,previous_check=previous_check)
    api.project_files(p)
    return native_flow.finish(p,built,open_in_3dmine)


def _resume(api, work, dest, previous, expected_sha256=None, open_in_3dmine=False, **additional):
    """Respect pinned provenance, preserve all originals and never merge older outputs."""
    api.need(additional, "请明确列出要补入的文件。")
    prior = _folder(api,work,previous)
    api.need(prior != dest and not dest.exists(),"保留前轮，请另选未使用的轮次名。")
    api.project_files(prior)
    old = api.review.check(prior,expected_sha256=expected_sha256)
    api.need(old["ok"],"前轮基线未通过复查，请核对版本。")
    opts = project_inputs.reload_inputs(prior)
    roles = dict(grade=opts.grade, combined=opts.combined, basic=opts.basic)
    for key,path in project_inputs.items(opts):
        rel = path.relative_to(work).as_posix()
        if key in project_inputs.MANY:
            roles.setdefault(key, []).append(rel)
        else:
            roles[key] = rel
    for key,values in additional.items():
        if key in project_inputs.MANY:
            roles.setdefault(key, []).extend(values)
            api.need(len(roles[key]) <= 12, "同类附件合计超过 12 份，请核对用途。")
        else:
            api.need(key in project_inputs.SPECIAL and key not in roles, "如需替换已有专题资料，请用 design_run 新建独立轮次。")
            roles[key] = values
    api.need("road" not in roles or "drifts" not in roles,"露天道路和地下井巷需分轮提供。")
    expected = project_inputs.preflight(opts)
    merged = api.report_args(work,project=dest.name,**roles)
    fingerprint = project_inputs.preflight(merged)
    api.need(all(row in fingerprint["files"] for row in expected["files"]) and
             api.review.check(prior,expected_sha256=old["baseline_sha256"])["ok"],
             "原资料发生变化，请重新核实版本，未继续生成。")
    out = _run(api,work,dest.name,open_in_3dmine,previous_check=fingerprint,**roles)
    out["resumed_from"] = dict(project=prior.name,status=old["status"],baseline_sha256=old["baseline_sha256"])
    return out


def _request(api, work, run_id):
    batch = api.local(work/project.RUNS/run_id)
    req = json.loads(api.regular(batch/"请求.json",131072).read_bytes())
    name = req["copy_file"]
    api.need(req.get("schema")=="mine3d-launch/1" and req["run_id"]==run_id and
             re.fullmatch(SCENES, req["scene"]) and re.fullmatch(HASH,req["copy_sha256"]) and
             name=="m"+run_id[-7:]+(".blk" if req["scene"]=="model" else ".3dp"),
             "本机请求记录不完整。")
    return batch, req


def _status(api, work, run_id=None):
    r = h_session.status()
    if not run_id:
        return r
    batch,req = _request(api, work, run_id)
    name = req["copy_file"]
    copy = api.regular(batch / name,h_session.LIMIT)
    r.update(run_id=run_id, copy_unchanged=h_session.digest(copy)==req["copy_sha256"],
             copy_path=str(copy),recorded=False, import_verified=False)
    if not api.local(batch/"回执.json").is_file():
        r["note"] = "已见启动请求，未见完整回执。请检查 H 版是否已打开，避免重复启动。"
        return r
    answer = json.loads(api.regular(batch/"回执.json",131072).read_bytes())
    requested = req.get("open_requested", True)
    started = answer.get("app_started")
    failed = answer.get("launch_failed") is True
    api.need(answer.get("run_id")==run_id and answer.get("copy")==name and answer.get("scene")==req.get("scene")
             and type(started) is bool and requested is (started or failed) and not (started and failed)
             and answer.get("open_requested",requested) is requested
             and (not started or type(answer.get("pid")) is int)
             and answer.get("copy_sha256",req["copy_sha256"]) == req["copy_sha256"]
             and answer.get("native_sha256")==req.get("native_sha256")
             and answer.get("baseline_sha256")==req.get("baseline_sha256") and
             re.fullmatch(SCENES,req["scene"]), "启动回执与本轮不一致。")
    r.update(recorded=True, pid=answer.get("pid"), scene=req["scene"], app_started=started,
             launch_failed=failed,open_requested=requested,
             same_process_running=h_session.same_process(answer) if started else None,
             may_close_with_client=started,
             extraction_observed=answer.get("extraction_observed") is True,
             note=("按启动时间、程序位置和 PID 核对本次进程。进程状态无法证明活动图面。另存后用 native_compare 比对。"
                   if started else "当时仅生成独立副本，未请求启动 H 版。"))
    if failed:
        r["note"] = "本次工作副本已生成，但 H 版启动失败，请核对软件版本和路径。"
    if not r["copy_unchanged"]:
        r["note"] = "工作副本已经变化。请保留修改，用 native_compare 按 run_id 与原始范围核对。"
    return r


def _external(api, work, p, name, suffix):
    path = api.document(work, name, (suffix,))
    api.need(not any(path.is_relative_to(root) for root in (p,work/project.OUT)), "请指定移交目录和原生基线以外的独立回件。")
    return path


def _reopen(api, work, p, scene, returned, return_sha256, expected_sha256=None,
            native_sha256=None, run_id=None):
    path = _external(api,work,p,returned,".blk" if scene == "model" else ".3dp")
    req = _request(api,work,run_id)[1] if run_id else None
    api.need(h_session.digest(path)==return_sha256.lower(),"回件的 SHA-256 已变化，请重新核对。")
    result = project.verify(p,expected_sha256,native_sha256)
    api.need(result["ok"], "原生基线未通过复查。")
    return native_view.reopen(p,result,scene,req,path,return_sha256)


def _compare(api, work, p, scene, expected_sha256=None, native_sha256=None, run_id=None,
             grade_decimals=None, object_name=None, display_message=None, **args):
    api.need(bool(object_name)==bool(display_message) and (not display_message or run_id),
             "显示读数请同时提供 run_id、块体模型名称和信息栏中最后一条 dblock 结果。")
    api.need(sum(bool(args.get(k)) for k in ("saved_project","block_model","h_export"))+
             bool(args.get("strings") or args.get("meshes")) + bool(display_message) == 1,
             "请只提交工程、分立点线与网格、BLK、质心回导或显示读数中的一类。")
    api.need((scene=="model")==bool(args.get("block_model") or args.get("h_export") or display_message),
             "核对块体用 model，核对几何请选对应场景。")
    result = project.verify(p, expected_sha256, native_sha256)
    api.need(result["ok"], "请先补齐完整方案与原生基线。")
    req = _request(api, work, run_id)[1] if run_id else None
    inputs = {k:_external(api,work,p,v,{"saved_project":".3dp","strings":".3ds","meshes":".3dm","block_model":".blk","h_export":".txt"}[k])
              for k,v in args.items()}
    try:
        view = (native_view.replay(p,result,scene,req) if req else
                native_view.render(p,result,scene,"default",{}))
        originals = {native_geometry._digest(view.payload)}
        if req:
            originals.add(req["copy_sha256"])
        if scene == "model":
            selection = req.get("selection",{}) if req else {}
            if display_message:
                r = native_roundtrip.compare_display(p / project.GRID,selection,req,object_name,display_message)
                api.need(r["source_sha256"] == view.source_hash, "核对期间质心表已发生变化。")
                return dict(**r,run_id=run_id,scene=scene,provenance_verified=False,import_verified=False,
                            note="按所交模型名和显示读数核对，无额外约束时比较块数与邻接外表面。未独立读取窗口或逐格复核。")
            if "h_export" in inputs:
                r = native_roundtrip.compare_export(p / project.GRID,inputs["h_export"],selection,grade_decimals)
                originals = {view.source_hash}
            else:
                fn = native_subset.verify_selected if selection else native_blocks.verify
                r = fn(p / project.GRID, inputs["block_model"], **selection)
            api.need(r["source_sha256"] == view.source_hash, "核对期间质心表已发生变化。")
            same = r["sha256"] in originals
        elif "saved_project" in inputs:
            r = native_return.compare_model(view.model, view.source_hash, inputs["saved_project"])
            same = r["writer_match"] or r["project_sha256"] in originals
        else:
            r = native_geometry.compare_parts(view.model, view.source_hash, **inputs)
            raw = native_geometry._render(view.model)
            same = all(sig==native_geometry._digest(raw["geometry."+ext]) for ext,sig in r["native_sha256"].items())
    except api.Problem:
        raise
    except (OSError,ValueError,KeyError,RuntimeError):
        return dict(ok=False, scene=scene, provenance_verified=False, note="回件与源图不一致或格式不支持。请核对来源、类型、图层顺序、坐标、属性与另存范围。")
    answer = {k:r[k] for k in ("ok","count","matched","points","lines","meshes","faces","layers","max_coordinate_delta",
                                "strings","h_precision","h_rounded_blocks","source_sha256","project_sha256","sha256") if k in r}
    return dict(**answer,scene=scene,run_id=run_id,same_as_generated=same,provenance_verified=False,
                scope="按所选范围核对工作视图或原始场景，不对工程量、来源或签审下结论。",
                note=("回件和直出件相同，无法据此证明已另存。" if same else
                      "已按该格式核对回件，另需软件命令或实机记录确认操作来源。"))


def invoke(api, name, work, **args):
    if name == "native_status":
        return _status(api, work, **args)
    p = _folder(api,work,args.pop("project"))
    if name == "design_run":
        return _run(api, work, p.name, **args)
    if name == "design_resume":
        return _resume(api,work,p,**args)
    api.project_files(p)
    if name == "design_status":
        return native_flow.review(p,**args)
    if name == "native_prepare":
        return _brief(project.prepare(p,**args))
    if name == "native_check":
        try:
            return _brief(project.verify(p,**args))
        except (OSError,ValueError,RuntimeError):
            return dict(ok=False,status="not_verified",note="项目基线、原生件或独立摘要未通过复核。不会启动软件或覆盖文件。")
    if name == "native_open":
        if args["scene"] == "block_surface":
            return native_view.create(p,open_in_3dmine=True,**args)
        return project.open_model(p,**args)
    if name == "native_inspect":
        return native_view.inspect(p,**args)
    if name == "native_view":
        try:
            return native_view.create(p,**args)
        except ValueError as exc:
            raise api.Problem("请核对原生基线、场景和实际图层。剖面需与模型相交，筛选条件需命中原块。若已请求启动请核对程序版本和运行记录。") from exc
    if name == "native_compare":
        return _compare(api, work, p, **args)
    if name == "native_reopen":
        return _reopen(api, work, p, **args)
    raise api.Problem("没有此原生工具。")
