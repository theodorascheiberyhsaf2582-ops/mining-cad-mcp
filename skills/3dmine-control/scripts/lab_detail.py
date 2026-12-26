"""十讲关键操作的合成对照。全部离线，固定局部米制，未调用 3DMine。"""
import argparse
from collections import defaultdict
import csv
import io
import json
import math
from pathlib import Path
import struct
import sys

if __package__:
    from . import bundle_dxf as bundle
    from . import lab_extra as base
    from .geometry_to_dxf import validate
else:
    import bundle_dxf as bundle
    import lab_extra as base
    from geometry_to_dxf import validate

require, near, line, faces = base.require, base.near, base.line, base.faces
dot, cross, sub, quad = base.dot, base.cross, base.sub, base.quad


class Lessons(base.Lab):
    """使用与拼图相同的 R12 写法，每个连通面一张共享索引网。"""
    def dxf(self, name, objects):
        kinds = dict(point="points", polyline="lines", triangle="faces")
        groups = defaultdict(list)
        for obj in validate(dict(schema="3dmine-geometry/1", objects=objects)):
            groups[obj["layer"]].append(bundle.Entity(kinds[obj["type"]],
                tuple(obj["vertices"]), obj.get("closed", False)))
        parts = {k: bundle._components([e for e in g if e.kind == "faces"])
                 for k, g in groups.items()}
        self.put(name, bundle._encode(groups, parts))

    def finish(self, n, effect, check, limit):
        names = sorted(k for k in self.files if k.startswith(f"D{n:02}_"))
        require(any(f.endswith(".dxf") for f in names) and any(f.endswith(".csv") for f in names),
                "缺练习素材")
        self.index[200+n] = dict(effect=effect, files=names, check=check, limit=limit)


def point(layer, p):
    return dict(type="point", layer=layer, vertices=[p])


def rectangle(x0, y0, x1, y1, z):
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def grid(xs, ys, z):
    nodes = {(x, y): (x, y, z(x, y)) for x in xs for y in ys}
    return [t for a, b in zip(xs, xs[1:]) for c, d in zip(ys, ys[1:])
            for t in quad(nodes[a, c], nodes[b, c], nodes[b, d], nodes[a, d])]


def hits(tris, x, y):
    """垂线与三角片求交，竖壁无唯一交点。相邻片共边按同一高程合并。"""
    heights = []
    for a, b, c in tris:
        u, v, p = sub(b, a), sub(c, a), sub((x, y, 0), a)
        d = cross(u, v)[2]
        if not d:
            continue
        s, t = cross(p, v)[2]/d, cross(u, p)[2]/d
        if min(s, t, 1-s-t) >= -1e-10:
            z = a[2]+s*u[2]+t*v[2]
            if not any(abs(z-old) < 1e-8 for old in heights):
                heights.append(z)
    return sorted(heights)


def height(tris, x, y):
    z, = hits(tris, x, y)
    return z


