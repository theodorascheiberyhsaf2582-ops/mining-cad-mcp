"""Road platform study on a supplied alignment, in the local design_geometry frame."""
from __future__ import annotations

import argparse
import csv
import hashlib
from html import escape
import json
import math
from pathlib import Path
import tempfile

import design_geometry as g
import view_dxf
from design_geometry import EPS, MIN, area, at, bbox, clip, edges, length, need, pairs

SCHEMA = "3dmine-road-conditions/2"
KINDS = ("cut", "fill", "pit_cut", "common_cut")
SUM = math.fsum


def load(src):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            need(k not in result, f"重复键 {k}")
            result[k] = v
        return result

    def finite(s):
        x = float(s)
        need(math.isfinite(x), "输入含非有限数")
        return x

    src = Path(src)
    need(src.stat().st_size <= 64*1024**2, "单个输入超过 64 MiB，请裁到工作区")
    return json.loads(src.read_text("utf-8-sig"), object_pairs_hook=unique,
                      parse_float=finite, parse_constant=finite)


def dump(dst, obj):
    dst.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n", "utf-8")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def close(x, y, tag, tol=1e-7):
    need(math.isclose(x, y, rel_tol=2e-9, abs_tol=tol), f"{tag} 未闭合，{x} 与 {y}")


def merge_ground(base, addition, model):
    """A supplement may add triangles. It cannot replace or average any original Z."""
    nodes, triangles, lookup = [], [], {}
    for part in (base, addition):
        if part is None:
            continue
        g.keys(part, "地形", "vertices triangles")
        ids, seen = [], set()
        for raw in g.array(part["vertices"], "地形顶点", 3):
            p = g.point(raw, 3, "地形顶点")
            need(p[:2] not in seen, "同一地形有重复平面点")
            seen.add(p[:2])
            j = lookup.setdefault(p[:2], len(nodes))
            if j == len(nodes):
                nodes.append(list(p))
            else:
                need(nodes[j][2] == p[2], "补测地形与原地形接缝同点异高")
            ids.append(j)
        used = set()
        for face in g.array(part["triangles"], "地形面"):
            g.array(face, "地形面", exact=3)
            need(all(type(i) is int and 0 <= i < len(ids) for i in face), "地形局部索引越界")
            used.update(face)
            triangles.append([ids[i] for i in face])
        need(len(used) == len(ids), "地形含未引用顶点")
    if not triangles:
        return None, []
    return g.terrain(dict(vertices=nodes, triangles=triangles), model.xy)


def pit_surface(shell):
    """The shell's downward-facing triangles cover floor, faces and berms exactly once."""
    facets, ids = [], {}
    for i, tri in enumerate(shell, 1):
        if area(tri) >= 0:
            continue  # skip the artificial lid
        a, b, c = pts = [tri[0], tri[2], tri[1]]
        d = g.cross(a, b, c)
        gx = ((b[2]-a[2])*(c[1]-a[1]) - (c[2]-a[2])*(b[1]-a[1])) / d
        gy = ((c[2]-a[2])*(b[0]-a[0]) - (b[2]-a[2])*(c[0]-a[0])) / d
        f = g.Ground(pts, bbox(pts), gx, gy)
        need(max(abs(f.z(p)-p[2]) for p in pts) <= EPS, "坑壁面回代误差过大")
        facets.append(f)
        ids[id(f)] = i
    return g.TerrainIndex(facets), ids


def inside(ring, footprint, tris):
    if ring is None:
        return None, None
    ok = all(g.contains_seg(ring, a, b) for a, b in edges(footprint))
    # Clip the possibly concave input against each convex deck triangle. Disjoint
    # components are linked by canceling, oppositely traversed boundary arcs.
    part = SUM(area(p) for f in tris if (p := g.intersection(ring, f.triangle)))
    lost = area(footprint) - part
    tol = max(1e-7, area(footprint)*2e-9)
    need(lost >= -tol and (not ok or lost <= tol), "投影边界与面积检查不一致")
    return ok, 0.0 if ok else max(0., lost)


