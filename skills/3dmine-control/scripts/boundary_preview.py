"""Read-only plan check for candidate tables from design.py audit."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, localcontext
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import tempfile

from design_checks import _locate
from geo_candidates import _groups, _header, _label, _LENGTH, _unsafe, _value
from geometry_to_dxf import to_dxf
from report_source import _load, _local, MIB
from view_dxf import _parse

TYPES = {"boundaries": "矿界", "collars": "孔口"}
POSITIONS = {"inside": "界内", "edge": "边上", "outside": "界外"}
SCALES = ("1", "1000", "0.001")
LIMIT = 64 * MIB
NOTICE = "候选平面核对 · 坐标假设待核 · 禁作设计依据"
LAYERS = ("CAND_BOUNDARY_PLAN_Z0", "CAND_COLLARS_PLAN_Z0")


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("JSON 键重复")
    return obj


def read_case(case):
    root = _local(case)
    manifest = json.loads(_load(_local(root / "manifest.json"), LIMIT), object_pairs_hook=unique)
    if manifest["schema"] != "3dmine-package/2":
        raise ValueError("需 design.py 的核查包")
    rel = "candidates/geo_candidates.json"
    raw = _load(_local(root / rel), LIMIT)
    digest = sha256(raw).hexdigest()
    if manifest["files"][rel] != dict(sha256=digest, bytes=len(raw)):
        raise ValueError("候选文件与核查包清单不符，请回查原件并重新核查")
    data = json.loads(raw, object_pairs_hook=unique)
    if data["schema"] != "geo-candidates/1":
        raise ValueError("勘验格式不匹配")
    return data, dict(case_status=manifest["status"], candidate_sha256=digest)


def inventory(data):
    for kind, label in TYPES.items():
        for i, table in enumerate(data[kind], 1):
            print(json.dumps(dict(table=label, number=i, source=table["source"],
                                  first_header=table["headers"][0], points=len(table["points"]),
                                  units=table["units"], usable=table["usable"]), ensure_ascii=False))
        if not data[kind]:
            print("未识别" + label + "候选表")


def select(data, kind, index, order, scale):
    name = TYPES[kind]
    boundary = kind == "boundaries"
    if not 1 <= index <= len(data[kind]):
        raise ValueError(name + "表序号越界，先执行 list")
    table = data[kind][index - 1]
    if table["usable"] is not True:
        raise ValueError(name + "候选表有歧义或缺项，请查勘验问题。仅核矿界时可省略孔口参数")
    if not 1 <= len(table["points"]) <= (1024 if boundary else 9999):
        raise ValueError(name + "记录为空或超出核对范围")
    sid = table["source"]
    src, = [s for s in data["sources"] if s["id"] == sid]
    if not re.fullmatch("[a-fA-F0-9]{64}", src["sha256"]):
        raise ValueError("来源摘要无效")

    def cell(ref):
        c = data["evidence"][ref]
        if c["source"] != sid or ref != sid + "/" + c["loc"]:
            raise ValueError("原表与单元格出处不符")
        return c

    # Keep candidate order. Match each block by the ID grid column, not by
    # offset in the flattened headers (which may contain a second units row).
    heads = [cell(ref) for ref in table["headers"]]
    grouped, = _groups(heads).values()
    label, parts = _header(grouped[min(grouped)])
    if label != ("boundary" if boundary else "collar"):
        raise ValueError("来源表头与候选类型不符")
    columns = {part[0][0]: {col: role for col, role, _ in part} for part in parts}
    flags = set()
    points = []
    seen = set()
    for i, p in enumerate(table["points"], 1):
        cells = [cell(ref) for ref in p["refs"]]
        id_cell = cells[0]
        role = columns[id_cell.get("grid_start", id_cell["col"])]
        refs = {role[c.get("grid_start", c["col"])]: ref for c, ref in zip(cells, p["refs"])}
        if (len(refs) != len(cells) or len({c["group"] for c in cells}) != 1
                or p["id"] != id_cell["text"].strip() or not _label(p["id"]) or _unsafe(id_cell)):
            raise ValueError("点号或行列定位异常")
        for k in ("x", "y"):
            c = cell(refs[k])
            value, unit = _value(c, _LENGTH)
            if (_unsafe(c) or not value or value != p[k] or p["units"][k] != table["xy_unit"]
                    or unit and unit != table["xy_unit"]):
                raise ValueError("平面候选与原格不符")
        for c in cells:
            if c.get("row_hidden") or c.get("state", "visible") != "visible" or c.get("check_ocr"):
                flags.add("含隐藏或识别待核记录")
        xy = [format(Decimal(p[k]) * Decimal(scale), "f") for k in order.lower()]
        z = cell(refs["z"]) if "z" in refs else None
        key = _label(p["id"])
        if key in seen and not (boundary and i == len(table["points"]) and
                                key == _label(points[0]["id"]) and xy == points[0]["xy"]):
            raise ValueError(name + "点号重复")
        seen.add(key)
        points.append(dict(tag=("B" if boundary else "C") + str(i), id=p["id"], refs=refs,
                           x=p["x"], y=p["y"], z_raw=z["text"] if z else None,
                           z_unit=p["units"].get("z"), z_review=bool(z and (_unsafe(z) or p.get("z") is None)),
                           xy=xy))
    if not table["xy_unit"]:
        flags.add("平面单位未注明")
    if not boundary and any(not p["z_raw"] or not p["z_unit"] or p["z_review"] for p in points):
        flags.add("孔口高程或单位有缺项、疑点")
    if scale != "1":
        flags.add("仅按所选倍率试绘，须另核量纲")
    return dict(kind=name, number=index, source=sid, file=src["name"], sha256=src["sha256"],
                headers=table["headers"], order=order, scale=scale, xy_unit=table["xy_unit"],
                warnings=sorted(flags), points=points)


def vertices(table):
    return [(Decimal(a), Decimal(b), 0) for a, b in (p["xy"] for p in table["points"])]


def geometry(info):
    b, c = info["boundary"], info["collars"]
    ring, holes = vertices(b), vertices(c) if c else []
    if len(ring) * len(holes) > 4_000_000:
        raise ValueError("落区配对过多，请分表核对")
    objects = [dict(type="polyline", layer=LAYERS[0], closed=True, vertices=ring)]
    objects.extend(dict(type="point", layer=LAYERS[1], vertices=[pt]) for pt in holes)
    dxf = to_dxf(dict(schema="3dmine-geometry/1", objects=objects))
    # R12 comments keep a detached DXF identifiable, without adding geometry.
    notes = ["CANDIDATE PLAN ONLY. AXES AND UNITS UNVERIFIED. Z=0 IS NOT ELEVATION.",
             "CANDIDATE SHA256 " + info["candidate_sha256"]]
    for layer, t in zip(LAYERS, tables(info)):
        notes.append(f'{layer} TABLE {t["number"]} ORDER {t["order"]} SCALE {t["scale"]}')
        notes.append("SOURCE SHA256 " + t["sha256"])
    dxf = dxf.replace("0\nENDSEC\n", "".join("999\n" + s + "\n" for s in notes) + "0\nENDSEC\n", 1)
    if ring[0] == ring[-1]:
        ring.pop()
        b["points"][-1]["position"] = "首点复记"
    coords = [tuple(map(float, p[:2])) for p in ring]
    counts = Counter()
    if c:
        for item, pt in zip(c["points"], holes):
            position = _locate(coords, tuple(map(float, pt[:2])))
            item["position"] = POSITIONS[position]
            counts[position] += 1
    info["counts"] = dict(vertices=len(ring), collars=len(holes),
                          **{k: counts[k] for k in POSITIONS})
    return dxf, ring, holes


def check_dxf(path, ring, holes):
    parsed = _parse(path)
    layers = {layer["name"]: layer for layer in parsed["layers"]}
    line = [tuple(map(float, p)) for p in ring + ring[:1]]
    dots = [tuple(map(float, p)) for p in holes]
    if (parsed["skipped"] or set(layers) != set(LAYERS[:2 if holes else 1])
            or layers[LAYERS[0]]["lines"] != [line]
            or holes and layers[LAYERS[1]]["points"] != dots):
        raise ValueError("DXF 点线回读与候选不符")


def tables(info):
    return [t for t in (info["boundary"], info["collars"]) if t]


def assumption(t):
    unit = t["xy_unit"] or "未注明"
    return (f'{t["kind"]}表 {t["number"]}　{t["headers"][0]}　原单位 {unit}　'
            f'横取 {t["order"][0]} 列，纵取 {t["order"][1]} 列，均乘 {t["scale"]}')


def safe(value):
    return re.sub(r"[\x00-\x1f\ufffe\uffff]", " ", str(value) if value is not None else "")


def h(value):
    return escape(safe(value))


def rows(info):
    for t in tables(info):
        for p in t["points"]:
            yield [p["tag"], p["id"], p.get("position", "界点"), *p["xy"], p["x"], p["y"],
                   t["xy_unit"] or "未注明", p["z_raw"], p["z_unit"], "待复核" if p["z_review"] else "未采用",
                   "  ".join(k.upper() + " " + ref for k, ref in p["refs"].items()),
                   t["kind"], t["number"], t["order"], t["scale"], t["file"], t["sha256"],
                   " ".join(t["headers"]), NOTICE]


HEAD = ["图号", "原点号", "假设位置", "图横值", "图纵值", "原X", "原Y", "原平面单位", "原Z格",
        "原Z单位", "Z处理", "原件定位", "候选表", "表序号", "横纵取列", "平面倍率", "来源文件",
        "来源SHA256", "表头定位", "用途"]


def plan(info, boundary_only=False):
    marks = [p for p in info["boundary"]["points"] if not p.get("position")]
    n = len(marks)
    if not boundary_only and info["collars"]:
        marks.extend(info["collars"]["points"])
    x, y = zip(*(tuple(map(float, p["xy"])) for p in marks))
    dx, dy = max(x) - min(x), max(y) - min(y)
    factor = min(900 / dx, 456 / dy)
    points = [(530 + ((a - min(x)) - dx / 2) * factor, 385 - ((b - min(y)) - dy / 2) * factor)
              for a, b in zip(x, y)]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 750" width="1060" height="750" '
           'font-family="Microsoft YaHei, sans-serif" fill="#15384b">',
           '<rect width="1060" height="750" fill="white"/>',
           '<rect x="24" y="121" width="1012" height="530" fill="#f4f8fa" stroke="#bfd5dd"/>']

    def text(x, y, s, size=16, color="#15384b"):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}">{h(s)}</text>')

    text(28, 38, NOTICE + ("　仅看矿界" if boundary_only else ""), 23, "#9d3e15")
    for i, t in enumerate(tables(info)[:1 if boundary_only else 2]):
        text(28, 72 + 28 * i, assumption(t))
    for a in range(100, 1000, 80):
        svg.append(f'<path d="M{a} 122 V650" stroke="#e2ebef"/>')
    for a in range(145, 650, 80):
        svg.append(f'<path d="M25 {a} H1035" stroke="#e2ebef"/>')
    pts = " ".join(f"{a:.4f},{b:.4f}" for a, b in points[:n])
    svg.append(f'<polygon points="{pts}" fill="#d1e8ed" fill-opacity=".7" stroke="#105570" stroke-width="2"/>')
    # Prioritize legibility over placing every label. All points have source-linked tooltips.
    used = set()
    labels = []
    for p, (a, b) in zip(marks, points):
        col = {"界内": "#047651", "边上": "#7e41a1", "界外": "#bc441a"}.get(p.get("position"), "#105570")
        tip = h(" · ".join([p["tag"], p["id"], *p["xy"], p["refs"]["id"]]))
        svg.append(f'<circle cx="{a:.4f}" cy="{b:.4f}" r="5.5" stroke="white" stroke-width="1.4" '
                   f'fill="{col}"><title>{tip}</title></circle>')
        for ox, oy in ((9, -9), (9, 18), (-53, -9), (-53, 18)):
            u, v = round(a + ox), round(b + oy)
            cells = {(xx // 46, yy // 18) for xx in (u, u + 43) for yy in (v, v - 16)}
            if cells.isdisjoint(used):
                used.update(cells)
                labels.append((u, v, p["tag"], 14, col))
                break
    for args in labels:
        text(*args)
    text(30, 681, f"→ 横值 {min(x):.12g} 至 {max(x):.12g}　　 ↑ 纵值 {min(y):.12g} 至 {max(y):.12g}")
    text(30, 709, "B  矿界", color="#105570")
    if len(points) > n:
        for i, (key, color) in enumerate(zip(POSITIONS, ("#047651", "#7e41a1", "#bc441a"))):
            text(145 + i * 126, 709, f'C  {POSITIONS[key]} {info["counts"][key]}', color=color)
    text(565, 709, "密集处图号可能省略，逐点见 points.csv", 15)
    text(30, 737, "等比例平面投影，方向与单位待核。DXF 的 Z=0 只作占位，未采用任何地面高程。", 15, "#9d3e15")
    return "\n".join(svg + ["</svg>"])


def page(info, svg):
    body = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{NOTICE}</title>
<style>body{{max-width:1120px;margin:2em auto;padding:0 1em;font:16px/1.65 'Microsoft YaHei',sans-serif;color:#15384b}}
h1{{font-size:24px;color:#9d3e15}}svg{{width:100%;height:auto}}a{{color:#105570;margin-right:2em}}
div{{overflow:auto;max-height:70vh}}table{{border-collapse:collapse;font-size:14px;white-space:nowrap}}
th,td{{text-align:left;padding:6px 10px;border-bottom:1px solid #d4e1e7}}
th{{position:sticky;top:0;background:#15384b;color:white}}tr:hover{{background:#edf6fb}}
small{{overflow-wrap:anywhere}}details{{margin:1em 0}}summary{{cursor:pointer}}</style>
<h1>{NOTICE}</h1><p>核查包状态 {h(info["case_status"])}　矿界顶点 {info["counts"]["vertices"]}　孔口 {info["counts"]["collars"]}</p>
<p>横纵方向按表列试绘，未定坐标基准、分带、方向或图面单位。图内外关系不能确认坐标假设、矿权或开采范围。
DXF 的 Z=0 仅为投影占位。高程原格见分点表，不参加建模。</p>
<a href="plan.svg">平面图</a><a href="points.csv">分点勘验表</a><a href="candidate.dxf">候选 DXF</a>
<a href="preview.json">逐格出处与假设</a>{svg}"""]
    if info["collars"]:
        body.append("<details><summary>仅看矿界，排查远离矿界的孔口造成的图面压缩</summary>"
                    + plan(info, True) + "</details>")
        if info["boundary"]["source"] != info["collars"]["source"]:
            body.append("<strong>跨文件叠加，须核实项目、期次与坐标基准。</strong>")
    for t in tables(info):
        body.append(f'<p><b>{h(assumption(t))}</b>　{h("，".join(t["warnings"]))}<br>'
                    f'<small>{h(t["file"])}　SHA256 {h(t["sha256"])}<br>表头 {h(" ".join(t["headers"]))}</small></p>')
    body.append("<h2>分点回查</h2><div><table><thead><tr>" +
                "".join(f"<th>{v}</th>" for v in HEAD[:12]) + "</tr></thead><tbody>")
    for row in rows(info):
        body.append("<tr>" + "".join(f"<td>{h(value)}</td>" for value in row[:12]) + "</tr>")
    body.append("</tbody></table></div><p>回查原件、核查包内勘验问题和来源警告。原格为空时不补值。</p></html>")
    return "\n".join(body)


