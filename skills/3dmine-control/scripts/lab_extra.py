"""可复算的附加课离线教学练习；局部米制，各题独立，不连接 3DMine。"""
import argparse
from collections import Counter, defaultdict
import csv
from html import escape
import io
from itertools import product
import json
import math
from pathlib import Path
import sqlite3
import sys
from xml.etree import ElementTree as ET

if __package__:
    from .geometry_to_dxf import to_dxf
else:
    from geometry_to_dxf import to_dxf


DEFAULT = {
    "panel_m": [60, 40], "clip_m": 12, "scale": 500,
    "drill_grades": [.12, .48, .10, .36], "hole_scale": 500,
    "cell_m": [24, 18], "base_m": 100,
    "surface_a_m": [98, 102, 104, 99, 101], "surface_b_m": [99, 101, 103, 102, 100],
    "a_size_m": [8, 6, 5], "b_size_m": [6, 5, 4], "b_start_m": [4, 3, 2],
    "split_fraction": .375, "move_m": 3,
    "sections": [[0, 0, 10, 8, 6], [12, 1, 11, 10, 5], [30, 4, 9, 4, 3]],
    "powder_holes": [[1, 8], [2, 6], [3, 5]],
    "powder": [[101, 1, 0, 2, .3], [102, 1, 2, 5, .8], [103, 1, 5, 8, .4],
               [104, 2, 0, 1, .2], [105, 2, 1, 4, .5], [106, 2, 4, 6, None],
               [107, 3, 0, 2, .9], [108, 3, 1, 3, .2], [109, 3, 3, 4, .6],
               [109, 3, 4, 5, .4], [110, 3, 5, 7, .1], [111, 9, 0, 1, .7]],
    "flow": [9, 5, 4, 1, 4, 5, 9],
}
INK, JADE, RED, GREY, PALE = "#17344a", "#027b79", "#b94829", "#506276", "#e7f3f1"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def near(a, b, msg):
    require(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-8), f"{msg} ({a} / {b})")


def num(x, lo, hi, key):
    require(type(x) in (int, float) and lo <= x <= hi, f"{key} 需为 {lo} 到 {hi} 的有限数")
    return x


def array(row, n, key):
    require(type(row) is list and len(row) == n, f"{key} 须为 {n} 项列表")
    return row


def params(config):
    if config is None:
        config = {}
    require(isinstance(config, dict) and config.keys() <= DEFAULT.keys(), "需要参数对象，不能有未知键")
    c = {**DEFAULT, **config}
    for k, lo, hi in [("base_m", -5000, 5000), ("scale", 50, 5000),
                      ("hole_scale", 500, 1000), ("move_m", .1, 50), ("split_fraction", .05, .95)]:
        num(c[k], lo, hi, k)
    for k, lo, hi in [("panel_m", 5, 500), ("cell_m", 1, 1000),
                      ("surface_a_m", -5000, 5000), ("surface_b_m", -5000, 5000),
                      ("a_size_m", 1, 100), ("b_size_m", 1, 100), ("b_start_m", .1, 100),
                      ("drill_grades", 0, 100), ("flow", 0, 1000)]:
        for v in array(c[k], len(DEFAULT[k]), k):
            num(v, lo, hi, k)
    for k in ("scale", "hole_scale"):
        require(type(c[k]) is int, k+" 应为整数")
    w, h = c["panel_m"]
    num(c["clip_m"], .1, .45*min(w, h), "clip_m")
    num(1000*w/c["scale"], 68, 152, "图宽 mm")
    num(1000*h/c["scale"], 52, 134, "图高 mm")
    for a, b, start in zip(c["a_size_m"], c["b_size_m"], c["b_start_m"]):
        require(start+.05 <= a <= start+b-.05, "B 须沿三个正方向与 A 的角部部分相交，保留 0.05 m 余量")
    rows = c["sections"]
    require(type(rows) is list and 2 <= len(rows) <= 32, "需要 2～32 个断面")
    for i, row in enumerate(rows):
        for j, v in enumerate(array(row, 5, "sections")):
            num(v, .5 if j >= 3 else -1000, 100 if j >= 3 else 1000, "sections")
        require(not i or row[0]-rows[i-1][0] >= .1, "断面 X 必须递增且相距至少 0.1 m")
    return c


class Lab:
    def __init__(self):
        self.files, self.index = {}, {}

    def put(self, name, data):
        require(name.isascii() and name not in self.files and data, "重名或空文件 "+name)
        if name.endswith(".svg"):
            ET.fromstring(data)
        self.files[name] = data

    def table(self, name, header, rows):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(header.split())
        for row in rows:
            require(len(row) == len(header.split()), name+" 列数不符")
            writer.writerow(row)
        self.put(name, "\ufeff"+stream.getvalue())

    def dxf(self, name, objects):
        self.put(name, to_dxf(dict(schema="3dmine-geometry/1", objects=objects)))

    def add(self, n, effect, check, limit, shared=()):
        files = sorted(k for k in self.files if k.startswith(f"P{n:02}_")) + list(shared)
        require(files and all(k in self.files for k in files), "缺文件")
        self.index[100+n] = dict(effect=effect, files=files, check=check, limit=limit)


