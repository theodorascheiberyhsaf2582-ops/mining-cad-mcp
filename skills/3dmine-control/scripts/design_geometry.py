"""3DMine design v2 • reproducible metre-based geometry. Standard library only.

No defaults for mining parameters. Sections are intersections, not projections.
All XY calculations use a translated local origin. Exports restore the given E/N.
"""
from __future__ import annotations

import csv
import json
import math
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from html import escape
from pathlib import Path

EPS = 1e-7
MIN = 100 * EPS
MAX = 1e8
LIMIT = 32767  # DXF R12 signed index


def need(ok, message):
    if not ok:
        raise ValueError(message)


def number(v, field, positive=False):
    need(type(v) in (int, float) and -MAX <= v <= MAX
         and (not positive or v >= MIN), f"{field} 须为范围内的{'正' if positive else ''}有限数")
    return float(v)


def label(v, field):
    need(isinstance(v, str) and v.strip() == v and len(v) > 0
         and all(unicodedata.category(c) not in ("Cc", "Cs") for c in v),
         f"{field} 须为有效的非空文本")
    return v


def array(v, field, least=1, exact=None):
    need(isinstance(v, list) and len(v) >= least and (exact is None or len(v) == exact),
         f"{field} 数组长度或类型不符")
    return v


def keys(obj, name, required, optional=""):
    need(isinstance(obj, dict), f"{name} 须为对象")
    missing = set(required.split())-obj.keys()
    extra = obj.keys()-set((required+" "+optional).split())
    need(not missing, f"{name} 缺少字段 {sorted(missing)}")
    need(not extra, f"{name} 有未知字段 {sorted(map(str, extra))}")


def point(v, n, field):
    return tuple(number(x, field) for x in array(v, field, exact=n))


def edges(r):
    return zip(r, r[1:] + r[:1])


def pairs(path):
    return zip(path, path[1:])


def cross(a, b, p):
    return (b[0]-a[0]) * (p[1]-a[1]) - (b[1]-a[1]) * (p[0]-a[0])


def length(a, b):
    return math.hypot(b[0]-a[0], b[1]-a[1])


def side(a, b, p):
    """Signed distance to line, positive on its left."""
    return cross(a, b, p) / length(a, b)


def area(r):
    return math.fsum(cross(r[0], a, b) for a, b in pairs(r[1:])) / 2


def bbox(r):
    xs, ys = zip(*(p[:2] for p in r))
    return min(xs), min(ys), max(xs), max(ys)


def overlap(a, b, pad=0.):
    return a[0] <= b[2]+pad and b[0] <= a[2]+pad and a[1] <= b[3]+pad and b[1] <= a[3]+pad


def at(a, b, t):
    return tuple(x + (y-x)*t for x, y in zip(a, b))


def on_z(r, z):
    return [(p[0], p[1], z) for p in r]


def dist_seg(p, a, b):
    d = length(a, b)
    if d == 0:
        return length(p, a)
    t = ((p[0]-a[0])*(b[0]-a[0]) + (p[1]-a[1])*(b[1]-a[1])) / (d*d)
    return length(p, at(a, b, max(0., min(1., t))))


def seg_gap(a, b, c, d):
    if (cross(a, b, c)*cross(a, b, d) < 0 and cross(c, d, a)*cross(c, d, b) < 0):
        return 0.
    return min(dist_seg(a, c, d), dist_seg(b, c, d), dist_seg(c, a, b), dist_seg(d, a, b))


def valid_ring(r, title, convex):
    need(3 <= len(r) <= 4096 and all(length(a, b) >= MIN for a, b in edges(r)),
         f"{title} 应有 3～4096 个有序顶点，去除首末复点和极短边")
    n = len(r)
    if area(r) < 0:
        r = r[:1] + r[:0:-1]
    need(area(r) > EPS**2, f"{title} 面积退化")
    es = list(edges(r))
    boxes = [bbox(e) for e in es]
    for i, (a, b) in enumerate(es):
        prev = r[i-1]
        if convex:
            need(side(prev, a, b) > EPS, f"{title} 须严格凸，去除共线顶点")
        else:
            need(min(dist_seg(prev, a, b), dist_seg(b, prev, a)) > EPS,
                 f"{title} 相邻边回折")
        for j in range(i+2, n):
            if i == 0 and j == n-1:
                continue
            if overlap(boxes[i], boxes[j], EPS):
                need(seg_gap(a, b, *es[j]) > EPS, f"{title} 自交、重复顶点或贴边")
    return r


def within(p, ring):
    odd = False
    for a, b in edges(ring):
        if dist_seg(p, a, b) <= EPS:
            return True
        if (a[1] > p[1]) != (b[1] > p[1]) and (cross(a, b, p) > 0) == (b[1] > a[1]):
            odd = not odd
    return odd


def contains_seg(r, a, b):
    """Split at *all* boundary intersections including concave vertex contacts."""
    if not within(a, r) or not within(b, r):
        return False
    d = length(a, b)
    if d <= EPS:
        return True
    ts = [0., 1.]
    for c, e in edges(r):
        l, h = cross(a, b, c), cross(a, b, e)
        if l*h < 0:
            p = at(c, e, l/(l-h))
            t = ((p[0]-a[0])*(b[0]-a[0]) + (p[1]-a[1])*(b[1]-a[1])) / d**2
            if 0 < t < 1:
                ts.append(t)
        if abs(l) <= d*EPS and dist_seg(c, a, b) <= EPS:
            ts.append(min(length(a, c)/d, 1.))
    ts.sort()
    return all((v-u)*d <= EPS or within(at(a, b, (u+v)*.5), r) for u, v in pairs(ts))


def overlap_convex(a, b):
    """Positive-area intersection by separating axes. Touching faces are allowed."""
    return all(max(side(v, w, p) for p in y) > EPS
               for x, y in ((a, b), (b, a)) for v, w in edges(x))


def clip(poly, fn):
    """Sutherland-Hodgman against fn >= 0. Affine fn in the same XY frame."""
    if not poly:
        return []
    prev = poly[-1]
    left = fn(prev)
    out = []
    for p in poly:
        right = fn(p)
        if left*right < 0:
            out.append(at(prev, p, left/(left-right)))
        if right >= 0:
            out.append(p)
        prev, left = p, right
    return out


def intersection(poly, r):
    for a, b in edges(r):
        poly = clip(poly, lambda p: cross(a, b, p))
        if len(poly) < 3:
            return []
    return poly if area(poly) > EPS**2 else []


def integral(r, fn):
    if len(r) < 3:
        return 0.
    return math.fsum(cross(r[0], a, b) * (fn(r[0])+fn(a)+fn(b)) / 6
                     for a, b in pairs(r[1:]))


def offset(r, d):
    """Outward miter at intersections of adjacent translated supporting lines."""
    if d == 0:
        return r
    normals = [((b[1]-a[1])/length(a, b), (a[0]-b[0])/length(a, b)) for a, b in edges(r)]
    out = []
    for i, (x, y) in enumerate(r):
        u, v = normals[i-1], normals[i]
        den = 1 + u[0]*v[0] + u[1]*v[1]
        need(den > 1e-10, "过尖转角的等距扩边病态，请分段建模")
        out.append((x + d*(u[0]+v[0])/den, y + d*(u[1]+v[1])/den))
    for (a, b), (c, e) in zip(edges(r), edges(out)):
        need(max(abs(side(a, b, p)+d) for p in (c, e)) <= EPS, "等距扩边精度不足")
    return out


@dataclass(frozen=True)
class Ground:
    triangle: list
    box: tuple
    grad_x: float
    grad_y: float

    def z(self, p):
        x, y, z = self.triangle[0]
        return z + self.grad_x*(p[0]-x) + self.grad_y*(p[1]-y)


class TerrainIndex:
    """AABB index for repeated overlay / block queries, preserving source faces."""
    def __init__(self, data):
        self.data = data
        self.root = self.split(data)

    def split(self, faces):
        box = (min(f.box[0] for f in faces), min(f.box[1] for f in faces),
               max(f.box[2] for f in faces), max(f.box[3] for f in faces))
        if len(faces) <= 12:
            return box, faces, ()
        axis = int(box[3]-box[1] > box[2]-box[0])
        ordered = sorted(faces, key=lambda f: f.box[axis]+f.box[axis+2])
        mid = len(ordered)//2
        return box, (), (self.split(ordered[:mid]), self.split(ordered[mid:]))

    def candidates(self, box):
        stack = [self.root]
        while stack:
            extent, faces, children = stack.pop()
            if overlap(box, extent):
                stack.extend(children)
                for f in faces:
                    if overlap(box, f.box):
                        yield f

    def __iter__(self):
        return iter(self.data)


