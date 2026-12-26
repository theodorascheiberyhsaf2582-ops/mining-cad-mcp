"""Read-only handoff checks for from_report projects. Only freeze() writes.

An in-package inventory detects accidental damage, not coordinated replacement.
Keep the reported baseline SHA-256 separately when handing a project over.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import stat
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path

import design_project as project
import design_reconcile
import h_grid
from design import load, sha, verify_values
from design_project import require
from report_source import _local

BASELINE = "移交基线.json"
SCHEMA = "3dmine-handoff/1"
AUDIT = "成果/01_核查/"
PLAN = "成果/03_方案/"
GRID = "成果/04_原块/"
LABEL = {"study": "方案草案，待专业复核", "blocked": "资料不足或计算受阻，不能采用为方案",
         "partial": "部分完成，须处理缺项", "unknown": "状态未核实"}
LIMITS = "仅复查包内文件与记录。未验证外部原件真实性、3DMine 实机操作或专业签审，不能据此施工。"


def _inventory(root):
    """Walk actual entries only. Never open paths supplied by a manifest."""
    result = {}
    todo = [root]
    while todo:
        for child in sorted(todo.pop().iterdir()):
            name = child.relative_to(root).as_posix()
            before = child.lstat()
            require(not stat.S_ISLNK(before.st_mode) and
                    not getattr(before, "st_file_attributes", 0) & 0x400,
                    "不接受符号链接或重解析点 " + name)
            if stat.S_ISDIR(before.st_mode):
                todo.append(child)
                continue
            require(stat.S_ISREG(before.st_mode), "非普通文件 " + name)
            digest = sha(child)
            after = child.lstat()
            require((before.st_ino, before.st_size, before.st_mtime_ns) ==
                    (after.st_ino, after.st_size, after.st_mtime_ns), "读取时文件变化 " + name)
            result[name] = dict(bytes=before.st_size, sha256=digest)
    return result


def _compare(actual, expected, title):
    require(isinstance(expected, dict) and expected, title + " 清单为空或格式错误")
    messages = []
    for label, names in (("缺少", expected.keys() - actual.keys()),
                         ("新增", actual.keys() - expected.keys()),
                         ("改动", {k for k in actual.keys() & expected.keys()
                                 if actual[k] != expected[k] or type(expected[k]["bytes"]) is not int})):
        if names:
            messages.append(f"{label} {len(names)} 项 " + "、".join(sorted(names)[:6]))
    require(not messages, title + " 与文件不符，" + "，".join(messages))


def _package(root, files, prefix, schema, record="manifest.json"):
    data = load(root / prefix / record)
    if schema:
        require(data["schema"] == schema, prefix + "清单版本不符")
    actual = {k[len(prefix):]: v for k, v in files.items()
              if k.startswith(prefix) and k != prefix + record}
    _compare(actual, data["files"], prefix + record)
    return data


def _check_sources(root, files, config, paths, audit):
    refs = [(f, role) for role in project.ROLES for f in paths[role]]
    if "drilling" in audit:
        require("drill" in config and audit["drilling"]["sha256"] == files[config["drill"]]["sha256"],
                "核查与钻孔配置来源不符")
        refs.append((root / AUDIT / "drilling/矿岩块段.csv", "geo"))
    extracted = load(root / AUDIT / "sources/sources.json")
    sources = extracted["sources"]
    require(extracted["schema"] == "report-source/1" and
            len(sources) == audit["source_count"] == len(refs), "原文摘录来源数量或格式有变")
    expected = []
    for i, ((path, role), item) in enumerate(zip(refs, sources), 1):
        info = files[path.relative_to(root).as_posix()]
        require((path.name, info["bytes"], info["sha256"]) ==
                (item["name"], item["size"], item["sha256"]), "摘录与来源不符 " + path.name)
        expected.append(dict(id=f"S{i:02}", name=path.name, role=role, sha256=info["sha256"]))
    mapping = load(root / AUDIT / "mapping.json")
    require(mapping["schema"] == "3dmine-source-map/2" and mapping["sources"] == expected,
            "字段映射与原件次序、角色或摘要不符")
    if "drill" in config:
        trail = load(root / "提取/追溯.json")
        require(trail["schema"] == "3dmine-drill-report/1", "钻孔追溯记录版本不符")
        for key in ("source", "mapping"):
            ref = trail[key]
            require(files["资料/" + ref["file"]]["sha256"] == ref["sha256"], "四表来源不符 " + key)
        for key in ("config", "collar", "survey", "assay"):
            info = trail["generated"][key]
            require(files["提取/" + info["name"]] == {k: info[k] for k in ("bytes", "sha256")},
                    "四表提取记录不符 " + key)


def _audit(root, files, prefix, teaching):
    manifest = _package(root, files, prefix, "3dmine-package/2")
    audit = load(root / prefix / "audit.json")
    require(type(audit["errors"]) is list and audit["teaching"] is teaching and
            manifest["status"] == audit["status"] ==
            ("blocked" if audit["errors"] else "study" if prefix == PLAN else "extracted"),
            prefix + "清单、核查状态或教学标记不符")
    for name in ("index.html", "问题清单.csv", "资料清单.csv", "字段出处.csv", "evidence.json",
                 "design.json", "mapping.json", "sources/sources.json"):
        require(prefix + name in files, "缺少 " + prefix + name)
    return audit


def _reconcile(root, files, state, details):
    prefix = "矿量复算/"
    for name in ("index.html", "reconcile.json", "矿量变动.csv", "报告核对.csv", "逐年对账.csv",
                 "分组复算.csv", "逐块追溯.csv", "依据定位.csv"):
        require(prefix + name in files, "缺少 " + prefix + name)
    saved = load(root / prefix / "reconcile.json")
    require(state["balance"] == saved["status"] == ("incomplete" if saved["errors"] else "balanced")
            and type(state["pending"]) is int and state["pending"] == len(saved["review"]),
            "矿量复算状态或待复核数量不符")
    require(not saved["errors"] or state["warnings"], "复算有差异但状态未提示")
    if saved["errors"]:
        details.append("原矿量复算有差异或缺项，暂缓采用。")
        return
    # Recompute from the relocated package. Never follow the archived absolute 'case' path.
    review = design_reconcile.Review(root / PLAN)
    review.run()
    require(not review.errors, "矿量重算有差异 " + "、".join(review.errors[:3]))
    current = dict(review.data, status="balanced")
    for key in current.keys() | saved.keys():
        if key != "case":
            require(key in current and key in saved and current[key] == saved[key],
                    "矿量复算记录与本包重算不符 " + key)
    details.append(f"矿量与年度表复算一致，原记录仍有 {state['pending']} 条待复核。")


def _project(root, files, state, data, details):
    manifest = _package(root, files, "成果/", "3dmine-project-manifest/1")
    config, paths, inputs = project.project_inputs(root / "项目.json")
    require(data["schema"] == "3dmine-project-result/1" and data["files"] == inputs,
            "项目配置或来源文件与成果/project.json 的角色、顺序、大小或摘要不符")
    require({x["file"] for x in inputs if x["file"].startswith("资料/")} ==
            {x for x in files if x.startswith("资料/")}, "资料目录与项目来源清单不符")
    for key in ("index.html", "成果/index.html", "成果/总览.csv"):
        require(key in files and files[key]["bytes"], "缺少或为空 " + key)
    for row in data["steps"] + data["rows"] + data["links"]:
        if row[-1]:
            require("成果/" + row[-1] in files, "总览目标缺失 " + row[-1])
    failed = [row for row in data["steps"] if row[1] == "未完成"]
    audit = _audit(root, files, AUDIT, data["teaching"])
    _check_sources(root, files, config, paths, audit)
    spec = load(root / AUDIT / "design.json")
    require(data["name"] == (spec.get("name") or "待核实项目") and
            data["mode"] == project.MODES.get(spec.get("mode"), "待核实"),
            "项目名称或开采方式与核查记录不符")
    details.append(f"核查 {len(inputs)-1} 项来源与配置，成果清单登记 {len(manifest['files'])} 个文件。")
    for mode in ([data["mode"]] if data["mode"] in ("露天", "地下") else ["露天", "地下"]):
        form = _package(root, files, f"成果/02_补表/{mode}/", None, "记录.json")
        require(form["source_hash"] == files[AUDIT + "manifest.json"]["sha256"], "补表未绑定本次核查")
    plan = None
    if any(name.startswith(PLAN) for name in files):
        plan = _audit(root, files, PLAN, data["teaching"])
        require(not audit["errors"], "资料核查仍有阻断，不能进入方案")
        for name in ("design.json", "evidence.json", "mapping.json", "sources/sources.json"):
            require(files[AUDIT + name] == files[PLAN + name], "核查与方案依据不一致 " + name)
    has_plan = plan is not None and plan["status"] == "study"
    expected = "blocked" if not has_plan else "partial" if failed else "study"
    require(manifest["status"] == data["status"] == state["project_status"] == expected,
            "项目、步骤、成果清单与方案状态不符")
    require(state["status"] == ("partial" if state["warnings"] and has_plan else expected),
            "状态.json 与项目状态或警告不符")
    details.extend(f"{r[0]}未完成 · {r[2]}" for r in failed)
    details.extend(state["warnings"])
    if not has_plan:
        require(any(r[0] == "方案及专项" and r[1] in ("已阻断", "未完成") for r in data["steps"]),
                "方案缺失且无阻断记录")
        details.append("先查 成果/01_核查/问题清单.csv 与 成果/02_补表。")
    else:
        require(any(r[:2] == ["方案", "已计算"] for r in data["steps"]), "缺少方案计算步骤")
        folder = root / PLAN
        calc = load(folder / "parts/calc.json")
        verify_values(spec, load(folder / "geometry/geometry.json"), load(folder / "cut/cutblocks.json"),
                      calc, load(folder / "capacity/capacity.json"))
        phase = load(folder / "phases/phases.json")
        exchange = load(folder / "exchange/exchange.json")
        require(phase["plans"]["base"] == len(calc["schedule"]) and
                exchange["blocks"] == len(spec["blocks"]), "分期年数或交换原块数量与本方案不符")
        if not any(r[0] == "原块" for r in failed):
            grid = _package(root, files, GRID, None, "记录.json")
            require(grid["source_hash"] == files[PLAN + "manifest.json"]["sha256"] and
                    grid["grade"] == config.get("grade", "GRADE"), "原块记录与方案来源或品位字段不符")
            report = load(root / GRID / "输入自检/report.json")
            require(report["ok"] is True and
                    report["h"]["data_rows"] == report["ref"]["data_rows"] ==
                    grid["count"] == exchange["blocks"] and
                    report["h"]["sha256"] == files[GRID + "质心.txt"]["sha256"] and
                    report["ref"]["sha256"] == files[GRID + "对照.csv"]["sha256"],
                    "原块输入自检、对照表或导入样本与本方案不符")
        if expected == "study":
            for flag, name in (("word", "方案复核稿.docx"), ("sheets", "方案图册.pdf")):
                require(config[flag] == (PLAN + name in files), "请求格式与成果不符 " + name)
    if "balance" in state:
        require(expected == "study", "项目状态不支持矿量复算记录")
        _reconcile(root, files, state, details)
    else:
        require("pending" not in state and (expected != "study" or state["warnings"]), "缺少矿量复算状态")
    require(("设计总说明.docx" in files) == (state["status"] == "study" and config["word"]),
            "设计总说明.docx 与状态或格式请求不符")


def _centroids(root, h_export, details, grade_decimals=None):
    require(grade_decimals in (None, 4), "品位只支持精确比较或明确指定的四位小数回导。")
    source = _local(h_export)
    require(not source.is_relative_to(root) and source.is_file(), "须选择项目包外另存的 H 版回导质心文本")
    grid = root / GRID
    require((grid / "记录.json").is_file(), "本项目没有可用于比对的原块质心表")
    info = load(grid / "记录.json")
    columns = ["SLOT", "MAT", "CAT", "DENS", info["grade"]]
    ref, rows = h_grid.table(grid / "对照.csv", "utf-8-sig", False, {})
    require(ref == ["x", "y", "z", "dx", "dy", "dz", *columns, "id", "source_line"], "原块对照表头不符")
    expected = {}
    for n, row in rows:
        values = tuple(h_grid.number(row[key]) for key in ref[:-2])
        require(values[6] == n - 1, f"原块对照第 {n} 行 SLOT 异常")
        expected[values[6]] = values
    require(len(expected) == info["count"], "原块数与对照表不符")
    meta = {}
    head, rows = h_grid.table(source, "gb18030", True, meta)
    require(head == h_grid.H_FIELDS + columns, "H 表头应为坐标、尺寸及 " + "、".join(columns))
    rounded = 0
    for n, row in rows:
        values = tuple(h_grid.number(row[key]) for key in head)
        match = expected.pop(values[6], None)
        require(match is not None, f"H 第 {n} 行 SLOT 重复或不在本项目中")
        for key, actual, wanted in zip(head, values, match):
            if actual == wanted:
                continue
            if key == info["grade"]:
                with localcontext() as ctx:
                    ctx.prec = 100
                    export4 = wanted.quantize(Decimal(".0001"), rounding=ROUND_HALF_UP)
                if actual == export4 and grade_decimals == 4:
                    rounded += 1
                    continue
                if actual == export4:
                    details.append("该品位符合四位小数舍入。仅在确认 H 导出精度后才可选择四位小数模式重新比对。")
            raise ValueError(f"H 第 {n} 行 SLOT {values[6]} 的 {key} 不符，读取 {actual}，预期 {wanted}")
    require(not expected, f"H 文本缺 {len(expected)} 个原块")
    details.append(f"H 文本按 SLOT 核对 {info['count']} 个原块，坐标、尺寸、分类与密度均一致。")
    details.append(f"其中 {rounded} 块仅在品位按四位小数舍入后相符。保留原始精度做矿量计算。" if rounded
                   else "全部品位精确一致。")
    if meta["sha256"] == info["files"]["质心.txt"]["sha256"]:
        details.append("所选文件与导入样本逐字节相同，无法确认是否来自真实回导。")
    return meta["sha256"]


def _run(root, create, teaching, h_export, grade_decimals=None, expected_sha256=None):
    result = dict(ok=False, status="unknown", baseline=False, teaching=bool(teaching), details=[])
    details = result["details"]
    try:
        root = _local(root)
        for name in ("状态.json", "项目.json", "成果/project.json"):
            require(_local(root / name).is_file(), "请选 from_report 项目根目录，缺少 " + name)
        files = _inventory(root)
        prior = files.pop(BASELINE, None)
        if prior:
            result.update(baseline=True, baseline_sha256=prior["sha256"])
            if expected_sha256 is not None:
                require(prior["sha256"] == expected_sha256.strip().lower(), "移交基线与包外留存的 SHA-256 摘要不一致。")
            require(not create, "移交基线已存在，拒绝覆盖。请只读复查或在新目录重建项目。")
            saved = load(root / BASELINE)
            require(set(saved) == {"schema", "teaching", "status", "files"} and
                    saved["schema"] == SCHEMA and type(saved["teaching"]) is bool, "移交基线格式不符")
            result["teaching"] = saved["teaching"]
            _compare(files, saved["files"], BASELINE)
        state = load(root / "状态.json")
        data = load(root / "成果/project.json")
        require(state["schema"] == "3dmine-from-report/1" and state["status"] in LABEL and
                state["status"] != "unknown" and isinstance(state["warnings"], list) and
                all(isinstance(w, str) for w in state["warnings"]) and type(data["teaching"]) is bool,
                "状态或教学标记格式错误")
        result["teaching"] |= data["teaching"]
        if prior:
            require(saved["status"] == state["status"] and saved["teaching"] == result["teaching"],
                    "移交基线与本次状态或教学标记不符")
        _project(root, files, state, data, details)
        result.update(status=state["status"], files=len(files))
        if create:
            record = dict(schema=SCHEMA, status=state["status"], teaching=result["teaching"], files=files)
            raw = (json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf8")
            with (root / BASELINE).open("xb") as out:
                out.write(raw)
            result.update(baseline=True, baseline_sha256=hashlib.sha256(raw).hexdigest())
            details.append("已按当前文件新建基线，不能追溯建基线前的更改。")
        require(result["baseline"], "缺少移交基线.json，已查现有项目与成果清单，不能确认整包未被更改。")
        details.append(f"移交基线登记 {len(files)} 个文件，基线 SHA-256 为 {result['baseline_sha256']}。请在包外留存比对。")
        if h_export is not None:
            result["h_sha256"] = _centroids(root, h_export, details, grade_decimals)
            result["h_precision"] = "grade-4" if grade_decimals else "exact"
        else:
            require(grade_decimals is None, "指定品位精度需要同时给出 H 版回导文件。")
        result["ok"] = True
    except Exception as exc:
        details.insert(0, f"{type(exc).__name__} · {str(exc)[:1200]}")
    details.append(LIMITS)
    action = "已建移交基线" if create else "文件复查一致"
    if not result["ok"]:
        action = "未新建基线" if create else "复查未通过"
    label = ("教学 · " if result["teaching"] else "") + LABEL[result["status"]]
    result["summary"] = action + " · " + label
    return result


def freeze(root, *, teaching=False):
    """Explicitly create a first inventory. Never replace an existing one."""
    return _run(root, True, teaching, None)


def check(root, *, h_export=None, grade_decimals=None, expected_sha256=None):
    """Read-only. ok describes consistency only, independent of project status."""
    return _run(root, False, False, h_export, grade_decimals, expected_sha256)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="复查从报告生成的项目。默认只读，整包一致不表示方案获批。")
    parser.add_argument("root", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--freeze", action="store_true", help="按现状首次建立基线，拒绝覆盖")
    group.add_argument("--h-export", type=Path, help="包外的 H 版回导质心 TXT")
    parser.add_argument("--grade-decimals", type=int, choices=(4,), help="仅在确认 H 品位回导为四位小数时选用")
    parser.add_argument("--expected-sha256", help="另存的移交基线摘要")
    args = parser.parse_args()
    if args.freeze and (args.grade_decimals or args.expected_sha256):
        parser.error("新建基线不能同时要求回导精度或对照旧基线。")
    answer = freeze(args.root) if args.freeze else check(args.root, h_export=args.h_export,
                grade_decimals=args.grade_decimals, expected_sha256=args.expected_sha256)
    print(json.dumps(answer, ensure_ascii=False, indent=2))
    raise SystemExit(0 if answer["ok"] else 1)
