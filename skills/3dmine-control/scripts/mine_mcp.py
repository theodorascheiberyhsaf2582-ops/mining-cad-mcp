"""3DMine local MCP over UTF-8 JSON-lines. Use the bundled runtime with -I -B -X utf8."""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

# The portable runtime's ._pth already names the package's scripts directory.
HERE = Path(__file__).resolve().parent
if (HERE / "practice.py").is_file():
    sys.path.insert(0, str(HERE))
import practice
import find_menu
import project_check as review
import project_inputs as inputs
import project_workbench as projects
import report_source as source
import native_tools
from types import SimpleNamespace

if __name__ == "__main__":
    sys.modules.setdefault("mine_mcp",sys.modules[__name__])

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_LINE = 1024 * 1024
NOTICE = "仅在本机比对数据，未操作或验证 3DMine 实机，不能据此认定已完成原生操作或专业签审。"


class Problem(ValueError):
    """Only these fixed messages can cross the transport boundary."""


def need(ok, text):
    if not ok:
        raise Problem(text)


def string(description, limit=240, **attrs):
    return dict(type="string", minLength=1, maxLength=limit, description=description, **attrs)


def flag(description):
    return dict(type="boolean", default=False, description=description)


def tool(title, description, fields, required=(), *, writes=False, **conditions):
    schema = dict(type="object", properties=fields, additionalProperties=False, **conditions)
    if required:
        schema["required"] = list(required)
    return dict(description=description, inputSchema=schema,
                annotations=dict(title=title, readOnlyHint=not writes, destructiveHint=False,
                                 idempotentHint=not writes, openWorldHint=False))


CODE = string("题号，如 V01、P12 或 D01。", 3, pattern=r"^(?:V(?:0[1-9]|[1-7][0-9]|80)|P(?:0[1-9]|[1-3][0-9]|4[0-7])|D01)$")
ROUND = string("practice_start 返回的轮次号，须与题号对应。", 29,
               pattern=r"^[0-9]{8}-[0-9]{6}-[0-9]{6}-[0-9a-f]{6}$")
LIMIT = dict(type="integer", minimum=1, maximum=50, default=10, description="最多返回条数。")
NAME = string("项目工作区内的单层目录名。", 80, pattern=r'^[^./\\:<>"|?*\x00-\x1f][^/\\:<>"|?*\x00-\x1f]*$')
DOC = "工作区相对路径，限 DOCX、XLSX、文字 PDF、TXT、CSV 或 TSV。"
REPORT = dict(report=string("主地质报告。" + DOC),
              combined=flag("仅已核实主报告含设计条件时启用。"),
              basic=flag("只做基础成果，不请求 Word 和 PDF 图册。"),
              grade=string("H 版品位列名，不能与坐标、SLOT、MAT、CAT、DENS 重名。", 8,
                           pattern="^[A-Z][A-Z0-9_]{0,7}$", default="GRADE"))
for role in inputs.MANY:
    REPORT[role] = dict(type="array", description=inputs.ROLES[role] + "，按来源顺序列出。",
                        items=string(DOC), minItems=1, maxItems=12, uniqueItems=True)
for role in inputs.SPECIAL:
    REPORT[role] = string(inputs.ROLES[role] + "，须为已核对的工作区相对路径 JSON。")