def texture(lab):
    # 坐标按像素中心，从左上计数。BMP 的正高度要求倒序写行。
    colors = {"NW": (207, 53, 41), "NE": (34, 99, 186), "SW": (20, 133, 93),
              "SE": (238, 148, 12), "C": (139, 57, 173)}
    marks = dict(NW=(20, 20), NE=(220, 20), SW=(20, 140), SE=(220, 140), C=(100, 60))
    w, h = 241, 161
    row = (3*w+3)//4*4
    size = row*h
    bmp = bytearray(struct.pack("<2sIHHI", b"BM", size+54, 0, 0, 54))
    bmp.extend(struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, size, 0, 0, 0, 0))
    for v in reversed(range(h)):
        for u in range(w):
            rgb = (249, 247, 234)
            if not (u % 20 and v % 20):
                rgb = (159, 181, 186)
            if not (u % 40 and v % 40):
                rgb = (56, 89, 108)
            for k, (i, j) in marks.items():
                a, b = abs(u-i), abs(v-j)
                if max(a, b) <= 7 and min(a, b) <= 1:
                    rgb = colors[k]
            bmp.extend(reversed(rgb))
        bmp.extend(bytes(row-w*3))
    require(len(bmp) == size+54, "BMP 行填充不符")
    lab.put("D03_grid.bmp", bytes(bmp))
    tin = grid(range(0, 61, 5), range(0, 41, 5), lambda x, y: 100+min(x, 60-x)/5+y/10)
    rows, objs = [], faces("D03_TIN", tin)
    for k, (u, v) in marks.items():
        x, y = u/4, 40-v/4
        z = height(tin, x, y)
        rows.append((k, *colors[k], u, v, x, y, z))
        objs.append(point("D03_MARK", (x, y, z)))
    near(rows[-1][-1], 107.5, "偏心点")
    lab.table("D03_control.csv", "id R G B u_px v_px X_m Y_m Z_m", rows)
    lab.dxf("D03_surface.dxf", objs)
    lab.finish(3, "用带五个彩色十字的 BMP 对位折坡三角网，检查方向和比例。",
               "像素中心间距 0.25 m，红蓝相距 50 m，紫心 (25,25,107.5)。",
               "仅给底图和对位目标，DXF 不嵌入材质。")


def logs(lab):
    src = base.Lab()
    base.drills(src, base.DEFAULT)
    for k, content in src.files.items():
        lab.put("D"+k[1:], content)

    def rows(name):
        return list(csv.reader(io.StringIO(src.files[f"P11_{name}.csv"])))[1:]

    cols = [("MD", "survey", "测深", "测深", 32, 38, 44),
            ("lith", "lith", "从", "至", 66, 44, 88),
            ("grade", "assay", "从", "至", 117, 94, 140),
            ("az_dip", "survey", "测深", "测深", 169, 145, 151)]
    scale = base.DEFAULT["hole_scale"]
    lab.table("D11_format.csv", "column table start end headingX_mm x0_mm x1_mm y0_mm denominator",
              [(*c, 49, scale) for c in cols])
    # 与纸图同一比例的无字框线。DXF 以米计，纸左上为原点、向下为负。
    objs, audit = [], []
    for i, (hole, *_, depth) in enumerate(rows("collar")):
        for col, table, _, _, _, a, b in cols:
            segments = []
            if col == "MD":
                segments = [(v, v) for v in range(0, int(depth)+1, 10)]
            else:
                for ident, start, end, *_ in rows(table):
                    if ident == hole:
                        segments.append((float(start), float(end if col != "az_dip" else start)))
            for p, q in segments:
                y, z = 49+p*1000/scale, 49+q*1000/scale
                require(49 <= y <= z <= 254, "纸长不足")
                audit.append((hole, col, p, q, y, z))
                x0, x1 = (a+i*210)/1000, (b+i*210)/1000
                if y == z:
                    objs.append(line("D11_TICKS", [(x0, -y/1000, 0), (x1, -y/1000, 0)]))
                else:
                    objs.append(line("D11_"+col.upper(), rectangle(x0, -z/1000, x1, -y/1000, 0), True))
    lab.dxf("D11_frames.dxf", objs)
    lab.table("D11_reuse.csv", "hole column from_md to_md startY_mm endY_mm", audit)
    lab.finish(11, "先在 ZK01 建栏位，按同一格式换孔，用 A4 纸图核查 ZK02。",
               "1∶500，第二孔岩性和品位分界分别距孔口 50、60 mm，终孔距孔口 160 mm。",
               "格式表是核对清单，.glog 须在原程序另存并重新载入。")



