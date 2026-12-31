"""A3 pen proofs made from r14 drawing checks. Coordinates are millimetres on paper."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
AI = HERE.parent / "ai"
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills/mining-cad/scripts"))
import cad_plot as plot

NAVY, SLATE, GREEN = "#12334b", "#455f71", "#00665d"
BORDER, LIGHT, MINT, AMBER = "#bfced5", "#eff4f6", "#def2ec", "#93410f"
BLACK = "#000000"
SEQUENCE = ("OP-01", "OP-02", "UG-01", "UG-02", "UG-03", "UG-04", "RD-01", "RD-02", "RD-03", "REPORT")
LABELS = {"solid": "实线", "dash": "虚线", "dot": "点线", "axis": "点划线"}
SHAPES = {"circle": "圆点", "square": "方点", "diamond": "菱形", "cross": "十字"}
UPPER = 16
CARD = "mining-cad-print-proof/1"


def need(test, message):
    if not test:
        raise ValueError(message)


def decode(data):
    def pairs(entries):
        obj = dict(entries)
        need(len(obj) == len(entries), "JSON 字段重复。")
        return obj

    need(type(data) is bytes and len(data) <= 2 * 1024 ** 2, "请提供 2 MiB 以内的 JSON 文件。")
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=pairs,
                      parse_constant=lambda _: need(False, "数值无效。"))


def read(file):
    need(file.is_file() and file.stat().st_size <= 2 * 1024 ** 2, "请提供 2 MiB 以内的 JSON 文件。")
    with file.open("rb") as stream:
        return decode(stream.read(2 * 1024 ** 2 + 1))


def json_file(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf8")


def amount(n):
    return type(n) in (int, float) and .001 <= n <= 20 and math.isfinite(n)


def rgb(s):
    return type(s) is str and bool(re.fullmatch("#[0-9a-fA-F]{6}", s))


def rule(family):
    need(family in SEQUENCE, "未收录的图种。")
    result = read(AI / "rules" / (family + ".json"))
    need(result["sheet"] == family, "图种与参考索引不符。")
    return result


def num(n):
    return f"{n:.6f}".rstrip("0").rstrip(".")


def single(row):
    """Keep only an unambiguous stroke or marker. Never pair independent mixed values."""
    need(type(row) is dict and type(row.get("paper")) is dict, "缺少纸面数据。")
    p = row["paper"]
    if "color" not in p:
        return None, "no_stroke"
    common = {"color", "width_mm", "dash_mm", "symbol", "radius_mm"}
    if any(k in p and p[k] is None for k in common) or common.intersection(row.get("mixed", {})):
        return None, "mixed"
    col, w = p.get("color"), p.get("width_mm")
    need(rgb(col) and amount(w) and w <= 4, "画笔颜色或宽度无效。")
    dxf, multi = row.get("dxf"), row.get("dxf_mixed", {})
    need(type(dxf) is dict and type(multi) is dict, "缺少 CAD 档位数据。")
    if {"width_mm", "dash_mm"}.intersection(multi) or any(k in dxf and dxf[k] is None
                                                            for k in ("width_mm","dash_mm")):
        return None, "dxf_mixed"
    actual = dxf.get("width_mm")
    need(amount(actual) and actual in [v/100 for v in plot.WEIGHTS], "无效 CAD 线宽。")
    # The drawing check rounds paper dimensions to six places, but records the actual
    # unrounded DXF decision separately. Never print a different CAD weight at a tie.
    if round(w,6) != w or actual != plot.dxf_weight(w)/100:
        return None, "dxf_precision"
    pen = {"color": col.lower(), "width_mm": w, "cad_mm": float(actual)}
    if "radius_mm" in p:
        if "dash_mm" in p or "dash_mm" in dxf or "fill" in row.get("mixed", {}):
            return None, "mixed"
        r, name, fill = p["radius_mm"], p.get("symbol", "circle"), p.get("fill")
        need(amount(r) and name in SHAPES and (fill is None or rgb(fill)), "点标记无效。")
        if r + w / 2 > 4.2:
            return None, "large_point"
        pen.update(radius_mm=r, symbol=name, fill=fill.lower() if fill else None)
    else:
        dash = p.get("dash_mm")
        if dash is None:
            return None, "no_stroke"
        need(type(dash) is list and len(dash) <= 12 and all(map(amount, dash)), "线型节距无效。")
        steps = dxf.get("dash_mm")
        need(type(steps) is list and len(steps) <= 24 and all(map(amount, steps)), "CAD 节距无效。")
        if steps != list(plot.dxf_pattern(dash)):
            return None, "dxf_precision"
        pen["dash_mm"] = dash
    return pen, None


def mark_groups(samples):
    """A sample coincidence concerns the stroke, not the geometry or mining symbol."""
    groups = {}
    for row in samples:
        # For an odd-length PDF dash sequence use the doubled pattern exported by CAD.
        signature = (row["gray"], row["cad_mm"], plot.dxf_pattern(row.get("dash_mm", [])),
                     row.get("symbol"), row.get("radius_mm"), row.get("gray_fill"))
        groups.setdefault(signature, []).append(row)
    result = []
    for group in groups.values():
        original = {(p["color"], p["width_mm"], p.get("fill")) for p in group}
        if len(original) <= 1:
            continue
        tag = chr(ord("A") + len(result))
        for p in group:
            p["same_gray_cad"] = tag
        result.append(dict(tag=tag, keys=[p["key"] for p in group]))
    return result


def extract(doc):
    """Local text, paths, styles' labels, sheet IDs and annotations never enter a proof."""
    need(type(doc) is dict and doc.get("schema") == "mining-cad-check/1", "请选择工作台「整页 JSON」核对表。")
    need(doc.get("mono") is False, "请从彩色预览复制整页核对表，黑白表无法复原颜色。")
    family = doc.get("sheet")
    spec = rule(family)
    need(doc.get("version") == spec["version"], "核对表与制图索引的版本不同。")
    rows = doc["editable"]["layers"]
    need(type(rows) is dict and 0 < len(rows) <= 512, "缺少有效图层。")
    missing = Counter()
    samples = []
    for key in sorted(rows):
        # Validated names and labels are taken from the distributed catalogue only.
        if key not in spec["layer_keys"] or key not in spec["labels"]:
            missing["unknown_key"] += 1
            continue
        value, reason = single(rows[key])
        if not value:
            missing[reason] += 1
            continue
        layer = plot.layer_name(key)
        gray = plot.style_color(value["color"], True, layer)
        sample = dict(key=layer, label=spec["labels"][layer], gray=gray, **value)
        if value.get("fill"):
            sample["gray_fill"] = plot.style_color(value["fill"], True, layer, True)
        samples.append(sample)
    need(samples, "没有可单独试印的画笔。请检查图层和多值属性。")
    samples.sort(key=lambda p: (p["key"].startswith(("SCALE", "TABLE", "GRID")), p["key"]))
    return dict(sheet=family, title=spec["label"], samples=samples,
                skipped=dict(sorted(missing.items())), inspected=len(rows), same_gray_cad=mark_groups(samples))


