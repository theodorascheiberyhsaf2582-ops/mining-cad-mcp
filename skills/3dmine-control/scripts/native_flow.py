"""One route for the local CLI and MCP, from a checked report to native H files."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
from design import load
import native_project as project
import project_check
import project_summary as summary
from project_inputs import CONFIG


def evidence(p):
    """Use the project's recorded steps. The existence of a PDF never closes open issues."""
    data = load(p / "成果/project.json")
    state = load(p / "状态.json")
    rows = summary.review_rows(data, state)
    fields = load(p / CONFIG) if (p / CONFIG).is_file() else None
    roles = Counter(x["role"] for x in fields["files"]) if fields else {}
    return dict(mode=data["mode"], tasks=len(rows), urgent=sum(summary.ORDER[row[0]] < 4 for row in rows),
                step_status=[dict(step=str(r[0])[:64],status=str(r[1])[:24]) for r in data["steps"][:64]],
                metrics={row[1]:row[2:4] for row in data["rows"] if row[0]=="计量" and row[1] in summary.METRICS},
                input_counts=dict(roles), combined=fields["combined"] if fields else None,
                task_counts=dict(Counter(r[0] for r in rows)), balance=state.get("balance"),
                requires_review=True, design_approval=False)


def review(p, expected_sha256=None, native_sha256=None, offset=0, limit=12):
    """Recover after interrupted calls without building, launching or inferring a result."""
    check = project_check.check(p,expected_sha256=expected_sha256)
    if not check["ok"]:
        return dict(project=p.name,ok=False,stage="report_check_failed",
                    note="移交文件、矿量衔接或指定的基线与报告项目不一致，请保留原件。")
    out = evidence(p)
    issues = summary.review_rows(load(p/"成果/project.json"), load(p/"状态.json"))
    tasks = []
    for row in issues[offset:offset+limit]:
        tasks.append({k:(str(v)[:320] if v is not None else "") for k,v in zip(summary.COLUMNS,row)})
    out.update(project=p.name,ok=True,status=check["status"],teaching=check["teaching"],
               index=str(p/"index.html"),baseline_sha256=check["baseline_sha256"],
               issues=tasks,next_offset=offset+len(tasks) if offset+len(tasks) < len(issues) else None,
               stage="needs_inputs", native=None,note=project.LIMITS)
    if check["status"] != "study":
        if native_sha256:
            out["ok"] = False
        return out
    out["stage"] = "native_pending"
    try:
        if not project._target(p).exists() and not native_sha256:
            return out
        pack = project.verify(p,check["baseline_sha256"],native_sha256)
        out.update(stage="native_ready",native=_brief(pack))
    except (OSError,ValueError,KeyError,RuntimeError):
        out.update(ok=False,stage="native_check_failed",note="报告文件通过，原生项目或指定摘要未通过复查。")
    return out


def _brief(result):
    r = dict(result)
    if len(r.get("scenes", [])) > 64:
        r["scenes"] = r["scenes"][:64]
        r["more_scenes"] = "完整分期见本轮原生目录的 index.html。"
    return r


def finish(p, built, open_in_3dmine=False):
    """Preserve a partial project if native preparation or startup is unavailable."""
    p = Path(p)
    h = built["handoff"]
    out = dict(project=p.name, index=built["index"], status=built["status"], teaching=built["teaching"],
               mode=built["mode"], metrics=built["metrics"], tasks=built["tasks"], urgent=built["urgent"],
               first_tasks=built["first_tasks"][:6], review_list="复核任务.csv", baseline_sha256=h["baseline_sha256"],
               package_checked=False, open_requested=open_in_3dmine, note=project.LIMITS)
    links = ("index.html","设计总说明.docx","成果/03_方案/方案图册.pdf","成果/03_方案/index.html",
             "成果/01_核查/index.html","成果/02_补表","矿量复算","复核任务.csv","移交基线.json")
    out["outputs"] = [f for f in links if (p/f).exists()]
    out["requires_review"] = True
    report = project_check.check(p, expected_sha256=h["baseline_sha256"])
    out["package_checked"] = bool(report["ok"])
    if not report["ok"]:
        out["stage"] = "report_check_failed"
        return out
    out.update(evidence(p))
    if built["status"] != "study":
        out.update(stage="needs_inputs", native=None, note="请根据缺项清单核对条件。尚未生成原生方案或启动程序。")
        return out
    try:
        pack = project.prepare(p, h["baseline_sha256"])
    except (OSError, ValueError, RuntimeError, KeyError):
        out.update(stage="native_pending", note="报告项目已保留。原生格式或场景未通过复查，请用 native_prepare 复核该项目。")
        return out
    out.update(native=_brief(pack), stage="native_ready" if pack["ok"] else "needs_inputs")
    if open_in_3dmine and pack["ok"]:
        try:
            result = project.open_model(p,"overview",h["baseline_sha256"],pack["native_sha256"])
            out.update(session=result, stage="launch_requested" if result.get("ok") else "launch_unverified")
        except (OSError,ValueError,RuntimeError):
            out["stage"] = "native_ready"
            out["open_note"] = "已保留原生工程。未确认 H 版启动，请先检查 native_status、本机授权和运行副本，避免重复启动。"
    return out
