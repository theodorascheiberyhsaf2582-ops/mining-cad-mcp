"""Synthetic open pit exercises. R12 DXF in local metres, no native automation."""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
from collections import Counter
from html import escape
from pathlib import Path

if __package__:
    from .geometry_to_dxf import to_dxf, validate
else:
    from geometry_to_dxf import to_dxf, validate


DEFAULT = dict(bottom_x=100, bottom_y=60, z0=80, steps=3, height=6, angle=45,
               bench=4, road_length=100, road_width=8, grade=0.03, side_ratio=1.25,
               dump_ratio=0.75, drain_length=80, drain_width=2, drain_depth=1.4,
               lining=0.2, drain_grade=0.015, chute_drop=14,
               volume_dir=None, audit_dxf=None)


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def near(a, b, msg="回算不符"):
    require(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-7), f"{msg} ({a:g} / {b:g})")


def settings(config):
    if config is None:
        config = {}
    require(isinstance(config, dict), "模块参数须为对象")
    require(not set(config).difference(DEFAULT), f"未知字段 {set(config).difference(DEFAULT)}")
    c = DEFAULT | config
    for k, v in c.items():
        if k in ("volume_dir", "audit_dxf"):
            require(v is None or (isinstance(v, (str, Path)) and str(v).strip()), f"{k} 需有效路径")
        else:
            require(type(v) in (int, float) and -1e5 <= v <= 1e5, f"{k} 应为有限数值，绝对值 ≤ 100000")
            require(k == "z0" or v >= 0.0001, f"{k} 需正数且 ≥ 0.0001")
    require(type(c["steps"]) is int and 2 <= c["steps"] <= 8, "steps 取 2 至 8 的整数")
    require(10 <= c["angle"] <= 85, "教学坡面角范围 10 至 85 度")
    require(c["lining"] < min(c["drain_width"]/2, c["drain_depth"]), "衬砌挤占全部净空")
    require(c["height"]*c["dump_ratio"]*2 < min(c["bottom_x"], c["bottom_y"]), "堆顶收缩过量")
    require(c["road_length"] > 4*c["road_width"], "便道直段过短")
    require(c["grade"] < 1 and c["drain_grade"] < 1, "坡度输入为小数")
    return c


def line(layer, vertices, closed=False):
    return dict(type="polyline", layer=layer, vertices=list(vertices), closed=closed)


def tri(layer, a, b, c):
    return dict(type="triangle", layer=layer, vertices=[a, b, c])


def panel(layer, a, b, c, d):
    return [tri(layer, *t) for t in ((a, b, c), (a, c, d)) if len(set(t)) == 3]


def join(layer, lower, upper, closed=True):
    """Join corresponding edges in profile order. Both profiles must align."""
    require(len(lower) == len(upper), "端点不配对")
    faces = []
    for i in range(0 if closed else 1, len(lower)):
        faces.extend(panel(layer, lower[i-1], lower[i], upper[i], upper[i-1]))
    return faces


def ring(a, b, z):
    require(min(a, b) > 0, "轮廓收缩过量")
    return [(-a, -b, z), (a, -b, z), (a, b, z), (-a, b, z)]


def edges(v):
    return zip(v, v[1:] + v[:1])


def area(v):
    x, y = v[0][:2]
    return abs(math.fsum((p[0]-x)*(q[1]-y) - (p[1]-y)*(q[0]-x) for p, q in edges(v)))/2


def volume(faces):
    """Oriented edge balance and a translated tetrahedral integral."""
    counts = Counter()
    terms = []
    ox, oy, oz = faces[0]["vertices"][0]
    for f in faces:
        v = f["vertices"]
        counts.update(edges(v))
        (x, y, z), (a, b, c), (u, w, t) = [(i-ox, j-oy, k-oz) for i, j, k in v]
        terms.append(x*(b*t-c*w) - y*(a*t-c*u) + z*(a*w-b*u))
    require(all(n == 1 and counts[q, p] == 1 for (p, q), n in counts.items()), "存在开边、同向共边或多重边")
    result = math.fsum(terms)/6
    require(result > 0, "法线反向或零体积")
    return result


def number(x):
    return f"{x:.7f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def spec(objs):
    return {"schema": "3dmine-geometry/1", "objects": objs}


def dxf(objs, texts=()):
    data = to_dxf(spec(objs))
    if not texts:
        return data
    # R12 single-line labels on layer 0, ASCII only. The geometry layers stay intact.
    tail = "0\nENDSEC\n0\nEOF\n"
    require(data.endswith(tail), "DXF 结束格式不符")
    records = []
    for (x, y, z), h, text in texts:
        require(h > 0 and text.isascii() and "\n" not in text, "标注格式不符")
        records.append(f"0\nTEXT\n8\n0\n10\n{x:.15g}\n20\n{y:.15g}\n30\n{z:.15g}\n40\n{h:.15g}\n1\n{text}\n")
    return data[:-len(tail)] + "".join(records) + tail


def read_lines(path):
    """Strict subset exported by geometry_to_dxf. Reject meshes, curves and unhandled data."""
    path = Path(path)
    require(path.stat().st_size <= 4*1024*1024, "仅支持不超过 4 MiB 的教学线文件")
    rows = path.read_text(encoding="ascii").splitlines()
    require(len(rows) % 2 == 0, "DXF 组码缺值")
    pairs = [(int(k), v.strip()) for k, v in zip(rows[::2], rows[1::2])]
    pos = pairs.index((2, "ENTITIES"))
    require(pairs[pos-1] == (0, "SECTION") and pairs[-2:] == [(0, "ENDSEC"), (0, "EOF")], "DXF 结构不符")
    idx = pos + 1

    def record(key, allowed):
        nonlocal idx
        require(pairs[idx] == (0, key), f"仅支持三维线，预期 {key}")
        idx += 1
        rec = {}
        while pairs[idx][0] != 0:
            k, val = pairs[idx]
            require(k in allowed and k not in rec, f"{key} 不支持组码 {k} 或重复字段")
            rec[k] = val
            idx += 1
        return rec

    objs = []
    while idx < len(pairs)-2:
        p = record("POLYLINE", {8, 10, 20, 30, 66, 70})
        require(p.get(70) in ("8", "9") and p.get(66) == "1" and 8 in p, "需要三维折线")
        v = []
        while pairs[idx] == (0, "VERTEX"):
            r = record("VERTEX", {8, 10, 20, 30, 70})
            require(r.get(8) == p[8] and r.get(70) == "32" and {10, 20, 30} <= r.keys(), "顶点格式不符")
            v.append(tuple(float(r[k]) for k in (10, 20, 30)))
        require(record("SEQEND", {8}).get(8) == p[8], "线层不一致")
        objs.append(line(p[8], v, p[70] == "9"))
    return validate(spec(objs))


def write(path, data, encoding="utf-8"):
    with path.open("x", encoding=encoding, newline="\n") as out:
        out.write(data)


