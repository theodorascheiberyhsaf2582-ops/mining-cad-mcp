"""Auditable, local drillhole-to-block-centre trial for constrained convex domains."""
from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import io
import itertools
import json
import math
import re
import sys
import tempfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path, PureWindowsPath

VERSION = "3dmine-drill/2"
EPS = 1e-7  # m. Absolute tolerance of local projections, not of global coordinates.
UNITS = dict(depth="MD_m", axes="E,N,Z_m", azimuth="grid_north_clockwise_deg",
             dip="horizontal_down_negative_deg", grade="%", density="t/m3")
FIELDS = {"collar": "hole e n z end", "survey": "hole md azimuth dip",
          "assay": "hole start end grade domain"}
NUM = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,2})?", re.ASCII)
AXES = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
LIMIT = 50000


def require(ok, note):
    if not ok:
        raise ValueError(note)


def keys(obj, expected, label):
    require(isinstance(obj, dict), f"{label} 须为对象")
    missing, extra = set(expected.split()) - obj.keys(), obj.keys() - set(expected.split())
    require(not missing and not extra, f"{label} 缺 {sorted(missing)} 多 {sorted(extra)}")
    return obj


def label(v, name):
    require(isinstance(v, str) and 0 < len(v) <= 500 and v.strip() == v and v.isprintable()
            and v[0] not in "=+-@＝＋－＠" and v.casefold() not in
            ("?", "？", "无", "未知", "待核", "待补", "待定", "暂无", "待确认", "n/a", "null"),
            f"{name} 需明确文本，检查空白、占位符或公式前缀")
    return v


def num(v, name, lo=-1e8, hi=1e8, *, cell=False):
    if cell:
        require(isinstance(v, str) and len(v) <= 40 and NUM.fullmatch(v),
                f"{name} 需数值，不附单位")
    else:
        require(type(v) in (int, float, Decimal), f"{name} 需数值")
    d = Decimal(str(v))
    require(d.is_finite() and lo <= d <= hi and Decimal(str(float(d))) == d
            and (d == 0 or abs(d) >= Decimal("1e-12")),
            f"{name} 越界或精度异常，允许 [{lo},{hi}]")
    return float(d)


def count(v, name, lo, hi):
    require(type(v) is int and lo <= v <= hi, f"{name} 需整数 [{lo},{hi}]")
    return v


def vector(v, name, n=3, low=-1e8):
    require(isinstance(v, list) and len(v) == n, f"{name} 需 {n} 个数")
    return tuple(num(a, name, low) for a in v)


def unique_keys(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, f"JSON 重复键 {k}")
        out[k] = v
    return out


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_source(path, role, manifest):
    require(path.is_file() and path.stat().st_size <= 32 * 1024**2, f"需可读文件且不超过 32 MiB {path.name}")
    raw = path.read_bytes()
    manifest[role] = dict(name=path.name, bytes=len(raw), sha256=sha(raw))
    return raw


def table(folder, role, spec, manifest):
    keys(spec, "file columns source", role)
    name = label(spec["file"], role)
    label(spec["source"], role + ".source")
    require(name == PureWindowsPath(name).name and ":" not in name
            and name.endswith((".csv", ".CSV")), "CSV 文件需与配置同目录")
    path = folder / name
    require(path.resolve().parent == folder and not path.is_symlink(), "CSV 路径越界")
    cols = keys(spec["columns"], FIELDS[role], role + ".columns")
    selected = [label(x, "列名") for x in cols.values()]
    require(len(set(selected)) == len(selected), f"{name} 同一列不能复用")
    raw = read_source(path, role, manifest)
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    head = [s.strip() for s in next(reader, [])]
    require(head and all(head) and len(head) == len(set(head)), f"{name} 空表头、空列或重名")
    require(set(selected) <= set(head), f"{name} 缺列 {sorted(set(selected) - set(head))}")
    mapped = {k: head.index(v) for k, v in cols.items()}
    result = []
    for row in reader:
        if not row:
            continue
        where = f"{name} 第 {reader.line_num} 行"
        require(len(row) == len(head), f"{where} 列数错误")
        data = {key: row[i].strip() for key, i in mapped.items()}
        for k, v in data.items():
            field = where + " " + k
            if k in ("hole", "domain"):
                label(v, field)
            elif k == "grade" and not v:
                data[k] = None  # the only accepted missing assay marker
            else:
                a = num(v, field, cell=True)
                if k in ("start", "end", "md"):
                    require(0 <= a <= 1e5 and Decimal(v) % Decimal("0.000001") == 0,
                            f"{field} MD 需 0 至 100000 m，最多六位小数")
                    if k == "end":
                        require(a > 0, f"{field} 必须大于零")
                if k == "grade":
                    require(0 <= a <= 100, f"{field} 要求百分数 0 至 100")
                if k == "azimuth":
                    require(0 <= a < 360, f"{field} 方位角越界")
                if k == "dip":
                    require(-90 <= a < 0, f"{field} 仅支持从水平向下为负的下倾孔")
                data[k] = a
        data["line"] = reader.line_num
        if role == "assay":
            require(data["start"] < data["end"], f"{where} 样段起止错误")
        result.append(data)
        require(len(result) <= LIMIT, f"{name} 超过单表 {LIMIT} 行上限")
    require(result, f"{name} 无记录")
    manifest[role].update(rows=len(result), columns=cols, source=spec["source"])
    return result


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(k, a):
    return tuple(k * x for x in a)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return (y*w - z*v, z*u - x*w, x*v - y*u)