def line(layer, vertices, closed=False):
    return dict(type="polyline", layer=layer, vertices=list(vertices), closed=closed)


def faces(layer, tris):
    return [dict(type="triangle", layer=layer, vertices=list(t)) for t in tris]


def label(x, y, s, size=4, color=INK, anchor="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'fill="{color}">{escape(str(s))}</text>')


def rect(x, y, w, h, fill="none", stroke=GREY, sw=.25):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}"/>')


def path(pts, stroke=GREY, sw=.35, fill="none", closed=False):
    p = " ".join(f"{x:.10g},{y:.10g}" for x, y in pts)
    tag = "polygon" if closed else "polyline"
    return (f'<{tag} points="{p}" stroke="{stroke}" stroke-width="{sw}" '
            f'fill="{fill}" stroke-linejoin="round"/>')


def svg(body, w=210, h=148):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" '
            f'viewBox="0 0 {w} {h}" font-family="Microsoft YaHei, sans-serif">'
            + rect(0, 0, w, h, "white", "none") + "".join(body) + "</svg>\n")


def paper(title, subtitle, content, scale, note):
    body = [rect(10, 10, 190, 277, stroke=INK, sw=.6), rect(12, 12, 186, 273),
            label(18, 24, title, 6), label(18, 32, subtitle, 3.6, GREY),
            path([(12, 37), (198, 37)]), *content, path([(12, 254), (198, 254)]),
            label(18, 262, note, 3.5), label(18, 271, f"1∶{scale}   /   A4  100%   /   教学资料", 3.7, JADE),
            label(18, 279, "打印后核对右侧横尺", 3.4, GREY), label(142, 271, "50 mm", 3.4),
            path([(118, 275), (168, 275)], INK, .45)]
    for x in range(118, 169, 5):
        body.append(path([(x, 275), (x, 275+(4 if (x-118) % 10 == 0 else 2))], INK))
    return svg(body, 210, 297)


def area(poly):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(poly, poly[1:]+poly[:1])))/2


def drawing(lab, c):
    w, h = c["panel_m"]
    d, scale = c["clip_m"], c["scale"]
    a, b, t, u = (0, 0, 0), (w, 0, 0), (w, h, 0), (0, h, 0)
    original = [a, b, t, u]
    pick = (w/2, h/2, 0)
    guide = [(w/2, -h/8, 0), (w/2, h*9/8, 0)]
    lab.dxf("P03_create.dxf", [line("PANEL", original, True), line("AXIS", guide),
                              dict(type="point", layer="CENTRE", vertices=[pick])])
    lab.table("P03_points.csv", "id x_m y_m z_m",
              [(k, *p) for k, p in zip("ABCDM", original+[pick])])
    near(math.dist(a, t)/2, math.dist(pick, b), "中心")
    lab.add(3, "创建矩形、越界中线及中心点，量对角线和面积。",
            f"中心 ({w/2:g}, {h/2:g})，对角线 {math.dist(a,t):.6g} m，面积 {area(original):g} m²。",
            "局部水平平面，坐标单位 m，仅演示点线创建与定位。")
    p, q = (w/2, 0, 0), (w/2, h, 0)
    e, f = (w, h-d, 0), (w-d, h, 0)
    left, right = [a, p, q, u], [p, b, e, f, q]
    net = area(left)+area(right)
    near(net, area(original)-d*d/2, "倒角面积")
    lab.dxf("P04_edit.dxf", [line("LEFT", left, True), line("RIGHT", right, True),
                             line("TRIM", [p, q]), line("REMOVED", [e, t, f], True)])
    lab.table("P04_split.csv", "part seq x_m y_m z_m",
              [(k, i, *pt) for k, ring in [("LEFT", left), ("RIGHT", right), ("REMOVED", [e, t, f])]
               for i, pt in enumerate(ring, 1)])
    lab.add(4, "中线截到两边，右上角等距倒角，沿中线拆成两个闭环。",
            f"中线 {h*1.25:g}→{h:g} m，左右 {area(left):g} + {area(right):g} = {net:g} m²。",
            "固定正交边。TRIM 为共边，REMOVED 为检查层，均不计入净面积。", ["P03_create.dxf"])
    s = 1000/scale
    x0, y0 = 105-s*w/2, 126+s*h/2

    def draw(ring, color, fill):
        return path([(x0+s*x, y0-s*y) for x, y, _ in ring], color, .55, fill, True)

    content = [draw(left, JADE, PALE), draw(right, INK, "#edf2fa"), draw([e, t, f], RED, "#ffe6df"),
               label(105, y0-h*s-6, f"X   {w:g} m", 4, INK, "middle"),
               label(105, y0+9, f"Y   {h:g} m", 4, INK, "middle"),
               label(105-s*w/4, 127, "LEFT", 4, JADE, "middle"),
               label(105+s*w/4, 127, "RIGHT", 4, INK, "middle"),
               path([(180, 55), (180, 46), (178, 50), (182, 50), (180, 46)], INK, .4, INK),
               label(180, 44, "北", 3.5, INK, "middle"), path([(20, 215), (190, 215)]),
               label(22, 226, f"左区  {area(left):g} m²     右区  {area(right):g} m²     合计  {net:g} m²"),
               label(22, 236, f"橙色角部扣除  {d*d/2:g} m²      两直角边各 {d:g} m", 4, RED)]
    lab.put("P06_sheet.svg", paper("P06   /   分区平面图", "局部坐标    X 向东    Y 向北    图面上方为北",
                                  content, scale, f"矩形在纸面应量得 {w*s:.4f} × {h*s:.4f} mm"))
    lab.add(6, "把 P04 分区按米换毫米放入 A4 图框，附比例、指北和实体校尺。",
            f"1∶{scale}，图宽 {s*w:.6g} mm，图高 {s*h:.6g} mm，校尺 50 mm。",
            "SVG 纸面几何，未实打印。关闭适应纸张、页眉页脚，核对横尺及图高。", ["P04_edit.dxf"])