class Page:
    def __init__(self, code, title):
        self.sheet = dict(code=code, title=title, ops=[])
        self.ops = self.sheet["ops"]
        self.box(30, 10, 380, 277, line=NAVY, w=.5)
        self.box(38, 18, 2, 18, GREEN)
        self.txt(44, 22, "矿山工作台    /    A3 试笔", 3.4, GREEN, True)
        self.txt(44, 33.4, title, 7.2, NAVY, True, limit=212)
        self.txt(402, 22.5, code, 4.4, NAVY, True, "end")
        self.txt(402, 33.2, "420 × 297 mm     /     原大打印     /     纸面 1∶1", 3.5, SLATE, False, "end")
        self.line(38, 41, 402, 41, .35, NAVY)

    def path(self, xy, w=.18, col=BORDER, layer="CARD_RULE", dash=(), closed=False, fill=None):
        self.ops.append(dict(type="path", xy=xy, width=w, color=col, layer=layer,
                             dash=list(dash), closed=closed, fill=fill))

    def line(self, x, y, a, b, w=.18, col=BORDER, layer="CARD_RULE", dash=()):
        self.path([(x, y), (a, b)], w, col, layer, dash)

    def box(self, x, y, width, height, fill=None, line=None, w=.18, layer="CARD_FIELD"):
        self.path([(x, y), (x+width, y), (x+width, y+height), (x, y+height)],
                  w, line, layer, closed=True, fill=fill)

    def txt(self, x, y, value, size=3.5, col=NAVY, bold=False, align="start", limit=None):
        plot.require_plot_glyphs(value, "试笔页")
        width = plot.text_width(value, size, bold)
        left = x - width * {"start": 0, "end": 1, "middle": .5}[align]
        need(left >= 31 and left+width <= 409 and 12 <= y <= 285 and (limit is None or width <= limit),
             "试笔页排版越界，请核实模板。")
        self.ops.append(dict(type="text", x=x, y=y, value=value, size=size, bold=bold, align=align,
                             color=col, layer="CARD_TEXT"))

    def pen(self, pen, x, y, end, layer, gray=False):
        col = pen["gray"] if gray else pen["color"]
        width = pen["width_mm"]
        if "radius_mm" in pen:
            fill = pen.get("gray_fill" if gray else "fill")
            self.ops.append(dict(type="circle", x=(x+end)/2, y=y, radius=pen["radius_mm"],
                                 symbol=pen["symbol"], color=col, width=width, fill=fill, layer=layer))
        else:
            self.line(x, y, end, y, width, col, layer, pen["dash_mm"])

    def section(self, x, y, title):
        self.txt(x, y, title, 4.6, NAVY, True)

    def finish(self, note, why, page, total):
        self.line(38, 263, 402, 263, .35, NAVY)
        self.txt(38, 271, note, 3.5, GREEN, True, limit=316)
        self.txt(38, 279, why, 3.35, SLATE, limit=316)
        self.txt(402, 277.5, f"{page:02d}    /    {total:02d}", 5.5, NAVY, True, "end")
        return self.sheet


