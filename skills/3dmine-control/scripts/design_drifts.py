"""Sweep documented sections along 3dmine-design/2 underground alignments.

Independent geometry study. Standard library and the adjacent design_geometry,
view_dxf modules only. No changes to the input design or its quantity tables.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
import hashlib
from html import escape
from itertools import product
import json
import math
from pathlib import Path
import tempfile

import design_geometry as g
from design_geometry import EPS, MIN, need, edges, pairs
import view_dxf


def read_input(path):
    def unique(pairs):
        row = {}
        for k, v in pairs:
            need(k not in row, f"JSON 重复键 {k}")
            row[k] = v
        return row

    def finite(s):
        value = float(s)
        need(math.isfinite(value), "JSON 有非有限数")
        return value

    path = Path(path)
    need(path.stat().st_size <= 64 * 1024**2, "单个输入超过 64 MiB")
    data = path.read_bytes()
    return (json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique,
                       parse_constant=finite, parse_float=finite),
            hashlib.sha256(data).hexdigest())


def add(a, b):
    return tuple(x+y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def mul(v, scale):
    return tuple(t*scale for t in v)


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def norm(v):
    return math.hypot(*v)


def unit(v):
    n = norm(v)
    need(n > 1.e-12, "方向向量为零或无法确定断面朝向")
    return mul(v, 1/n)


def close(a, b, label):
    need(math.isclose(a, b, rel_tol=1.e-8, abs_tol=1.e-10), f"{label} 不吻合 {a} / {b}")


def make_profile(row):
    g.keys(row, "断面", "id shape source",
           "width height points spring_height rise side_radius segments_per_arc")
    name = g.label(row["id"], "断面编号")
    kind = row["shape"]
    provenance = g.label(row["source"], f"{name} 断面来源")
    fields = {"rectangle": "width height", "polygon": "points",
              "three_center": "width spring_height rise side_radius segments_per_arc"}
    need(isinstance(kind, str) and kind in fields, f"{name} 断面类型无效")
    g.keys(row, name, "id shape source "+fields[kind])
    arc_extra = sagitta = 0.
    arcs = []
    if kind == "polygon":
        pts = [g.point(p, 2, name) for p in g.array(row["points"], name, 3)]
    else:
        a = g.number(row["width"], name+".width", True)/2
        pts = [(-a, 0.), (a, 0.)]
        if kind == "rectangle":
            h = g.number(row["height"], name+".height", True)
            pts.extend([(a, h), (-a, h)])
        else:
            s, h, r = [g.number(row[k], name+"."+k, True)
                       for k in ("spring_height", "rise", "side_radius")]
            n = row["segments_per_arc"]
            need(type(n) is int and 1 <= n <= 40, f"{name} 每弧分段数须为 1～40 的整数")
            need(r+MIN <= h and h+MIN <= a, f"{name} 须满足侧弧半径 < 矢高 < 半跨")
            # Internally tangent side and crown circles. |C1-C2| = R-r.
            R = r+((a-r)**2+(h-r)**2)/(2*(h-r))
            angle = math.atan2(R-h, a-r)
            pts.append((a, s))
            for cx, cy, radius, start, end in (
                    (a-r, s, r, 0., angle),
                    (0., s+h-R, R, angle, math.pi-angle),
                    (r-a, s, r, math.pi-angle, math.pi)):
                delta = (end-start)/n
                arcs.append(dict(u_m=cx, v_m=cy, radius_m=radius, start_rad=start, end_rad=end))
                arc_extra += n*radius**2*(delta-math.sin(delta))/2
                sagitta = max(sagitta, 2*radius*math.sin(delta/4)**2)
                for j in range(1, n+1):
                    t = start+j*delta
                    pts.append((cx+radius*math.cos(t), cy+radius*math.sin(t)))
            pts[-1] = (-a, s)
    need(len(pts) <= 128, f"{name} 断面过密，最多 128 点")
    pts = g.valid_ring(pts, name, True)
    x0, y0, x1, y1 = g.bbox(pts)
    area = g.area(pts)
    rise_to_crown = s+h if kind == "three_center" else y1-y0
    return dict(id=name, source=provenance, shape=kind, points=pts, width_m=x1-x0,
                height_m=rise_to_crown, mesh_height_m=y1-y0,
                mesh_area_m2=area, true_area_m2=area+arc_extra,
                max_sagitta_m=sagitta, arcs=arcs)


def stations(path, xy, up, name):
    """Cut each extrusion by the common bisector plane. No duplicate joint caps."""
    axes = [unit(sub(b, a)) for a, b in pairs(path)]
    u = cross(unit(up), axes[0])
    need(norm(u) > 1.e-6, f"{name} up 在首段法平面上没有稳定投影")
    u = unit(u)
    rings, frames, rows = [], [], []
    chain = 0.
    last = len(axes)
    for i, p in enumerate(path):
        t, w = axes[max(i-1, 0)], axes[min(i, last-1)]
        if i:
            chain += math.dist(path[i-1], p)
        normal = add(t, w)
        need(norm(normal) > 1.e-5, f"{name} 点 {i+1} 近乎原路折返")
        n = unit(normal)
        cosine = dot(n, t)
        v = unit(cross(t, u))

        def cut(x, y):
            offset = add(mul(u, x), mul(v, y))
            return add(p, sub(offset, mul(t, dot(offset, n)/cosine)))

        ring = [cut(x, y) for x, y in xy]
        rings.append(ring)
        # Rotation-minimising transport to the outgoing plane via projection.
        u2 = unit(sub(u, mul(n, dot(u, w)/cosine)))
        v2 = unit(cross(w, u2))
        gap = 0.
        for (x, y), q in zip(xy, ring):
            d = sub(q, p)
            gap = max(gap, abs(dot(d, n)), math.hypot(dot(d, u)-x, dot(d, v)-y),
                      math.hypot(dot(d, u2)-x, dot(d, v2)-y))
        need(gap <= EPS, f"{name} 点 {i+1} 接头平面或法截面投影失配")
        projected = math.fsum(dot(n, cross(sub(b, p), sub(c, p))) for b, c in edges(ring))/2
        close(projected*cosine, g.area(xy), name+" 接头断面面积")
        rows.append(dict(route=name, station=i+1, chain_m=chain,
                         turn_deg=math.degrees(math.atan2(norm(cross(t, w)), dot(t, w))),
                         miter_area_m2=projected, normal_area_m2=projected*cosine,
                         max_error_m=gap, normal=n))
        u = u2
        if i < last:
            frames.append((w, u2, v2))
    return rings, frames, rows


def integrate(xy, lengths):
    """Generator length is affine over the normal section of a mitred cell."""
    return math.fsum(g.cross(xy[0], xy[i], xy[i+1]) *
                     (lengths[0]+lengths[i]+lengths[i+1])/6 for i in range(1, len(xy)-1))


@dataclass
class Cell:
    route: str
    index: int
    vertices: list
    faces: list
    planes: list
    bounds: list
    volume: float
    a: tuple | None = None
    b: tuple | None = None
    chain: float = 0.
    length: float = 0.


def prism(name, index, start, end, volume, a=None, b=None, chain=0.):
    faces = [start[::-1], end]
    faces.extend([p, q, v, u] for (p, q), (u, v) in zip(edges(start), edges(end)))
    vertices = start+end
    planes = []
    for face in faces:
        ref = face[0]
        n = unit(cross(sub(face[1], ref), sub(face[-1], ref)))
        need(all(abs(dot(n, sub(q, ref))) <= EPS for q in face) and
             all(dot(n, sub(q, ref)) <= EPS for q in vertices),
             f"{name} 第 {index} 段切面折叠、非凸或数值精度不足")
        planes.append((n, ref))
    bounds = [(min(col), max(col)) for col in zip(*vertices)]
    return Cell(name, index, vertices, faces, planes, bounds, volume,
                a, b, chain, math.dist(a, b) if a is not None else 0.)


def possible(a, b):
    return all(x <= v+EPS and u <= y+EPS for (x, y), (u, v) in zip(a.bounds, b.bounds))


def clip_face(face, planes):
    """Clip including point and edge contacts. Do not expand either cell."""
    for n, ref in planes:
        out = []
        p = face[-1]
        d = dot(n, sub(p, ref))
        d = 0. if abs(d) <= EPS else d
        for q in face:
            e = dot(n, sub(q, ref))
            e = 0. if abs(e) <= EPS else e
            if d*e < 0:
                out.append(g.at(p, q, d/(d-e)))
            if e <= 0:
                out.append(q)
            p, d = q, e
        if not out:
            return []
        face = out
    return face


def pair_contact(a, b):
    """Return contact class and *pairwise* intersection of two convex cells.

    All faces of the intersection are subsets of input faces. Keep the first
    copy of coincident outward planes. A surface-only contact has zero volume.
    """
    pieces = []
    for src, other in ((a, b), (b, a)):
        for face, (n, ref) in zip(src.faces, src.planes):
            if src is b and any(dot(n, m) > 1.-1.e-10 and
                                all(abs(dot(m, sub(p, q))) <= EPS for p in face)
                                for m, q in a.planes):
                continue
            cut = clip_face(face, other.planes)
            if cut:
                pieces.append(cut)
    if not pieces:
        return "separate", 0.
    points = [p for piece in pieces for p in piece]
    c = tuple(math.fsum(col)/len(points) for col in zip(*points))
    volumes, areas = [], []
    for face in pieces:
        p = face[0]
        for q, r in pairs(face[1:]):
            n = cross(sub(q, p), sub(r, p))
            volumes.append(dot(sub(p, c), n)/6)
            areas.append(norm(n)/2)
    v = math.fsum(volumes)
    tol = EPS*math.fsum(areas)
    if abs(v) <= tol:
        return "touch_or_thin", None
    limit = min(a.volume, b.volume)
    need(v > 0 and v <= limit+max(tol, 1.e-8*limit),
         f"{a.route} 与 {b.route} 交体积不稳定，请复核坐标或细分")
    return "overlap", v


def axis_stope(segment, stope):
    """Clip axis to the closed stope prism. A point touch is a valid result."""
    lo, hi = 0., 1.
    for n, ref in stope.planes:
        d, e = [dot(n, sub(p, ref)) for p in (segment.a, segment.b)]
        if min(d, e) > EPS:
            return None
        if max(d, e) > EPS:
            t = min(1., max(0., d/(d-e)))
            if d > EPS:
                lo = max(lo, t)
            else:
                hi = min(hi, t)
    if (lo-hi)*segment.length > EPS:
        return None
    return lo, max(lo, hi)


def axis_intersection(a, b):
    """Closest endpoints and interior crossing. Keep both ends of shared runs."""
    d = unit(sub(a.b, a.a))
    e = unit(sub(b.b, b.a))
    hits = []

    def consider(x, y):
        if -EPS <= x <= a.length+EPS and -EPS <= y <= b.length+EPS:
            x = min(a.length, max(0., x))
            y = min(b.length, max(0., y))
            p, q = add(a.a, mul(d, x)), add(b.a, mul(e, y))
            if math.dist(p, q) <= EPS and all(abs(x-k[0]) > EPS for k in hits):
                hits.append((x, y, p))

    for x, p in ((0., a.a), (a.length, a.b)):
        consider(x, dot(sub(p, b.a), e))
    for y, q in ((0., b.a), (b.length, b.b)):
        consider(dot(sub(q, a.a), d), y)
    n = cross(d, e)
    if norm(n) > 1.e-12:
        delta = sub(b.a, a.a)
        consider(dot(cross(delta, e), n)/dot(n, n), dot(cross(delta, d), n)/dot(n, n))
    hits.sort()
    return hits[:1]+hits[-1:] if len(hits) > 1 else hits


class Network:
    """Split each centreline on spatial contacts and traverse from ACCESS."""
    def __init__(self):
        self.bins = defaultdict(list)
        self.coords = {}
        self.cuts = defaultdict(list)
        self.nodes = []
        self.links = []
        self.adj = defaultdict(list)
        self.members = defaultdict(set)

    def node(self, p):
        key = tuple(math.floor(v/EPS) for v in p)
        for off in product((-1, 0, 1), repeat=3):
            for i in self.bins.get(add(key, off), ()):
                if math.dist(self.coords[i], p) <= EPS:
                    return i
        i = len(self.coords)+1
        self.coords[i] = p
        self.bins[key].append(i)
        return i

    def cut(self, cell, offset, node):
        self.cuts[cell.route, cell.index].append((offset, node))

    def finish(self, model, cells):
        for cell in cells:
            self.cut(cell, 0., self.node(cell.a))
            self.cut(cell, cell.length, self.node(cell.b))
            cuts = sorted(self.cuts[cell.route, cell.index])
            for (s, i), (t, j) in pairs(cuts):
                if i == j:
                    need(t-s <= 2*EPS, "结点合并后里程冲突")
                    continue
                need(t-s > EPS, "交点过密，无法分配稳定结点")
                self.links.append(dict(route=cell.route, segment=cell.index,
                                       start_node=i, end_node=j, from_m=cell.chain+s,
                                       to_m=cell.chain+t, length_m=t-s))
                self.adj[i].append(j)
                self.adj[j].append(i)
                self.members[i].add(cell.route)
                self.members[j].add(cell.route)
        pending = [self.node(cells[0].a)]
        seen = set(pending)
        while pending:
            for j in self.adj[pending.pop()]:
                if j not in seen:
                    pending.append(j)
                    seen.add(j)
        for i, point in self.coords.items():
            self.nodes.append(dict(id=i, xyz=model.world(point), degree=len(self.adj[i]),
                                   routes=sorted(self.members[i]), reachable=i in seen))
            model.points.append(("UG_NODES", point))
        return {route for i in seen for route in self.members[i]}


def inside(model, cell):
    if min(cell.bounds[2]) < model.low-EPS or max(cell.bounds[2]) > model.high+EPS:
        return False
    border = set()
    for face in cell.faces:
        for p, q in edges(face):
            pair = tuple(sorted((p[:2], q[:2])))
            if pair not in border:
                if not g.contains_seg(model.bound, *pair):
                    return False
                border.add(pair)
    return True


class Study:
    def __init__(self, spec, conditions, design_sha256, conditions_sha256):
        need(isinstance(spec, dict) and spec.get("schema") == "3dmine-design/2"
             and spec.get("mode") == "underground", "需要地下 design.json 核实副本")
        g.keys(conditions, "条件", "schema design_sha256 profiles routes")
        need(conditions["schema"] == "3dmine-drift-conditions/2", "井巷条件版本不符")
        need(conditions["design_sha256"] == design_sha256,
             "断面条件绑定的 design_sha256 与核实副本不一致")
        self.digests = dict(design_sha256=design_sha256, conditions_sha256=conditions_sha256)
        self.conditions = conditions
        self.model = model = g.Model(spec)
        ug = spec["underground"]
        g.keys(ug, "underground", "levels access drifts stopes width height")
        drifts = g.array(ug["drifts"], "drifts")
        stopes = g.array(ug["stopes"], "stopes")
        need(len(drifts)+len(stopes) <= 300, "井巷和采场数超出单图容量，请分区")
        need(len(g.array(ug["access"], "access", 2))+
             sum(len(g.array(d["path"], "path", 2)) for d in drifts) <= 3000,
             "中心线总点数超过 3000，请分区")
        need(all(len(g.array(s["ring"], "ring", 3)) <= 128 for s in stopes),
             "单个采场最多 128 点，请细分")
        model.underground()
        self.names = ["ACCESS"]+[d["id"] for d in drifts]
        need("ACCESS" not in self.names[1:], "巷道编号 ACCESS 为主开拓保留")
        model.lines = [line for line in model.lines if not line[0].startswith("BOUND_")]
        model.meshes.clear()
        self.profiles = {}
        for entry in g.array(conditions["profiles"], "profiles"):
            profile = make_profile(entry)
            need(profile["id"] not in self.profiles, "断面编号重复")
            self.profiles[profile["id"]] = profile
        self.routes = {}
        for entry in g.array(conditions["routes"], "routes"):
            g.keys(entry, "井巷条件", "id profile up anchor source")
            key = g.label(entry["id"], "路线编号")
            need(key in self.names and key not in self.routes, f"{key} 路线无对应或重复")
            g.label(entry["source"], key+" 定位依据")
            need(g.label(entry["profile"], key+" 断面编号") in self.profiles, f"{key} 断面无对应")
            self.routes[key] = entry
        need(set(self.routes) == set(self.names), "主开拓及每条巷道都须有独立定位依据和断面对应")
        need({r["profile"] for r in self.routes.values()} == set(self.profiles), "存在未用断面")
        self.stopes = []
        for index, unit in enumerate(model.units, 1):
            bottom, top = g.on_z(unit.foot, unit.lo), g.on_z(unit.foot, unit.hi)
            for p, q in zip(bottom, top):
                model.line(f"ST_{index:03}_SIDE", [p, q])
            self.stopes.append(prism(unit.name, index, bottom, top,
                                     (unit.hi-unit.lo)*g.area(unit.foot)))

        self.warnings = []
        self.network = Network()
        self.cells, self.segments, self.joints = [], [], []
        self.summaries, self.contacts, self.stope_rows = [], [], []
        self.est_faces = 0
        for i, (key, (_, path)) in enumerate(zip(self.names, model.paths), 1):
            self.sweep(i, key, path)
        self.analyse()

    def sweep(self, i, name, path):
        route = self.routes[name]
        profile = self.profiles[route["profile"]]
        up = g.point(route["up"], 3, name+".up")
        anchor = g.point(route["anchor"], 2, name+".anchor")
        need(g.within(anchor, profile["points"]), f"{name} 线路锚点须位于给定断面内或边上")
        xy = [sub(q, anchor) for q in profile["points"]]
        faces = 2*len(path)*len(xy)-4
        self.est_faces += faces
        need(faces <= g.LIMIT and self.est_faces <= 90000, f"{name} 超出单网或单图容量")
        rings, frames, joints = stations(path, xy, up, name)
        model = self.model
        layer = f"UG_SOL_{i:03}"
        station_layer = f"UG_CUT_{i:03}"
        for ring, point, row in zip(rings, path, joints):
            model.line(station_layer, ring, True)
            row["xyz"] = model.world(point)
            self.joints.append(row)

        volumes = []
        plan = 0.
        area = profile["mesh_area_m2"]
        all_inside = True
        for j, ((a, b), (lower, upper), (axis, u, v)) in enumerate(
                zip(pairs(path), pairs(rings), frames), 1):
            run, length, rise = g.length(a, b), math.dist(a, b), b[2]-a[2]
            plan += run
            generators = [dot(axis, sub(q, p)) for p, q in zip(lower, upper)]
            need(min(generators) >= MIN, f"{name} 第 {j} 段接头切面相撞或折返，请核实折点与断面")
            val = integrate(xy, generators)
            volumes.append(val)
            cell = prism(name, j, lower, upper, val, a, b, joints[j-1]["chain_m"])
            self.cells.append(cell)
            contained = inside(model, cell)
            all_inside &= contained
            self.segments.append(dict(route=name, segment=j, start=model.world(a), end=model.world(b),
                                      from_m=cell.chain, to_m=cell.chain+length, length_m=length,
                                      plan_m=run, dz_m=rise, slope_pct=100*rise/run if run > EPS else None,
                                      vertical=run <= EPS, min_generator_m=min(generators),
                                      u_axis=u, v_axis=v, normal_area_m2=area, prism_m3=area*length,
                                      miter_delta_m3=val-area*length, gross_m3=val,
                                      within_boundary=contained))

        expected = math.fsum(volumes)
        triangles, check = g.shell(rings, expected)
        need(len({v for ring in rings for v in ring}) == len(rings)*len(xy),
             f"{name} 重复网点，须核对路径自接触")
        model.meshes.append((layer, triangles))
        if not all_inside:
            self.warnings.append(f"{name} 有井巷实体超出给定平面或标高范围，见 segments.csv")
        if abs(model.metrics["width_m"]-profile["width_m"]) > EPS or \
                abs(model.metrics["height_m"]-profile["height_m"]) > EPS:
            self.warnings.append(f"{name} 详设断面外包尺寸与原矩形参考值不同，须核实断面依据")
        length = joints[-1]["chain_m"]
        self.summaries.append(dict(route=name, profile=profile["id"], solid_layer=layer,
                                   axis_layer="ACCESS" if i == 1 else f"DRIFT_{i-1:03}",
                                   section_layer=station_layer, length_m=length, plan_m=plan,
                                   area_m2=area, prism_m3=area*length, miter_delta_m3=expected-area*length,
                                   gross_m3=expected, shell_m3=check, faces=len(triangles),
                                   vertices=len(path)*len(xy), within_boundary=all_inside))

    def analyse(self):
        # Spatial sweep by the longest bounding dimension; cull disjoint boxes
        # before testing centreline and clipped convex-cell contact.
        all_cells = self.cells+self.stopes
        dim = max(range(3), key=lambda i: max(c.bounds[i][1] for c in all_cells) -
                  min(c.bounds[i][0] for c in all_cells))
        pending = []
        for current in sorted(all_cells, key=lambda obj: obj.bounds[dim][0]):
            pending = [c for c in pending if c.bounds[dim][1]+EPS >= current.bounds[dim][0]]
            for other in pending:
                if (current.a is None and other.a is None) or not possible(current, other):
                    continue
                if current.a is None:
                    self.check_stope(other, current)
                elif other.a is None:
                    self.check_stope(current, other)
                else:
                    self.check_routes(other, current)
            pending.append(current)

        reached = self.network.finish(self.model, self.cells)
        for summary in self.summaries:
            name = summary["route"]
            summary["reachable"] = name in reached
            if name not in reached:
                self.warnings.append(f"{name} 轴线未接入主开拓")
        for stope in self.stopes:
            records = [x for x in self.contacts if x["kind"] == "stope" and x["other"] == stope.route]
            axes = sorted({x["route"] for x in records if x["axis"] != "none" and
                           x["route"] in reached and x["route"] != "ACCESS"})
            shells = sorted({x["route"] for x in records if x["solid"] != "separate"})
            self.stope_rows.append(dict(stope=stope.route, connected_drift_axes=axes,
                                        shell_contacts=shells, stope_m3=stope.volume))
            if not axes:
                self.warnings.append(f"采场 {stope.route} 未触及已接入的中段巷道轴线")
        for kind, label in (("route", "异路井巷"), ("stope", "井巷与采场")):
            n = sum(x["kind"] == kind and x["solid"] == "overlap" for x in self.contacts)
            if n:
                self.warnings.append(f"{label} 存在 {n} 对分段正体积相交，毛量重复，未扣减")
        if any(x["axis"] == "shared_run" for x in self.contacts):
            self.warnings.append("存在共线重复里程，见 contacts.csv")
        if any(x["solid"] == "touch_or_thin" for x in self.contacts):
            self.warnings.append("存在边界接触或极薄交叠，交量未定，须复核")

    def check_routes(self, a, b):
        if a.route == b.route and abs(a.index-b.index) <= 1:
            return
        relation, quantity = pair_contact(a, b)
        hits = axis_intersection(a, b)
        if not hits and relation == "separate":
            return
        need(a.route != b.route, f"{a.route} 非相邻段 {a.index} 和 {b.index} 自交或自接触")
        ids = []
        for x, y, p in hits:
            node = self.network.node(p)
            self.network.cut(a, x, node)
            self.network.cut(b, y, node)
            ids.append(node)
        self.contacts.append(dict(kind="route", route=a.route, segment=a.index, other=b.route,
                                  other_segment=b.index, solid=relation, pair_volume_m3=quantity,
                                  axis=("none", "point", "shared_run")[len(hits)],
                                  from_m=a.chain+hits[0][0] if hits else None,
                                  to_m=a.chain+hits[-1][0] if hits else None, nodes=ids))

    def check_stope(self, seg, stope):
        relation, quantity = pair_contact(seg, stope)
        hit = axis_stope(seg, stope)
        if not hit and relation == "separate":
            return
        axis = "none"
        if hit:
            axis = "span" if (hit[1]-hit[0])*seg.length > EPS else "point"
        self.contacts.append(dict(kind="stope", route=seg.route, segment=seg.index,
                                  other=stope.route, other_segment=None, solid=relation,
                                  pair_volume_m3=quantity, axis=axis,
                                  from_m=seg.chain+hit[0]*seg.length if hit else None,
                                  to_m=seg.chain+hit[1]*seg.length if hit else None, nodes=[]))

    def save(self, out):
        model = self.model
        data = model.dxf()
        (out/"drifts.dxf").write_bytes(data)
        counts = view_dxf.build(out/"drifts.dxf", out/"viewer.html")
        need(not counts["skipped"] and counts["faces"] == self.est_faces and
             counts["lines"] == len(model.lines) and counts["points"] == len(model.points),
             "DXF 回读有跳过图元或数量不符")
        length = math.fsum(r["length_m"] for r in self.summaries)
        close(length, model.metrics["access_length_m"]+model.metrics["drift_length_m"], "轴线总长")
        close(length, math.fsum(link["length_m"] for link in self.network.links), "网络分段总长")
        metrics = dict(length_m=length, access_length_m=self.summaries[0]["length_m"],
                       drift_length_m=model.metrics["drift_length_m"],
                       original_rectangle_m3=model.metrics["reference_excavation_m3"],
                       prism_m3=math.fsum(r["prism_m3"] for r in self.summaries),
                       gross_m3=math.fsum(r["gross_m3"] for r in self.summaries),
                       shell_m3=math.fsum(r["shell_m3"] for r in self.summaries),
                       reachable_drifts=sum(r["reachable"] for r in self.summaries[1:]),
                       connected_stopes=sum(bool(r["connected_drift_axes"]) for r in self.stope_rows),
                       overlap_pairs=sum(x["solid"] == "overlap" for x in self.contacts),
                       dxf=counts)
        rows = dict(routes=self.summaries, segments=self.segments, joints=self.joints,
                    nodes=self.network.nodes, network=self.network.links,
                    contacts=self.contacts, stopes=self.stope_rows)
        for key in ("coordinates.csv", "faces.csv"):
            write_csv(out/key, model.tables[key])
        for key, records in rows.items():
            fields = (list(records[0]) if records else
                      "kind route segment other other_segment solid pair_volume_m3 axis from_m to_m nodes".split())
            write_csv(out/(key+".csv"), [fields]+[[row[k] for k in fields] for row in records])
        result = dict(schema="3dmine-drifts/2", name=model.name, crs=model.crs,
                      z_datum=model.datum, units="m", **self.digests, conditions=self.conditions,
                      profiles=list(self.profiles.values()), **rows, metrics=metrics,
                      warnings=self.warnings, notes=NOTES, files=sorted(
                          [p.name for p in out.iterdir()]+["drifts.json", "review.html"]))
        (out/"drifts.json").write_text(json.dumps(result, ensure_ascii=False, allow_nan=False,
                                                  indent=2)+"\n", "utf-8")
        (out/"review.html").write_text(review(result), "utf-8")
        return result


NOTES = [
    "每条轴线独立成网，折点共用切面。毛体积含交汇和采场重复量，禁止直接累减两两交体积。",
    "断面以弦折线入网。毛量按实际接头积分，轴长乘网格法截面积仅作对照。",
    "竖段纵坡留空。结点连通只看三维轴线，采场边界点接触也会记录，不能证明通行或实际贯通。",
    "仅核给定几何，未核围岩、支护、净空、转弯、通风或排水，不构成安全或施工结论。"
]


def write_csv(path, rows):
    def clean(value):
        if isinstance(value, (tuple, list)):
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        return g.col_safe(value)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream).writerows([clean(v) for v in row] for row in rows)


def fmt(value):
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float):
        return f"{value:,.4f}" if abs(value) >= .0001 or value == 0 else f"{value:.5g}"
    if isinstance(value, list):
        return "、".join(map(fmt, value)) or "—"
    return "—" if value is None else escape(str(value))


def table(rows, captions, fields):
    headers = "".join(f"<th>{h}</th>" for h in captions.split())
    body = "".join("<tr>"+"".join(f"<td>{fmt(row[key])}</td>" for key in fields.split())+
                   "</tr>" for row in rows[:300])
    note = f"仅显示前 300 条，共 {len(rows)} 条，详见 CSV。" if len(rows) > 300 else ""
    return (f'<div class="wide"><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody>'
            f'</table></div>{note}' if rows else "<p>无记录</p>")


def profile_svg(p, routes):
    pts = p["points"]
    x0, y0, x1, y1 = g.bbox(pts)
    scale = min(252/(x1-x0), 156/(y1-y0))

    def uv(x, y):
        return (150+(x-(x0+x1)/2)*scale, 95-(y-(y0+y1)/2)*scale)

    points = " ".join(f"{u:.5f},{v:.5f}" for u, v in (uv(*xy) for xy in pts))
    anchors = {tuple(row["anchor"]) for row in routes if row["profile"] == p["id"]}
    marks = "".join(f'<circle cx="{u}" cy="{v}" r="4" fill="#ba4527"/>'
                    for u, v in map(lambda a: uv(*a), sorted(anchors)))
    return (f'<article><strong>{fmt(p["id"])} · {fmt(p["shape"])}</strong>'
            f'<svg viewBox="0 0 300 190"><polygon points="{points}" fill="#deefea" '
            f'stroke="#09655e" stroke-width="2"/>{marks}</svg>'
            f'外包 {fmt(p["width_m"])} × {fmt(p["height_m"])} m<br>'
            f'入网高度 {fmt(p["mesh_height_m"])} m<br>'
            f'解析 / 入网 {fmt(p["true_area_m2"])} / {fmt(p["mesh_area_m2"])} m²<br>'
            f'最大弦高差 {fmt(p["max_sagitta_m"])} m<br>{fmt(p["source"])}</article>')


def review(data):
    m = data["metrics"]
    routes = data["conditions"]["routes"]
    html = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>井巷实体复核</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:24px;max-width:1300px;background:#f6f6f1;
color:#183945;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
h1,h2{line-height:1.2}h2{margin-top:35px;font-size:20px}a{color:#04685f}
header{padding:16px 24px;background:#113c49;color:white;border-left:8px solid #ddaf65}
header a{color:#90e8d3}section{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr))}
article,.wide{background:#fff;border:1px solid #dbe3e2}article{padding:15px}
b{font:600 25px/1.4 monospace;color:#08635d;display:block}svg{display:block;width:100%;max-height:190px}
.wide{overflow:auto;max-height:480px}table{width:100%;border-spacing:0;font-variant-numeric:tabular-nums}
td,th{padding:7px 12px;text-align:left;white-space:nowrap;border-bottom:1px solid #e4ebeb}
th{position:sticky;top:0;background:#d9eae6}li{margin:4px 0}.warn{color:#8a391e}
@media print{.wide{max-height:none;overflow:visible}body{padding:0}td,th{font-size:8pt;padding:2px}}
</style><body>''',
            f'<header><h1>{fmt(data["name"])} · 井巷实体复核</h1>',
            f'{fmt(data["crs"])}　/　{fmt(data["z_datum"])}　/　米制<br>',
            '<a href="viewer.html">查看三维网</a>　<a href="drifts.dxf">DXF</a>　',
            '<a href="drifts.json">完整计算记录</a></header><p></p><section>']
    for key, label in (("length_m", "三维总长 / m"), ("gross_m3", "接头积分毛量 / m³"),
                       ("shell_m3", "有向网体积 / m³"), ("overlap_pairs", "交叠段对数（含采场）")):
        html.append(f'<article>{label}<b>{fmt(m[key])}</b></article>')
    html.append('</section><ul>'+"".join(f'<li>{fmt(t)}</li>' for t in NOTES)+'</ul>')
    html.append('<ul class="warn">'+"".join(f'<li>{fmt(t)}</li>' for t in data["warnings"])+'</ul>')
    html.append('<h2>法截面</h2><p>横轴为 U，纵轴为 V。红点标记该断面各路线的轴线锚点。</p><section>')
    html.extend(profile_svg(p, routes) for p in data["profiles"])
    html.append('</section>')
    for title, rows, captions, fields in (
        ("井巷几何量", data["routes"], "轴线 断面 实体层 实长/m 法面积/m² 棱柱量/m³ 接头差/m³ 毛量/m³ 接入 界内",
         "route profile solid_layer length_m area_m2 prism_m3 miter_delta_m3 gross_m3 reachable within_boundary"),
        ("定位依据", routes, "轴线 断面 锚点(U,V) 首段上方向参考(E,N,Z) 依据", "id profile anchor up source"),
        ("分段核对", data["segments"], "轴线 段 起里程/m 终里程/m 平距/m 高差/m 纵坡/% 竖段 最短母线/m 毛量/m³",
         "route segment from_m to_m plan_m dz_m slope_pct vertical min_generator_m gross_m3"),
        ("接头检查", data["joints"], "轴线 点号 里程/m 转角/° 切面/m² 法面积/m² 复投影误差/m",
         "route station chain_m turn_deg miter_area_m2 normal_area_m2 max_error_m"),
        ("交汇结点", [n for n in data["nodes"] if len(n["routes"]) > 1],
         "编号 坐标(E,N,Z) 度 轴线 接入", "id xyz degree routes reachable"),
        ("采场接触", data["stopes"], "采场 触及的已接入中段轴线 接触或交叠实体 采场体积/m³",
         "stope connected_drift_axes shell_contacts stope_m3"),
        ("交汇与重复量", data["contacts"], "对象 轴线 段 对方 对方段 轴线关系 实体关系 两两交量/m³ 结点",
         "kind route segment other other_segment axis solid pair_volume_m3 nodes")):
        html.extend([f"<h2>{title}</h2>", table(rows, captions, fields)])
    html.extend(['<p>point 表示点接触，span 表示轴线穿入或沿采场边界，shared_run 表示共线。',
                 'overlap 表示存在交体积，touch_or_thin 表示边界接触或薄交叠，未给定交量。</p>',
                 '<h2>原始记录</h2>', "　".join(f'<a href="{p}">{p}</a>' for p in data["files"] if p.endswith(".csv")),
                 f'<p>核实副本 SHA-256　{data["design_sha256"]}<br>断面条件 SHA-256　{data["conditions_sha256"]}</p>',
                 '</body></html>'])
    return "\n".join(html)


def build(design, out, conditions):
    """Read the two bound UTF-8 JSON files and commit to a new directory."""
    dst = Path(out)
    need(not dst.exists() and not dst.is_symlink(), "输出目录必须是新路径")
    try:
        spec, digest = read_input(design)
        extra, cond_digest = read_input(conditions)
        study = Study(spec, extra, digest, cond_digest)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dst.parent, prefix=".drifts-") as tmp:
            stage = Path(tmp)/"data"
            stage.mkdir()
            result = study.save(stage)
            need(not dst.exists() and not dst.is_symlink(), "输出目录已存在")
            stage.rename(dst)
        return result
    except (TypeError, KeyError, OverflowError, ZeroDivisionError, IndexError) as exc:
        raise ValueError(f"井巷输入不全或数值异常，{exc}") from exc


def main():
    parser = argparse.ArgumentParser(description="按核实的地下设计副本和独立断面条件复核井巷实体")
    parser.add_argument("design", type=Path)
    parser.add_argument("--conditions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = build(args.design, args.out, args.conditions)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(output=str(args.out), metrics=result["metrics"], warnings=result["warnings"]),
                     ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