def unit(v):
    return mul(1 / math.hypot(*v), v)


def pairs(ring):
    return zip(ring, ring[1:] + ring[:1])


def direction(row):
    a, d = map(math.radians, (row["azimuth"], row["dip"]))
    xy = 0 if row["dip"] == -90 else math.cos(d)
    return (xy * math.sin(a), xy * math.cos(a), math.sin(d))


class Track:
    """Exact circular interpolation between successive survey unit tangents."""

    def __init__(self, collar, survey, method, max_angle):
        self.hole = collar["hole"]
        self.rows = survey
        self.md = [r["md"] for r in survey]
        require(self.md and self.md[0] == 0 and self.md[-1] == collar["end"],
                f"{self.hole} 须有 0 m 和终孔测斜站，禁止外推")
        self.xyz = [(collar["e"], collar["n"], collar["z"])]
        self.legs = []
        for i, (a, b) in enumerate(itertools.pairwise(survey)):
            length = b["md"] - a["md"]
            where = f"{self.hole} 测斜第 {b['line']} 行"
            require(length > 0, where + " MD 须逐站递增")
            u, w = direction(a), direction(b)
            c = dot(u, w)
            bend = math.atan2(math.hypot(*cross(u, w)), c)
            require(math.degrees(bend) <= max_angle + 1e-10, where + " 站间转角超限")
            theta = bend if method == "minimum_curvature" and bend > 1e-12 else 0.
            v = unit(cross(cross(u, w), u)) if theta else (0., 0., 0.)
            self.legs.append((length, u, v, theta, math.degrees(bend)))
            self.xyz.append(self.on_leg(i, b["md"]))

    def on_leg(self, i, md):
        length, u, v, theta, _ = self.legs[i]
        s = md - self.md[i]
        if not theta:
            return add(self.xyz[i], mul(s, u))
        angle = theta * s / length
        delta = add(mul(math.sin(angle), u), mul(2 * math.sin(angle / 2)**2, v))
        return add(self.xyz[i], mul(length / theta, delta))

    def index(self, md):
        require(0 <= md <= self.md[-1], self.hole + " MD 越界")
        return min(len(self.legs) - 1, bisect.bisect_right(self.md, md) - 1)

    def at(self, md):
        return self.on_leg(self.index(md), md)

    def in_body(self, start, end, body):
        # Check both ends and all internal stationary points of each face projection.
        if not body.contains(self.at((start + end) / 2), -EPS):
            return False
        for i in range(self.index(start), bisect.bisect_left(self.md, end)):
            lo, hi = max(self.md[i], start), min(self.md[i+1], end)
            if not (body.contains(self.on_leg(i, lo)) and body.contains(self.on_leg(i, hi))):
                return False
            length, u, v, angle, _ = self.legs[i]
            if angle:
                for base, normal in body.planes:
                    t = math.atan2(-dot(u, normal), dot(v, normal)) % math.pi
                    md = self.md[i] + t * length / angle
                    if lo < md < hi and dot(sub(self.on_leg(i, md), base), normal) > EPS:
                        return False
        return True

    def preview(self):
        points = [self.xyz[0]]
        for i, (length, _, _, angle, _) in enumerate(self.legs):
            # A chord error <= 1 cm in the DXF. The calculation uses the arc itself.
            n = max(1, math.ceil(math.sqrt(length * angle / .08)))
            points.extend(self.on_leg(i, self.md[i] + j*length/n) for j in range(1, n))
            points.append(self.xyz[i+1])
        return points


def prism(p, tag):
    keys(p, "ring zmin zmax", tag)
    z0, z1 = (num(p[k], tag) for k in ("zmin", "zmax"))
    require(z1 - z0 >= .001 and isinstance(p["ring"], list) and 3 <= len(p["ring"]) <= 32,
            tag + " 需正厚度和 3 至 32 个顶点")
    ring = [vector(v, tag, 2) + (z0,) for v in p["ring"]]
    # Strict left or right half-planes reject star polygons, collinearity and duplicate vertices.
    sign = None
    for a, b in pairs(ring):
        d = sub(b, a)
        require(math.hypot(*d) >= .001, tag + " 边过短或重复闭合")
        n = unit(cross(AXES[2], d))
        for q in ring:
            if q != a and q != b:
                side = dot(n, sub(q, a))
                if sign is None:
                    sign = 1 if side > 0 else -1
                require(side * sign > EPS, tag + " 需严格凸多边形，排除回折或共线")
    if sign == -1:
        ring.reverse()
    m = len(ring)
    vertices = ring + [(x, y, z1) for x, y, _ in ring]
    faces = []
    for i in range(1, m-1):
        faces.extend([[0, i+1, i], [m, m+i, m+i+1]])
    for i in range(m):
        j = (i+1) % m
        faces.extend([[i, j, j+m], [i, j+m, i+m]])
    return vertices, faces