def csv_file(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as out:
        csv.writer(out).writerows([number(n) for n in row] for row in rows)


class Lab:
    def __init__(self, out):
        self.out, self.results = out, {}

    def save(self, n, title, objs, rows, check, limit, *, svg=None, labels=(), extra=()):
        key = f"V{n:02}"
        # Face winding for an exposed upper surface is the reverse of the
        # excavation solid's lower skin. Keep volumetric solids untouched.
        if n in (13, 14, 15, 16, 17, 19, 23):
            objs = [o | {"vertices": o["vertices"][::-1]} if o["type"] == "triangle" else o for o in objs]
        write(self.out / (key+".dxf"), dxf(objs, labels), "ascii")
        csv_file(self.out / (key+".csv"), rows)
        if svg is None:
            svg = overview(key, title, objs)
        write(self.out / (key+".svg"), svg)
        names = [key+ext for ext in (".svg", ".csv", ".dxf")] + list(extra)
        require(all((self.out / name).stat().st_size for name in names), "输出为空")
        self.results[n] = dict(effect=title, files=names, check=check, limit=limit)


INK = "#173453"
TEAL = "#087970"
RED = "#b14331"
GOLD = "#a96807"
PALETTE = [TEAL, RED, "#3c5ea4", GOLD, "#84529b", "#488234", "#116783", "#783e39",
           "#117d9e", "#bd4816", "#365262", "#695196", "#57821c", "#4678aa"]


class Chart:
    """A fixed page. Geometry maps in equal axes unless exaggerated explicitly."""
    def __init__(self, key, title, caption, points):
        self.data = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="690" viewBox="0 0 1100 690">',
            '<rect width="1100" height="690" fill="#f5f8fa"/>',
            '<rect x="22" y="108" width="1056" height="530" fill="white" stroke="#b6c8d6"/>']
        self.text(42, 50, key+"   /   "+title, size=25)
        self.text(42, 84, caption, "#486179", 16)
        self.text(42, 668, "3DMine   /   离线几何练习      合成示范，勿作工程依据      •      长度 m    面积 m²    体积 m³", "#597188", 15)
        xs, ys = zip(*points)
        self.cx = (min(xs)+max(xs))/2
        self.cy = (min(ys)+max(ys))/2
        self.scale = min(710/max(1e-9, max(xs)-min(xs)), 418/max(1e-9, max(ys)-min(ys)))

    def pos(self, x, y):
        return 431+(x-self.cx)*self.scale, 372-(y-self.cy)*self.scale

    def text(self, x, y, value, color=INK, size=15, align="start"):
        self.data.append(f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{align}" fill="{color}" font-size="{size}" '
                         f'font-family="Microsoft YaHei,Arial,sans-serif">{escape(str(value))}</text>')

    def plot(self, pts, color, width=2, close=False, fill="none", dash=""):
        tag = "polygon" if close else "polyline"
        seq = " ".join("%.3f,%.3f" % self.pos(*p) for p in pts)
        self.data.append(f'<{tag} points="{seq}" stroke="{color}" stroke-width="{width}" fill="{fill}" '
                         f'fill-opacity=".17" stroke-linejoin="round" stroke-dasharray="{dash or "none"}"/>')

    def legend(self, entries, y=150, dy=29):
        for col, label in entries:
            self.data.append(f'<rect x="842" y="{y-11}" width="15" height="10" fill="{col}"/>')
            self.text(866, y, label, col, 14)
            y += dy

    def finish(self):
        return "\n".join(self.data + ["</svg>"])


def overview(key, title, objs):
    def project(pt):
        x, y, z = pt
        return x-.5*y, .28*x+.45*y+z

    items = [(o, [project(p) for p in o["vertices"]]) for o in objs]
    page = Chart(key, title, "三维斜投影   /   按图层配色。量取请用 DXF，逐项数值见同号 CSV。", [p for _, pts in items for p in pts])
    palette = {k: PALETTE[i % len(PALETTE)] for i, k in enumerate(dict.fromkeys(o["layer"] for o in objs))}
    for o, pts in sorted(items, key=lambda t: t[0]["type"] != "triangle"):
        c = palette[o["layer"]]
        if o["type"] == "triangle":
            page.plot(pts, c, .72, True, c)
        else:
            page.plot(pts, c, 2, o.get("closed"))
    page.legend([(v, k) for k, v in list(palette.items())[:16]])
    return page.finish()


def shell(rings, base="BASE", side="SIDE", cap="CAP"):
    """Nested CCW rectangular loops at increasing heights."""
    faces = panel(base, *reversed(rings[0]))
    for r, s in zip(rings, rings[1:]):
        faces += join(side, r, s)
    return faces + panel(cap, *rings[-1])


def audit(lab, rings, source):
    if source:
        raw = read_lines(source)
        extra = ()
    else:
        # Exercise the file reader, including an open toe, an uneven crest and annotation.
        src = [line("TOE" if i % 2 == 0 else "CREST", r, True) for i, r in enumerate(rings)]
        x, y, z = rings[0][0]
        src += [line("TOE", rings[0][:3]), line("CREST", [(x, y, z+1)] + rings[0][1:], True),
                line("HATCH", [rings[0][0], rings[1][0]])]
        path = lab.out/"V11_source.dxf"
        write(path, dxf(src), "ascii")
        raw = read_lines(path)
        extra = (path.name,)
    rows = [["源顺序", "图层", "闭合", "Z最低_m", "Z最高_m", "投影面积_m2", "检查结论"]]
    good = []
    for i, o in enumerate(raw, 1):
        v, layer = o["vertices"], o["layer"]
        lo, hi = min(p[2] for p in v), max(p[2] for p in v)
        reason = ("非台阶层" if layer not in ("TOE", "CREST") else
                  "开放" if not o.get("closed") else "不等高" if hi-lo > 1e-7 else
                  "零面积" if not area(v) else "保留")
        if reason == "保留":
            good.append(o)
        rows.append((i, layer, int(o.get("closed", False)), lo, hi, area(v) if o.get("closed") else "", reason))
    require(good and len(good) == sum(r[-1] == "保留" for r in rows[1:]), "无可用闭合台阶线")
    if not source:
        require(len(good) == len(rings) and len(raw)-len(good) == 3, "未识别预置干扰")
        for o, r in zip(good, rings):
            near(area(o["vertices"]), 4*r[0][0]*r[0][1])
    lab.save(11, "筛查 CAD 台阶线，分出坡顶与坡底", good, rows,
             f"读入 {len(raw)} 条，保留 {len(good)} 条闭合等高线，隔离 {len(raw)-len(good)} 条。",
             "限约定的 R12 三维折线和 CREST、TOE 图层，图层语义及内外关系仍须按剖面核实。", extra=extra)


