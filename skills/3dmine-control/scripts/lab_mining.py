"""采矿课画面要点的独立合成练习。仅生成离线文件。"""
import argparse
from collections import defaultdict
from datetime import date, timedelta
import json
import math
from pathlib import Path
import sys

if __package__:
    from . import bundle_dxf as bundle
    from .geometry_to_dxf import validate
    from .lab_extra import Lab, faces, line, require
else:
    import bundle_dxf as bundle
    from geometry_to_dxf import validate
    from lab_extra import Lab, faces, line, require


DEFAULT = {"plan_columns": 2, "waist_height_m": 1.2, "radius_m": 12,
           "arc_chords": 16, "upper_units": 6, "lower_units": 4}
LESSONS = (31, 32, 34, 38, 39, 40, 41, 42, 45, 46, 47)


def parameters(config):
    if config is None:
        config = {}
    require(isinstance(config, dict) and not config.keys()-DEFAULT.keys(), "参数名称错误")
    c = {**DEFAULT, **config}
    for k, (lo, hi) in zip(DEFAULT, [(1, 2), (.2, 1.8), (2, 25), (4, 128), (1, 99), (1, 99)]):
        x = c[k]
        kinds = (float, int) if k in ("waist_height_m", "radius_m") else (int,)
        require(type(x) in kinds and lo <= x <= hi, f"{k} 超界或类型错误")
    return c


def equal(a, b, msg):
    require(math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-8), msg)


def point(name, p):
    return dict(type="point", layer=name, vertices=[p])


def box(layer, a, b, y, w, z):
    return line(layer, [(a, y, z), (b, y, z), (b, y+w, z), (a, y+w, z)], True)


class Practice(Lab):
    def table(self, name, header, rows):
        def clean(x):
            if isinstance(x, float):
                return format(round(x, 9) or 0, ".9f").rstrip("0").rstrip(".")
            return x
        super().table(name, header, ([clean(x) for x in row] for row in rows))

    def dxf(self, name, objects):
        groups = defaultdict(list)
        for item in validate(dict(schema="3dmine-geometry/1", objects=objects)):
            kind = {"point": "points", "polyline": "lines", "triangle": "faces"}[item["type"]]
            groups[item["layer"]].append(bundle.Entity(kind, tuple(map(tuple, item["vertices"])),
                                                       item.get("closed", False)))
        parts = {}
        for layer, items in groups.items():
            triangles = [e for e in items if e.kind == "faces"]
            parts[layer] = bundle._components(triangles)
            for indices in parts[layer]:
                info = bundle._mesh_info(triangles, indices)
                require(not info["inconsistent_edges"], "三角网接边错误")
                if not info["boundary_edges"]:
                    require(info["signed_volume"] > 0, "封闭网体积或朝向错误")
        self.put(name, bundle._encode(groups, parts))

    def record(self, n, effect, check, limit, *also):
        files = sorted(k for k in self.files if k.startswith(f"M{n}_")) + list(also)
        require(files and all(k in self.files for k in files), "文件缺失")
        self.index[200+n] = dict(effect=effect, files=files, check=check, limit=limit)