def calibration(total):
    spec = rule("RD-02")
    params = {r["id"]: r.get("parameters", {}) for r in spec["rules"]}
    series = params["road-pens"]["series"]
    minimum = params["road-clear"]["minimum_clearance"]
    dash = spec["output_pens"]["dash_mm"]
    need(len(series) == 9 and minimum == .7, "道路参考参数已变，请复核样张。")
    p = Page("P-01", "打印校准")
    p.section(38, 53, "01   比例尺核对")
    p.txt(38, 60, "沿两个方向量取 0 和 100 的刻度中心，单位 mm。", 3.45, SLATE)
    p.line(52, 74, 152, 74, .25, BLACK, "RULER_X")
    p.line(52, 74, 52, 174, .25, BLACK, "RULER_Y")
    for i in range(101):
        h = 5 if i % 10 == 0 else 3 if i % 5 == 0 else 1.4
        stroke = .25 if i % 10 == 0 else .13
        p.line(52+i, 74, 52+i, 74+h, stroke, BLACK, "TICK_X")
        p.line(52, 74+i, 52+h, 74+i, stroke, BLACK, "TICK_Y")
        if i % 10 == 0:
            p.txt(52+i, 71.4, str(i), 3.15, BLACK, False, "middle")
            p.txt(48, 75.2+i, str(i), 3.15, BLACK, False, "end")
    p.line(152, 79, 152, 174, .18, BORDER, dash=(2, 2))
    p.line(57, 174, 152, 174, .18, BORDER, dash=(2, 2))
    p.txt(65, 97, "实测记录", 4.25, GREEN, True)
    for i, field in enumerate(["横向", "竖向"]):
        y = 111+i*14
        p.txt(65, y, field, 3.8)
        p.line(78, y+.5, 121, y+.5, .18, SLATE)
        p.txt(125, y, "mm", 3.5, SLATE)
    p.txt(65, 141, "打印机 / 纸张", 3.45, SLATE)
    p.line(65, 152, 139, 152, .18, SLATE)
    p.txt(65, 164, "标尺不准时先查缩放和打印边距。", 3.4, NAVY)
    p.section(174, 53, "02   道路图线宽度")
    p.txt(402, 53, "GB 50162-92   2.4.1    /    mm", 3.45, SLATE, False, "end")
    p.box(174, 58, 228, 9.5, LIGHT)
    for x, title in [(178, "笔宽"), (211, "黑色"), (272, "青色"), (334, "工作台编辑档位")]:
        p.txt(x, 64.5, title, 3.45, NAVY, True)
    choices = read(AI / "checks/RD-02.json")["editable"]["values"]["width"]
    for j, w in enumerate(series):
        y = 74 + j*11.8
        p.txt(178, y+1.25, f"{w:.2f}", 3.7, NAVY, True)
        p.line(211, y, 261, y, w, BLACK, f"W_BLACK_{j+1}")
        p.line(272, y, 322, y, w, GREEN, f"W_TEAL_{j+1}")
        selectable = round(100*w) in choices
        p.txt(334, y+1.25, "可选" if selectable else "仅供比对", 3.45, GREEN if selectable else SLATE)
        p.line(174, y+5.9, 402, y+5.9)
    p.txt(174, 181, "九档集中展示便于试印。单张道路图按用途和复杂程度选用。", 3.4, SLATE)
    p.line(38, 188, 402, 188, .2)
    p.section(38, 200, "03   两实线边缘净距")
    p.txt(38, 208, "各线宽 0.35 mm。按边缘量，不量中心距。", 3.35, SLATE)
    for i, gap in enumerate([.5, minimum, 1.]):
        y, centers = 219+i*13, gap+.35
        p.txt(38, y+1.2, f"{gap:.2f}", 3.6, NAVY, True)
        for offset in (-.5, .5):
            p.line(59, y+centers*offset, 117, y+centers*offset, .35, BLACK, f"GAP_{i+1}")
        label = ["低于参考值", "条文下限", "对照样"][i]
        p.txt(126, y+1.2, label, 3.5, [AMBER, GREEN, SLATE][i], i == 1)
    p.txt(38, 256, "道路图线按第 2.4.6 条核查，首行是反例。", 3.35, SLATE)
    p.section(174, 200, "04   工作台线型")
    p.txt(402, 200, "交替列示着墨长度和间隔    /    mm", 3.4, SLATE, False, "end")
    for i, (name, title) in enumerate(LABELS.items()):
        y = 211 + i*12
        pat = dash[name]
        p.txt(174, y+1.25, title, 3.55, NAVY, True)
        p.line(205, y, 329, y, .35, GREEN, "DASH_" + name.upper(), pat)
        p.txt(339, y+1.25, " / ".join(map(num, pat)) if pat else "连续", 3.4, SLATE)
    return p.finish("打印选择 A3 横向、实际大小或 100%。关闭适合纸张和自动缩放。先量标尺，再核对笔宽与净距。",
                    "第 04 区展示软件节距，具体画法另核专业要求。PDF 与 CAD 请用相同纸张和输出设备比较。", 1, total)