def drills(lab, c):
    # 交付/跟做练习/03_钻孔/有效的教学数据快照。化验表未注明品位单位，照录。
    collars = [("ZK01", 1200, 2300, 860, 100), ("ZK02", 1275, 2340, 852, 80)]
    survey = [("ZK01", 0, 45, -75), ("ZK01", 50, 46, -74), ("ZK01", 100, 47, -73),
              ("ZK02", 0, 90, -80), ("ZK02", 80, 92, -78)]
    lith = [("ZK01", 0, 40, "砂岩"), ("ZK01", 40, 100, "灰岩"),
            ("ZK02", 0, 25, "砂岩"), ("ZK02", 25, 80, "灰岩")]
    assays = [(k, a, b, g) for (k, a, b), g in zip(
        [("ZK01", 0, 50), ("ZK01", 50, 100), ("ZK02", 0, 30), ("ZK02", 30, 80)], c["drill_grades"])]
    lab.table("P11_collar.csv", "孔号 东坐标 北坐标 孔口高程 终孔深度", collars)
    lab.table("P11_survey.csv", "孔号 测深 方位角 倾角", survey)
    lab.table("P11_lith.csv", "孔号 从 至 岩性", lith)
    lab.table("P11_assay.csv", "孔号 从 至 品位", assays)
    summary = []
    scale = c["hole_scale"]
    s = 1000/scale
    for k, east, north, elev, depth in collars:
        body = [label(x, 44, txt, 3.8, INK, "middle") for x, txt in
                [(32, "测深 / m"), (66, "岩性"), (117, "品位"), (169, "方位 / 倾角 °")]]
        for md in range(0, depth+1, 10):
            y = 49+md*s
            body += [label(36, y+1.2, md, 3.6, GREY, "end"), path([(38, y), (44, y)], GREY)]
        for x, w, table in [(44, 44, lith), (94, 46, assays)]:
            last = 0
            for hole, a, b, v in table:
                if hole != k:
                    continue
                require(a == last and b > a, "测深区间不连续")
                last = b
                y, length = 49+a*s, (b-a)*s
                fill = {"砂岩": "#ffedc6", "灰岩": "#dce4ea"}.get(v, PALE)
                body += [rect(x, y, w, length, fill), label(x+2, y+5, f"{a}–{b} m", 3.4, GREY),
                         label(x+w/2, y+length/2+1.5, v if table is lith else f"{v:.6g}", 4.3, INK, "middle")]
            near(last, depth, "终孔")
        for hole, md, az, dip in survey:
            if k == hole:
                y = 49+md*s
                body += [path([(145, y), (151, y)]), label(169, y+1.2, f"{az} / {dip}", 3.8, JADE, "middle")]
        avg = math.fsum((b-a)*v for hole, a, b, v in assays if hole == k)/depth
        summary.append((k, depth, depth*s, avg))
        lab.put(f"P11_{k}.svg", paper(f"P11   /   钻孔柱状图    {k}",
                f"E {east} m     N {north} m     孔口高程 {elev} m     终孔测深 {depth} m",
                body, scale, f"纵向按测深，非竖深。品位按原表数值，段长加权均值 {avg:.6g}。"))
    lab.table("P11_check.csv", "hole MD_m print_mm weighted_value", summary)
    lab.add(11, "按测深排布两孔岩性、化验和测斜，分别输出带校尺的 A4 柱状图。",
            "，".join(f"{k} 深 {md} m、纸长 {mm:.6g} mm、加权值 {v:.6g}" for k, md, mm, v in summary)+"。",
            "内置有效练习孔，纵向按测深。品位单位未注明，未推孔迹、换算竖深或实际打印。")