def mesh(p, tag):
    keys(p, "vertices faces", tag)
    require(isinstance(p["vertices"], list) and 4 <= len(p["vertices"]) <= 64
            and isinstance(p["faces"], list) and 4 <= len(p["faces"]) <= 124,
            tag + " 需 4 至 64 顶点和 4 至 124 个有向三角形")
    vertices = [vector(v, tag) for v in p["vertices"]]
    return vertices, p["faces"]


def ranges(points):
    return tuple((min(c), max(c)) for c in zip(*points))


def disjoint(a, b):
    return any(x1 <= y0 or y1 <= x0 for (x0, x1), (y0, y1) in zip(a, b))


class Body:
    """Single convex volume per independent geological domain."""

    def __init__(self, spec):
        shape = "prism" if isinstance(spec, dict) and "prism" in spec else "solid"
        keys(spec, "id source material category density " + shape, "地质域")
        self.id = label(spec["id"], "域号")
        tag = "地质域 " + self.id
        self.source = label(spec["source"], tag + " 圈定、物料、类别和密度出处")
        self.category = label(spec["category"], tag + " 类别")
        self.material = spec["material"]
        require(self.material in ("ore", "waste"), tag + " 明确 ore 或 waste")
        self.density = num(spec["density"], tag + " 体积质量", 1e-6, 100)
        vertices, faces = (prism if shape == "prism" else mesh)(spec[shape], tag)
        require(all(math.dist(a, b) >= .001 for a, b in itertools.combinations(vertices, 2)),
                tag + " 顶点重合或过近")
        self.vertices = vertices
        self.bounds = ranges(vertices)
        self.planes = []
        center = tuple(math.fsum(c) / len(vertices) for c in zip(*vertices))
        edges, volumes = Counter(), []
        for face in faces:
            require(isinstance(face, list) and len(face) == 3 and
                    all(type(i) is int and 0 <= i < len(vertices) for i in face) and len(set(face)) == 3,
                    tag + " 三角面索引错误，按零起算")
            edges.update(pairs(face))
            a, b, c = (vertices[i] for i in face)
            n = cross(sub(b, a), sub(c, a))
            area2 = math.hypot(*n)
            require(area2 > EPS * max(math.dist(a, b), math.dist(a, c)), tag + " 退化面")
            n = unit(n)
            h = dot(n, sub(a, center))
            require(abs(h) > EPS, tag + " 实体扁平或有穿心面")
            if h < 0:
                n = mul(-1, n)
            require(all(dot(sub(p, a), n) <= EPS for p in vertices), tag + " 非凸或面片穿插")
            volumes.append(area2 * abs(h) / 6)
            self.planes.append((a, n))
        require(all(edges[u, v] == edges[v, u] == 1 for u, v in edges)
                and len(vertices) - len(edges)//2 + len(faces) == 2
                and {v for _, v in edges} == set(range(len(vertices))),
                tag + " 须闭合、同向、无重复面和孤点")
        # A connected vertex fan prevents pinches, including two closed pieces sharing a vertex.
        for i in range(len(vertices)):
            fan = {}
            for f in faces:
                if i in f:
                    k = f.index(i)
                    fan[f[(k+1) % 3]] = f[(k+2) % 3]
            start = next(iter(fan))
            j = start
            while j in fan:
                j = fan.pop(j)
            require(not fan and j == start, tag + " 顶点邻域不连续")
        self.volume = math.fsum(volumes)
        self.edges = [unit(sub(vertices[u], vertices[v])) for u, v in edges if u < v]
        self.extra_axes = []
        for e in self.edges:
            for basis in AXES:
                a = cross(e, basis)
                if math.hypot(*a) > 1e-12:
                    n = unit(a)
                    d = [dot(sub(p, center), n) for p in vertices]
                    self.extra_axes.append((center, n, min(d), max(d)))

    def contains(self, p, tolerance=EPS):
        return all(dot(sub(p, base), n) <= tolerance for base, n in self.planes)

    def separate(self, other):
        if disjoint(self.bounds, other.bounds):
            return True
        for first, second in ((self, other), (other, self)):
            for base, n in first.planes:
                if all(dot(sub(p, base), n) >= -EPS for p in second.vertices):
                    return True
        for e, f in itertools.product(self.edges, other.edges):
            v = cross(e, f)
            if math.hypot(*v) < 1e-12:
                continue
            n, base = unit(v), self.vertices[0]
            a = [dot(sub(p, base), n) for p in self.vertices]
            b = [dot(sub(p, base), n) for p in other.vertices]
            if max(a) <= min(b) + EPS or max(b) <= min(a) + EPS:
                return True
        return False

    def classify(self, p, half):
        # Separating axes of a box and a convex polyhedron. Face contact adds zero volume.
        if disjoint(self.bounds, [(x-h, x+h) for x, h in zip(p, half)]):
            return "outside"
        full = True
        for base, n in self.planes:
            r = sum(abs(x) * h for x, h in zip(n, half))
            d = dot(sub(p, base), n)
            if d >= r - EPS:
                return "outside"
            if d + r > EPS:
                full = False
        if full:
            return "inside"
        for base, n, low, high in self.extra_axes:
            r = sum(abs(x) * h for x, h in zip(n, half))
            d = dot(sub(p, base), n)
            if d - r >= high - EPS or d + r <= low + EPS:
                return "outside"
        return "partial"


