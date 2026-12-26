"""Editable, traceable general description for an independently rebuilt study package."""
from __future__ import annotations

import argparse
import csv
import io
import math
import re
from collections import defaultdict
from pathlib import Path

import design_project as project
from design_project import require
from design_inputs import title


def fmt(value, digits=2):
    if value is None:
        return "待核"
    require(math.isfinite(value), "遇到非有限数值")
    if 0 < abs(value) < 10 ** -digits:
        return f"{value:.4g}"
    return f"{value:,.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:,.0f}"


def pct(value):
    return fmt(value * 100, 4) + "%" if value is not None else "待核"


def words(v):
    text = str(v)
    # Never silently change a source value to hide a local path.
    require(not re.search(r"(?i)[a-z]:[\\/]|\\\\|file:/|(?:^|[\s（])/[^\s/]+/|[\w.+-]+@[\w.-]+\.\w+", text),
            "输出字段含路径或邮箱，请先核实资料披露范围并重新制包")
    return text


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class Book:
    def __init__(self, name, stage):
        from docx import Document
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Mm, Pt, RGBColor
        self.doc = doc = Document()
        doc.core_properties.title = words(name) + "初步设计工作稿"
        doc.core_properties.author = ""
        doc.core_properties.comments = ""
        sec = doc.sections[0]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.left_margin = sec.right_margin = Mm(23)
        sec.top_margin = sec.bottom_margin = Mm(21)
        for key, size, cn, gap, after, line in [
            ("Normal", 12, "宋体", 0, 6, 19), ("Title", 18, "黑体", 0, 6, 26),
            ("Heading 1", 15, "黑体", 12, 6, 22), ("Heading 2", 13, "黑体", 8, 4, 19),
            ("表内", 10.5, "宋体", 1.5, 1.5, 15), ("依据", 10.5, "宋体", 3, 4, 16),
            ("Header", 10, "宋体", 0, 0, 15), ("Footer", 10, "宋体", 0, 0, 15)
        ]:
            st = doc.styles[key] if key in doc.styles else doc.styles.add_style(key, 1)
            st.font.name, st.font.size = "Times New Roman", Pt(size)
            fonts = st.element.rPr.rFonts
            for attr in list(fonts.attrib):
                if "theme" in attr.lower():
                    del fonts.attrib[attr]
            fonts.set(qn("w:eastAsia"), cn)
            st.font.color.rgb = RGBColor.from_string("425462" if key in ("依据", "Header", "Footer") else "000000")
            st.font.bold = cn == "黑体"
            pf = st.paragraph_format
            pf.space_before, pf.space_after, pf.line_spacing = Pt(gap), Pt(after), Pt(line)
            pf.keep_with_next, pf.widow_control = cn == "黑体", True
            for node in st.element.xpath("./w:pPr/w:pBdr"):
                node.getparent().remove(node)
        top = sec.header.paragraphs[0]
        top.text = stage + "　　" + words(name)
        foot = sec.footer.paragraphs[0]
        foot.alignment = 1
        foot.add_run("总说明　　第 ")
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        foot._p.append(field)
        foot.add_run(" 页")
        doc.add_paragraph("矿山初步设计工作稿　总说明", "Title").alignment = 1

    def p(self, text, style="Normal"):
        return self.doc.add_paragraph(words(text), style)

    def h(self, text):
        self.p(text, "Heading 1")

    def table(self, caption, columns, widths, data, numeric=()):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Mm
        self.p(caption, "依据").paragraph_format.keep_with_next = True
        table = self.doc.add_table(rows=0, cols=len(widths))
        table.autofit = False
        for col, width in zip(table.columns, widths):
            col.width = Mm(164 * width / sum(widths))
        b = OxmlElement("w:tblBorders")
        for side in ("top", "left", "right", "bottom", "insideH", "insideV"):
            x = OxmlElement(f"w:{side}")
            for k, v in (("val", "single"), ("sz", "5"), ("color", "D9D9D9")):
                x.set(qn("w:" + k), v)
            b.append(x)
        table._tbl.tblPr.append(b)
        for i, values in enumerate([columns.split(), *data]):
            row = table.add_row()
            require(len(values) == len(widths), "表列数不符")
            props = row._tr.get_or_add_trPr()
            if i == 0:
                props.append(OxmlElement("w:tblHeader"))
            if max(len(str(v)) for v in values) < 130:
                props.append(OxmlElement("w:cantSplit"))
            for j, (cell, value) in enumerate(zip(row.cells, values)):
                cell.width = table.columns[j].width
                par = cell.paragraphs[0]
                par.style = "表内"
                par.alignment = 2 if j in numeric else 0
                par.paragraph_format.keep_with_next = i == 0
                par.add_run(words(value)).bold = i == 0
                if i == 0:
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:fill"), "E5EDF2")
                    cell._tc.get_or_add_tcPr().append(shade)