def plane_cut(tris, dim, value):
    """平行于坐标轴的切片。本练习避开共面整片。"""
    cuts = set()
    for t in tris:
        pts = set()
        for a, b in zip(t, t[1:]+t[:1]):
            if a[dim] == value:
                pts.add(a)
            if min(a[dim], b[dim]) < value < max(a[dim], b[dim]):
                if a[dim] > b[dim]:
                    a, b = b, a
                s = (value-a[dim])/(b[dim]-a[dim])
                pts.add(tuple(x+s*(y-x) for x, y in zip(a, b)))
        require(len(pts) < 3, "本例不处理共面整片")
        if len(pts) == 2:
            cuts.add(tuple(sorted(pts)))
    return sorted(cuts)


def drape(lab):
    z = {0: 100, 10: 106, 20: 98, 30: 103}
    tin = grid(list(z), [0, 12], lambda x, y: z[x]+y/6)
    pts = sorted(set(p for pair in plane_cut(tin, 1, 6) for p in pair))
    require([p[0] for p in pts] == list(range(0, 31, 5)), "落面节点缺漏")
    path = [(0, 6, 115), (30, 6, 115)]
    dot_z = height(tin, 15, 3)
    lab.dxf("D12_input.dxf", faces("D12_TIN", tin)+
            [line("D12_SOURCE", path), point("D12_DOT", (15, 3, 115))])
    lab.dxf("D12_result.dxf", [line("D12_DRAPE", pts), line("D12_CHORD", [pts[0], pts[-1]]),
                               point("D12_DOWN", (15, 3, dot_z))])
    rows = []
    for x, y, h in pts:
        near(height(tin, x, y), h, "切面点")
        chord = pts[0][2]+x*(pts[-1][2]-pts[0][2])/30
        rows.append(("line", x, y, 115, h, chord, h-chord))
    near(max(abs(r[-1]) for r in rows), 5, "端点法漏差")
    rows.append(("point", 15, 3, 115, dot_z, "", ""))
    lab.table("D12_drop.csv", "type X Y rawZ TIN_Z chordZ TIN_minus_chord", rows)
    lab.finish(12, "并排比较仅改端点与在网边交点内插两种落面结果。",
               "7 个线节点，X=10、20 m 处贴地高程 107、99 m，孤点 Z=102.5 m。",
               "共面片内的多余节点可被合并，按折坡处和沿线高程验收。")


def contours(lab):
    corner = rectangle(0, 0, 40, 32, 100)
    tin = [(p, q, (16, 12, 108)) for p, q in zip(corner, corner[1:]+corner[:1])]
    lab.dxf("D13_peak.dxf", faces("D13_TIN", tin))
    objs, rows = [], []
    for z in [102, 104, 106]:
        edges = plane_cut(tin, 2, z)
        adj = defaultdict(set)
        for a, b in edges:
            adj[a].add(b)
            adj[b].add(a)
        require(all(len(v) == 2 for v in adj.values()), "等值线分支")
        ring = [min(adj)]
        while len(ring) < len(edges):
            ring.append(min(adj[ring[-1]]-set(ring)))
        require(ring[0] in adj[ring[-1]], "等值线未闭合")
        if cross(sub(ring[1], ring[0]), sub(ring[2], ring[1]))[2] < 0:
            ring[1:] = ring[:0:-1]
        area = base.area(ring)
        near(area, 1280*((108-z)/8)**2, "相似面积")
        for i, (x, y, _) in enumerate(ring):
            near(height(tin, x, y), z, "等值线节点")
            rows.append((z, i+1, x, y, area))
        objs.append(line("D13_Z"+str(z), ring, True))
    lab.table("D13_levels.csv", "Z_m vertex X_m Y_m ring_area_m2", rows)
    lab.dxf("D13_contours.dxf", objs)
    lab.finish(13, "在偏心四棱锥 DTM 上取 Z 等值线，闭合后回查面积与高程。",
               "范围 100～108 m，102、104、106 m 三圈投影面积依次为 720、320、80 m²。",
               "仅示范线性内插，不覆盖整片等高、鞍点或圆滑重采样。")