def example_data():
    """Exercise working appearance code on a synthetic page, without project handles."""
    sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "skills/3dmine-control/scripts")]
    from test_cad_assess import cad, cad_vent, example, mine_state, review, ink, road
    page = cad_vent.vent_sheet(example(), 1)
    cases = []
    for mode in (None, False, True):
        cfg = {} if mode is None else dict(legend=dict(items=dict(
            VENT_DOOR=dict(color="#5b2178", dash="solid", width=70, sync=mode))))
        doc = review(page, **cfg)["editable"]
        row = {"sync": mode}
        for name, obj in [("drawing", doc["layers"]["VENT_DOOR"]),
                          ("legend", doc["legend"]["items"]["VENT_DOOR"])]:
            pen, reason = single(obj)
            need(not reason, "示例风门存在多种画笔。")
            row[name] = dict(pen, gray=plot.style_color(pen["color"], True, "VENT_DOOR"))
        cases.append(row)
    points = []
    shape = cad.normal_sheet(mine_state(), 1)
    for key in SHAPES:
        config = {"symbol": key, "point": 120, "color": "#124878", "fill": "#c5f3ee"}
        doc = review(shape, layers={"SECTION_POINT": config})["editable"]
        pen, reason = single(doc["layers"]["SECTION_POINT"])
        need(not reason and pen["symbol"] == key, "示例点符号未能复核。")
        points.append(pen)
    frames = []
    cross = cad.cross_sheet(road(), "合成路线", "a"*64, 1, series=True)
    for border in ("single", "double", "corner"):
        layer = ink.apply(cross, dict(frame=dict(border=border, color="#156c69", width=50)))
        crop = []
        for op in layer["ops"]:
            if op["layer"] != "FRAME" or op["type"] != "path" or not op.get("color"):
                continue
            if (30, 10) in op["xy"] or (28, 8) in op["xy"]:
                if op["closed"]:
                    x, y = op["xy"][0]
                    coords = [(66, y), (x, y), (x, 26)]
                else:
                    coords = op["xy"]
                crop.append(dict(color=op["color"], width_mm=op["width"],
                                 corner_mm=[[x-30, y-10] for x, y in coords]))
        need(len(crop) == (1 if border == "single" else 2), "图框示例有变化。")
        frames.append(dict(border=border, strokes=crop))
    return dict(doors=cases, points=points, frames=frames)