def render(root, data):
    load = project.design.load
    plan = root / project.PLAN
    d = load(plan / "design.json")
    audit = load(plan / "audit.json")
    geo = load(plan / "geometry/geometry.json")
    calc = load(plan / "parts/calc.json")
    cap = load(plan / "capacity/capacity.json")
    grid = load(root / project.GRID / "记录.json")
    b, site, prod = d["basis"], d["site"], d["production"]
    m, gm, cm = calc["metrics"], geo["metrics"], cap["metrics"]
    orig, adjusted = calc["schedule"], cap["scenario"]
    mode = project.MODES[d["mode"]]
    surface = d["mode"] == "open"
    require(data["status"] == audit["status"] == "study" and data["name"] == d["name"]
            and grid["count"] == len(d["blocks"]), "方案、资料或原块状态不符")
    require(prod == calc["production"] and len(orig) == m["years"] == len(cap["baseline"]),
            "年表或生产条件不一致")
    for schedule in [orig] + ([adjusted] if adjusted else []):
        for field in ("ore_t", "waste_t", "mixed_t", "excluded_t", "mixed_contained_t"):
            require(math.isclose(math.fsum(x[field] for x in schedule), m[field],
                                 abs_tol=1e-6, rel_tol=2e-9), "年度合计不符 " + field)
    source = rows(plan / "资料清单.csv")
    locations = {x["字段"]: x["资料号"] + " " + x["定位"] for x in rows(plan / "字段出处.csv")}

    def cite(key):
        return locations.get(key, key)

    def given(key):
        a, k = key.split(".")
        v = d.get(a, {}).get(k)
        return str(v).strip().rstrip("。") + "。" if v else "待补。"

    def f(key):
        return fmt(m[key])

    stage = "虚构教学示例，禁止用于实际工程" if data["teaching"] else "内部方案复核，未经审定"
    book = Book(d["name"], stage)
    p, h, table = book.p, book.h, book.table
    p(f'{d["name"]}　{mode}开采　{site.get("revision", "版本待核")}', "Heading 2").alignment = 1
    full = m["coverage_complete"] and m["measured_complete"]
    p(f'{stage}。按{b.get("component","组分待核")} 品位及第 3 节筛选条件，'
      f'{"本次计量范围" if full else "仅已覆盖部分"}的入选原矿为 {f("ore_t")} t，'
      f'采出混合矿为 {f("mixed_t")} t。按给定年产量分配，原计划列 {len(orig)} 个生产年（表 3、表 5a）。'
      '本稿用于核对方案与缺项，不能据此签批、施工或认定储量。')
    gaps = [a for a in cap["baseline"] if max(a.get("fleet_gap_t") or 0, a.get("plant_gap_t") or 0) > 1e-6]
    if gaps:
        a = gaps[0]
        issues = "、".join(f"{label}缺口 {fmt(a[key])} t" for label, key in
                          [("运输", "fleet_gap_t"), ("加工", "plant_gap_t")] if (a[key] or 0) > 1e-6)
        p(f'原计划有 {len(gaps)} 个年份超过给定能力。第 {a["year"]} 年首先出现{issues}。详见第 5 节。')
    systems = root / project.SYSTEMS / "systems.json"
    sys = load(systems) if systems.exists() else None
    if sys:
        pending = sum(a["pending"] for a in sys["overview"])
        if pending:
            p(f'配套工况有 {pending} 条待补记录。应先补齐第 6 节列出的条件，再判断配套能力。')
        elif not surface:
            count = sum(a["mismatch"] for a in sys["overview"])
            if count:
                p(f'配套工况有 {count} 条收支不闭合记录。请按第 6 节对应工况核实流量和方向。')
    h("1　编制依据与范围")
    p(f'设计条件日期为 {site.get("asof","待核")}，地质模型日期为 {b.get("model_date","待核")}。'
      f'矿种为{b.get("mineral","待核")}。{given("site.permit")}')
    kinds = {**project.ROLES, "support": "仅作索引"}
    table("表 1　方案资料清单。摘要取 SHA-256 前 12 位，完整值见 03_方案的资料清单。",
          "资料号 用途 文件名 摘要", [18, 27, 84, 35],
          [(x["资料号"], kinds[x["用途"]], x["来源文件"], x["SHA-256"][:12]) for x in source])
    p("正文引用资料号及原文定位。T、R、C 依次表示表、行、列。原文单位与换算见 03_方案的字段出处表。"
      "图表取数默认以该方案目录为起点。各项独立舍入，合计按未舍入值计算。", "依据")
    p(f'平面采用{d["crs"]}，高程采用{d["z_datum"]}。按东、北顺序给出 {len(d["boundary"])} 个界址点，'
      f'平面面积 {fmt(audit["verified"].get("area_m2"))} m²，标高范围 {fmt(d["zmin"])}～{fmt(d["zmax"])} m'
      f'（{cite("boundary.0.0")} 起，范围见图 P01）。')
    h("2　矿床地质与资源基础")
    p(f'{given("basis.geology")}{given("basis.exploration")}（{cite("basis.geology")}，{cite("basis.exploration")}）')
    p(f'模型范围按原件表述为“{given("basis.model_scope").rstrip("。")}”。品位及密度口径为'
      f'“{given("basis.grade_basis").rstrip("。")}”。')
    keys = ["model_ore_t", "model_grade_pct", "model_waste_t"]
    table("表 2　全模型对照。复算量按未裁切的原块汇总，取自 audit.json 的核对结果。",
          "全模型指标 单位 原件 复算 原件定位", [33, 14, 32, 32, 53],
          [(label, unit, fmt(b.get(k), 4), fmt(audit["verified"].get(k), 4), cite("basis." + k))
           for k, label, unit in zip(keys, ["原矿", "原矿品位", "废石"], ["t", "%", "t"])], (2, 3))
    p(f'04_原块的质心记录含 {grid["count"]} 块，品位列为 {grid["grade"]}。'
      '原块保留完整尺寸，界内工程量另按切块计算。质心文本还需在 3DMine 导入并回导逐格核对。')
    drill = plan / "drilling/model.json"
    if drill.exists():
        r = load(drill)
        z, check = r["metrics"], r["validation"]["overall"]
        p(f'钻孔模型采用距离反比法，幂次 {fmt(r["search"]["power"])}，搜索半径 {fmt(r["search"]["radius_m"])} m。'
          f'{r["holes"]} 孔形成 {r["composites"]} 个组合样，未组合 {fmt(r["omitted_m"])} m。'
          f'网格共 {z["grid_blocks"]} 块，估值 {z["estimated"]} 块，未估整块 {z["unestimated"]} 块。')
        p(f'整孔留验仅预测 {check["predicted"]}/{check["targets"]} 个目标样，绝对误差均值 '
          f'{fmt(check["mae_pp"], 4)} 个百分点。留验误差只反映可预测样，需单独核查覆盖盲区、域界和组合段'
          '（drilling/model.json）。')


    h("3　开采范围与矿岩量")
    p(f'{given("site.method")}（{cite("site.method")}）')
    if surface:
        p(f'坑底标高 {fmt(gm["floor_z"])} m，顶界标高 {fmt(gm["top_z"])} m。'
          f'共 {gm["benches"]} 个台阶，台阶高 {fmt(gm["height_m"])} m，平台宽 {fmt(gm["berm_m"])} m，'
          f'坡面角 {fmt(gm["face_deg"])}°。理想坑体 {fmt(gm["pit_volume_m3"])} m³。'
          + (f'受地形与顶界限制，切方为 {fmt(gm["terrain_cut_m3"])} m³。'
             if gm.get("terrain_cut_m3") is not None else "未提供地形切方，仅按理想坑体复核。"))
    else:
        p(f'采场按 {gm["stope_count"]} 个直棱柱计算，体积合计 {fmt(gm["stope_volume_m3"])} m³。'
          f'各水平标高为 {"、".join(map(fmt,gm["levels"]))} m。采场与井巷分别计量，未扣交叠。')
    p(f'几何目标 {f("target_m3")} m³，原始交量 {f("raw_total_m3")} m³，计量体积 {f("total_m3")} m³。'
      + ('在计算容差内覆盖目标。' if full else f'计量覆盖缺口 {f("gap_m3")} m³，以下仅列已覆盖量。')
      + '交量按块内密度和品位均匀折算，几何覆盖不能证明资源可靠程度。')
    p(f'先按原物料分类，矿石类别限于{"、".join(prod["categories"])}，边界品位为 '
      f'{fmt(prod["cutoff_pct"],4)}%（{cite("production.cutoff_pct")}）。'
      f'类别排除 {f("excluded_category_t")} t，另有低于边界品位 {f("below_cutoff_t")} t。'
      '两项均不列入矿石或明确废石运输量。')
    levels = {a["group"]: a for a in geo["groups"]}
    groups = []
    for a in cap["groups"]:
        v = levels[a["group"]]
        groups.append([a["group"], f'{fmt(v["zmin"])}～{fmt(v["zmax"])}',
                       *(fmt(a[k]) for k in ("ore_t", "waste_t", "excluded_t", "mixed_t"))])
    groups.append(["合计", "—", f("ore_t"), f("waste_t"), f("excluded_t"), f("mixed_t")])
    table("表 3　按给定采序列示。标高与几何见 geometry/geometry.json，分量见 parts/groups.csv。",
          "分组 标高/m 入选原矿/t 明确废石/t 排除量/t 混合矿/t",
          [16, 30, 31, 31, 24, 32], groups, (1, 2, 3, 4, 5))
    p(f'入选品位 {fmt(m["grade_pct"],4)}%。按回采率 {pct(prod["recovery"])} 计算，'
      f'同品位损失 {f("loss_t")} t，回收 {f("recovered_t")} t。混入物占混合矿的 {pct(prod["dilution"])}，'
      f'故回收量除以 {pct(1-prod["dilution"])} 得采出混合矿量，其中零品位混入物 {f("dilution_t")} t。'
      f'采出品位 {fmt(m["mixed_grade_pct"],4)}%，所含组分 {f("mixed_contained_t")} t。')
    p(f'回采率与混入比例见 {cite("production.recovery")}、{cite("production.dilution")}。'
      f'按 parts/calc.json 核算，混入物另计，须排除与废石重复的可能。{given("site.mix")}', "依据")
    for warning in calc["warnings"]:
        if any(k in warning for k in ("废石块的品位", "尾差", "极小余量", "未出现以下")):
            p(warning, "依据")

    h("4　开拓运输与工程量")
    p(f'{given("site.transport")}{given("site.freight")}')
    if surface:
        road = root / project.ROAD / "road.json"
        if gm.get("road_horizontal_m") is not None:
            p(f'给定路线平距 {fmt(gm["road_horizontal_m"])} m，斜长 {fmt(gm["road_length_m"])} m，'
              f'宽 {fmt(gm["road_width_m"])} m。最大绝对纵坡 {fmt(gm["road_max_grade_pct"])}%，'
              f'给定限值 {fmt(gm["road_grade_limit_pct"])}%（geometry/geometry.json）。'
              + ('路线投影与坑顶范围相交，嵌路后需重算坑壁和矿岩量。' if gm.get("road_intersects_plan") else "路线未嵌入坑壁。"))
        if road.exists():
            rd = load(road)
            z = rd["metrics"]
            q = z["known_quantities"] or {}
            p(f'平台水平投影 {fmt(z["platform_m2"])} m²，缺测 {fmt(z["missing_m2"])} m²。'
              f'左右横坡分别为 {fmt(rd["crossfall_pct"][0])}% 和 {fmt(rd["crossfall_pct"][1])}%。'
              f'超出给定矿界投影 {fmt(z.get("mine_outside_m2"))} m²，用地界外 {fmt(z.get("land_outside_m2"))} m²。')
            segments = []
            for seg in [*rd["segments"], z]:
                val = seg["known_quantities"] or {}
                segments.append([seg.get("segment", "合计"), fmt(seg["horizontal_m"] if seg is z else seg["end_m"]-seg["start_m"]),
                                 *(fmt(val.get(k)) for k in ("cut_m3","fill_m3","common_cut_m3","additional_cut_m3"))])
            table("表 4　道路平台有测区工程量。取自 06_道路的 road.json，重复量指与坑内切方重合部分。",
                  "路段 平距/m 切方/m³ 填方/m³ 重复/m³ 新增切方/m³",
                  [16, 27, 29, 29, 29, 34], segments, (1,2,3,4,5))
            p(f'有测区新增切方 {fmt(q.get("additional_cut_m3"))} m³ 单列，不进入原矿量或经营测算。'
              '填方以自然地面为基准，未计放坡、压实与路基结构。平纵曲线、排水及通行条件另核。')
        else:
            p("道路专项待补。不能由中心线推定平台切填、与坑体重复量或用地范围。")
    else:
        p(f'主开拓长 {fmt(gm["access_length_m"])} m，平巷合计 {fmt(gm["drift_length_m"])} m。'
          f'按 {fmt(gm["width_m"])} m × {fmt(gm["height_m"])} m 参考矩形估得 {fmt(gm["reference_excavation_m3"])} m³。'
          f'中心线连通巷道 {gm["reachable_drifts"]}/{gm["drift_count"]} 条，接触采场 '
          f'{gm["connected_stopes"]}/{gm["stope_count"]} 个（geometry/geometry.json）。')
        drifts = root / project.DRIFTS / "drifts.json"
        if drifts.exists():
            dr = load(drifts)
            z = dr["metrics"]
            table("表 4　井巷分线工程量。取自 06_井巷的 drifts.json，截面积按入网断面计。",
                  "轴线 断面号 实长/m 截面积/m² 毛量/m³ 界内",
                  [32, 23, 25, 30, 31, 23],
                  [[a["route"], a["profile"], fmt(a["length_m"]), fmt(a["area_m2"], 3),
                    fmt(a["gross_m3"]), "是" if a["within_boundary"] else "否"] for a in dr["routes"]], (2,3,4))
            p(f'实际输入断面按折点接头积分，毛量 {fmt(z["gross_m3"])} m³，'
              f'与参考量相差 {fmt(z["gross_m3"]-z["original_rectangle_m3"])} m³。'
              f'异路分段相交 {z["overlap_pairs"]} 对。交汇处可能多重覆盖，不能逐对扣减。'
              '该毛量不能直接计作新增采矿量或结算净量。')
            for warning in dr["warnings"]:
                if "正体积相交" not in warning:
                    p(warning, "依据")
        else:
            p("缺少断面专项。井巷仅列参考矩形量，毛量、交叠和净量待核。")
        p("中心线或边界点接触不能证明实际贯通。支护、净空、运输、排水和风路条件需分别验证。")

    h("5　生产计划与能力校核")
    p(f'按每年 {prod["workdays"]} 天、采出混合矿 {fmt(prod["ore_per_year_t"])} t/年安排，'
      f'折合 {f("mixed_t_per_day")} t/天，总量折合满产 {fmt(m["life_y"],3)} 年。'
      f'原计划按各组混合矿份额分年。{given("site.phasing")}')
    p(f'年产量原文见 {cite("production.ore_per_year_t")}。组别按当年份额列示，生产年从第 1 年顺排。'
      '未校核工作面接续和基建先后条件。', "依据")
    show_schedule(book, orig, "表 5a　原计划，取自 parts/calc.json。")
    if cm.get("fleet_capacity_tpy") is not None:
        p(f'运输能力按单趟 {fmt(site["haul_t"])} t、每班 {site["trips"]} 趟、每天 {site["shifts"]} 班、'
          f'年工作日和 {pct(site["availability"])} 可用率计算。单台 {fmt(cm["unit_capacity_tpy"])} t/年，'
          f'{site["available_units"]} 台合计 {fmt(cm["fleet_capacity_tpy"])} t/年。'
          f'给定加工能力 {fmt(site.get("plant_capacity_tpy"))} t/年（{cite("site.haul_t")} 起）。')
    table("表 5b　原计划能力核对。运量为混合矿加明确废石，按 capacity/capacity.json 复核。",
          "年 运量/t 需用台数 运输缺口/t 加工缺口/t", [16, 39, 32, 39, 38],
          [[a["year"], fmt(a["freight_t"]), fmt(a["units"]), fmt(a["fleet_gap_t"]), fmt(a["plant_gap_t"])]
           for a in cap["baseline"]], (0,1,2,3,4))
    if cap["missing"]:
        p("待补能力条件包括" + "、".join(cap["missing"]) + "。")
    if adjusted:
        p(f'同时限制年运量和混合矿量，后者按年产量与加工能力的较小值 {fmt(cm["annual_mixed_ceiling_t"])} t/年。'
          f'按同一采序重新分摊后列 {len(adjusted)} 个生产年，首年混合矿较原计划'
          f'变动 {fmt(adjusted[0]["mixed_t"]-orig[0]["mixed_t"])} t。两套年表独立使用。')
        show_schedule(book, adjusted, "表 5c　能力约束试算，取自 capacity/capacity.json。")
    else:
        p("未形成能力约束年表，不能用原计划代替。")
    for note in cap["warnings"]:
        if "末年" in note or "尾差" in note:
            p(note, "依据")


    h("6　物料去向与配套工况")
    if "product_t" in cm:
        p(f'按给定产品产率 {pct(site["yield_rate"])} 折算，全期产品 {fmt(cm["product_t"])} t，'
          f'残余物 {fmt(cm["residue_t"])} t。{given("site.product")}')
    if "space_balance_m3" in cm:
        p(f'明确废石实方 {f("waste_m3")} m³，按松散系数 {fmt(site["swell"],4)} 折为 '
          f'{fmt(cm["loose_waste_m3"])} m³。用给定接纳量 {fmt(site["dump_m3"])} m³ 扣除全量松方，'
          f'余量 {fmt(cm["space_balance_m3"])} m³。负值表示不足。此处未抵扣回用量（capacity/capacity.json）。')
    if sys:
        ref = sys["source"]["schedule"]
        refname = {"baseline": "原计划（表 5a）", "scenario": "能力约束试算（表 5c）"}[ref]
        annual = orig if ref == "baseline" else adjusted
        require(len(annual) == len(sys["annual"]) and all(
            x["year"] == y["year"] and all(math.isclose(x[k], y[k], abs_tol=1e-6, rel_tol=2e-9)
            for k in ("mixed_t","waste_t","excluded_t")) for x,y in zip(annual, sys["annual"])), "配套年表口径不一致")
        p(f'配套采用{refname}。下表统计各工况逐年逐项的记录数，同一项可跨年重复。'
          '工况仅按填报值核算，工况名称不代表已选用的配置。')
        table("表 6a　配套异常记录数。取自 05_配套的 systems.json。",
              "工况 有缺口 不闭合 待核通路 待补", [46,29,29,32,28],
              [[a[k] for k in ("case","shortage","mismatch","paths","pending")] for a in sys["overview"]], (1,2,3,4))
        issues = defaultdict(list)
        for r in sys["rows"]:
            if r["status"] in {"有缺口","不闭合","待补","待核通路"}:
                issues[(r["case"],r["topic"],r["item"],r["unit"],r["status"])].append(r)
        if issues:
            problems = []
            for (case,topic,item,unit,status), records in issues.items():
                measured = status in {"有缺口","不闭合"}
                v = max(records, key=lambda r:r["gap"]) if measured else records[0]
                problems.append([case,topic + " " + item, status, v["year"],
                                 fmt(v["gap"]) + " " + unit if measured else "—"])
            table("表 6b　各指标最大缺口或绝对偏差及对应年。待补和待核通路列首次出现年。",
                  "工况 专题及项目 状态 年 最大值", [20,65,25,13,41], problems, (3,4))
        p("对应需求、上限和填报依据见 05_配套的逐项复算及工况出处表。年量与同时峰值分别核对。"
          "废石按松方、残余物按质量分列。回用能力不足时须重核实际排弃量。净占地合计还需与用地红线叠核。"
          + ("" if surface else "风路仅核给定流量及节点收支，风压、阻力和风机能力另核。"))
    else:
        p("配套工况待补。应明确采用的生产年表，逐年校核水量、同时负荷、处置能力和用地。"
          + ("" if surface else "地下风路需另核节点与通路。"))

    h("7　建设条件与经营测算")
    p(f'{given("site.staff")}基建期、初期工程量、施工组织、达产进度及分期资金安排需另编。'
      '道路或井巷专项未另行计价，须核实初始投资是否已包含相应费用。')
    if m["economics_complete"]:
        e = d["economics"]
        p(f'假定当年采出的混合矿全部售出，按 {fmt(e["price_yuan_t"],4)} 元/t 计价，变动成本 '
          f'{fmt(e["cost_yuan_t"],4)} 元/t。明确废石按 {fmt(e["waste_yuan_t"],4)} 元/t 单独计费。'
          f'每个生产年全额计取固定费 {fmt(e["fixed_yuan_y"])} 元，末年同额。'
          f'初始投资 {fmt(e["capex_yuan"])} 元，扣一次（{cite("economics.price_yuan_t")} 起）。')
        def costs(label, schedule, net):
            return [label, *(fmt(math.fsum(a[k] for a in schedule)/10000, 3) for k in
                             ("revenue_yuan","variable_cost_yuan","waste_cost_yuan","fixed_cost_yuan","operating_balance_yuan")),
                    fmt(net/10000, 3)]
        values = [costs("原计划", orig, m["balance_after_capex_yuan"])]
        if adjusted:
            values.append(costs("能力试算", adjusted, cm["scenario_balance_after_capex_yuan"]))
        table("表 7　全期简化收支（万元）。分别取自 parts/calc.json 和 capacity/capacity.json。",
              "年表 收入 变动费 废石费 固定费 经营差额 扣投资后",
              [22,24,24,20,20,27,27], values, (1,2,3,4,5,6))
        p("经营差额为收入减三项费用。两套年表如有年数差异，固定费随之变化。"
          "产品与残余物不另计销售收入。未计税费、建设期利息、资金时间价值及配套增量投资，不能据此判定经济可行性。")
    else:
        p("缺少" + "、".join(title("economics." + k) for k in m["economics_missing"])
          + "。保留实物量，暂不计算完整收支。")

    h("8　专业复核与补充资料")
    topics = [
        ("工程地质","basis.rock","site.rock","核实分区参数，补做" + ("边坡稳定性论证" if surface else "地压、矿柱与支护论证")),
        ("水文与排水","basis.water","site.water","查明设计水量与工况，校核排水设施"),
        ("供水、供电及通信","site.supply","site.power","补水源、负荷、接入和备用条件"),
        ("总图及排弃","site.land","site.disposal","核对占地时序、运输路径与处置场址"),
        ("环境与闭坑","basis.environment","site.closure","查明保护目标，编制复垦与闭坑工程量"),
        ("安全设施","site.safety",None,"由相应专业补充风险分析与专项设计")]
    if not surface:
        topics.insert(3, ("通风","site.ventilation",None,"核实风路、需风量、阻力与设备工况"))
    table("表 8　按地质资料和设计条件列示。补充工况只用于试算，原始条件仍需复核。",
          "专业 原始条件与缺项 下一步核查", [28,82,54],
          [[name, given(a)+(given(c) if c else ""), task] for name,a,c,task in topics])
    if audit.get("supplement"):
        p("核查表另列待补项为" + "、".join(title(k) for k in audit["supplement"]) + "。")
    p("原件摘录受文档结构影响。回查 01_核查的问题清单和原件，确认矿界、资源类别、项目阶段及适用依据。"
      "条件或模型修订后需同步复算工程量、年表、工况和费用，明确版次后再送各专业复核。")

    h("9　图件索引与版本")
    index = plan / "图册目录.json"
    if index.exists():
        sheets = []
        for page, v in enumerate(load(index),1):
            file = Path(v["sheet"])
            if file.parent.name == "detail":
                code = "M" + file.stem.split("-")[0]
            elif file.parent.name == "planes":
                code = file.stem
            else:
                code = {"plan":"P01","section":"A–A′"}[file.stem]
            name = re.sub(r"\s+", " ", v["title"].removeprefix(file.stem)).strip()
            sheets.append([page, code, name, "复查越界" if v["overflow"] else "核图"])
        table("表 9　03_方案的方案图册页序与图内编号。图册目录用于定位，图面需另核。",
              "页序 图号 图名 复核", [18,22,98,26], sheets, (0,))
    else:
        p("本次未附图册。总平面 P01 和剖面 A–A′ 见 geometry 目录的 plan.svg 与 section.svg。")
    p(f'剖切北坐标为 {fmt(gm["section_n"],3)} m。精确坐标见 geometry/coordinates.csv，'
      '年度回放见 phases 目录。图示不代替放样资料或工程测量。')
    sources = [[r["role"], Path(r["file"]).name, r["sha256"][:12]]
               for r in data["files"] if r["role"] not in set(project.ROLES.values())]
    table("表 10　配套依据与版次。摘要取 SHA-256 前 12 位，完整记录见项目总目录的 project.json。",
          "用途 文件名 摘要", [36,85,43], sources)
    p("方案数据摘要　" + project.design.sha(plan / "design.json")[:16]
      + "　　总清单摘要　" + project.design.sha(root / "manifest.json")[:16], "依据")
    stream = io.BytesIO()
    book.doc.save(stream)
    stream.seek(0)
    return stream