def pit(lab, c):
    # 80 × 18 m strip, 8 m bench. The middle row retains a linear wedge.
    strip = [box("M31_BAND", 0, 80, 0, 18, 108),
             line("M31_TOE", [(0, 0, 100), (80, 0, 100)])]
    a, b, d, e = [(0, 6, 108), (80, 6, 100), (80, 12, 100), (0, 12, 108)]
    strip += [line("M31_CENTER", [(0, 9, 108), (80, 9, 100)])]
    strip += faces("M31_RAMP", [(a, b, d), (a, d, e)])
    plan, bands, rows, selected = [], [], [], []
    ledger = defaultdict(lambda: [0]*5)
    classes = defaultdict(lambda: [0]*5)
    plan_end = c["plan_columns"]
    for i in range(4):
        x = i*20
        stage, state = 1+i//2, ("PLAN" if i < plan_end else "READY" if i == plan_end else "LATER")
        bands.append(box(f"M34_S{stage}_B{i+1}", x, x+20, 0, 18, 108))
        for j in range(3):
            name = f"B{i+1}{j+1}"
            ore = (i+j) % 3 != 0
            typ, rho = ("ORE", 2.7) if ore else ("ROCK", 2.4)
            lith = ("A", "B")[(i+j//2) % 2]
            grade = 30+i*2+j if ore else None
            gross = 20*6*8
            ha, hb = (8-x/10, 8-(x+20)/10) if j == 1 else (0, 0)
            kept = 20*6*(ha+hb)/2
            net, mass = gross-kept, (gross-kept)*rho
            strip.append(box(f"M31_{typ}", x, x+20, j*6, 6, 100))
            plan.append(box(f"M32_{state}", x, x+20, j*6, 6, 100))
            bands.append(box(f"M34_{typ}_{lith}", x, x+20, j*6, 6, 100))
            rows.append((name, x, j*6, 100, 20, 6, 8, typ, lith, grade, rho, ha, hb,
                         gross, kept, net, round(mass, 6)))
            selected.append((name, state, stage, i+1, net, round(mass, 6)))
            vals = (1, net, mass if ore else 0, 0 if ore else mass, mass*(grade or 0)/100)
            for key in (state, "OPEN", "REMAIN" if state != "PLAN" else None):
                if key:
                    ledger[key] = [a+b for a, b in zip(ledger[key], vals)]
            key = (stage, typ, lith)
            classes[key] = [a+b for a, b in zip(classes[key], vals)]
    equal(sum(r[-3] for r in rows), 80*6*8/2, "保留楔体不符")
    equal(ledger["OPEN"][1], 80*18*8-1920, "净体积不符")
    for i, val in enumerate(ledger["OPEN"]):
        equal(val, ledger["PLAN"][i]+ledger["REMAIN"][i], "计划结转不符")
        equal(ledger["REMAIN"][i], ledger["READY"][i]+ledger["LATER"][i], "备采重复")
        equal(val, sum(v[i] for v in classes.values()), "分类合计不符")
    def summary(values):
        n, v, o, w, fe = values
        return (n, v, round(o, 6), round(w, 6), round(o+w, 6), round(fe, 6),
                round(fe*100/o, 6) if o else None)
    cols = "blocks net_m3 ore_t rock_t total_t ore_Fe_t ore_TFe_pct"
    lab.table("M31_blocks.csv", "block xmin ymin zmin dx dy dz type lith TFe_pct density_t_m3 "
              "keep_h0_m keep_h1_m gross_m3 kept_m3 net_m3 net_t", rows)
    lab.dxf("M31_strip.dxf", strip)
    lab.record(31, "沿采掘带保留斜坡道，逐块扣除楔体后分矿岩。",
               f"毛量 11520 m³，保留 1920 m³，净量 9600 m³。矿 {ledger['OPEN'][2]:g} t，岩 {ledger['OPEN'][3]:g} t。",
               "仅中排保留直线坡道，侧边垂直。路面为开放网，未模拟边坡或原生公路条件。")
    lab.table("M32_selection.csv", "block state stage band net_m3 net_t", selected)
    lab.table("M32_balance.csv", "group "+cols,
              [(k, *summary(ledger[k])) for k in ("OPEN", "PLAN", "REMAIN", "READY", "LATER")])
    lab.dxf("M32_pick.dxf", plan)
    lab.record(32, "从期初净量圈选计划块，再将余量拆成备采与后续。",
               f"计划 {ledger['PLAN'][1]:g} m³，余 {ledger['REMAIN'][1]:g} m³，其中备采 {ledger['READY'][1]:g} m³。",
               "备采按下一推进列定义，包含在余量内。原生统计字段须另查。", "M31_blocks.csv")
    lab.table("M34_classes.csv", "stage type lith "+cols,
              [(*k, *summary(v)) for k, v in sorted(classes.items())])
    lab.dxf("M34_bands.dxf", bands)
    lab.record(34, "由推进带归入阶段，按阶段、矿岩和岩性汇总。",
               f"12 块共 {len(classes)} 组，合计 {sum(r[-1] for r in rows):g} t，矿石 TFe {summary(ledger['OPEN'])[-1]:.4f}%。",
               "按全带净量汇总，包含未排产块。岩石品位留空。", "M31_blocks.csv", "M32_selection.csv")


def frame(a, b):
    length = math.dist(a[:2], b[:2])
    tx, ty, dz = ((y-x)/length for x, y in zip(a, b))

    def xyz(s, left=0, height=0):
        return (a[0]+tx*s-ty*left, a[1]+ty*s+tx*left, a[2]+dz*s+height)

    def local(p):
        x, y, z = (v-u for u, v in zip(a, p))
        s = tx*x+ty*y
        return (s, tx*y-ty*x, z-dz*s)
    return xyz, local


def shell(rings):
    triangles = []
    for first, second in zip(rings, rings[1:]):
        for i in range(len(first)):
            j = (i+1) % len(first)
            triangles.extend([(first[i], first[j], second[j]), (first[i], second[j], second[i])])
    for i in range(1, len(rings[0])-1):
        triangles += [(rings[0][0], rings[0][i+1], rings[0][i]),
                      (rings[-1][0], rings[-1][i], rings[-1][i+1])]
    return triangles


def waist_offset(rail, s, local):
    hits = []
    for a, b in zip(rail, rail[1:]):
        x, u, _ = local(a)
        y, v, _ = local(b)
        require(y-x > 1e-8, "腰线沿里程须严格前进")
        if x-1e-8 <= s <= y+1e-8:
            hits.append(u+(v-u)*(s-x)/(y-x))
    require(hits and max(hits)-min(hits) < 1e-8, "空交或多交")
    return hits[0]


def extract(mesh, z, local):
    """Intersect all triangles with a non-vertex level, separating both end caps."""
    sides = {"L": [], "R": []}
    caps = 0
    for tri in mesh:
        cut = []
        for a, b in zip(tri, tri[1:]+tri[:1]):
            if min(a[2], b[2]) < z < max(a[2], b[2]):
                t = (z-a[2])/(b[2]-a[2])
                cut.append(tuple(x+(y-x)*t for x, y in zip(a, b)))
        if not cut:
            continue
        require(len(cut) == 2, "交线端点不完整")
        cut.sort(key=lambda p: local(p)[0])
        (s, u, _), (t, v, _) = map(local, cut)
        if t-s < 1e-8:
            require(abs(s) < 1e-8 or abs(s-40) < 1e-8, "中间出现横向截线")
            caps += 1
            continue
        require(u*v > 0, "交线跨越中线")
        sides["L" if u > 0 else "R"].append((s, *cut))
    paths = {}
    for name, segments in sides.items():
        path = []
        for s, a, b in sorted(segments):
            if path:
                equal(math.dist(path[-1], a), 0, "腰线断口")
            else:
                path.append(a)
            path.append(b)
        equal(local(path[0])[0], 0, "腰线起点")
        equal(local(path[-1])[0], 40, "腰线终点")
        paths[name] = path
    return paths, caps


def tunnel(lab, c):
    a, b = (10, 20, 50), (42, 44, 50)
    xyz, local = frame(a, b)
    height = c["waist_height_m"]
    rails = {
        "L": [xyz(s, u, height) for s, u in [(0, 2), (15, 2.6), (25, 2.4), (40, 2.1)]],
        "R": [xyz(s, -u, height) for s, u in [(0, 1.9), (12, 2.2), (28, 2.6), (40, 2.0)]]}
    lab.dxf("M38_source.dxf", [line("M38_AXIS", [a, b])] +
            [line("M38_W"+k, rail) for k, rail in rails.items()])
    rings, data, sections = [], [], []
    for s in range(0, 41, 10):
        lo, hi = (waist_offset(rails[key], s, local) for key in ("R", "L"))
        require(lo < 0 < hi, "左右帮错误")
        mid, r = (lo+hi)/2, (hi-lo)/2
        section = [(lo, 0), (hi, 0)]
        for i in range(9):
            t = math.pi*i/8
            section.append((mid+r*math.cos(t), 2+1.4*math.sin(t)))
        ring = [xyz(s, u, v) for u, v in section]
        rings.append(ring)
        sections.append(line("M38_RING", ring, True))
        data.append((s, *xyz(s), hi, -lo, hi-lo, *xyz(s, hi, height), *xyz(s, lo, height)))
    mesh = shell(rings)
    require(len(mesh) == 2*sum(map(len, rings))-4, "封端面数错误")
    lab.dxf("M38_sections.dxf", sections)
    lab.table("M38_intersections.csv", "station_m X Y Z left_m right_m width_m LX LY LZ RX RY RZ", data)
    lab.dxf("M38_mesh.dxf", faces("M38_SOLID", mesh))
    lab.record(38, "沿斜向中线每 10 m 作垂面，与左右腰线求交后连网。",
               f"5 站，10 m 站净宽 {data[1][6]:.3f} m。封闭网 55 点、{len(mesh)} 面，接边方向一致。",
               "直中线，直墙 2 m，上部半椭圆取八弦。只在站位插值，未强制通过站间腰线折点。")
    paths, caps = extract(mesh, 50+height, local)
    extracted = []
    for name, path in paths.items():
        for i, p in enumerate(path):
            s, u, h = local(p)
            equal(h, height, "切面标高")
            source = waist_offset(rails[name], s, local)
            extracted.append((name, i+1, s, *p, u, source, u-source))
        for s in range(0, 41, 10):
            equal(waist_offset(path, s, local), waist_offset(rails[name], s, local), "站点偏差")
    # Maximum on the union of the two piecewise-linear knot sets.
    residuals = []
    for k, path in paths.items():
        for s in sorted({round(local(p)[0], 8) for p in path+rails[k]}):
            original, cut = (waist_offset(seq, s, local) for seq in (rails[k], path))
            residuals.append((k, s, original, cut, cut-original))
    delta = max(abs(r[-1]) for r in residuals)
    lab.dxf("M40_waist.dxf", [line("M40_"+k, v) for k, v in paths.items()])
    lab.table("M40_extract.csv", "side node station_m X Y Z offset_m source_m delta_m", extracted)
    lab.table("M40_deviation.csv", "side station_m source_m extracted_m delta_m", residuals)
    lab.record(40, "用水平面切封闭网，去掉端盖交线，按里程拼接双帮。",
               f"Z={50+height:g} m，去掉 {caps} 段端盖交线。5 站均吻合，站间最大偏差 {delta:.3f} m。",
               "仅单一直巷，截面不经过网顶点。按给定高程求交，不识别多层、岔口或原生属性。",
               "M38_mesh.dxf", "M38_source.dxf")


def three_heights(lab):
    a, b = (120, 80, 45), (138, 104, 45.6)
    xyz, local = frame(a, b)
    raw = [(0, 2, 1.8, 2.1, 3.3, 2.0), (8, 2.1, 2, 2.2, 3.5, 2.1),
           (12, 2.4, 1.9, 2.0, 3.6, 2.2), (10, 2.2, 2.1, 2.3, 3.4, 2.1)]
    rows = [("CONTROL", k, *p, *([None]*6)) for k, p in (("A", a), ("B", b))]
    data, s, sections = [], 0, [line("M39_AB", [a, b])]
    for i, measures in enumerate(raw):
        d, l, r, hl, hc, hr = measures
        rows.append(("STEP", i+1, None, None, None, *measures))
        s += d
        require(0 <= s <= 30 and (d > 0 or i == 0), "步距错误")
        ring = []
        for tag, u, v in [("RF", -r, 0), ("LF", l, 0), ("L", l, hl), ("C", 0, hc), ("R", -r, hr)]:
            p = xyz(s, u, v)
            rec = local(p)
            equal(math.dist(rec, (s, u, v)), 0, "测点回算不符")
            data.append((i+1, s, tag, *p, *rec))
            ring.append(p)
            sections.append(point("M39_"+tag, p))
        sections.append(line("M39_RING", ring, True))
    equal(math.dist(xyz(s), b), 0, "末站偏离 B")
    lab.table("M39_input.csv", "kind id X Y Z step_m left_m right_m hL_m hC_m hR_m", rows)
    lab.table("M39_check.csv", "section station_m tag X Y Z back_s_m back_left_m back_height_m", data)
    lab.dxf("M39_marks.dxf", sections)
    lab.record(39, "以两控制点定方向和底坡，累计步距，按左中右高度还原断面。",
               "累计平距 0、8、20、30 m。第二站底中 Z=45.16 m，顶中 Z=48.66 m。20 点回算相符。",
               "自定义映射表。高度自水平底板竖量，步距为平距增量，先核本机导入模板。")


def svg(title, body, height):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{height}" '
            f'viewBox="0 0 900 {height}"><title>{title}</title>'
            '<rect width="100%" height="100%" fill="#f6faf9"/>'
            '<g font-family="Microsoft YaHei, sans-serif" fill="#133850" font-size="15">'
            f'<text x="32" y="40" font-size="23" font-weight="bold">{title}</text>'
            + "".join(body) + '</g></svg>')


def label(x, y, text, anchor="start", size=15):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}">{text}</text>'