def domains(spec):
    require(isinstance(spec, list) and 1 <= len(spec) <= 32, "需 1 至 32 个明确地质域")
    bodies = {}
    for item in spec:
        body = Body(item)
        require(body.id.casefold() not in {x.casefold() for x in bodies}, "域号重复 " + body.id)
        for other in bodies.values():
            require(body.separate(other), f"{other.id} 与 {body.id} 地质域重叠")
        bodies[body.id] = body
    return bodies


@dataclass(frozen=True)
class Sample:
    id: str
    hole: str
    domain: str
    start: float
    end: float
    point: tuple
    grade: float
    parts: tuple


def weighted_grade(values, weights):
    """Positive weights. Preserve constant fields and keep the estimate inside its support."""
    used = [(g, w) for g, w in zip(values, weights, strict=True) if w > 0]
    lo, hi = min(g for g, _ in used), max(g for g, _ in used)
    if lo == hi:
        return lo
    # Centre on the minimum. No cancellation in the weighted increments.
    inc = math.fsum((g - lo) * w for g, w in used)
    grade = lo + inc / math.fsum(w for _, w in used)
    return max(lo, min(hi, grade))


def composite(tracks, assays, size):
    samples, gaps = [], []
    step = Decimal(str(size))
    # Re-start a composite at each actual gap, blank grade, or geological contact.
    for hole, track in tracks.items():
        current = []

        def flush():
            if not current:
                return
            domain = current[0]["domain"]
            a = Decimal(str(current[0]["start"]))
            end = Decimal(str(current[-1]["end"]))
            i = 0
            while a + step <= end:
                b = a + step
                pieces = []
                while i < len(current):
                    row = current[i]
                    left, right = Decimal(str(row["start"])), Decimal(str(row["end"]))
                    if left >= b:
                        break
                    span = min(right, b) - max(left, a)
                    if span > 0:
                        pieces.append((row["line"], float(span), row["grade"]))
                    if right > b:
                        break
                    i += 1
                require(math.isclose(math.fsum(p[1] for p in pieces), size, rel_tol=1e-12),
                        hole + " 组合长度不闭合")
                grade = weighted_grade((g for _, _, g in pieces), (d for _, d, _ in pieces))
                samples.append(Sample(f"C{len(samples)+1:06}", hole, domain, float(a), float(b),
                                      track.at(float((a+b)/2)), grade, tuple(pieces)))
                require(len(samples) <= LIMIT, f"超过 {LIMIT} 个组合样")
                a = b
            if a < end:
                gaps.append((hole, float(a), float(end), "短尾未组合", domain, ""))
            current.clear()

        cursor = 0.
        for r in assays.get(hole, []):
            a, b, d = r["start"], r["end"], r["domain"]
            if a > cursor or r["grade"] is None or (current and d != current[-1]["domain"]):
                flush()
            if a > cursor:
                gaps.append((hole, cursor, a, "无样段记录", "", ""))
            if r["grade"] is None:
                gaps.append((hole, a, b, "品位空白", d, r["line"]))
            else:
                current.append(r)
            cursor = b
        flush()
        if cursor < track.md[-1]:
            gaps.append((hole, cursor, track.md[-1], "无样段记录", "", ""))
    return samples, gaps


def surrounded(p, neighbours):
    """Strict interior of the 3D convex hull. No volume or a supporting plane => abstain.

    If all vectors from p lie in one closed half-space, a bounding plane can
    rotate to contain two independent vectors. Test every such normal.
    """
    vec = [sub(s.point, p) for _, s in neighbours]
    independent = False
    for a, b in itertools.combinations(vec, 2):
        normal = cross(a, b)
        if math.hypot(*normal) <= 1e-13 * math.hypot(*a) * math.hypot(*b):
            continue
        independent = True
        n = unit(normal)
        if not any(dot(v, n) > EPS for v in vec) or not any(dot(v, n) < -EPS for v in vec):
            return False
    return independent


