"""Decode verified SVG pairs for A3 review drawings, in paper millimetres.

Only the SVG dialect written by design_geometry.plot is accepted. This module
does not create files or parse drawing paths supplied by a client.
"""
from __future__ import annotations

import math
import re
from xml.etree import ElementTree as ET

from mine_link import LinkError, need


_MM = 420 / 1440
_NS = "{http://www.w3.org/2000/svg}"
_MIB = 1024**2
_SIZE = {"width": "420mm", "height": "297mm", "viewBox": "0 0 1440 1018"}
_GROUP = {"font-family": "Microsoft YaHei, Noto Sans CJK SC, sans-serif", "fill": "#142f46"}
_ATTRIBUTES = {
    "text": ("x y font-size text-anchor fill font-weight", ""),
    "circle": ("cx cy r fill stroke", ""),
    "rect": ("width height fill", "x y rx stroke stroke-width"),
    "path": ("d fill", "stroke stroke-width stroke-dasharray"),
    "polygon": ("points fill", "stroke stroke-width stroke-linejoin stroke-dasharray fill-opacity"),
    "polyline": ("points fill", "stroke stroke-width stroke-linejoin stroke-dasharray fill-opacity"),
}
_FORMATS = {_NS+k: (k, set(req.split()), set((req+" "+opt).split()))
            for k, (req, opt) in _ATTRIBUTES.items()}
_INK = {
    "#EDBD78": "ORE", "#BCCEDE": "WASTE", "#E3DEE9": "UNCLASSIFIED",
    "#A33238": "SLICE", "#596D83": "BOUNDARY", "#665398": "SECTION_AXIS",
    "#137767": "TOE", "#BC6127": "CREST", "#6A4092": "CONTACT", "#177D77": "STOPE",
    "#AB601A": "DRIFT", "#8395A4": "LEVEL", "#167258": "TERRAIN", "#BB5B22": "PIT",
    "#8B6571": "CAP", "#D9E8DD": "CUT", "#CEAA85": "SLOPE", "#DCE6E8": "GRID",
    "#314D62": "LEADER", "#B5C7D0": "LABEL_BOX",
}
_NUM = r"-?(?:[0-9]{1,5}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})"
_LINE = re.compile(rf"M({_NUM}) ({_NUM}) L({_NUM}) ({_NUM})")


def _number(s, maximum=1440):
    need(len(s) <= 20 and re.fullmatch(_NUM, s), "图件数值格式不符。")
    v = float(s)
    need(0 <= v <= maximum, "图元超过 A3 图幅或参数越界。")
    return v


def _color(value, alpha=1):
    if value == "none":
        return None
    if value == "white":
        return "#FFFFFF"
    need(re.fullmatch(r"#[0-9a-fA-F]{6}", value), "图件含未知颜色。")
    if alpha == 1:
        return value.upper()
    return "#" + "".join(f"{round(255+(int(value[i:i+2],16)-255)*alpha):02X}"
                         for i in (1, 3, 5))


def _layer(tag, x, y, ink, section, *, dash=False):
    if x >= 1014 and 146 < y < 892:
        return "LEGEND" if y < 455 else "SUMMARY"
    if y <= 146 or y >= 892:
        return "TITLE" if tag == "text" else "FRAME"
    if section and 600 <= y <= 820:
        return "SECTION_TABLE"
    if 850 <= y < 880 and x < 860:
        return "SCALE"
    if not section and x >= 940 and 161 <= y < 201:
        return "NORTH"
    if tag == "text":
        if ink in ("#203749", "#233748"):
            return "BLOCK_TEXT"
        if ink == "#536C7E":
            return "GRID_TEXT"
        return "SECTION_AXIS" if ink == "#665398" else "LABEL"
    if ink == "#B53458":
        return "ROAD" if dash or tag == "circle" and not section else "ACCESS"
    return _INK.get(ink, "FRAME" if tag == "rect" else "LINEWORK")


def _rectangle(a):
    x, y = _number(a.get("x", "0")), _number(a.get("y", "0"), 1018)
    w, h = _number(a["width"]), _number(a["height"], 1018)
    r = _number(a.get("rx", "0"), 3)
    need(x+w <= 1440 and y+h <= 1018 and r <= min(w, h)/2, "矩形超幅或圆角异常。")
    if not r:
        return [(x,y), (x+w,y), (x+w,y+h), (x,y+h)]
    # Small rounded annotation masks. Four segments per quadrant.
    points = []
    for corner, (cx, cy) in enumerate(((x+w-r,y+r), (x+w-r,y+h-r),
                                        (x+r,y+h-r), (x+r,y+r))):
        for i in range(5):
            theta = (corner-1+i/4)*math.pi/2
            points.append((cx+r*math.cos(theta), cy+r*math.sin(theta)))
    return points


def _paths(tag, a):
    if tag == "rect":
        yield _rectangle(a), True
    elif tag == "path":
        # The frame and the north arrow are the only compound/arbitrary paths.
        d = a["d"]
        if d == "M24 146H1416M1014 146V892M24 892H1416":
            yield [(24,146), (1416,146)], False
            yield [(1014,146), (1014,892)], False
            yield [(24,892), (1416,892)], False
        elif d == "M945 196L952 174L959 196L952 192Z":
            yield [(945,196), (952,174), (959,196), (952,192)], True
        else:
            match = _LINE.fullmatch(d)
            need(match, "图件路径不属于工作台输出格式。")
            yield [(_number(match[i]), _number(match[i+1], 1018)) for i in (1,3)], False
    else:
        raw = a["points"]
        need(len(raw) <= 2*_MIB and raw.count(" ") < 65536, "单条图线过长。")
        points = []
        for item in raw.split(" "):
            x, sep, y = item.partition(",")
            need(sep, "图件顶点不完整。")
            points.append((_number(x), _number(y, 1018)))
        need(len(points) >= 2, "图件顶点不足。")
        yield points, tag == "polygon"