def curve(lab, c):
    radius, n = c["radius_m"], c["arc_chords"]
    a, pi, b = (0, 0, 60), (50, 0, 60), (80, 40, 60)
    theta = math.atan2(b[1]-pi[1], b[0]-pi[0])
    tangent = radius*math.tan(theta/2)
    require(tangent < min(math.dist(a, pi), math.dist(pi, b)), "切线不足")
    pc = (pi[0]-tangent, 0, 60)
    o = (pc[0], radius, 60)
    pt = (pi[0]+tangent*math.cos(theta), tangent*math.sin(theta), 60)
    arc = [(o[0]+radius*math.sin(theta*i/n), o[1]-radius*math.cos(theta*i/n), 60)
           for i in range(n+1)]
    for p, q in ((pc, arc[0]), (pt, arc[-1])):
        equal(math.dist(p, q), 0, "弧端不符")
        equal(sum((x-y)*(x-z) for x, y, z in zip(p, o, pi)), 0, "半径与切向不正交")
    arc[0], arc[-1] = pc, pt
    for p in arc:
        equal(math.dist(o, p), radius, "弧点半径不符")
    arc_len = theta*radius
    chord = sum(math.dist(p, q) for p, q in zip(arc, arc[1:]))
    equal(chord, n*2*radius*math.sin(theta/(2*n)), "总弦长不符")
    lab.dxf("M41_source.dxf", [line("M41_IN", [a, pi]), line("M41_OUT", [pi, b])])
    lab.dxf("M41_arc.dxf", [line("M41_ROUTE", [a, *arc, b]), line("M41_EXT", [pc, pi, pt]),
                           line("M41_RADII", [pc, o, pt]), point("M41_CENTER", o)])
    lab.table("M41_curve.csv", "R_m turn_deg tangent_m arc_m chords chord_sum_m short_m sagitta_m",
              [(radius, math.degrees(theta), tangent, arc_len, n, chord, arc_len-chord,
                radius*(1-math.cos(theta/(2*n))))])
    lab.table("M41_controls.csv", "id X Y Z", [(k, *p) for k, p in
              zip(("A", "PI", "B", "PC", "PT", "O"), (a, pi, b, pc, pt, o))])
    lab.record(41, "在两直道之间插入相切圆弧，保留交点、半径及延长段。",
               f"转角 {math.degrees(theta):.4f}°，两端切距 {tangent:g} m，解析弧长 {arc_len:.5f} m，{n} 弦少 {arc_len-chord:.6f} m。",
               "只演示水平左转。DXF 以折线逼近，正交检验针对解析切线。")
    # A second line shares an actual node; identical coordinates retain both object IDs.
    tracks = {"MAIN": [a, pi, b], "SPUR": [pi, (62, -12, 59), (80, -12, 59)]}
    mapping, objects, unique = [], [], {}
    body = [label(32, 70, "平面投影  /  米     ·     由对象按线序编号，交点 P2 在两条线上各记一次")]
    def flat(p):
        return (68+p[0]*6, 360-p[1]*6)
    for obj, nodes in tracks.items():
        objects.append(line("M42_"+obj, nodes))
        coords = " ".join(f"{x},{y}" for x, y in map(flat, nodes))
        body.append(f'<polyline points="{coords}" fill="none" stroke="#16847a" stroke-width="3"/>')
        for i, p in enumerate(nodes, 1):
            node = unique.setdefault(p, "P"+str(len(unique)+1))
            mapping.append((obj, i, node, *p))
    for p, node in unique.items():
        x, y = flat(p)
        objects.append(point("M42_"+node, p))
        body.extend([f'<circle cx="{x}" cy="{y}" r="5" fill="#b95524"/>',
                     label(x-10, y-10, node, "end")])
    body.append(label(600, 124, "对象 / 序号     点号     (X, Y, Z)"))
    for i, (obj, seq, node, x, y, z) in enumerate(mapping):
        y0 = 160+i*36
        body.extend([label(600, y0, f"{obj} / {seq}"), label(700, y0, node),
                     label(754, y0, f"({x}, {y}, {z})")])
    require(len(mapping) == 6 and len(unique) == 5, "公共点错配")
    lab.dxf("M42_objects.dxf", objects)
    lab.table("M42_coords.csv", "object vertex node X Y Z", mapping)
    lab.put("M42_labels.svg", svg("P42   开拓线坐标表   /   合成示例", body, 490))
    lab.record(42, "分别标注主线和支线的顶点并导出坐标表。",
               "2 条线、6 条顶点记录、5 个独立点。MAIN 第 2 点与 SPUR 第 1 点同为 P2 (50, 0, 60)。",
               "采用未倒角的交点线。DXF 为线和点，文字只见 SVG 与 CSV，无原生关联标注。")