def sections(lab):
    above = grid([0, 60], [0, 20], lambda x, y: 100+(x-30)/5)
    ref = grid([0, 60], [0, 20], lambda x, y: 100)
    lab.dxf("D14_input.dxf", faces("D14_A", above)+faces("D14_B", ref)+
            [line("D14_LIMIT", rectangle(10, 2, 50, 18, 100), True)])
    objs, areas, volumes = [], [], []
    for x in range(10, 51, 10):
        bot = [(x, y, height(ref, x, y)) for y in (2, 18)]
        top = [(x, y, height(above, x, y)) for y in (2, 18)]
        objs.append(line("D14_TRACE", bot))
        dif = [a[2]-b[2] for a, b in zip(top, bot)]
        near(dif[0], dif[1], "本例断面等厚")
        area = 16*sum(dif)/2
        if area:
            objs.append(line("D14_POS" if area > 0 else "D14_NEG", bot+top[::-1], True))
        areas.append((x, x-10, top[0][2], bot[0][2], max(0, area), max(0, -area)))
    for a, b in zip(areas, areas[1:]):
        dx = b[0]-a[0]
        volumes.append((a[0], b[0], dx, *((a[i]+b[i])*dx/2 for i in (4, 5))))
    for i in (3, 4):
        near(sum(r[i] for r in volumes), 16*20*4/2, "楔体体积")
    lab.table("D14_areas.csv", "X_m chainage_m Z_A Z_B positive_m2 negative_abs_m2", areas)
    lab.table("D14_volumes.csv", "X_from X_to spacing_m positive_m3 negative_abs_m3", volumes)
    lab.dxf("D14_sections.dxf", objs)
    lab.finish(14, "按矩形边界切五个南北向断面，用平均端面积分别累加正负量。",
               "X=10～50 m，间隔 10 m，净面积序列 −64、−32、0、32、64 m²，正负各 640 m³。",
               "本例过零处恰有断面，变化非线性时需加密或改用三角网对照。")


def envelopes(lab):
    # 两张平面沿 x=10 相交，裁片逐一保留，复用完全相同的交线。
    def za(x, y):
        return 100+(x-10)/2+y/4

    def zb(x, y):
        return 100-(x-10)/2+y/4

    ys = [0, 12]
    a, b = [grid([0, 20], ys, f) for f in (za, zb)]
    lab.dxf("D15_pair.dxf", faces("D15_A", a)+faces("D15_B", b))
    pieces, rows, both = [], [], []
    for label, func in (("HI", max), ("LO", min)):
        merged = []
        for x in (0, 10):
            mid = x+5
            src = "A" if func(za(mid, 0), zb(mid, 0)) == za(mid, 0) else "B"
            part = grid([x, x+10], ys, za if src == "A" else zb)
            pieces += faces("D15_"+src+"_"+label, part)
            merged.extend(part)
        both += faces("D15_"+label, merged)
        for x in (0, 5, 10, 15, 20):
            for y in (0, 6, 12):
                az, bz = height(a, x, y), height(b, x, y)
                z = height(merged, x, y)
                near(z, func(az, bz), "包络错误")
                rows.append((label, x, y, az, bz, z, "AB" if az == bz else "A" if z == az else "B"))
    both.append(line("D15_SEAM", [(10, y, za(10, y)) for y in ys]))
    lab.dxf("D15_parts.dxf", pieces)
    lab.dxf("D15_envelopes.dxf", both)
    lab.table("D15_compare.csv", "envelope X Y Z_A Z_B Z_result source", rows)
    lab.finish(15, "先看选面次序与四个裁片，再逐侧拼出上、下包络。",
               "X=10 m 为交线，左侧上部取 B，右侧取 A。在 (15,6) 上下两面为 104、99 m。",
               "上、下包络各为完整拼面。原命令可能只输出相对首选面的裁片。")



