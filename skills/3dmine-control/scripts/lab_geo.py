"""27 reproducible geology labs in local ENZ metres. Synthetic data only."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import itertools
import json
import math
from pathlib import Path
import sqlite3
import statistics
import sys
from xml.etree import ElementTree

if __package__:
    from . import check_drillholes, geometry_to_dxf
else:
    import check_drillholes, geometry_to_dxf

# Nominal, minimum and maximum inclusive. Each bound preserves the demonstration
# domain. The bed must remain entirely below Q and above the bottom of the model.
PARAM = {
    "roof_drop": (9., 6., 13.), "thickness": (6., 4., 9.),
    "q_width": (22., 12., 29.), "q_depth": (5., 2., 8.),
    "azimuth": (65., 15., 150.), "grade_shift": (0., -5., 5.),
    "cutoff": (40., 30., 55.), "dilution": (0.6, 0., 3.),
    "min_run": (1., 0.25, 2.), "composite": (2., 1., 5.),
    "ore_density": (2.7, 1., 5.), "rock_density": (2.3, 1., 5.),
    "block_z": (2, 1, 4), "power": (2., 0.5, 5.), "radius": (36., 2., 100.),
    "vertical_ratio": (3., 1., 6.), "range": (45., 10., 100.),
    "nugget": (0.4, 0., 5.), "partial_sill": (18., 3., 50.)
}


def require(test, message):
    if not test:
        raise ValueError(message)


def near(a, b, msg):
    require(math.isclose(a, b, abs_tol=1e-7, rel_tol=1e-9), f"{msg}: {a} != {b}")


def parameters(config):
    if config is None:
        config = {}
    require(isinstance(config, dict), "config 应为 JSON 对象")
    extra = set(config) - set(PARAM)
    require(not extra, f"不识别的参数 {extra}")
    p = {}
    for key, (d, lo, hi) in PARAM.items():
        n = config.get(key, d)
        require(type(n) in (int, float) and lo <= n <= hi, f"{key} 需在 {lo} 到 {hi}")
        if key == "block_z":
            require(int(n) == n, "block_z 只接受整数")
            n = int(n)
        p[key] = n
    return p


def mean(values):
    return statistics.fmean(values) if values else None


def fmt(n, digits=3):
    return f"{n:.{digits}f}" if n is not None else "未估"


def store_csv(path, head, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        for row in rows:
            require(len(row) == len(head), f"{path.name} 列数")
            w.writerow([format(n, ".14g") if type(n) is float else n for n in row])


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))[1:]


def geometry(layer, pts, kind="polyline", closed=False):
    obj = dict(layer=layer, vertices=list(pts), type=kind)
    if closed:
        obj["closed"] = True
    return obj


def faces(layer, mesh):
    return [geometry(layer, face, "triangle") for face in mesh]


def point(layer, p):
    return geometry(layer, [p], "point")


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def edges(poly):
    return zip(poly, poly[1:]+poly[:1])


def area(poly):
    return abs(sum(p[0]*q[1]-q[0]*p[1] for p, q in edges(poly)))/2


def closed_mesh(xs, ys, top, base):
    """Two triangulated surfaces joined at the perimeter. Wedges may pinch out."""
    tris = []

    def add(a, b, c, d):
        for tri in ((a, b, c), (a, c, d)):
            if len(set(tri)) == 3:
                tris.append(tri)

    for x0, x1 in itertools.pairwise(xs):
        for y0, y1 in itertools.pairwise(ys):
            xy = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            t = [(x,y,top(x,y)) for x,y in xy]
            b = [(x,y,base(x,y)) for x,y in xy]
            require(all(t[i][2] >= b[i][2] for i in range(4)), "层序倒置")
            add(*t)
            add(b[0], b[3], b[2], b[1])
            for i, active in enumerate((y0 == ys[0], x1 == xs[-1],
                                        y1 == ys[-1], x0 == xs[0])):
                if active:
                    j = (i+1) % 4
                    add(b[i], b[j], t[j], t[i])
    counts = Counter((a, b) for tri in tris for a, b in edges(tri))
    require(all(n == counts[b,a] == 1 for (a,b),n in counts.items()), "非流形边或未闭合")
    vol = math.fsum(dot(a, cross(b, c))/6 for a, b, c in tris)
    require(vol > 0, "非正体积")
    return tris, vol


def cut(mesh, axis, value):
    """Intersect a closed triangulation with an axis plane, here a convex solid."""
    pts = set()
    for tri in mesh:
        for p, q in edges(tri):
            if p[axis] == value:
                pts.add(tuple(round(x, 10) for x in p))
            if min(p[axis], q[axis]) < value < max(p[axis], q[axis]):
                t = (value - p[axis])/(q[axis]-p[axis])
                pts.add(tuple(round(x+t*(y-x), 10) for x, y in zip(p,q)))
    # Convex hull removes diagonals on coplanar end sections.
    coords = [k for k in range(3) if k != axis]
    proj = {(p[coords[0]], p[coords[1]]): p for p in pts}
    hull = []
    for order in [sorted(proj), sorted(proj, reverse=True)]:
        side = []
        for c in order:
            while len(side) >= 2:
                a,b = side[-2:]
                turn = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
                if turn > 1e-7:
                    break
                side.pop()
            side.append(c)
        hull += side[:-1]
    require(len(hull) >= 3, "交线不足")
    return [proj[k] for k in hull], area(hull)


def clip(poly, field):
    """Retain the nonnegative half-plane of a linear field."""
    pts = []
    for a,b in edges(poly):
        u,v = field(*a), field(*b)
        if u >= 0:
            pts.append(a)
        if u*v < 0:
            pts.append(tuple(x+(y-x)*u/(u-v) for x,y in zip(a,b)))
    return pts


class Lab:
    def __init__(self, out, p):
        self.out, self.p, self.index = out, p, {}

    def csv(self, name, head, rows):
        store_csv(self.out/name, head.split(), rows)
        return name

    def dxf(self, name, objs):
        geometry_to_dxf.export({"schema": "3dmine-geometry/1", "objects": list(objs)}, self.out/name)
        return name

    def svg(self, name, title, body, height=550):
        data = (f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" '
                f'viewBox="0 0 1000 {height}"><rect width="100%" height="100%" fill="#fbfaf6"/>'
                '<g font-family="Microsoft YaHei, sans-serif" fill="#183746" font-size="15">'
                f'<text x="36" y="41" font-size="24" font-weight="bold">{title}</text>'
                '<text x="960" y="40" text-anchor="end">合成练习 · 局部 ENZ / m</text>'
                + "".join(body) + "</g></svg>")
        with (self.out/name).open("x", encoding="utf-8", newline="") as f:
            f.write(data)
        ElementTree.parse(self.out/name)
        return name

    def done(self, v, effect, files, check, limit):
        require(v not in self.index, "课号重复")
        require(all((self.out/f).is_file() and (self.out/f).stat().st_size > 0 for f in files),
                "缺少成果")
        self.index[v] = dict(effect=effect, files=files, check=check, limit=limit)


def text(x,y,s,anchor="start"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}">{s}</text>'


def line(pts, color="#234758", width=2, fill="none", tag="polyline"):
    data = " ".join(f"{x:.4f},{y:.4f}" for x,y in pts)
    return f'<{tag} points="{data}" stroke="{color}" stroke-width="{width}" fill="{fill}"/>'


def rect(x,y,w,h,color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>'


def terrain(x,y):
    return 120 + 0.04*x + 0.05*y


def bottom(x,y):
    return 72


def pit(x,y):
    return 76 + 0.05*x


def source_surfaces(p):
    def roof(x,y):
        return 105 - p["roof_drop"]*x/60 + 0.05*y

    def floor(x,y):
        return roof(x,y) - p["thickness"] - 0.05*x - 0.02*y

    def q_base(x,y):
        return terrain(x,y) - p["q_depth"]*max(0, 1-x/p["q_width"])
    return roof, floor, q_base


def borehole(collar, stations):
    """Piecewise constant orientation along measured depth. No vertical-depth substitution."""
    xyz = [tuple(collar)]
    require(stations[0][0] == 0 and len(stations) >= 2, "首站")
    for (md,az,angle),(to,_,_) in itertools.pairwise(stations):
        require(0 <= az < 360 and -90 <= angle < 0 and to > md, "测斜区间")
        az, angle = math.radians(az), math.radians(angle)
        ux = math.cos(angle)*math.sin(az) if angle != -math.pi/2 else 0.
        uy = math.cos(angle)*math.cos(az) if angle != -math.pi/2 else 0.
        xyz.append(tuple(x + (to-md)*u for x,u in zip(xyz[-1], (ux,uy,math.sin(angle)))))
        near(math.dist(xyz[-2], xyz[-1]), to-md, "分段孔长")

    def position(md):
        require(0 <= md <= stations[-1][0], "测深越界")
        for i,((start,*_),(end,*_)) in enumerate(itertools.pairwise(stations)):
            if md <= end:
                return tuple(x+(y-x)*(md-start)/(end-start) for x,y in zip(xyz[i],xyz[i+1]))
    return position, xyz


def hit(position, depth, surface):
    def delta(t):
        x,y,z = position(t)
        return z-surface(x,y)
    a,b = 0., float(depth)
    require(delta(a) >= 0 and delta(b) < 0, "钻孔未穿过目标界面")
    for _ in range(55):
        c = (a+b)/2
        if delta(c) > 0:
            a = c
        else:
            b = c
    near(delta(c), 0, "界面交点")
    return round(c,9)


def synth_logs(p):
    """Generate transcribed log fields. Survey X is north and Y is east."""
    roof, floor, q_base = source_surfaces(p)
    log = []
    centers = list(itertools.product([0,30,60], [0,20,40])) + [(12, 18)]
    for index,(e,n) in enumerate(centers,1):
        h = f"ZK{index:02}"
        stations = [(0,0,-90), (45,0,-90)]
        if h == "ZK10":
            a = p["azimuth"]
            stations = [(0,a,-77), (16,a+17,-69), (30,a+23,-74), (45,a+23,-74)]
        z = terrain(e,n)
        pos,_ = borehole((e,n,z), stations)
        q,r,f = [hit(pos,45,field) for field in (q_base,roof,floor)]
        log.append((h, "孔口", n, e, z, 45))
        for t,az,dip in stations:
            log.append((h, "测站", t, az, dip, ""))
        for lo,hi,material in [(0,q,"Q"), (q,r,"HANG"), (r,f,"ORE"), (f,45,"FOOT")]:
            if hi > lo:
                log.append((h, "岩层", lo, hi-lo, material, hi))
        # A short internal low-grade band tests dilution. No omitted assays.
        g = 42 + 0.085*e - 0.06*n + p["grade_shift"]
        for j,(lo,hi,grade) in enumerate([(0,r,3.), (r,r+1.7,g+1.5),
                                         (r+1.7,r+2.2,24.), (r+2.2,f-1.2,g+4),
                                         (f-1.2,f,g-1.5), (f,45,4.)],1):
            log.append((h, "样槽", lo, hi-lo, grade, f"{h}A{j}"))
    return log


def map_log(log):
    rows = {name: [] for name in check_drillholes.SCHEMAS}
    for h,kind,a,b,c,d in log:
        if kind == "孔口":
            rows["定位表.csv"].append((h,b,a,c,d))
        elif kind == "测站":
            rows["测斜表.csv"].append((h,a,b,c))
        elif kind in ("岩层", "样槽"):
            end = round(float(a)+float(b),9)
            if kind == "岩层":
                near(float(d), end, "层底测深与厚度")
            rows["岩性表.csv" if kind == "岩层" else "化验表.csv"].append((h,a,end,c))
        else:
            raise ValueError(kind)
    return rows


def drill_database(lab, directory):
    # Materialise a portable SQLite copy, and build trajectories from the SQL rows.
    file = "36_钻孔中间库.sqlite"
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA foreign_keys = ON")
        for name, header in check_drillholes.SCHEMAS.items():
            cols = [f'"{k}" {"TEXT" if k in ("孔号","岩性") else "REAL"} NOT NULL'
                    for k in header]
            key = "PRIMARY KEY(孔号)" if name == "定位表.csv" else (
                f'PRIMARY KEY(孔号,"{header[1]}"), FOREIGN KEY(孔号) REFERENCES 定位表(孔号)')
            table = name[:-4]
            db.execute(f'CREATE TABLE {table} ({",".join(cols)}, {key})')
            db.executemany(f'INSERT INTO {table} VALUES ({",".join("?" for _ in cols)})',
                           read_rows(directory/name))
        db.commit()
        with (lab.out/file).open("xb") as f:
            f.write(db.serialize())
    finally:
        db.close()

    holes, tracks, objects = {}, [], []
    db = sqlite3.connect((lab.out/file).resolve().as_uri()+"?mode=ro", uri=True)
    try:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                and not db.execute("PRAGMA foreign_key_check").fetchall(), "库完整性")
        for h,e,n,z,d in db.execute("SELECT * FROM 定位表 ORDER BY 孔号"):
            def parts(table):
                return db.execute(f'SELECT * FROM {table} WHERE 孔号=? ORDER BY 2', (h,)).fetchall()
            stations = [r[1:] for r in parts("测斜表")]
            pos, xyz = borehole((e,n,z), stations)
            near(sum(math.dist(a,b) for a,b in itertools.pairwise(xyz)), d, "测深与折线长度")
            require(xyz[-1][2] < z and xyz[-1][2] >= z-d-1e-8, "孔底")
            objects.append(geometry(h,xyz))
            for (md,_,_),pt in zip(stations,xyz):
                tracks.append([h,md,*pt,z-pt[2]])
                objects.append(point("STATIONS",pt))
            lith = [(a,b,s) for _,a,b,s in parts("岩性表")]
            assays = [(a,b,g,f"{h}A{i}") for i,(_,a,b,g) in enumerate(parts("化验表"),1)]
            holes[h] = pos, xyz, lith, assays
            for a,b,s in lith:
                inside = [pos(m) for m,_,_ in stations if a < m < b]
                objects.append(geometry(s,[pos(a),*inside,pos(b)]))
    finally:
        db.close()
    md,vd = tracks[-1][1], tracks[-1][-1]
    require(vd < md, "弯孔倾角未生效")
    lab.done(36, "建四表 SQLite 中间库，重开后按测斜站分段生成三维孔迹与岩性线",
             [file, lab.dxf("36_孔迹.dxf",objects),lab.csv("36_轨迹.csv","孔号 测深 E N Z 竖深",tracks)],
             f"{len(holes)} 孔、{len(tracks)} 站，外键及分段长度通过。ZK10 测深 {md:g} m，竖深 {vd:.3f} m",
             "每站方向延续至下站，未作最小曲率改正。SQLite 仅供交换示范，未验证原生钻孔库。")
    return holes


def drill(lab):
    source = lab.csv("35_柱状记录.csv","孔号 记录 字段一 字段二 字段三 字段四",synth_logs(lab.p))
    mapped = map_log(read_rows(lab.out/source))

    def group(directory, rows):
        path = lab.out/directory
        path.mkdir()
        for name, data in rows.items():
            store_csv(path/name,check_drillholes.SCHEMAS[name],data)
        return [directory+"/"+k for k in rows], check_drillholes.check(path)
    files,(counts,collars,issues) = group("35_四表",mapped)
    require(not issues and len(collars) == len(mapped["定位表.csv"]) == 10, "四表预检")
    near(sum(float(r[2])-float(r[1]) for r in mapped["化验表.csv"]),450,"化验覆盖")
    lab.done(35,"按测量 X 北、Y 东换列，从柱状转录记录生成定位、测斜、岩性、化验四表",
             [source]+files, f"{len(collars)} 孔，四表分别 {list(counts.values())} 行，化验覆盖 450 m，0 项错误或提醒",
             "输入为结构化文字字段，未识别扫描件。深度为沿孔测深，原样号保留在柱状记录。")
    holes = drill_database(lab,lab.out/"35_四表")

    bad = {name:[list(r) for r in data] for name,data in mapped.items()}
    bad["测斜表.csv"][0][2] = 361
    bad["岩性表.csv"][1][1] = 0
    bad["化验表.csv"][0][3] = ""
    bad_files,(_,_,issues) = group("39_待查",bad)
    require({(i["file"],i["line"]) for i in issues} ==
            {("岩性表.csv",3),("测斜表.csv",2),("化验表.csv",2)}, "定位三处故障")
    log = []
    for issue in issues:
        name,num = issue["file"],issue["line"]
        ref = mapped[name][num-2]
        r = bad[name][num-2]
        for j,(x,y) in enumerate(zip(r,ref)):
            if x != y:
                log.append((name, num,issue["hole"],check_drillholes.SCHEMAS[name][j],
                            issue["message"],x,y,source))
                r[j] = y
    fixed,(_,_,remaining) = group("39_校正",bad)
    require(len(log)==3 and not remaining and all((lab.out/f).read_bytes() == (lab.out/g).read_bytes()
            for f,g in zip(files,fixed)), "修订后逐表核对")
    lab.done(39,"定位方位越界、岩性重叠和化验空白，按原始转录记录修订另存",
             [lab.csv("39_修订记录.csv","表名 行号 孔号 列名 报错 原值 复核值 依据",log)]+bad_files+fixed,
             f"{len(issues)} 处故障，修订后 0 项，四张校正表均与正常转录结果逐字节相同",
             "只对已知来源的注错副本修订，缺样无依据时保留空白。")
    return holes


def log_svg(lab, holes):
    h = "ZK10"
    pos,_,lith,assays = holes[h]
    def y(md):
        return 115+md*14
    columns = (55,165,360,530,710)
    body = [text(x,88,t) for x,t in zip(columns,
            ["测深 / m","岩性","样号","品位 / %","品位曲线  0 — 60%"])]
    colors = dict(Q="#edd9ab",HANG="#b7d5d9",ORE="#e9965a",FOOT="#a4b8c7")
    for m in range(0,46,5):
        body += [text(64,y(m)+5,m),line([(100,y(m)),(940,y(m))],"#cbd6d8",1)]
    for a,b,s in lith:
        body += [rect(165,y(a),150,y(b)-y(a),colors[s]),text(240,y((a+b)/2)+5,s,"middle")]
        body.append(text(154,y(b)+4,fmt(b,2),"end"))
    pts = []
    last = y(0)-16
    for a,b,g,s in assays:
        mid = y((a+b)/2)
        label = max(mid, last+21)
        last = label
        body += [line([(325,y(a)),(940,y(a))],"#6b888b",1),
                 line([(325,mid),(350,label)],"#587277",1),
                 text(359,label+5,s),text(530,label+5,fmt(g,2))]
        pts += [(710+3.7*g,y(a)),(710+3.7*g,y(b))]
    body += [line(pts,"#a94419",3), text(53,786,
             f"孔口高程 {pos(0)[2]:.2f} m    终孔测深 45 m    地层分界线与样槽分别按原表落位。")]
    near(sum((y(b)-y(a))/14 for a,b,*_ in assays),45,"样槽总图长")
    lab.done(37,"绘制 ZK10 岩性、界深、样号、品位及阶梯曲线柱状图",
             [lab.svg("37_柱状图.svg","ZK10   钻孔柱状图",body,820)],
             f"{len(lith)} 层、{len(assays)} 个样槽，按图长 14 px/m 反算覆盖 45 m",
             "SVG 柱状图按测深排版，仅示例一孔，未设置原生纸张及打印比例。")


def intercepts(lab, holes):
    p = lab.p
    runs, ledger, shapes, composites, comp_detail = [], [], [], [], []
    orig_len = orig_sum = 0.
    raw = defaultdict(list)
    for h,(pos, xyz, lith, assays) in holes.items():
        for start,end,material in lith:
            # Intersect assay and lithologic intervals before grouping.
            parts = [(max(a,start), min(b,end),g,s) for a,b,g,s in assays if b>start and a<end]
            near(sum(b-a for a,b,_,_ in parts),end-start,"岩层内取样覆盖")
            raw[material] += [(b-a,g) for a,b,g,_ in parts]
            if material != "ORE":
                continue
            orig_len += end-start
            orig_sum += sum((b-a)*g for a,b,g,_ in parts)
            groups = []
            for j,(a,b,g,s) in enumerate(parts):
                if g < p["cutoff"]:
                    continue
                if groups and a - parts[groups[-1][1]][1] <= p["dilution"]+1e-9:
                    groups[-1][1] = j
                else:
                    groups.append([j,j])
            used = {}
            for i,j in groups:
                a,b = parts[i][0], parts[j][1]
                grade = sum((hi-lo)*g for lo,hi,g,s in parts[i:j+1])/(b-a)
                waste = sum(hi-lo for lo,hi,g,s in parts[i:j+1] if g < p["cutoff"])
                if grade < p["cutoff"] or b-a < p["min_run"]:
                    continue
                run_id = "I"+str(len(runs)+1)
                runs.append([run_id,h,a,b,b-a,grade,waste,",".join(r[3] for r in parts[i:j+1]),
                             *pos(a),*pos(b)])
                lengths = list(itertools.accumulate(math.dist(u,v) for u,v in itertools.pairwise(xyz)))
                pts = [pos(a),*[pos(md) for md in lengths if a<md<b],pos(b)]
                near(sum(math.dist(u,v) for u,v in itertools.pairwise(pts)),b-a,"矿段孔内长")
                shapes.append(geometry(h,pts))
                used.update({k:run_id for k in range(i,j+1)})
            for j,(a,b,g,s) in enumerate(parts):
                ledger.append([h,s,a,b,g,g>=p["cutoff"],used.get(j,"未入选")])

            # Independent ore-domain composites; do not censor by cutoff.
            a = start
            while end-a > 1e-9:
                b = min(a+p["composite"],end)
                span = b-a
                overlaps = [(min(b,hi)-max(a,lo),g,s) for lo,hi,g,s in parts if hi>a and lo<b]
                near(sum(z[0] for z in overlaps),span,"组合覆盖长度")
                grade = sum(length*g for length,g,s in overlaps)/span
                name = f"C{len(composites)+1:03}"
                composites.append((name,h,pos((a+b)/2),grade,span))
                comp_detail.append((name,h,a,b,span,*pos((a+b)/2),grade,
                                    "残段" if span<p["composite"]-1e-9 else "整段",
                                    " ".join(f"{s}/{length:.6g}" for length,g,s in overlaps)))
                a = b
    length = sum(r[4] for r in runs)
    near(length,sum(b-a for _,_,a,b,_,_,r in ledger if r != "未入选"),"矿段原样回查")
    listing = [lab.csv("40_矿段.csv","段号 孔号 从 至 孔内长 品位百分数 夹石长 样号 E1 N1 Z1 E2 N2 Z2",runs),
               lab.csv("40_逐样判别.csv","孔号 样号 从 至 品位百分数 达标 归段",ledger)]
    if shapes:
        listing.append(lab.dxf("40_矿段.dxf",shapes))
    lab.done(40,"在 ORE 内按边界品位合并连续样槽，计入允许的内部夹石，复核段长及均值",
             listing,f"{len(ledger)} 个域内样槽，{len(runs)} 个矿段，入选孔内长 {length:.3f} m，"
             f"夹石 {sum(r[6] for r in runs):.3f} m，长度与逐样表相符",
             "按测深判别。低于阈值的组整组舍弃，不作经济评价，空结果只出表。")
    near(orig_len,sum(r[-1] for r in composites),"组合长度平衡")
    near(orig_sum,sum(r[3]*r[4] for r in composites),"组合前后含量长度积")
    lab.done(43,"在 ORE 内等孔长组合，保留尾段，按组合中点测深回算三维坐标",
             [lab.csv("43_组合样.csv","样号 孔号 从 至 长度 E N Z 品位百分数 类型 来源样号及长度",comp_detail),
              lab.dxf("43_组合样.dxf",[point(h,pt) for _,h,pt,_,_ in composites])],
             f"{len(composites)} 个点，合计 {orig_len:.4f} m，前后长度加权品位均为 {orig_sum/orig_len:.4f}%",
             "组合使用全地质域，独立于 V40 指标圈段。未作特高品位处理，估值按点样。")
    return composites,raw


def sections(lab, roof, floor, q_base, holes):
    # Along local E:N = 3:4. Paper coordinates carry a vertical exaggeration.
    plan, section = [], []
    for s in (0,20,50):
        for field in (roof,floor):
            z = field(0.6*s,0.8*s)
            u,v = s+10,(z-80)*2+5
            world = [0.6*(u-10),0.8*(u-10),80+(v-5)/2]
            near(math.hypot(*world[:2]),s,"里程")
            near(world[2],field(*world[:2]),"剖面高程")
            plan.append((u,v,*world,s))
            section.append(world)
    near(math.dist(section[2][:2],(12,16)),0,"20 m 控制点")
    ring = section[::2]+section[1::2][::-1]
    lab.done(29,"把横距沿图 X、标高沿图 Y 的矿体剖面立起，消除二倍纵向夸大",
             [lab.csv("29_转换对照.csv","图X 图Y E N Z 里程",plan),
              lab.dxf("29_地质剖面.dxf",[geometry("SECTION",ring,closed=True)])],
             f"里程 20 m 顶板点 ({section[2][0]:g}, {section[2][1]:g}, {section[2][2]:.3f}) m，"
             "终点里程 50 m，6 点反算通过", "单直线剖面，局部 A(0,0) 至 B(30,40)，无折线和投影变形。")
    de,dn = (roof(60,0)-roof(0,0))/60,(roof(0,40)-roof(0,0))/40
    true = math.degrees(math.atan(math.hypot(de,dn)))
    apparent = math.degrees(math.atan2(section[0][2]-section[4][2],50))
    near(math.tan(math.radians(apparent)), -0.6*de-0.8*dn, "视倾角")
    body = []
    for z in range(85,111,5):
        body += [text(45,150+(110-z)*12,z),line([(95,145+(110-z)*12),(695,145+(110-z)*12)],"#ced8d8",1)]
    poly = [(95+12*math.hypot(x,y),145+(110-z)*12) for x,y,z in ring]
    body += [line(poly,"#92421f",2,"#e5ae68","polygon"),
             line([(95,poly[0][1]),(695,poly[0][1])],"#193443",1),
             text(95,111,"A   0 m"),text(695,111,"B   50 m","end"),
             text(735,225,"顶板真倾角"),text(735,251,f"{true:.3f}°"),
             text(735,305,"A 至 B 视倾角"),text(735,331,f"{apparent:.3f}°"),
             text(95,506,"等比例剖面 · 高程与里程均以米计，橙色为矿体。正角表示沿 A 至 B 下降。")]
    lab.done(31,"填充斜剖面矿体，在同尺度图中标明顶板真倾角与沿线视倾角",
             [lab.svg("31_矿体填充.svg","A — B   矿体视倾角",body)],
             f"真倾角 {true:.4f}°，视倾角 {apparent:.4f}°，方向导数与首尾高差回算一致",
             "线性层面剖面填色。图中角度用于几何演示，未验证原生实体填充属性。")

    body, traces, table = [], [], []
    def project(x,y,z):
        return (86+13*x,120+9*(126-z))
    for z in range(80,126,10):
        body += [line([project(0,20,z),project(60,20,z)],"#b8c9c9",1),text(43,project(0,20,z)[1]+6,z)]
    for upper,lower,color in [(terrain, q_base, "#efd795"),(q_base,roof,"#c3dfdc"),(roof,floor,"#e89c62")]:
        xseq = [0,lab.p["q_width"],60]
        poly = [project(x,20,f(x,20)) for f,xs in ((upper,xseq),(lower,xseq[::-1])) for x in xs]
        body.append(line(poly,"#497274",1,color,"polygon"))
    for h,(pos,xyz,_,_) in holes.items():
        if abs(xyz[0][1]-20) > 5:
            continue
        pts = [(x,20,z) for x,y,z in xyz]
        for (x,y,z),q in zip(xyz,pts):
            near(math.dist((x,y,z),q),abs(y-20),"孔迹投影")
            table.append((h,x,y,z,*q,y-20))
        traces.append(geometry(h,pts))
        body += [line([project(*pt) for pt in pts],"#1a354d",3),
                 text(project(*pts[0])[0],103,h,"middle")]
    body += [text(86,583,"孔口投影带 N＝20 ± 5 m，ZK10 孔口偏南 2 m。孔迹整孔投影，逐站偏距见表。"),
             text(86,615,"横向为东坐标 0 至 60 m，高程单位 m。图示横纵比例不同，量角请用三维线。")]
    for field,name in [(terrain,"SURFACE"),(q_base,"Q_BASE"),(roof,"ROOF"),(floor,"FLOOR")]:
        traces.append(geometry(name,[(x,20,field(x,20)) for x in [0,lab.p["q_width"],60]]))
    lab.done(38,"按孔口筛选并正投影到东西向勘探线，叠加地表、层界和钻孔",
             [lab.svg("38_勘探线.svg","N＝20 m   勘探线投影",body,650),
              lab.dxf("38_投影面.dxf",traces),
              lab.csv("38_偏距.csv","孔号 E N Z 投影E 投影N 投影Z 北向偏距",table)],
             f"{len(set(r[0] for r in table))} 孔入选，{len(table)} 站投影距离与偏距绝对值相同",
             "孔口入带则整孔投影，未按孔身二次裁切。平面与控制线另见 V36、V32。")


def geologic_model(lab, holes):
    # Reconstruct the two planes from actual intervals, then check every hole.
    def contact(h, i):
        pos,_,lith,_ = holes[h]
        return pos(next(row[i] for row in lith if row[2]=="ORE"))

    def reconstruct(i):
        a,b,c = (contact(h,i)[2] for h in ("ZK01","ZK07","ZK03"))
        return lambda x,y: a+(b-a)*x/60+(c-a)*y/40
    roof, floor = reconstruct(0),reconstruct(1)
    w = lab.p["q_width"]
    depth = holes["ZK01"][2][0][1]
    def q_base(x,y):
        return terrain(x,y)-depth*max(0,1-x/w)
    residuals = []
    for h in holes:
        for i,field,name in [(0,roof,"ROOF"),(1,floor,"FLOOR")]:
            e,n,z = contact(h,i)
            delta = z-field(e,n)
            near(delta,0,"孔层交点")
            residuals.append((h,name,e,n,z,field(e,n),delta))
    err = max(abs(row[-1]) for row in residuals)
    xs,ys = [0,w,30,60],[0,20,40]
    controls = [geometry(name,[(x,y,f(x,y)) for x in [0,30,60]])
                for name,f in [("ROOF",roof),("FLOOR",floor)] for y in ys]
    controls += [point(h,(x,y,z)) for h,name,x,y,z,_,_ in residuals]
    surfaces = []
    for name,f in [("ROOF",roof),("FLOOR",floor)]:
        for x in [0,30]:
            for y in [0,20]:
                a,b,c,d = [(e,n,f(e,n)) for e,n in [(x,y),(x+30,y),(x+30,y+20),(x,y+20)]]
                surfaces += faces(name,[(a,b,c),(a,c,d)])
    lab.done(33,"由三个直孔的矿层起止坐标分别构造连续顶底板，保留其余穿层点检验",
             [lab.dxf("33_连续地层.dxf",surfaces),lab.dxf("33_连续地层控制.dxf",controls),
              lab.csv("33_穿层残差.csv","孔号 界面 E N 孔迹Z 模型Z 差值m",residuals)],
             f"{len(residuals)} 个穿层点，最大绝对高程差 {err:.2g} m",
             "平面拟合只用 ZK01、07、03。合成检查孔同源，未检验断层、缺层或原生连续地层命令。")
    sections(lab,roof,floor,q_base,holes)
    meshes, volumes = {}, {}
    for name,axis,upper,lower in [("Q",[0,w],terrain,q_base), ("HANG",xs,q_base,roof),
                                  ("ORE",xs,roof,floor), ("FOOT",xs,floor,bottom)]:
        meshes[name],volumes[name] = closed_mesh(axis,ys,upper,lower)
    total = sum(volumes.values())
    near(total,60*40*(terrain(30,20)-bottom(30,20)),"地层总量")
    model = lab.dxf("30_地层及矿体.dxf",[obj for name,mesh in meshes.items() for obj in faces(name,mesh)])
    lab.done(30,"按地质层序连接三角网，封闭第四系、上盘、矿体和下盘四个体",
             [model,lab.csv("30_层体体积.csv","材料 三角形数 体积m3",[(k,len(v),volumes[k]) for k,v in meshes.items()])],
             f"四个独立闭壳逐边检查通过，总量 {total:.2f} m³，矿体 {volumes['ORE']:.2f} m³",
             "共界面随各体分别保留，按层检查，不能把全部三角面拼成一个壳。")
    # Top trace and three independent transverse controls constrain a small wedge.
    controls = [geometry("OUTCROP",[(w,y,terrain(w,y)) for y in ys])]
    for y in [0,10,40]:
        controls.append(geometry("Q_CONTACT",[(x,y,q_base(x,y)) for x in [0,w]]))
        near(terrain(w,y),q_base(w,y),"露头相交")
    mid,mid_area = cut(meshes["Q"],1,10)
    near(mid_area,w*depth/2,"中间剖面")
    controls.append(geometry("MID_CUT",mid,closed=True))
    lab.done(32,"以地表出露线和剖面界线联合限定第四系底面，复切未参与建模的 N＝10 m 面",
             [lab.dxf("32_平剖约束.dxf",controls),model],
             f"三处露头交点同高，实切面积 {mid_area:.3f} m²，与三角形手算相同",
             "本例露头沿北向直线，按线性楔形连接，未处理多条露头或断裂。")
    zones, patches = [], []
    for name,start,end in [("Q_ZONE",0,w),("BEDROCK",w,60)]:
        pts = [(x,y,terrain(x,y)) for x,y in [(start,0),(end,0),(end,40),(start,40)]]
        tris = [(pts[0],pts[1],pts[2]),(pts[0],pts[2],pts[3])]
        horizontal = sum(area(tri) for tri in tris)
        actual = sum(math.hypot(*cross(subtract(b,a),subtract(c,a)))/2 for a,b,c in tris)
        near(actual,horizontal*math.sqrt(1+.04**2+.05**2),"坡面面积")
        zones.append((name,start,end,horizontal,actual))
        patches.extend([geometry(name,pts,closed=True),*faces(name,tris)])
    near(sum(z[3] for z in zones),2400,"地表平面分区")
    lab.done(69,"沿地质界线将倾斜地表分成第四系与基岩两区，分层建面",
             [lab.dxf("69_地表分区.dxf",patches),lab.csv("69_分区面积.csv","分区 东界起 东界止 水平m2 坡面m2",zones)],
             f"两区水平面积 {zones[0][3]:.2f} + {zones[1][3]:.2f}＝2400 m²，坡面面积由法向回算",
             "平地质界线沿地形赋高，只处理单条直线分区，不含内孔。")
    variants = []
    for factor in (0.8,1.,1.2):
        low = lambda x,y: terrain(x,y)-depth*factor*max(0,1-x/w)
        _,v = closed_mesh([0,w],ys,terrain,low)
        near(v,w*depth*factor*20,"楔形体积")
        variants.append((factor,w,depth*factor,v,v-volumes["Q"]))
    lab.done(70,"封闭出露至尖灭的第四系楔体，固定露头后改变推断厚度做对照",
             [lab.dxf("70_第四系.dxf",faces("Q",meshes["Q"])),
              lab.csv("70_厚度敏感性.csv","倍数 宽m 西侧厚m 体积m3 相对基准差m3",variants)],
             f"三组面片积分与三角柱手算一致，体积从 {variants[0][3]:.2f} 到 {variants[2][3]:.2f} m³",
             "仅基准体输出 DXF，±20% 是教学扰动，未给出真实地质可信区间。")
    plans, slices = [], []
    for i,z in enumerate([roof(0,40)-2,(roof(30,20)+floor(30,20))/2,floor(60,0)+1.5],1):
        curve,a = cut(meshes["ORE"],2,z)
        xy = clip([(0,0),(60,0),(60,40),(0,40)],lambda x,y:roof(x,y)-z)
        xy = clip(xy,lambda x,y:z-floor(x,y))
        near(a,area(xy),"水平截面积")
        layer = f"PLAN_{i}"
        plans.append(geometry(layer,curve,closed=True))
        slices.append((layer,z,a,area(xy),len(curve)))
        for h,(pos,_,_,_) in holes.items():
            if pos(45)[2] <= z <= pos(0)[2]:
                plans.append(point(f"HOLE_{i}",pos(hit(pos,45,lambda x,y:z))))
    lab.done(34,"水平切矿体并按高程分层，叠加同标高孔迹点",
             [lab.dxf("34_分层平面.dxf",plans),lab.csv("34_平面复核.csv","图层 Z 实切m2 平面裁剪m2 拐点",slices)],
             "三层实切面积 "+"/".join(fmt(s[2]) for s in slices)+" m²，均与顶底板双约束裁剪一致",
             "本例矿体为凸体，水平截面单环。地质分层图不含境界平台及设计线。")
    return roof,floor,q_base,meshes["ORE"],volumes["ORE"]


def reserve_compare(lab,fields,holes,block_vol):
    roof,floor,_,mesh,vol = fields
    rho = lab.p["ore_density"]
    def thick(x,y):
        return roof(x,y)-floor(x,y)
    hand = []
    for y in [0,20,40]:
        a = (thick(0,y)+thick(60,y))*30
        hand.append((y,thick(0,y),thick(60,y),a))
    pairs = [(a[0],b[0],a[-1],b[-1],b[0]-a[0],(a[-1]+b[-1])*(b[0]-a[0])/2)
             for a,b in itertools.pairwise(hand)]
    trapezoid = sum(r[-1] for r in pairs)
    near(trapezoid,vol,"平行断面")
    lab.done(73,"用三道平行断面的端点铅直厚度手算面积，再按平均端面积求体积",
             [lab.csv("73_断面面积.csv","N 西厚m 东厚m 面积m2",hand),
              lab.csv("73_平行断面.csv","起N 止N 起面积m2 止面积m2 法向距m 体积m3",pairs)],
             f"法向间距均为 20 m，两段合计 {trapezoid:.3f} m³，与闭壳积分一致",
             "线性变厚、等宽、平行断面，无端部外推。")
    bodies, portions = [], []
    for i,(lo,hi,*_,v) in enumerate(pairs,1):
        name = f"PANEL_{i}"
        tris,v_mesh = closed_mesh([0,30,60],[lo,hi],roof,floor)
        near(v_mesh,v,"块段体积")
        bodies += faces(name,tris)
        portions.append((name,lo,hi,v_mesh,rho,v_mesh*rho))
    near(sum(p[-1] for p in portions),vol*rho,"块段质量")
    lab.done(74,"按 N＝20 m 分出两个地质块段，分别封闭求积并乘密度",
             [lab.dxf("74_地质块段.dxf",bodies),
              lab.csv("74_地质块段.csv","块段 起N 止N 体积m3 密度t每m3 吨位t",portions)],
             f"两个闭壳合计 {vol:.3f} m³、{vol*rho:.3f} t，与完整矿体质量相同",
             "固定合成密度，地质体内不按 V40 指标二次切分。两个块段分别保留共界。")
    sections,records,areas = [],[],[]
    for y in (0,10,20,30,40):
        contour,a = cut(mesh,1,y)
        near(a,60*thick(30,y),"断面实切")
        areas.append((y,a))
        sections.append(geometry(f"N{y:02}",contour,closed=True))
        # Only on-line vertical holes supply sample references.
        for h,(pos,_,lith,assays) in holes.items():
            if pos(0)[1]==y and pos(45)[:2]==pos(0)[:2]:
                start,end,_ = next(r for r in lith if r[2]=="ORE")
                samples = [(b-c,g,s) for c,b,g,s in assays if c>=start and b<=end]
                near(sum(l for l,_,_ in samples),end-start,"断面原样长")
                records.append((y,h,",".join(s for l,g,s in samples),end-start,
                                sum(l*g for l,g,s in samples)/(end-start)))
    summary = [(a[0],b[0],a[1],b[1],(b[0]-a[0])*(a[1]+b[1])/2) for a,b in itertools.pairwise(areas)]
    sections_vol = sum(row[-1] for row in summary)
    near(sections_vol,vol,"五道实切")
    sources = [("断面手算",trapezoid),("地质块段",sum(p[3] for p in portions)),
               ("实切断面",sections_vol),("闭合矿体",vol),("质心块体",block_vol)]
    lab.done(75,"从实体实切五道断面，关联线上直孔的原样，比较手算、块段和质心块体",
             [lab.dxf("75_断面轮廓.dxf",sections),
              lab.csv("75_断面配对.csv","起N 止N 起面积m2 止面积m2 体积m3",summary),
              lab.csv("75_断面取样.csv","N 孔号 原样号 长度m 长度加权品位百分数",records),
              lab.csv("75_方法差额.csv","方法 体积m3 吨位t 相对闭壳差m3 差异百分数",
                      [(s,n,n*rho,n-vol,100*(n-vol)/vol) for s,n in sources])],
             f"五道实切合计 {sections_vol:.2f} m³，{len(records)} 孔原样长度平衡，质心块差 {block_vol-vol:+.2f} m³",
             "N＝10、30 m 无实测孔，作为几何复切。样长加权品位只列到单孔，无分级储量。")
    for code,items in [(76,[("THICK",thick)]),(77,[("ROOF",roof),("FLOOR",floor)])]:
        data,lines = [],[]
        corners = [(0,0),(60,0),(60,40),(0,40)]
        for name,f in items:
            z = [f(*q) for q in corners]
            for k in range(1,8):
                level = min(z)+(max(z)-min(z))*k/8
                pts = set()
                for a,b in edges(corners):
                    u,v = f(*a),f(*b)
                    if min(u,v)-1e-10 <= level <= max(u,v)+1e-10:
                        pts.add(tuple(round(x+(y-x)*(level-u)/(v-u),8) for x,y in zip(a,b)))
                require(len(pts)==2,"等值线端点")
                a,b = sorted(pts)
                for q in [a,b,tuple((x+y)/2 for x,y in zip(a,b))]:
                    near(f(*q),level,"等值线回代")
                layer = name+"_"+str(k)
                draw_z = level if code==77 else 0
                lines.append(geometry(layer,[(*a,draw_z),(*b,draw_z)]))
                data.append((layer,level,*a,*b,draw_z))
        stem = f"{code}_"+("等厚线" if code==76 else "顶底板等高线")
        lab.done(code,"按顶板减底板求铅直厚度，生成平面等厚线" if code==76 else "按界面分别提取三维顶板、底板等高线",
                 [lab.dxf(stem+".dxf",lines),lab.csv(stem+".csv","图层 等值m E1 N1 E2 N2 图线Z",data)],
                 f"{len(data)} 条等值线，两端及中点共 {3*len(data)} 点回代平面通过",
                 "等厚线绘于 Z＝0，厚度读对照表，非真厚度或沿孔厚度。" if code==76 else
                 "在每个单斜平面内部按高差八等分取七级，不含极值点及断裂。")


def grid(lab, fields):
    roof,floor,q_base,_,vol = fields
    p = lab.p
    dz = p["block_z"]
    size = 10*5*dz
    rows, selected, ore = [],[],[]
    for k,j,i in itertools.product(range(60//dz),range(8),range(6)):
        x,y,z = 5+10*i,2.5+5*j,72+dz*(k+.5)
        name = f"B{i}_{j}_{k}"
        t,b = terrain(x,y),pit(x,y)
        inside = b < z <= t
        code = ("AIR" if z>t else "DEEP" if z<=b else "Q" if z>q_base(x,y)
                else "HANG" if z>roof(x,y) else "ORE" if z>floor(x,y) else "FOOT")
        require(inside == (code not in ("AIR","DEEP")), "地表与终了面双约束")
        if code=="ORE":
            ore.append((name,(x,y,z)))
        rho = p["ore_density"] if code=="ORE" else p["rock_density"] if inside else None
        row = (name,x,y,z,t,b,roof(x,y),floor(x,y),code,int(inside),size,rho,
               rho*size if inside else None)
        rows.append(row)
        if inside:
            selected.append(row)
    near(size*len(rows),60*40*60,"全区块体积")
    header = "块号 E N Z 地表Z 终了面Z 顶板Z 底板Z 材料 入选 体积m3 密度t每m3 吨位t"
    full = lab.csv("41_全模型.csv",header,rows)
    subset = lab.csv("41_开采子集.csv",header,selected)
    fresh = read_rows(lab.out/subset)
    require({r[0] for r in fresh}=={r[0] for r in read_rows(lab.out/full)
                                    if float(r[5])<float(r[3])<=float(r[4])},"子集重读")
    lab.done(41,"生成规则块，按地表以下、终了面以上的质心条件截取开采子集",
             [full,subset],f"{len(rows)} 块，子集 {len(fresh)} 块，排除 {len(rows)-len(fresh)} 块，重读筛选编号相同",
             f"块尺寸 10×5×{dz} m，原点 (0,0,72)，未旋转、无次级块，质心判定。")
    block_vol = len(ore)*size
    near(block_vol,sum(float(r[10]) for r in fresh if r[8]=="ORE"),"矿体子集")
    # All modelled ore lies above the pit bottom throughout this fixture.
    require(min(floor(x,y)-pit(x,y) for x,y in itertools.product((0,60),(0,40)))>0,
            "矿体有部分低于坑底，请先对齐几何范围")
    require(abs(vol-block_vol)<=60*40*dz+1e-6,"质心体积差超出单列离散上界")
    lab.done(44,"提取 ORE 质心作为估值目标，保留空品位字段和唯一块号",
             [lab.csv("44_待估块.csv","块号 E N Z 体积m3 OK品位百分数 IDW品位百分数",
                      [(name,*pt,size,None,None) for name,pt in ore]),
              lab.dxf("44_待估块.dxf",[point("ORE",pt) for name,pt in ore])],
             f"{len(ore)} 块，{block_vol:.2f} m³，闭合矿体 {vol:.2f} m³，差额在每柱一个块高内",
             "只对 ORE 质心点估值，未作块支持校正。")
    return ore, fresh, block_vol


def geo_statistics(lab, samples, raw):
    rows, hist = [], []
    groups = dict(raw)
    groups["ORE_COMP"] = [(s[4],s[3]) for s in samples]
    for code,parts in groups.items():
        grades = sorted(g for l,g in parts)
        lengths = sum(l for l,g in parts)
        avg = mean(grades)
        length_mean = sum(l*g for l,g in parts)/lengths
        var = statistics.pvariance(grades)
        near(var,sum(g*g for g in grades)/len(grades)-avg*avg,"总体方差")
        quartiles = statistics.quantiles(grades,n=4,method="inclusive")
        rows.append((code,len(parts),lengths,grades[0],*quartiles,grades[-1],avg,length_mean,
                     var,math.sqrt(var),math.sqrt(var)/avg if avg else None))
        bins = Counter(int(g//5) for g in grades)
        near(sum(bins.values()),len(grades),"直方图计数")
        hist.extend((code,k*5,(k+1)*5,bins[k]) for k in range(12))
    ore = next(row for row in rows if row[0]=="ORE")
    near(ore[9],rows[-1][9],"地质域组合均值")
    body = []
    for i,code in enumerate(["ORE","ORE_COMP"]):
        y = 252+227*i
        series = [row for row in hist if row[0]==code]
        count = sum(n for _,a,b,n in series)
        body.append(text(55,y-160,f"{'矿层原样' if not i else '矿层组合样'}    n＝{count}    纵向为频数"))
        for j,(_,a,b,n) in enumerate(series):
            ht = 118*n/max(r[-1] for r in series)
            x = 55+75*j
            body += [rect(x,y-ht,66,ht,["#318579","#c67b38"][i]),
                     text(x+33,y-ht-8,n,"middle"),text(x+33,y+23,f"{a}–{b}","middle")]
    body.append(text(55,535,"品位分组按百分数，左闭右开。两图各自按最高频数缩放，柱顶数字为样段数。"))
    lab.done(124,"分岩性汇总切分样段，再比较 ORE 原样与组合样分布",
             [lab.csv("P24_基础统计.csv","域 样段数 总长m 最小值 Q1 中位数 Q3 最大值 算术均值 长度加权均值 总体方差 总体标准差 变异系数",rows),
              lab.csv("P24_分组频数.csv","域 品位下界 品位上界 频数",hist),
              lab.svg("P24_直方图.svg","矿层品位分布   原样与组合样",body,570)],
             f"{len(rows)} 组，逐组回算方差与频数，ORE 组合前后长度加权均值 {ore[9]:.4f}%",
             "岩性边界切分的样段各计一次，方差和分位数按段等权。合成样段未去聚类。")


def distance(a,b,ratio):
    return math.hypot(a[0]-b[0],a[1]-b[1],ratio*(a[2]-b[2]))


def spherical(h, span, nugget, partial):
    if h<=0:
        return 0.
    r = min(1.,h/span)
    return nugget + partial*(1.5*r-0.5*r**3)


def variogram(lab,samples):
    p = lab.p
    bins, table = defaultdict(list), []
    for a,b in itertools.combinations(samples,2):
        h = distance(a[2],b[2],p["vertical_ratio"])
        g = (a[3]-b[3])**2/2
        k = int(h//10)
        bins[k].append((h,g))
        table.append((a[0],b[0],h,g,k))
    count = math.comb(len(samples),2)
    require(sum(map(len,bins.values()))==count,"配对总数")
    near(sum(r[3] for r in table)/count,statistics.variance(s[3] for s in samples),"全对半方差")
    lags = [(k,len(pairs),mean([r[0] for r in pairs]),mean([r[1] for r in pairs]))
            for k,pairs in sorted(bins.items())]
    preset = (p["range"],p["nugget"],p["partial_sill"])
    def objective(model):
        return sum(n*(spherical(h,*model)-g)**2 for k,n,h,g in lags)/count
    # Weighted least squares in nugget and partial sill at each trial range.
    # Also try the two boundary solutions of nonnegative least squares.
    trials = []
    for span in range(5,121,5):
        x = [(n,spherical(h,span,0,1),g) for k,n,h,g in lags]
        sx = sum(n*f for n,f,g in x)
        sy = sum(n*g for n,f,g in x)
        sxx = sum(n*f*f for n,f,g in x)
        sxy = sum(n*f*g for n,f,g in x)
        models = [(span,0,sxy/sxx),(span,sy/count,0)]
        det = count*sxx-sx**2
        if det>1e-7:
            slope = (count*sxy-sx*sy)/det
            intercept = (sy-sx*slope)/count
            if min(slope,intercept)>=0:
                models.append((span,intercept,slope))
        trials += models
    best = min(trials+[preset],key=objective)
    error = objective(best)
    require(error<=objective(preset)+1e-8,"候选拟合误差")
    rows = []
    for k,n,h,g in lags:
        ref,fit = spherical(h,*preset),spherical(h,*best)
        rows.append((k,k*10,(k+1)*10,n,h,g,ref,fit,fit-g))
    near(sum(r[-1]**2*r[3] for r in rows)/count,error,"拟合误差回算")
    max_h = rows[-1][2]
    max_g = max(max(m[1]+m[2] for m in (preset,best)),max(r[5] for r in rows))*1.15
    def xy(h,g):
        return 90+830*h/max_h,430-300*g/max_g
    body = [text(60,88,"半方差 / 百分点²"),text(926,467,"椭球距离 / m","end")]
    for j in range(6):
        h,g = j*max_h/5,j*max_g/5
        x,y = xy(h,g)
        body += [line([xy(0,g),xy(max_h,g)],"#c9d5d6",1),text(76,y+5,fmt(g,1),"end"),
                 text(x,449,fmt(h,0),"middle")]
    for color,m in [("#b56423",preset),("#097765",best)]:
        body.append(line([xy(k*max_h/300,spherical(k*max_h/300,*m)) for k in range(301)],color,3))
    for k,n,h,g in lags:
        x,y = xy(h,g)
        body += [f'<circle cx="{x}" cy="{y}" r="5" fill="#1b3448"/>', text(x,y-10,n,"middle")]
    body += [rect(90,493,29,5,"#b56423"),text(131,502,f"估值预设   变程 {preset[0]:g} m"),
             rect(390,493,29,5,"#097765"),text(431,502,f"拟合候选   变程 {best[0]:g} m"),
             text(90,541,"圆点为距组实验半方差，标注为配对数。候选仅用于拟合对照，未参与整孔留出预测。")]
    lab.done(125,"按三维椭球距离计算实验变异函数，用配对数加权拟合非负球状模型",
             [lab.svg("P25_变异函数.svg","ORE   实验变异函数与球状模型",body,575),
              lab.csv("P25_样对.csv","样一 样二 椭球距m 半平方差 距组",table),
              lab.csv("P25_距组.csv","距组 起m 止m 对数 平均距离m 实验半方差 预设值 拟合值 拟合减实验",rows),
              lab.csv("P25_模型.csv","用途 变程m 块金 偏基台 总基台 加权均方误差",
                      [(tag,*m,m[1]+m[2],objective(m)) for tag,m in [("估值预设",preset),("拟合候选",best)]])],
             f"{count} 对，{len(lags)} 个非空组，实验全对均值等于样本方差。候选变程 {best[0]:g} m，"
             f"加权均方误差 {objective(preset):.4f} → {error:.4f}",
             "固定轴比的全向距组，无方向分组或趋势剔除。全样候选不参加 V45–48，参数均非工程依据。")


def solve(matrix,rhs):
    """Partial-pivot Gaussian elimination on an augmented copy."""
    n = len(rhs)
    a = [list(row)+[b] for row,b in zip(matrix,rhs)]
    for i in range(n):
        j = max(range(i,n),key=lambda k:abs(a[k][i]))
        require(abs(a[j][i])>1e-12,"克里格方程奇异")
        a[i],a[j] = a[j],a[i]
        for k in range(i+1,n):
            factor = a[k][i]/a[i][i]
            for j in range(i,n+1):
                a[k][j] -= factor*a[i][j]
    x = [0.]*n
    for k in reversed(range(n)):
        x[k] = (a[k][-1]-dot(a[k][k+1:n],x[k+1:]))/a[k][k]
    for row,b in zip(matrix,rhs):
        near(dot(row,x),b,"普通克里格方程残差")
    return x


def estimate(pt,samples,p,omit=None):
    """Return both estimators, sharing the search and candidate sample order."""
    candidates = sorted((distance(pt,s[2],p["vertical_ratio"]),s) for s in samples if s[1]!=omit)
    picked,counts = [],Counter()
    for d,s in candidates:
        if d > p["radius"] or len(picked)==8:
            break
        if counts[s[1]] < 2:
            picked.append((d,s))
            counts[s[1]] += 1
    require(omit not in counts, "留出孔泄漏")
    n = len(picked)
    if n<3 or len(counts)<2:
        return None
    def gamma(h):
        return spherical(h,p["range"],p["nugget"],p["partial_sill"])
    rhs = [gamma(d) for d,s in picked]+[1.]
    system = [[gamma(distance(s[2],t[2],p["vertical_ratio"])) for _,t in picked]+[1.]
              for _,s in picked]+[[1.]*n+[0.]]
    result = solve(system,rhs)
    ok = result[:-1]
    var = dot(result,rhs)
    require(var>=-1e-7,"负克里格方差")
    # Independently recompute error variance without the Lagrange multiplier.
    near(2*dot(ok,rhs)-sum(w*dot(row,ok) for w,row in zip(ok,system)),var,"误差方差")
    nearest = picked[0][0]
    idw = [(nearest/d)**p["power"] if d>0 else 1. for d,_ in picked]
    idw = [w/sum(idw) for w in idw]
    grades = [s[3] for d,s in picked]
    near(sum(ok),1,"OK 无偏条件")
    near(sum(idw),1,"IDW 归一化")
    g = dot(idw,grades)
    require(min(grades)-1e-9 <= g <= max(grades)+1e-9,"IDW 越界")
    if nearest > 0:
        other = [1/d**p["power"] for d,s in picked]
        near(g,dot(grades,other)/sum(other),"IDW 回算")
    else:
        near(g,grades[0],"零距离")
    return dict(OK=dot(ok,grades),IDW=g,var=max(0.,var),n=n,holes=len(counts),nearest=nearest,
                negative=sum(w < -1e-10 for w in ok), weights=list(zip(picked,ok,idw)),mu=result[-1])


def grade_slice(lab,method,ore,samples,results):
    body = []
    def xy(x,z):
        return 100+x*13,125+(110-z)*9
    def color(g):
        if g is None:
            return "#d7dcdb"
        return ["#36638c","#6aacc5","#f1d887","#da8a44","#9c3e27"][sum(g>=a for a in (35,40,45,50))]
    for z in range(80,111,5):
        body += [line([xy(0,z),xy(60,z)],"#c5d4d7",1),text(68,xy(0,z)[1]+5,z)]
    shown = []
    for name,(x,y,z) in ore:
        if y!=17.5:
            continue
        result = results[name]
        g = result[method] if result else None
        x1,y1 = xy(x-5,z+lab.p["block_z"]/2)
        shown.append(name)
        body.append(rect(x1+.5,y1+.5,129,9*lab.p["block_z"]-1,color(g)))
    for name,h,(x,y,z),g,_ in samples:
        if abs(y-17.5)<=2.51:
            u,v = xy(x,z)
            body.append(f'<circle cx="{u}" cy="{v}" r="5" fill="{color(g)}" stroke="#152c3b" stroke-width="1.5"/>')
    for j,(g,tag) in enumerate([(30,"＜35"),(35,"35–40"),(40,"40–45"),(45,"45–50"),(50,"≥50"),(None,"未估")]):
        body += [rect(92+140*j,464,29,18,color(g)),text(128+140*j,480,tag)]
    body += [text(75,90,"质心层 N＝17.5 m   ·   东坐标 0 至 60 m   ·   圆点为投影带内组合样   ·   品位 %"),
             text(75,523,"纵向为高程。按同一色带显示组合样与估值块，分组左闭右开。块高见运行参数。")]
    require(shown,"估值剖面无块")
    return lab.svg(("45_" if method=="OK" else "47_")+method+"剖面.svg",
                   method+"   样点与估值块对照",body,560)


def swath_chart(lab,method,prefix,swaths):
    panels = []
    values = [r[k] for r in swaths for k in [4,7] if r[k] is not None]
    lo,hi = math.floor(min(values))-1, math.ceil(max(values))+1
    for axis,direction in enumerate("ENZ"):
        group = [r for r in swaths if r[0]==direction]
        y0 = 113+axis*178
        panels += [text(45,y0+40,direction),text(83,y0+7,hi),text(83,y0+112,lo),
                   line([(120,y0),(120,y0+110),(950,y0+110)],"#78939a",1)]
        for k,color in [(4,"#a8541b"),(7,"#0b7169")]:
            last = None
            for i,r in enumerate(group):
                x = 120+(i+.5)*830/len(group)
                if k==4:
                    panels.append(text(x,y0+132,f"{r[1]}–{r[2]}","middle"))
                if r[k] is None:
                    last = None
                    continue
                y = y0+110*(hi-r[k])/(hi-lo)
                if last and r[1]==last[2]:
                    panels.append(line([last[:2],(x,y)],color))
                panels.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{color}"/>')
                last = (x,y,r[2])
    panels += [rect(120,72,27,5,"#a8541b"),text(158,80,"组合样均值"),
               rect(375,72,27,5,"#0b7169"),text(412,80,"已估块均值"),
               text(120,648,"横轴为各方向的条带范围（m），纵轴为品位（%）。缺样或未估处断开，区间样本数见表。")]
    return lab.svg(prefix+"条带.svg",method+"   三向条带均值",panels,675)


def validate_method(lab,method,cv,ore,samples,results):
    k = 46 if method=="OK" else 48
    rows, errors, std = [], [], []
    for s,r in cv:
        err = r[method]-s[3] if r else None
        scaled = None
        if err is not None:
            errors.append(err)
            if method=="OK" and r["var"]>1e-12:
                scaled = err/math.sqrt(r["var"])
                std.append(scaled)
        holes = sorted({t[1] for ((_,t),_,_) in r["weights"]}) if r else []
        require(s[1] not in holes,"留孔样本污染")
        rows.append((s[0],s[1],s[3],r[method] if r else None,err,
                     scaled,r["n"] if r else 0,",".join(holes)))
    me = mean(errors)
    mae = mean(list(map(abs,errors)))
    rmse = math.sqrt(mean([e*e for e in errors])) if errors else None
    if errors:
        near(rmse**2,statistics.pvariance(errors)+me**2,"均方根误差")
        require(abs(me)<=mae+1e-9 and mae<=rmse+1e-9,"绝对误差")
    else:
        require(not any(r for _,r in cv),"留出计数")
    swaths = []
    for axis,maximum,step in [(0,60,10),(1,40,10),(2,132,6)]:
        sample_count = block_count = 0
        for start in range(0,maximum,step):
            def in_bin(pt):
                return start<=pt[axis]<start+step or pt[axis]==maximum==start+step
            values = [s[3] for s in samples if in_bin(s[2])]
            blocks = [results[name] for name,pt in ore if in_bin(pt)]
            pred = [r[method] for r in blocks if r]
            sample_count += len(values)
            block_count += len(blocks)
            if values or blocks:
                swaths.append(("ENZ"[axis],start,start+step,len(values),mean(values),len(blocks),
                               len(pred),mean(pred)))
        require((sample_count,block_count)==(len(samples),len(ore)),"条带计数")
    prefix = f"{k}_{method}"
    lab.done(k,f"对 {method} 逐孔整体留出，统计原始误差并沿 E、N、Z 三向分条带",
             [lab.csv(prefix+"整孔留出.csv","样号 留出孔 实测 预测 预测减实测 标准化误差 邻样数 参与孔",rows),
              lab.csv(prefix+"验证.csv","总样数 可预测 未估 ME MAE RMSE 标准化均值 标准化总体方差",
                      [(len(rows),len(errors),len(rows)-len(errors),me,mae,rmse,mean(std),
                        statistics.pvariance(std) if std else None)]),
              lab.csv(prefix+"条带.csv","方向 起 止 样数 样均值 块数 已估块数 已估均值",swaths),
              swath_chart(lab,method,prefix,swaths)],
             f"留出 {len(set(s[1] for s in samples))} 孔，可预测 {len(errors)}/{len(rows)}，"
             f"ME {fmt(me)}、MAE {fmt(mae)}、RMSE {fmt(rmse)} 个百分点。三向条带计数守恒",
             "整孔交叉验证，同源合成数据，无外部独立样本。"+(
                 "仅对正方差计算标准化误差。" if method=="OK" else "IDW 无克里格方差，标准化误差列留空。"))


def geostat(lab,samples,ore):
    p = lab.p
    center_id,center = min(ore,key=lambda row: math.dist(row[1],(30,20,98)))
    rings = [point("CENTER_"+center_id,center)]
    axes = [p["radius"],p["radius"],p["radius"]/p["vertical_ratio"]]
    for i,j in [(0,1),(0,2),(1,2)]:
        ring = []
        for k in range(72):
            q = list(center)
            q[i] += axes[i]*math.cos(k*math.pi/36)
            q[j] += axes[j]*math.sin(k*math.pi/36)
            near(distance(q,center,p["vertical_ratio"]),p["radius"],"搜索椭球截线")
            ring.append(q)
        rings.append(geometry("RING_"+"ENZ"[i]+"ENZ"[j],ring,closed=True))
    ellipsoid = lab.dxf("45_47_搜索椭球.dxf", rings)
    results = {name:estimate(pt,samples,p) for name,pt in ore}
    cv = [(s,estimate(s[2],samples,p,s[1])) for s in samples]
    weights = []
    for name,r in results.items():
        if r:
            for (d,s),w,u in r["weights"]:
                weights.append((name,s[0],s[1],d,s[3],w,u))
    weight_file = lab.csv("45_47_邻样权重.csv","块号 样号 孔号 椭球距m 样品位 OK权 IDW权",weights)
    for method,k in [("OK",45),("IDW",47)]:
        table = []
        for name,pt in ore:
            r = results[name]
            table.append((name,*pt,r[method] if r else None,r["n"] if r else 0,r["holes"] if r else 0,
                          r["nearest"] if r else None, "已估" if r else "邻域不足"))
            if method=="OK":
                table[-1] += tuple(r[i] if r else None for i in ("var","negative","mu"))
        estimated = [r for r in results.values() if r]
        require(sum(r[4] is not None for r in table)==len(estimated),"已估数量")
        head = "块号 E N Z 品位百分数 样数 孔数 最近椭球距m 状态"
        if method=="OK":
            head += " 方差 负权数 拉格朗日乘子"
            effect = "按预设球状变异函数求解普通克里格方程，逐块记录方差及负权"
            msg = f"有负权的块 {sum(r['negative']>0 for r in estimated)} 个，方程残差和方差双式复算通过"
        else:
            effect = f"用 {p['power']:g} 次距离幂次反比法估值，按同一搜索椭球选样"
            msg = "权值归一，逐块验证不超邻样范围并用未缩放距离重算"
        lab.done(k,effect,[lab.csv(f"{k}_{method}估值.csv",head,table),
                           grade_slice(lab,method,ore,samples,results),weight_file,ellipsoid,"参数.json"],
                 f"{len(estimated)}/{len(ore)} 块已估。"
                 +(f"均值 {fmt(mean([r[method] for r in estimated]))}%。"+msg if estimated
                   else "邻域不足，品位字段保持空白"),
                 "各块只估质心。两孔且至少三样，每孔至多二样，总数至多八样。预设参数不代表已获认可的工程模型。")
        validate_method(lab,method,cv,ore,samples,results)
    return results


def report_layers(lab,fresh,results):
    by_level = defaultdict(list)
    by_material = defaultdict(list)
    for row in fresh:
        # Ten-metre intervals, lower endpoint excluded.
        z = float(row[3])
        top = math.ceil(z/10)*10
        require(top-10 < z <= top,"台阶归属")
        by_level[top].append(row)
        by_material[top,row[8]].append(row)
    detail = [(t-10,t,c,len(rows),sum(float(r[10]) for r in rows),sum(float(r[12]) for r in rows))
              for (t,c),rows in sorted(by_material.items())]
    def summary(low,top,rows):
        ore = [r for r in rows if r[8]=="ORE"]
        waste = [r for r in rows if r[8]!="ORE"]
        ov,wv = [sum(float(r[10]) for r in group) for group in (ore,waste)]
        ot,wt = [sum(float(r[12]) for r in group) for group in (ore,waste)]
        known = [(results[r[0]],float(r[12])) for r in ore if results[r[0]]]
        tons = sum(t for _,t in known)
        grades = [sum(t*r[m] for r,t in known)/tons if tons else None for m in ("OK","IDW")]
        return [low,top,ov,wv,ot,wt,wt/ot if ot else None,wv/ot if ot else None,
                wv/ov if ov else None,tons,ot-tons,*grades]
    rows = [summary(t-10,t,group) for t,group in sorted(by_level.items())]
    total = summary("总计","",fresh)
    for i in [2,3,4,5,9,10]:
        near(sum(row[i] for row in rows),total[i],"分层汇总")
    near(sum(r[5] for r in detail),total[4]+total[5],"分材料汇总")
    for i in (11,12):
        if total[9]:
            near(sum(row[9]*row[i] for row in rows if row[9])/total[9],total[i],"全域吨位加权品位")
    lab.done(42,"按下开上闭的 10 m 台阶和材料汇总全域矿岩量，分列三种剥采比与已估吨位",
             [lab.csv("42_分层报告.csv","下界 上界 矿m3 岩m3 矿t 岩t 岩t每矿t 岩m3每矿t 岩m3每矿m3 已估矿t 未估矿t 已估OK品位百分数 已估IDW品位百分数",rows+[total]),
              lab.csv("42_材料报告.csv","下界 上界 材料 块数 体积m3 吨位t",detail)],
             f"{len(rows)} 层，矿 {total[4]:.2f} t、岩 {total[5]:.2f} t，总剥采比 {total[6]:.4f} t/t，分层分材料均平衡",
             "Q、HANG、FOOT 都计岩，ORE 按地质域计矿。无矿的比值、无估值的均品位留空。")


def run(out,config=None):
    p = parameters(config)
    out = Path(out)
    out.mkdir(parents=True,exist_ok=False)
    with (out/"参数.json").open("x",encoding="utf-8") as f:
        json.dump(p,f,ensure_ascii=False,indent=2,allow_nan=False)
    lab = Lab(out,p)
    holes = drill(lab)
    log_svg(lab,holes)
    samples,raw = intercepts(lab,holes)
    fields = geologic_model(lab,holes)
    ore,fresh,volume = grid(lab,fields)
    reserve_compare(lab,fields,holes,volume)
    geo_statistics(lab,samples,raw)
    variogram(lab,samples)
    results = geostat(lab,samples,ore)
    report_layers(lab,fresh,results)
    require(set(lab.index)==set(range(29,49))|{69,70,73,74,75,76,77,124,125},"课号缺项")
    return dict(sorted(lab.index.items()))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--config",type=Path)
    args = parser.parse_args()
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    config = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else None
    print(json.dumps(run(args.out,config),ensure_ascii=False,indent=2,allow_nan=False))