REPORT_RULES = {"not": {"required": ["road", "drifts"]}}
TOOLS = {
    "mine_menu": tool("查 H 版菜单", "只读本机 H 版标准界面中文菜单配置，不启动软件。安装目录由服务端固定。",
                      dict(query=string("路径关键字，可用空格分隔，或完整别名、快捷键。", 96),
                           limit=LIMIT, include_hidden=flag("包含配置中隐藏的项。")), ["query"]),
    "practice_search": tool("查找练习", "按题号、关键词或系列查题。只返回题名、分类、页码及是否支持文件核对。",
                            dict(query=string("如 P12、四表、生产计划。省略以浏览题库。", 96),
                                 series=string("V 为视频课，P 为实操，D 为综合题。", 1, enum=["V", "P", "D"]),
                                 file_only=flag("仅看可交文件的题。"), limit=LIMIT,
                                 offset=dict(type="integer", minimum=0, maximum=128, default=0,
                                             description="跳过的条数，首条为 0。"))),
    "practice_start": tool("开始或继续练习", "默认继续本题最新轮次，首次开始或重做时新建材料副本、提交和记录目录，保留旧轮次。",
                           dict(code=CODE, redo=flag("明确要求再做一轮时启用。")), ["code"], writes=True),
    "practice_submit": tool("核对并记录作业", "按顺序交读数或交本轮文件，可同时交。追加本地记录，部分表格题首次交读数还会生成复核底表。返回相符情况，不给参考答案。",
                            dict(code=CODE, round_id=ROUND,
                                 answers=dict(type="array", minItems=1, maxItems=4,
                                              items={"anyOf": [dict(type="number"), string("数值，可保留小数位。", 48)]},
                                              description="按题目顺序列出全部读数，不带单位，百分数按百分点。"),
                                 submission=string("相对本轮「提交」的文件名，限题目指定的 DXF、TXT、CSV，V06 另收 H 版特定样式 3DS。四表传子目录，直接放在「提交」时传 . 。")),
                            ["code", "round_id"], writes=True, anyOf=[dict(required=["answers"]), dict(required=["submission"])]),
    "practice_progress": tool("查看进度", "只读各题最新轮次，复核本轮提交件。旧记录指向本轮提交目录外时标为待复核。",
                              dict(code=CODE, needs_review=flag("只看待订正或待复核的题。"))),
    "practice_d01": tool("生成青岚教学方案", "在已开始的 D01 轮次内，校验内置材料后新建教学方案目录。不会替你操作 H 版或返回参考读数。",
                         dict(round_id=ROUND), ["round_id"], writes=True),
    "report_preflight": tool("预检地质报告", "只读点名的本地资料，列出可读性、正文线索计数和注意事项。道路、井巷选其一，不回传正文。",
                             REPORT, ["report"], **REPORT_RULES),
    "project_build": tool("新建报告项目", "复制点名资料到工作区的新项目，按现有条件生成核查、补表或方案草案并建立移交基线。目录必须不存在。道路、井巷选其一。",
                          dict(project=NAME, **REPORT), ["project", "report"], writes=True, **REPORT_RULES),
    "project_check": tool("复查项目与 H 版回导", "只读点名的移交项目包，复查文件和记录。可另交项目包外的 H 版质心 TXT，默认精确比较。文件一致性与设计状态分开返回。",
                          dict(project=NAME, h_export=string("项目包外、工作区内的 H 版质心 TXT 相对路径。"),
                               grade_decimals=dict(type="integer", enum=[4], description="仅当已确认品位按四位小数导出时填 4。须同时交 h_export。"),
                               expected_sha256=string("在包外独立留存的移交基线 SHA-256。", 64, pattern="^[0-9a-fA-F]{64}$")),
                          ["project"], **{"if": {"required": ["grade_decimals"]}, "then": {"required": ["h_export"]}}),
}


NATIVE = native_tools.schemas(SimpleNamespace(string=string, flag=flag, tool=tool, NAME=NAME,
                                             REPORT=REPORT, REPORT_RULES=REPORT_RULES))
TOOLS.update(NATIVE)


def validate(key, v, spec):
    """Validate the small subset of JSON Schema used in tool arguments."""
    fail = f"参数 {key} 不符合工具说明，请检查格式、取值和长度。"
    if "anyOf" in spec:
        for option in spec["anyOf"]:
            try:
                validate(key, v, option)
                return
            except Problem:
                pass
        raise Problem(fail)
    kind = spec["type"]
    if kind == "string":
        need(type(v) is str and v.strip() and len(v) <= spec["maxLength"] and
             not re.search(r"[\x00-\x1f\ud800-\udfff]", v), fail)
        if "pattern" in spec:
            need(re.fullmatch(spec["pattern"], v), fail)
    elif kind == "integer":
        need(type(v) is int and spec.get("minimum", v) <= v <= spec.get("maximum", v), fail)
    elif kind == "boolean":
        need(type(v) is bool, fail)
    elif kind == "number":
        need(type(v) in (int, float) and abs(v) <= 1e60 and math.isfinite(v), fail)
    elif kind == "object":
        fields=spec["properties"]
        need(type(v) is dict and set(spec.get("required",()))<=v.keys()<=fields.keys(),fail)
        for label,value in v.items():validate(label,value,fields[label])
    elif kind == "array":
        need(type(v) is list and spec["minItems"] <= len(v) <= spec["maxItems"], fail)
        for item in v:
            validate(key, item, spec["items"])
        if spec.get("uniqueItems"):
            need(len(set(v)) == len(v), fail)
    else:
        raise Problem(fail)
    if "enum" in spec:
        need(v in spec["enum"], fail)