def boundary(lab, c):
    a, b, z = c["bottom_x"]/2, c["bottom_y"]/2, c["z0"]
    h, n, w = c["height"], c["steps"], c["bench"]
    r = h/math.tan(math.radians(c["angle"]))
    ext = n*r+(n-1)*w
    A, B, Z = a+ext, b+ext, z+n*h
    overall = math.atan2(Z-z, ext)
    retreat = (Z-z)/math.tan(overall)
    controls = []
    rows = [["方向", "上口X", "上口Y", "上口Z", "底X", "底Y", "底Z", "总体角_deg"]]
    for name, dx, dy in [("西", -1, 0), ("东", 1, 0), ("南", 0, -1), ("北", 0, 1)]:
        top, bottom = (dx*A, dy*B, Z), (dx*(A-retreat), dy*(B-retreat), z)
        controls.append(line("SECTION", [top, bottom]))
        rows.append((name, *top, *bottom, math.degrees(overall)))
    candidate = ring(rows[2][4], rows[4][5], z)
    near(area(candidate), 4*a*b)
    lab.save(12, "由四向正交剖面反求候选底界",
             [line("TOP", ring(A, B, Z), True), line("BOTTOM", candidate, True)] + controls, rows,
             f"退距 {retreat:.3f} m，回代底面积 {area(candidate):.3f} m²。",
             "已知矩形上口和由算例台阶组合确定的总体角。未评价矿权、资源及边坡。")

    up, down = [], []
    for k in range(n):
        d = k*(r+w)
        up += [ring(a+d, b+d, z+k*h), ring(a+d+r, b+d+r, z+(k+1)*h)]
        down += [ring(A-d, B-d, Z-k*h), ring(A-d-r, B-d-r, Z-(k+1)*h)]
    audit(lab, up, c["audit_dxf"])
    for key, seq, title in [(13, up, "由底界上扩台阶和平台"), (14, down, "按上口约束逐级下收台阶和平台")]:
        rows = [["顺序", "线型", "标高_m", "X全长_m", "Y全长_m", "本次单侧水平距_m", "高差_m"]]
        objects = []
        for i, g in enumerate(seq):
            layer = "TOE" if (i+key) % 2 else "CREST"
            x, y, level = g[2]
            dx = dz = 0
            if i:
                dx = x-seq[i-1][2][0]
                dz = level-seq[i-1][2][2]
                sign = 1 if key == 13 else -1
                near(dx, sign*(r if i%2 else w))
                near(dz, sign*(h if i%2 else 0))
                near(y-seq[i-1][2][1], dx)
                if i % 2:
                    near(math.degrees(math.atan2(abs(dz), abs(dx))), c["angle"])
                objects += join("SLOPE" if i % 2 else "BERM", *([seq[i-1], g] if key == 13 else [g, seq[i-1]]))
            rows.append((i+1, layer, level, 2*x, 2*y, dx, dz))
            objects.append(line(layer, g, True))
        delta = max(math.dist(x, y) for u, v in zip(up, reversed(down)) for x, y in zip(u, v))
        near(delta, 0)
        lab.save(key, title, objects, rows,
                 f"{n} 阶，末环 Z={seq[-1][0][2]:.3f} m，双向逐顶点最大偏差 {delta:.2g} m。",
                 "同心矩形、等高台阶、等宽平台。未处理凹角、尖灭或复杂边界。")

    ramp(lab, up, h)
    # One vertical wall and its horizontal bench.
    low = ring(a, b, z)
    high, outside = ring(a, b, z+h), ring(a+w, b+w, z+h)
    faces = join("WALL", low, high) + join("BENCH", high, outside)
    require(len(faces) == 16 and all(p[:2] == q[:2] and q[2] > p[2] for p, q in zip(low, high)), "直壁检查失败")
    near(surface_area(faces[:8]), 4*(a+b)*h)
    near(surface_area(faces[8:]), area(outside)-area(high))
    lab.save(16, "分片连接直立台阶及平台", faces + [line("LOW", low, True), line("HIGH", high, True)],
             [["X", "Y", "坡底Z", "坡顶Z", "直壁高_m"], *[(*p, q[2], q[2]-p[2]) for p, q in zip(low, high)]],
             f"4 对同 XY 异 Z 顶点，直壁实算 {surface_area(faces[:8]):.3f} m²，与周长×高相符。",
             "只建一圈直壁和平台，不可按单一 Z 的地形网处理。")

    ground = Z-.4*h
    clipped = []
    for p, q in zip(up[-2], up[-1]):
        t = (ground-p[2])/(q[2]-p[2])
        clipped.append(tuple(u+t*(v-u) for u, v in zip(p, q)))
    new = up[:-1]+[clipped]
    terrain = ring(A+w, B+w, ground)
    after = [f for g, j in zip(new, new[1:]) for f in join("PIT", g, j)]
    after += panel("FLOOR", *reversed(low)) + join("OUTSIDE", clipped, terrain)
    near(area(clipped), 4*(A-.4*r)*(B-.4*r))
    near(max(p[2] for f in after for p in f["vertices"]), ground)
    lab.save(17, "按水平地表截去悬空段并接回外围",
             after+[line("OLD_CREST", up[-1], True), line("SEAM", clipped, True)],
             [["原X", "原Y", "原Z", "交点X", "交点Y", "交点Z", "超高_m"], *[(*p, *q, p[2]-q[2]) for p, q in zip(up[-1], clipped)]],
             f"原顶高出 {Z-ground:.3f} m，保留面最高 {ground:.3f} m，交线面积 {area(clipped):.3f} m²。",
             "仅水平地表与最上级坡面的只挖交线。OLD_CREST 保留作对照，未重定设计宽度。")

    faces = shell(up)
    value = volume(faces)
    rows = [["阶", "底面积_m2", "中面积_m2", "顶面积_m2", "高_m", "分阶体积_m3"]]
    for i in range(n):
        x, y = a+i*(r+w), b+i*(r+w)
        S, M, T = (4*(x+s)*(y+s) for s in (0, r/2, r))
        rows.append((i+1, S, M, T, h, h*(S+4*M+T)/6))
    near(value, math.fsum(row[-1] for row in rows[1:]))
    lab.save(18, "沿上口闭环封顶并计算开采体积", faces, rows,
             f"{len(faces)} 个三角面，无开边，每边反向配对，四面体积与分阶积分均为 {value:.3f} m³。",
             "沿 V13 原上口水平封顶，不含 V15 坡道或 V17 截短情形。需单独验证原生实体。")
    plans(lab, up, faces, w)


def surface_area(faces):
    total = 0
    for f in faces:
        a, b, c = f["vertices"]
        u, v = [[x-y for x, y in zip(t, a)] for t in (b, c)]
        total += math.hypot(*(u[i-1]*v[i]-u[i]*v[i-1] for i in range(3)))/2
    return total


