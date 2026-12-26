"""Bind reviewed columns of a design audit to design.py's existing evidence format."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import tempfile
import unicodedata

import design
import design_inputs as di
from report_source import _local

SCHEMA = "3dmine-report-bind/1"
# Hints only. Bare X, Y and their lengths deliberately have no assigned direction.
ALIASES = {
    "块号": "块段编号 块段号 块体编号 块体号 单元号",
    "块心东": "中心东坐标 东向中心 块心东坐标 质心东坐标",
    "块心北": "中心北坐标 北向中心 块心北坐标 质心北坐标",
    "块心高": "中心标高 块心高程 质心高程 中心高程",
    "东向长度": "东向边长 东向尺寸", "北向长度": "北向边长 北向尺寸",
    "垂直厚度": "垂向尺寸 块高 垂向厚度 垂向边长",
    "物料": "物料类型 矿岩类型 矿岩", "块品位": "品位 原矿品位 块体品位",
    "体积质量": "密度 容重 体重 体积密度 干体积质量", "资源类别": "资源量类别 资源分类",
    "采场号": "采场编号 采场编码", "巷道号": "巷道编号 巷道编码",
    "采场底标高": "底板高程 下界标高 底标高", "采场顶标高": "顶板高程 上界标高 顶标高",
    "中段标高": "中段高程 水平标高",
    "顶点一": "顶点1 第1点", "顶点二": "顶点2 第2点", "顶点三": "顶点3 第3点",
}
UNITS = {"m", "km", "cm", "mm", "%", "小数", "g/t", "kg/m3", "g/cm3", "t/m3", "零基"}
MULTI = {"采场轮廓", "巷道中心线"}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def labels(target):
    need(isinstance(target, str) and target in di.TABLES,
         "不支持该表。钻孔原始数据另走 drill_model.py。可选 " + "、".join(di.TABLES))
    return {di.FIELDS[k][1]: k for k in di.TABLES[target]}


def clean(s):
    return "".join(unicodedata.normalize("NFKC", s).split())


def heading_units(text):
    """Recognize only separate units, not fragments such as m inside km or m²."""
    s = clean(text)
    parts = [s, *re.findall(r"\(([^()]+)\)", s)]
    if "/" in s:
        parts.append(s.split("/", 1)[1])
    if ":" in s:
        parts.append(s.rsplit(":", 1)[-1])
    # Non-convertible or conflicting unit labels must not silently disappear.
    result = set()
    for part in parts:
        unit = di.canonical(part.removeprefix("单位:"))
        if unit in UNITS or re.fullmatch(
                r"(?:(?:千|厘|毫|微|纳|分|平[方]?|立[方]?|公)?米|[kcdmμ]?m[23]?|"
                r"km[23]|‰|ppm|g/kg|吨|kg|t|度|一基|从1开始|从一开始)", unit):
            result.add(unit)
    return result


def direction(title):
    if title in ("东向长度", "北向长度"):
        return title[0]
    return title[-1] if title.endswith(("东", "北")) else ""


def hints(name):
    names = {name, *ALIASES.get(name, "").split()}
    if name.endswith(("东", "北")):
        d = name[-1]
        names.update({d, d + "坐标", d + "向坐标", name + "坐标",
                      "E" if d == "东" else "N", "EASTING" if d == "东" else "NORTHING"})
    if name.endswith("高"):
        names.update({"标高", "高程", "Z", "Z坐标"})
    return names


def caption(text):
    s = re.sub(r"\([^()]*\)", "", clean(text)).split("/")[0]
    return s.upper().strip(":")


def read_case(root):
    root = _local(root)
    revision = design.sha(_local(root / "manifest.json"))
    status = design.verify(root)["status"]
    need(status in {"blocked", "extracted"}, "请提供 design.py audit 的核查包")
    raw = design.load(root / "sources" / "sources.json")
    need(raw["schema"] == "report-source/1", "来源版本不符")
    plan = design.load(root / "mapping.json")
    audit = design.load(root / "audit.json")
    sources = raw["sources"]
    roles = [a["role"] for a in plan["sources"]]
    spec, trail, errors, _ = di.check_plan(plan, sources, roles)
    need(spec == design.load(root / "design.json") and trail == design.load(root / "evidence.json"),
         "已有字段与来源证据不符，重新取证")
    grids = {}
    files = {}
    for meta, source in zip(plan["sources"], sources):
        sid = meta["id"]
        files[sid] = source
        for name, grid in di.rows(source).items():
            grids[f"{sid}/{name}"] = grid
    need(revision == design.sha(root / "manifest.json"), "读取期间核查包发生变化")
    return dict(root=root, revision=revision, plan=plan, audit=audit, errors=errors,
                grids=grids, sources=sources, roles=roles, files=files)


def span(pair, name):
    need(isinstance(pair, list) and len(pair) == 2 and all(type(n) is int for n in pair)
         and 1 <= pair[0] <= pair[1] <= 1048576, name + " 应为一对正整数")
    return range(pair[0], pair[1] + 1)


def locate(case, ref, target, headers, rows):
    titles = labels(target)
    need(isinstance(ref, str) and ref in case["grids"], "无对应物理表，核对来源号与表号")
    role = next(s["role"] for s in case["plan"]["sources"] if s["id"] == ref.split("/")[0])
    need(role in {di.FIELDS[next(iter(titles.values()))][0], "combined"},
         ref + " 的来源角色不允许用于 " + target)
    grid = case["grids"][ref]
    head = span(headers, "表头范围")
    data = span(rows, "数据范围")
    need(head.stop == data.start and len(head) <= 16, "选择紧邻数据的 1 至 16 行表头")
    need(head.start in grid and data.stop - 1 in grid and len(data) <= len(grid),
         ref + " 行范围超出表格或存在空行")
    return titles, grid, head, data


def column_info(grid, head, data, col):
    headers = [grid.get(r, {}).get(col, {}) for r in head]
    names = [r.get("text", "") for r in headers]
    units = [(n, u) for n, value in zip(head, names) for u in sorted(heading_units(value))]
    sample = [grid.get(i, {}).get(col, {}).get("text", "")[:100] for i in data[:2]]
    return names, units, sample


def parse_selection(case, selection, candidates):
    match = re.fullmatch(r"(S[0-9]+/(?:T[0-9]+|S[0-9]+|CSV)):([^:]+):"
                         r"([0-9]+)(?:-([0-9]+))?:([0-9]+)(?:-([0-9]+))?", selection)
    need(match is not None, "选表格式示例 S01/T002:矿权拐点:2-3:4-7")
    ref, target, a, b, c, d = match.groups()
    headers, rows = [int(a), int(b or a)], [int(c), int(d or c)]
    titles, grid, head, data = locate(case, ref, target, headers, rows)
    matches = {k: [] for k in titles}
    cols = sorted({col for row in (*head, data.start) for col in grid.get(row, {})})
    for col in cols:
        names, units, sample = column_info(grid, head, data, col)
        nameset = {caption(s) for s in names}
        options = [k for k in titles if hints(k) & nameset]
        candidates.append([ref, target, col, " | ".join(s[:100] for s in names),
                           "、".join(options), "、".join(f"R{n} {u}" for n, u in units), *sample])
        if len(options) == 1:
            matches[options[0]].append((col, units))
    columns = {}
    for k, choices in matches.items():
        col, units = choices[0] if len(choices) == 1 else (None, [])
        if di.FIELDS[titles[k]][2] == "文本":
            columns[k] = [col, "文本", None]
        elif len(units) == 1 and units[0][1] in UNITS:
            row, u = units[0]
            columns[k] = [col, u, row]
        else:
            columns[k] = [col, None, None]
    item = dict(ref=ref, target=target, headers=headers, rows=rows, columns=columns,
                note="", confirmed=False)
    if any(direction(k) for k in titles):
        item.update(east_north=[None, None], axis_basis="")
    if target == "地表顶点":
        item["index_col"] = None
    return item


def preview(case, selections, out):
    entries = [["来源/物理表", "文件", "角色", "工作表", "行范围", "逻辑行",
                "物理列和原文摘录（每格至多80字，前24列）"]]
    for meta in case["plan"]["sources"]:
        sid = meta["id"]
        refs = [ref for ref in case["grids"] if ref.startswith(sid + "/")]
        if not refs:
            entries.append([sid, meta["name"], meta["role"], "", "", "", "无支持的物理表，查原文或经复核的转录件"])
        for ref in refs:
            grid = case["grids"][ref]
            order = sorted(grid)
            for i in sorted(set(order[:8] + order[-2:])):
                cells = sorted(grid[i].items())
                text = " | ".join(f"C{n} {r['text'][:80]}" for n, r in cells[:24])
                entries.append([ref, meta["name"], meta["role"], cells[0][1].get("sheet", ""),
                                f"{order[0]}-{order[-1]}", i, text])
    candidates = [["来源/物理表", "目标", "物理列", "表头摘录", "可能字段（未确认）",
                   "可能单位及行号", "样本一", "样本二"]]
    need(len(selections) <= len(di.TABLES), "每类目标一次，按不同项目分批")
    config = dict(schema=SCHEMA, manifest_sha256=case["revision"],
                  tables=[parse_selection(case, s, candidates) for s in selections])
    di.csv_write(out / "表格预览.csv", entries)
    di.csv_write(out / "候选列.csv", candidates)
    di.json_write(out / "template.json", config)
    di.json_write(out / "目标字段.json", {t: {k: di.FIELDS[v][2] for k, v in labels(t).items()} for t in di.TABLES})
    return dict(tables=len(case["grids"]), selections=len(selections), status="待逐列确认")

def reason(value, label):
    need(isinstance(value, str) and 3 <= len(value.strip()) <= 300 and
         not re.search(r"未知|不明|未核|待定|待核|待确认|不确定|猜测|暂按|推测|[?？]", value),
         "请填写已核实的" + label + "，未知时停止绑定")
    return value.strip()


def safe_record(grid, row, col, merged):
    cell = grid.get(row, {}).get(col)
    need(cell is not None, f"缺少 R{row}C{col}，不能跳行或填零")
    loc = cell["loc"]
    need(not cell.get("row_hidden") and cell.get("state", "visible") == "visible",
         loc + " 位于隐藏行或工作表")
    need(loc not in merged and cell.get("grid_span", 1) == 1 and
         cell.get("grid_start", col) == col and not cell.get("vMerge") and not cell.get("hMerge"),
         loc + " 为合并格或物理列与网格列错位")
    try:
        value = di.quote_value({}, cell).strip()
    except ValueError as exc:
        raise ValueError(loc + " " + str(exc)) from exc
    need(value, loc + " 为空，不能跳行或填零")
    return cell


def verify_axis(grid, head, coords, basis):
    """The operator supplies directions, never derive them from location or magnitude."""
    explicit = re.compile(r"([XY])(?:轴|坐标)?(?:表示|方向为|对应|为|[:=])?[(]?(?:正)?([东北])")
    findings = set(explicit.findall(clean(basis).upper()))
    for c, expected in zip(coords, ("东", "北")):
        columns = [clean(grid.get(r, {}).get(c, {}).get("text", "")).upper() for r in head]
        tags = {m for text in columns for m in re.findall(r"(?<![A-Z])([XY])(?![A-Z])", text)}
        need(len(tags) <= 1, f"C{c} 的 X/Y 表头不唯一")
        if tags:
            tag = next(iter(tags))
            need((tag, expected) in findings and (tag, "北" if expected == "东" else "东") not in findings,
                 f"C{c} 需在 axis_basis 明示已核实的轴序，如 X北 Y东，并与所选列一致")
            # A nearby table title can itself contradict the proposed interpretation.
            for r in range(max(1, head.start - 2), head.stop):
                for cell in grid.get(r, {}).values():
                    for letter, d in explicit.findall(clean(cell["text"]).upper()):
                        need(letter != tag or d == expected, cell["loc"] + " 明示轴序与指定映射不符")


def validate_columns(item, titles, grid, head, data, merged):
    keys = {"ref", "target", "headers", "rows", "columns", "note", "confirmed"}
    axis_titles = [k for k in titles if direction(k) and not k.endswith("长度")]
    if axis_titles:
        keys.update(("east_north", "axis_basis"))
    if item["target"] == "地表顶点":
        keys.add("index_col")
    need(set(item) == keys, "模板键与目标表不符，重新 preview")
    need(item["confirmed"] is True, "逐列核实后才可将 confirmed 设为 true")
    note = reason(item["note"], "表号、取值范围、顺序和选用依据")
    columns = item["columns"]
    need(isinstance(columns, dict) and set(columns) == set(titles),
         "目标字段须完整且不得多列，按目标字段.json 核对")
    chosen = {}
    used = set()
    for title, pattern in titles.items():
        desc = columns[title]
        need(isinstance(desc, list) and len(desc) == 3, title + " 请按 [物理列,原始单位,单位行] 填写")
        col, unit, row = desc
        need(type(col) is int and col > 0 and col not in used, title + " 列号无效或重复")
        used.add(col)
        records = [safe_record(grid, r, col, merged) for r in head
                   if grid.get(r, {}).get(col, {}).get("text", "").strip()]
        need(records, title + " 缺少可核对的表头")
        names, units, _ = column_info(grid, head, data, col)
        if direction(title):
            inverse = "北" if direction(title) == "东" else "东"
            for name in names:
                h = caption(name)
                need(inverse not in h and h not in ({"N", "NORTHING"} if inverse == "北"
                                                      else {"E", "EASTING"}),
                     f"C{col} 表头方向与 {title} 冲突")
        if di.FIELDS[pattern][2] == "文本":
            need(unit == "文本" and row is None, title + " 文本列需填 文本 和 null")
            loc = records[0]["loc"]
        else:
            need(type(row) is int and row in head and isinstance(unit, str)
                 and di.canonical(unit) in UNITS, title + " 需给原始单位和同列单位行")
            label = safe_record(grid, row, col, merged)
            loc = label["loc"]
            u = di.canonical(unit)
            need((row, u) in units and {x for _, x in units} == {u}
                 and di.explicit_unit(unit, label["text"]),
                 loc + " 同列表头单位缺失、冲突或超出支持格式 " + title)
        chosen[pattern] = col, unit, loc
    if axis_titles:
        coords = [columns[k][0] for k in axis_titles]
        axes = item["east_north"]
        need(isinstance(axes, list) and all(type(i) is int for i in axes) and axes == coords,
             "east_north 必须独立确认 [东坐标列,北坐标列]，不能由 X/Y 或点位量级推定")
        basis = reason(item["axis_basis"], "坐标系、轴序及证据定位")
        verify_axis(grid, head, coords, basis)
        note += f"；东 C{coords[0]} 北 C{coords[1]}，{basis}"
    if "index_col" in item:
        col = item["index_col"]
        need(type(col) is int and col > 0 and col not in used, "须给出独立的地表顶点零基序号列")
        note += f"；顶点零基序号 C{col}"
    return chosen, note


def build_table(case, item, occupied):
    ref, target = item["ref"], item["target"]
    titles, grid, head, data = locate(case, ref, target, item["headers"], item["rows"])
    sid, table = ref.split("/")
    merged = {table + "!" + s.split(":")[0].replace("$", "")
              for sheet in case["files"][sid].get("sheets", []) if sheet["id"] == table
              for s in sheet.get("merged", [])}
    chosen, note = validate_columns(item, titles, grid, head, data, merged)
    note = f"{target} {ref} 表头 R{head.start}-{head.stop-1} 明细 R{data.start}-{data.stop-1}。{note}"
    previous = None
    seen = set()
    bindings = []
    checks = []
    for index, row in enumerate(data):
        values = {}
        if target == "地表顶点":
            order = safe_record(grid, row, item["index_col"], merged)
            need(order["text"].strip() == str(index) and order.get("numeric_format") != "percent",
                 f"{order['loc']} 地表顶点须按零基顺序给出，期望 {index}")
        for pattern, (col, unit, unitloc) in chosen.items():
            rec = safe_record(grid, row, col, merged)
            loc = rec["loc"]
            need((sid, loc) not in occupied, loc + " 已用于其他字段")
            occupied.add((sid, loc))
            pct = rec.get("numeric_format") == "percent"
            need(not pct or di.canonical(unit) in {"%", "小数"}, loc + " 百分比格式与字段单位冲突")
            try:
                converted = di.cook(pattern, rec["text"], "小数" if pct else unit)
            except ValueError as exc:
                raise ValueError(loc + " " + str(exc)) from exc
            values[pattern] = (loc, unit, unitloc, converted)
        outer, inner = index, 0
        if target in MULTI:
            attrs = tuple(val[3] for key, val in values.items() if key.count("#") == 1)
            if attrs[0] != previous:
                need(attrs[0] not in seen, f"R{row} 同一对象须连续排列")
                seen.add(attrs[0])
                previous, first, start = attrs[0], attrs, row
            need(first == attrs, f"R{row} 同一对象参数冲突，回查 R{start}")
            outer, inner = len(seen) - 1, row - start
        for pattern, (loc, unit, unitloc, value) in values.items():
            field = pattern.replace("#", str(outer), 1).replace("#", str(inner))
            if inner and pattern.count("#") == 1:
                # Same attribute repeated for each vertex: retain corroborating locations.
                checks.append(dict(field=field, source=sid, loc=loc, unit=unit, unit_loc=unitloc, value=value))
                continue
            bindings.append(dict(field=field, source=sid, loc=loc, unit=unit, unit_loc=unitloc, note=note))
    return bindings, checks


def validate_geometry(spec, targets):
    if "矿岩块段" in targets:
        blocks = spec["blocks"]
        need(len({b["id"] for b in blocks}) == len(blocks), "块号重复")
        need(len({(b["x"], b["y"], b["z"]) for b in blocks}) == len(blocks), "块心重复")
    if "采场轮廓" in targets:
        for s in spec["underground"]["stopes"]:
            need(s["zmin"] < s["zmax"], s["id"] + " 采场上下标高倒置")
            di.valid_ring(s["ring"])
    if "巷道中心线" in targets:
        need(all(len(d["path"]) >= 2 for d in spec["underground"]["drifts"]), "每条巷道至少给两点")
    if "坑底拐点" in targets:
        di.valid_ring(spec["open"]["bottom"])
    if {"地表面片", "地表顶点"} & targets:
        terrain = spec["open"]["terrain"]
        n = len(terrain.get("vertices", []))
        need(n >= 3, "先提供完整地表顶点，至少三点")
        faces = set()
        for face in terrain.get("triangles", []):
            key = tuple(sorted(face))
            need(len(set(key)) == 3 and min(key) >= 0 and max(key) < n and key not in faces,
                 f"地表面片零基索引重复或越界 {face}")
            faces.add(key)


def conflicts(report):
    missing = {"缺少 " + di.title(k) for k in report["missing"]}
    return [msg for msg in report["errors"] if msg not in missing]


def bind(case, config, out):
    need(isinstance(config, dict) and set(config) == {"schema", "manifest_sha256", "tables"}
         and config["schema"] == SCHEMA, "模板格式或版本有误")
    need(config["manifest_sha256"] == case["revision"], "模板与本次核查包不符，重新预览核对")
    tables = config["tables"]
    need(isinstance(tables, list) and 1 <= len(tables) <= len(di.TABLES), "请至少选择一类表，每类限一次")
    blockers = case["errors"] + conflicts(case["audit"])
    # design.py already blocks active quantity and axis-scale conflicts. Never clear them here.
    need(not blockers, "原核查有冲突，请先更正依据。" + "；".join(blockers[:5]))
    plan = case["plan"]
    added, checks = [], []
    targets = set()
    occupied = {(b["source"], b["loc"]) for b in plan["bindings"]}
    existing = {b["field"] for b in plan["bindings"]}
    clues = design.load(case["root"] / "candidates" / "geo_candidates.json")
    for i, item in enumerate(tables, 1):
        try:
            target = item["target"]
            prefix = next(iter(labels(target).values())).split("#")[0]
            need(target not in targets and not any(f.startswith(prefix) for f in existing),
                 "目标表重复或已有字段，不允许覆盖或续接 " + target)
            targets.add(target)
            sid, key = item["ref"].split("/")
            source_prefix = f"S{int(sid[1:]):03}/"
            for issue in clues["issues"]:
                if issue["code"] in {"axis_conflict", "axis_mixed", "axis_scale"} and any(
                        x.startswith(source_prefix + ("" if key == "CSV" else key))
                        for x in issue.get("refs", []) if isinstance(x, str)):
                    raise ValueError("坐标单位有冲突，请核对 candidates/勘验问题.md")
            bindings, repeats = build_table(case, item, occupied)
            added.extend(bindings)
            checks.extend(repeats)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            raise ValueError(f"第 {i} 组绑定失败。{exc}") from exc
    result = {**plan, "bindings": plan["bindings"] + added}
    spec, trail, problems, notes = di.check_plan(result, case["sources"], case["roles"])
    need(not problems, "映射未通过复核。" + "；".join(problems[:5]))
    report = di.inspect_spec(spec)
    errors = conflicts(report)
    need(not errors, "合并后有冲突。" + "；".join(errors[:5]))
    validate_geometry(spec, targets)
    need(design.sha(case["root"] / "manifest.json") == case["revision"], "核查包已变化，请重新预览")
    di.json_write(out / "mapping.json", result)
    need(design.load(out / "mapping.json") == result, "映射回读不一致")
    di.json_write(out / "confirmation.json", config)
    di.json_write(out / "repeated.json", checks)
    new = trail[len(plan["bindings"]):]
    di.csv_write(out / "新增出处.csv",
                 [["字段", "资料", "定位", "原文", "原单位", "单位位置", "计算值", "计算单位", "选用依据"]]
                 + [[r[k] for k in ("field", "source", "loc", "raw", "unit", "unit_loc",
                                    "value", "target_unit", "note")] for r in new])
    summary = dict(status="待原件复核", original=len(plan["bindings"]), added=len(added),
                   repeated=len(checks), missing=[di.title(k) for k in report["missing"]])
    di.json_write(out / "review.json", dict(summary, verified=report["verified"],
                  notices=case["audit"]["notices"] + notes + report["notices"],
                  supplement=[di.title(k) for k in report["supplement"]]))
    return summary

def demo(out):
    """Small synthetic dataset, with deliberately non-standard north-first source columns."""
    def standard(filename, table, data):
        di.csv_write(out / filename, [di.headers(table)] + [[i, *row] for i, row in enumerate(data, 1)])

    name, crs, datum, mineral, date = ("桥溪虚构教学矿", "教学平面 T01 米", "教学 H01 米", "教学铁矿", "2026-06-30")
    scalars = {
        "name": name, "crs": crs, "z_datum": datum, "zmin": 80, "zmax": 160,
        "basis.area_m2": 200000, "basis.mineral": mineral, "basis.component": "全铁 TFe",
        "basis.grade_basis": "干基质量百分数，原状干体积质量", "basis.model_date": date,
        "basis.model_scope": "教学块表全部原矿", "basis.model_ore_t": 86400,
        "basis.model_grade_pct": 40, "basis.model_waste_t": 0, "mode": "地下",
        "site.mine": name, "site.mineral": mineral, "site.crs": crs, "site.z_datum": datum,
        "site.asof": date, "site.revision": "教学条件 A", "site.method": "课堂演示直棱柱采场",
        "site.mix": "假设另列外部零品位混入物", "production.ore_per_year_t": 50000,
        "production.recovery": 0.9, "production.dilution": 0.05, "production.workdays": 300,
        "production.cutoff_pct": 30, "production.categories": "控制", "production.order": "S1",
        "underground.width": 4, "underground.height": 3,
    }
    di.csv_write(out / "01_教学条件.csv", [["项目", "记录值", "单位"]] +
                 [[di.FIELDS[k][1], v, di.FIELDS[k][2]] for k, v in scalars.items()])
    di.csv_write(out / "02_矿界.csv", [
        ["表 3-4  矿权界址点成果表（虚构）  T01 平面，X 为北，Y 为东"],
        ["界址点号", "X\n坐标", "Y\n坐标"], ["", "米", "米"],
        ["J1", 2895800, 36542750], ["J2", 2895800, 36543250],
        ["J3", 2896200, 36543250], ["J4", 2896200, 36542750],
    ])
    di.csv_write(out / "03_块体.csv", [
        ["附表 6-1  T01 资源模型（虚构） TFe 干基"],
        ["块体编号", "中心北\n坐标（m）", "中心东\n坐标（m）", "中心标高（m）",
         "东向边长（m）", "北向边长（m）", "垂向厚度（m）", "矿岩类型",
         "块体品位（%）", "干体积质量\n（kg/m³）", "资源量类别"],
        ["K1", 2896000, 36542980, 105, 40, 40, 10, "矿石", 38, 2700, "控制"],
        ["K2", 2896000, 36543020, 105, 40, 40, 10, "矿石", 42, 2700, "控制"],
    ])
    standard("04_中段.csv", "中段清单", [[100], [110]])
    standard("05_开拓.csv", "开拓中心线", [[36542935, 2896000, z] for z in (150, 110, 100)])
    standard("06_巷道.csv", "巷道中心线", [[f"D{i}", x, 2896000, z]
             for i, z in enumerate((100, 110), 1) for x in (36542935, 36542960)])
    standard("07_采场.csv", "采场轮廓", [["S1", 100, 110, x, y] for x, y in
             [(36542960, 2895980), (36543040, 2895980), (36543040, 2896020), (36542960, 2896020)]])
    return dict(status="虚构教学输入", files=7)


def main():
    parser = argparse.ArgumentParser(description="核查包中的非标准表格 → 人工确认 → 可回查的设计映射")
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("preview", "bind", "demo"):
        cmd = actions.add_parser(name)
        cmd.add_argument("--out", required=True, type=Path, help="新的独立输出目录")
        if name != "demo":
            cmd.add_argument("--case", required=True, type=Path, help="design.py audit 输出目录")
        if name == "preview":
            cmd.add_argument("--select", action="append", default=[], help="可重复，如 S01/T002:矿权拐点:2-3:4-7")
        if name == "bind":
            cmd.add_argument("--config", required=True, type=Path, help="逐列核对后的 template.json 副本")
    args = parser.parse_args()
    try:
        out = _local(args.out)
        need(not out.exists(), "输出目录须为新路径")
        if args.action != "demo":
            case = read_case(args.case)
            need(not out.is_relative_to(case["root"]), "禁止写入原核查包")
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".bind-", dir=out.parent) as tmp:
            work = Path(tmp) / "binding"
            work.mkdir()
            if args.action == "demo":
                result = demo(work)
            elif args.action == "preview":
                result = preview(case, args.select, work)
            else:
                result = bind(case, design.load(_local(args.config)), work)
            need(not out.exists(), "输出目录已被占用")
            work.rename(out)
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError,
            IndexError, RecursionError) as exc:
        parser.exit(2, "未完成输出。" + str(exc)[:1000] + "\n")


if __name__ == "__main__":
    main()