def arguments(name, args, catalog=None):
    schema = (TOOLS if catalog is None else catalog)[name]["inputSchema"]
    fields = schema["properties"]
    need(not args.keys() - fields.keys(), "含有未声明的参数，无法执行。")
    for key in schema.get("required", []):
        need(key in args, "缺少参数 " + key)
    for key, value in args.items():
        validate(key, value, fields[key])
    need("grade_decimals" not in args or "h_export" in args, "请同时提供 H 回导文件 h_export。")
    need("drifts" not in args or "road" not in args, "道路和井巷请分轮提交。")
    if name == "native_view":
        need(("section_axis" in args) == ("coordinate" in args), "剖切轴和坐标须成对提供。")
        if args["scene"] in ("model","block_surface"):
            need(not args.keys() & native_tools.native_view.GEO_KEYS and
                 (args["scene"] != "model" or args.get("direction","default") == "default"),
                 "请选择 MAT、CAT、品位或质心高程范围。model 保持 default，可在 block_surface 中调整视角。")
        else:
            need(not args.keys() & native_tools.native_view.GRID_KEYS, "筛选原块属性请使用 model，几何场景仅支持选层、视角和剖切。")
    if name == "practice_submit":
        need("answers" in args or "submission" in args, "请交读数、文件或两者。")
    return args


# Validate paths lexically before probing the filesystem. No environment,
# shell or ~ expansion, UNC, devices, ADS, short-name aliases or reparse points.
PRIVATE = re.compile(r"credential|auth(?:entication)?[._-]|(?:^|[._-])auth$|password|passwd|secret|cookie|token|"
                     r"(?:api|private|access)[ _.-]?key|^keys?\.|id_(?:rsa|dsa|ecdsa|ed25519)|密钥|凭据|密码|口令|令牌", re.I)


def local(path):
    try:
        p = source._local(path)
        if p.exists():
            need(p.resolve(strict=True) == p, "拒绝路径别名或重定向。")
        return p
    except (ValueError, OSError, RuntimeError) as exc:
        raise Problem("请选择本机普通路径，禁用链接、设备名和重解析点。") from exc


def fixed(path):
    p = Path(path)
    need(p.is_absolute() and not str(p).startswith(("\\\\", "//")) and ".." not in p.parts,
         "根目录必须是本机绝对路径。")
    if os.name == "nt":
        import ctypes
        need(re.fullmatch("[a-zA-Z]:", p.drive) and ctypes.windll.kernel32.GetDriveTypeW(p.anchor) in (2, 3, 6),
             "不接受网络映射盘或不可用的磁盘。")
    return local(p)


def root(path):
    p = fixed(path)
    need(p.parent != p and (not p.exists() or p.is_dir()) and not p.is_relative_to(practice.BASE),
         "请使用技能安装目录外的本机专用子目录。")
    return p


def relative(name, *, single=False):
    parts = re.split(r"[/\\]", name)
    need(len(parts) <= (1 if single else 12), "请按说明填写工作区内的相对路径。")
    for part in parts:
        need(part and not part.startswith((".", " ", "~")) and not part.endswith((" ", ".")) and
             not getattr(os.path, "isreserved", lambda _: False)(part) and
             not re.search(r'[<>:"|?*\x00-\x1f]|~[0-9]', part) and not PRIVATE.search(part),
             "路径越界、文件名无效或可能涉及凭据，请只指定本轮资料。")
    return Path(*parts)


def regular(path, limit=128 * source.MIB):
    p = local(path)
    try:
        info = p.lstat()
    except OSError as exc:
        raise Problem("指定文件不可用，请核对所在目录及文件名。") from exc
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
         not (getattr(info, "st_file_attributes", 0) & 0x406) and 0 < info.st_size <= limit,
         "只接受大小合规的非空普通文件，不接受硬链接、隐藏或系统文件。")
    return p


