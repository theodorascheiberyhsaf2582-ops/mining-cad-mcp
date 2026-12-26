"""Create new, explicitly fictional practice files. Never mix with a project automatically."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from report_chain import publish

import mine_link as L

SAMPLE = Path(__file__).resolve().parent / "linxi" / "lesson.json"
SOURCE = "8302588fec0126ae0538ca46f7cfc7d823b1d2d052dc9776b6fd110056f05150"


def _word(path, rows, scope):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    d = Document()
    for key in ("title", "subject"):
        setattr(d.core_properties, key, path.stem)
    d.core_properties.author = "矿山模型工作台"
    d.core_properties.comments = "林溪教学矿区。全部数值均为合成资料。"
    d.core_properties.last_modified_by = "矿山模型工作台"
    d.core_properties.created = d.core_properties.modified = datetime(2026, 6, 30)
    sec = d.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(21)
    sec.left_margin = sec.right_margin = Mm(18)
    for key in ("Normal", "Title", "Heading 1"):
        style = d.styles[key]
        style.font.name = "Arial"
        style.font.size = Pt({"Normal":10.5, "Title":20, "Heading 1":14}[key])
        style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.font.color.rgb = RGBColor.from_string("1A3941" if key == "Normal" else "14635A")
        style.paragraph_format.space_before = Pt(0 if key == "Normal" else 6)
        style.paragraph_format.space_after = Pt(6)
    header = sec.header.paragraphs[0]
    head = header.add_run("L I N X I      /      林溪教学矿区                                      资料演练     ·     虚构数据")
    head.font.size, head.bold = Pt(9), True
    head.font.color.rgb = RGBColor.from_string("176658")
    footer = sec.footer.paragraphs[0]
    footer.add_run("教学专用     /     方案 A1                                         矿山模型工作台     ·     ").font.size = Pt(9)
    tag = OxmlElement("w:fldSimple")
    tag.set(qn("w:instr"), "PAGE")
    footer._p.append(tag)
    for i in scope:
        item = rows[i]
        if isinstance(item, str):
            if not item.strip():
                continue
            style = "Title" if i in (1,21) else "Heading 1" if i in (3,6,8,12,16,25,27,37,42,48) else "Normal"
            p = d.add_paragraph(item, style)
            if i in (6,16,20,27,37,42,48) and i != scope.start:
                p.paragraph_format.page_break_before = True
            if i in (0,20):
                p.runs[0].bold = True
                p.runs[0].font.color.rgb = RGBColor.from_string("247C68")
            continue
        cols = len(item[0])
        widths = {12:[10,12,21,20,13,13,13,13,12,14,18,15],
                  3:([43,101,30] if item[0][0]=="项目" else [42,66,66])}.get(cols, [174/cols]*cols)
        t = d.add_table(rows=len(item), cols=cols)
        t.autofit = False
        for c,w in zip(t.columns,widths):
            c.width = Mm(w)
        for r,values in enumerate(item):
            row = t.rows[r]
            props = row._tr.get_or_add_trPr()
            props.append(OxmlElement("w:cantSplit"))
            if r == 0:
                props.append(OxmlElement("w:tblHeader"))
            for cell,value,w in zip(row.cells, values, widths):
                cell.width = Mm(w)
                shade = OxmlElement("w:shd")
                shade.set(qn("w:fill"), "1A605A" if not r else "EAF3F1" if r%2 else "F6F9F9")
                cell._tc.get_or_add_tcPr().append(shade)
                p = cell.paragraphs[0]
                fmt = p.paragraph_format
                fmt.space_before = fmt.space_after = Pt(2.5 if cols <= 6 else 2)
                fmt.line_spacing = 1.11
                run = p.add_run(value)
                run.font.size = Pt(7 if cols > 6 else 9)
                run.bold = not r
                if not r:
                    run.font.color.rgb = RGBColor.from_string("FFFFFF")
    d.save(path)


def create(work):
    raw = L.data(SAMPLE, 256 * 1024)
    L.need(L.sha(SAMPLE) == SOURCE and raw["schema"] == "mine-training-report/1", "教学资料版本不符。")
    names = ["林溪地质报告含设计条件.docx", "林溪地质报告.docx", "林溪设计条件.docx",
             "井巷断面.json", "工况.json", "摩擦系数.json"]
    def write(folder):
        for f,scope in zip(names, (range(50), range(20), range(20,50))):
            _word(folder/f, raw["report"], scope)
        for f,key in zip(names[3:], ("drifts","systems","vent_settings")):
            L.save(folder/f, raw[key])
        return names
    full, single, add, drifts, systems, vent = publish(work, "林溪教学", write)
    return dict(teaching=True, combined=full, report=single, basis=add,
                drifts=drifts, systems=systems, vent_settings=vent,
                design_sha256=raw["drifts"]["design_sha256"])