def controls(total, examples):
    p = Page("P-02", "图例联动试印")
    p.section(38, 53, "01   风门画笔")
    p.txt(402, 53, "UG-04    /    VENT_DOOR    /    三次虚构试用", 3.5, SLATE, False, "end")
    p.box(38, 59, 364, 11, LIGHT)
    for x, name in [(42, "样式状态"), (111, "图例"), (174, "主图"), (250, "黑白主图"), (322, "主图笔宽    PDF / CAD")]:
        p.txt(x, 66.2, name, 3.45, NAVY, True)
    for i, (title, obj) in enumerate(zip(("原始", "只改图例", "图例同步主图"), examples["doors"])):
        key, val = obj["legend"], obj["drawing"]
        n = 83+i*27
        p.txt(42, n, title, 4.15, NAVY, True)
        p.txt(42, n+7.1, ["未指定同步", "sync = false", "sync = true"][i], 3.25, SLATE)
        for x, end, pen, kind, gray in [
            (111, 154, key, "KEY", False), (174, 232, val, "MAIN", False), (250, 301, val, "MONO", True)
        ]:
            p.pen(pen, x, n-2, end, f"DOOR_{kind}_{i+1}", gray)
            detail = pen["gray" if gray else "color"].upper()+"    "+f'{pen["width_mm"]:.2f}'
            p.txt(x, n+7.1, detail, 3.25, SLATE)
        p.txt(322, n+1.2, f'{val["width_mm"]:.2f}   /   {val["cad_mm"]:.2f} mm', 4.3, GREEN, True)
        p.line(38, n+14, 402, n+14)
    p.txt(38, 160, "棕色和紫色在此黑白模式下同色。只改颜色时请另查灰度可辨性。直线仅演示画笔，不代表正式风门图符。", 3.55, SLATE)
    p.line(38, 169, 402, 169, .35, NAVY)
    p.section(38, 181, "02   巷道断面顶点")
    p.txt(38, 189, "UG-03    /    SECTION_POINT    /    点大小 120%", 3.4, SLATE)
    p.txt(38, 206.5, "原大", 3.45, SLATE)
    p.txt(38, 229.3, "放大 5 倍", 3.45, SLATE)
    for i, obj in enumerate(examples["points"]):
        x = 78+i*34
        p.pen(obj, x-10, 205, x+10, f"POINT_{i+1}")
        large = dict(obj, radius_mm=obj["radius_mm"]*5, width_mm=obj["width_mm"]*5)
        p.pen(large, x-10, 228, x+10, f"DETAIL_{i+1}")
        p.txt(x, 245.5, SHAPES[obj["symbol"]], 3.5, GREEN, True, "middle")
    p.txt(38, 256, "原大以纸面中心为基准。放大行只用于辨形。", 3.4, SLATE)
    p.line(210, 177, 210, 256)
    p.section(220, 181, "03   道路图框左上角")
    p.txt(220, 189, "RD-02    /    FRAME    /    0.50 mm    /    原大截取", 3.4, SLATE)
    for i, obj in enumerate(examples["frames"]):
        x = 232+i*60
        for j, line in enumerate(obj["strokes"]):
            p.path([(x+a, 207+b) for a, b in line["corner_mm"]],
                   line["width_mm"], line["color"], f"FRAME_{i+1}_{j+1}")
        p.txt(x+16, 237, ["单线", "双线", "角标"][i], 3.65, GREEN, True, "middle")
    p.txt(220, 256, "外侧线属样式装饰，正式图框与会签栏请查项目要求。", 3.4, SLATE)
    return p.finish("图例、图层、图框分别试用及保存。启用图例同步后，查看逐页影响，再核对主图实际画笔。",
                    "本页数据来自虚构样图。CAD 列取 DXF 线宽档位，最终纸面受打印样式和设备影响。", 2, total)



