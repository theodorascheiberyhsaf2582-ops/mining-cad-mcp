"""Review-only evidence from report_source. No approved fields or model edits."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from design_checks import compare_xy, dec, total, valid_ring
from report_source import _local


def _clean(text):
    return unicodedata.normalize("NFKC", text).replace("−", "-").strip()


def _label(text):
    return "".join(_clean(text).lower().split())


_NUMBER = r"[+-]?(?:[0-9]{1,18}(?:\.[0-9]{1,15})?|\.[0-9]{1,15})(?![\d.])"
_VOLUME = r"(?:万|[×x*]?10\^?4)?(?:立方米|m\^?3|吨|t)"
_LENGTH = r"(?:千米|公里|km|米|m)(?![a-z0-9²³])"
_JOIN = r"\s{0,5}(?:为|是|达|约为|取值|取|采用|:|=|自|从|由)?\s{0,5}[约为:]?\s{0,5}"
_END = r"(?![a-z0-9]|[/／])"
# Search short textual matches only. Never interpret a naked number as a unit.
_PATTERNS = {
    "矿种": r"(?:开采矿种|主要矿种|矿种|矿产种类)" + _JOIN
            + r"(?P<value>[\u3400-\u9fffA-Za-z·、()]{2,32})(?![\u3400-\u9fff])",
    "面积": r"(?:矿区(?:范围)?|采矿权(?:范围)?|矿权|开采区|登记|许可)?面积" + _JOIN
            + r"(?P<value>" + _NUMBER + r")\s*(?P<unit>平方公里|平方千米|平方米|公顷|亩|km\^?2|m\^?2|ha)" + _END,
    "生产规模": r"(?:设计年产量|年生产能力|年产|生产规模|生产能力|开采规模|建设规模)" + _JOIN
            + r"(?P<value>" + _NUMBER + r")\s*(?P<unit>" + _VOLUME + r"(?:\s*/\s*(?:年|a|d|天|日))?)" + _END,
    "开采标高": r"(?:开采(?:深度|标高|高程)|准采标高|开采深度标高)" + _JOIN
            + r"(?:自|从|由)?\s*(?P<value>" + _NUMBER + r")\s*(?P<unit>" + _LENGTH
            + r")?\s*(?:标高)?\s*(?:至|到|~|—|-|～)\s*(?P<value2>" + _NUMBER + r")\s*(?P<unit2>" + _LENGTH + r")",
    "坐标系": r"(?P<value>CGCS\s*2000(?:国家大地坐标系)?|2000\s*(?:国家)?大地坐标系|"
            r"(?:1980年?西安|西安(?:1980|80)|北京(?:1954|54)|1954年?北京)(?:大地)?坐标系|WGS[\s-]*84)",
    "估算基准日": r"(?:估算基准日(?:期)?|估算截止日期|资源量估算截至|截至|截止)" + _JOIN
            + r"(?P<value>(?:19|20)\d{2}\s*[年./-]\s*\d{1,2}(?:\s*[月./-]\s*\d{1,2}日?|月)?)",
    "体积质量": r"(?:体积质量|体重|体积密度|容重)" + _JOIN
            + r"(?P<value>" + _NUMBER + r")\s*(?P<unit>(?:g|克|kg|千克|t|吨)\s*/\s*(?:cm\^?3|m\^?3|立方米|立方厘米))" + _END,
    "平均品位": r"(?:平均品位|平均含量)(?:\s*[A-Za-z][A-Za-z0-9]{0,10})?" + _JOIN
            + r"(?P<value>" + _NUMBER + r")\s*(?P<unit>%|‰|g/t|克/吨|ppm)" + _END,
}
_PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in _PATTERNS.items()}
_MARKER = re.compile(r"(?:开采|主要)?矿种|(?:矿区|矿权)?面积|生产规模|生产能力|开采标高|开采深度|(?:估算)?基准日|体积质量|体重|容重|平均品位")
_UNITS = {"吨": "t", "立方米": "m3", "米": "m", "千米": "km", "公里": "km"}


def _unit(token):
    if not token:
        return None
    u = _label(token).replace("^", "")
    u = re.sub(r"^[×x*]?104", "万", u)
    for key, symbol in _UNITS.items():
        u = u.replace(key, symbol)
    return u


def _value(cell, expected):
    """Keep display precision. Reject formula errors, ambiguous punctuation and absent cells."""
    if not cell or cell.get("cell_type") in ("b", "e", "d"):
        return None, None
    m = re.fullmatch(r"(" + _NUMBER + r")\s*(" + expected + r")?", _clean(cell["text"]), re.I)
    if not m:
        return None, None
    return m[1], _unit(m[2])


def _unsafe(cell):
    return bool(cell and ("formula" in cell or cell.get("revisions") or cell.get("merged") or
                          cell.get("formula_range") or cell.get("numeric_format") in ("percent","review") or
                          cell.get("cell_type") in ("b", "e", "d") or
                          cell.get("vMerge") == "continue" or cell.get("hMerge") == "continue"))


_CODES = {"探明": "TM", "控制": "KZ", "推断": "TD"}


def _category(text):
    token = _label(text).upper().replace("资源量", "").replace("小计", "")
    for title, code in _CODES.items():
        if token in {title, code, f"{title}({code})", f"{code}({title})"}:
            return code
    if token in ("合计", "总计", "探明+控制+推断", "TM+KZ+TD", "探明、控制、推断"):
        return "合计"
    parts = token.split("+")
    if len(parts) == 2:
        codes = [_CODES.get(p, p) for p in parts]
        if len(set(codes)) == 2 and all(c in _CODES.values() for c in codes):
            return "+".join(codes)


def _groups(records):
    tables = defaultdict(lambda: defaultdict(dict))
    for rec in records:
        if "row" in rec and "col" in rec:
            key = re.sub(r"R\d+$", "", rec["group"]) or "CSV"
            tables[key][rec["row"]][rec.get("grid_start", rec["col"])] = rec
    return tables


def _header(row):
    """Map physical grid columns to roles. A second set of point columns remains independent."""
    axes = []
    ids = []
    types = []
    block = []
    for col, rec in sorted(row.items()):
        s = _label(rec["text"]).strip(":")
        if s in ("块段编号", "块段号", "块段编码"):
            block.append((col, "id", None))
        elif s in ("资源量类别", "资源量分类", "资源储量类别", "资源类别"):
            block.append((col, "category", None))
        elif m := re.fullmatch(r"(资源量|矿石量|荒料量)(?:\(([^()]*)\)|/(.+))?", s):
            block.append((col, m[1], _unit(m[2] or m[3])))
        if re.fullmatch(r"(?:拐点|界址点|矿界点|边界点|点)(?:名称|编号|号|序号|号码)?", s):
            ids.append(("boundary", col))
        elif re.fullmatch(r"(?:钻孔|钻探孔|工程|孔)(?:号|编号|名称|号码)", s):
            ids.append(("collar", col))
        elif m := re.fullmatch(r"(?:坐标)?([xy]|高程|孔口高程|孔口标高|标高|z)(?:坐标|值)?(?:\(([^()]*)\)|/(.+))?", s):
            u = _unit(m[2] or m[3])
            axes.append((col, m[1] if m[1] in ("x", "y") else "z", u))
        elif m := re.fullmatch(r"(探明|控制|推断|总|合计|总计|资源量合计)(?:的)?(?:资源储量|资源量|储量)?(?:\(([^()]*)\)|/(.+))?", s):
            role = m[1] if m[1] in ("探明", "控制", "推断") else "合计"
            types.append((col, role, _unit(m[2] or m[3])))
    if {"id", "category"} <= {r for _, r, _ in block} and len(block) >= 3:
        return "block", [block]
    if len(types) >= 2 and any(t[1] != "合计" for t in types) and not any(
            _value(c, _VOLUME)[0] for c in row.values()):
        return "resource", [types]
    if not ids or not axes:
        return None
    if len(ids) > 8:
        return "unknown", []
    parts = []
    for i, (_, col) in enumerate(ids):
        end = ids[i+1][1] if i+1 < len(ids) else 16_385
        parts.append([(col, "id", None)] + [a for a in axes if col < a[0] < end])
    return ids[0][0] if len({k for k, _ in ids}) == 1 else "unknown", parts


def _units_row(row, parts, kind):
    """Only accept a second header line wholly made of explicit unit cells."""
    pat = _VOLUME if kind == "resource" else _LENGTH
    tokens = {c: _label(r["text"]).strip("()") for c, r in row.items() if r["text"].strip()}
    roles = {c for part in parts for c, role, u in part if role != "id" and u is None}
    if tokens and tokens.keys() <= roles and all(re.fullmatch(pat, v) for v in tokens.values()):
        return [[(c, role, _unit(tokens.get(c)) or u) for c, role, u in part] for part in parts]


def _blocks(rows):
    active = None
    prev = None
    for number, row in sorted(rows.items()):
        hdr = _header(row)
        if active and (hdr or number != prev + 1 or not any(r["text"].strip() for r in row.values())):
            yield active
            active = None
        if hdr:
            active = [*hdr, list(row.values()), []]
        elif active:
            kind, parts, headers, body = active
            units = _units_row(row, parts, kind) if not body and kind != "block" else None
            if units:
                active[1] = units
                headers.extend(row.values())
            else:
                body.append(row)
        prev = number
    if active:
        yield active


class _Review:
    def __init__(self):
        self.data = {k: [] for k in ("sources", "clues", "boundaries", "collars", "resources", "blocks",
                                      "comparisons", "issues", "warnings")}
        self.data.update(schema="geo-candidates/1", evidence={}, status="待原件核对")
        self.data["files"] = ["geo_candidates.json", "证据索引.csv", "勘验问题.md"]
        self.work = 0
        self.seen = {}

    def refs(self, cells):
        refs = []
        for cell in cells:
            if cell is None:
                continue
            ref = self.sid + "/" + cell["loc"]
            if ref not in self.data["evidence"]:
                self.data["evidence"][ref] = dict(source=self.sid, **cell)
            refs.append(ref)
        return refs

    def flag(self, code, message, refs):
        if len(self.data["issues"]) >= 100_000:
            raise ValueError("勘验问题超限，按表或原始区段拆分后重试")
        self.data["issues"].append(dict(code=code, message=message, refs=refs))

    def text(self, *cells):
        s = _clean(" ".join(r["text"] for r in cells))
        if not s:
            return
        hits = []
        for field, pattern in _PATTERNS.items():
            for m in pattern.finditer(s):
                if field == "矿种" and re.match(r"为|情况|不详|未|待|类别|名称|代码|编号|不明", m["value"]):
                    continue
                fields = {k: v for k, v in m.groupdict().items() if v}
                if len(self.data["clues"]) >= 100_000:
                    raise ValueError("正文线索超限，按原始区段拆分后重试")
                refs = self.refs(cells)
                clue = dict(field=field, refs=refs, match=m[0], offset=m.start(),
                            excerpt=s[max(0, m.start()-25):m.end()+20], **fields)
                self.data["clues"].append(clue)
                hits.append(field)
                if field == "生产规模" and "/" not in fields["unit"] and "年" not in m[0]:
                    self.flag("period", "生产规模的时间单位待核实", refs)
                if field == "估算基准日" and not ("估算" in m[0] or "基准" in m[0]):
                    self.flag("date_context", "截止日期未直接标明为估算基准日，核对上下文", refs)
                if field == "开采标高" and "unit" in fields and _unit(fields["unit"]) != _unit(fields.get("unit2")):
                    self.flag("elevation_unit", "开采标高两端单位不同", refs)
                if field in ("面积", "生产规模", "开采标高", "坐标系", "估算基准日", "矿种"):
                    key = tuple(fields.values())
                    initial, old_refs = self.seen.setdefault(field, (key, refs))
                    if key != initial:
                        self.flag("different_clues", f"{field}存在不同写法或数值，核实年代、范围和口径", old_refs + refs)
        if len(cells) == 1 and not hits and _MARKER.search(s) and re.search(r"\d", s) and len(s) < 240:
            self.flag("unparsed", "正文含数值线索，单位、语义或格式待复核", self.refs(cells))

    def add_source(self, source):
        self.sid = f"S{len(self.data['sources'])+1:03d}"
        self.data["sources"].append(dict(id=self.sid, **{k: source[k] for k in
                              ("name", "sha256", "kind", "warnings", "sheets") if k in source}))
        start = len(self.data["evidence"])
        for rec in source["records"]:
            self.text(rec)
        for rows in _groups(source["records"]).values():
            for row in rows.values():
                for col, cell in row.items():
                    right = row.get(col+1)
                    if right and _MARKER.fullmatch(_label(cell["text"]).strip(":")) and len(right["text"]) < 160:
                        self.text(cell, right)
            for kind, parts, headers, body in _blocks(rows):
                refs = self.refs(headers)
                if not body:
                    self.flag("empty", "表头后未发现连续数据行", refs)
                    continue
                if len(headers) > 128 or kind == "unknown" or any(len({r for _, r, _ in part}) != len(part) for part in parts):
                    self.flag("ambiguous_header", "表头列重复或类型混杂，需分组复核", refs)
                    continue
                if kind == "block":
                    self.block(parts[0], headers, body)
                elif kind == "resource":
                    self.resource(parts[0], headers, body)
                else:
                    self.geometry(kind, parts, headers, body)
        if len(self.data["evidence"]) == start:
            self.flag("no_match", "未识别有效线索，核对正文、表头或扫描件", [self.sid])

    def geometry(self, kind, parts, headers, body):
        refs = self.refs(headers)
        if any(not {"x", "y"} <= {r for _, r, _ in p} for p in parts):
            self.flag("missing_xy", "坐标表缺 X 或 Y 列，无法识别列位", refs)
            return
        boundary = kind == "boundary"
        table = dict(source=self.sid, headers=refs, points=[], units={}, usable=False)
        self.data["boundaries" if boundary else "collars"].append(table)
        incomplete = any(_unsafe(h) for h in headers)
        units = defaultdict(set)
        seen = set()
        for part in parts:
            for row in body:
                cells = {role: row.get(col) for col, role, _ in part}
                label = (cells["id"] or {}).get("text", "").strip()
                if not any(c and (c["text"].strip() or "formula" in c) for c in cells.values()):
                    continue
                if re.search(r"面积|开采深度|开采标高|^注[:：]|坐标系|^说明[:：]", label):
                    continue
                evidence = self.refs(cells.values())
                p = dict(id=label, refs=evidence, units={})
                table["points"].append(p)
                bad = not label or any(_unsafe(c) for k, c in cells.items() if k != "z")
                for col, role, u in part:
                    if role == "id":
                        continue
                    val, explicit = _value(cells[role], _LENGTH)
                    p[role] = val
                    p["units"][role] = explicit or u
                    units[role].add(explicit or u)
                    if explicit and u and explicit != u:
                        self.flag("axis_conflict", "单元格坐标单位与表头不一致", refs[:1]+evidence)
                        if role != "z":
                            bad = True
                    if not val or _unsafe(cells[role]):
                        if role == "z":
                            self.flag("z_missing", "孔口高程空缺、含公式、修订或非数值", evidence)
                        else:
                            bad = True
                    elif role != "z" and p["units"][role] == "km" and abs(dec(val)) >= 100000:
                        self.flag("axis_scale", "公里列的原数值达到十万量级，核对米、公里和带号", evidence)
                if bad:
                    incomplete = True
                    self.flag("invalid_point", "点号、平面数值、单位、公式或修订需复核，暂停本表落区诊断", evidence)
                key = _label(label)
                if key in seen:
                    first = table["points"][0]
                    if not (boundary and key == _label(first["id"]) and
                            all(p.get(k) == first.get(k) for k in ("x", "y"))):
                        incomplete = True
                        self.flag("duplicate_id", "发现重复点号，核实分区或不同期次", evidence)
                seen.add(key)
        table["units"] = {k: sorted(v, key=str) for k, v in units.items()}
        xy = units["x"] | units["y"]
        if None in xy:
            self.flag("axis_unknown", "平面坐标缺少明确单位，落区检验只作量级假设", refs)
        if len(xy) != 1 or not xy <= {None, "m", "km"}:
            incomplete = True
            self.flag("axis_mixed", "平面单位不明、混杂或超出支持范围", refs)
        if not boundary and units["z"] not in ({"m"}, {"km"}):
            self.flag("z_unit", "孔口高程缺列、单位不明或混杂", refs)
        if incomplete or not table["points"]:
            self.flag("geometry_blocked", "坐标表缺数据或有歧义，未用于落区检查", refs)
            return
        table["xy_unit"] = next(iter(xy))
        if boundary:
            # Preserve printed order within columns. Never sort on coordinates.
            n = len(table["points"])
            self.work += n*n
            if n > 1024 or self.work > 4_000_000:
                self.flag("geometry_limit", "矿界诊断超限，按独立矿界拆分后复核", refs)
                return
            try:
                ring, area = valid_ring(_ring(table))
            except ValueError as e:
                self.flag("ring", str(e), refs)
                return
            table.update(vertex_count=len(ring), area_if_metres_m2=area)
        table["usable"] = True


    def block(self, part, headers, body):
        cols = {role: col for col, role, _ in part}
        parent_col = next((r.get("grid_start", r["col"]) for r in headers
                           if _label(r["text"]) in {"矿段名称", "矿段编号", "矿体编号", "矿体号", "矿段号"}), None)
        amounts = {role: u for _, role, u in part if role not in ("id", "category")}
        if not amounts:
            self.flag("block_header", "块段表无可定位的计量列", self.refs(headers))
            return
        # Accept explicit second-line units by physical column, even with
        # unrelated area, mass or thickness units on that same header line.
        first = body[0]
        tokens = {k: _label(first.get(cols[k], {}).get("text", "")).strip("()") for k in amounts}
        if any(tokens.values()) and all(not t or re.fullmatch(_VOLUME, t) for t in tokens.values()):
            headers = headers + list(first.values())
            body = body[1:]
            for k, t in tokens.items():
                if t:
                    unit = _unit(t)
                    if amounts[k] and amounts[k] != unit:
                        self.flag("block_header_unit", "块段表两行表头单位冲突", self.refs(headers))
                        amounts[k] = "冲突"
                    else:
                        amounts[k] = unit
        head = self.refs(headers)
        table = dict(source=self.sid, headers=head, columns=cols, units=amounts,
                     details=[], totals=[], balances=[])
        self.data["blocks"].append(table)
        summaries = defaultdict(list)
        seen_ids = {}
        ambiguous = False
        parent = None
        for row in body:
            section = row.get(parent_col)
            if section and section.get("vMerge") == "continue" and parent:
                if (section["text"].strip() or section.get("grid_span", 1) != parent.get("grid_span", 1)
                        or section.get("revisions")):
                    parent = None
            else:
                parent = section if (section and section.get("vMerge") == "restart" and not _unsafe(section)) else None
            anchor = parent or section
            cells = {r: row.get(c) for r, c in cols.items()}
            texts = {r: (cell or {}).get("text", "").strip() for r, cell in cells.items()}
            labels = [r["text"] for c, r in sorted(row.items()) if c < min(cols[k] for k in amounts)]
            nonempty = [s for s in labels if s.strip()]
            # A summary has an explicit category label in the left part of
            # the row. A lone TM/KZ/TD in the category column is a detail.
            category = _category(texts["category"])
            categories = [_category(s) for s in nonempty if _category(s)]
            subtotal = any(re.search("合计|总计|小计|探明|控制|推断|TM\\s*\\+", s, re.I) for s in nonempty)
            subtotal = subtotal and (not texts["id"] or _category(texts["id"]) or
                                     re.search("小计|合计|总计", "".join(nonempty)))
            if not any(texts[k] or "formula" in (cells[k] or {}) for k in amounts):
                if texts["id"] or subtotal:
                    self.flag("block_empty", "有块号或汇总标记但未找到对应列数值，复核合并列位", self.refs(row.values()))
                    ambiguous = True
                continue
            refs = self.refs(row.values())
            if subtotal:
                category = next((s for s in categories if s != "合计"), "合计" if categories else None)
            record = dict(id=texts["id"], category=category, refs=refs, values={}, units={}, checks={})
            if subtotal:
                table["totals"].append(record)
                summaries[category].append(record)
            else:
                table["details"].append(record)
                section_name = anchor["text"].strip() if anchor and not _unsafe(anchor) else ""
                if section_name:
                    record["section"] = section_name
                    record["section_ref"] = self.refs([anchor])[0]
                key = (_label(section_name), _label(texts["id"]))
                if key[1] and key in seen_ids:
                    self.flag("block_id_repeat", "同矿段或矿段不明的块段编号重复，核对分区和重复行", seen_ids[key] + refs)
                    ambiguous = True
                if key[1]:
                    seen_ids[key] = refs
                else:
                    ambiguous = True
                    self.flag("block_id", "计量行缺块段号，核对上下两行关系或合并格", refs)
                if parent_col and not section_name:
                    ambiguous = True
                    self.flag("block_section", "矿段为空且未识别到连续合并关系，按原行单列复核", refs)
                if category not in _CODES.values():
                    ambiguous = True
                    self.flag("block_category", "计量行类别为空或不明，未向下填充", refs)
            for k, u in amounts.items():
                val, explicit = _value(cells[k], _VOLUME)
                record["values"][k] = val
                unit = record["units"][k] = explicit or u
                safe = (val is not None and dec(val) >= 0 and unit in {"t", "万t", "m3", "万m3"}
                        and not (u and explicit and u != explicit)
                        and not _unsafe(cells[k]) and not _unsafe(cells["category"])
                        and not any(_unsafe(h) for h in headers if h.get("grid_start", h["col"]) == cols[k]))
                record["checks"][k] = safe
                if not safe:
                    self.flag("block_value", f"块段表{k}缺值、单位不明确、含合并、公式或修订，仅保留原记录", refs)
            for k in amounts.keys() & {"资源量", "矿石量"}:
                if not record["checks"].get("荒料量") or not record["checks"][k]:
                    continue
                if record["units"][k] != record["units"]["荒料量"]:
                    self.flag("block_unit", "荒料量与对应量单位不同，暂停比较", refs)
                elif dec(record["values"]["荒料量"]) > dec(record["values"][k]):
                    self.flag("block_excess", f"同一行荒料量大于{k}，核实截面与计量口径", refs)
        if not summaries:
            self.flag("no_subtotal", "未定位竖排分类汇总，回查表尾与合并列", head)
        table["raw_rows_only"] = ambiguous
        if ambiguous:
            self.flag("block_incomplete", "明细分组或行标识有歧义，仅按原有值行不去重试算。无类别行只参与全表合计", head)
        for category, rows in summaries.items():
            if not category or len(rows) != 1:
                self.flag("ambiguous_subtotal", "汇总行分组不清或同类有多行，暂停对表", rows[0]["refs"])
                continue
            summary = rows[0]
            group = [r for r in table["details"] if category == "合计" or r["category"] in category.split("+")]
            if not group:
                self.flag("no_detail", "分类汇总无同类明细可对表，未将缺项视为零", summary["refs"])
                continue
            for k in amounts:
                values = [*group, summary]
                if not all(v["checks"][k] for v in values) or len({v["units"][k] for v in values}) != 1:
                    self.flag("block_balance_skip", f"{k}在该组单位不一或数值有歧义，暂停合计", summary["refs"])
                    continue
                b = total([r["values"][k] for r in group], summary["values"][k])
                table["balances"].append(dict(category=category, field=k, unit=summary["units"][k], raw_rows_only=ambiguous,
                        rows=[r["refs"][0] for r in group], subtotal=summary["refs"][0], **b))
                if not b["exact"]:
                    code = "block_sum_error" if b["beyond_rounding"] else "block_sum_delta"
                    self.flag(code, f"{category}的{k}明细和与表尾差额为 {b['difference']}，回查精度和分组", summary["refs"])

    def resource(self, part, headers, body):
        head = self.refs(headers)
        groups = defaultdict(dict)
        seen = {}
        columns = {col for col, _, _ in part}
        roles = {role for _, role, _ in part}
        if roles != {"探明", "控制", "推断", "合计"}:
            self.flag("resource_columns", "资源量分类或合计列不全，核对分类体系", head)
        unsafe = any(_unsafe(h) for h in headers if h.get("grid_start", h["col"]) in columns)
        for row in body:
            labels = [r for c, r in sorted(row.items()) if c < min(columns) and r["text"].strip()]
            if not any(c in columns and (r["text"].strip() or "formula" in r) for c, r in row.items()):
                continue
            refs = self.refs(row.values())
            label = " ".join(r["text"] for r in labels)
            item = dict(source=self.sid, headers=head, refs=refs, label=label, values={}, units={}, balance=None)
            self.data["resources"].append(item)
            conflict = False
            for col, role, u in part:
                value, explicit = _value(row.get(col), _VOLUME)
                item["values"][role] = value
                item["units"][role] = explicit or u
                if u and explicit and u != explicit:
                    conflict = True
            units = set(item["units"].values())
            if conflict or len(units) != 1 or not units <= {"t", "万t", "m3", "万m3"}:
                self.flag("resource_unit", "资源量单位混杂、缺失或与表头冲突，禁止合计", head[:1]+refs)
                continue
            values = item["values"]
            if unsafe or any(_unsafe(row.get(c)) for c in columns):
                self.flag("unsafe_row", "表头或数据有公式缓存、修订、合并续格或异常类型，需原件核对", refs)
                continue
            change = re.search(r"增减|增量|变化量|变动|差额", label)
            item["signed_change"] = bool(change)
            if any(v is None or (not change and dec(v) < 0) for v in values.values()):
                self.flag("invalid_resource", "分类量或合计缺失、为负或非纯数值，未将空白或横线视为零", refs)
                continue
            unit = next(iter(units))
            item["unit"] = unit
            if roles == {"探明", "控制", "推断", "合计"}:
                b = total([values[k] for k in ("探明", "控制", "推断")], values["合计"])
                item["balance"] = b
                if b["beyond_rounding"]:
                    self.flag("sum_error", "分类量之和与合计差额超出按末位四舍五入的假设范围", refs)
                elif not b["exact"]:
                    self.flag("sum_delta", "分类量之和与合计存在差额，回查原始精度", refs)
            key = _label(label)
            if not key:
                self.flag("missing_label", "资源行缺名称，核实合并区域和分类口径", refs)
                continue
            signature = (key, unit)
            if signature in seen:
                self.flag("duplicate_label", "资源量项目同名同单位，核对重复计量或分区", seen[signature]+refs)
            seen[signature] = refs
            if re.search("合计|小计|总计|其中|总量|总资源量", key):
                self.flag("subtotal", "小计、合计或其中项可能包含明细，禁止叠加", refs)
            tag = re.search(r"(荒料|矿石|原矿)(?:资源)?量?(?:\([^()]*\))?$", key)
            if tag:
                groups[key[:tag.start()]].setdefault("荒料" if tag[1] == "荒料" else "矿石", []).append(item)
        for pair in groups.values():
            if len(pair) != 2:
                continue
            a, b = pair["荒料"], pair["矿石"]
            refs = a[0]["refs"] + b[0]["refs"]
            self.flag("overlap", "同名范围的荒料与矿石可能存在包含关系，核实口径，禁止相加", refs)
            if len(a) != 1 or len(b) != 1 or a[0]["unit"] != b[0]["unit"]:
                self.flag("unpaired", "荒料与矿石行多义或单位不同，暂停比较", refs)
                continue
            for role, value in a[0]["values"].items():
                if dec(value) > dec(b[0]["values"][role]):
                    self.flag("block_excess", f"按同范围假设，荒料的{role}量大于对应矿石量", refs)


    def compare(self):
        remaining = 50_000
        for b in self.data["boundaries"]:
            if not b["usable"]:
                continue
            for p in self.data["collars"]:
                if not p["usable"]:
                    continue
                refs = [b["headers"][0], p["headers"][0]]
                n, m = len(b["points"]), len(p["points"])
                self.work += n*n + 6*n*m
                remaining -= m
                if self.work > 4_000_000 or remaining < 0 or len(self.data["comparisons"]) >= 64:
                    self.flag("comparison_limit", "坐标配对诊断达到限额，其余组合需按项目、期次分批复核", refs)
                    return
                points = [dict(id=r["id"], a=r["x"], b=r["y"]) for r in p["points"]]
                try:
                    diagnosis = compare_xy(_ring(b), points)
                except ValueError as e:
                    self.flag("xy_failure", str(e), refs)
                    continue
                mixed = b["source"] != p["source"]
                for h in diagnosis["hypotheses"]:
                    h["boundary_x_col"] = h.pop("east_col")
                    h["boundary_y_col"] = h.pop("north_col")
                self.data["comparisons"].append(dict(boundary=refs[0], collars=refs[1],
                    cross_source=mixed, a="X", b="Y", axis_status="原表列名，东西北向未核", **diagnosis))
                if mixed:
                    self.flag("cross_source", "跨文件配对仅供排查，请核对矿区、期次和坐标基准", refs)
                h = diagnosis["hypotheses"]
                if any(r["inside_or_edge"] > h[0]["inside_or_edge"] for r in h[1:]):
                    self.flag("xy_order", "其他列序或倍率的落区点更多，回查原表列名和单位", refs)
                if not any(r["inside_or_edge"] for r in h):
                    self.flag("xy_out", "各假设下孔口均在界外，复核坐标和适用矿界", refs)
                if p["xy_unit"]:
                    factor = 1000 if p["xy_unit"] == "km" else 1
                    if max(r["inside_or_edge"] for r in h if r["to_m"] == factor) < max(r["inside_or_edge"] for r in h):
                        self.flag("xy_scale", "表头指定单位的落区点数低于其他倍率，需核实量级", refs)

    def finish(self):
        self.compare()
        d = self.data
        flagged = [ref for ref, rec in d["evidence"].items()
                   if _unsafe(rec) or rec.get("row_hidden") or rec.get("state", "visible") != "visible" or rec.get("check_ocr")]
        if flagged:
            self.flag("source_flags", "相关原件含公式、修订、隐藏行表、识别异常或续格，逐项复核", flagged)
        d["summary"] = {key: len(d[key]) for key in ("sources", "clues", "boundaries", "comparisons", "issues")}
        d["summary"].update(collar_tables=len(d["collars"]), resource_rows=len(d["resources"]),
                            block_tables=len(d["blocks"]), block_rows=sum(len(b["details"]) for b in d["blocks"]),
                            issue_counts=dict(Counter(x["code"] for x in d["issues"])))
        d["warnings"] = [
            "原始候选均待原件复核。须核对文件期次、正文上下文、图表以及来源读取提示。",
            "横表按同行同单位核对。块段明细按原分类与表尾同列同单位对表。空白、横线和公式缓存均需复核。",
            "落区假设以原矿界 X、Y 数值为参照，按栏从上到下取点。未注明单位时暂假设矿界为米。禁止据此定轴向、改单位或生成矿界。",
        ]
        if d["issues"]:
            d["warnings"].append(f"候选勘验有 {len(d['issues'])} 项待核实，详见勘验问题.md。")
        return d


def _ring(table):
    factor = 1000 if table["xy_unit"] == "km" else 1
    return [[str(dec(p[k])*factor) for k in ("x", "y")] for p in table["points"]]


def _write(data, out):
    out.mkdir(parents=True, exist_ok=False)
    geo, index, report = [out / name for name in data["files"]]
    with geo.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
    sources = {s["id"]: s for s in data["sources"]}
    with index.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(["索引", "文件", "SHA256", "工作表", "定位", "原值摘录（前240字）", "状态"])
        for ref, rec in data["evidence"].items():
            src = sources[rec["source"]]
            values = [ref, src["name"], src["sha256"], rec.get("sheet", ""), rec["loc"], rec["text"][:240],
                      "回查原件" if _unsafe(rec) else "候选"]
            writer.writerow(["'" + re.sub(r"[\x00-\x1f]", " ", v) for v in values])
    with report.open("x", encoding="utf-8") as f:
        f.write("# 地质资料勘验问题\n\n")
        for text in data["warnings"]:
            f.write("- " + text + "\n")
        f.write("\n## 原件复核\n\n按索引查证据索引.csv 和 geo_candidates.json。下列定位每项最多列出 8 个。\n\n")
        for i, issue in enumerate(data["issues"], 1):
            refs = "、".join(issue["refs"][:8])
            f.write(f"{i}. {issue['message']}。{refs}\n")
        if not data["issues"]:
            f.write("未检出规则覆盖的问题，仍需人工核对漏项和数据适用范围。\n")


def build(sources, out: Path) -> dict:
    out = _local(out)
    if out.exists():
        raise FileExistsError(out)
    if not sources:
        raise ValueError("需传入 report_source.build 返回的非空资料列表")
    review = _Review()
    for source in sources:
        review.add_source(source)
    data = review.finish()
    _write(data, out)
    return data