def clip_depth(vertices, sign):
    """在单个 XY 三角形内按线性高差切分。顶点记录 x,y,za,zb,za-zb。"""
    inside = []
    for a, b in zip(vertices, vertices[1:]+vertices[:1]):
        if a[4]*sign >= 0:
            inside.append(a)
        if (a[4] < 0 < b[4]) or (b[4] < 0 < a[4]):
            lo, hi = (a, b) if a[4] < b[4] else (b, a)
            t = -lo[4]/(hi[4]-lo[4])
            x, y, z = [lo[i]+t*(hi[i]-lo[i]) for i in range(3)]
            inside.append((x, y, z, z, 0))
    return [(inside[0], inside[i], inside[i+1]) for i in range(1, len(inside)-1)]


def volumes(lab, c, n):
    w, h = c["cell_m"]
    xy = [(0, 0), (w, 0), (w, h), (0, h), (w/2, h/2)]
    za = c["surface_a_m"]
    zb = [c["base_m"]]*5 if n == 14 else c["surface_b_m"]
    v = [(x, y, a, b, a-b) for (x, y), a, b in zip(xy, za, zb)]
    prefix = f"P{n}_"
    lab.table(prefix+"nodes.csv", "node x_m y_m A_m ref_m delta_m", [(i, *p) for i, p in enumerate(v)])
    lab.dxf(prefix+"surfaces.dxf", [
        obj for z, layer in [(2, "SURF_A"), (3, "PLANE" if n == 14 else "SURF_B")]
        for obj in faces(layer, [[(v[j][0], v[j][1], v[j][z]) for j in (i, (i+1) % 4, 4)] for i in range(4)])])
    rows, tris, parts = [], [], []
    for i in range(4):
        tri = [v[i], v[(i+1) % 4], v[4]]
        a0, net = area(tri), area(tri)*math.fsum(p[4] for p in tri)/3
        if all(p[4] == 0 for p in tri):
            pieces = [("LEVEL", tuple(tri))]
        else:
            pieces = [(kind, sub) for kind, sign in [("POS", 1), ("NEG", -1)] for sub in clip_depth(tri, sign)]
        pos = neg = footprint = 0
        for kind, sub in pieces:
            a = area(sub)
            require(a > 0, "交线过近导致退化，请核对输入精度")
            q = a*math.fsum(abs(p[4]) for p in sub)/3
            footprint += a
            if kind == "POS":
                pos += q
            elif kind == "NEG":
                neg += q
            tris += faces(kind, [[p[:3] for p in sub]])
            parts.append((i, kind, a, q, *[p[4] for p in sub]))
        near(footprint, a0, "水平投影")
        near(pos-neg, net, "净量")
        rows.append((i, a0, pos, neg, net))
    lab.table(prefix+"pieces.csv", "tri part area_m2 abs_m3 d1_m d2_m d3_m", parts)
    lab.table(prefix+"volumes.csv", "tri area_m2 pos_m3 neg_m3 net_m3", rows)
    lab.dxf(prefix+"pieces.dxf", tris)
    pos, neg = (math.fsum(row[i] for row in rows) for i in (2, 3))
    near(pos-neg, w*h*(sum(p[4] for p in v[:4])+2*v[4][4])/6, "全域高差积分")
    name = f"A − 水平面 {zb[0]:g} m" if n == 14 else "A − B"
    body = [label(10, 13, f"P{n}   /   {name}    高差分区", 5.3),
            label(10, 23, f"水平范围 {w:g} × {h:g} m    平面示意    顶点编号自左下逆时针，中心为 4", 3.6, GREY)]
    for tri in tris:
        fill = {"POS": "#ffdad0", "NEG": "#b5e6e2", "LEVEL": "#dae3ed"}[tri["layer"]]
        body.append(path([(19+113*x/w, 125-89*y/h) for x, y, _ in tri["vertices"]], GREY, .25, fill, True))
    for i, (x, y, *_) in enumerate(v):
        body.append(label(19+113*x/w, 126.5-89*y/h, i, 4.2, INK, "middle"))
        body.append(label(147, 41+9*i, f"{i}    {v[i][4]:+.6g} m"))
    body += [label(147, y, f"{txt} {q:.7g} m³", 3.7, col)
             for y, txt, q, col in [(99, "正", pos, RED), (110, "负量绝对值", neg, JADE), (121, "净", pos-neg, INK)]]
    lab.put(prefix+"map.svg", svg(body))
    lab.add(n, "计算单面与水平基准之间的正负体积。" if n == 14 else "计算共网两期曲面体积，按三角形内零差线分区。",
            f"投影 {w*h:g} m²，{name} 正 {pos:.8g}、负量绝对值 {neg:.8g}、净 {pos-neg:.8g} m³。",
            "单值共网 TIN，三角形内线性。未做异网叠置、外推、空洞或直壁处理。正负取决于相减顺序。")


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def cross(a, b):
    return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))