def roof_floor(lab):
    def ring(x):
        return [(x, 0, 90+x/4), (x, 12, 91+x/4), (x, 12, 104+x/8), (x, 0, 102+x/8)]

    shell = base.shell([ring(0), ring(24)])
    base.topology(shell, 24*12*11)
    lab.dxf("D18_body.dxf", faces("D18_BODY", shell))
    xs, ys = range(0, 25, 6), range(0, 13, 3)
    rows, points, surfaces, nodes = [], [], [], {}
    for x in xs:
        for y in ys:
            bot, top = hits(shell, x, y)
            near(bot, 90+x/4+y/12, "底界")
            near(top, 102+x/8+y/6, "顶界")
            rows.append((x, y, top, bot, top-bot))
            nodes[x, y] = bot, top
    for i, key in enumerate(["BOT", "TOP"]):
        points += [point("D18_P_"+key, (x, y, z[i])) for (x, y), z in nodes.items()]
        tin = grid(xs, ys, lambda x, y: nodes[x, y][i])
        surfaces += faces("D18_"+key, tin)
    lab.dxf("D18_surfaces.dxf", surfaces)
    lab.dxf("D18_points.dxf", points)
    lab.table("D18_grid.csv", "X Y Z_top Z_bottom thickness_m", rows)
    lab.finish(18, "按 X、Y 两个步距垂向穿过实体，分出顶底板面和同位网格点。",
               "6×3 m 步距，含外边界各 25 点。中心顶 104.5、底 93.5、厚 11 m，体积 3168 m³。",
               "一个 XY 只有一个实心区间，边缘取顶底板端点，多层或悬挑应逐层识别。")


def smooth(lab):
    # 每个断面是等宽的矩形，沿 X 对上下边界和横向中心作分段保形 Hermite 插值。
    raw = [(0, 0, 92, 96), (10, 2, 93, 100), (20, 1, 92, 102),
           (30, -1, 89, 97), (40, -2, 91, 97), (50, 1, 93, 96)]

    def tangent(i, k):
        a = raw[i][k]-raw[max(0, i-1)][k]
        b = raw[min(5, i+1)][k]-raw[i][k]
        if i in (0, 5):
            return a+b
        return 2*a*b/(a+b) if a*b > 0 else 0

    def interp(i, t, k):
        a, b = raw[i][k], raw[i+1][k]
        v = (a+(b-a)*t*t*(3-2*t)+t*(1-t)*((1-t)*tangent(i, k)-t*tangent(i+1, k)))
        require(min(a, b) <= v <= max(a, b), "细分后越界")
        return v

    def ring(s):
        x, y, lo, hi = s
        require(hi > lo, "剖面倒置")
        return [(x, y-4, lo), (x, y+4, lo), (x, y+4, hi), (x, y-4, hi)]

    fine = [(10*i+2.5*j, *(interp(i, j/4, k) for k in (1, 2, 3)))
            for i in range(5) for j in range(4)]+[raw[-1]]
    require(fine[::4] == raw, "控制剖面发生位移")
    lab.dxf("D19_sections.dxf", [line("D19_CTRL", ring(s), True) for s in raw])
    stats = []
    for key, data in (("RAW", raw), ("SMOOTH", fine)):
        rings = [ring(s) for s in data]
        shell = base.shell(rings)
        areas = [8*(hi-lo) for x, y, lo, hi in data]
        v = sum((b[0]-a[0])*(u+w)/2 for a, b, u, w in zip(data, data[1:], areas, areas[1:]))
        stats.append(("D19_"+key, *base.topology(shell, v)))
        lab.dxf("D19_"+key.lower()+".dxf", faces("D19_"+key, shell))
    lab.table("D19_rings.csv", "X Y_center Z_bottom Z_top width_m area_m2 is_control",
              [(*s, 8, 8*(s[3]-s[2]), int(i % 4 == 0)) for i, s in enumerate(fine)])
    lab.table("D19_audit.csv", base.SHELL_HEADER, stats)
    lab.finish(19, "固定六道剖面，沿走向每段细分为四段，比较两具闭壳。",
               f"6→21 道，原剖面角点位移 0。体积 {stats[0][-1]:g}→{stats[1][-1]:g} m³。",
               "本例仅平滑剖面之间的变化，采用分段 Hermite 示范，未复刻原生细分算法。")


