"""Explicit report roles, read-only preflight, and a relocatable list of inputs."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace

import design
import design_forms
import design_inputs as fields
import design_project as project
import drill_report
import from_report
import report_source as rs
from design_project import require

ROLES = {
    "report": "地质报告", "geo": "地质附表", "basis": "设计条件", "support": "仅作索引",
    "mapping": "设计字段映射", "tables": "钻孔四表映射", "systems": "配套工况",
    "road": "露天道路", "drifts": "地下井巷",
}
MANY = ("geo", "basis", "support")
SPECIAL = ("mapping", "tables", "systems", "road", "drifts")
READABLE = (".docx", ".xlsx", ".pdf", ".txt", ".csv", ".tsv")
CONFIG = "本轮资料.json"
SCHEMA = "3dmine-inputs/1"
NATIVE_OUT, NATIVE_RUNS = "3DMine原生", "3DMine运行"
EXCHANGE_RUNS, EXCHANGE_SEAL = "原生联动", "复测任务.json"
RESERVED = frozenset(x.casefold() for x in (NATIVE_OUT, NATIVE_RUNS, "联合建模", EXCHANGE_RUNS, "实时联用", "道路三维", "工作台导出", "工作台资料"))
SEALS = ("移交基线.json", "状态.json", "项目.json", "manifest.json", "原生成果.json", "请求.json", "联动清单.json", "会话.json", EXCHANGE_SEAL)


def arguments(rows, *, combined=False, basic=False, grade="", out=None):
    opts = dict.fromkeys(ROLES)
    for key, filename in rows:
        require(key in ROLES and str(filename).strip(), "请明确文件的用途和位置。")
        path = rs._local(filename)
        if key in MANY:
            opts[key] = [*(opts[key] or []), path]
        else:
            require(opts[key] is None, "每轮只能指定一份" + ROLES[key])
            opts[key] = path
    require(opts["report"] is not None, "请选择主地质报告。")
    require(not (opts["road"] and opts["drifts"]), "请按开采方式分轮使用道路与井巷条件。")
    require(type(basic) is type(combined) is bool and isinstance(grade, str), "项目选项无效。")
    grade = grade.strip() or "GRADE"
    design_forms.validate_field(grade)
    return SimpleNamespace(**opts, combined=combined, basic=basic, grade=grade,
                           out=rs._local(out) if out else None)


def items(opts):
    for key in ROLES:
        value = getattr(opts, key)
        if value:
            for path in (value if key in MANY else [value]):
                yield key, rs._local(path)


def normalize(opts):
    return arguments(items(opts), combined=opts.combined, basic=opts.basic,
                     grade=opts.grade or "", out=opts.out)


def check_target(dest):
    require(dest is not None, "请选择新的项目目录。")
    dest = rs._local(dest)
    require(not any(part.casefold() in RESERVED for part in dest.parts),
            "3DMine原生、3DMine运行和联合建模是保留目录，请另选轮次名。")
    require(not dest.exists(), "目录已存在，请改用新的轮次名，原件和早前成果将保留。")
    for ancestor in dest.parents:
        if not ancestor.exists():
            continue
        require(ancestor.is_dir(), "输出位置包含同名文件。")
        require(not any((ancestor / x).is_file() for x in SEALS),
                "新一轮请放在已有项目以外，避免改变已核验的文件。")
    require(not dest.is_relative_to(Path(__file__).resolve().parents[1]),
            "请把成果保存在技能安装目录以外。")
    return dest


def preflight(opts):
    """Read only explicitly named documents. No fabricated fields or default units."""
    opts = normalize(opts)
    if opts.out is not None:
        check_target(opts.out)
    entries, files, warnings = [], {}, []
    for key, path in items(opts):
        label = "含设计条件的报告" if key == "report" and opts.combined else ROLES[key]
        require(path.is_file(), f"{label}文件不存在，{path.name}")
        require(path.name.casefold() not in files, f"同名文件「{path.name}」不能重复指定。请按用途只列一次。")
        require(not path.name.startswith("~$"), "请选原件，不能使用 Office 临时锁文件。")
        ext = path.suffix.lower()
        info = path.stat()
        limit = {".pdf": rs.MAX_PDF, ".txt": rs.MAX_TEXT, ".csv": rs.MAX_TEXT,
                 ".tsv": rs.MAX_TEXT}.get(ext, rs.MAX_BYTES)
        require(0 < info.st_size <= limit, f"「{path.name}」为空或超过 {limit // rs.MIB} MiB。")
        row = dict(role=key, label=label, name=path.name, bytes=info.st_size, records=None, topics={})
        if key in SPECIAL:
            require(ext == ".json", label + "应使用已核准字段的 JSON 文件。")
            require(isinstance(design.load(path), dict), label + "须为 JSON 对象。")
            row["sha256"] = design.sha(path)
        elif key == "support":
            row["sha256"] = design.sha(path)
            if ext not in READABLE:
                warnings.append(path.name + " 只登记文件名和摘要，未读取正文。")
        else:
            require(ext in READABLE, f"「{path.name}」不能直接提取。请用可核对的 DOCX、XLSX、文字 PDF、TXT、CSV 或 TSV。旧版或图件可作为仅索引附件。")
            try:
                src = rs.read_source(path)
            except Exception as exc:
                raise ValueError(f"无法读取「{path.name}」。{exc}") from exc
            row["sha256"] = src["sha256"]
            row["records"] = sum(bool(r["text"].strip()) for r in src["records"])
            row["topics"] = {k: len(v) for k, v in rs._clues([src]).items() if v}
            if not row["records"]:
                warnings.append(f"{path.name} 未抽出非空正文。扫描件需先 OCR 并核对原页，当前只适合查缺。")
            warnings += [path.name + " · " + w for w in src["warnings"][:3]]
            del src
        files[path.name.casefold()] = row
        entries.append(row)
    if opts.tables:
        plan, digest = drill_report.read_map(opts.tables)
        ref = plan["source"]
        r = files.get(ref["file"].casefold())
        require(r and r["name"] == ref["file"] and r["role"] in ("report", "geo", "support"),
                "四表原件须按映射原名列入报告、地质附表或索引附件，" + ref["file"])
        require(ref["sha256"] == r["sha256"], "四表原件版本变化，请复核来源、表头和单位后重新映射。")
        require(digest == files[opts.tables.name.casefold()]["sha256"], "检查期间四表映射发生变化。")
    if not opts.basis and not opts.combined:
        warnings.insert(0, "未列单独设计条件。先按勘查资料核查，缺少的设计输入会列入补表。")
    if opts.combined:
        warnings.insert(0, "已选择报告含设计条件。请核对任务依据、采用版本、适用范围与附件。")
    if opts.basic:
        warnings.append("只做基础成果，本轮不请求 Word 和 PDF 图册。")
    return dict(schema=SCHEMA, combined=opts.combined, basic=opts.basic, grade=opts.grade,
                files=entries, warnings=warnings)


def seal_inputs(root, record):
    """Match the copies used by the engine to the exact files read in preflight."""
    for row in record["files"]:
        path = project.local_file(root / "资料", row["name"])
        require(design.sha(path) == row["sha256"], "预检与本轮副本不一致，停止移交。请核查 " + row["name"])
    fields.json_write(root / CONFIG, record)


def reload_inputs(root):
    """Return verified, in-folder copies, never the original workstation paths."""
    import project_check
    root = rs._local(root)
    check = project_check.check(root)
    require(check["ok"], "旧项目复查未通过，不能直接载入。" + check["details"][0])
    require((root / CONFIG).is_file(), "该项目未保存本轮资料清单，请手动指定报告和附件。")
    rec = design.load(root / CONFIG)
    require(rec["schema"] == SCHEMA, "资料清单版本无效。")
    rows = []
    for row in rec["files"]:
        name = row["name"]
        require(isinstance(name, str) and Path(name).name == name and "\\" not in name and "/" not in name,
                "资料路径应为文件名。")
        path = project.local_file(root / "资料", name)
        require(design.sha(path) == row["sha256"], "载入的资料版本已变化，" + name)
        rows.append((row["role"], path))
    return arguments(rows, combined=rec["combined"], basic=rec["basic"], grade=rec["grade"])


def command(parser: argparse.ArgumentParser, *, need_out=True):
    return from_report.add_arguments(parser, need_out=need_out)