def ramp(lab, up, h):
    # Replace the first southern slope with a ruled ramp and triangular vertical ties.
    lower, upper = up[:2]
    p, q = lower[:2]
    d, e = upper[:2]
    a = (p[0], d[1], p[2])
    b = (q[0], e[1], e[2])
    c = (q[0], q[1], e[2])
    f = (p[0], d[1], d[2])
    faces = panel("RAMP", p, c, b, a)
    length, width = math.dist(p, q), math.dist(p, a)
    near(surface_area(faces), width*math.hypot(length, h))
    faces += [tri("TIE", *v) for v in [(p, q, c), (a, b, f), (p, a, d), (d, a, f), (q, e, c), (e, b, c)]]
    faces += join("WALL", lower[1:]+lower[:1], upper[1:]+upper[:1], False)
    # Verify continuous patch by counting all interior edges.
    cnt = Counter(edge for t in faces for edge in edges(t["vertices"]))
    boundary_edges = set(edges(lower)) | set(edges(list(reversed([d, f, b]+upper[1:]))))
    require(all(k == 1 and cnt[v, u] == int((u, v) not in boundary_edges)
                for (u, v), k in cnt.items()) and boundary_edges <= set(cnt), "坡道接缝缺失")
    coords = [(p[0]+length*i/4, (p[1]+a[1])/2, p[2]+h*i/4) for i in range(5)]
    require(coords[0][2] == p[2] and coords[-1][2] == e[2], "坡道上下口断开")
    slope = (coords[-1][2]-coords[0][2])/length
    near(slope, h/length)
    objs = faces+[line("AXIS", coords)] + [line("BENCH_EDGE", g, True) for g in up]
    lab.save(15, "把首阶南壁改接为带端部过渡的坡道", objs,
             [["桩距_m", "X", "Y", "Z", "宽_m", "纵坡_小数"], *[(length*i/4, *v, width, slope) for i, v in enumerate(coords)]],
             f"坡长按水平距 {length:.3f} m，宽 {width:.3f} m，纵坡 {slope:.3%}，面缝反向共边。",
             "首阶直坡段用竖直过渡片连接，以上各阶仅作线参照。未作回转、视距或通行论证。")


def cut_at_y0(faces):
    parts = []
    for t in faces:
        points = []
        for a, b in edges(t["vertices"]):
            if a[1]*b[1] < 0:
                s = -a[1]/(b[1]-a[1])
                points.append((a[0]+s*(b[0]-a[0]), 0, a[2]+s*(b[2]-a[2])))
        if points:
            require(len(points) == 2, "截面退化")
            parts.append(sorted(points))
    parts.sort()
    chain = [parts[0][0]]
    for p, q in parts:
        near(math.dist(chain[-1], p), 0, "断面错接")
        chain.append(q)
    return chain


def plans(lab, up, faces, w):
    A, B, Z = up[-1][2]
    margin = max(2*w, A*.12)
    L = A+margin
    page = Chart("V27", "开采终了平面图", "本地坐标   /   北向上，A → B 自西向东，等比例投影。水平地表在最外围闭环处相接。",
                 [(-L, -B-margin), (L, B+margin)])
    objs, labels = [], []
    txt_h = L/49
    rows = [["编号", "线型", "标高_m", "最小X", "最小Y", "最大X", "最大Y", "面积_m2"]]
    grid = 10**math.floor(math.log10(max(L, B+margin)/3))
    while max(L, B+margin)/grid > 6:
        grid *= 2
    for i in range(-6, 7):
        xy = i*grid
        if -L < xy < L:
            page.plot([(xy, -B-margin), (xy, B+margin)], "#cfdae3", 1)
            px, py = page.pos(xy, -B-margin)
            page.text(px, py+20, number(xy), "#607b91", 12, "middle")
            objs.append(line("GRID", [(xy, -B-margin, Z), (xy, B+margin, Z)]))
        if abs(xy) < B+margin and xy:
            page.plot([(-L, xy), (L, xy)], "#cfdae3", 1)
            px, py = page.pos(-L, xy)
            page.text(px-9, py+4, number(xy), "#607b91", 12, "end")
            objs.append(line("GRID", [(-L, xy, Z), (L, xy, Z)]))
    for i, g in enumerate(up):
        x, y, z = g[2]
        tag = "CREST" if i%2 else "TOE"
        col = RED if i%2 else TEAL
        page.plot([p[:2] for p in g], col, 1.8, True)
        objs.append(line(tag, g, True))
        rows.append([i+1, tag, z, -x, -y, x, y, area(g)])
        if i % 2:
            # Down-slope ticks from crest towards toe at matching edge fractions.
            for (p, q), (s, t) in zip(edges(g), edges(up[i-1])):
                for k in range(1, 10):
                    u = k/10
                    v = .9 if k%2 else .48
                    start = tuple(a+u*(b-a) for a, b in zip(p, q))
                    end = tuple(a+v*((b+u*(c-b))-a) for a, b, c in zip(start, s, t))
                    require(start[2] > end[2], "示坡方向颠倒")
                    page.plot([start[:2], end[:2]], GOLD, 1.4)
                    objs.append(line("DOWN", [start, end]))
            px, py = page.pos(0, y)
            if i == len(up)-1:
                page.text(px, py-9, "上口 Z "+number(z), RED, 14, "middle")
            labels.append(((0, y, z), txt_h, f"Z={number(z)}"))
    z0 = up[0][0][2]
    page.plot([(-L, 0), (L, 0)], INK, 1.6, dash="7,5")
    objs.append(line("SECTION", [(-L, 0, Z), (L, 0, Z)]))
    for x, code in [(-L, "A"), (L, "B")]:
        px, py = page.pos(x, 0)
        page.text(px+(-10 if x < 0 else 10), py+6, code, INK, 17, "middle")
        labels.append(((x, 0, Z), txt_h, code))
    mx, my = page.pos(0, 0)
    page.text(mx, my-8, "底 Z "+number(z0), TEAL, 15, "middle")
    labels.append(((0, txt_h, z0), txt_h, "Z="+number(z0)))
    page.text(842, 146, "↑  N        网距 "+number(grid)+" m", INK, 17)
    page.legend([(TEAL, "坡底"), (RED, "坡顶"), (GOLD, "示坡线，指向低处"), (INK, "A → B  剖切线 Y=0")], 183)
    page.text(842, 321, "各阶顶标高  /  m")
    page.legend([(RED, f"{j+1:02}     Z {number(g[0][2])}") for j, g in enumerate(up[1::2])], 351, 28)
    near(area(up[-1]), 4*A*B)
    lab.save(27, "出带标高、示坡线和坐标网的终了平面图", objs, rows,
             f"网距 {grid:g} m，共 {len(up)} 圈，{sum(o['layer']=='DOWN' for o in objs)} 条示坡线全部指向低处。",
             "绘 V13 水平地表情形，无外围起伏等高线、权属和审签图框。CAD 注记为 ASCII。", svg=page.finish(), labels=labels)

    cut = cut_at_y0([t for t in faces if t["layer"] != "CAP"])
    controls = [(-g[2][0], 0, g[2][2]) for g in reversed(up)] + [(g[2][0], 0, g[2][2]) for g in up]
    err = max(min(math.dist(p, q) for p in cut) for q in controls)
    near(err, 0)
    ground = [(-L, 0, Z), (L, 0, Z)]
    cut = [ground[0], *cut, ground[-1]]
    pts = [(x, z) for x, _, z in cut]
    page = Chart("V28", "终了剖面图   A — B", "Y = 0 m   /   横轴从 A 起算水平里程，竖轴为 Z，纵横等比例。断面由 V18 坑壁及坑底三角片实切。",
                 pts)
    page.plot([(-L, Z), (L, Z)], GOLD, 2, dash="6,3")
    page.plot(pts, TEAL, 2.5)
    for x, code in [(-L, "A"), (L, "B")]:
        px, py = page.pos(x, Z)
        page.text(px, py-15, f"{code}   {number(x+L)}", INK, 15, "middle")
    for x in (-A, -up[0][2][0], up[0][2][0], A):
        px, py = page.pos(x, z0)
        page.text(px, py+29, number(x+L), INK, 12, "middle")
    page.legend([(GOLD, "原地表 Z "+number(Z)), (TEAL, "坑底 Z "+number(z0)), (INK, "水平长 "+number(2*L)+" m")])
    page.text(842, 270, "各阶西侧坡顶  /  m")
    page.text(842, 303, "里程             标高", "#607b91")
    for k, g in enumerate(reversed(up[1::2])):
        page.text(842, 332+k*30, f"{L-g[2][0]:.2f}")
        page.text(950, 332+k*30, f"{g[2][2]:.2f}")
    # Keep the original 3-D trace and a separate 2-D plotting file with labels.
    view = [line("TRACE", [(x+L, z, 0) for x, z in pts]), line("GROUND", [(0, Z, 0), (2*L, Z, 0)])]
    labels = [((0, Z+txt_h, 0), txt_h, "A"), ((2*L, Z+txt_h, 0), txt_h, "B"),
              ((L, z0-2*txt_h, 0), txt_h, "Z="+number(z0)), ((L, Z+txt_h, 0), txt_h, "Z="+number(Z))]
    write(lab.out/"V28_sheet.dxf", dxf(view, labels), "ascii")
    lab.save(28, "从封闭体切出 A—B 终了断面并标高", [line("GROUND", ground), line("SECTION", cut)],
             [["距A_m", "X", "Y", "Z"], *[(x+L, x, y, z) for x, y, z in cut]],
             f"{len(controls)} 个坡顶坡底控制点回查，最大偏差 {err:.2g} m。",
             "仅 Y=0 竖剖面，无投影孔。V28.dxf 是空间线，V28_sheet.dxf 横轴为里程、纵轴为 Z。",
             svg=page.finish(), extra=("V28_sheet.dxf",))