def _ops(el, section, mode):
    need(el.tag in _FORMATS and not len(el) and not (el.tail or "").strip(), "图件含不支持的图元。")
    tag, required, allowed = _FORMATS[el.tag]
    a = el.attrib
    need(required <= a.keys() <= allowed and a.get("stroke-linejoin", "round") == "round"
         and (tag == "text" or not el.text), "图元属性不完整或含外部内容。")
    source = _color(a["fill"])
    fill = _color(a["fill"], _number(a.get("fill-opacity", "1"), 1))
    if tag == "text":
        text = el.text or ""
        align = a["text-anchor"]
        size = _number(a["font-size"], 48)
        need(fill and 0 < len(text) <= 256 and all(c.isprintable() or c == "　" for c in text)
             and 8 <= size and a["font-weight"] in ("400", "700")
             and align in ("start", "middle", "end"), "图件文字或字形格式无效。")
        x, y = _number(a["x"]), _number(a["y"], 1018)
        yield dict(type=tag, layer=_layer(tag, x, y, fill, section), x=x*_MM, y=y*_MM,
                   value=text, size=size*_MM, bold=a["font-weight"] == "700",
                   align=align, color=fill)
        return
    stroke = _color(a.get("stroke", "none"))
    width = _number(a.get("stroke-width", "1"), 16)*_MM
    need((stroke or fill) and width > 0, "图元不可见或线宽无效。")
    ink = source if tag == "circle" or stroke in (None, "#FFFFFF") else stroke
    if tag == "circle":
        x, y, r = _number(a["cx"]), _number(a["cy"], 1018), _number(a["r"], 10)
        need(0 < r <= min(x, y, 1440-x, 1018-y), "圆形标记超幅。")
        layer = _layer(tag, x, y, ink, section)
        if ink == "#B53458":
            layer = "ROAD" if mode == "open" else "ACCESS"
        yield dict(type=tag, layer=layer, x=x*_MM, y=y*_MM, radius=r*_MM,
                   color=stroke, width=width, fill=fill)
        return
    pattern = a.get("stroke-dasharray", "")
    need(pattern in ("", "9 5", "12 4 2 4", "9 4", "6 5", "8 4"), "未知图线线型。")
    dash = [_number(n, 32)*_MM for n in pattern.split()]
    for points, closed in _paths(tag, a):
        x, y = points[0]
        layer = _layer(tag, x, y, ink, section, dash=bool(dash))
        if tag == "rect" and x == y == 0:
            layer = "PAPER"
        if tag == "rect" and x == 1015 and y == 147:
            layer = "FRAME"
        yield dict(type="path", layer=layer, xy=[(u*_MM,v*_MM) for u,v in points],
                   closed=closed, color=stroke, width=width, dash=dash, fill=fill)


def _sheet(raw, code, mode, budget):
    need(len(raw) <= 24*_MIB and raw.count(b"<") <= 100000 and b"<!" not in raw
         and b"<?" not in raw and b"\0" not in raw, "图件超限或含外部声明。")
    try:
        root = ET.fromstring(raw.decode("utf8"))
    except (UnicodeError, ET.ParseError) as exc:
        raise LinkError("图件编码或结构无效。") from exc
    need(root.tag == _NS+"svg" and root.attrib == _SIZE and len(root) == 1
         and root[0].tag == _NS+"g" and root[0].attrib == _GROUP
         and not any((s or "").strip() for s in (root.text, root[0].text, root[0].tail)),
         "只支持工作台原始 A3 复核图。")
    group = root[0]
    need(8 <= len(group) <= 60000 and all(el.tag == _NS+"text" for el in group[4:8])
         and group[6].text == code and group[7].text == "几何方案复核图  ·  非施工图",
         "图签、图号或复核标识不符。")
    ops = []
    for el in group:
        for op in _ops(el, code in ("A–A′", "M00"), mode):
            budget[0] -= 1
            budget[1] -= len(op.get("xy", ()))
            need(min(budget) >= 0, "图册图元或顶点数量超限。")
            ops.append(op)
    return dict(code=code, title=group[4].text, ops=ops)


def read_sheets(drawings) -> list[dict]:
    """Decode only (drawing number, verified SVG bytes) pairs, with no project access."""
    raw = {}
    total = 0
    for code, data in drawings:
        need(isinstance(data, bytes) and 0 < len(data) <= 24*_MIB and
             isinstance(code, str) and code not in raw and len(raw) < 512,
             "图件无效、图号重复或图册超过 512 张。")
        total += len(data)
        need(total <= 48*_MIB, "方案图册图件合计超过 48 MiB。")
        raw[code] = data
    prefix = "B" if "B01" in raw else "L"
    planes = sum(code.startswith(prefix) for code in raw)
    details = len(raw)-3-planes
    need(planes >= 1 and details >= 1, "缺少水平图或块段详图。")
    pages = ["P01", "A–A′", *(f"{prefix}{i:02}" for i in range(1, planes+1)),
             *(f"M{i:02}" for i in range(details+1))]
    need(set(raw) == set(pages), "方案图号不连续或含未知图号。")
    mode = "open" if prefix == "B" else "underground"
    budget = [120000, 500000]
    return [_sheet(raw[code], code, mode, budget) for code in pages]