def make_deck(path, width, crossfall):
    need(len(path) <= 2048, "单条路线最多支持 2048 个折点含端点")
    half = width / 2
    normals, stations = [], []
    for a, b in pairs(path):
        d = length(a, b)
        need(d >= MIN, "路线含竖直段或平距过小")
        normals.append(((a[1]-b[1])/d, (b[0]-a[0])/d))
    for i, (x, y, z) in enumerate(path):
        u, v = normals[max(0, i-1)], normals[min(i, len(normals)-1)]
        den = 1 + u[0]*v[0]+u[1]*v[1]
        need(den > 1e-10, "路线折返或转角病态")
        dx, dy = (half*(a+b)/den for a, b in zip(u, v))
        left = (x+dx, y+dy, z+half*crossfall[0]/100)
        right = (x-dx, y-dy, z+half*crossfall[1]/100)
        stations.append((left, path[i], right))
    boundary = [s[0] for s in stations] + [s[2] for s in reversed(stations)]
    g.valid_ring(boundary, "平台外轮廓", False)
    nodes, faces = [list(p) for row in stations for p in row], []
    for i, ((l, c, r), (u, d, v)) in enumerate(pairs(stations)):
        need(all(abs(g.side(c, d, p)-target) <= EPS
                 for p, target in ((l, half), (u, half), (r, -half), (v, -half))),
             "折点接边半宽复算失败")
        # A skew strip is not necessarily planar. Anchor its diagonals at the
        # lexicographically smaller XY centre so reversing travel changes no surface.
        template = (((1, 4, 3), (1, 3, 0), (1, 2, 5), (1, 5, 4)) if c[:2] < d[:2] else
                    ((4, 1, 2), (4, 2, 5), (4, 3, 0), (4, 0, 1)))
        for face in template:
            indices = [3*i+j for j in face]
            need(g.cross(*(nodes[k] for k in indices)) > 0,
                 "内侧边逆行或退化，请调整折点或宽度")
            faces.append(indices)
    deck, _ = g.terrain(dict(vertices=nodes, triangles=faces), g.point)
    close(SUM(area(f.triangle) for f in deck), width*SUM(length(a, b) for a, b in pairs(path)),
          "平面宽度与路线投影面积")
    return stations, deck


def split(poly, fn):
    """Return positive then negative cells. A complete tie belongs only to the first."""
    h = [fn(p) for p in poly]
    if min(h) >= 0:
        return poly, []
    if max(h) <= 0:
        return [], poly
    return clip(poly, fn), clip(poly, lambda p: -fn(p))


def has_area(poly):
    return len(poly) >= 3 and area(poly) > EPS**2


def crosses(a, b, tri):
    t0, t1 = 0., 1.
    for u, v in edges(tri):
        x, y = (g.side(u, v, p)-EPS for p in (a, b))
        if max(x, y) < 0:
            return False
        if x*y < 0:
            if x < 0:
                t0 = max(t0, x/(x-y))
            else:
                t1 = min(t1, x/(x-y))
        elif min(x, y) < 0:
            return False
    return t1 > t0


def quantities(values, covered):
    if covered <= 0:
        return None
    cut, fill, pit, common = values
    need(common <= min(pit, cut)+max(1e-7, 2e-9*min(pit, cut)), "重复切方超出交集上限")
    return dict(cut_m3=cut, fill_m3=fill, pit_cut_m3=pit, common_cut_m3=common,
                additional_cut_m3=max(0., cut-common), union_cut_m3=pit+max(0., cut-common),
                pit_only_m3=max(0., pit-common))