class Search:
    def __init__(self, samples, settings):
        self.opt = settings
        self.scale = (settings["radius_m"], settings["radius_m"],
                      min(settings["radius_m"], settings["max_vertical_m"]))
        self.bins = defaultdict(list)
        self.comparisons = 0
        for s in samples:
            self.bins[(s.domain, self.cell(s.point))].append(s)

    def cell(self, p):
        return tuple(math.floor(v / h) for v, h in zip(p, self.scale))

    def estimate(self, domain, p, held_out=None):
        opts = self.opt
        candidates = []
        for cell in itertools.product(*(range(i-1, i+2) for i in self.cell(p))):
            group = self.bins.get((domain, cell), ())
            self.comparisons += len(group)
            require(self.comparisons <= 40_000_000, "局部搜索量过大，请按独立地质域分批并保留全部支持样")
            for s in group:
                # Held-out hole removed BEFORE any ranking, caps, convex-hull or weighting.
                if s.hole == held_out or abs(s.point[2] - p[2]) > opts["max_vertical_m"]:
                    continue
                r = math.dist(s.point, p)
                if r <= opts["radius_m"]:
                    candidates.append((r, s))
        chosen, holes = [], Counter()
        for distance, s in sorted(candidates, key=lambda x: (x[0], x[1].hole, x[1].start)):
            if holes[s.hole] < opts["per_hole"]:
                holes[s.hole] += 1
                chosen.append((distance, s))
                if len(chosen) == opts["max_neighbors"]:
                    break
        result = dict(n=len(chosen), holes=len(holes), grade=None, used=[],
                      near=chosen[0][0] if chosen else None, far=chosen[-1][0] if chosen else None)
        if len(holes) < opts["min_holes"] or len(chosen) < 4:
            return dict(result, reason="搜索内孔数或样数不足")
        if not surrounded(p, chosen):
            return dict(result, reason="未被入选样点三维凸包严格包围")
        nearest = chosen[0][0]
        if nearest <= EPS:
            # A coincident pair across different holes can be a duplicate measurement.
            if held_out is not None or chosen[1][0] <= EPS:
                return dict(result, reason="同位样需复核")
            weights = [1.] + [0.] * (len(chosen)-1)
            reason = "单一样点同位"
        else:
            raw = [(nearest / d) ** opts["power"] for d, _ in chosen]
            total = math.fsum(raw)
            weights = [w / total for w in raw]
            reason = "IDW"
        grade = weighted_grade((s.grade for _, s in chosen), weights)
        if 0 < grade < 1e-15:
            return dict(result, reason="估值低于设计表数值精度")
        result["used"] = [(s.id, s.hole, d, w) for (d, s), w in zip(chosen, weights)]
        return dict(result, grade=min(100., grade), reason=reason)


def read_grid(spec):
    keys(spec, "origin size count", "grid")
    origin = vector(spec["origin"], "网格西南下角")
    size = vector(spec["size"], "块尺寸", low=.001)
    n = spec["count"]
    require(isinstance(n, list) and len(n) == 3, "网格数量按东、北、高给三个整数")
    counts = tuple(count(x, "网格数量", 1, LIMIT) for x in n)
    require(math.prod(counts) <= LIMIT, f"试算限 {LIMIT} 个候选块")
    axes = []
    for a, h, m in zip(origin, size, counts):
        lo, step = Decimal(str(a)), Decimal(str(h))
        centres = []
        for j in range(2*m+1):
            val = num(lo + step*j/2, "网格坐标")
            if j % 2:
                centres.append(val)
        axes.append(centres)
    return axes, size


def read_search(spec):
    keys(spec, "power radius_m max_vertical_m min_holes per_hole max_neighbors", "search")
    return dict(power=num(spec["power"], "power", .1, 8),
                radius_m=num(spec["radius_m"], "radius_m", .001, 1e6),
                max_vertical_m=num(spec["max_vertical_m"], "max_vertical_m", .001, 1e6),
                min_holes=count(spec["min_holes"], "min_holes", 3, 32),
                per_hole=count(spec["per_hole"], "per_hole", 1, 32),
                max_neighbors=count(spec["max_neighbors"], "max_neighbors",
                                    max(spec["min_holes"], 4), 32))


def read_evidence(spec):
    keys(spec, "project crs z_datum component grade_basis model_date source grid_source search_source survey_source",
         "evidence")
    return {k: label(v, "evidence." + k) for k, v in spec.items()}


def read_method(spec):
    keys(spec, "method max_angle_deg", "trajectory")
    require(spec["method"] in ("minimum_curvature", "tangent"), "明确最小曲率或前站切线法")
    return spec["method"], num(spec["max_angle_deg"], "站间转角上限", .001, 90)