def dates(start, stop):
    cursor = start
    while cursor <= stop:
        next_month = (cursor.replace(day=28)+timedelta(days=4)).replace(day=1)
        end = min(next_month-timedelta(days=1), stop)
        yield cursor, end
        cursor = end+timedelta(days=1)


def calendar(lab):
    # Uniform daily advance, full width and thickness, a distinct grade per stope.
    inputs = [("A", date(2023, 12, 26), date(2024, 1, 8), 2, 6, 4, .75, 36),
              ("B", date(2024, 1, 25), date(2024, 2, 4), 3, 5, 3, .80, 42),
              ("C", date(2024, 2, 26), date(2024, 3, 4), 4, 6, 4, .65, 32)]
    rows, splits, inventory, zones, parts = [], [], [], [], []
    summary = defaultdict(list)
    palette = ["#15516d", "#097567", "#a04a28", "#53538d"]
    body = [label(32, 70, "条带按进尺绘制  ·  起止日均计入  ·  下方横线为联络线示意，未纳入里程")]
    for i, (name, start, end, speed, width, thick, frac, grade) in enumerate(inputs):
        days = (end-start).days+1
        length = days*speed
        y, z = 12*i, 70
        zones.append(box("M45_"+name, 0, length, y, width, z))
        inventory.append((name, start, end, days, speed, length, y, z, width, thick, frac,
                          2.7, 2.4, grade))
        parts.append(line("M46_LINK", [(-4, y-2, z), (length*.5, y-2, z), (length*.5, y, z)]))
        yy = 112+i*113
        body += [label(32, yy+22, name, size=20),
                 f'<path d="M74 {yy+55} h{length*10} v-15" fill="none" stroke="#677f8c" stroke-width="2"/>']
        accumulated = 0
        for left, right in dates(start, end):
            n = (right-left).days+1
            x0 = accumulated*speed
            accumulated += n
            x1 = accumulated*speed
            key = left.strftime("%Y-%m")
            layer = "M46_"+name+key.replace("-", "")
            parts.append(box(layer, x0, x1, y, width, z))
            splits.append((name, key, left, right, n, x0, x1, x1-x0, days-accumulated, layer))
            area = (x1-x0)*width
            ore, waste = area*thick*frac*2.7, area*thick*(1-frac)*2.4
            values = (area, ore, waste, ore+waste, ore*grade/100)
            rows.append((name, key, *values, grade))
            for k in (("MONTH", key), ("YEAR", key[:4]), ("STOPE", name), ("ALL", "ALL")):
                summary[k].append((name, values))
            xx, w = 74+x0*20, (x1-x0)*20
            body.extend([f'<rect x="{xx}" y="{yy}" width="{w}" height="40" fill="{palette[left.month%4]}" stroke="white"/>',
                         f'<text x="{xx+w/2}" y="{yy+25}" text-anchor="middle" fill="white">{n} 天</text>',
                         label(xx, yy+80, f"{left} 至 {right}", size=13)])
        equal(accumulated, days, "跨月天数不符")
        equal(sum(v[0] for _, v in summary["STOPE", name]), length*width, "采场未覆盖")
    parts.append(line("M46_LINK", [(-4, -2, 70), (-4, 22, 70)]))
    sums = []
    for (kind, key), records in sorted(summary.items()):
        count = len(set(x for x, v in records))
        totals = list(map(math.fsum, zip(*(v for _, v in records))))
        area, ore, rock, total, fe = totals
        equal(ore+rock, total, "矿岩量不平")
        sums.append((kind, key, count, *totals, 100*fe/ore))
    overall = next(row for row in sums if row[0] == "ALL")
    for k in ("MONTH", "YEAR", "STOPE"):
        for j in range(3, 8):
            equal(sum(row[j] for row in sums if row[0] == k), overall[j], "分类汇总不平")
    columns = "area_m2 ore_t rock_t total_t ore_Fe_t TFe_pct"
    lab.table("M45_stopes.csv", "stope start end days m_day length_m ymin z width_m thick_m ore_vol_frac "
              "ore_density rock_density TFe_pct", inventory)
    lab.table("M45_months.csv", "stope month "+columns, rows)
    lab.table("M45_report.csv", "group key distinct_stopes "+columns, sums)
    lab.dxf("M45_zones.dxf", zones)
    months = [r for r in sums if r[0] == "MONTH"]
    chart = [label(32, 71, "矿量和岩量按吨计，面积按平方米计。品位按各采场当月矿量加权。")]
    for i, (_, key, count, area, ore, rock, total, _, grade) in enumerate(months):
        y = 113+i*82
        chart += [label(32, y, f"{key}     {count} 采场     面积 {area:g}     矿量 {ore:.2f}     岩量 {rock:.2f}"
                        f"     合计 {total:.2f}     TFe {grade:.2f}%")]
        for col, (name, _, _, _, _, length, *rest) in enumerate(inventory):
            strip_y = y+9
            for stope, month, _, _, _, x0, x1, _, _, _ in splits:
                if stope == name and key == month:
                    xx = 85+col*272
                    chart += [label(xx-25, strip_y+16, name),
                              f'<rect x="{xx}" y="{strip_y}" width="{length*6}" height="22" fill="#d3e3e7"/>',
                              f'<rect x="{xx+x0*6}" y="{strip_y}" width="{(x1-x0)*6}" height="22" fill="{palette[i]}"/>']
    chart.append(label(32, 447, "浅色为该采场全长，深色为本月进尺。重复出现的采场在年报中按编号去重。"))
    lab.put("M45_report.svg", svg("P45   分采场月报   /   合成示例", chart, 480))
    lab.record(45, "按采场拆月，分别以月、年和采场核对面积、矿岩量与品位。",
               f"3 采场，6 条月明细，跨 2 年，合计 {overall[3]:g} m²、{overall[6]:.3f} t，矿石 TFe {overall[-1]:.4f}%。",
               "各采场内部等速、等厚、矿石体积分数固定。无损失贫化，月采场数不能跨月直接相加。")
    lab.table("M46_dates.csv", "stope month start end days x0_m x1_m advance_m days_left layer", splits)
    lab.dxf("M46_plan.dxf", parts)
    lab.put("M46_dates.svg", svg("P46   跨月计划图   /   合成日历", body, 465))
    lab.record(46, "按日历月切分条带，图上对照起止日期、天数与余量。",
               f"共 {sum(r[4] for r in splits)} 个采场日，{sum(r[7] for r in splits)} m。C 的 2 月含闰日，共 4 天。",
               "首末日均计，连续日历日，无停工日。联络线仅供识别，图块为普通闭线。",
               "M45_stopes.csv", "M45_months.csv")