def document(base, name, extensions):
    p = base / relative(name)
    need(p.suffix.lower() in extensions, "文件扩展名与所选用途不符。")
    return regular(p)


def submitted(code, folder, name):
    base = folder / "提交"
    need(code in practice.RULES, "本题仅核对读数。")
    if code in practice.tables.DRILL:
        p = local(base if name == "." else base / relative(name))
        for file in practice.tables.DRILL_NAMES:
            regular(p / file, practice.MAX)
        return p
    _, allowed = practice.return_types(code)
    return regular(document(base, name, allowed), practice.MAX)


def previous_submission(folder, proof):
    """Old CLI records may point anywhere. Rebase without probing archived paths."""
    src = Path(proof["source"])
    code = folder.parent.name
    need(src.is_absolute() and not str(src).startswith(("\\\\", "//")) and ".." not in src.parts,
         "原提交路径无效。")
    anchor = next((p for p in src.parents if p.name == folder.name and p.parent.name == code), None)
    need(anchor and src.is_relative_to(anchor / "提交") and
         ("round_at_check" not in proof or Path(proof["round_at_check"]) == anchor),
         "仅复核本轮提交目录内的文件。")
    return submitted(code, folder, src.relative_to(anchor / "提交").as_posix())


@contextlib.contextmanager
def guarded_records():
    # Scope the stricter path checks to this synchronous stdio request.
    loader, evidence, directory = practice.load, practice.evidence_path, practice.safe_dir

    def read(path, limit=2_000_000):
        return loader(regular(path, limit), limit)

    practice.load, practice.evidence_path, practice.safe_dir = read, previous_submission, local
    try:
        yield
    finally:
        practice.load, practice.evidence_path, practice.safe_dir = loader, evidence, directory


def menu(query, limit=10, include_hidden=False):
    terms = query.casefold().split()
    try:
        path = regular(fixed(find_menu.DEFAULT), 8 * source.MIB)
        for name in ("alias_default.xml", "accelerator_default.xml"):
            item = local(path.with_name(name))
            if item.exists():
                regular(item, 8 * source.MIB)
        warnings, found = [], []
        for row in find_menu.read_menu(path, warnings):
            if not include_hidden and not row["visible"]:
                continue
            keys = (row["alias"].casefold(), row["shortcut"].casefold())
            if all(word in row["path"].casefold() or word in keys for word in terms):
                found.append(dict(path=row["path"][:250], alias=row["alias"][:60],
                                  shortcut=row["shortcut"][:60], visible=row["visible"]))
    except (OSError, KeyError, ValueError, RecursionError) as exc:
        raise Problem("未找到可安全读取的 H 版中文标准菜单。请核对本机安装与服务端 THREEDMINE_HOME。练习和报告工具无需启动 H 版。") from exc
    return dict(total=len(found), items=found[:limit], missing_binding_files=len(warnings),
                note="只查安装目录菜单配置，当前界面、许可和命令可用性需实机核实。")


def search(query="", series="", file_only=False, limit=10, offset=0):
    cards = list(practice.search(query, series, file_only))
    return dict(total=len(cards), offset=offset, items=[
        dict(code=c["code"], title=c["title"], group=c["group"], pages=c["pages"],
             accepts_file=bool(c["file_rule"])) for c in cards[offset:offset + limit]])


def start(home, code, redo=False):
    old = practice.attempts(code, home) if not redo else []
    folder = local(practice.begin(code, home, redo=redo))
    card = practice.card(code)
    for name in card["files"]:
        # Users may have moved their working files after starting a lesson.
        local(folder / "材料" / name)
    return dict(code=code, round_id=folder.name, created=folder not in old, folder=str(folder),
                submission_folder=str(local(folder / "提交")), materials=card["files"],
                title=card["title"], task=card["task"], pages=card["pages"], menus=card["menus"],
                questions=[dict(label=k, unit=u) for k, u in card["questions"]],
                file_rule=card["file_rule"], scope=card["scope"], note=NOTICE)