def solve(a, rhs):
    m = [list(row)+[b] for row, b in zip(a, rhs)]
    for k in range(len(m)):
        j = max(range(k, len(m)), key=lambda i: abs(m[i][k]))
        m[j], m[k] = m[k], m[j]
        pivot = m[k][k]
        require(abs(pivot) > 1e-12, "克里格方程奇异")
        m[k] = [x/pivot for x in m[k]]
        for j, row in enumerate(m):
            if j != k:
                m[j] = [x-row[k]*y for x, y in zip(row, m[k])]
    solution = [row[-1] for row in m]
    for row, b in zip(a, rhs):
        near(dot(row, solution), b, "克里格残差")
    return solution


def krige(lab, reach):
    # 普通点克里格。XY 是距离坐标，Z 是待估变量，全局 5 个邻样。
    samples = [(0, 0, 101), (20, 0, 104), (20, 20, 103), (0, 20, 100), (10, 10, 107)]
    axis = range(0, 21, 5)

    def gamma(p, q):
        t = min(1., math.dist(p[:2], q[:2])/reach)
        return 9*(1.5*t-.5*t**3)

    system = [[gamma(p, q) for q in samples]+[1] for p in samples]+[[1]*5+[0]]
    rows, est = [], {}
    for x in axis:
        for y in axis:
            rhs = [gamma((x, y), q) for q in samples]+[1]
            *weights, mu = solve(system, rhs)
            near(sum(weights), 1, "无偏约束")
            z = dot(weights, [p[2] for p in samples])
            var = dot(weights, rhs[:-1])+mu
            require(var >= -1e-9, "估值方差异常")
            for a, b, h in samples:
                if (x, y) == (a, b):
                    near(z, h, "未回代样点")
                    near(var, 0, "样点方差")
                    z, var = h, 0
            est[x, y] = z
            rows.append((x, y, z, var, *weights, sum(weights), mu))
    lab.table("D20_samples.csv", "id X Y Z", [(i+1, *p) for i, p in enumerate(samples)])
    lab.table("D20_model.csv", "model nugget_m2 sill_m2 range_m step_m neighbors",
              [("spherical", 0, 9, reach, 5, 5)])
    lab.table("D20_grid.csv", "X Y Z_est variance_m2 w1 w2 w3 w4 w5 sum_w mu", rows)
    lab.dxf("D20_input.dxf", [point("D20_SAMPLE", p) for p in samples])
    lab.dxf("D20_result.dxf", [point("D20_NODE", (*p, z)) for p, z in est.items()]+
            faces("D20_OK", grid(axis, axis, lambda x, y: est[x, y])))
    lab.finish(20, "以 Z 为变量在 XY 网格上做普通点克里格，同时输出点与三角网。",
               f"5 个样点，25 个节点，32 片面，权重和 1。(5,5) 估值 {est[5,5]:.5f} m。",
               "使用指定的球状模型与全部五点，未拟合变异函数，不能据此判断工程精度。")