class Accounting:
    def __init__(self, study, writer):
        self.study, self.writer = study, writer
        self.serial = 0
        self.paint = []
        writer.writerow(["编号", "段号", "平台面", "地形面", "坑壳面", "类别", "投影_m2", "体积_m3"] +
                        [f"{k}{i}_m" for i in (1, 2, 3) for k in ("E", "N", "底Z", "顶Z")])

    def book(self, kind, poly, lo, hi):
        if not has_area(poly):
            return
        for b, c in pairs(poly[1:]):
            pts = (poly[0], b, c)
            a = area(pts)
            need(a >= -max(1e-9, area(poly)*1e-10), "相交子片发生翻转")
            if a <= EPS**2:
                continue
            coords, heights = [], []
            for p in pts:
                low, high = lo(p), hi(p)
                need(high-low >= -EPS, "子片上下界颠倒")
                coords.extend((*self.study.m.world(p[:2]), low, max(low, high)))
                heights.append(max(0., high-low))
            v = a*SUM(heights)/3
            self.values[kind].append(v)
            if kind in ("cut", "fill"):
                self.check.append(a)
                if len(self.paint) < 20001:
                    self.paint.append((kind if max(heights) > EPS else "tie", pts))
            self.serial += 1
            self.writer.writerow([self.serial, self.seg, self.road, self.terrain, self.pit,
                                  kind, a, v, *coords])

    def pit_overlap(self, poly, road, ground, pit):
        # Integrate Q=[min(G,T)-P]+ then O=[min(G,T)-max(P,R)]+.
        cap = lambda p: self.study.top
        under, above = split(poly, lambda p: cap(p)-ground(p))
        if has_area(above):
            self.overburden.append(g.integral(above, lambda p: ground(p)-cap(p)))
        for cell, hi in ((under, ground), (above, cap)):
            if not has_area(cell):
                continue
            solid = clip(cell, lambda p: hi(p)-pit(p))
            if not has_area(solid):
                continue
            self.book("pit_cut", solid, pit, hi)
            low, high = split(solid, lambda p: pit(p)-road(p))
            self.book("common_cut", low, pit, hi)
            if has_area(high):
                self.book("common_cut", clip(high, lambda p: hi(p)-road(p)), road, hi)

    def segment(self, i):
        self.seg = i+1
        self.values = {k: [] for k in KINDS}
        self.overburden, self.check = [], []
        s = self.study
        tris = s.deck.data[i*4:i*4+4]
        (l, c, r), (u, d, v) = s.stations[i:i+2]
        outline = [l, r, v, u]
        total = area(outline)
        covered, in_pit, complete = [], [], True
        for j, f in enumerate(tris, i*4+1):
            self.road = j
            triangle = [p[:2] for p in f.triangle]
            in_pit.extend(area(q) for q, _ in g.ground_cells(triangle, s.pit))
            parts = []
            if s.ground:
                for piece, terrain in g.ground_cells(triangle, s.ground):
                    parts.append(area(piece))
                    self.terrain = s.ids[id(terrain)]
                    self.pit = None
                    cut, fill = split(piece, lambda p: terrain.z(p)-f.z(p))
                    self.book("cut", cut, f.z, terrain.z)
                    self.book("fill", fill, terrain.z, f.z)
                    for piece2, pit in g.ground_cells(piece, s.pit):
                        self.pit = s.ids[id(pit)]
                        self.pit_overlap(piece2, f.z, terrain.z, pit.z)
            got = SUM(parts)
            covered.append(got)
            tol = max(EPS**2, area(triangle)*1e-9)
            need(got <= area(triangle)+tol, "地形覆盖重复")
            if not parts or abs(got-area(triangle)) > tol or any(
                    g.overlap(box, f.box) and crosses(a, b, triangle) for box, a, b in s.rims):
                complete = False
        known = SUM(covered)
        close(SUM(self.check), known, "切填分区投影面积")
        close(total, SUM(area(f.triangle) for f in tris), "分段平台面积")
        need(SUM(in_pit) <= total + max(1e-7, total*1e-9), "坑壳投影交叠")
        q = quantities([SUM(self.values[k]) for k in KINDS], known)
        mine, out_mine = inside(s.m.bound, outline, tris)
        land, out_land = inside(s.land, outline, tris)
        grade = (d[2]-c[2])*100/length(c, d)
        surface = SUM(area(f.triangle)*math.hypot(1., f.grad_x, f.grad_y) for f in tris)
        return dict(segment=i+1, start_m=s.chain[i], end_m=s.chain[i+1], along_m=math.dist(c, d),
                    grade_pct=grade, grade_within_limit=abs(grade) <= s.limit+1e-9,
                    platform_m2=total, surface_m2=surface, mine_inside=mine, mine_outside_m2=out_mine,
                    land_inside=land, land_outside_m2=out_land, pit_overlap_m2=SUM(in_pit),
                    covered_m2=known, missing_m2=0. if complete else max(0., total-known),
                    coverage_complete=complete, above_cap_m3=SUM(self.overburden) if q else None,
                    known_quantities=q, quantities=q if complete else None)


def interval(a, b, tri):
    start, end = 0., 1.
    for u, v in edges(tri):
        x, y = [d if abs(d) > 1e-9 else 0. for d in (g.side(u, v, a), g.side(u, v, b))]
        if max(x, y) < 0:
            return None
        if x < 0:
            start = max(start, x/(x-y))
        elif y < 0:
            end = min(end, x/(x-y))
    return (start, end) if start < end else None


def traces(study, a, b, offset):
    """Sweep all intersections, assigning shared edges deterministically to one face."""
    span = length(a, b)
    events = [(0., 0, 0, None), (1., 0, 0, None)]
    for typ, mesh in enumerate((study.deck, study.ground, study.pit)):
        if not mesh:
            continue
        for f in mesh.candidates(bbox([a, b])):
            hit = interval(a, b, f.triangle)
            if hit:
                events.extend([(hit[0], 1, typ, f), (hit[1], -1, typ, f)])
    active, prev = [{}, {}, {}], 0.
    for t, change, typ, f in sorted(events, key=lambda e: e[0]):
        if (t-prev)*span > 1e-9:
            need(active[0], "断面离开平台")
            faces = [d[min(d)] if d else None for d in active]
            ids = [min(d) if d else None for d in active]
            ends = []
            for pos in (prev, t):
                p = at(a, b, pos)
                ends.append([offset + pos*span, *(x.z(p) if x else None for x in faces),
                             *study.m.world(p[:2])])
            yield ends[0], ends[1], ids
        prev = t
        if change == -1:
            del active[typ][study.ids[id(f)]]
        elif change == 1:
            active[typ][study.ids[id(f)]] = f


def positive_line(a, b, dx):
    if min(a, b) >= 0:
        return dx*(a+b)/2
    if max(a, b) <= 0:
        return 0.
    return dx*max(a, b)**2/(2*abs(a-b))