def check(path):
    """Return public diagnostics and an internal prepared model. Bad inputs never reach export."""
    path = Path(path).resolve()
    sources, errors, notices = {}, [], []
    report = dict(schema=VERSION, sources=sources, errors=errors, notices=notices,
                  script_sha256=sha(Path(__file__).read_bytes()))

    def attempt(name, fn):
        try:
            return fn()
        except (ValueError, OSError, csv.Error, ArithmeticError, RecursionError) as exc:
            errors.append(name + " " + str(exc))
            return None

    config = attempt("配置读取", lambda: json.loads(read_source(path, "config", sources).decode("utf-8-sig"),
                                               object_pairs_hook=unique_keys, parse_float=Decimal,
                                               parse_constant=lambda x: num(float(x), "JSON")))
    if not isinstance(config, dict):
        return report | {"errors": errors or ["配置必须为 JSON 对象"]}, None
    attempt("配置", lambda: keys(config, "schema units evidence files domains trajectory grid composite_m search",
                               "顶层字段"))
    if config.get("schema") != VERSION:
        errors.append("schema 需要 " + VERSION)
    if config.get("units") != UNITS:
        errors.append("请确认测深、方位、倾角和单位 " + str(UNITS))
    ev = attempt("依据", lambda: read_evidence(config.get("evidence")))
    method = attempt("轨迹", lambda: read_method(config.get("trajectory")))
    bodies = attempt("圈定", lambda: domains(config.get("domains")))
    grid = attempt("网格", lambda: read_grid(config.get("grid")))
    size = attempt("组合长度", lambda: num(config.get("composite_m"), "composite_m", .001, 1e5))
    opt = attempt("搜索", lambda: read_search(config.get("search")))
    files = config.get("files")
    attempt("CSV", lambda: keys(files, "collar survey assay", "files"))
    tables = {}
    for role in FIELDS:
        spec = files.get(role) if isinstance(files, dict) else None
        tables[role] = attempt(role, lambda: table(path.parent, role, spec, sources))
    if len({s["name"].casefold() for s in sources.values()}) != len(sources):
        errors.append("配置与各输入表须分别给出")
    collars, seen, locs = {}, set(), set()
    for row in tables["collar"] or ():
        h = row["hole"]
        xyz = (row["e"], row["n"], row["z"])
        if h.casefold() in seen or xyz in locs:
            errors.append(f"孔口第 {row['line']} 行孔号或位置重复 {h}")
        seen.add(h.casefold())
        locs.add(xyz)
        collars[h] = row
    report["holes"] = len(collars)
    report["evidence"] = ev
    surveys, assays = defaultdict(list), defaultdict(list)
    for role, grouped in (("survey", surveys), ("assay", assays)):
        for row in tables[role] or ():
            h = row["hole"]
            loc = f"{role} 第 {row['line']} 行 {h}"
            if collars:
                if h not in collars:
                    errors.append(loc + " 找不到孔口")
                elif row["md" if role == "survey" else "end"] > collars[h]["end"]:
                    errors.append(loc + " 越过终孔")
            if role == "assay" and bodies and row["domain"] not in bodies:
                errors.append(loc + " 找不到明确地质域 " + row["domain"])
            grouped[h].append(row)
    tracks = {}
    for h, row in collars.items():
        if method and tables["survey"]:
            t = attempt("轨迹", lambda: Track(row, surveys[h], *method))
            if t:
                tracks[h] = t
        if not assays[h]:
            notices.append(h + " 无化验段")
    report["tracks"] = len(tracks)
    for h, rows in assays.items():
        rows.sort(key=lambda r: r["start"])
        prev = 0.
        for row in rows:
            a, b, d = row["start"], row["end"], row["domain"]
            loc = f"化验第 {row['line']} 行 {h}"
            if a < prev:
                errors.append(loc + " 样段重叠")
            prev = b
            if h in tracks and bodies and d in bodies and b <= tracks[h].md[-1]:
                if not tracks[h].in_body(a, b, bodies[d]):
                    errors.append(f"{loc} 样段超出 {d} 或中点落在接触面，请复核分段")
    if errors:
        return report, None
    result = attempt("组合", lambda: composite(tracks, assays, size))
    if not result:
        return report, None
    samples, gaps = result
    report.update(composites=len(samples), gap_records=len(gaps), composite_m=size,
                  omitted_m=math.fsum(r[2]-r[1] for r in gaps), search=opt,
                  grid=dict(origin=list(map(float, config["grid"]["origin"])), size=grid[1],
                            count=config["grid"]["count"]), trajectory=method[0],
                  max_angle_deg=method[1])
    if gaps:
        notices.append("存在无记录、空白品位或短尾区间，见未组合段清单")
    if not samples:
        errors.append("无可用完整组合样")
    locations = set()
    for s in samples:
        key = tuple(round(q, 6) for q in s.point)
        if key in locations or not bodies[s.domain].contains(s.point, -EPS):
            errors.append(s.id + " 重复同位或位于边界，请复核孔位、测段和域")
        locations.add(key)
    for name in bodies:
        if len({s.hole for s in samples if s.domain == name}) < opt["min_holes"]:
            notices.append(name + " 可用孔数不足，整域将缺估")
    if errors:
        return report, None
    return report, (tracks, samples, gaps, grid, bodies, opt)


def new_csv(stack, out, name, head):
    stream = stack.enter_context((out / (name + ".csv")).open("x", encoding="utf-8-sig", newline=""))
    writer = csv.writer(stream)
    writer.writerow(head)
    return writer.writerow


def dxf_header(stream):
    def emit(*items):
        for item in items:
            stream.write(str(item) + "\n")

    layers = dict(DRILL_PATH=3, DRILL_COLLAR=1, COMPOSITE=5, ORE_CENTRE=2,
                  WASTE_CENTRE=8, NO_ESTIMATE=6, PARTIAL=4)
    emit(0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009", 0, "ENDSEC",
         0, "SECTION", 2, "TABLES", 0, "TABLE", 2, "LTYPE", 70, 1,
         0, "LTYPE", 2, "CONTINUOUS", 70, 0, 3, "Solid line", 72, 65, 73, 0, 40, 0,
         0, "ENDTAB", 0, "TABLE", 2, "LAYER", 70, len(layers)+1,
         0, "LAYER", 2, "0", 70, 0, 62, 7, 6, "CONTINUOUS")
    for layer, color in layers.items():
        emit(0, "LAYER", 2, layer, 70, 0, 62, color, 6, "CONTINUOUS")
    emit(0, "ENDTAB", 0, "ENDSEC", 0, "SECTION", 2, "BLOCKS", 0, "ENDSEC",
         0, "SECTION", 2, "ENTITIES")
    return emit


def dxf_point(emit, layer, p, vertex=False):
    emit(0, "VERTEX" if vertex else "POINT", 8, layer, 10, p[0], 20, p[1], 30, p[2])
    if vertex:
        emit(70, 32)