def connected(graph):
    todo = [next(iter(graph))]
    seen = set()
    while todo:
        a = todo.pop()
        if a not in seen:
            seen.add(a)
            todo.extend(graph[a])
    return len(seen) == len(graph)


def topology(tris, expected):
    """Check single genus-zero shell, opposite edge pairing and single vertex links."""
    edges = Counter()
    links = defaultdict(lambda: defaultdict(set))
    surface, sums = [], []
    origin = tris[0][0]
    for a, b, d in tris:
        norm = cross(sub(b, a), sub(d, a))
        require(math.hypot(*norm) > 0, "退化面")
        surface.append(math.hypot(*norm)/2)
        sums.append(dot(sub(a, origin), norm)/6)
        for i, j, k in ((a, b, d), (b, d, a), (d, a, b)):
            edges[i, j] += 1
            links[i][j].add(k)
            links[i][k].add(j)
    require(all(q == 1 and edges[b, a] == 1 for (a, b), q in edges.items()), "开口或重复边")
    require(connected(links) and all(connected(g) and all(len(s) == 2 for s in g.values())
                                     for g in links.values()), "多壳或顶点夹点")
    v, e, f = len(links), len(edges)//2, len(tris)
    require(v-e+f == 2, "欧拉示性数不符")
    vol = math.fsum(sums)
    require(vol > 0, "法向或体积异常")
    near(vol, expected, "封壳体积与独立积分不符")
    return v, e, f, math.fsum(surface), vol, expected


def quad(a, b, d, e):
    return [(a, b, d), (a, d, e)]


def shell(rings):
    tris = quad(*reversed(rings[0]))+quad(*rings[-1])
    for r, s in zip(rings, rings[1:]):
        for i in range(4):
            tris.extend(quad(r[i-1], r[i], s[i], s[i-1]))
    return tris


def box(lo, hi):
    return shell([[(x, y, z) for y, z in [(lo[1], lo[2]), (hi[1], lo[2]), (hi[1], hi[2]), (lo[1], hi[2])]]
                  for x in (lo[0], hi[0])])


def boundary(axes, cells):
    """Keep only faces bordering an unselected interval. Cyclic axes preserve orientation."""
    tris = []
    for cell in sorted(cells):
        for k, step in product(range(3), (-1, 1)):
            neighbor = list(cell)
            neighbor[k] += step
            if tuple(neighbor) in cells:
                continue
            ring = []
            for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
                p = list(cell)
                p[k] += int(step > 0)
                p[(k+1) % 3] += u
                p[(k+2) % 3] += v
                ring.append(tuple(axis[i] for axis, i in zip(axes, p)))
            tris.extend(quad(*(ring if step == 1 else reversed(ring))))
    return tris


SHELL_HEADER = "layer vertices edges faces area_m2 signed_m3 expected_m3"