def exercise_files(configured):
    files = ("A_前期.dxf", "B_后期.dxf", "C_计算边界.dxf")
    if configured is not None:
        folder = Path(configured)
    else:
        parents = Path(__file__).resolve().parents
        folders = [p/child/"跟做练习"/"02_两期方量" for p in parents[2:4] for child in ("", "交付")]
        folder = next((p for p in folders if p.is_dir()), None)
    if folder is not None:
        return [read_lines(folder / name) for name in files], "读取 A/B/C 三份 DXF"
    # Only used if a standalone copy has no exercise directory.
    data = [[line(layer, [(x, y, zfun(x)) for y in (-5, 5, 15, 25)]) for x in (-5, 0, 10, 20, 30, 35)]
            for layer, zfun in (("BEFORE", lambda x: 100), ("AFTER", lambda x: 99+x/10))]
    data.append([line("LIMIT", [(0, 0, 0), (30, 0, 0), (30, 20, 0), (0, 20, 0)], True)])
    return data, "内置线性面"


def xprofile(objs, layer, bounds):
    x0, x1, y0, y1 = bounds
    knots = {}
    for o in objs:
        require(o["layer"] == layer and not o.get("closed"), f"需要开放 {layer} 控制线")
        v = o["vertices"]
        x, _, z = v[0]
        ys = [p[1] for p in v]
        require(all(p[0] == x and p[2] == z for p in v), f"{layer} 需要各自等 X 等 Z 的控制线")
        require(ys in (sorted(ys), sorted(ys, reverse=True)) and min(ys) <= y0 and max(ys) >= y1,
                f"{layer} 需要单向覆盖 Y 范围")
        require(x not in knots, f"{layer} X 重复")
        knots[x] = z
    xs = sorted(knots)
    require(xs and xs[0] <= x0 < x1 <= xs[-1], f"{layer} 未覆盖 X 范围")

    def sample(x):
        k = max(1, bisect.bisect_left(xs, x))
        p, q = xs[k-1:k+1]
        if x == q:
            return knots[q]
        return knots[p]+(knots[q]-knots[p])*((x-p)/(q-p))
    return sample, xs


