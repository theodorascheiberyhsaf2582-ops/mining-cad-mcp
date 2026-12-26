"""Editable Word supplement for a sealed report model. Read plain table cells only."""
from __future__ import annotations

import io
import math
import re
import zipfile
import xml.etree.ElementTree as ET

from mine_link import need
import report_source as RS

FORMAT = "mine-air-supplement/1"
NODES = ["新节点", "东 E (m)", "北 N (m)", "高 Z (m)"]
WAYS = ["风路号", "名称", "用途", "起点", "终点", "宽 m", "高 m", "k (kg/m³)", "上向 E", "上向 N", "上向 Z"]
FIXED = ["风路号", "沿起点到终点的固定风量 (m³/s)", "边界依据"]
REFERENCE = ["原风路号", "井巷 / 段", "起点", "终点", "宽 m", "高 m", "k (kg/m³)"]


def _value(x):
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def lock(tag, doc, position):
    return [["表格版本", FORMAT], ["来源会话", tag["session"]], ["版本摘要", tag["revision"]],
            ["单位 / 顺序", "m / ENZ"], ["平面坐标系", doc["crs"]], ["高程基准", doc["z_datum"]],
            ["矩形轴线", "断面中心" if position == "centre" else "底板中点"]]


def reference(doc):
    table = [[*REFERENCE]]
    for s in doc["segments"]:
        table.append([_value(x) for x in (s["airway_id"], f"{s['route']} / {s['segment']}",
                      s["start_node"], s["end_node"], s["width_m"], s["height_m"], s["k_kg_m3"])])
    ns = [["原节点", *NODES[1:]]]
    for n in doc["spec"]["nodes"]:
        ns.append([_value(n[x]) for x in ("id", "x", "y", "z")])
    return table, ns


def linxi():
    """Synthetic exercise B. Never selected by the content of a user's Word file."""
    zs = [100, 110, 120, 130, 150]
    nodes = [[f"R{z}", 36543065, 2896000, z] for z in zs]
    ways = [[9 + j, f"E{z}", "实体", 6 + j, f"R{z}", 4, 3, 0.012, 0, 0, 1]
            for j, z in enumerate(zs[:-1])]
    ways.extend([13 + j, f"R{z}", "实体", f"R{z}", f"R{zs[j+1]}", 4, 3, 0.014, 0, 1, 0]
                for j, z in enumerate(zs[:-1]))
    ways.append([17, "BOUNDARY", "外部", "R150", 5, 5, 4, 0.01, 0, 0, 1])
    fixed = [[17, 24, "教学 B 自定，外部返回支路。未取自地质报告或现场量测。"]]
    return "林溪教学 B", "虚构补充条件 B，新增四条联络巷和一座分段回风井，仅作软件练习。", nodes, ways, fixed


