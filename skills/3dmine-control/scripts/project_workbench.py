"""我的地质报告。预检、逐轮建项目、查交接件、比较版本。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import design
from design_project import require
import from_report
import project_check
import project_inputs as source
import project_summary as summary
from report_source import _local


def build(opts, *, previous_check=None, progress=lambda text: None):
    opts = source.normalize(opts)
    root = source.check_target(opts.out)
    progress("读取原件、确认用途及版本")
    record = source.preflight(opts)
    if previous_check is not None:
        require(previous_check == record, "文件或用途自预检后发生变化，请重新预检并核对版本。")
    progress("按来源核查资料，按已有条件计算方案与图表")
    from_report.assemble(opts, defer_index=True)
    progress("复算矿量、整理复核任务和移交清单")
    source.seal_inputs(root, record)
    result = summary.render(root, record)
    frozen = project_check.freeze(root, teaching=result["teaching"])
    require(frozen["ok"], "项目已保留，移交基线未能建立。" + frozen["details"][0])
    return dict(result, index=str(root / "index.html"), root=str(root), handoff=frozen)


def preflight_result(record):
    lines = ["资料预检通过 · " + str(len(record["files"])) + " 份文件", "仅检查文件、角色和可读性，设计条件需结合依据核实。"]
    for row in record["files"]:
        count = " · 非空项 " + str(row["records"]) if row["records"] is not None else ""
        lines += ["", f"{row['label']}　{row['name']}{count}"]
        if row["topics"]:
            lines.append("正文线索　" + "、".join(row["topics"]))
    if record["warnings"]:
        lines += ["", "需留意", *record["warnings"]]
    return "\n".join(lines)


def report_result(data):
    lines = [data["handoff"]["summary"], data["name"] + " · " + data["mode"]]
    for title, (value, unit) in data["metrics"].items():
        lines.append(f"{title}　{summary.number(value)} {unit}")
    lines.extend(["", f"复核任务 {data['tasks']} 项　优先核对 {data['urgent']} 项", *data["first_tasks"],
                  "", "本轮目录　" + data["root"], "移交基线 SHA-256（请另存于包外）",
                  data["handoff"]["baseline_sha256"]])
    return "\n".join(lines)


def compare(before, after):
    """Compare only inventories and status. Never conflate independent deposits or scopes."""
    roots = [_local(p) for p in (before, after)]
    require(roots[0] != roots[1], "请选择两个不同轮次的目录。")
    info = []
    for root in roots:
        checked = project_check.check(root)
        require(checked["ok"], "先复查 " + root.name + "。" + checked["details"][0])
        config = design.load(root / source.CONFIG)
        require(config["schema"] == source.SCHEMA, "需使用保留本轮资料清单的项目。")
        data = design.load(root / "成果/project.json")
        tasks = summary.review_rows(data, design.load(root / "状态.json"))
        info.append(dict(name=data["name"], mode=data["mode"], status=checked["status"],
                         teaching=checked["teaching"], tasks=len(tasks), sources=config["files"],
                         options={key: config[key] for key in ("combined", "grade", "basic")}))
    versions = [{(s["role"], s["name"]): s["sha256"] for s in r["sources"]} for r in info]
    left, right = versions
    changes = []
    for pair in sorted(set(left) | set(right)):
        if left.get(pair) != right.get(pair):
            action = "新增" if pair not in left else "移除" if pair not in right else "换版"
            changes.append(f"{action} · {source.ROLES[pair[0]]} · {pair[1]}")
    for k, label in (("combined", "报告含设计条件"), ("grade", "品位列名"), ("basic", "仅基础成果")):
        if info[0]["options"][k] != info[1]["options"][k]:
            changes.append(f"{label}　{info[0]['options'][k]} → {info[1]['options'][k]}")
    # A changed order alone can invalidate hand-authored field mappings.
    if list(left) != list(right) and set(left) == set(right):
        changes.append("资料顺序已变，请复核字段映射的来源编号。")
    detail = [f"{tag}　{r['name']} · {r['mode']} · {project_check.LABEL[r['status']]} · 复核任务 {r['tasks']} 项"
              for tag, r in zip(("前轮", "本轮"), info)]
    if any(info[0][k] != info[1][k] for k in ("teaching", "mode", "name")):
        detail.append("两轮的项目名称、教学属性或开采方式不同，请确认是否属于同一范围。")
    detail.extend(changes or ["输入文件、用途和主要选项未变。"])
    detail.append("仅对比版本和状态，不据任务数变化判定问题已解决，也不合并不同轮次的矿量。")
    return dict(summary="两轮文件均通过复查", details=detail, changes=changes)


def cli():
    p = argparse.ArgumentParser(description="我的地质报告 · 预检、生成、移交和轮次对照")
    subs = p.add_subparsers(dest="verb", required=True)
    for key, label in (("preview", "只读预检"), ("build", "生成新一轮并登记移交基线")):
        source.command(subs.add_parser(key, help=label), need_out=key == "build")
    full = subs.add_parser("design", help="从地质报告生成一轮方案及 H 版原生工程")
    source.command(full)
    full.add_argument("--open-in-3dmine", action="store_true", help="核对通过后在 H 版打开联合场景的工作副本")
    r = subs.add_parser("resume", help="复用已复查的上轮副本，追加附件后另建一轮")
    r.add_argument("root", type=Path)
    r.add_argument("--out", type=Path, required=True)
    for key in source.MANY:
        r.add_argument("--" + key, type=Path, action="append", help="追加" + source.ROLES[key])
    c = subs.add_parser("check", help="复查移交件及可选的 H 回导文本")
    c.add_argument("root", type=Path)
    c.add_argument("--h-export", type=Path)
    c.add_argument("--grade-decimals", type=int, choices=(4,))
    c.add_argument("--expected-sha256")
    d = subs.add_parser("compare", help="列出两轮输入版本、状态和任务数变化")
    d.add_argument("before", type=Path)
    d.add_argument("after", type=Path)
    subs.add_parser("gui", help="打开本地报告窗口")
    a = p.parse_args()
    try:
        code = 0
        if a.verb == "gui":
            import project_ui
            project_ui.main()
            return 0
        if a.verb == "preview":
            result = source.preflight(a)
        elif a.verb == "design":
            import native_flow
            built = build(a)
            result = native_flow.finish(a.out.absolute(),built,a.open_in_3dmine)
            code = int(result["stage"] not in ("launch_requested","native_ready") or
                       (a.open_in_3dmine and result["stage"] != "launch_requested"))
        elif a.verb == "check":
            result = project_check.check(a.root, h_export=a.h_export, grade_decimals=a.grade_decimals,
                                         expected_sha256=a.expected_sha256)
            code = int(not result["ok"])
        elif a.verb == "compare":
            result = compare(a.before, a.after)
        else:
            if a.verb == "resume":
                opts = source.reload_inputs(a.root)
                for key in source.MANY:
                    setattr(opts, key, (getattr(opts, key) or []) + (getattr(a, key) or []))
                opts.out = a.out
            else:
                opts = a
            result = build(opts)
            code = int(result["status"] != "study")
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return code
    except Exception as exc:
        p.exit(2, "操作未完成。若已生成目录，请保留并换新目录重试。" + str(exc) + "\n")


if __name__ == "__main__":
    sys.exit(cli())