def ink_label(item):
    if "symbol" in item:
        return SHAPES[item["symbol"]]
    dash = item["dash_mm"]
    return {(): "实线", (3, 1.5): "虚线", (.5, 1.2): "点线",
            (6, 1.5, 1, 1.5): "点划线"}.get(tuple(dash), "自定义线型")


def number_mm(n):
    return f"{n:.6f}".rstrip("0") if round(n,2) != n else f"{n:.2f}"


def swatch(spec, rows, page, total, local, start):
    family = spec["sheet"]
    count = len(spec["samples"])
    note = ("本机核对表" if local else "虚构教学页") + f"    /    {start+1}–{start+len(rows)} 项，共 {count} 项"
    p = Page(f"P-{page:02d}    /    {family}", spec["title"]+"   画笔样张")
    p.txt(38, 49.5, note, 3.65, GREEN, True)
    p.txt(402, 49.5, "PDF 按纸面值绘制，CAD 按 DXF 线宽档位显示    /    单位 mm", 3.35, SLATE, False, "end")
    p.box(38, 55, 364, 11, LIGHT)
    captions = [(42, "图层名称"), (96, "图层键"), (162, "原色"), (216, "工作台黑白"),
                (267, "线型 / 点形"), (301, "色号"), (350, "PDF"), (372, "CAD"), (393, "组")]
    for x, name in captions:
        p.txt(x, 62.25, name, 3.45, NAVY, True)
    step = min(16., 175.2 / len(rows))
    for i, item in enumerate(rows):
        y = 66+(i+.5)*step
        label, layer = item["label"], item["key"]
        p.txt(42, y+1.3, label, 3.55, NAVY, True, limit=52)
        p.txt(96, y+1.22, layer, 3.1, SLATE, limit=63)
        # White strokes stay white. Thin grey corner ticks frame the sample, not the stroke itself.
        for j, (x, end) in enumerate(((162, 204), (216, 257))):
            for edge in (x, end):
                p.line(edge, y+2.55, edge, y+3.35, .13, BORDER)
            p.pen(item, x, y, end, ("M_" if j else "C_")+layer, bool(j))
        p.txt(267, y+1.2, ink_label(item), 3.25, SLATE)
        p.txt(301, y+1.2, item["color"].upper(), 3.3, NAVY)
        changed = item["width_mm"] != item["cad_mm"]
        p.txt(350, y+1.25, number_mm(item["width_mm"]), 3.55, NAVY, limit=16.5)
        p.txt(372, y+1.25, number_mm(item["cad_mm"]), 3.55,
              AMBER if changed else NAVY, changed)
        if changed:
            p.line(368.5, y-1.7, 368.5, y+1.7, .6, AMBER)
        if item.get("same_gray_cad"):
            p.txt(395, y+1.3, item["same_gray_cad"], 3.7, GREEN, True, "middle")
        p.line(38, y+step/2, 402, y+step/2)
    if len(rows) <= 5:
        p.section(42, 163, "工作台参考笔组")
        p.txt(402, 163, "试印对照    /    按用途选择    /    mm", 3.45, SLATE, False, "end")
        settings = next(i["parameters"] for i in rule("RD-02")["rules"] if i["id"] == "road-pens")
        for j, key in enumerate(("workbench", "alternative_example")):
            cy = 176 + j*13
            p.txt(42, cy+1.2, ["道路预设", "另组对照"][j], 3.6, GREEN, True)
            for index, w in enumerate(settings[key]):
                x = 103+102*index
                p.txt(x, cy+1.2, f"{w:.2f}", 3.5, NAVY)
                p.line(x+18, cy, x+86, cy, w, BLACK, "PENSET_"+str(j+1)+"_"+str(index+1))
        p.line(38, 197, 402, 197)
    if len(rows) <= 8:
        p.section(42, 208, "试印记录")
        for x, title, end in [(42, "纸张", 119), (134, "打印设备", 248), (264, "日期", 396)]:
            p.txt(x, 221, title, 3.6, SLATE)
            p.line(x+20, 221.5, end, 221.5, .18, SLATE)
        p.txt(42, 236, "需要调整的画笔", 3.6, SLATE)
        p.line(77, 236.5, 396, 236.5, .18, SLATE)
    missing = spec["skipped"]
    m = missing.get("mixed", 0)+missing.get("dxf_mixed", 0)
    z = sum(missing.values()) - m
    values = (f"核对 {spec['inspected']} 个图层，单值笔样 {count} 项。"
              f"多值或复合画笔 {m} 项，其他未试印 {z} 项。只比较描边和点样，文字、面填充与完整符号请核原图。")
    if missing.get("dxf_precision") or missing.get("dxf_mixed"):
        values += f'   跳过 CAD 多档 {missing.get("dxf_mixed",0)} 项、精度不符 {missing.get("dxf_precision",0)} 项。'
    p.txt(38, 251.8, values, 3.4, SLATE, limit=364)
    return p.finish("棕色短线表示笔宽换档。同一图种内字母相同，表示不同原笔在黑白 CAD 中笔样相同，仍需分辨图符和位置。",
                    "给 AI 图种、图层键和可改字段。另核图例同步、白色笔画、线型交接和实际打印效果。", page, total)