def show_schedule(book, schedule, caption):
    data = []
    for a in schedule:
        data.append([a["year"], "、".join(a["groups"]), fmt(a["mixed_t"]),
                     fmt(a["mixed_grade_pct"], 4) if a["mixed_grade_pct"] is not None else "—",
                     fmt(a["waste_t"]), fmt(a["mixed_t"] + a["waste_t"])])
    book.table(caption, "年 组别 混合矿/t 品位/% 废石/t 运量/t",
               [13,33,31,23,32,32], data, (0,2,3,4,5))


def execute(config, root, out, verify=False):
    for f in (config, root, out):
        for node in [f, *f.parents]:
            project.check_path(node)
    config, root, out = config.resolve(strict=True), root.resolve(strict=True), out.resolve()
    require(out.suffix.lower() == ".docx" and not out.is_relative_to(root), "总说明须另存为成果包外的 .docx")
    require(not any((p / "manifest.json").exists() for p in out.parents), "拒绝写入其他核验包")
    require(out.is_file() if verify else not out.exists(), "核验请指定原总说明，生成请另选新文件")
    record = project.design.load(root / "manifest.json")
    require(record["status"] == "study", "仅接受 study 成果，请先处理阻断项或未完成项")
    checked = project.execute(config, root, verify=True)
    require(checked["status"] == "study", "项目同源重建未取得 study")
    data = project.design.load(root / "project.json")
    built = render(root, data)
    require(record == project.manifest(root, "study") == project.design.load(root / "manifest.json")
            and project.project_inputs(config)[2] == data["files"], "编制期间来源或成果发生变化")
    if verify:
        project.check_word(out, built)
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as stream:
            stream.write(built.getbuffer())
    return "总说明重建一致" if verify else "已生成初步设计工作稿"


def main():
    cli = argparse.ArgumentParser(description="同源重建项目并生成或核验包外的初步设计总说明")
    cli.add_argument("action", choices=("build", "verify"))
    cli.add_argument("project", type=Path)
    cli.add_argument("--package", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        print(execute(args.project, args.package, args.out, args.action == "verify"))
    except Exception as exc:
        cli.exit(2, "未完成。" + str(exc) + "\n")


if __name__ == "__main__":
    main()