def solids(lab, c):
    a, b, lo = c["a_size_m"], c["b_size_m"], c["b_start_m"]
    x, y, z = a
    zero = (0, 0, 0)
    va, vb = math.prod(a), math.prod(b)
    p, dx = x*c["split_fraction"], c["move_m"]
    rows, models = [], []
    for k, tris, expected in (("ORIGINAL", box(zero, a), va),
                              ("LEFT", box(zero, (p, y, z)), p*y*z),
                              ("MOVED", box((p+dx, 0, 0), (x+dx, y, z)), (x-p)*y*z)):
        rows.append((k, *topology(tris, expected)))
        if k == "ORIGINAL":
            lab.dxf("P17_start.dxf", faces(k, tris))
        else:
            models.extend(faces(k, tris))
    near(rows[1][-2]+rows[2][-2], rows[0][-2], "分割守恒")
    lab.dxf("P17_edit.dxf", models)
    lab.table("P17_shells.csv", SHELL_HEADER, rows)
    s = 170/(x+dx)
    lab.put("P17_split.svg", svg([label(12, 15, "P17   /   沿 X 切开并平移右段", 5.4),
                label(12, 26, f"沿 X 同比，纵向示意     截面 {y:g} × {z:g} m", 3.8, GREY),
                rect(20, 37, s*x, 30, "#e5eaf2"), path([(20+s*p, 37), (20+s*p, 67)], RED, .6),
                label(20, 75, f"切面 X = {p:.6g} m"), rect(20, 89, s*p, 30, PALE),
                rect(20+s*(p+dx), 89, s*(x-p), 30, "#ffdfd4"),
                label(20, 133, f"左段 {p*y*z:.6g} m³     右段 {(x-p)*y*z:.6g} m³     平移 {dx:g} m")]))
    lab.add(17, "切分长方体 A，单独平移右段，比较切分前后的体积和表面积。",
            f"X={p:.6g} m，平移 {dx:g} m，体积 {rows[1][-2]:.7g} + {rows[2][-2]:.7g} = {va:.7g} m³。",
            "仅轴对齐矩形切面和平移，每层单独闭合，未模拟通用实体编辑器。")
    hi = [u+v for u, v in zip(lo, b)]
    axes = [(0, u, v, w) for u, v, w in zip(lo, a, hi)]
    ca = set(product((0, 1), repeat=3))
    cb = set(product((1, 2), repeat=3))
    common = math.prod(sub(a, lo))
    lab.dxf("P18_inputs.dxf", faces("A", box(zero, a))+faces("B", box(lo, hi)))
    checks, cells_out = [], []
    body = [label(10, 14, "P18   /   布尔运算    水平切片", 5.4),
            label(10, 25, f"Z = {(lo[2]+a[2])/2:.7g} m    取两体重叠高度中点    边线显示分格", 3.8, GREY)]
    for index, (k, cells, expected, text) in enumerate([
            ("INTERSECT", ca & cb, common, "交集"),
            ("UNION", ca | cb, va+vb-common, "并集"),
            ("A_MINUS_B", ca-cb, va-common, "差集 A − B")]):
        tris = boundary(axes, cells)
        checks.append((k, *topology(tris, expected)))
        lab.dxf("P18_"+k.lower()+".dxf", faces(k, tris))
        col = 10+65*index
        body += [label(col, 39, text, 4.3), rect(col, 47, 55, 62, "#f2f5f7"),
                 label(col, 122, f"{checks[-1][-2]:.8g} m³", 4.1, JADE)]
        for cell in sorted(cells):
            bounds = [(ax[i], ax[i+1]) for ax, i in zip(axes, cell)]
            qty = math.prod(v-u for u, v in bounds)
            cells_out.append((k, *(v for pair in bounds for v in pair), qty))
            if cell[2] == 1:
                (x0, x1), (y0, y1) = bounds[:2]
                body.append(rect(col+x0*55/hi[0], 109-y1*62/hi[1],
                                 (x1-x0)*55/hi[0], (y1-y0)*62/hi[1], "#81ccc2"))
        near(sum(row[-1] for row in cells_out if row[0] == k), expected, "布尔分格求和")
    lab.put("P18_slice.svg", svg(body+[label(10, 137, "三图均按相同外包框展示，纵横向分别缩放。数字为整壳体积。", 3.5, GREY)]))
    lab.table("P18_shells.csv", SHELL_HEADER, checks)
    lab.table("P18_cells.csv", "layer x0 x1 y0 y1 z0 z1 volume_m3", cells_out)
    lab.add(18, "按两体各面精确分格，求交、并、A 减 B，移除内部面并检验封壳。",
            f"交 {common:.7g}、并 {va+vb-common:.7g}、差 {va-common:.7g} m³，三壳 V−E+F 均为 2。",
            "限定轴对齐且沿三个正方向角部相交的长方体，拒绝接触、包含、分离和旋转。")