def compose(doc=None):
    details = [extract(doc)] if doc is not None else [extract(read(AI / f"checks/{k}.json")) for k in SEQUENCE]
    chunks = [(part, offset) for part in details for offset in range(0, len(part["samples"]), UPPER)]
    total = len(chunks) + 2
    need(2 < total <= 32, "样张数量越界。")
    examples = example_data()
    book = [calibration(total), controls(total, examples)]
    for n, (part, start) in enumerate(chunks, 3):
        book.append(swatch(part, part["samples"][start:start + UPPER], n, total, doc is not None, start))
    stats = dict(schema=CARD, source="page_check" if doc is not None else "synthetic",
                 standards=rule("RD-02")["version"], units="mm", paper=[420, 297],
                 notes=["P-01 为打印标尺和道路参考样张，P-02 始终为虚构控制样例。",
                        "从第三页起仅展示可分离的纸面画笔。数据不判定工程是否合规。",
                        "同组标记只在本图种内比较原笔不同而黑白 CAD 笔样相同的情况，不比较空间位置、完整图符或线段角度。",
                        "样张为独立矢量输出。打印时请核对比例、设备设置和图层覆盖。"],
                 ruler_mm=dict(x=100, y=100), clear_gaps_mm=[.50, .70, 1.00],
                 controls=examples, sections=details)
    return book, stats


def create_files(doc=None):
    book, stats = compose(doc)
    product = {"proof.pdf": plot.pdf(book)}
    stats["pages"] = []
    for i, sheet in enumerate(book, 1):
        raw = plot.dxf(sheet)
        proof = plot.compare(raw)
        need(proof["units"] == "mm", "纸面样张单位错误。")
        name = f"P-{i:02d}.dxf"
        product[name] = raw
        stats["pages"].append(dict(page=i, code=sheet["code"], name=sheet["title"], dxf=name, **proof))
    stats["sha256"] = {k: sha256(v).hexdigest() for k, v in product.items()}
    product["proof.json"] = json_file(stats)
    return product


def main(argv=None):
    parser = argparse.ArgumentParser(description="使用本机工作台 Python 从彩色整页核对表生成 A3 画笔试样。")
    parser.add_argument("output", type=Path, help="新的输出文件夹")
    parser.add_argument("--check", type=Path, help="可选的 r14 彩色整页核对 JSON")
    args = parser.parse_args(argv)
    dest = args.output.absolute()
    need(dest.parent.is_dir() and not dest.exists() and not dest.is_symlink(), "请指定已有文件夹下的新目录名。")
    doc = None
    if args.check is not None:
        try:
            doc = read(args.check)
            extract(doc)
        except (KeyError, TypeError, AttributeError, OverflowError, RecursionError, ValueError, OSError):
            raise ValueError("未能读取相同版本的彩色整页核对表，请检查文件格式、版本、画笔参数及大小。") from None
    product = create_files(doc)
    dest.mkdir()
    for name, body in product.items():
        with (dest / name).open("xb") as f:
            f.write(body)
    print(f"已保存 {len(product)-2} 张 A3 试笔图、PDF 和样张清单。")


if __name__ == "__main__":
    main()