def trace_stats(rows):
    cut, fill, missing = [], [], []
    for a, b, _ in rows:
        dx = b[0]-a[0]
        if a[2] is None:
            missing.append(dx)
        else:
            x, y = a[2]-a[1], b[2]-b[1]
            cut.append(positive_line(x, y, dx))
            fill.append(positive_line(-x, -y, dx))
    return dict(missing_m=SUM(missing), cut_m2=None if missing else SUM(cut),
                fill_m2=None if missing else SUM(fill))


def profiles(study, writer):
    writer.writerow(["类型", "横断编号", "中线里程_m", "分片", "端点", "横轴_m", "平台Z_m",
                     "地形Z_m", "理想坑面Z_m", "E_m", "N_m", "平台面", "地形面", "坑壳面"])

    def record(kind, n, chain, rows):
        for index, (a, b, ids) in enumerate(rows, 1):
            for k, p in enumerate((a, b), 1):
                writer.writerow([kind, n, chain, index, k, *p, *ids])

    longitudinal, sections = [], []
    for i, (start, end) in enumerate(pairs(study.stations)):
        d = length(start[1], end[1])
        along = study.chain[i]
        longitudinal.extend(traces(study, start[1], end[1], along))
        count = math.ceil(d/study.step)
        need(len(sections)+count+1 <= 4096, "横断数量超过 4096，增大 section_step_m 或缩短路线")
        for j in range(int(i > 0), count+1):
            ratio = j/count
            l, c, r = [at(a, b, ratio) for a, b in zip(start, end)]
            chain = along + ratio*d
            # Right to left, skew at turns. Offsets are true plan distances on the slice.
            half = length(r, c)
            across = list(traces(study, r, c, -half)) + list(traces(study, c, l, 0.))
            close(SUM(b[0]-a[0] for a, b, _ in across), length(r, l), "横断全宽")
            shell = [(*p[4:], p[1]) for p in [across[0][0]]+[b for _, b, _ in across]]
            study.xlines.append([study.m.xyz(list(p)) for p in shell])
            record("横断", len(sections)+1, chain, across)
            sections.append((dict(section=len(sections)+1, station_m=chain, center_e=study.m.world(c)[0],
                                  center_n=study.m.world(c)[1], center_z=c[2], span_m=length(r, l),
                                  **trace_stats(across)), across))
    close(SUM(b[0]-a[0] for a, b, _ in longitudinal), study.chain[-1], "纵断全长")
    record("纵断", None, None, longitudinal)
    return longitudinal, sections


def summary(study, rows):
    def total(field):
        return SUM(r[field] for r in rows)

    known = [SUM(r["known_quantities"][kind+"_m3"] for r in rows if r["known_quantities"])
             for kind in KINDS]
    q = quantities(known, total("covered_m2"))
    complete = all(r["coverage_complete"] for r in rows)
    z = [p[2] for row in study.stations for p in row]
    return dict(horizontal_m=study.chain[-1], along_m=total("along_m"),
                grade_max_abs_pct=max(abs(r["grade_pct"]) for r in rows),
                grade_within_limit=all(r["grade_within_limit"] for r in rows),
                mine_inside=all(r["mine_inside"] for r in rows), mine_outside_m2=total("mine_outside_m2"),
                mine_z_inside=study.m.low-EPS <= min(z) and max(z) <= study.m.high+EPS,
                land_inside=all(r["land_inside"] for r in rows) if study.land else None,
                land_outside_m2=total("land_outside_m2") if study.land else None,
                platform_m2=total("platform_m2"), surface_m2=total("surface_m2"),
                pit_overlap_m2=total("pit_overlap_m2"), covered_m2=total("covered_m2"),
                missing_m2=total("missing_m2"), coverage_complete=complete,
                above_cap_m3=SUM(r["above_cap_m3"] or 0. for r in rows) if q else None,
                known_quantities=q, quantities=q if complete else None)


def csv_dict(dst, rows):
    with dst.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def flatten(r):
    row = {k: v for k, v in r.items() if k not in ("known_quantities", "quantities")}
    for k in ("cut", "fill", "pit_cut", "common_cut", "additional_cut", "union_cut", "pit_only"):
        row["known_"+k+"_m3"] = (r["known_quantities"] or {}).get(k+"_m3")
    return row