def sections(lab, c):
    rows = c["sections"]
    rings = [[(x, y+i*w/2, z+j*h/2) for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
             for x, y, z, w, h in rows]
    lab.dxf("P19_rings.dxf", [line("RING", ring, True) for ring in rings])
    lab.table("P19_input.csv", "x_m y_m z_m width_m height_m", rows)
    segments = []
    for (x0, _, _, w0, h0), (x1, _, _, w1, h1) in zip(rows, rows[1:]):
        a, m, b = w0*h0, (w0+w1)*(h0+h1)/4, w1*h1
        segments.append((x0, x1, a, m, b, (x1-x0)*(a+4*m+b)/6))
    expected = math.fsum(row[-1] for row in segments)
    tris = shell(rings)
    checks = topology(tris, expected)
    lab.dxf("P19_loft.dxf", faces("LOFT", tris))
    lab.table("P19_volumes.csv", "x0 x1 area0_m2 mid_m2 area1_m2 prism_m3", segments)
    lab.table("P19_shell.csv", SHELL_HEADER, [("LOFT", *checks)])
    body = [label(10, 12, "P19   /   相邻矩形断面封壳", 5.2),
            label(10, 21, f"{len(rows)} 断面     {len(tris)} 三角面     体积 {checks[-2]:.8g} m³     各轴独立缩放", 3.6, GREY)]
    for axis, top, title in ((1, 34, "平面 XY"), (2, 92, "侧面 XZ")):
        low, high = (fn(p[axis] for ring in rings for p in ring) for fn in (min, max))
        lower, upper = [], []
        for r in rings:
            x = 24+170*(r[0][0]-rows[0][0])/(rows[-1][0]-rows[0][0])
            limits = [top+39*(high-fn(p[axis] for p in r))/(high-low) for fn in (min, max)]
            lower.append((x, limits[0]))
            upper.append((x, limits[1]))
        body += [label(12, top-4, title, 3.7), path(lower+upper[::-1], JADE, .55, PALE, True)]
        body.extend(path([a, b]) for a, b in zip(lower, upper))
    lab.put("P19_views.svg", svg(body))
    lab.add(19, "按 X 顺序自动生成矩形断面，同名角点连面并封端，对照分段中截面公式。",
            f"{len(rows)} 断面，{len(tris)} 面，壳体 {checks[-2]:.8g} m³，分段合计 {expected:.8g} m³。",
            "断面始终平行 YZ，宽、高和中心线性变化。无分叉、尖灭、地质推断或通用自交检测。")


def powder(lab, c):
    holes, records = c["powder_holes"], c["powder"]
    limits, flags = {}, defaultdict(set)
    require(type(holes) is list and 1 <= len(holes) <= 24, "岩粉孔数应为 1～24")
    require(type(records) is list and 1 <= len(records) <= 500, "岩粉记录应为 1～500 行")

    def key(v):
        require(type(v) is int and 1 <= v <= 999999, "岩粉孔号或样号应为 1～999999 的整数")

    for item in holes:
        h, length = array(item, 2, "powder_holes")
        key(h)
        require(h not in limits, "重复孔号")
        limits[h] = num(length, .1, 5000, "孔深")
    ids, groups = defaultdict(list), defaultdict(list)
    for i, item in enumerate(records, 1):
        sid, h, a, b, value = array(item, 5, "powder")
        key(sid)
        key(h)
        ids[sid].append(i)
        num(a, -10000, 10000, "从")
        num(b, -10000, 10000, "至")
        if h not in limits:
            flags[i].add("ORPHAN")
        if not 0 <= a < b:
            flags[i].add("BAD_RANGE")
        elif h in limits:
            if b > limits[h]:
                flags[i].add("PAST_END")
            else:
                groups[h].append((a, b, i))
        if value is None:
            flags[i].add("MISSING")
        elif not 0 <= num(value, -10000, 10000, "品位") <= 100:
            flags[i].add("BAD_PCT")
    for rows in ids.values():
        if len(rows) > 1:
            for i in rows:
                flags[i].add("DUP_ID")
    for group in groups.values():
        for a, b, i in group:
            if any(j != i and a < u and t < b for t, u, j in group):
                flags[i].add("OVERLAP")
    raw = [(i, *item, "|".join(sorted(flags[i])) or "OK") for i, item in enumerate(records, 1)]
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("""
            CREATE TABLE holes(hole INTEGER PRIMARY KEY, md_m REAL NOT NULL);
            CREATE TABLE samples(row_id INTEGER PRIMARY KEY, sample INTEGER, hole INTEGER,
                                 start_m REAL, end_m REAL, grade_pct REAL, qc TEXT NOT NULL);
            CREATE VIEW accepted AS SELECT *, end_m-start_m AS len_m FROM samples WHERE qc='OK';
            CREATE VIEW stats AS SELECT h.hole,h.md_m,count(a.row_id) AS n,
                   coalesce(sum(a.len_m),0) AS used_m,h.md_m-coalesce(sum(a.len_m),0) AS absent_m,
                   sum(a.len_m*a.grade_pct)/sum(a.len_m) AS mean_pct
                   FROM holes h LEFT JOIN accepted a ON h.hole=a.hole GROUP BY h.hole;
        """)
        db.executemany("INSERT INTO holes VALUES(?,?)", holes)
        db.executemany("INSERT INTO samples VALUES(?,?,?,?,?,?,?)", raw)
        db.commit()
        require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "岩粉数据库完整性")
        stats = db.execute("SELECT * FROM stats ORDER BY hole").fetchall()
        lab.put("P36_powder.sqlite3", db.serialize())
    finally:
        db.close()
    accepted = [r for r in raw if r[-1] == "OK"]
    length = math.fsum(b-a for _, _, _, a, b, _, _ in accepted)
    total = math.fsum((b-a)*v for _, _, _, a, b, v, _ in accepted)
    near(sum(row[3] for row in stats), length, "数据库样长")
    near(sum(row[3]*(row[5] or 0) for row in stats), total, "数据库品位与样长乘积之和")
    lab.table("P36_qc.csv", "row_id sample hole start_m end_m grade_pct qc", raw)
    lab.table("P36_stats.csv", "hole md_m n used_m absent_m mean_pct", stats)
    body = [label(10, 13, "P36   /   岩粉取样覆盖", 5.2),
            label(10, 23, "每行按该孔总深归一化。绿色为统计段，灰色为空缺或已隔离区间。", 3.6, GREY)]
    for index, (h, md, n, used, absent, mean) in enumerate(stats):
        y = 32+13*index
        text = f"{mean:.5g} %" if mean is not None else "无有效段"
        body += [label(10, y+5, h, 3.6), rect(32, y, 100, 7, "#e5e9ee"),
                 label(137, y+5, f"{used:.5g}/{md:.5g} m   {text}", 3.3)]
        for _, _, hole, a, b, v, _ in accepted:
            if hole == h:
                body.append(rect(32+100*a/md, y, 100*(b-a)/md, 7, JADE, "white"))
    lab.put("P36_coverage.svg", svg(body, h=37+13*len(stats)))
    mean = f"加权 {total/length:.7g}%" if length else "均值留空"
    lab.add(36, "独立建立岩粉样 SQLite 库，隔离冲突样段，按有效段长汇总孔内覆盖和品位。",
            f"{len(records)} 行，采用 {len(accepted)}，隔离 {len(records)-len(accepted)}，有效 {length:g} m，{mean}。",
            "合成岩粉孔，品位为百分数。重复号和重叠段双方均隔离，不补空样、不作资源估算。")