def cut_fill(lab, c):
    (before, after, limit), source = exercise_files(c["volume_dir"])
    require(len(limit) == 1 and limit[0]["layer"] == "LIMIT" and limit[0].get("closed"), "需要单个 LIMIT 闭合线")
    contour = limit[0]["vertices"]
    xs, ys, _ = zip(*contour)
    x0, x1, y0, y1 = bounds = min(xs), max(xs), min(ys), max(ys)
    width = y1-y0
    require(len(contour) == 4 and (x1-x0)*width > 0 and
            set(zip(xs, ys)) == {(x, y) for x in (x0, x1) for y in (y0, y1)}, "边界须为轴对齐矩形")
    near(area(contour), (x1-x0)*width)
    pre, px = xprofile(before, "BEFORE", bounds)
    post, qx = xprofile(after, "AFTER", bounds)
    xx = sorted({x0, x1} | {x for x in px+qx if x0 < x < x1})
    require(len(xx) <= 500, "教学算例最多 500 个断面")
    d = lambda x: post(x)-pre(x)
    cut_ref, fill_ref = [], []
    split = set(xx)
    # Independent exact trapezoids and similar triangles for each unsplit interval.
    for a, b in zip(xx, xx[1:]):
        p, q = d(a), d(b)
        scale = (b-a)*width/2
        if p*q < 0:
            split.add(a+(b-a)*abs(p)/(abs(p)+abs(q)))
            fill_ref.append(scale*max(p, q)**2/abs(p-q))
            cut_ref.append(scale*min(p, q)**2/abs(p-q))
        elif p+q > 0:
            fill_ref.append(scale*(p+q))
        else:
            cut_ref.append(-scale*(p+q))

    xx = sorted(split)
    objs = []
    rows = [["X起", "X止", "Y起", "Y止", "前起Z", "前止Z", "后起Z", "后止Z", "挖_m3", "填_m3", "净填_m3", "数据来源"]]
    for a, b in zip(xx, xx[1:]):
        triangles = []
        for layer, f in [("BEFORE", pre), ("AFTER", post)]:
            faces = panel(layer, (a, y0, f(a)), (b, y0, f(b)), (b, y1, f(b)), (a, y1, f(a)))
            objs += faces
            triangles.append(faces)
        values = []
        for f, g in zip(*triangles):
            diffs = [q[2]-p[2] for p, q in zip(f["vertices"], g["vertices"])]
            require(min(diffs) >= -1e-8 or max(diffs) <= 1e-8, "三角片跨越零交线")
            values.append(area(f["vertices"])*math.fsum(diffs)/3)
        cut, fill = math.fsum(max(0, -v) for v in values), math.fsum(max(0, v) for v in values)
        rows.append([a, b, y0, y1, pre(a), pre(b), post(a), post(b), cut, fill, fill-cut, source])
    cut, fill = (math.fsum(r[i] for r in rows[1:]) for i in (-4, -3))
    near(cut, math.fsum(cut_ref), "挖方断面复算")
    near(fill, math.fsum(fill_ref), "填方断面复算")
    near(sum(area(t["vertices"]) for t in objs if t["layer"] == "BEFORE"), area(contour))
    rows.append(["合计", "", "", "", "", "", "", "", cut, fill, fill-cut, source])
    zeros = [x for x in xx if abs(d(x)) < 1e-8]
    for x in zeros:
        objs.append(line("ZERO", [(x, y0, pre(x)), (x, y1, pre(x))]))
    for f, k in [(pre, "EDGE_A"), (post, "EDGE_B")]:
        objs.append(line(k, [(x, y0, f(x)) for x in xx] + [(x, y1, f(x)) for x in reversed(xx)], True))
    # Plot signed thickness by abscissa, preserving the actual cut/fill signs.
    peak = max(abs(d(x)) for x in xx)
    scale = .44*(x1-x0)/(peak or 1)
    points = [(x, scale*d(x)) for x in xx]
    page = Chart("V20", "两期三角网挖填方", f"{source}   /   纵轴为后期减前期的高差，竖向倍率 {scale:.3g}。沿 Y 方向高差不变。",
                 points+[(x0, 0), (x1, 0)])
    for (a, p), (b, q) in zip(points, points[1:]):
        col = TEAL if p+q > 0 else RED
        page.plot([(a, 0), (a, p), (b, q), (b, 0)], col, 1.6, True, col)
    page.plot([(x0, 0), (x1, 0)], INK, 2)
    for x in sorted(set([x0, x1]+zeros[:5])):
        px, py = page.pos(x, 0)
        anchor = "middle"
        if x0 < x < x1 and abs(d(x)) <= 1e-8:
            px += 8
            anchor = "start"
        page.text(px, py+(20 if d(x) >= -1e-8 else -9), f"X {x:.2f}", INK, 14, anchor)
        if abs(d(x)) > 1e-8:
            px, py = page.pos(x, scale*d(x))
            page.text(px, py+(-9 if d(x)>0 else 20), f"{d(x):+.3f} m", INK, 14, "middle")
    page.legend([(RED, f"挖 {cut:.3f} m³"), (TEAL, f"填 {fill:.3f} m³"),
                 (INK, f"净填 {fill-cut:.3f} m³"), (INK, f"范围 {area(contour):.3f} m²"),
                 (INK, f"Y 宽 {width:.3f} m")], 169, 38)
    lab.save(20, "在 LIMIT 内重建两期三角网并分算挖填方", objs, rows,
             f"{source}，面积 {area(contour):.3f} m²，挖 {cut:.3f}、填 {fill:.3f}、净填 {fill-cut:.3f} m³，断面独算相符。",
             "仅轴对齐矩形、沿 Y 不变且沿 X 分段线性的两面。不是任意地形网叠置算法。", svg=page.finish())