class Study:
    def __init__(self, spec, cond):
        need(isinstance(spec, dict) and spec.get("schema") == "3dmine-design/2" and
             spec.get("mode") == "open", "仅接收 3dmine-design/2 露天方案")
        self.spec, self.cond = spec, cond
        o = spec["open"]
        need(isinstance(o, dict), "open 须为对象")
        # Rebuild the ideal geometry only. A DTM with gaps is usable locally for roads.
        geometry = dict(o)
        base = geometry.pop("terrain", None)
        need(base is not None or "terrain" not in o, "地形不应为空值")
        self.m = m = g.Model(dict(spec, open=geometry))
        self.rings = m.open_pit()
        self.shell = m.meshes[0][1]
        self.top = self.rings[-1][0][2]
        self.pit, self.ids = pit_surface(self.shell)
        close(SUM(area(f.triangle) for f in self.pit), area(self.rings[-1]), "坑面投影")
        if cond is not None:
            g.keys(cond, "道路条件", "schema crs z_datum source",
                   "road road_width max_grade_pct crossfall_pct section_step_m land terrain_extension")
            need(cond["schema"] == SCHEMA and cond["crs"] == m.crs and cond["z_datum"] == m.datum,
                 "道路条件版本、平面坐标系或高程基准不符")
            g.label(cond["source"], "道路条件来源")
            need(all(v is not None for v in cond.values()), "道路条件不允许空值")
        c = cond or {}
        self.ground, rim = merge_ground(base, c.get("terrain_extension"), m)
        self.rims = [(bbox([a, b]), a, b) for a, b in rim]
        self.land = m.ring(c["land"], "用地边界", False) if "land" in c else None
        self.path = [m.xyz(p) for p in g.array(c.get("road", o["road"]), "道路中心线", 2)]
        self.width = g.number(c.get("road_width", o["road_width"]), "平台全宽", True)
        self.limit = g.number(c.get("max_grade_pct", o["max_grade_pct"]), "纵坡限值")
        need(self.limit >= 0, "纵坡限值须非负")
        self.crossfall = g.point(c.get("crossfall_pct", [0., 0.]), 2, "横坡")
        self.step = g.number(c.get("section_step_m", 20.), "断面最大间隔", True)
        self.stations, self.deck = make_deck(self.path, self.width, self.crossfall)
        self.chain, self.xlines = [0.], []
        for a, b in pairs(self.path):
            self.chain.append(self.chain[-1]+length(a, b))
        for mesh in (self.deck, self.ground):
            if mesh:
                self.ids.update({id(f): i for i, f in enumerate(mesh, 1)})

    def dxf(self, dst, context):
        m = self.m
        m.lines = []
        for label, i in (("ROAD_AXIS", 1), ("ROAD_LEFT", 0), ("ROAD_RIGHT", 2)):
            m.line(label, [row[i] for row in self.stations])
        for line in self.xlines:
            m.line("ROAD_XS", line)
        m.meshes = [("ROAD_DECK", [f.triangle for f in self.deck])]
        if context:
            m.meshes.append(("PIT_SHELL", self.shell))
            if self.ground:
                m.meshes.append(("DTM", [f.triangle for f in self.ground]))
        dst.write_bytes(m.dxf())
        result = m.metrics["dxf"]
        actual = view_dxf._parse(dst)
        need(not actual["skipped"], "DXF 含无法读回或退化的实体")
        layers = {layer["name"]: layer for layer in actual["layers"]}
        for info, (layer, triangles) in zip(result["meshes"], m.meshes):
            info["closed"] = layer == "PIT_SHELL"
            faces = layers[layer]["faces"]
            need(len(faces) == len(triangles) and
                 all([m.world(p) for p in tri] == face for tri, face in zip(triangles, faces)),
                 f"{layer} DXF 网格回读不符")
        return result

    def save(self, root):
        with (root/"cells.csv").open("x", encoding="utf-8-sig", newline="") as f:
            ledger = Accounting(self, csv.writer(f))
            rows = [ledger.segment(i) for i in range(len(self.path)-1)]
        with (root/"profiles.csv").open("x", encoding="utf-8-sig", newline="") as f:
            long, sections = profiles(self, csv.writer(f))
        csv_dict(root/"sections.csv", [r for r, _ in sections])
        csv_dict(root/"segments.csv", [flatten(r) for r in rows])
        metrics = summary(self, rows)
        metrics["cells"] = ledger.serial
        metrics["sections"] = len(sections)
        metrics["centerline_missing_m"] = trace_stats(long)["missing_m"]
        metrics["pit_cap_z"] = self.top
        dxf = {name: self.dxf(root/name, ctx) for name, ctx in [("road.dxf", False), ("overlay.dxf", True)]}
        for name in ("faces.csv", "coordinates.csv"):
            with (root/name).open("x", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(self.m.tables[name])
        notes = self.notes(metrics)
        draw(root, self, metrics, rows, long, sections, ledger.paint, notes)
        dump(root/"design.json", self.spec)
        if self.cond is not None:
            dump(root/"conditions.json", self.cond)
        result = dict(schema="3dmine-road/2", name=self.m.name, crs=self.m.crs, z_datum=self.m.datum,
                      units="m", source=(self.cond or {}).get("source"),
                      road_source="conditions.road" if "road" in (self.cond or {}) else "open.road",
                      road_width=self.width, max_grade_pct=self.limit, crossfall_pct=self.crossfall,
                      crossfall_assumed="crossfall_pct" not in (self.cond or {}),
                      section_step_m=self.step, dxf=dxf, metrics=metrics, segments=rows, notes=notes,
                      files={p.name: sha(p) for p in sorted(root.iterdir())})
        dump(root/"road.json", result)
        return result

    def notes(self, m):
        notes = []
        if not m["coverage_complete"]:
            notes.append("地形覆盖不全。缺测部分保留空值，全线切填量及扣重量不可用。")
        if "crossfall_pct" not in (self.cond or {}):
            notes.append("采用零横坡作为教学计算基准，须结合实测和设计条件确认。")
        if not self.land:
            notes.append("未提供用地边界，矿权边界不能代替用地边界。")
        elif not m["land_inside"]:
            notes.append("平台投影越出给定用地边界，须另核用地。")
        if not m["mine_inside"] or not m["mine_z_inside"]:
            notes.append("平台超出矿权的平面或高程范围，须另核权属。")
        if not m["grade_within_limit"]:
            notes.append("有中心线段超出输入的绝对纵坡限值。")
        if (m["above_cap_m3"] or 0.) > EPS:
            notes.append("走廊与坑界交集中有地形高于坑顶。坑方截至封顶标高，上覆段须另行处理。")
        if m["pit_overlap_m2"] > EPS:
            notes.append("平台进入理想坑投影。扣重仅按空间交集，尚未改建坑壁、重排台阶或复算矿量。")
        notes.extend(["单条路线按给定折线建模，转折处采用直线相交接边。未设计平曲线、竖曲线和超高过渡。",
                      "切填仅限平台垂直投影，未含放坡、路基结构、排水、松胀及压实。填方按自然地形。",
                      "结论限于几何复核，不判定权属、通行能力、稳定性或实际安全。"])
        return notes


def fmt(x):
    return "缺数据" if x is None else f"{x:,.3f}"


def svg(width, height, content):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            'font-family="Microsoft YaHei, sans-serif" fill="#20364a" font-size="14">'
            f'<rect width="100%" height="100%" fill="#fff"/>{"".join(content)}</svg>')