def network(lab, c):
    xy = {"S": (20, 76), "A": (55, 76), "B": (101, 43),
          "C": (101, 109), "D": (147, 76), "T": (182, 76)}
    links = ["SA", "AB", "AC", "BC", "BD", "CD", "DT"]
    inc, out = Counter(), Counter()
    forward, back = {k: set() for k in xy}, {k: set() for k in xy}
    body = [label(10, 13, "P47   /   抽象有向网络    3DVent 入门概念", 5.2),
            label(10, 23, "合成无量纲数值。蓝绿为正值边，灰色为零值边。仅核对通路和节点收支。", 3.5, GREY)]
    rows = []
    for (a, b), q in zip(links, c["flow"]):
        rows.append((a, b, q))
        out[a] += q
        inc[b] += q
        if q:
            forward[a].add(b)
            back[b].add(a)
        ax, ay = xy[a]
        bx, by = xy[b]
        dist = math.dist(xy[a], xy[b])
        u, v = (bx-ax)/dist, (by-ay)/dist
        x, y = bx-7*u, by-7*v
        col = JADE if q else GREY
        body += [path([(ax, ay), (x, y)], col, .55),
                 path([(x, y), (x-4*u-1.5*v, y-4*v+1.5*u), (x-4*u+1.5*v, y-4*v-1.5*u)], col, .4, col, True),
                 label((ax+bx)/2+(4 if ax == bx else 0), (ay+by)/2-3, f"{q:.5g}", 4, col,
                       "start" if ax == bx else "middle")]
    def reachable(graph, start):
        seen, todo = set(), [start]
        while todo:
            node = todo.pop()
            if node not in seen:
                seen.add(node)
                todo.extend(graph[node])
        return seen
    active = reachable(forward, "S") & reachable(back, "T")
    balances = []
    for k, (x, y) in xy.items():
        delta = inc[k]-out[k]
        balances.append((k, inc[k], out[k], delta, int(k in active)))
        col = RED if (k not in active or k not in ("S", "T") and abs(delta) > 1e-9) else INK
        body += [rect(x-6, y-6, 12, 12, col, col), label(x, y+1.6, k, 4.5, "white", "middle")]
    residual = max(abs(r[3]) for r in balances if r[0] not in ("S", "T"))
    near(math.fsum(r[3] for r in balances), 0, "有向网络全节点记账")
    text = (f"源 {out['S']:.6g}，汇 {inc['T']:.6g}，在正值源汇路径上的节点 {len(active)}/6，"
            f"内部最大收支差绝对值 {residual:.6g}。")
    lab.put("P47_network.svg", svg(body+[label(10, 135, text, 3.6, INK)]))
    lab.table("P47_edges.csv", "source target abstract_value", rows)
    lab.table("P47_nodes.csv", "node incoming outgoing in_minus_out on_path", balances)
    lab.add(47, "检查虚构有向图的源汇连通性和中间节点守恒，标红断路或收支异常。",
            text, "固定抽象图，仅作概念导入。无量纲，不计算通风参数，不连接 3DVent 或指导现场操作。")


def run(out, config=None):
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    c = params(config)
    lab = Lab()
    lab.put("parameters.json", json.dumps(c, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
    drawing(lab, c)
    drills(lab, c)
    volumes(lab, c, 14)
    volumes(lab, c, 15)
    solids(lab, c)
    sections(lab, c)
    powder(lab, c)
    network(lab, c)
    require(set(lab.index) == {103, 104, 106, 111, 114, 115, 117, 118, 119, 136, 147}, "课程缺漏")
    lab.put("readme.txt", "附加课 P03～P47 中的 11 组离线练习。全部使用教学数据，各题独立。\n"
            "DXF R12 局部米制，Z 向上。CSV 为 UTF-8 BOM，P36 附 SQLite 库。\n"
            "P06 与 P11 使用 A4 纵向 100% 打印，核对 50 mm 校尺。其他 SVG 为示意图。\n"
            "parameters.json 可作下一轮配置，详细方法见技能 references/lab-extra.md。\n"
            "未调用原生软件，不能用于工程或现场决策。\n")
    out.mkdir(parents=True, exist_ok=False)
    for name, data in lab.files.items():
        with (out/name).open("xb") as stream:
            stream.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    return dict(sorted(lab.index.items()))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else None
        if args.config:
            require(isinstance(cfg, dict), "参数文件顶层须为 JSON 对象")
        result = run(args.out, cfg)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    for k, obj in result.items():
        print(f"P{k-100:02}  {obj['check']}")