def roads(lab, c):
    length, w, grade, k = c["road_length"], c["road_width"]/2, c["grade"], c["side_ratio"]
    h, z, bench = c["height"], c["z0"], c["bench"]
    xs = [length*i/8 for i in range(9)]
    road = [z+x*grade for x in xs]
    elev = [r+h*math.cos(math.pi*i/8)/2 if i != 4 else r for i, r in enumerate(road)]
    ext = w+max(abs(t-r) for t, r in zip(elev, road))*k+w
    ref = [[(x, -ext, t), (x, ext, t)] for x, t in zip(xs, elev)]
    ground = [f for a, b in zip(ref, ref[1:]) for f in join("BEFORE", a, b, False)]
    left = [(x, w, t) for x, t in zip(xs, elev)]
    right = [(x, -w, t) for x, t in zip(xs, elev)]
    center = [tuple((a+b)/2 for a, b in zip(p, q)) for p, q in zip(left, right)]
    near(sum(area(t["vertices"]) for t in ground), 2*ext*length)
    for i, p in enumerate(center):
        near(math.dist(p, (xs[i], 0, elev[i])), 0)
        near(math.dist(p, right[i])+math.dist(p, left[i]), 2*w)
    lab.save(19, "从配对边线求中线并赋原地表高程",
             ground + [line("LEFT", left), line("RIGHT", right), line("DRAPE", center),
                       line("CAD_XY", [(x, 0, z) for x in xs])],
             [["桩距_m", "左Y", "右Y", "中Y", "地面Z", "参考面Z"], *[(x, w, -w, y, t, z) for x, y, t in center]],
             f"9 处横断面核对两侧等距，路幅 {2*w:.3f} m，地面投影面积 {2*ext*length:.3f} m²。",
             "已按桩号配对的直线平行边界，横向地面水平。CAD_XY 单独放在参考标高。")

    rows = [["桩距_m", "地面Z", "设计Z", "设计减地_m", "单侧放坡宽_m", "交线绝对Y", "工况", "挖填截面积_m2"]]
    sections, objects = [], [line("DRAPE", center), line("GRADE", [(x, 0, r) for x, r in zip(xs, road)])]
    for x, t, r in zip(xs, elev, road):
        offset = abs(t-r)*k
        tie = w+offset
        section = [(x, -ext, t), (x, -tie, t), (x, -w, r), (x, w, r), (x, tie, t), (x, ext, t)]
        sections.append(section)
        if offset:
            near((tie-w)/abs(t-r), k)
        # Independent shoelace check of road and the two side wedges.
        cross = area([(y, zz) for _, y, zz in section[1:-1]])
        near(cross, abs(t-r)*(2*w+offset))
        rows.append((x, t, r, r-t, offset, tie, "挖" if t>r else "填" if t<r else "交", cross))
    for a, b in zip(sections, sections[1:]):
        near((b[2][2]-a[2][2])/(b[2][0]-a[2][0]), grade)
        for i, layer in enumerate(("RETAIN", "SIDE", "ROAD", "SIDE", "RETAIN")):
            objects += panel(layer, a[i], b[i], b[i+1], a[i+1])
    for j, tag in [(1, "TIE_R"), (2, "EDGE_R"), (3, "EDGE_L"), (4, "TIE_L")]:
        objects.append(line(tag, [s[j] for s in sections]))
    near(sum(area(o["vertices"]) for o in objects if o["type"] == "triangle"), 2*ext*length)
    near(sum(area(o["vertices"]) for o in objects if o["layer"] == "ROAD"), 2*w*length)
    page = Chart("V21", "道路纵断面   /   贴地与设计", "平面桩距向右。竖向按显示倍率放大，横断面与两侧交线见 DXF。",
                 [(x, 4*y) for x, t, r in zip(xs, elev, road) for y in (t, r)])
    for arr, color in [(elev, GOLD), (road, TEAL)]:
        pts = [(x, 4*y) for x, y in zip(xs, arr)]
        page.plot(pts, color, 2.5)
        for x, y in (pts[0], pts[-1]):
            u, v = page.pos(x, y)
            page.text(u, v-9, f"{y/4:.2f}", color, 14, "middle")
    page.legend([(GOLD, "原地面"), (TEAL, "设计线"), (INK, "竖向倍率 4"),
                 (INK, f"水平距 {length:g} m"), (INK, f"纵坡 {grade:.2%}")], 172)
    lab.save(21, "按纵坡建路面、两侧放坡面并接回地表", objects, rows,
             f"设计纵坡 {grade:.3%}，路面投影 {2*w*length:.3f} m²，9 处挖填断面面积复算。",
             "横坡为零，直线定宽。放坡交线按本例横向水平地表求取，未设竖曲线和超高。", svg=page.finish())

    # Bench the uphill (left) cut, stop at the terrain z = zroad + 1.6h.
    sections = []
    for x, level in [(0, z), (length, z+length*grade)]:
        sections.append([(x, y, level+dz) for y, dz in
                         [(-w, 0), (w, 0), (w+k*h, h), (w+k*h+bench, h),
                          (w+1.6*k*h+bench, 1.6*h), (w+1.6*k*h+2*bench, 1.6*h)]])
    objs, rows = [], [["段", "左端Y", "右端Y", "起Z", "止Z", "横距_m", "升高_m"]]
    for i, tag in enumerate(("ROAD", "CUT_1", "BERM", "CUT_2", "GROUND")):
        p, q = sections[0][i:i+2]
        a, b = sections[1][i:i+2]
        dy, dz = q[1]-p[1], q[2]-p[2]
        near(dy, (2*w, h*k, bench, .6*k*h, bench)[i])
        near(dz, (0, h, 0, .6*h, 0)[i])
        near(b[2]-q[2], length*grade)
        rows.append((tag, p[1], q[1], p[2], q[2], dy, dz))
        objs += panel(tag, p, a, b, q)
    objs += [line("SECTION", s) for s in sections]
    lab.save(22, "在路缘向上分两级放坡并保留中间平台", objs, rows,
             f"边坡总升高 {1.6*h:.3f} m，平台 {bench:.3f} m，水平合计 {1.6*k*h+bench:.3f} m。",
             "沿左路缘等截面展开，顶端接平行斜面。未处理复杂山坡、超挖和稳定验算。")

    # A tangent semicircle connects two opposing straight segments.
    radius = 3*w
    count = 24
    path = [(0, 0, 0, 0), (length, 0, 0, length)]
    for j in range(1, count+1):
        a = math.pi*j/count
        path.append((length+radius*math.sin(a), radius*(1-math.cos(a)), a, length+radius*a))
    path.append((0, 2*radius, math.pi, 2*length+radius*math.pi))
    strips, rows = [], [["桩距_m", "X", "Y", "Z", "切向角_deg", "内缘X", "内缘Y", "外缘X", "外缘Y"]]
    for i, (x, y, angle, dist) in enumerate(path):
        t = z+dist*grade
        l, r = [(x-s*math.sin(angle), y+s*math.cos(angle), t) for s in (w, -w)]
        near(math.dist(l, r), 2*w)
        if 0 < i < len(path)-1:
            near(math.dist(l[:2], (length, radius)), radius-w)
            near(math.dist(r[:2], (length, radius)), radius+w)
        strips.append([r, (x, y, t), l])
        rows.append([dist, x, y, t, math.degrees(angle), *l[:2], *r[:2]])
    obs = [f for a, b in zip(strips, strips[1:]) for f in join("ROAD", a, b, False)]
    obs += [line(k, [s[j] for s in strips]) for j, k in enumerate(("OUTER", "AXIS", "INNER"))]
    outline = [s[0] for s in strips]+[s[2] for s in reversed(strips)]
    # Validate the projected boundary independently for non-neighbour intersections.
    validate(spec([line("PLAN", [(x, y, 0) for x, y, _ in outline], True)]))
    near(sum(area(o["vertices"]) for o in obs if o["type"] == "triangle"), area(outline))
    near((strips[-1][1][2]-z)/path[-1][-1], grade)
    lab.save(23, "以半圆回头弯连接反向直段形成之字便道", obs, rows,
             f"内缘半径 {radius-w:.3f} m，圆弧计长全线 {path[-1][-1]:.3f} m，平面外环无自交。",
             "弯道以 24 段弦显示，里程按理论弧长，不含缓和曲线、加宽与转弯校核。")


def dump(lab, c):
    x, y, z, h, k = c["bottom_x"]/2, c["bottom_y"]/2, c["z0"], c["height"], c["dump_ratio"]
    loops = [ring(x, y, z), ring(x-k*h, y-k*h, z+h)]
    faces = shell(loops, "LAND", "DUMP", "TOP")
    rows = [["标高_m", "水平面以下柱容_m3", "堆体累计_m3", "未占空间_m3", "本层水平面积_m2"]]
    for i in range(5):
        u = i*h/4
        capacity = 4*x*y*u
        amount = 4*(x*y*u - (x+y)*k*u*u/2 + k*k*u**3/3)
        rows.append((z+u, capacity, amount, capacity-amount, 4*(x-k*u)*(y-k*u)))
    value = volume(faces)
    near(value, rows[-1][2])
    require(0 < value < rows[-1][1], "堆体超出水平范围")
    faces += [line("HORIZONTAL_LIMIT", ring(x, y, z+h), True)]
    lab.save(24, "对照分级水平库容与收坡堆体体积", faces, rows,
             f"基底水平柱容 {rows[-1][1]:.3f} m³，堆体 {value:.3f} m³，截面积积分与封闭体相符。",
             "平底矩形场界，按垂直假想围边求水平柱容。未考虑开口、地形、松散系数和选址。")


def sweep(layer, profile, quads, path):
    """Extrude a vertical YZ profile between increasing X stations."""
    stations = [[(x, y, z+dz) for y, dz in profile] for x, z in path]
    faces = []
    for a, b in zip(stations, stations[1:]):
        faces += join(layer, a, b)
    for group in quads:
        faces += panel(layer, *(stations[0][i] for i in reversed(group)))
        faces += panel(layer, *(stations[-1][i] for i in group))
    near(volume(faces), area(profile)*(path[-1][0]-path[0][0]))
    return faces