def submit(home, code, round_id, answers=None, submission=None):
    folder = local(home / code / round_id)
    need(folder.is_dir(), "找不到该轮次，请先开始练习并使用返回的 round_id。")
    regular(folder / "题目.json", 2_000_000)
    need(local(folder / "记录").is_dir(), "练习记录目录缺失。")
    local(folder / "复核底表.csv")
    if answers is not None:
        n = len(practice.card(code)["questions"])
        need(len(answers) == n, f"本题须按顺序提交 {n} 项读数。")
        try:
            practice.grade(code, answers)
        except (ValueError, ArithmeticError) as exc:
            raise Problem("读数无效，请检查数值格式、单位和小数位。") from exc
    file = submitted(code, folder, submission) if submission else None
    record = practice.submit(code, home, answers, file, round_id)
    nums, proof = record["numbers"], record["evidence"]
    result = dict(code=code, round_id=round_id, status=record["status"], note=NOTICE)
    if nums:
        result.update(correct=nums["correct"], total=nums["total"],
                      check_items=[r["n"] for r in nums["items"] if not r["ok"]])
    if proof:
        result["file_ok"] = proof["ok"] if type(proof.get("ok")) is bool else None
        result["same_as_input"] = proof.get("same_as_input") is True
        if proof.get("review_reason"):
            result["file_note"] = "无法复核原提交，请在本轮提交目录另存成果后重交。"
        elif result["same_as_input"]:
            result["file_note"] = "与起步材料内容相同，无法确认完成了独立操作。"
        elif not result["file_ok"]:
            result["file_note"] = "文件未通过。请核对题目要求、另存格式和本轮本地记录。"
    return result


def progress(home, code=None, needs_review=False):
    rows = []
    for c in ([code] if code else practice.index()["cards"]):
        row = practice.status_one(c, home)
        state = row["status"]
        if (not code and state == "未开始") or (needs_review and state not in practice.NEEDS_REVIEW):
            continue
        rows.append(dict(code=c, status=state, rounds=row["rounds"], round_id=row.get("id"),
                         correct=row.get("correct"), total=row.get("total"), file_ok=row.get("file")))
    return dict(total=len(rows), items=rows, note=NOTICE)


def d01(home, round_id):
    folder = local(home / "D01" / round_id)
    for name in practice.design.SOURCES:
        regular(folder / "材料" / "青岚" / name, practice.MAX)
    result = practice.design.generate(practice, home, round_id)
    return dict(code="D01", round_id=round_id, teaching=True, index=result["index"],
                h_input=result["input"], summary=result["summary"],
                baseline_sha256=result["baseline_sha256"], note=NOTICE)


def report_args(work, report, project=None, combined=False, basic=False, grade="GRADE", **attachments):
    rows = [("report", document(work, report, inputs.READABLE))]
    for key, values in attachments.items():
        for name in (values if key in inputs.MANY else [values]):
            rows.append((key, document(work, name, (".json",) if key in inputs.SPECIAL else inputs.READABLE)))
    need(len(set(p.name.casefold() for _, p in rows)) == len(rows), "请避免重复列入同名文件。")
    need(sum(p.stat().st_size for _, p in rows) <= 256 * source.MIB, "点名资料合计超过 256 MiB，请分轮处理。")
    dest = local(work / relative(project, single=True)) if project else None
    if dest:
        need(dest.name.casefold() not in inputs.RESERVED, "3DMine原生、3DMine运行和联合建模是保留目录，请另选项目名。")
        need(not dest.exists(), "项目目录已存在，请换用新目录名，保留原件。")
    return inputs.arguments(rows, combined=combined, basic=basic, grade=grade, out=dest)


def preflight(work, **args):
    opts = report_args(work, **args)
    record = inputs.preflight(opts)
    notes = ["预检只确认文件及可读性，需另核设计依据、单位和适用范围。"]
    if not (opts.combined or opts.basis):
        notes.append("未列设计条件，缺少的输入将在生成时列入补表。")
    if any(row["records"] == 0 for row in record["files"]):
        notes.append("存在无正文的文件，扫描件请先做文字识别并核对原页。")
    if any(p.suffix.lower() == ".pdf" for _, p in inputs.items(opts)):
        notes.append("文字 PDF 的表格、分栏和页码需对照原件。")
    return dict(files=[{key: row[key] for key in ("role", "label", "name", "bytes", "records", "topics")}
                       for row in record["files"]], warning_count=len(record["warnings"]), notes=notes)