def ellipsoid(lab, roll):
    # 东、北、上。长轴从正北顺时针，正俯角向下，滚转绕正长轴按右手法则。
    az, plunge = 35, 24
    a, d, r = map(math.radians, (az, plunge, roll))
    center = (30, 40, 100)
    radii = (20, 10, 5)
    major = (math.cos(d)*math.sin(a), math.cos(d)*math.cos(a), -math.sin(d))
    left = (-math.cos(a), math.sin(a), 0)
    middle = tuple(math.cos(r)*x+math.sin(r)*y for x, y in zip(left, cross(major, left)))
    axes = [major, middle, cross(major, middle)]
    for i, u in enumerate(axes):
        for j, v in enumerate(axes):
            near(dot(u, v), int(i == j), "椭球轴不正交")

    def world(local):
        return tuple(c+sum(q*l*u[i] for q, l, u in zip(local, radii, axes))
                     for i, c in enumerate(center))

    def normalized(p):
        return [dot(sub(p, center), u)/length for u, length in zip(axes, radii)]

    def wire(pts):
        curve = [world(p) for p in pts]
        for p in curve:
            near(math.hypot(*normalized(p)), 1, "椭球线框偏离")
        return line("D26_WIRE", curve, True)

    angles = [math.tau*i/48 for i in range(48)]
    objs, rows = [], []
    for i, u in enumerate(axes):
        end = [world([sign*int(i == j) for j in range(3)]) for sign in (-1, 1)]
        objs.append(line(f"D26_AXIS{i+1}", end))
        rows.append((i+1, radii[i], *u, *end[0], *end[1]))
    for i in range(6):
        phi = math.pi*i/6
        objs.append(wire([(math.cos(t), math.sin(t)*math.cos(phi), math.sin(t)*math.sin(phi))
                          for t in angles]))
    for i in range(-4, 5):
        phi = math.pi*i/10
        objs.append(wire([(math.sin(phi), math.cos(phi)*math.cos(t), math.cos(phi)*math.sin(t))
                          for t in angles]))
    lab.table("D26_axes.csv", "axis radius ux uy uz negX negY negZ posX posY posZ", rows)
    lab.table("D26_pose.csv", "X Y Z azimuth_deg plunge_deg roll_deg", [(*center, az, plunge, roll)])
    lab.dxf("D26_wire.dxf", objs)
    # 属于各轴包围盒但落在椭球外的点也要剔除。
    tests = [(0, 0, 0), (.5, .5, .5), (.8, .6, 0), (.8, .8, .1),
             (0, 0, 1.1), (0, -.9, 0), (1, 0, 0)]
    pts, audit = [], []
    for i, local in enumerate(tests):
        p = world(local)
        q = normalized(p)
        s = dot(q, q)
        near(s, dot(local, local), "反变换")
        tag = "EDGE" if abs(s-1) <= 1e-9 else "IN" if s < 1 else "OUT"
        audit.append((i+1, *p, *q, s, tag))
        pts.append(point("D26_"+tag, p))
    lab.dxf("D26_tests.dxf", pts)
    lab.table("D26_tests.csv", "id X Y Z a_over_R1 b_over_R2 c_over_R3 sum_sq class", audit)
    lab.finish(26, "三维旋转搜索椭球，核对三根轴的端点和邻样筛选。",
               f"半轴 20、10、5 m。方位 35°，下倾 24°，滚转 {roll:g}°。3 内、2 边界、2 外。",
               "角序和半径含义按教学约定，H 版以实测轴端复核，边界归属另记。")


def run(out: Path, config=None):
    opts = {"range_m": 30, "roll_deg": 20}
    if config is not None:
        require(isinstance(config, dict) and config.keys() <= opts.keys(),
                "配置仅支持 range_m 与 roll_deg")
        opts.update(config)
    base.num(opts["range_m"], 1, 500, "range_m")
    base.num(opts["roll_deg"], -180, 180, "roll_deg")
    lab = Lessons()
    for case in [texture, logs, drape, contours, sections, envelopes, roof_floor, smooth]:
        case(lab)
    krige(lab, opts["range_m"])
    ellipsoid(lab, opts["roll_deg"])
    require(set(lab.index) == {203, 211, 212, 213, 214, 215, 218, 219, 220, 226}, "课号错误")
    require(sorted(f for r in lab.index.values() for f in r["files"]) == sorted(lab.files), "文件索引错误")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    for name, data in lab.files.items():
        with (out/name).open("xb") as stream:
            stream.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    return lab.index


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--config", type=Path)
    args = cli.parse_args()
    try:
        cfg = None
        if args.config is not None:
            cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))
            require(isinstance(cfg, dict), "配置应为 JSON 对象")
        for key, item in run(args.out, cfg).items():
            print(f"P{key-200:02}  {item['check']}")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
