"""Extract four approved exploration tables from one DOCX or XLSX for drill_model."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import tempfile
import unicodedata
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path, PureWindowsPath

import drill_model as dm
import report_source as rs
from drill_model import count, keys, label, num, require, sha

VERSION = "3dmine-drill-report/1"
ROLES = dict(collar="hole e n z end", survey="hole md azimuth dip",
             assay="hole start end grade", geology="hole start end domain")
OUT = dict(collar="定位表", survey="测斜表", assay="化验表")
HEAD = dict(hole="孔号", e="东坐标", n="北坐标", z="孔口高程", end="至",
            md="测深", azimuth="方位角", dip="倾角", start="从", grade="品位", domain="地质域")
ALIAS = dict(hole="孔号 钻孔号 工程编号 钻孔编号", sample="样号 样品号 样品编号",
             domain="地质域 域号 地质域号 地质域编码 解释域 编码",
             e="东坐标 东坐标Y Y东坐标 东距 E Easting", n="北坐标 北坐标X X北坐标 北距 N Northing",
             z="高程 孔口标高 孔口高程 Z 标高", depth="终孔深度 终孔孔深 终孔测深 孔深",
             md="测斜深度 测深 孔深 MD 测点孔深", azimuth="方位角 网格方位角 方位",
             dip="倾角 孔斜倾角 下倾角", start="自 从 起点 自深 起始孔深 起始深度 起深 段首",
             end="至 终点 至深 终止孔深 终止深度 止深 段尾")


def read_map(path):
    def decimal_value(v):
        return num(Decimal(v), "配置数值")
    data = rs._load(path, 4 * rs.MIB)
    plan = json.loads(data.decode("utf-8-sig"), object_pairs_hook=dm.unique_keys,
                      parse_float=decimal_value, parse_constant=decimal_value)
    keys(plan, "schema source review tables model grade_storage blank_grades", "钻孔映射")
    require(plan["schema"] == VERSION, "映射版本应为 " + VERSION)
    r = keys(plan["review"], "confirmed basis", "review")
    require(r["confirmed"] is True, "需核实原件、版本、范围、列序、空值、单位与建模条件后确认")
    label(r["basis"], "复核依据")
    s = keys(plan["source"], "file sha256", "source")
    name = label(s["file"], "原件名")
    require(name == PureWindowsPath(name).name and ":" not in name
            and Path(name).suffix.lower() in (".docx", ".xlsx"), "只接受映射同目录的 DOCX 或 XLSX")
    model = keys(plan["model"], "schema units evidence domains trajectory grid composite_m search", "model")
    require(model["schema"] == dm.VERSION and model["units"] == dm.UNITS, "测深、轴序、角度、品位或密度单位不符")
    dm.read_evidence(model["evidence"])
    dm.domains(model["domains"])
    keys(plan["tables"], " ".join(ROLES), "四表")
    blanks = plan["blank_grades"]
    require(isinstance(blanks, list) and all(isinstance(i, str) for i in blanks)
            and len(blanks) == len(set(blanks)), "blank_grades 需为无重复的空品位原件位置清单")
    require(plan["grade_storage"] in ("points", "excel_percent"), "声明品位为百分点 points 或 excel_percent")
    return plan, sha(data)


def checked_source(path, expected):
    src = rs.read_source(path)
    require(src["sha256"] == expected, "原件 SHA-256 已变化，请复核版本和映射")
    # report_source exposes displayed text and XML values. Apply stricter structural
    # checks here for hidden columns, merged anchors and non-text DOCX runs.
    data = rs._load(path, rs.MAX_BYTES)
    require(sha(data) == expected, "原件读取期间变化")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if src["kind"] == "docx":
            root = rs._xml(z, "word/document.xml")
            w = rs._namespace(root, "w", "document")
            bad = set(("vanish webHidden specVanish fldSimple fldChar instrText sym drawing object pict "
                       "ins del moveFrom moveTo cellIns cellDel cellMerge delText AlternateContent "
                       "sdt numPr softHyphen footnoteReference endnoteReference").split())
            for i, table in enumerate(root.find(w+"body").findall(w+"tbl"), 1):
                if any(t.tag.split("}")[-1] in bad or t.tag.endswith("Change") for t in table.iter()):
                    src.setdefault("unsafe", []).append(f"T{i:03d}")
        else:
            # Resolve the actual worksheet path via its relationship, never sheet order.
            wb = rs._xml(z, "xl/workbook.xml")
            s = rs._namespace(wb, "s", "workbook")
            rels = {r.get("Id"): r.get("Target") for r in rs._xml(z, "xl/_rels/workbook.xml.rels")}
            for info, sheet in zip(src["sheets"], wb.findall(s+"sheets/"+s+"sheet"), strict=True):
                if "merged" not in info:
                    continue
                target = rels[next(sheet.get("{"+ns+"}id") for ns in rs.RELS if sheet.get("{"+ns+"}id"))]
                ws = rs._xml(z, target[1:] if target.startswith("/") else "xl/"+target)
                info["hidden"] = any(c.get("hidden") in ("1", "true") or c.get("width") in ("0", "0.0")
                                     for c in ws.iter(s+"col"))
                info["hidden"] |= any(c.get("zeroHeight") in ("1", "true") for c in ws.iter(s+"sheetFormatPr"))
    return src


def header_ok(role, key, text, component):
    h = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()
    k = "depth" if (role, key) == ("collar", "end") else key
    if k == "grade":
        names = [component, component+"品位", "品位"+component, component+"含量"]
        unit = "%"
    else:
        names = ALIAS[k].split()
        unit = "" if k in ("hole", "domain", "sample") else "°" if k in ("azimuth", "dip") else "m"
    suffix = [""] if not unit else [f"({unit})", "/"+unit]
    if unit == "m":
        suffix.extend(["(米)", "/米"])
    if unit == "°":
        suffix.extend(["(度)", "/度"])
    return any(h == unicodedata.normalize("NFKC", n).casefold()+u for n in names for u in suffix)


def address(table, row, col):
    if table.startswith("T"):
        return f"{table}R{row:03d}C{col:03d}"
    letters = ""
    while col:
        col, n = divmod(col-1, 26)
        letters = chr(65+n)+letters
    return f"{table}!{letters}{row}"


def cell_value(cell, where, key, storage):
    require(cell is not None, where+" 缺单元格")
    require(not any(cell.get(f) for f in ("row_hidden", "formula_range", "merged", "revisions", "hMerge",
                                          "vMerge", "nested_tables"))
            and "formula" not in cell and cell.get("grid_span", 1) == 1
            and cell.get("grid_start", cell["col"]) == cell["col"], where+" 需可见、未合并、无修订或公式的原值")
    raw = cell["text"]
    typ = cell.get("cell_type", "inlineStr")
    require(typ in ("inlineStr", "s", "n") and raw.strip() == raw, where+" 有空格、错误值或类型不符")
    if key in ("hole", "domain", "sample", "header"):
        require(typ != "n", where+" 编号与表头须为原始文本，不能从数字格式推断前导零")
        return label(raw, where)
    if key == "grade" and raw == "":
        return ""
    number = num(raw, where, cell=True)
    value = Decimal(raw)
    if key == "grade" and storage == "excel_percent":
        require(typ == "n" and cell["numeric_format"] == "percent", where+" 需 Excel 百分比格式的数值")
        value *= 100
        raw = format(value, "f")
        num(raw, where, cell=True)
    else:
        require(cell.get("numeric_format", "plain") == "plain", where+" 数值样式不符，核对百分比、日期或自定义格式")
    if key in ("md", "start", "end"):
        require(0 <= number <= 100000 and value % Decimal("0.000001") == 0, where+" 测深须为 0～100000 m，最多六位小数")
    if key == "grade":
        require(0 <= value <= 100, where+" 品位超出 0～100%")
    return raw.lstrip("+")


def extract(plan, src):
    data, header_log, used, blanks = {}, {}, set(), set()
    sheets = {s["id"]: s for s in src.get("sheets", [])}
    for role, required in ROLES.items():
        spec = keys(plan["tables"][role], "table header rows columns", role)
        table = label(spec["table"], role)
        is_xlsx = src["kind"] == "xlsx"
        if is_xlsx:
            info = sheets.get(table)
            require(info and info["state"] == "visible" and not info.get("hidden", True)
                    and not info["merged"], table+" 须为可见普通工作表，无隐藏列及合并")
        else:
            require(re.fullmatch(r"T[0-9]{3,6}", table) and table not in src.get("unsafe", []),
                    table+" 请核实正文表号、修订、域、隐藏文字或对象")
        require(table not in used, "每种资料需单独一表")
        used.add(table)
        head = count(spec["header"], role+" 表头", 1, 1048576)
        n = count(spec["rows"], role+" 条数", 1, dm.LIMIT)
        fields = spec["columns"]
        optional = " ".join(k for k in ("domain", "sample") if role == "assay" and isinstance(fields, dict) and k in fields)
        keys(fields, required+" "+optional, role+" 列")
        rows = defaultdict(dict)
        for r in src["records"]:
            if not r["loc"].startswith(table+("!" if is_xlsx else "R")):
                continue
            if r["loc"] != address(table, r["row"], r["col"]):
                raise ValueError(r["loc"]+" 不接受嵌套表")
            if r["row"] >= head:
                rows[r["row"]][r["col"]] = r
        require(set(rows) == set(range(head, head+n+1)), table+" 表头起至表末应连续且与核对条数相符，检查缺行、漏行或尾注")
        header_log[role] = {}
        indices = {}
        for k, pair in fields.items():
            require(isinstance(pair, list) and len(pair) == 2, role+" 每列需 [列号, 原表头]")
            c = count(pair[0], role+" 列号", 1, 16384)
            loc = address(table, head, c)
            title = cell_value(rows[head].get(c), loc, "header", "")
            require(title == pair[1] and header_ok(role, k, title, plan["model"]["evidence"]["component"]),
                    loc+" 表头、轴序、组分或单位不符 "+k)
            require(c not in indices, loc+" 重复使用列")
            indices[c] = k
            header_log[role][k] = dict(loc=loc, text=title)
        data[role] = []
        for i, row in sorted(rows.items()):
            require(not (row.keys()-indices.keys()), f"{table} 行 {i} 有未映射列，请核对原表")
            if i == head:
                continue
            vals, cells = {}, {}
            for c, k in indices.items():
                loc = address(table, i, c)
                cell = row.get(c)
                if cell is None and is_xlsx and k == "grade" and set(row) == indices.keys()-{c}:
                    cell = dict(text="", col=c, absent=True)
                v = cell_value(cell, loc, k, plan["grade_storage"])
                if k == "grade" and not v:
                    blanks.add(loc)
                vals[k] = v
                cells[k] = dict(loc=loc, raw=cell["text"], **{x: cell[x] for x in
                                ("absent", "cell_type", "numeric_format", "number_format_id") if x in cell})
            data[role].append(dict(values=vals, cells=cells, row=i, location=cells["hole"]["loc"]))
    require(blanks == set(plan["blank_grades"]), "空品位坐标与确认清单不符，请复核 "+str(sorted(blanks)[:20]))
    return data, header_log



def join(data):
    """Sweep non-overlapping intervals in exact decimal MD, keeping one row per sample."""
    holes = {}
    for row in data["collar"]:
        v = row["values"]
        h = v["hole"]
        require(h not in holes, row["location"]+" 重复孔号 "+h)
        holes[h] = Decimal(v["end"])
    samples = set()
    grouped = {}
    for role in ("geology", "assay"):
        by_hole = grouped[role] = defaultdict(list)
        for row in data[role]:
            v = row["values"]
            loc = row["location"]
            h = v["hole"]
            if "sample" in v:
                code = v["sample"].casefold()
                require(code not in samples, loc+" 样号重复")
                samples.add(code)
            a, b = Decimal(v["start"]), Decimal(v["end"])
            require(h in holes and 0 <= a < b <= holes[h], loc+" 无对应孔口、区间倒置或越过终孔")
            by_hole[h].append((a, b, row))
        require(by_hole.keys() == holes.keys(), role+" 与定位表孔号集合不一致，检查漏孔")
        for seq in by_hole.values():
            seq.sort(key=lambda x: x[0])
            last = Decimal(0)
            for a, b, row in seq:
                require(a >= last, row["location"]+" 重复或重叠段")
                last = b
    for h, rows in grouped["assay"].items():
        segments = grouped["geology"][h]
        i = 0
        for a, b, row in rows:
            while i < len(segments) and segments[i][1] <= a:
                i += 1
            here, j, domain = a, i, row["values"].get("domain")
            refs = row["geology"] = []
            while here < b:
                require(j < len(segments) and segments[j][0] <= here, row["location"]+" 样段未被解释完整覆盖")
                _, stop, geo = segments[j]
                name = geo["values"]["domain"]
                require(domain in (None, name), row["location"]+" 跨域或与地质解释不一致，请回查原始取样")
                domain = name
                refs.append(geo["location"])
                here, j = stop, j+1
            row["values"]["domain"] = domain


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                    encoding="utf-8", newline="\n")


def render(path, out):
    plan, digest = read_map(path)
    source = plan["source"]
    original = path.parent/source["file"]
    src = checked_source(original, source["sha256"])
    require(src["kind"] == "xlsx" or plan["grade_storage"] == "points", "Word 仅按品位百分数值读取")
    data, headers = extract(plan, src)
    join(data)
    config = plan["model"]
    files = config["files"] = {}
    for role, title in OUT.items():
        cols = {k: HEAD[k] for k in dm.FIELDS[role].split()}
        if role == "collar":
            cols["end"] = "终孔深度"
        filename = title+".csv"
        where = plan["tables"][role]["table"]
        if role == "assay":
            where += " 与 "+plan["tables"]["geology"]["table"]
        files[role] = dict(file=filename, columns=cols, source=source["file"]+" "+where+" 详见追溯.json")
        with (out/filename).open("x", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols.values())
            for line, r in enumerate(data[role], 2):
                w.writerow([r["values"][k] for k in cols])
                r["csv_line"] = line
    target = out/"建模.json"
    dump(target, config)
    report, prepared = dm.check(target)
    require(prepared is not None, "钻孔模型检查失败\n"+"\n".join(report["errors"][:15]))
    tracks, _, _, _, bodies, _ = prepared
    for r in data["geology"]:
        v = r["values"]
        name = v["domain"]
        require(name in bodies and tracks[v["hole"]].in_body(float(v["start"]), float(v["end"]), bodies[name]),
                r["location"]+" 解释段超出给定地质域或域号未定义")
    summary = dict(rows={k: len(v) for k, v in data.items()}, blank_grades=plan["blank_grades"],
                   composites=report["composites"], gap_records=report["gap_records"], notices=report["notices"])
    trace = dict(schema=VERSION, source=source, mapping=dict(file=path.name, sha256=digest),
                 review=plan["review"], grade_storage=plan["grade_storage"], warnings=src["warnings"],
                 sheets=src.get("sheets", []), headers=headers, records=data, summary=summary,
                 generated=report["sources"])
    dump(out/"追溯.json", trace)
    require(sha(rs._load(rs._local(original), rs.MAX_BYTES)) == source["sha256"]
            and sha(rs._load(rs._local(path), 4*rs.MIB)) == digest, "处理期间来源变化")
    return summary


def run(mapping, output, verify=False):
    path, out = rs._local(mapping), rs._local(output)
    require(path.suffix.lower() == ".json", "映射需为 JSON")
    if verify:
        require(out.is_dir(), "核验目录不存在")
    else:
        require(not out.exists(), "请另用全新目录")
        out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix="drill-report-") as temp:
        stage = Path(temp)/"new"
        stage.mkdir()
        summary = render(path, stage)
        if verify:
            require({p.name for p in stage.iterdir()} == {p.name for p in out.iterdir()}, "核验目录有缺项或额外文件")
            for p in stage.iterdir():
                expect = p.read_bytes()
                require(rs._load(rs._local(out/p.name), len(expect)+1) == expect, "重建不一致 "+p.name)
        else:
            require(not out.exists() and not out.is_symlink(), "输出目录已占用")
            stage.rename(out)
    return summary


def main():
    p = argparse.ArgumentParser(description="按已核对的 DOCX/XLSX 四表映射生成钻孔三表、建模配置和原件追溯")
    p.add_argument("action", choices=["build", "verify"])
    p.add_argument("mapping", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    try:
        summary = run(a.mapping, a.out, a.action == "verify")
        print(json.dumps(dict(action=a.action, **summary), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, TypeError, ArithmeticError, OSError, KeyError, IndexError, RecursionError,
            csv.Error, zipfile.BadZipFile, rs.ET.ParseError, RuntimeError) as exc:
        print("处理失败 "+str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