def chart(lines, title, cross=False):
    width, height = (580, 286) if cross else (1120, 375)
    x0, x1 = lines[0][0][0], lines[-1][1][0]
    zs = [z for a, b, _ in lines for p in (a, b) for z in p[1:4] if z is not None]
    pad = max(.25, (max(zs)-min(zs))*.1)
    z0, z1 = min(zs)-pad, max(zs)+pad
    x = lambda v: 91+(width-134)*(v-x0)/(x1-x0)
    y = lambda v: 60+(height-114)*(z1-v)/(z1-z0)
    parts = [f'<text x="16" y="23" font-size="16" font-weight="bold">{title}</text>',
             '<text x="16" y="44" fill="#687d89">高程 m</text>']
    for a, b, _ in lines:
        if a[2] is None:
            parts.append(f'<rect x="{x(a[0]):.4f}" width="{x(b[0])-x(a[0]):.4f}" '
                         f'y="60" height="{height-114}" fill="#f7e9f1"/>')
    for i in range(5):
        value = z0+(z1-z0)*i/4
        parts.append(f'<path d="M91 {y(value)}H{width-43}" stroke="#d7e1e6"/>'
                     f'<text text-anchor="end" x="84" y="{y(value)+5}">{value:.2f}</text>')
        value = x0+(x1-x0)*i/4
        parts.append(f'<path d="M{x(value)} 60V{height-54}" stroke="#d7e1e6"/>'
                     f'<text text-anchor="middle" x="{x(value)}" y="{height-33}">{value:.2f}</text>')
    legend = [(3, "理想坑面", "#7957a2", 'stroke-dasharray="7 4"'),
              (2, "地形", "#278168", ''), (1, "平台", "#b34925", 'stroke-dasharray="13 2"')]
    for j, (k, name, color, dash) in enumerate(legend):
        key = width-310+105*j
        path = " ".join(f'M{x(a[0]):.4f} {y(a[k]):.4f}L{x(b[0]):.4f} {y(b[k]):.4f}'
                        for a, b, _ in lines if a[k] is not None)
        parts.append(f'<path d="M{key} 39h28 {path}" fill="none" stroke="{color}" '
                     f'stroke-width="2.4" {dash}/><text x="{key+33}" y="44">{name}</text>')
    axis = "横距 m　右负左正" if cross else "中线水平里程 m"
    parts.append(f'<text x="{width-42}" y="{height-9}" text-anchor="end">{axis}</text>'
                 f'<text x="93" y="{height-9}" fill="#994265">浅粉底表示地形缺测</text>')
    return svg(width, height, parts)