def export_logs(stack, out, tracks, samples, gaps, emit):
    write = new_csv(stack, out, "孔迹测站",
                    ["孔号", "测斜行", "测深m", "方位°", "倾角°", "东m", "北m", "高程m", "垂深m", "至次站转角°"])
    for h, t in tracks.items():
        for i, (rec, p) in enumerate(zip(t.rows, t.xyz)):
            bend = t.legs[i][-1] if i < len(t.legs) else None
            write([h, rec["line"], rec["md"], rec["azimuth"], rec["dip"], *p, t.xyz[0][2]-p[2], bend])
        dxf_point(emit, "DRILL_COLLAR", t.xyz[0])
        emit(0, "POLYLINE", 8, "DRILL_PATH", 66, 1, 70, 8, 10, 0, 20, 0, 30, 0)
        for p in t.preview():
            dxf_point(emit, "DRILL_PATH", p, True)
        emit(0, "SEQEND", 8, "DRILL_PATH")
    write = new_csv(stack, out, "组合样", ["样号", "孔号", "域", "从MD_m", "至MD_m",
                                       "中点东m", "中点北m", "中点标高m", "中点垂深m", "组合品位%"])
    pieces = new_csv(stack, out, "组合明细", ["样号", "孔号", "化验行", "贡献长度m", "原品位%"])
    for s in samples:
        write([s.id, s.hole, s.domain, s.start, s.end, *s.point, tracks[s.hole].xyz[0][2]-s.point[2], s.grade])
        for row, span, grade in s.parts:
            pieces([s.id, s.hole, row, span, grade])
        dxf_point(emit, "COMPOSITE", s.point)
    write = new_csv(stack, out, "未组合段", ["孔号", "从MD_m", "至MD_m", "原因", "域", "化验行"])
    for gap in gaps:
        write(gap)


def validation_stats(rows):
    valid = [(s.grade, g) for s, g in rows if g is not None]
    n = len(valid)
    missing = len(rows) - n
    diffs = [pred - truth for truth, pred in valid]
    return dict(targets=len(rows), predicted=n, omitted=missing,
                coverage=n / len(rows) if rows else None,
                predicted_holes=len({s.hole for s, g in rows if g is not None}),
                mean_error_pp=math.fsum(diffs) / n if n else None,
                mae_pp=math.fsum(map(abs, diffs)) / n if n else None,
                rmse_pp=math.sqrt(math.fsum(d*d for d in diffs) / n) if n else None)


def validate(stack, out, search, samples, bodies, weights):
    write = new_csv(stack, out, "整孔留验",
                    ["样号", "留出孔", "域", "实测组合%", "预测%", "预测减实测_百分点", "状态", "候选样", "候选孔",
                     "最近m", "最远m"])
    results = []
    for s in samples:
        r = search.estimate(s.domain, s.point, s.hole)
        g = r["grade"]
        write([s.id, s.hole, s.domain, s.grade, g, None if g is None else g - s.grade,
               r["reason"], r["n"], r["holes"], r["near"], r["far"]])
        for used in r["used"]:
            weights(["留验", s.id, *used])
        results.append((s, g))
    return dict(overall=validation_stats(results),
                by_domain={k: validation_stats([(s, g) for s, g in results if s.domain == k]) for k in bodies})


def export_blocks(stack, out, search, grid, bodies, emit, weights):
    from design_inputs import TABLES, headers

    fields = [k.split(".")[-1] for k in TABLES["矿岩块段"]]
    write = new_csv(stack, out, "矿岩块段", headers("矿岩块段"))
    head = ["块号", "块心东m", "块心北m", "块心标高m", "相交域", "状态",
            "搜索结果", "候选样", "候选孔", "最近m", "最远m", "品位%"]
    audit = new_csv(stack, out, "网格核对", head)
    excluded = new_csv(stack, out, "未估块", head)
    axes, size = grid
    half = mul(.5, size)
    unit_volume = math.prod(size)
    totals, reasons = Counter(), Counter()
    by_domain = {k: Counter() for k in bodies}
    rows = []
    for iz, z in enumerate(axes[2], 1):
        for iy, y in enumerate(axes[1], 1):
            for ix, x in enumerate(axes[0], 1):
                p = (x, y, z)
                bid = f"D{ix:05}-{iy:05}-{iz:05}"
                hit = {key: body.classify(p, half) for key, body in bodies.items()}
                inside = [k for k, v in hit.items() if v == "inside"]
                touch = [k for k, v in hit.items() if v == "partial"]
                require(len(inside) <= 1 and not (inside and touch), bid + " 体域判别不唯一")
                result = {}
                if inside:
                    key = inside[0]
                    body = bodies[key]
                    result = search.estimate(key, p)
                    if result["grade"] is not None:
                        status = "estimated"
                        block = dict(id=bid, x=x, y=y, z=z, dx=size[0], dy=size[1], dz=size[2],
                                     material=body.material, grade_pct=result["grade"],
                                     density=body.density, category=body.category)
                        rows.append(block)
                        write([len(rows)] + [block[f] for f in fields])
                        for used in result["used"]:
                            weights(["块心", bid, *used])
                        dxf_point(emit, body.material.upper() + "_CENTRE", p)
                    else:
                        status = "unestimated"
                        dxf_point(emit, "NO_ESTIMATE", p)
                    by_domain[key][status] += 1
                    reasons[result["reason"]] += 1
                elif touch:
                    status = "partial"
                    dxf_point(emit, "PARTIAL", p)
                    for key in touch:
                        by_domain[key][status] += 1
                else:
                    status = "outside"
                totals[status] += 1
                rec = [bid, *p, "、".join(inside + touch), status,
                       *(result.get(t) for t in ("reason", "n", "holes", "near", "far", "grade"))]
                audit(rec)
                if status != "estimated":
                    excluded(rec)
    full = totals["estimated"] + totals["unestimated"]
    metrics = dict(grid_blocks=sum(totals.values()), whole_domain_blocks=full,
                   estimated=totals["estimated"], unestimated=totals["unestimated"],
                   partial=totals["partial"], outside=totals["outside"],
                   whole_block_coverage=totals["estimated"]/full if full else None,
                   reasons=dict(reasons), by_domain={})
    for name, body in bodies.items():
        tally = by_domain[name]
        total = tally["estimated"] + tally["unestimated"]
        v = tally["estimated"] * unit_volume
        metrics["by_domain"][name] = dict(material=body.material, density=body.density,
            source=body.source, category=body.category, body_m3=body.volume, estimated_m3=v,
            body_volume_coverage=v / body.volume, whole_blocks=total, estimated=tally["estimated"],
            unestimated=tally["unestimated"], partial=tally["partial"],
            whole_block_coverage=tally["estimated"] / total if total else None)
    for mat in ("ore", "waste"):
        group = [b for b in rows if b["material"] == mat]
        t = math.fsum(b["density"] * unit_volume for b in group)
        g = math.fsum(b["density"] * unit_volume * b["grade_pct"] for b in group)
        metrics[mat] = dict(blocks=len(group), tonnes=t, mean_pct=g/t if t else None)
    return metrics