def build(work, **args):
    opts = report_args(work, **args)
    result = projects.build(opts)
    handoff = result["handoff"]
    return dict(project=opts.out.name, index=result["index"], status=result["status"],
                teaching=result["teaching"], summary=handoff["summary"], tasks=result["tasks"],
                review_list="复核任务.csv", mode=result["mode"], metrics=result["metrics"],
                urgent=result["urgent"], baseline_sha256=handoff["baseline_sha256"],
                note="请将基线摘要单独保存到包外。"+review.LIMITS)


def project_files(folder):
    """Bound the engine's inventory to the declared package, never discover projects."""
    baseline = regular(folder / review.BASELINE, 8 * source.MIB)
    manifest = review.load(baseline)
    files = manifest.get("files")
    need(manifest.get("schema") == review.SCHEMA and type(files) is dict and
         len(files) <= 16000 and {"项目.json", "状态.json", "成果/project.json", "index.html"} <= files.keys(),
         "需要有完整移交基线的报告项目。")
    top = {"资料", "提取", "成果", "矿量复算", "设计总说明.docx", "状态.json", "项目.json",
           "index.html", "本轮资料.json", "复核任务.csv"}
    extensions = {*inputs.READABLE, ".md", ".json", ".html", ".dxf", ".svg"}
    allowed, folders = {baseline}, {folder}
    for name in files:
        rel = relative(name)
        need(rel.parts[0] in top and rel.suffix.lower() in extensions, "移交包含不受支持的路径或文件。")
        allowed.add(folder / rel)
        folders.update(folder / parent for parent in rel.parents)
    total = 0
    for directory in sorted(folders, key=lambda p: len(p.parts)):
        for child in local(directory).iterdir():
            if child in folders:
                need(local(child).is_dir(), "项目子目录无效。")
                continue
            need(child in allowed, "发现未登记文件或目录，复查已停止。")
            info = local(child).lstat()
            need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
                 not getattr(info, "st_file_attributes", 0) & 0x406, "项目含链接或不受支持的文件。")
            total += info.st_size
            need(total <= 2 * 1024**3, "项目超出本地服务复查上限。")


def check(work, project, h_export=None, grade_decimals=None, expected_sha256=None):
    folder = local(work / relative(project, single=True))
    path = document(work, h_export, (".txt",)) if h_export else None
    need(not path or not path.is_relative_to(folder), "H 回导文本必须单独保存在项目包外。")
    project_files(folder)
    result = review.check(folder, h_export=path, grade_decimals=grade_decimals, expected_sha256=expected_sha256)
    out = dict(project=project, ok=result["ok"], status=result["status"], teaching=result["teaching"],
               summary=result["summary"], note=review.LIMITS)
    if result.get("baseline_sha256"):
        out["baseline_sha256"] = result["baseline_sha256"]
    if result["ok"]:
        out["files"] = result["files"]
    elif expected_sha256 and out.get("baseline_sha256") != expected_sha256.lower():
        out["reason"] = "项目移交基线与另存摘要不一致。"
    else:
        out["reason"] = "项目或回导资料不一致，请核对包内清单、版本及本地复查结果。"
    if path:
        out["h_precision"] = "grade-4" if grade_decimals == 4 else "exact"
        out["h_verified"] = "h_sha256" in result
        notes = result["details"]
        if any("符合四位小数舍入" in s for s in notes):
            out["reason"] = "存在品位四位小数舍入差异。仅确认 H 导出精度后才可选择四位模式。"
        if out["h_verified"]:
            out["same_as_input"] = any("逐字节相同" in s for s in notes)
            if out["same_as_input"]:
                out["h_note"] = "与导入样本逐字节相同，无法确认来自真实回导。"
            rounded = next((re.match(r"其中 (\d+) 块仅在品位按四位小数舍入后相符", s)
                            for s in notes if s.startswith("其中 ") and "品位按四位" in s), None)
            out["h_rounded_blocks"] = int(rounded[1]) if rounded else 0
    return out


def dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def error(uid, code, message):
    return dict(jsonrpc="2.0", id=uid, error=dict(code=code, message=message))