def plan(study, paint):
    parts = ['<text x="23" y="30" font-size="19" font-weight="bold">平台与边界 · 平面等比</text>',
             '<text x="1063" y="32">↑ N</text>']
    axis = study.path
    left, _, right = (list(col) for col in zip(*study.stations))
    ring = left+right[::-1]
    x0, y0, x1, y1 = bbox(ring + study.m.bound + (study.land or []) + study.rings[-1])
    scale = min(1000/(x1-x0), 438/(y1-y0))

    def point(p):
        return 560+(p[0]-(x0+x1)/2)*scale, 280-(p[1]-(y0+y1)/2)*scale

    def line(r, color, weight, close=True, fill="none", dash=""):
        pos = " ".join(f"{x:.4f},{y:.4f}" for x, y in map(point, r))
        style = f'stroke-dasharray="{dash}"' if dash else ""
        tag = "polygon" if close else "polyline"
        parts.append(f'<{tag} points="{pos}" stroke="{color}" stroke-width="{weight}" '
                     f'fill="{fill}" {style}/>')

    line(study.m.bound, "#657789", 1.8, dash="10 5")
    for r in study.rings:
        line(r, "#89739e", 1.05)
    if study.land:
        line(study.land, "#126652", 1.8, dash="4 3")
    for _, a, b in study.rims:
        line([a, b], "#80b5bd", 1., False)
    colors = {"cut": "#e99f54", "fill": "#468ac0", "tie": "#93b69e"}
    detailed = len(paint) <= 20000
    line(ring, "#37525d", 1., fill="#edbada" if detailed else "#cfcfcf")
    if detailed:
        for kind, tri in paint:
            line(tri, colors[kind], .3, fill=colors[kind])
    line(axis, "#202c38", 1., False)
    if len(study.xlines) <= 160:
        for r in study.xlines:
            line(r, "#284451", .65, False)
    for p, txt in ((axis[0], "起"), (axis[-1], "终")):
        x, y = point(p)
        parts.append(f'<circle cx="{x}" cy="{y}" r="3" fill="#172c45"/>'
                     f'<text x="{x+7}" y="{y-7}">{txt}</text>')
    width = 10**math.floor(math.log10(145/scale))
    if width*scale < 50:
        width *= 5
    parts.append(f'<path d="M34 528h{width*scale}" stroke="#1c3542" stroke-width="4"/>'
                 f'<text x="34" y="518">{width:g} m</text>')
    legend = [("矿权", "#657789"), ("用地" if study.land else "缺用地", "#126652"),
              ("坑缘与坡脚", "#89739e"), ("地形边缘", "#80b5bd")]
    legend.extend([("切", colors["cut"]), ("填", colors["fill"]), ("等高", colors["tie"]),
                   ("缺测", "#edbada")] if detailed else [("仅示平台范围，分片见明细", "#cfcfcf")])
    for j, (label, color) in enumerate(legend):
        x = 203+110*j
        parts.append(f'<path d="M{x} 528h18" stroke-width="5" stroke="{color}"/>'
                     f'<text x="{x+24}" y="533">{label}</text>')
    return svg(1120, 552, ['<defs><clipPath id="p"><rect x="17" y="46" width="1086" height="464"/>'
                            '</clipPath></defs>', *parts[:2], '<g clip-path="url(#p)">',
                            *parts[2:len(parts)-len(legend)-1], '</g>', *parts[-len(legend)-1:]])


