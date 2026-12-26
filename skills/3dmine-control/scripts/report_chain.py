"""Pin report inputs before building a study, a linked batch and an optional work copy."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory

import mine_link as L
from mine_link import need
import native_flow
import project_inputs as inputs
import project_workbench as projects
import sync_store as store

PREVIEW = "design_chain_preview"
BUILD = "design_chain_build"
PIN = r"^[a-fA-F0-9]{64}$"


def publish(work, title, writer):
    top = L.api().local(L.folder(work) / "工作台资料")
    top.mkdir(exist_ok=True, parents=True)
    dest = L.api().local(top / (title + "-" + secrets.token_hex(4)))
    with TemporaryDirectory(prefix=".input-", dir=top) as tmp:
        stage = Path(tmp) / "ready"
        stage.mkdir()
        manifest = writer(stage)
        for name in manifest:
            L.api().regular(stage / L.api().relative(name, single=True))
        L.need(not dest.exists() and stage.resolve().parent.parent == L.api().local(top),
               "资料目录已变化或重名，请重试。")
        stage.rename(dest)
    return [(dest / name).relative_to(work).as_posix() for name in manifest]


def schemas(api):
    prior = api.string("被复用报告在工作区外另存的基线 SHA-256。", 64, pattern=PIN)
    fields = dict(api.REPORT, project=api.NAME, previous=api.NAME,
                  existing=api.flag("复用 project 已有的报告和原生件，仅另建联用批次。"),
                  expected_sha256=prior, batch=api.NAME, session=api.NAME,
                  vent_settings=api.string("只用于联用批次的风路摩擦系数和断面依据 JSON，工作区相对路径。"))
    signature = api.string("对相同参数调用 design_chain_preview 得到的 input_sha256。", 64, pattern=PIN)
    return {
        PREVIEW: api.tool("预检报告到联合建模", "只读核对新报告、previous 补件续建或 existing 复用三种来源之一。"
                          "指定 batch 才联用，指定 session 还需风路条件。返回来源清单和 input_sha256，不回传正文。",
                          fields, ["project"], **api.REPORT_RULES),
        BUILD: api.tool("从报告建立联用方案", "按预检时的相同参数和 input_sha256 建新轮次，按资料条件生成 H 版、"
                        "可选联用批次及三端工作副本。缺项保留核查，检查 reached 与 complete。不会启动桌面或操作 F5。",
                        dict(fields, input_sha256=signature), ["project", "input_sha256"],
                        writes=True, **api.REPORT_RULES)
    }


def _digest(record):
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("utf8")).hexdigest()


def _load_previous(work, prior, expected, extra):
    path, result = L._source(work, prior, expected)
    saved = inputs.reload_inputs(path)
    need(extra and not (extra.keys() - set(inputs.MANY + inputs.SPECIAL)),
         "续建只接受新增附表、设计条件、索引或专题。原报告、选项和旧附件不替换。")
    merged = dict(combined=saved.combined, basic=saved.basic, grade=saved.grade)
    for key, file in inputs.items(saved):
        rel = file.relative_to(work).as_posix()
        if key in inputs.MANY:
            merged.setdefault(key, []).append(rel)
        else:
            merged[key] = rel
    for key, value in extra.items():
        if key in inputs.MANY:
            merged.setdefault(key, []).extend(value)
        else:
            need(key not in merged, "已含该专题，替换条件请新建项目。")
            merged[key] = value
    return merged, result["baseline_sha256"]


def _prepare(work, args, build=False):
    import mine_mcp as api
    work = L.folder(work)
    name = BUILD if build else PREVIEW
    args = api.arguments(name, dict(args), schemas(api))
    pin = args.pop("input_sha256", None)
    project = args.pop("project")
    dest = api.local(work / L.single(project))
    previous = args.pop("previous", None)
    reuse = args.pop("existing", False)
    expected = args.pop("expected_sha256", None)
    batch = args.pop("batch", None)
    session = args.pop("session", None)
    setting = args.pop("vent_settings", None)
    need(not expected or (previous or reuse), "只有复用上轮项目时才指定旧基线。")
    need(not reuse or (not previous and not args and batch),
         "使用既有项目时请指定新联用批次，无需再填报告或附件。")
    need(not session or (batch and setting), "创建联用会话需同时指定批次名和风路条件。")
    need(not setting or batch, "风路条件仅用于联用批次。")
    if batch:
        need(not os.path.lexists(store.directory(work, L.FOLDER, batch)), "已有同名联用批次，请另取名称。")
    if session:
        need(not os.path.lexists(store.directory(work, store.ROOT, session)), "已有同名联用会话，请另取名称。")

    options = plan = record = None
    prior = native_pin = None
    if reuse:
        plan = L.mod("mining_suite").plan(work, project)
        prior, native_pin = plan["baseline_sha256"], plan.get("native_sha256")
        need(not expected or L.match(prior, expected), "项目基线与指定版本不匹配。")
        need(plan["ready"], "该项目还没有通过复查的原生方案，请先核对进度或补件。")
        need(not setting or "ventsim" in plan["targets"], "所选项目不含井巷专题，风路条件暂不能使用。")
        need(not session or plan["shared"], "全段联用会话需要 1 至 250 段可联用井巷。")
    else:
        if previous:
            args, prior = _load_previous(work, previous, expected, args)
        api.arguments("report_preflight", args)
        need(not setting or "drifts" in args, "风路条件必须配合地下井巷断面附件使用。")
        options = api.report_args(work, project=project, **args)
        record = inputs.preflight(options)
        if previous:
            check = L._source(work, previous, prior)[0]
            old = L.data(check / inputs.CONFIG)
            need(all(row in record["files"] for row in old["files"]),
                 "前轮资料自核查后发生变化，请重新核对。")
    files = [] if reuse else list(record["files"])
    vent_pin = None
    if setting:
        path = api.document(work, setting, (".json",))
        need(all(row["name"].casefold() != path.name.casefold() for row in files),
             "风路条件与其他附件不能重复使用同名文件。")
        vent_pin = L.sha(path)
        raw = L.data(path, 512 * 1024)
        need(isinstance(raw, dict) and isinstance(raw.get("source"), str) and raw["source"].strip()
             and any(raw.get(k) for k in ("k_kg_m3", "k_by_route", "k_by_id"))
             and L.sha(path) == vent_pin, "风路条件缺少系数或出处，或在预检期间已变化。")
        files.append(dict(role="vent_settings", label="风路条件", name=path.name, bytes=path.stat().st_size,
                          sha256=vent_pin, records=None, topics={}))
    # Bind the effective inputs, not the transient response text. Cross-workspace replays are rejected.
    paths = [(k, f.relative_to(work).as_posix()) for k, f in inputs.items(options)] if options else []
    ident = dict(schema="mine-report-chain/1", work=str(work), project=project, previous=previous,
                 existing=reuse, baseline=prior, native=native_pin, batch=batch, session=session,
                 vent=setting, vent_sha256=vent_pin, paths=paths, record=record)
    digest = _digest(ident)
    need(not build or L.match(digest, pin), "资料、选项、路径或目标名自预检后已变化，请重新预检。")
    notes = []
    if record:
        if not options.combined and not options.basis:
            notes.append("未指定设计条件。先清点勘查资料，缺项以补表为准。")
        if any(f["records"] == 0 for f in files):
            notes.append("有文件没有提取到文字，请核对原页及文字识别结果。")
        if any(f["name"].lower().endswith(".pdf") for f in files):
            notes.append("PDF 表格与分栏需对照原页。")
        if options.combined:
            notes.append("已按报告内附设计条件处理，请确认依据版本和适用范围。")
        if batch and not options.drifts:
            notes.append("未列井巷断面，不能由中心线自行推定实体及初始风路。")
    if not setting and (plan and plan["shared"] or options and options.drifts) and batch:
        notes.append("未给风路条件，仍可交付几何和风路清单，不建立风量结果。")
    notes.append("只按已有资料生成复核稿，预检通过不代表设计依据或工况已满足。")
    preview = dict(ok=True, project=project, previous=previous, existing=reuse,
                   prior_sha256=prior, batch=batch, session=session, vent_sha256=vent_pin,
                   files=files, plan=plan, notes=notes, input_sha256=digest,
                   warning_count=len(record["warnings"]) if record else 0,
                   requested="session" if session else "batch" if batch else "project",
                   production_approval=False, native_solver_verified=False)
    return preview, dest, options, record


def preview(work, **args):
    return _prepare(work, args)[0]


def _short_review(status):
    brief = {k:status.get(k) for k in ("stage", "mode", "status", "teaching", "balance", "input_counts",
                                     "tasks", "urgent", "metrics", "step_status", "task_counts",
                                     "baseline_sha256", "index", "issues", "next_offset")}
    if status.get("native"):
        brief["native"] = {k:status["native"].get(k) for k in
                           ("index", "scene_count", "block_count", "native_sha256")}
    return brief


def _short_link(result):
    brief = {k:result[k] for k in ("batch", "status", "index", "shared_index", "sha256", "files",
                                   "scope", "pinned", "scene") if k in result}
    brief["results"] = {}
    for key, row in result["results"].items():
        brief["results"][key] = {k:row[k] for k in ("status", "verified", "requested", "verified_count",
            "initial_verified", "assembly_verified", "cycles", "total_length_m", "max_position_error_m",
            "metrics") if k in row}
        if key == "ventsim":
            for kind in ("review", "missing", "warnings"):
                brief["results"][key][kind] = [str(x)[:200] for x in row.get(kind, [])[:6]]
    return brief

def _run(work, args, *, progress=lambda text: None):
    progress("复查预检摘要和目录")
    plan, dest, options, record = _prepare(work, args, build=True)
    out = dict(ok=True, project=plan["project"], previous=plan["previous"], existing=plan["existing"],
               prior_sha256=plan["prior_sha256"], input_sha256=plan["input_sha256"],
               requested=plan["requested"], reached="none", complete=False, production_approval=False,
               native_solver_verified=False, requires_review=True, notes=[])
    if options:
        built = projects.build(options, previous_check=record, progress=progress)
        L.api().project_files(dest)
        progress("复算矿量并准备 3DMine 原生件")
        result = native_flow.finish(dest, built)
        need(result.get("package_checked"), "报告轮次已保留，项目清单未通过复查。")
        baseline = result["baseline_sha256"]
    else:
        baseline = plan["prior_sha256"]
    progress("核对报告基线、原生场景和待办")
    status = native_flow.review(dest, baseline, (plan.get("plan") or {}).get("native_sha256"))
    need(status.get("ok"), "项目或原生包未通过复查，请核对基线，保留本轮目录。")
    out.update(reached="project", report=_short_review(status))
    if status["stage"] != "native_ready":
        out["notes"].append("已保留本轮查缺成果，先补齐依据或核对原生件。未启动联用。")
        return out
    if status.get("urgent"):
        out["notes"].append("本轮仍有优先复核项。文件检查通过不解除工况异常或专业复核要求。")
    if not plan["batch"]:
        out["complete"] = True
        return out
    suite = L.mod("mining_suite")
    try:
        progress("按当前场景选择联用软件")
        route = suite.plan(work, dest.name)
        out["plan"] = route
        need(route["ready"] and route["baseline_sha256"] == baseline and
             route["native_sha256"] == status["native"]["native_sha256"],
             "原生件或移交版本发生变化，未生成联用批次。")
        if plan["vent_sha256"] and "ventsim" not in route["targets"]:
            out["notes"].append("本轮未能生成井巷专题，风路依据没有套用，请核对断面及其设计摘要。")
            return out
        if plan["session"] and not route["shared"]:
            out["notes"].append("井巷专题不符合全段联用条件，请复核后再建会话。")
            return out
        progress("逐段核对井巷、总装和初始风路" if route["shared"] else "核对 CAD 和 GIS 文件")
        link = suite.build(work, dest.name, plan["batch"], baseline, route["native_sha256"],
                           vent_settings=args.get("vent_settings"), vent_sha256=plan["vent_sha256"])
        out.update(reached="batch", linked=_short_link(link))
        if link["status"] != "complete":
            out["notes"].append("部分联用条件或软件组件待核对，请查看本批次的分项结果。")
        if not plan["session"]:
            out["complete"] = link["status"] == "complete"
            return out
        if not link["results"].get("ventsim", {}).get("initial_verified"):
            out["notes"].append("初始 VSM 未通过核对，保留联用批次。补齐风路条件或本机组件后再建立会话。")
            return out
        progress("以本批次为源建立工作副本")
        data = store.create(work, plan["session"], batch=plan["batch"], expected_sha256=link["sha256"])
        need(data["source_sha256"] == link["sha256"] and data["state"] == "clean",
             "联用会话需要复查，请先检查当前目录。")
        out["session"] = {k:data[k] for k in ("session", "revision", "no", "source", "source_sha256",
                                            "metrics", "components", "working", "state", "flow_source")}
        out.update(reached="session", complete=link["status"] == "complete" and all(data["components"].values()))
        out["notes"].append("当前仅有初始风路，未执行 Ventsim 原生解算。")
    except (Exception, SystemExit) as exc:
        out["ok"] = False
        out["notes"].append(str(exc)[:250] if isinstance(exc, L.LinkError) else
                            "联用步骤未完成，已生成的项目保留。请核实组件、风路条件与目标目录后再接续。")
    return out


def shelf(work):
    return L.api().local(L.folder(work) / "工作台导出" / "报告联用")


def build(work, args, *, progress=lambda text: None):
    """Keep navigation records outside the immutable packages. They confer no trust."""
    from datetime import datetime
    import secrets
    result = _run(work, args, progress=progress)
    try:
        root = shelf(work)
        root.mkdir(exist_ok=True, parents=True)
        now = datetime.now()
        target = root / (now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(5) + ".json")
        index = {k:result[k] for k in ("project", "previous", "prior_sha256", "input_sha256",
                                       "requested", "reached", "complete")}
        report = result["report"]
        index.update(schema="mine-study-index/1", created=now.isoformat(timespec="seconds"),
                     baseline_sha256=report["baseline_sha256"], stage=report["stage"],
                     teaching=report["teaching"], native_sha256=report.get("native", {}).get("native_sha256"))
        if "linked" in result:
            index.update(batch=result["linked"]["batch"], batch_sha256=result["linked"]["sha256"])
        if "session" in result:
            index.update(session=result["session"]["session"], revision=result["session"]["revision"])
        L.save(target, index)
        result["record"] = target.name
    except (OSError, ValueError):
        result["notes"].append("未能保存最近项目记录，请按项目名复查本轮成果。")
    return result