def write(path, tag, doc, position, *, example=False):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    title, source, nodes, ways, fixed = linxi() if example else (
        "", "", [[""]*4 for _ in range(5)], [[""]*11 for _ in range(9)], [[""]*3])
    book = Document()
    sec = book.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Mm(297), Mm(210)
    sec.left_margin = sec.right_margin = Mm(16)
    sec.top_margin = sec.bottom_margin = Mm(15)
    sec.footer_distance = Mm(7)
    sec.header_distance = Mm(6)
    norm = book.styles["Normal"]
    norm.font.name = "Calibri"
    norm.font.size = Pt(10)
    norm._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "微软雅黑")
    norm.paragraph_format.space_after = Pt(0)
    norm.paragraph_format.line_spacing = 1.07
    ink, teal, dim = "173453", "007669", "4C6476"

    def line(p, s, size=10, color=dim, bold=False):
        r = p.add_run(s)
        r.bold, r.font.size = bold, Pt(size)
        r.font.color.rgb = RGBColor.from_string(color)

    def text(s, size=10, color=dim, bold=False, pad=4):
        p = book.add_paragraph()
        p.paragraph_format.space_before = Pt(pad)
        p.paragraph_format.space_after = Pt(4)
        line(p, s, size, color, bold)

    def grid(data, widths, *, locked=False, key=False):
        t = book.add_table(rows=0, cols=len(widths))
        t.autofit = False
        t.style = "Table Grid"
        for col, width in zip(t.columns, widths):
            col.width = Mm(width)
        for n, row in enumerate(data):
            r = t.add_row()
            props = r._tr.get_or_add_trPr()
            props.append(OxmlElement("w:cantSplit"))
            if n == 0 and not key:
                props.append(OxmlElement("w:tblHeader"))
            for j, (c, item, width) in enumerate(zip(r.cells, row, widths)):
                c.width = Mm(width)
                c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                hdr = (not key and n == 0) or (key and j == 0)
                readonly = locked or (key and n < 7)
                fill = OxmlElement("w:shd")
                fill.set(qn("w:fill"), (ink if readonly else teal) if hdr else (
                    ("EDF1F5" if n % 2 else "F8FAFC") if readonly else ("DCF3EC" if n % 2 else "EFFAF5")))
                c._tc.get_or_add_tcPr().append(fill)
                p = c.paragraphs[0]
                p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(2.3)
                line(p, _value(item), 9.5, "FFFFFF" if hdr else ink, hdr)

    line(sec.header.paragraphs[0], "MINING CAD    /    井巷联动     +     通风补充条件      ·      "+tag["session"], 9, teal, True)
    line(sec.footer.paragraphs[0], "教学与方案复核稿      /      绿色为填写区，灰色来自封存版本。复核前不得作为施工或通风指令。", 9)
    text("01    来源与新增节点", 18, ink, True, 0)
    text("保留灰色单元格。在绿色区填写方案名称和资料出处。地表标高与依据同时填或同时留空，空缺时请勿采用模板值。")
    grid(lock(tag, doc, position) + [["方案名称", title], ["补充依据", source],
         ["地表标高 m（可选）", 150 if example else ""],
         ["地表依据", "教学 B 另设水平地表 +150 m，与 H01 同基准。非实测地形。" if example else ""]],
         [43, 220], key=True)
    text("新增节点    ·    既有节点直接引用附表编号。新点不得与原点重合，坐标按上表基准填写。", 11, teal, True, 9)
    grid([NODES, *nodes], [48, 75, 75, 65])
    book.add_page_break()
    text("02    风路与已知边界", 18, ink, True, 0)
    text("用途填“实体”或“外部”。外部计算支路只进入通风方案。风路号填不重复的正整数，端点填节点编号。")
    text("矩形断面与原轴线位置一致。上向为三维参考向量，不能平行于风路轴线。k 按本方案依据逐段填写。")
    grid([WAYS, *ways], [18, 44, 17, 26, 26, 18, 18, 27, 23, 23, 23])
    text("固定风量    ·    请明确给出至少一条支路的正向流量，外部支路也需给出几何及 k。", 11, teal, True, 10)
    grid([FIXED, *fixed], [27, 78, 158])
    text("试算要求端点闭合，去掉固定风量支路后其余网络仍连通。独立试算不代表已在 Ventsim 中按 F5。", pad=9)
    text("只读取六张表中的静态文字。请接受或拒绝全部修订后另存为 .docx，勿合并单元格、插入公式或改动灰色内容。")
    book.add_page_break()
    text("03    原模型对照表", 18, ink, True, 0)
    text("井巷和节点编号按原联用版本列出。需要改动原模型时，请在工作台另建方案并重新导出本表。")
    old, points = reference(doc)
    grid(old, [29, 68, 34, 34, 31, 31, 36], locked=True)
    text("原节点    ·    编号在全部表格中保持一致。", 11, ink, True, 7)
    grid(points, [48, 75, 75, 65], locked=True)
    book.core_properties.title = "通风补充条件 · "+tag["session"]
    book.core_properties.author = "矿山模型工作台"
    book.save(path)