def build(path, out):
    destination = Path(out)
    require(not destination.exists() and not destination.is_symlink(), "需全新输出目录")
    report, data = check(path)
    require(data is not None, "预检失败\n" + "\n".join(report["errors"][:30]))
    tracks, samples, gaps, grid, bodies, opt = data
    search = Search(samples, opt)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix="drill-") as stage:
        folder = Path(stage) / "result"
        folder.mkdir()
        with ExitStack() as stack:
            emit = dxf_header(stack.enter_context((folder / "钻孔与块心.dxf").open(
                "x", encoding="ascii", newline="\r\n")))
            export_logs(stack, folder, tracks, samples, gaps, emit)
            weights = new_csv(stack, folder, "估值权重",
                              ["类型", "目标号", "组合样号", "来源孔", "三维距离m", "权重"])
            report["validation"] = validate(stack, folder, search, samples, bodies, weights)
            report["metrics"] = export_blocks(stack, folder, search, grid, bodies, emit, weights)
            emit(0, "ENDSEC", 0, "EOF")
        met = report["metrics"]
        for key, value in report["validation"]["by_domain"].items():
            if not value["predicted"]:
                report["notices"].append(key + " 无有效留孔预测，误差指标不可用")
            elif value["omitted"]:
                report["notices"].append(
                    f"{key} 留验仅可预测 {value['predicted']}/{value['targets']} 样，误差只适用于覆盖部分")
        if met["partial"] or met["unestimated"] or any(
                m["body_volume_coverage"] < 1 - 1e-9 for m in met["by_domain"].values()):
            report["notices"].append("给定地质域未完整覆盖，请查未估块与网格边界")
        if not met["ore"]["blocks"]:
            report["notices"].append("无已估矿块，块表不可用于后续设计")
        report["limitations"] = [
            "仅按给定地质解释作块心点估值试算，未作块体体积积分、资源分类、储量核定或安全设计。",
            "物料、类别与密度取自配置。约束外、部分块及未估块均不计入块表，不将缺测按零处理。",
            "整孔留验仅核对给定地质域与既定搜索参数下的组合品位，不验证建域、类别、参数选择或整块均值。",
            "留验误差按可预测组合样等权，单位为百分点。低覆盖率时误差不能代表全域。",
            "汇总是本次试算结果，严禁作为独立地质报告对表依据。DXF 按米核对。",
        ]
        report["files"] = {p.name: dict(bytes=p.stat().st_size, sha256=sha(p.read_bytes()))
                           for p in sorted(folder.iterdir())}
        (folder / "model.json").write_text(json.dumps(report, ensure_ascii=False,
                                                     indent=2, allow_nan=False), encoding="utf-8")
        require(not destination.exists() and not destination.is_symlink(), "输出目录已被占用")
        folder.rename(destination)
    return report


def main():
    parser = argparse.ArgumentParser(description="在给定地质域内试算钻孔组合样与块心品位")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "build"):
        p = commands.add_parser(name)
        p.add_argument("config", type=Path)
        if name == "build":
            p.add_argument("out", type=Path, help="全新输出目录")
    args = parser.parse_args()
    try:
        if args.command == "check":
            report, _ = check(args.config)
            print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
            return int(bool(report["errors"]))
        report = build(args.config, args.out)
        m = report["metrics"]
        print(json.dumps(dict(output=str(args.out), estimated=m["estimated"], partial=m["partial"],
                              unestimated=m["unestimated"], outside=m["outside"],
                              notices=report["notices"]), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, ArithmeticError, csv.Error, ImportError) as exc:
        print(f"未输出 {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