class Server:
    def __init__(self, workspace, practice_root, service="mine3d"):
        self.work, self.home = root(workspace), practice.rootpath(root(practice_root))
        need(not self.work.is_relative_to(self.home) and not self.home.is_relative_to(self.work),
             "项目和练习请使用互不包含的两个专用目录。")
        self.version, self.ready = None, False
        self.handlers = dict(mine_menu=(menu, ()), practice_search=(search, ()),
                             practice_start=(start, (self.home,)), practice_submit=(submit, (self.home,)),
                             practice_progress=(progress, (self.home,)), practice_d01=(d01, (self.home,)),
                             report_preflight=(preflight, (self.work,)), project_build=(build, (self.work,)),
                             project_check=(check, (self.work,)))
        api = SimpleNamespace(Problem=Problem, need=need, local=local, regular=regular, relative=relative,
                              document=document, report_args=report_args, projects=projects, review=review,
                              project_files=project_files)
        for name in NATIVE:
            self.handlers[name] = (native_tools.invoke, (api, name, self.work))
        import link_mcp
        self.catalog = dict(TOOLS) if service in ("mine3d","mining-cad") else {}
        if not self.catalog:self.handlers.clear()
        self.service = service
        module = sys.modules.get(__name__) or SimpleNamespace(**globals())
        groups=("mine3d","ventsim","hintcad") if service=="mining-cad" else (service,)
        self.linked=set()
        guides=[]
        for group in groups:
            guide,linked=link_mcp.configure(self,module,group)
            need(self.linked.isdisjoint(linked),"MCP 目录存在工具重名。")
            self.linked.update(linked)
            guides.append(guide)
        import sync_mcp
        self.linked.update(sync_mcp.configure(self,module,groups))
        self.instructions=" ".join(guides)
        if self.ui_uri:self.instructions+=" 可用 open_mining_desk 在对话中打开矿山模型工作台。同步限保存后的工作副本，先查差异。"
        need(self.catalog.keys()==self.handlers.keys(),"本地 MCP 的工具清单与处理程序不符。")

    def call(self, name, args):
        problem = None
        try:
            fn, roots = self.handlers[name]
            with guarded_records():
                data = fn(*roots, **arguments(name, args, self.catalog))
            if name=="mining_desk_request":
                return dict(content=[dict(type="text",text="工作台已更新。")],_meta={"desk":data},isError=False)
            result = dict(content=[dict(type="text", text=dump(data))], isError=False)
            if self.version != "2025-03-26":
                result["structuredContent"] = data
            return result
        except Problem as exc:
            problem = str(exc)
        except (Exception, SystemExit):
            # Parser messages can contain source records, options or absolute paths.
            if name in self.linked:
                problem = "未完成联动。请核对源文件格式、适用条件、工作区和批次名。已有成果保持不变。"
            elif name.startswith("practice_"):
                problem = "练习处理未完成。请核对轮次、原材料和提交记录，必要时另起一轮。"
            elif name == "project_check":
                problem = "复查未完成。请检查项目目录、移交基线和回导文件。"
            elif name == "project_build":
                problem = "项目未完整生成。请保留已生成的内容，核实资料和映射后换新目录重试。"
            elif name in NATIVE:
                problem = ("本轮未确认完成。请先检查资料、项目与原生清单。已存在的目录不会覆盖。"
                           "如已请求启动 H 版，请核对软件窗口和运行记录后再决定是否重试。")
            else:
                problem = "未能读取指定资料，请核对文件格式、版本、用途和映射。"
        return dict(content=[dict(type="text", text=problem)], isError=True)

    def request(self, message):
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return error(None, -32600, "JSON-RPC 请求格式无效。")
        method = message.get("method")
        if method is None and ("result" in message or "error" in message):
            return None  # A response is never answered.
        if not isinstance(method, str) or not method:
            return error(None, -32600, "缺少有效的 method。")
        params = message.get("params", {})
        if "id" not in message:
            if method == "notifications/initialized" and self.version and isinstance(params, dict):
                self.ready = True
            return None
        uid = message["id"]
        if type(uid) not in (int, str):
            return error(None, -32600, "请求 id 须为整数或字符串。")
        if not isinstance(params, dict):
            return error(uid, -32602, "params 应为对象。")
        if method == "ping":
            result = {}
        elif method == "initialize":
            if self.version:
                return error(uid, -32600, "会话已初始化。")
            asked, client = params.get("protocolVersion"), params.get("clientInfo")
            if not (isinstance(asked, str) and asked and isinstance(params.get("capabilities"), dict)
                    and isinstance(client, dict) and all(isinstance(client.get(k), str) for k in ("name", "version"))):
                return error(uid, -32602, "请提供 protocolVersion、clientInfo 和 capabilities。")
            self.version = asked if asked in VERSIONS else VERSIONS[0]
            caps=dict(tools=dict(listChanged=False))
            if self.ui_uri:caps["resources"]=dict(listChanged=False,subscribe=False)
            result = dict(protocolVersion=self.version, capabilities=caps,
                          serverInfo=dict(name="3dmine" if self.service=="mine3d" else self.service, version="2.9.11"),
                          instructions=f"项目工作区 {self.work}。只使用相对路径和明确指定的资料。"+self.instructions)
        elif not self.ready:
            return error(uid, -32002, "请先完成 initialize 和 notifications/initialized。")
        elif self.ui_uri and method in ("resources/list","resources/templates/list","resources/read"):
            if params.get("cursor") is not None:return error(uid,-32602,"无此分页游标。")
            import sync_mcp
            result=sync_mcp.resources(self,method,params)
            if result is None:return error(uid,-32002,"指定工作台资源不可用。")
        elif method == "tools/list":
            if params.get("cursor") is not None:
                return error(uid, -32602, "无此分页游标。")
            result = dict(tools=[dict(name=k, **v) for k, v in self.catalog.items()])
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments", {})
            if not isinstance(name, str) or name not in self.catalog or not isinstance(args, dict):
                return error(uid, -32602, "请使用已列出的工具名，arguments 须为对象。")
            result = self.call(name, args)
        else:
            return error(uid, -32601, "不支持此方法。")
        return dict(jsonrpc="2.0", id=uid, result=result)

    def dispatch(self, message):
        if not isinstance(message, list):
            return self.request(message)
        if self.ready and self.version == "2025-03-26" and message:
            return [r for m in message if (r := self.request(m)) is not None] or None
        return error(None, -32600, "请逐行发送单个请求。")


def unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError()
    return data


def invalid_constant(_):
    raise ValueError()


def run(server, reader, writer):
    while raw := reader.readline(MAX_LINE + 1):
        if len(raw) > MAX_LINE:
            while raw and not raw.endswith(b"\n"):
                raw = reader.readline(MAX_LINE + 1)
            response = error(None, -32600, "单条请求上限为 1 MiB。")
        else:
            try:
                obj = json.loads(raw.decode("utf-8"), parse_constant=invalid_constant, object_pairs_hook=unique)
            except (ValueError, RecursionError):
                response = error(None, -32700, "无法解析 UTF-8 JSON。")
            else:
                try:
                    response = server.dispatch(obj)
                except Exception:
                    response = error(None, -32603, "服务未能处理请求。")
        if response is not None:
            writer.write(dump(response).encode("utf-8", errors="backslashreplace") + b"\n")
            writer.flush()


def main(service="mine3d"):
    parser = argparse.ArgumentParser(description=f"{service} 2.9 本地 MCP 服务，仅通过标准输入输出通信。")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "Documents" / "3DMine项目",
                        help="项目专用本机绝对路径，默认为 Documents/3DMine项目")
    parser.add_argument("--practice-root", type=Path, default=practice.DEF_HOME,
                        help="独立练习目录，默认为 Documents/3DMine练习")
    opts = parser.parse_args()
    try:
        server = Server(opts.workspace, opts.practice_root, service)
    except (ValueError, OSError) as exc:
        parser.error(str(exc) if isinstance(exc, Problem) else "请检查本机项目和练习目录。")
    try:
        # Preserve the original protocol stream even if a legacy module prints.
        writer = sys.stdout.buffer
        with contextlib.redirect_stdout(None):
            run(server, sys.stdin.buffer, writer)
    except (BrokenPipeError, KeyboardInterrupt):
        return
    finally:
        if server.desk is not None:server.desk.close()


if __name__ == "__main__":
    main()