def _tables(data):
    """No unzip to disk, no Office or document execution, no cached formula values."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        RS._zip_guard(z)
        need(sum(i.file_size for i in z.infolist()) <= 16 * RS.MIB, "补充表解压后超过 16 MiB。")
        for member in z.namelist():
            if member.lower().endswith(".rels"):
                rels = RS._xml(z, member)
                need(all(r.get("TargetMode", "Internal").lower() == "internal"
                         and not re.match(r"^(?:[a-z]+:|//|\\)", r.get("Target", ""), re.I) for r in rels),
                     "请删除 Word 补充表中的外部关系和超链接。")
            need(not member.lower().startswith(("word/embeddings/", "word/activex/")),
                 "请移除 Word 补充表中的嵌入对象。")
        root = RS._xml(z, "word/document.xml")
    w = RS._namespace(root, "w", "document")
    banned = {"ins", "del", "moveFrom", "moveTo", "delText", "cellIns", "cellDel", "cellMerge", "fldSimple",
              "fldChar", "instrText", "vanish", "webHidden", "sdt", "altChunk", "vMerge", "hMerge", "gridSpan",
              "gridBefore", "gridAfter", "txbxContent", "drawing", "object", "pict", "hyperlink",
              "customXml", "AlternateContent", "sym", "commentReference", "numPr",
              "noBreakHyphen", "softHyphen", "ptab", "footnoteReference", "endnoteReference",
              "ruby", "strike", "dstrike", "specVanish", "bdo", "dir"}
    need(not any(e.tag.split("}")[-1] in banned or e.tag.endswith("Change") for e in root.iter()),
         "补充表仅接受普通文字。请处理修订、合并、隐藏、域、批注或图形。")
    body = root.find(w+"body")
    tables = [] if body is None else body.findall(w+"tbl")
    need(len(tables) == len(list(root.iter(w+"tbl"))) == 6, "应有六张独立表格，请保留对照表及原表顺序。")
    result = []
    for idx, t in enumerate(tables, 1):
        rows = []
        need(len(t.findall(w+"tr")) <= 252, f"表 {idx} 行数超过限制。")
        for n, row in enumerate(t.findall(w+"tr"), 1):
            values = []
            for cell in row.findall(w+"tc"):
                ps = cell.findall(w+"p")
                need(len(ps) == 1 and not any(e.tag in {w+"br", w+"tab", w+"cr"} for e in cell.iter()),
                     f"表 {idx} 第 {n} 行请使用单行文字。")
                value = "".join(x.text or "" for x in ps[0].iter(w+"t")).strip()
                need(len(value) <= 768 and all(ch.isprintable() for ch in value),
                     f"表 {idx} 第 {n} 行含特殊字符或文字过长。")
                values.append(value)
            rows.append(values)
        result.append(rows)
    return result


def _entries(rows, headers, table):
    need(rows and rows[0] == headers, f"请还原表 {table} 的表头和列顺序。")
    for n, r in enumerate(rows[1:], 2):
        loc = f"表 {table} 第 {n} 行"
        need(len(r) == len(headers), f"{loc} 列数不匹配。")
        if not any(r):
            continue
        for title, word in zip(headers, r):
            need(word and not word.startswith("="), f"{loc} 缺少静态值“{title}”。")
        yield loc, r


def _num(value, loc, *, integer=False):
    pattern = r"[1-9][0-9]{0,9}" if integer else r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
    need(len(value) <= 32 and re.fullmatch(pattern, value), f"{loc} 的数值“{value[:36]}”格式不正确。")
    x = int(value) if integer else float(value)
    need(math.isfinite(x), f"{loc} 不是有限数值。")
    return x


def parse(data, tag, doc, position):
    try:
        meta, nodes, ways, fixed, old, points = _tables(data)
    except (zipfile.BadZipFile, EOFError, ET.ParseError, KeyError, RuntimeError, NotImplementedError) as exc:
        raise ValueError("无法读取补充表，请另存为完整的 Word .docx。") from exc
    need(len(meta) == 11 and meta[:7] == lock(tag, doc, position) and (old, points) == reference(doc),
         "来源会话、版本、定位或对照表不一致。请从本版重新取表。")
    need(all(len(r) == 2 and r[0] == k and 0 < len(r[1]) <= m and not r[1].startswith("=")
             for r, k, m in zip(meta[7:], ("方案名称", "补充依据"), (80, 420))),
         "请填写方案名称（80 字以内）与补充依据（420 字以内）。")
    need(all(len(r) == 2 and r[0] == k and len(r[1]) <= 420 and not r[1].startswith("=")
             for r, k in zip(meta[9:], ("地表标高 m（可选）", "地表依据")))
         and bool(meta[9][1]) == bool(meta[10][1]), "地表标高须与依据同时提供或同时留空。")
    surface = _num(meta[9][1], "地表标高") if meta[9][1] else None
    extra, links, bounds = [], [], []
    for loc, (name, *coords) in _entries(nodes, NODES, 2):
        extra.append(dict(id=name, **{k: _num(x, loc) for k, x in zip("xyz", coords)}))
    for loc, (i, name, role, start, end, width, height, k, *up) in _entries(ways, WAYS, 3):
        need(role in ("实体", "外部"), f"{loc} 的用途仅可填实体或外部。")
        entry = {"id": _num(i, loc, integer=True), "name": name, "from": start, "to": end,
                 "width": _num(width, loc), "height": _num(height, loc), "k": _num(k, loc)}
        links.append(dict(edge=entry, role="physical" if role == "实体" else "external",
                          up=[_num(x, loc) for x in up], row=loc))
    for loc, (i, q, source) in _entries(fixed, FIXED, 4):
        bounds.append(dict(id=_num(i, loc, integer=True), fixed_flow_m3s=_num(q, loc), source=source, row=loc))
    need(bounds, "表 4 缺少明确的固定风量及依据。")
    return dict(schema=FORMAT, name=meta[7][1], evidence=meta[8][1], surface_elevation_m=surface,
                surface_source=meta[10][1], nodes=extra, ways=links, bounds=bounds)