def drainage(lab, c):
    L, W, D, t = c["drain_length"], c["drain_width"], c["drain_depth"], c["lining"]
    z, fall = c["z0"], L*c["drain_grade"]
    # Datum is top of channel. Flat transversal terrain in the excavation width.
    path = [(L*i/4, z-fall*i/4) for i in range(5)]
    bottom = [(x, 0, level-D+t) for x, level in path]
    rows, objects = [["桩距_m", "原地面Z", "衬后沟底Z", "本段降幅_m", "本段纵坡_小数"]], []
    for i, (x, level) in enumerate(path):
        dz = bottom[i-1][2]-bottom[i][2] if i else 0
        if i:
            near(dz/(x-path[i-1][0]), c["drain_grade"])
        rows.append([x, level, bottom[i][2], dz, dz*4/L if i else ""])
    near(bottom[0][2]-bottom[-1][2], fall)
    for y in (-W/2, W/2):
        objects.append(line("BANK", [(x, y, level) for x, level in path]))
    objects += [line("INVERT", bottom), line("TERRAIN", [(x, 0, level) for x, level in path])]
    for (x, a), (u, b) in zip(path, path[1:]):
        objects += panel("GROUND", (x, -W, a), (u, -W, b), (u, W, b), (x, W, a))
    lab.save(25, "沿给定地表定截水沟线位并检查流向", objects, rows,
             f"从 X=0 至 {L:g} m，4 段逐段顺降，总落差 {fall:.3f} m。",
             "只验证平面选线及给定地表的纵向变化。未核汇水范围、排口和过流能力。")

    w = W/2
    outer = [(-w, -D), (w, -D), (w, 0), (-w, 0)]
    inner = [(-w+t, -D+t), (w-t, -D+t), (w-t, 0), (-w+t, 0)]
    lining = outer[:3] + [inner[i] for i in (2, 1, 0, 3)] + outer[3:]
    # A concave U cap: split into trapezoids at the two interior bottom corners.
    ucap = [(0, 1, 4, 5), (1, 2, 3, 4), (0, 5, 6, 7)]
    cap = [(0, 1, 2, 3)]
    rows = [["层", "竖直断面积_m2", "水平长_m", "几何体积_m3", "面数"]]
    objects = []
    for name, profile, indices in (("EXCAVATION", outer, cap), ("LINING", lining, ucap), ("CLEAR", inner, cap)):
        faces = sweep(name, profile, indices, path)
        rows.append((name, area(profile), L, volume(faces), len(faces)))
        objects.extend(faces)
    near(rows[1][3], rows[2][3]+rows[3][3])
    near(rows[2][3], (W*t+2*(D-t)*t)*L)
    page = Chart("V26", "截水沟横断面", "竖直截面   /   沟顶为相对零点。DXF 中单独显示 EXCAVATION、LINING 或 CLEAR，避免重叠。",
                 outer)
    page.plot(outer, RED, 2.5, True)
    page.plot(lining, GOLD, 2, True, GOLD)
    page.plot(inner, TEAL, 2, True, TEAL)
    px, py = page.pos(0, 0)
    page.text(px, py-15, f"外宽 {W:g} m", INK, 16, "middle")
    page.text(px, page.pos(0, -D)[1]+26, f"底厚 {t:g} m", GOLD, 16, "middle")
    page.legend([(RED, f"开挖 {rows[1][3]:.3f} m³"), (GOLD, f"衬砌 {rows[2][3]:.3f} m³"),
                 (TEAL, f"净空 {rows[3][3]:.3f} m³"), (INK, f"外深 {D:g} m"), (INK, f"水平长 {L:g} m")], 165, 38)
    lab.save(26, "分别扫掠开挖、U 形衬砌、过水净空三个体", objects, rows,
             f"各层闭合。开挖 {rows[1][3]:.3f} = 衬砌 {rows[2][3]:.3f} + 净空 {rows[3][3]:.3f} m³。",
             "等截面直沟，竖直剖切、水平计长。三个体有重叠，切勿合并求和。", svg=page.finish())

    drop = c["chute_drop"]
    fixed = [(L*i/4, z-f*drop) for i, f in enumerate((0, .15, .46, .79, 1))]
    original = list(fixed)
    original[2] = (L/2, z-1.1*drop)
    objects = sweep("REVISED", lining, ucap, fixed)
    rows = [["桩距_m", "原净底Z", "修订净底Z", "修订量_m", "原顺降坡度_小数", "修订顺降坡度_小数"]]
    for i, ((x, a), (u, b)) in enumerate(zip(original, fixed)):
        s = (original[i-1][1]-a)*4/L if i else ""
        v = (fixed[i-1][1]-b)*4/L if i else ""
        rows.append([x, a-D+t, b-D+t, b-a, s, v])
    old_count = sum(r[4] < 0 for r in rows[2:])
    require(old_count == 1 and min(r[5] for r in rows[2:]) > 0, "溜槽局部反坡")
    near(math.fsum(r[5]*L/4 for r in rows[2:]), drop)
    near(rows[1][3], 0)
    near(rows[-1][3], 0)
    page = Chart("V72", "溜槽纵断面修订", "桩距向右   /   比较同一水平位置的净底标高，竖向倍率 2。直槽衬砌仅保留修订后的封闭体。",
                 [(r[0], 2*r[1]) for r in rows[1:]])
    for j, name, color in [(1, "OLD", RED), (2, "FIX", TEAL)]:
        objects.append(line(name, [(r[0], 0, r[j]) for r in rows[1:]]))
        page.plot([(r[0], 2*r[j]) for r in rows[1:]], color, 2.5, dash="6,4" if j == 1 else "")
        px, py = page.pos(rows[3][0], 2*rows[3][j])
        page.text(px, py + (22 if j == 1 else -10), f"Z {rows[3][j]:.3f}", color, 14, "middle")
    page.legend([(RED, "原净底  1 段反坡"), (TEAL, "修订后  逐段下降"),
                 (INK, f"中点抬高 {rows[3][3]:.3f} m"), (INK, f"总降幅 {drop:g} m")], 169, 35)
    lab.save(72, "修订溜槽中点反坡，重新扫掠衬砌", objects, rows,
             f"首尾不动，反坡段 {old_count}→0，总落差 {drop:.3f} m，衬砌 {volume(objects[:-2]):.3f} m³。",
             "合成折坡直槽，修订点按示例比例给定。未据此确定实际溜槽线形、消能或结构。", svg=page.finish())


def run(out, config=None):
    c = settings(config)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    lab = Lab(out)
    boundary(lab, c)
    cut_fill(lab, c)
    roads(lab, c)
    dump(lab, c)
    drainage(lab, c)
    require(set(lab.results) == set(range(11, 29)) | {72}, "输出课号不完整")
    return dict(sorted(lab.results.items()))


def main():
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--config", type=Path, help="UTF-8 JSON 参数对象")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        options = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
        require(isinstance(options, dict), "参数须为 JSON 对象")
        results = run(args.out, options)
    except (OSError, ValueError) as e:
        parser.exit(2, f"生成失败，保留已有文件。{e}\n")
    for key, result in results.items():
        print(f"V{key}  {result['check']}")


if __name__ == "__main__":
    main()