def network(lab, c):
    u, v = c["upper_units"], c["lower_units"]
    q = u+v
    nodes = {"A": (0, 0, 0), "B": (16, 0, 0), "C": (36, 12, 0),
             "D": (36, -12, 0), "E": (56, 0, 0), "F": (72, 0, 0)}
    arcs = [("A", "B", q), ("B", "C", u), ("B", "D", v), ("C", "E", u),
            ("D", "E", v), ("E", "F", q)]
    objects, balances = [], []
    body = [label(32, 72, "绿色箭头为记录方向，数值为无量纲示例。圆形符号只标示风机位置。")]
    def flat(p):
        return (90+10*p[0], 250-10*p[1])
    for a, b, w in arcs:
        p, r = nodes[a], nodes[b]
        loc, _ = frame(p, r)
        mid = math.dist(p, r)/2
        arrow = [loc(mid-1.1, .7), loc(mid+.6), loc(mid-1.1, -.7)]
        objects += [line("M47_EDGES", [p, r]), line("M47_ARROWS", arrow)]
        for poly, color, width in (([p, r], "#5b7788", 2), (arrow, "#098166", 4)):
            pts = " ".join(f"{x},{y}" for x, y in map(flat, poly))
            body.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}"/>')
        x, y = flat(loc(mid, 2.2))
        body.append(label(x, y, str(w), "middle", 18))
    for node, p in nodes.items():
        incoming = sum(w for a, b, w in arcs if b == node)
        outgoing = sum(w for a, b, w in arcs if a == node)
        external = {"A": q, "F": -q}.get(node, 0)
        require(incoming+external == outgoing, "节点失衡 "+node)
        balances.append((node, *p, incoming, outgoing, external, incoming+external-outgoing))
        objects.append(point("M47_"+node, p))
        x, y = flat(p)
        body += [f'<circle cx="{x}" cy="{y}" r="15" stroke="#133850" fill="white"/>',
                 label(x, y+5, node, "middle")]
    body += ['<circle cx="767" cy="250" r="14" fill="#fff" stroke="#b64d27" stroke-width="2"/>',
             '<path d="M759 243 L776 250 L759 257 Z" fill="#b64d27"/>',
             label(767, 289, "风机示意", "middle"),
             label(32, 432, f"A 外加 {q}   /   B 分流 {u} + {v}   /   E 汇合 {q}   /   F 外送 {q}"),
             label(32, 466, "仅核对有向图数据，未计算阻力、压力、工作点或通风能力。")]
    lab.dxf("M47_network.dxf", objects)
    lab.put("M47_branches.svg", svg("P47   两分支风网   /   拓扑练习", body, 500))
    lab.table("M47_nodes.csv", "id X Y Z in out external residual", balances)
    lab.table("M47_edges.csv", "from to units", arcs)
    lab.record(47, "沿箭头追踪分流、汇流及边界输入输出。",
               f"6 节点、6 有向边。B 分为 {u} 和 {v}，E 汇成 {q}，计入边界项后各节点差值为零。",
               "仅合成拓扑，无量纲。风机图符只见 SVG，无设备参数、风网解算、选型或安全判断。")


def run(out: Path, config=None):
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    c = parameters(config)
    lab = Practice()
    lab.put("parameters.json", json.dumps(c, indent=2)+"\n")
    pit(lab, c)
    tunnel(lab, c)
    three_heights(lab)
    curve(lab, c)
    calendar(lab)
    network(lab, c)
    require(set(lab.index) == {200+n for n in LESSONS}, "练习课号缺失")
    lab.put("readme.txt", "M31 至 M47 共 11 组采矿合成练习。仅离线教学，未调用 3DMine。\n"
            "DXF 为 R12 局部坐标，米制，Z 向上。CSV UTF-8 BOM，空值无测定。SVG 独立查看。\n"
            "M31/32/34、M38/40、M45/46 各自关联。M39_input.csv 需按本机模板映射。\n"
            "parameters.json 可改后用 --config 复算至新目录。步骤和边界见 references/lab-mining.md。\n")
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
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
        require(isinstance(cfg, dict), "配置须为 JSON 对象")
        result = run(args.out, cfg)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for k, item in result.items():
        print(f"P{k-200}  {item['check']}")