def build(case, out, boundary, boundary_order, boundary_scale,
          collars=None, collar_order=None, collar_scale=None):
    root, target = _local(case), _local(out)
    if target.is_relative_to(root) or target.exists() or any(
            (p / "manifest.json").is_file() and (p / "candidates" / "geo_candidates.json").is_file()
            for p in target.parents):
        raise ValueError("请另选核查包外的新目录")
    data, info = read_case(root)
    info.update(schema="boundary-preview/1", status="candidate", notice=NOTICE,
                projection="Z=0 仅为平面投影占位", drawing_unit=None, crs=None, collars=None)
    selections = [("boundary", "boundaries", boundary, boundary_order, boundary_scale)]
    if any(v is not None for v in (collars, collar_order, collar_scale)):
        selections.append(("collars", "collars", collars, collar_order, collar_scale))
    with localcontext() as ctx:
        ctx.prec = 64
        for key, kind, number, order, scale in selections:
            if number is None or order not in ("XY", "YX") or scale not in SCALES:
                raise ValueError(TYPES[kind] + "须同时指定表序号、轴序和倍率")
            info[key] = select(data, kind, number, order, scale)
    dxf, ring, holes = geometry(info)
    svg = plan(info)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".preview-") as td:
        tmp = Path(td) / "check"
        tmp.mkdir()
        (tmp / "candidate.dxf").write_text(dxf, encoding="ascii", newline="\n")
        check_dxf(tmp / "candidate.dxf", ring, holes)
        (tmp / "plan.svg").write_text(svg, encoding="utf-8")
        (tmp / "index.html").write_text(page(info, svg), encoding="utf-8")
        with (tmp / "points.csv").open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, quoting=csv.QUOTE_ALL)
            writer.writerow(HEAD)
            for row in rows(info):
                writer.writerow(["'" + safe(v) if v not in (None, "") else "" for v in row])
        (tmp / "preview.json").write_text(json.dumps(info, ensure_ascii=False, indent=2,
                                                     allow_nan=False), encoding="utf-8")
        if target.exists():
            raise FileExistsError(target)
        tmp.rename(target)
    return info["counts"]


def main():
    parser = argparse.ArgumentParser(description=NOTICE)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("list", "build"):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument("--case", required=True, type=Path, help="design.py 核查包目录")
    p.add_argument("--out", required=True, type=Path, help="包外新目录")
    for prefix, flag, label, req in (("boundary", "boundary", "矿界", True), ("collar", "collars", "孔口", False)):
        p.add_argument("--" + flag, required=req, type=int, help=label + "候选表序号，从 1 起")
        p.add_argument("--" + prefix + "-order", required=req, choices=("XY", "YX"), help=label + "横纵取列")
        p.add_argument("--" + prefix + "-scale", required=req, choices=SCALES, help=label + "平面值倍率")
    args = vars(parser.parse_args())
    try:
        if args.pop("cmd") == "list":
            inventory(read_case(args["case"])[0])
        else:
            print(NOTICE, json.dumps(build(**args)))
    except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError,
            ArithmeticError, RecursionError, csv.Error) as exc:
        parser.exit(2, "核对未完成。" + str(exc) + "\n")


if __name__ == "__main__":
    main()