def terrain(obj, xy):
    keys(obj, "open.terrain", "vertices triangles")
    nodes = [xy(v, 3, "地形顶点") for v in array(obj["vertices"], "地形顶点", 3)]
    idxs = array(obj["triangles"], "地形三角形")
    need(max(len(nodes), len(idxs)) <= LIMIT, "地形网超出 R12 单网容量，请裁到工作区")
    need(len(set(v[:2] for v in nodes)) == len(nodes), "地形有重复 XY 或同点多高")
    data, used, owner, adj = [], set(), {}, defaultdict(set)
    for i, ids in enumerate(idxs):
        array(ids, "三角形索引", exact=3)
        need(all(type(k) is int and 0 <= k < len(nodes) for k in ids) and len(set(ids)) == 3,
             "地形须用有效的零基三角形索引")
        a, b, c = (nodes[k] for k in ids)
        if cross(a, b, c) < 0:
            b, c = c, b
            ids = [ids[0], ids[2], ids[1]]
        tri = [a, b, c]
        den = cross(a, b, c)
        need(den > MIN*max(length(u, v) for u, v in edges(tri)), "地形三角形投影退化")
        gx = ((b[2]-a[2])*(c[1]-a[1]) - (c[2]-a[2])*(b[1]-a[1])) / den
        gy = ((c[2]-a[2])*(b[0]-a[0]) - (b[2]-a[2])*(c[0]-a[0])) / den
        facet = Ground(tri, bbox(tri), gx, gy)
        need(all(abs(facet.z(p)-p[2]) <= EPS for p in tri), "地形平面回代误差过大")
        data.append(facet)
        used.update(ids)
        for u, v in edges(ids):
            need((u, v) not in owner, "地形存在重复面、非流形边或同侧重叠")
            owner[u, v] = i
            if (v, u) in owner:
                j = owner[v, u]
                adj[i].add(j)
                adj[j].add(i)
    need(len(used) == len(nodes), "地形有未引用顶点")
    stack, seen = [0], {0}
    while stack:
        for k in adj[stack.pop()] - seen:
            seen.add(k)
            stack.append(k)
    need(len(seen) == len(data), "地形网须通过共边连通")
    active = []
    for f in sorted(data, key=lambda g: g.box[0]):
        active = [g for g in active if g.box[2]+EPS >= f.box[0]]
        for g in active:
            if not overlap(f.box, g.box, EPS):
                continue
            r, s = f.triangle, g.triangle
            if len(set(r).intersection(s)) == 2:
                continue  # incidence and sides already checked
            need(not overlap_convex(r, s), "地形面投影交叠")
            for src, dst in ((r, s), (s, r)):
                for p in src:
                    if p not in dst:
                        need(all(dist_seg(p, a, b) > EPS for a, b in edges(dst)),
                             "地形有悬接点、相邻点过近或重复边")
        active.append(f)
    return TerrainIndex(data), [(nodes[u], nodes[v]) for u, v in owner if (v, u) not in owner]


def ground_cells(r, ground):
    for f in ground.candidates(bbox(r)):
        part = intersection(r, f.triangle)
        if part:
            yield part, f


def cover_ground(crest, ground, rims):
    # Any hole or external rim crossing the *interior* is disallowed, even a tiny one.
    for a, b in rims:
        seg = [a[:2], b[:2]]
        for u, v in edges(crest):
            seg = clip(seg, lambda p: side(u, v, p)-EPS)
            if not seg:
                break
        need(not seg, "地形网边界或孔洞穿越坑顶投影")
    parts = list(ground_cells(crest, ground))
    need(math.isclose(math.fsum(area(r) for r, _ in parts), area(crest), rel_tol=1e-9,
                      abs_tol=EPS**2), "地形未完全覆盖坑顶投影")
    heights = [f.z(p) for r, f in parts for p in r]
    return min(heights), max(heights)


def daylight(r, top, floor):
    ds = [top(p)-floor(p) for p in r]
    if max(abs(d) for d in ds) <= EPS:
        return None
    pts = []
    for (a, b), (x, y) in zip(edges(r), edges(ds)):
        if abs(x) <= EPS:
            pts.append(a)
        if x*y < 0:
            pts.append(at(a, b, x/(x-y)))
    if len(pts) > 1:
        p, q = max(((a, b) for a, b in edges(pts)), key=lambda e: length(*e))
        if length(p, q) > EPS:
            return [(*p, top(p)), (*q, top(q))]
    return None


def cut_volume(r, floor, cap, ground, traces):
    """Integrate positive thickness between pit face and min(ground, cap)."""
    parts = []
    for poly, f in ground_cells(r, ground):
        line = daylight(poly, f.z, floor)
        if line:
            traces.append(line)
        solid = clip(poly, lambda p: f.z(p)-floor(p))
        if len(solid) < 3:
            continue
        # Integral of the minimum of two affine functions, partition at the tie.
        if max(f.z(p) for p in solid) <= cap:
            v = integral(solid, lambda p: f.z(p)-floor(p))
        elif min(f.z(p) for p in solid) >= cap:
            v = integral(solid, lambda p: cap-floor(p))
        else:
            v = integral(clip(solid, lambda p: cap-f.z(p)), lambda p: f.z(p)-floor(p))
            v += integral(clip(solid, lambda p: f.z(p)-cap), lambda p: cap-floor(p))
        parts.append(v)
    return math.fsum(parts)


@dataclass
class Unit:
    name: str
    foot: list
    crest: list
    lo: float
    hi: float
    run_per_m: float
    volume: float
    cut: float | None = None

    def __post_init__(self):
        self.box = bbox(self.crest)

    def calc_cut(self, ground, traces, first):
        # Bottom of upper slices is an accounting plane in the interior.
        portions = [cut_volume(self.foot, lambda _: self.lo, self.hi, ground,
                               traces if first else [])]
        for (a, b), (u, v) in zip(edges(self.foot), edges(self.crest)):
            def floor(p):
                return self.lo - side(a, b, p)/self.run_per_m

            portions.append(cut_volume([a, u, v, b], floor, self.hi, ground, traces))
        self.cut = math.fsum(portions)
        need(-EPS <= self.cut <= self.volume*(1+1e-8)+EPS, "地形切方与理想台阶体积不符")
        self.cut = min(max(self.cut, 0.), self.volume)

    def status(self, block, ground):
        """Test the complete AABB, including extrema interior to its projection."""
        rect, box, low, high = block
        l, h = max(low, self.lo), min(high, self.hi)
        if h-l <= EPS or not overlap(self.box, box, -EPS):
            return "outside"
        inside = low >= self.lo-EPS and high <= self.hi+EPS
        run = self.run_per_m
        # Widening convex frustum. Its section at h bounds every possible XY.
        possible = rect
        for a, b in edges(self.foot):
            dist = lambda p: side(a, b, p)
            if min(dist(p) for p in rect) + (l-self.lo)*run < -EPS:
                inside = False
            possible = clip(possible, lambda p: dist(p)+(h-self.lo)*run-EPS)
            if len(possible) < 3 or area(possible) <= EPS**2:
                return "outside"
        if not ground:
            return "inside" if inside else "partial"
        if inside and all(f.z(p) >= high-EPS for r, f in ground_cells(rect, ground) for p in r):
            return "inside"
        # Need z above the lower block/slice bound AND above every sloping face.
        # This catches an internal DTM depression, or a hill missed by all corners.
        for r, f in ground_cells(possible, ground):
            r = clip(r, lambda p: f.z(p)-l-EPS)
            if run:
                for a, b in edges(self.foot):
                    r = clip(r, lambda p: side(a, b, p)+(f.z(p)-self.lo)*run-EPS)
                    if not r:
                        break
            if len(r) >= 3 and area(r) > EPS**2:
                return "partial"
        return "outside"


def shell(rings, expected):
    """One indexed closed outer shell, including horizontal berms and end caps."""
    triangles = []
    for ring, reverse in ((rings[0], True), (rings[-1], False)):
        for b, c in pairs(ring[1:]):
            triangles.append((ring[0], c, b) if reverse else (ring[0], b, c))
    for lower, upper in pairs(rings):
        for (a, b), (u, v) in zip(edges(lower), edges(upper)):
            triangles.extend(((a, b, v), (a, v, u)))
    need(len(triangles) <= LIMIT, "超出 R12 单网面数")
    o = rings[0][0]
    directed, vol = set(), []
    for tri in triangles:
        for a, b in edges(tri):
            need(a != b and (a, b) not in directed, "壳面重复、退化或朝向冲突")
            directed.add((a, b))
        (x, y, z), (u, v, w), (s, t, k) = [tuple(a-b for a, b in zip(p, o)) for p in tri]
        vol.append((x*(v*k-w*t) + y*(w*s-u*k) + z*(u*t-v*s))/6)
    need(all((b, a) in directed for a, b in directed), "壳面有自由边")
    check = math.fsum(vol)
    need(check > 0 and math.isclose(check, expected, rel_tol=1e-8),
         "壳面有向体积与分层体积不符")
    return triangles, check


def x_cut(r, y):
    xs = []
    for a, b in edges(r):
        if abs(a[1]-y) <= EPS:
            xs.append(a[0])
        if (a[1]-y)*(b[1]-y) < 0:
            xs.append(at(a, b, (y-a[1])/(b[1]-a[1]))[0])
    return (min(xs), max(xs)) if xs and max(xs)-min(xs) > EPS else None


def slice_segments(path, idx, value):
    """Segments or isolated points of a polyline on a constant ordinate plane."""
    for a, b in pairs(path):
        da, db = a[idx]-value, b[idx]-value
        if abs(da) <= EPS and abs(db) <= EPS:
            yield a, b
        elif abs(da) <= EPS:
            yield a, a
        elif abs(db) <= EPS:
            yield b, b
        elif da*db < 0:
            p = at(a, b, da/(da-db))
            yield p, p


def connects(path, other):
    z = path[0][2]
    return any(seg_gap(a, b, u, v) <= EPS
               for u, v in slice_segments(other, 2, z) for a, b in pairs(path))


def touches_plan(path, ring):
    return any(within(p, ring) for p in path) or any(
        seg_gap(a, b, u, v) <= EPS for a, b in pairs(path) for u, v in edges(ring))