def draw(root, study, metrics, rows, long, sections, paint, notes):
    (root/"plan.svg").write_text(plan(study, paint), "utf-8")
    (root/"longitudinal.svg").write_text(chart(long, "中心线纵断 · 高程与里程分别定标"), "utf-8")
    q = metrics["known_quantities"] or {}
    ok = metrics["coverage_complete"]
    source = escape((study.cond or {}).get("source", "采用原方案路线与地形"))
    title = escape(study.m.name)+" · 道路平台复核"
    contents = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{font:16px/1.65 "Microsoft YaHei",sans-serif;background:#f0f4f5;color:#1b3848;margin:auto;max-width:1150px;padding:2vw}}
h1{{font-size:29px;margin:0}}h2{{font-size:21px;margin:26px 0 10px}}small{{color:#476270}}
nav,aside,figure,section{{background:white;padding:14px 20px;margin:14px 0}}nav a{{color:#066853;margin-right:18px;display:inline-block}}
aside{{border-left:5px solid {"#216a5e" if ok else "#ac3b43"} }}.scroll{{overflow:auto}}
table{{width:100%;border-collapse:collapse;white-space:nowrap}}th,td{{text-align:right;border-bottom:1px solid #dce5e8;padding:7px}}
th{{background:#e5edf1}}img,svg{{display:block;width:100%}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(480px,100%),1fr));gap:14px}}
figure{{margin:0;padding:5px}}figcaption{{font-size:14px;text-align:center;padding:6px}}
@media print{{figure,table,img{{break-inside:avoid}}nav{{display:none}}}}</style>
<body><h1>{title}</h1><small>{escape(study.m.crs)}　/　{escape(study.m.datum)}　/　{source}</small>
<aside><strong>{"平台投影内地形覆盖完整" if ok else "地形覆盖不足，全线工程量未计算"}</strong><br>
中线平距 {fmt(metrics["horizontal_m"])} m　平台全宽 {fmt(study.width)} m　投影 {fmt(metrics["platform_m2"])} m²　
实面 {fmt(metrics["surface_m2"])} m²　缺测 {fmt(metrics["missing_m2"])} m²<br>
横坡左、右 {study.crossfall[0]:g}%、{study.crossfall[1]:g}%　最大绝对纵坡 {fmt(metrics["grade_max_abs_pct"])}%　
输入限值 {study.limit:g}%　用地界外 {fmt(metrics["land_outside_m2"])} m²　矿权界外 {fmt(metrics["mine_outside_m2"])} m²
<ul>{''.join('<li>'+escape(note)+'</li>' for note in notes)}</ul></aside><nav>"""]
    for file in ("road.dxf", "overlay.dxf", "road.json", "segments.csv", "sections.csv", "profiles.csv",
                 "cells.csv", "coordinates.csv", "faces.csv"):
        contents.append(f'<a href="{file}">{file}</a>')
    contents.append(f"""</nav><img src="plan.svg" alt="平台与用地">
<h2>{"全线" if ok else "仅已覆盖区域"} · 体积 m³</h2>
<section><div class="scroll"><table><tr><th>自然切方</th><th>自然填方</th><th>坑切方</th>
<th>两者重叠</th><th>新增切方</th><th>两者并集</th></tr><tr>""")
    for field in ("cut", "fill", "pit_cut", "common_cut", "additional_cut", "union_cut"):
        contents.append(f'<td>{fmt(q.get(field+"_m3"))}</td>')
    contents.append(f"""</tr></table></div>
<p>水平投影与坑界重叠 {fmt(metrics["pit_overlap_m2"])} m²。坑切方只计平台下方投影范围内，
以 {fmt(study.top)} m 封顶。新增切方等于自然切方减去重叠体积。并集等于坑切方加上新增切方。
各三角子片体积为投影面积乘三顶点厚度均值，见 cells.csv。</p>
<div class="scroll"><table><tr><th>段</th><th>起点 m</th><th>终点 m</th><th>纵坡 %</th><th>缺测 m²</th>
<th>已知切 m³</th><th>已知填 m³</th><th>已知重叠 m³</th></tr>""")
    for r in rows:
        a = flatten(r)
        contents.append(f'<tr><td>{r["segment"]}</td>'+''.join(
            f'<td>{fmt(a[k])}</td>' for k in ("start_m", "end_m", "grade_pct", "missing_m2",
                                             "known_cut_m3", "known_fill_m3", "known_common_cut_m3"))+'</tr>')
    contents.append('</table></div></section><img src="longitudinal.svg" alt="中心线纵断">'
                    '<h2>横断面 · 各图单独定标</h2><p>沿行进方向看，横距向左为正。'
                    '折点附近按相邻接边内插斜断面。断面面积仅对各断线有效。</p><div class="grid">')
    for r, lines in sections:
        title = f'横断 {r["section"]:02d}　里程 {fmt(r["station_m"])} m'
        contents.append(f'''<figure>{chart(lines, title, True)}<figcaption>
切 {fmt(r["cut_m2"])} m²　填 {fmt(r["fill_m2"])} m²　缺测宽 {fmt(r["missing_m"])} m</figcaption></figure>''')
    (root/"index.html").write_text("".join(contents)+"</div></body></html>", "utf-8")


def build(spec, out, conditions=None):
    """Calculate into a new sibling directory. No source or existing output is replaced."""
    dst = Path(out)
    need(not dst.exists() and not dst.is_symlink(), "输出目录已存在，须选用新目录")
    try:
        study = Study(spec, conditions)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dst.parent, prefix=".road-") as tmp:
            data = Path(tmp)/"data"
            data.mkdir()
            result = study.save(data)
            need(not dst.exists() and not dst.is_symlink(), "输出目录已存在")
            data.rename(dst)
        return result
    except (TypeError, KeyError, OverflowError, ZeroDivisionError) as e:
        raise ValueError(f"道路输入不全或数值异常，{e}") from e


def main():
    p = argparse.ArgumentParser(description="按设计 v2 与可选补充条件复核单条露天道路平台")
    p.add_argument("design", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--conditions", type=Path)
    args = p.parse_args()
    try:
        inputs = load(args.design)
        extra = load(args.conditions) if args.conditions else None
        need(not args.conditions or isinstance(extra, dict), "道路条件须为对象")
        result = build(inputs, args.out, extra)
    except (ValueError, OSError, RecursionError) as exc:
        p.error(str(exc))
    print(json.dumps(dict(output=str(args.out), metrics=result["metrics"], notes=result["notes"]),
                     ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