def col_safe(v):
    if isinstance(v, str) and v.lstrip().startswith(("=", "-", "+", "@")):
        return "'" + v
    return v


class Model:
    def __init__(self, spec):
        self.spec = spec
        self.open = spec["mode"] == "open"
        need(self.open or spec["mode"] == "underground", "mode 取 open 或 underground")
        self.name = label(spec["name"], "name")
        self.crs = label(spec["crs"], "crs")
        self.datum = label(spec["z_datum"], "z_datum")
        self.origin = point(array(spec["boundary"], "boundary", 3)[0], 2, "矿权起点")
        self.bound = self.ring(spec["boundary"], "矿权", False)
        self.low = number(spec["zmin"], "zmin")
        self.high = number(spec["zmax"], "zmax")
        need(self.high-self.low >= MIN, "矿权高程上下界无效")
        self.units, self.lines, self.meshes, self.points = [], [], [], []
        self.profiles, self.paths, self.plots, self.files = [], [], [], []
        self.metrics, self.tables, self.warnings, self.ground = {}, {}, [], []
        self.tables["alignment.csv"] = [[
            "图层", "名称", "段号", "起E_m", "起N_m", "起Z_m", "终E_m", "终N_m", "终Z_m",
            "平距_m", "高差_m", "实长_m", "纵坡_pct", "纵坡合规", "中心线界内", "标高界内",
            "至边界最小平距_m", "平面半宽包络界内"]]
        self.selection, self.details = [], []
        self.line("BOUND_LOW", on_z(self.bound, self.low), True)
        self.line("BOUND_HIGH", on_z(self.bound, self.high), True)
        self.plots.append(("bound", self.bound, True))

    def xy(self, v, n, field):
        p = point(v, n, field)
        return (p[0]-self.origin[0], p[1]-self.origin[1], *p[2:])

    def world(self, p):
        return (p[0]+self.origin[0], p[1]+self.origin[1], *p[2:])

    def ring(self, raw, title, convex=True):
        return valid_ring([self.xy(v, 2, title) for v in array(raw, title, 3)], title, convex)

    def xyz(self, p):
        return self.xy(p, 3, "路径点")

    def check_unit(self, r, low, high, title):
        need(self.low-EPS <= low < high <= self.high+EPS, f"{title} 超出矿权高程")
        need(all(contains_seg(self.bound, a, b) for a, b in edges(r)), f"{title} 越出矿权平面界线")

    def line(self, layer, path, closed=False):
        self.lines.append((layer, path, closed))

    def trace_path(self, kind, layer, path, name, width, limit=None):
        road = kind == "road"
        self.line(layer, path)
        self.paths.append((kind, path))
        self.plots.append((kind, path, False))
        distances, grades = [], []
        ok_xy, ok_z, ok_width = True, True, True
        for i, (a, b) in enumerate(pairs(path), 1):
            run, dz, length_3 = length(a, b), b[2]-a[2], math.dist(a, b)
            need(length_3 >= MIN and (kind == "access" or run >= MIN), f"{name} 有零长或不支持的竖直段")
            slope = 100*dz/run if run > EPS else None
            if slope is not None:
                grades.append(abs(slope))
            distances.append(length_3)
            center = contains_seg(self.bound, a, b)
            ok_xy &= center
            z_ok = self.low-EPS <= min(a[2], b[2]) and max(a[2], b[2]) <= self.high+EPS
            ok_z &= z_ok
            edge = min(seg_gap(a, b, c, d) for c, d in edges(self.bound))
            width_ok = center and edge+EPS >= width/2
            ok_width &= width_ok
            self.tables["alignment.csv"].append(
                [layer, name, i, *self.world(a), *self.world(b), run, dz, length_3, slope,
                 "" if limit is None or slope is None else abs(slope) <= limit+1e-9, center, z_ok, edge, width_ok])
        if not ok_xy or not ok_z or not ok_width:
            self.warnings.append(f"{name} 的中心线、标高或平面半宽范围超出矿权，逐段复核用地及权属")
        if road:
            self.metrics.update(road_max_grade_pct=max(grades), road_grade_ok=max(grades) <= limit+1e-9,
                                road_width_m=width, road_horizontal_m=math.fsum(length(a, b) for a, b in pairs(path)),
                                road_grade_limit_pct=limit, road_corridor_inside_xy=ok_width,
                                road_center_inside_z=ok_z)
            if not self.metrics["road_grade_ok"]:
                self.warnings.append("道路有路段超过输入纵坡限值，详见 alignment.csv")
        if kind == "access" and limit is not None:
            self.metrics.update(access_grade_limit_pct=limit, access_max_grade_pct=max(grades,default=None),
                                access_vertical_segments=len(distances)-len(grades))
            if len(grades)<len(distances):
                self.warnings.append("主开拓含竖直段，纵坡百分比不适用。另行复核提升及衔接条件")
            if grades and max(grades)>limit+1e-9:
                self.warnings.append("主开拓有路段超过输入纵坡核对值，详见 alignment.csv")
        return math.fsum(distances)

    def open_pit(self):
        o = self.spec["open"]
        keys(o, "open", "bottom floor_z height benches berm face_deg road road_width max_grade_pct", "terrain")
        r = self.ring(o["bottom"], "坑底")
        z = number(o["floor_z"], "floor_z")
        n = o["benches"]
        need(type(n) is int and n > 0 and 4*n*len(r)-4 <= LIMIT, "台阶数须为正整数且符合 R12 单网容量")
        h = number(o["height"], "height", True)
        w = number(o["berm"], "berm")
        need(w == 0 or w >= MIN, "平台宽应为零或有效正值")
        theta = number(o["face_deg"], "face_deg")
        need(0 < theta < 90, "坡面角应在 0° 与 90° 之间")
        k = 1/math.tan(math.radians(theta))
        d = h*k
        need(MIN <= d <= MAX, "坡面水平投影病态")
        top_z = z + n*h
        extent = n*d + (n-1)*w
        outer = offset(r, extent)
        self.check_unit(outer, z, top_z, "终了坑界")
        if w == 0 and n > 1:
            self.warnings.append("输入平台宽为零，台阶间无水平平台")
        if "terrain" in o:
            self.ground, rim = terrain(o["terrain"], self.xy)
            gmin, gmax = cover_ground(outer, self.ground, rim)
            self.metrics.update(terrain_min_z=gmin, terrain_max_z=gmax,
                                terrain_above_top_m=max(gmax-top_z, 0.),
                                terrain_below_floor_m=max(z-gmin, 0.))
            if gmax > top_z+EPS:
                self.warnings.append("坑顶投影内有地表高于设计顶界，切方在顶界截断，须重新核对出露与上覆范围")
            if gmin < z-EPS:
                self.warnings.append("坑顶投影内局部地形低于坑底，切方只累计正厚度，未计填方")
            self.warnings.append("PIT_SHELL 为理想封顶包络，DTM 为输入地形。地形切方单独积分，两个网均保留原几何")
            self.meshes.append(("DTM", [f.triangle for f in self.ground]))
        else:
            self.warnings.append("缺少地形，只能核算理想台阶包络和相应整块，无法据此确定实际出露与挖方")
        rings, traces = [], []
        table = [["组号", "底标高_m", "顶标高_m", "坡脚偏距_m", "坡顶偏距_m",
                  "坡脚面积_m2", "半高面积_m2", "坡顶面积_m2", "理想体积_m3", "地形切方_m3"]]
        for j in range(n):
            start = j*(d+w)
            lo, hi = z+j*h, z+(j+1)*h
            name = f"B{j+1:02d}"
            foot = offset(r, start)
            crest = offset(r, start+d)
            mid = offset(r, start+d*.5)
            v = h*(area(foot)+4*area(mid)+area(crest))/6
            unit = Unit(name, foot, crest, lo, hi, k, v)
            self.units.append(unit)
            if self.ground:
                unit.calc_cut(self.ground, traces, j == 0)
                if j > 0 and w > 0:
                    for (a, b), (u, t) in zip(edges(self.units[-2].crest), edges(foot)):
                        for poly, f in ground_cells([a, u, t, b], self.ground):
                            line = daylight(poly, f.z, lambda _: lo)
                            if line:
                                traces.append(line)
            bottom, top = on_z(foot, lo), on_z(crest, hi)
            if j == 0 or w:
                rings.append(bottom)
            rings.append(top)
            self.line(name+"_TOE", bottom, True)
            self.line(name+"_CREST", top, True)
            self.plots.extend((("toe", foot, True), ("crest", crest, True)))
            table.append([name, lo, hi, start, start+d, area(foot), area(mid), area(crest), v, unit.cut])
            self.details.append(dict(group=name, zmin=lo, zmax=hi, volume_m3=v, terrain_cut_m3=unit.cut,
                                     toe_area_m2=area(foot), crest_area_m2=area(crest)))
        self.tables["benches.csv"] = table
        ideal = math.fsum(u.volume for u in self.units)
        triangles, mesh_v = shell(rings, ideal)
        self.meshes.insert(0, ("PIT_SHELL", triangles))
        self.metrics.update(pit_volume_m3=ideal, shell_volume_m3=mesh_v, top_area_m2=area(outer),
                            bottom_area_m2=area(r), top_z=top_z, floor_z=z, benches=n,
                            height_m=h, berm_m=w, face_deg=theta, crest_offset_m=extent,
                            terrain_cut_m3=math.fsum(u.cut for u in self.units) if self.ground else None)
        seen = set()
        for line in traces:
            key = tuple(sorted(tuple(round(x, 7) for x in p) for p in line))
            if key not in seen:
                seen.add(key)
                self.line("CONTACT", line)
                self.plots.append(("contact", line, False))
        road = [self.xyz(p) for p in array(o["road"], "road", 2)]
        width = number(o["road_width"], "road_width", True)
        limit = number(o["max_grade_pct"], "max_grade_pct")
        need(limit >= 0, "最大纵坡不得为负")
        self.metrics["road_length_m"] = self.trace_path("road", "ROAD_REF", road, "道路", width, limit)
        self.metrics["road_intersects_plan"] = touches_plan(road, outer)
        self.warnings.append("道路为给定中心线，只核查长度、纵坡及矿权关系。未嵌入坑壁，未扣道路占量，线形与通行性待复核")
        if self.metrics["road_intersects_plan"]:
            self.warnings.append("道路中心线投影与坑顶范围相交，若需切入坑壁须重建嵌路网并复算")
        return rings

    def underground(self):
        o = self.spec["underground"]
        keys(o, "underground", "levels access drifts stopes width height")
        levels = sorted(number(z, "levels") for z in array(o["levels"], "levels"))
        need(self.low-EPS <= levels[0] and levels[-1] <= self.high+EPS
             and all(b-a >= MIN for a, b in pairs(levels)), "水平标高重复、过近或越界")
        w = number(o["width"], "width", True)
        h = number(o["height"], "height", True)
        self.metrics.update(levels=levels, width_m=w, height_m=h)
        access = [self.xyz(p) for p in array(o["access"], "access", 2)]
        grade_limit = self.spec.get("site", {}).get("access_limit_pct")
        if grade_limit is not None:
            grade_limit = number(grade_limit, "site.access_limit_pct")
            need(grade_limit >= 0, "主开拓最大纵坡不得为负")
        la = self.trace_path("access", "ACCESS", access, "主开拓", w, grade_limit)
        drifts = {}
        dt = [["图层", "巷道编号", "水平标高_m", "中心线长_m", "矩形断面参考量_m3", "中心线连通主开拓"]]
        for i, item in enumerate(array(o["drifts"], "drifts"), 1):
            keys(item, "drift", "id path")
            name = label(item["id"], "drift.id")
            need(name not in drifts, "巷道编号重复")
            path = [self.xyz(p) for p in array(item["path"], "巷道线", 2)]
            z = path[0][2]
            need(all(abs(p[2]-z) <= EPS for p in path) and any(abs(k-z) <= EPS for k in levels),
                 f"巷道 {name} 须为给定水平上的等高线")
            layer = f"DRIFT_{i:03}"
            size = self.trace_path("drift", layer, path, name, w)
            drifts[name] = path
            dt.append([layer, name, z, size, size*w*h])
        reachable = {name for name, path in drifts.items() if connects(path, access)}
        pending = list(reachable)
        while pending:
            anchor = drifts[pending.pop()]
            for name, path in drifts.items():
                if name not in reachable and connects(path, anchor):
                    reachable.add(name)
                    pending.append(name)
        for entry in dt[1:]:
            entry.append(entry[1] in reachable)
        self.tables["drifts.csv"] = dt
        if len(drifts) > len(reachable):
            self.warnings.append("部分巷道中心线未与主开拓连通，见 drifts.csv")
        table = [["图层前缀", "采场编号", "底标高_m", "顶标高_m", "面积_m2", "几何体积_m3",
                  "壳面体积_m3", "有可达巷道接触", "上下界均为给定水平"]]
        ids = set()
        count = off_level = 0
        volumes = []
        for i, item in enumerate(array(o["stopes"], "stopes"), 1):
            keys(item, "stope", "id ring zmin zmax")
            name = label(item["id"], "stope.id")
            need(name not in ids, "采场编号重复")
            ids.add(name)
            r = self.ring(item["ring"], name)
            low = number(item["zmin"], "stope.zmin")
            high = number(item["zmax"], "stope.zmax")
            need(high-low >= MIN, f"采场 {name} 高度无效")
            self.check_unit(r, low, high, name)
            for u in self.units:
                if min(u.hi, high)-max(u.lo, low) > EPS and overlap(u.box, bbox(r)):
                    need(not overlap_convex(r, u.foot), f"采场 {name} 与 {u.name} 存在体积重叠")
            v = (high-low)*area(r)
            unit = Unit(name, r, r, low, high, 0., v)
            self.units.append(unit)
            base, top = on_z(r, low), on_z(r, high)
            mesh, check = shell([base, top], v)
            volumes.append(check)
            layer = f"ST_{i:03}"
            self.line(layer+"_BASE", base, True)
            self.line(layer+"_TOP", top, True)
            self.meshes.append((layer+"_SHELL", mesh))
            self.plots.append(("stope", r, True))
            hits = any(low-EPS <= drifts[key][0][2] <= high+EPS and touches_plan(drifts[key], r)
                       for key in reachable)
            aligned = all(any(abs(z-k) <= EPS for k in levels) for z in (low, high))
            count += int(hits)
            off_level += int(not aligned)
            table.append([layer, name, low, high, area(r), v, check, hits, aligned])
            self.details.append(dict(group=name, layer=layer, zmin=low, zmax=high,
                                     volume_m3=v, connected=hits, levels_aligned=aligned))
        self.tables["stopes.csv"] = table
        if off_level:
            self.warnings.append(f"{off_level} 个采场上下界与给定水平不完全对应，见 stopes.csv")
        if count < len(ids):
            self.warnings.append(f"{len(ids)-count} 个采场未与可达巷道中心线接触，见 stopes.csv")
        ld = math.fsum(row[3] for row in dt[1:])
        self.metrics.update(stope_volume_m3=math.fsum(u.volume for u in self.units),
                            shell_volume_m3=math.fsum(volumes), access_length_m=la,
                            drift_length_m=ld, reference_excavation_m3=(la+ld)*w*h,
                            access_reference_m3=la*w*h, drift_reference_m3=ld*w*h,
                            reachable_drifts=len(reachable), connected_stopes=count,
                            drift_count=len(drifts), stope_count=len(ids))
        self.warnings.append("采场与井巷分别计量，未作相互扣除或交叉扣重。井巷按给定矩形断面乘中心线长估算，竖井采用同一参考断面")
        self.warnings.append("连通仅核对中心线及采场接触，含边界点接触。井巷断面包络、转弯、通行条件和实际可达性待复核")
        return []

    def blocks(self):
        seen = set()
        for b in array(self.spec["blocks"], "blocks"):
            name = label(b["id"], "block.id")
            need(name not in seen, "块号重复")
            seen.add(name)
            x, y, z = self.xyz([b["x"], b["y"], b["z"]])
            a, c, d = (number(b[k], k, True)/2 for k in ("dx", "dy", "dz"))
            r = [(x-a, y-c), (x+a, y-c), (x+a, y+c), (x-a, y+c)]
            block = (r, bbox(r), z-d, z+d)
            yield name, block, 8*a*c*d

    def choose(self):
        rows = [["块号", "空间状态", "计量分组", "相交组号_JSON", "体积_m3"]]
        for name, block, size in self.blocks():
            matches = [(u.name, u.status(block, self.ground)) for u in self.units
                       if block[3] > u.lo+EPS and block[2] < u.hi-EPS]
            hits = [(key, status) for key, status in matches if status != "outside"]
            status = "outside" if not hits else hits[0][1] if len(hits) == 1 else "partial"
            group = hits[0][0] if status == "inside" else ""
            self.selection.append(dict(id=name, status=status, group=group))
            rows.append([name, status, group, json.dumps([k for k, _ in hits], ensure_ascii=False), size])
        self.tables["selection.csv"] = rows
        counts = Counter(k["status"] for k in self.selection)
        self.metrics.update({f"blocks_{key}": counts[key] for key in ("inside", "outside", "partial")})
        self.warnings.append("块量仅覆盖输入的块。跨界或跨组块单列，未分配体积。包络体积不能代替块模型矿岩量")

    def section(self, rings):
        ref = max(self.units, key=lambda u: u.volume) if not self.open else self.units[0]
        box = bbox(ref.foot)
        y = (box[1]+box[3])*.5
        x0, _, x1, _ = bbox(self.bound)
        datum = self.metrics["top_z"] if self.open else self.high
        self.axis = [(x0, y, datum), (x1, y, datum)]
        self.metrics["section_n"] = y + self.origin[1]
        self.points = [("SEC_PTS", p) for p in self.axis]
        self.line("SECTION_A", self.axis)
        self.plots.append(("axis", self.axis, False))
        self.profiles = []
        self.cut_fill = []
        spans = [["分组", "位置", "剖切北坐标_m", "标高_m", "西端E_m", "东端E_m",
                  "距A西端_m", "距A东端_m", "实切水平宽_m"]]
        names = ("坡脚", "坡顶") if self.open else ("采场底", "采场顶")
        for unit in self.units:
            for name, ring, z in zip(names, (unit.foot, unit.crest), (unit.lo, unit.hi)):
                limits = x_cut(ring, y)
                if limits:
                    a, b = limits
                    spans.append([unit.name, name, y+self.origin[1], z, a+self.origin[0],
                                  b+self.origin[0], a-x0, b-x0, b-a])
        self.tables["section_spans.csv"] = spans

        def trace(kind, path, closed=False):
            self.profiles.append((kind, path, closed))
            pts = [(x, y, z) for x, z in path]
            if len(path) == 1:
                self.points.append(("AA_"+kind.upper(), pts[0]))
            else:
                self.line("AA_"+kind.upper(), pts, closed)

        if self.open:
            lr = [x_cut(r, y) for r in rings]
            need(all(lr), "无法构造贯穿坑底的 A–A′ 剖面")
            left = [(v[0], r[0][2]) for v, r in zip(lr, rings)]
            right = [(v[1], r[0][2]) for v, r in zip(lr, rings)]
            pit = left[::-1]+right
            trace("pit", pit)
            trace("cap", [pit[0], pit[-1]])
            covered = set()
            for f in self.ground:
                interval = x_cut(f.triangle, y)
                if not interval:
                    continue
                a, b = max(x0, interval[0]), min(x1, interval[1])
                if b-a <= EPS or (a, b) in covered:
                    continue
                covered.add((a, b))
                trace("ground", [(a, f.z((a, y))), (b, f.z((b, y)))])
                for (i, zi), (j, zj) in pairs(pit):
                    l, h = max(a, i), min(b, j)
                    if h-l <= EPS:
                        continue
                    def lower(x):
                        return zi+(zj-zi)*(x-i)/(j-i)

                    poly = [(l, lower(l)), (h, lower(h)), (h, datum), (l, datum)]
                    poly = clip(poly, lambda p: f.z((p[0], y))-p[1])
                    if len(poly) >= 3 and area(poly) > EPS**2:
                        self.cut_fill.append(poly)
        else:
            for unit in self.units:
                interval = x_cut(unit.foot, y)
                if interval:
                    a, b = interval
                    trace("stope", [(a, unit.lo), (b, unit.lo), (b, unit.hi), (a, unit.hi)], True)
            for z in self.metrics["levels"]:
                trace("level", [(x0, z), (x1, z)])
        for kind, path in self.paths:
            seen = set()
            for a, b in slice_segments(path, 1, y):
                if (a, b) in seen or min(a[0], b[0]) > x1 or max(a[0], b[0]) < x0:
                    continue
                seen.add((a, b))
                if math.dist(a, b) <= EPS:
                    trace(kind, [(a[0], a[2])])
                else:
                    # Limit coplanar path portions to the displayed section line.
                    if a[0] > b[0]:
                        a, b = b, a
                    if a[0] < x0:
                        a = at(a, b, (x0-a[0])/(b[0]-a[0]))
                    if b[0] > x1:
                        b = at(a, b, (x1-a[0])/(b[0]-a[0]))
                    trace(kind, [(a[0], a[2])] if math.dist(a, b) <= EPS
                          else [(a[0], a[2]), (b[0], b[2])])

    def dxf(self):
        layers = sorted(set(l for l, *_ in self.lines+self.points+self.meshes))
        need(len(layers) <= 1000, "超出单文件预览图层上限")
        coords = [["图层", "对象号", "几何", "点序", "东坐标_m", "北坐标_m", "标高_m"]]
        indices = [["图层", "面序", "顶点1", "顶点2", "顶点3"]]
        objects = Counter()
        tags = []
        weight = len(self.points)
        def emit(*codes):
            tags.extend(map(str, codes))

        def vertex(layer, kind, i, p):
            q = self.world(p)
            coords.append([layer, objects[layer], kind, i, *q])
            emit(10, format(q[0], ".17g"), 20, format(q[1], ".17g"), 30, format(q[2], ".17g"))

        for layer, p in self.points:
            objects[layer] += 1
            emit(0, "POINT", 8, layer)
            vertex(layer, "点", 1, p)
        for layer, path, closed in self.lines:
            objects[layer] += 1
            weight += len(path)+int(closed)
            emit(0, "POLYLINE", 8, layer, 66, 1, 70, 8+int(closed), 10, 0, 20, 0, 30, 0)
            for i, p in enumerate(path, 1):
                emit(0, "VERTEX", 8, layer, 70, 32)
                vertex(layer, "闭合线" if closed else "开线", i, p)
            emit(0, "SEQEND", 8, layer)
        meshes = []
        for layer, triangles in self.meshes:
            objects[layer] += 1
            weight += 3*len(triangles)
            nodes = dict.fromkeys(p for tri in triangles for p in tri)
            need(max(len(nodes), len(triangles)) <= LIMIT, f"{layer} 超出 R12 单网容量")
            meshes.append(dict(layer=layer, vertices=len(nodes), faces=len(triangles), closed=layer != "DTM"))
            emit(0, "POLYLINE", 8, layer, 66, 1, 70, 64, 71, len(nodes), 72, len(triangles),
                 10, 0, 20, 0, 30, 0)
            for i, p in enumerate(nodes, 1):
                nodes[p] = i
                emit(0, "VERTEX", 8, layer, 70, 192)
                vertex(layer, "网格顶点", i, p)
            for i, tri in enumerate(triangles, 1):
                a, b, c = (nodes[p] for p in tri)
                indices.append([layer, i, a, b, c])
                emit(0, "VERTEX", 8, layer, 70, 128, 10, 0, 20, 0, 30, 0, 71, a, 72, b, 73, c)
            emit(0, "SEQEND", 8, layer)
        need(weight <= 300000, "单图超过 view_dxf 预览容量，请按区域组织输入")
        self.tables["coordinates.csv"] = coords
        self.tables["faces.csv"] = indices
        mins = [min(row[i] for row in coords[1:]) for i in (4, 5, 6)]
        maxs = [max(row[i] for row in coords[1:]) for i in (4, 5, 6)]
        self.metrics["dxf"] = dict(lines=len(self.lines), points=len(self.points), meshes=meshes,
                                   faces=len(indices)-1, layers=len(layers), extent=[mins, maxs])
        body, tags = tags, []
        emit(0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009")
        for var, v in (("$EXTMIN", mins), ("$EXTMAX", maxs)):
            emit(9, var, 10, v[0], 20, v[1], 30, v[2])
        emit(0, "ENDSEC", 0, "SECTION", 2, "TABLES", 0, "TABLE", 2, "LTYPE", 70, 1,
             0, "LTYPE", 2, "CONTINUOUS", 70, 0, 3, "Solid line", 72, 65, 73, 0, 40, 0,
             0, "ENDTAB", 0, "TABLE", 2, "LAYER", 70, len(layers)+1)
        for i, layer in enumerate(["0"]+layers):
            emit(0, "LAYER", 2, layer, 70, 0, 62, 7 if not i else 1+i%6, 6, "CONTINUOUS")
        emit(0, "ENDTAB", 0, "ENDSEC", 0, "SECTION", 2, "BLOCKS", 0, "ENDSEC",
             0, "SECTION", 2, "ENTITIES")
        tags.extend(body)
        emit(0, "ENDSEC", 0, "EOF")
        data = ("\r\n".join(tags)+"\r\n").encode("ascii")
        need(len(data) <= 16*1024**2, "DXF 超出 16 MiB 读回上限，请裁到工作区")
        return data

    def save(self, out):
        rings = self.open_pit() if self.open else self.underground()
        self.choose()
        self.section(rings)
        data = self.dxf()
        out.mkdir(parents=True, exist_ok=False)

        def file(name):
            self.files.append(name)
            return out / name

        file("design.dxf").write_bytes(data)
        for name, rows in self.tables.items():
            with file(name).open("x", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows([col_safe(v) for v in row] for row in rows)
        file("plan.svg").write_text(plot(self), encoding="utf-8")
        file("section.svg").write_text(plot(self, section=True), encoding="utf-8")
        (out / "planes").mkdir()
        for i, u in enumerate(self.units if self.open else self.metrics["levels"], 1):
            stem = u.name if self.open else f"L{i:02d}"
            file(f"planes/{stem}.svg").write_text(plot(self, plane=u, code=stem), encoding="utf-8")
        (out / "detail").mkdir()
        with file("detail/block_labels.csv").open("x", encoding="utf-8-sig", newline="") as f:
            register = BlockLabels(self.spec["blocks"], csv.writer(f))
            file("detail/00-block-section.svg").write_text(
                plot(self, section=True, detail=True, code="M00", register=register), encoding="utf-8")
            for i, z in enumerate(sorted({(u.lo+u.hi)*.5 for u in self.units}), 1):
                file(f"detail/{i:02d}-block-plane.svg").write_text(
                    plot(self, detail=True, plane=z, code=f"M{i:02d}", register=register), encoding="utf-8")
        file("geometry.json")
        result = dict(schema="3dmine-design-geometry/2", name=self.name, mode=self.spec["mode"],
                      crs=self.crs, z_datum=self.datum, units="m", selection=self.selection,
                      metrics=self.metrics, groups=self.details, warnings=self.warnings, files=self.files)
        (out / "geometry.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
                                           + "\n", encoding="utf-8")
        return result


def build(spec, out):
    """Create a new output tree only. Caller owns transactional staging."""
    try:
        need(isinstance(spec, dict) and spec.get("schema") == "3dmine-design/2",
             "设计输入 schema 须为 3dmine-design/2")
        return Model(spec).save(Path(out))
    except KeyError as exc:
        raise ValueError(f"缺少几何输入字段 {exc}") from exc
    except (TypeError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError(f"几何输入类型或数值范围异常，{exc}") from exc


# Drawing sheets. World projections are plotted with a single scale in both axes.
LOOK = {
    "ore":    ("#edbd78", "", 11.0, "输入矿石块"),
    "waste":  ("#bccede", "", 11.0, "输入废石块"),
    "other":  ("#e3dee9", "", 11.0, "未分类块"),
    "slice":  ("#a33238", "", 3.0, "给定标高设计轮廓"),
    "bound":  ("#596d83", "9 5", 2.0, "矿权平面界线"),
    "axis":   ("#665398", "12 4 2 4", 1.9, "A–A′ 剖切位置"),
    "toe":    ("#137767", "", 2.4, "台阶坡脚"),
    "crest":  ("#bc6127", "", 2.2, "台阶坡顶"),
    "contact":("#6a4092", "", 3.0, "地表交迹片段"),
    "road":   ("#b53458", "9 4", 3.2, "道路参考中心线"),
    "stope":  ("#177d77", "", 2.5, "采场边界"),
    "access": ("#b53458", "", 3.5, "主开拓中心线"),
    "drift":  ("#ab601a", "", 3.2, "巷道中心线"),
    "level":  ("#8395a4", "6 5", 1.4, "给定水平"),
    "ground": ("#167258", "", 3.0, "输入地形"),
    "pit":    ("#bb5b22", "", 2.8, "理想境界"),
    "cap":    ("#8b6571", "8 4", 1.8, "理想顶界"),
    "cut":    ("#d9e8dd", "", 9.0, "地形限高内切方"),
}


def compact(s, width):
    s = str(s)
    k = 0
    for i, c in enumerate(s):
        k += 2 if unicodedata.east_asian_width(c) in "WFA" else 1
        if k > width:
            return s[:max(0, i-1)] + "…"
    return s


def scene(m, section, plane):
    if section:
        return m.profiles
    if plane is None:
        return m.plots
    curves = [("bound", m.bound, True), ("axis", m.axis, False)]
    if m.open:
        curves.extend([("toe", plane.foot, True), ("crest", plane.crest, True),
                       ("road", m.paths[0][1], False)])
        return curves
    for unit in m.units:
        if unit.lo-EPS <= plane <= unit.hi+EPS:
            curves.append(("stope", unit.foot, True))
    for kind, path in m.paths:
        if kind == "access":
            curves.extend((kind, [a, b], False) for a, b in slice_segments(path, 2, plane))
        elif abs(path[0][2]-plane) <= EPS:
            curves.append((kind, path, False))
    return curves


def dim(x):
    return f"{x:,.2f}" if x is not None else "无地形"


def caption(m, section, plane):
    v = m.metrics
    if m.open:
        title = "露天终了境界"
        if plane is not None:
            return "台阶平面", [
                ("标高区间 / m", f"{plane.lo:g} 至 {plane.hi:g}"),
                ("坡脚面积 / m²", dim(area(plane.foot))), ("坡顶面积 / m²", dim(area(plane.crest))),
                ("理想体积 / m³", dim(plane.volume)), ("地形切方 / m³", dim(plane.cut))]
        entries = [("底界至顶界 / m", f"{v['floor_z']:g} 至 {v['top_z']:g}"),
                   ("台阶数 × 高度 / m", f"{v['benches']} × {v['height_m']:g}"),
                   ("理想体积 / m³", dim(v["pit_volume_m3"])), ("地形切方 / m³", dim(v["terrain_cut_m3"])),
                   ("道路最大绝对纵坡", dim(v["road_max_grade_pct"])+" %")]
    else:
        title = "地下开拓与采场"
        entries = [("采场总数", str(v["stope_count"])), ("采场体积 / m³", dim(v["stope_volume_m3"])),
                   ("主开拓实长 / m", dim(v["access_length_m"])), ("巷道实长 / m", dim(v["drift_length_m"])),
                   ("中心线可达采场数", str(v["connected_stopes"]))]
        if plane is not None:
            return "水平布置", [("水平标高 / m", f"{plane:g}"),
                               ("相交采场含共面", str(sum(u.lo-EPS <= plane <= u.hi+EPS for u in m.units))),
                               ("水平巷道数", str(sum(abs(p[0][2]-plane) <= EPS
                                                  for kind, p in m.paths if kind == "drift")))]
    return title + ("剖面" if section else "总平面"), entries


def group_notes(m, section, plane, xy):
    """Screen-space leaders. Keep the coordinates and dimensions in the tables."""
    groups = defaultdict(list)
    n = len(m.units)
    y = m.axis[0][1]
    for i, unit in enumerate(m.units):
        if plane is not None:
            if (m.open and unit is not plane) or (not m.open and not unit.lo-EPS <= plane <= unit.hi+EPS):
                continue
        if section:
            ends = x_cut(unit.crest, y)
            if not ends:
                continue
            if m.open:
                a = xy((ends[1], unit.hi))
                label = unit.name+"  "+f"{unit.hi:g}"
            else:
                a = xy(((ends[0]+ends[1])/2, (unit.lo+unit.hi)/2))
                label = unit.name
        elif m.open:
            # Stagger pointers along outer edges. All polygons have matching vertices.
            ring = unit.crest
            j = i % len(ring)
            t = .5 if n <= len(ring) else .2+.6*((i//len(ring)+1)/(n//len(ring)+2))
            a = xy(at(ring[j], ring[(j+1)%len(ring)], t))
            label = unit.name
        else:
            a = xy(tuple(math.fsum(p[k] for p in unit.foot)/len(unit.foot) for k in (0, 1)))
            label = unit.name
        groups[tuple(round(v, 3) for v in a)].append(label)
    return [(k, " / ".join(labels)) for k, labels in groups.items()]


def display_grade(value):
    # grade_pct is already expressed in percent. Keep unrounded source in CSV.
    if type(value) not in (int, float) or not 0 <= value <= 100:
        return "未给"
    if 0 < value < .001:
        return "<0.001%"
    if 99.999 < value < 100:
        return ">99.999%"
    return f"{value:.3f}".rstrip("0").rstrip(".")+"%"


def label_units(s):
    # Conservative estimate for the bundled CJK font, with room for percent signs.
    return sum(1.08 if ord(c) >= 128 or c in "MW@%#" else .78 for c in s)


class BlockLabels:
    """Stable across all sheets. Reserve leading # for input ordinals."""
    def __init__(self, blocks, writer=None):
        self.writer = writer
        self.data = {}
        for i, b in enumerate(blocks, 1):
            key = b["id"]
            short = key if label_units(key) <= 4.8 and not key.startswith("#") else f"#{i:03d}"
            self.data[key] = i, b, short, display_grade(b.get("grade_pct"))
        if writer:
            writer.writerow(["图号", "切面", "切面位置_m", "图内引用号", "原块号", "输入序号",
                             "输入矿岩属性", "原品位_pct", "品位显示值", "图面标注", "图框裁切",
                             "西界E_m", "东界E_m", "南界N_m", "北界N_m", "底Z_m", "顶Z_m"])

    def record(self, key, sheet, section, value, state, cropped):
        if not self.writer:
            return
        index, b, short, grade = self.data[key]
        bounds = [b[axis]+sign*b["d"+axis]/2 for axis in "xyz" for sign in (-1, 1)]
        row = [sheet, "北坐标" if section else "标高", value, short, key, index,
               b.get("material"), b.get("grade_pct"), grade, state, "是" if cropped else "否", *bounds]
        self.writer.writerow([col_safe(v) for v in row])


def place_in_cell(x, y, right, bottom, short, grade, obscures, text, occupied):
    """Keep both lines in the visible cell, away from the profile or design edges."""
    width, height = right-x, bottom-y
    priorities = ((0,0),(1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1))
    for style, base in (("stack",13), ("stack",12), ("row",12), ("stack",11),
                        ("row",11), ("id",12), ("id",11)):
        u = label_units(short)*base
        v = label_units(grade)*(base-1 if style == "stack" else base)
        w = max(u, v) if style == "stack" else u+v+8 if style == "row" else u
        h = 2*base+1 if style == "stack" else base+2
        dx, dy = (width-w)*.5-2.5, (height-h)*.5-2.5
        if min(dx,dy) < 0:
            continue
        for a, b in priorities:
            cx, cy = (x+right)*.5+a*dx, (y+bottom)*.5+b*dy
            extent = (cx-w/2, cy-h/2, cx+w/2, cy+h/2)
            if obscures(extent) or any(overlap(extent, other, 1) for other in occupied):
                continue
            occupied.append(extent)
            if style == "stack":
                text(cx, cy-2, short, base, "middle", "#203749", True)
                text(cx, cy+base-1, grade, base-1, "middle", "#233748")
            elif style == "row":
                text(cx-w/2, cy+.34*base, short, base, "start", "#203749", True)
                text(cx+w/2, cy+.34*base, grade, base, "end", "#233748")
            else:
                text(cx, cy+.34*base, short, base, "middle", "#203749", True)
            return "仅编号" if style == "id" else "编号及品位"
    return "仅明细表"


def block_view(m, section, plane):
    # On shared faces use the northern or upper block. Never project points
    # or colour cells by a grade threshold inferred from neighbouring blocks.
    rows = []
    y = m.axis[0][1]
    for src, (key, (_, (a, b, c, d), lo, hi), _) in zip(m.spec["blocks"], m.blocks()):
        material = src.get("material")
        kind = material if material in ("ore", "waste") else "other"
        if section and b <= y < d:
            rows.append((key, kind, (a, lo, c, hi)))
        if not section and lo <= plane < hi:
            rows.append((key, kind, (a, b, c, d)))
    return rows


def slice_rings(m, z):
    rings = []
    for unit in m.units:
        if unit.lo <= z < unit.hi:
            t = (z-unit.lo)/(unit.hi-unit.lo)
            rings.append((unit.name, [at(a, b, t) for a, b in zip(unit.foot, unit.crest)]))
    return rings


def crop_seg(a, b, box):
    """Screen-window segment clip in world units. No SVG clipping operators."""
    t0, t1 = 0., 1.
    for axis in (0, 1):
        d = b[axis]-a[axis]
        if d == 0:
            if not box[axis] <= a[axis] <= box[axis+2]:
                return None
            continue
        t, s = (box[axis]-a[axis])/d, (box[axis+2]-a[axis])/d
        t0, t1 = max(t0, min(t, s)), min(t1, max(t, s))
        if t0 > t1:
            return None
    return at(a[:2], b[:2], t0), at(a[:2], b[:2], t1)


def window_curves(curves, box):
    # Clipped outlines stay open. Do not add spurious boundary lines.
    for kind, path, closed in curves:
        if all(box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3] for p in path):
            yield kind, path, closed
        else:
            for a, b in (edges(path) if closed else pairs(path)):
                part = crop_seg(a, b, box)
                if part and length(*part) > EPS:
                    yield kind, part, False


def frame(m, curves, section, local, rows):
    # An equal physical scale on both axes. Reserve the lower section panel
    # for surveyed distances and elevations, rather than stretching Z.
    targets = ("pit", "stope", "toe", "crest", "slice")
    core = [p[:2] for k, r, _ in curves if not local or k in targets for p in r]
    if not core:
        core = [p[:2] for k, r, _ in curves if k in ("drift", "access") for p in r]
    if len(set(core)) < 2:
        core.extend(p for unit in m.units for p in unit.foot)
    a, b, c, d = bbox(core)
    span = max(c-a, d-b, MIN)
    if local:
        margin = .55*span
        vicinity = (a-margin, b-margin, c+margin, d+margin)
        for kind, path, _ in window_curves(curves, vicinity):
            if kind in ("access", "drift"):
                core.extend(p[:2] for p in path)
            if kind == "ground":
                for p, q in pairs(path):
                    pair = crop_seg(p, q, (a-.1*span, b-margin, c+.1*span, d+margin))
                    if pair:
                        core.extend(pair)
        for _, _, box in rows:
            if overlap(box, (a,b,c,d), .35*span):
                core.extend([(max(box[0], a-margin), max(box[1], b-margin)),
                             (min(box[2], c+margin), min(box[3], d+margin))])
    a, b, c, d = bbox(core)
    w, h = max(c-a, MIN), max(d-b, MIN)
    units_per_m = 1000*1440/420
    fit = min(750/w, (316 if section else 554)/h)
    target = units_per_m/fit
    multiple = 10**(math.floor(math.log10(target))-1)
    ratio = math.ceil(target/multiple-1.e-9)*multiple
    scale = units_per_m/ratio
    cx, cy = (a+c)*.5, (b+d)*.5
    screen_y, radius_y = (381, 178) if section else (505, 299)
    bounds = cx-416/scale, cy-radius_y/scale, cx+416/scale, cy+radius_y/scale

    def xy(p):
        return 561+(p[0]-cx)*scale, screen_y-(p[1]-cy)*scale

    return xy, scale, ratio, bounds


def grid_values(lo, hi, delta):
    # Choose legible 1, 2, 2.5, 5, 10 ticks at every zoom.
    order = 10**math.floor(math.log10(delta))
    step = next(t*order for t in (1, 2, 2.5, 5, 10, 20) if t*order >= delta)
    decimals = max(0, min(7, math.ceil(-math.log10(step)) + (1 if step == 2.5*order else 0)))
    for i in range(math.ceil(lo/step), math.floor(hi/step)+1):
        yield i*step, f"{i*step:.{decimals}f}"


def annotation_points(m, curves, section, plane, detail, xy):
    if detail and not section:
        for name, ring in slice_rings(m, plane):
            a, b = max(edges(ring), key=lambda pair: pair[0][1]+pair[1][1])
            yield xy(at(a, b, .5)), name
    elif section:
        for u in m.units:
            ends = x_cut(u.crest, m.axis[0][1])
            if ends:
                pos = (ends[1], u.hi) if m.open else (ends[1], (u.lo+u.hi)*.5)
                yield xy(pos), u.name if detail or not m.open else f"{u.name}   {u.hi:g} m"
        if m.open and not detail:
            profile = [p for k, r, _ in curves if k == "ground" for p in r]
            if profile:
                p = min(profile, key=lambda q: q[1])
                yield xy(p), f"地表  {p[1]:.2f} m"
    elif plane is not None and m.open:
        for key, ring, z in (("坡脚", plane.foot, plane.lo), ("坡顶", plane.crest, plane.hi)):
            a, b = (min if key == "坡脚" else max)(edges(ring), key=lambda v: v[0][1]+v[1][1])
            yield xy(at(a, b, .33)), f"{plane.name}  {key}  {z:g} m"
    else:
        yield from group_notes(m, section, plane, xy)
        if plane is not None:
            for drift in m.spec["underground"]["drifts"]:
                path = [m.xyz(p) for p in drift["path"]]
                if abs(path[0][2]-plane) <= EPS:
                    a, b = max(pairs(path), key=lambda pair: length(*pair))
                    yield xy(at(a, b, .5)), drift["id"] + f"  {plane:g} m"


def plot(m, section=False, plane=None, code="", detail=False, register=None):
    local = section or plane is not None
    if detail and not section:
        curves = [("slice", ring, True) for _, ring in slice_rings(m, plane)]
    else:
        curves = scene(m, section, plane)
    cells = block_view(m, section, plane) if detail else []
    xy, scale, ratio, window = frame(m, curves, section, local, cells)
    x0, y0, x1, y1 = window
    shown = list(window_curves(curves, window))
    cells = [row for row in cells if overlap(row[2], window, -EPS)]
    if detail:
        title = "块模型剖面  A–A′" if section else f"块模型水平切片   {plane:g} m"
        counts = Counter(k for _, k, _ in cells)
        entries = [("剖切北坐标 / m", f"{m.metrics['section_n']:.2f}") if section
                   else ("剖切标高 / m", f"{plane:.2f}"),
                   ("图内原块数", str(len(cells))), ("矿石块", str(counts["ore"])),
                   ("废石块", str(counts["waste"])), ("未分类块", str(counts["other"]))]
    else:
        title, entries = caption(m, section, plane)
        if plane is not None:
            title += f"   {plane.lo:g} 至 {plane.hi:g} m" if m.open else f"   {plane:g} m"
    code = code or ("A–A′" if section else "P01")
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 1440 1018">',
             '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="#142f46">',
             '<rect width="1440" height="1018" fill="white"/>',
             '<rect x="24" y="24" width="1392" height="970" fill="none" stroke="#23465c" stroke-width="2"/>',
             '<path d="M24 146H1416M1014 146V892M24 892H1416" fill="none" stroke="#47657a" stroke-width="1.5"/>',
             '<rect x="1015" y="147" width="400" height="744" fill="#f2f6f7"/>']
    add = parts.append
    def text(x, y, s, size=17, anchor="start", color="#142f46", bold=False):
        add(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{color}" font-weight="{700 if bold else 400}">{escape(str(s))}</text>')

    def line(a, b, color, width=1, dash=""):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        add(f'<path d="M{a[0]:.3f} {a[1]:.3f} L{b[0]:.3f} {b[1]:.3f}" fill="none" '
            f'stroke="{color}" stroke-width="{width}"{extra}/>')

    def box(x, y, w, h, color, stroke="none", radius=0):
        add(f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" '
            f'rx="{radius}" fill="{color}" stroke="{stroke}" stroke-width=".8"/>')

    def dot(x, y, color, r=3.4):
        add(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{color}" stroke="white"/>')

    def coords(r):
        return " ".join("%.4f,%.4f" % xy(p) for p in r)

    text(51, 79, title, 33, bold=True)
    text(52, 119, compact(m.name, 86), 19, color="#536c7e")
    text(1386, 76, code, 34, "end", "#117569", True)
    text(1386, 116, "几何方案复核图  ·  非施工图", 17, "end", "#536c7e")
    text(54, 178, "标高 Z / m" if section else "北坐标 N / m", 15, color="#536c7e")
    grid_top, grid_base = (203, 559) if section else (206, 804)
    xoff = -m.axis[0][0] if section else m.origin[0]
    yoff = 0 if section else m.origin[1]
    for v, s in grid_values(x0+xoff+18/scale, x1+xoff-18/scale, 130/scale):
        x = xy((v-xoff, y0))[0]
        line((x, grid_top), (x, grid_base), "#dce6e8")
        text(x, grid_base+24, s, 14, "middle", "#536c7e")
    for v, s in grid_values(y0+yoff+8/scale, y1+yoff-8/scale, 44/scale):
        y = xy((x0, v-yoff))[1]
        line((145, y), (977, y), "#dce6e8")
        text(132, y+5, s, 14, "end", "#536c7e")
    if section:
        text(974, 178, f"横轴为距 A 端平距 / m     A 端 E = {m.world(m.axis[0])[0]:.2f} m", 15, "end", "#536c7e")
    else:
        text(978, 871, "东坐标 E / m", 15, "end", "#536c7e")
    keys, occupied = set(), []
    segments = [(xy(a), xy(b)) for k, r, closed in shown if k != "level"
                for a, b in (edges(r) if closed else pairs(r))]

    def obscures(rect):
        a, b, c, d = rect
        return any(crop_seg(p, q, (a-2,b-2,c+2,d+2)) for p, q in segments)

    if detail:
        register = register or BlockLabels(m.spec["blocks"])
        states = Counter()
        for key, kind, (a, b, c, d) in cells:
            keys.add(kind)
            x, y = xy((max(a, x0), min(d, y1)))
            i, j = xy((min(c, x1), max(b, y0)))
            box(x, y, i-x, j-y, LOOK[kind][0], "#ffffff")
            _, _, short, grade = register.data[key]
            state = place_in_cell(x,y,i,j,short,grade,obscures,text,occupied)
            states[state] += 1
            value = m.metrics["section_n"] if section else plane
            cropped = a < x0 or b < y0 or c > x1 or d > y1
            register.record(key, code, section, value, state, cropped)
    elif section and m.cut_fill:
        for r in m.cut_fill:
            q = intersection(r, [(x0,y0), (x1,y0), (x1,y1), (x0,y1)])
            if q:
                keys.add("cut")
                add(f'<polygon points="{coords(q)}" fill="#d9e8dd"/>')
    if m.open and plane is not None and not detail:
        for (a,b), (c,d) in zip(edges(plane.crest), edges(plane.foot)):
            n = min(60, int(length(a,b)*scale/24))
            depth = side(a,b,c)
            nx, ny = (a[1]-b[1])/length(a,b), (b[0]-a[0])/length(a,b)
            for i in range(n):
                t = (i+.5)/n
                u = at(a,b,t)
                step = depth*(.63 if i%2 == 0 else .33)
                q = (u[0]+step*nx,u[1]+step*ny)
                # End a normal hatch before either corner seam.
                for p, v in ((b,d),(c,a)):
                    s, e = cross(p,v,u), cross(p,v,q)
                    if e < 0 < s:
                        q = at(u,q,.91*s/(s-e))
                if length(u,q)*scale >= 5:
                    line(xy(u), xy(q), "#ceaa85", 1.25)
    order = ["level", "bound", "axis", "stope", "toe", "crest", "cap", "pit", "ground",
             "contact", "road", "drift", "access", "slice"]
    for kind, r, closed in sorted(shown, key=lambda entry: order.index(entry[0])):
        keys.add(kind)
        color, dash, width, _ = LOOK[kind]
        if len(r) == 1 or all(length(r[0], p)*scale < 1.2 for p in r):
            dot(*xy(r[0]), color, 5)
            continue
        tag = "polygon" if closed else "polyline"
        fill = color if kind == "stope" and not detail else "none"
        attr = f' stroke-dasharray="{dash}"' if dash else ""
        add(f'<{tag} points="{coords(r)}" stroke="{color}" stroke-width="{width}" '
            f'stroke-linejoin="round" fill="{fill}" fill-opacity=".1"{attr}/>')
        if local and kind in ("pit", "toe", "crest", "stope", "slice", "drift") and len(r) <= 60:
            for p in r:
                dot(*xy(p), color)
    leaders = []
    for (x,y), label in annotation_points(m, shown, section, plane, detail, xy):
        if not (143 <= x <= 979 and grid_top-1 <= y <= grid_base+1):
            continue
        label = compact(label, 22)
        w = 14+sum(14 if unicodedata.east_asian_width(c) in "WFA" else 9 for c in label)
        shift = 16+w/2
        offsets = [(shift,-17), (-shift,-17), (0,-30), (0,30), (shift,20), (-shift,20)]
        if not local:
            offsets = [(shift+36,-27), (-shift-36,-27), (0,-58), (0,58), *offsets]
            offsets.extend((dx,dy) for dx in (-105,105,0) for dy in (-82,82))
        if detail and not section:
            offsets = [(0,-27), (0,27), *offsets]
        if section and detail:
            offsets.append((977-w/2-x, 0))
        if label.startswith("地表"):
            offsets = [(0,-52), (shift,-52), (-shift,-52)]
        for dx, dy in offsets:
            a, b = x+dx, y+dy
            rect = (a-w/2, b-11, a+w/2, b+11)
            if (rect[0] < 145 or rect[2] > 977 or rect[1] < grid_top or rect[3] > grid_base
                    or obscures(rect) or any(overlap(rect, other, 4) for other in occupied)
                    or any(crop_seg((x, y), (a,b), other) for other in occupied)
                    or any(crop_seg(p, q, rect) for p, q in leaders)):
                continue
            occupied.append(rect)
            leaders.append(((x,y),(a,b)))
            line((x,y), (a,b), "#314d62", 1.3)
            dot(x, y, "#314d62", 3.2)
            box(rect[0], rect[1], w, 22, "white", "#b5c7d0", 3)
            text(a, b+4.8, label, 13, "middle", bold=True)
            break
    if not section:
        if "axis" in keys:
            axis = next(r for k,r,_ in shown if k == "axis")
            for p, letter, edge in ((axis[0],"A","end"), (axis[-1],"A′","start")):
                x, y = xy(p)
                x += -5 if edge == "end" else 5
                yy = y-8 if y > grid_top+17 else y+18
                if x < 158:
                    x, edge = 152, "start"
                if x > 963:
                    x, edge = 969, "end"
                text(x, yy, letter, 14, edge, "#665398", True)
        add('<path d="M945 196L952 174L959 196L952 192Z" fill="#142f46"/>')
        text(952, 171, "N", 15, "middle", bold=True)
    else:
        rows = m.tables["section_spans.csv"][1:]
        legend = "实切控制点    单位 m" if len(rows) <= 6 else "实切控制点节选    单位 m"
        text(55, 618, legend, 16, bold=True)
        text(975, 618, "完整数值见 section_spans.csv", 14, "end", "#536c7e")
        coords_x = [110,235,364,535,709,890]
        box(53, 628, 923, 29, "#26465b")
        for x, head in zip(coords_x, ("组号","位置","标高","西端距 A","东端距 A","实切宽度")):
            text(x, 648, head, 14, "middle", "white", True)
        for i, row in enumerate(rows if len(rows) <= 6 else rows[:3]+rows[-3:]):
            y = 657+27*i
            if i % 2 == 0:
                box(53, y, 923, 27, "#edf4f4")
            values = [compact(row[0], 10), row[1], *(f"{row[k]:.2f}" for k in (3,6,7,8))]
            for x, value in zip(coords_x, values):
                text(x, y+19, value, 14, "middle")
        line((53,819),(976,819),"#b4c6cb")
    span = 142/scale
    step = 10**math.floor(math.log10(span))
    step *= max(k for k in (1, 2, 5) if k*step <= span)
    end = 150+step*scale
    for i in range(4):
        box(150+(end-150)*i/4, 855, (end-150)/4, 8, "#142f46" if i%2==0 else "white", "#142f46")
    text(142, 866, "0", 14, "end")
    text(end+11, 866, f"{step:g} m      横纵等比例    A3 原尺寸约 1 : {ratio:g}", 15, color="#536c7e")
    text(1042, 196, "本图图例", 21, bold=True)
    legend_gap = min(34, 220/max(1,len(keys)))
    for i, kind in enumerate(k for k in LOOK if k in keys):
        color, dash, width, note = LOOK[kind]
        y = 234+i*legend_gap
        if kind in ("ore", "waste", "other", "cut"):
            box(1046, y-15, 58, 17, color)
        else:
            line((1045,y-5), (1107,y-5), color, width, dash)
        text(1122, y, note, 16)
    title2 = "图内块体" if detail else "分层核算" if plane is not None else "全区核算"
    text(1042, 476, title2, 21, bold=True)
    for i, (key, value) in enumerate(entries):
        y = 522+i*47
        text(1042, y, key, 16, color="#536c7e")
        text(1383, y, compact(value, 20), 16, "end", bold=True)
        line((1042,y+14), (1384,y+14), "#d5e1e5")
    if detail:
        note = "剖面共界取北侧块" if section else "水平共界取上侧块"
        skipped, ids = states["仅明细表"], states["仅编号"]
        status = (f"避让省略 {skipped} 块全部标注、{ids} 块品位" if skipped or ids
                  else "图内逐块标注编号和品位" if cells else "图内无输入块")
        text(1042, 766, note+"，按输入矿岩属性分色", 15)
        text(1042, 795, status, 15, bold=True)
        text(1042, 824, "# 为输入序号，详见 detail/block_labels.csv", 15)
        text(1042, 858, "不外推矿体，不据图面块数计量", 16, color="#9e4b20", bold=True)
    else:
        text(1042, 788, f"剖切北坐标  {m.metrics['section_n']:.3f} m", 16)
        note = ("地表与顶界双重截断，未嵌路" if m.ground else "理想境界，缺少地形，未嵌路") if m.open else "采场与井巷未相互扣量"
        text(1042, 833, note, 16, color="#9e4b20", bold=True)
    text(52, 933, "平面基准    "+compact(m.crs, 74), 17)
    text(1385, 933, "高程基准    "+compact(m.datum, 42), 17, "end")
    if local:
        subject = "权界及道路" if m.open else "权界及井巷"
        hint = f"局部图省略远处{subject}，全区范围见总平面。"
        if section:
            hint += f"  剖切 N = {m.metrics['section_n']:.3f} m。"
        elif not detail:
            hint += "  A、A′ 标注剖切方向。"
            if m.open:
                hint += "  长短线表示坡面。"
        if detail and m.open:
            hint += "  设计轮廓为理想境界。"
    else:
        hint = "按东、北坐标投影，精确坐标见 coordinates.csv。"
    text(52, 971, hint+"  标签择位显示，工程量及核验提示见 geometry.json。", 16, color="#536c7e")
    add("</g></svg>")
    return "\n".join(parts)+"\n"

