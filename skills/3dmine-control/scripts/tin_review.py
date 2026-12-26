"""Offline verification of triangular DXF terrain and shells. Standard library only."""
import argparse
import csv
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction as Q
from itertools import chain
from pathlib import Path


# Input and extraction ---------------------------------------------------------
def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(s):
    """Preserve input decimals, including the low digits of large coordinates."""
    s = str(s).strip()
    m = re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE]([+-]?\d{1,3}))?', s, re.ASCII)
    require(len(s) <= 48 and m and abs(int(m[1] or '0')) <= 60,
            f'无效数值或超出十进制输入限度 {s[:50]!r}')
    q = Q(s)
    require(abs(q) <= 10**9 and (q == 0 or abs(q) >= Q(1, 10**30)),
            f'坐标/数值超限 {s}')
    return q


def integer(s):
    require(re.fullmatch(r'[+-]?\d{1,10}', s, re.ASCII), f'应为整数 {s[:30]!r}')
    return int(s)


def dxf_records(path, meta):
    """Group ASCII DXF tags. Decode only layer names, avoiding unrelated text."""
    digest = hashlib.sha256()
    with Path(path).open('rb') as fp:
        current = None
        line = 1
        while True:
            a, b = fp.readline(), fp.readline()
            if not a:
                break
            digest.update(a)
            digest.update(b)
            if line == 1:
                a = a.removeprefix(b'\xef\xbb\xbf')
            require(b and b'\0' not in a and b'\0' not in b,
                    f'非文本 DXF 或组码截断，行 {line}')
            try:
                k = int(a)
            except ValueError:
                raise ValueError(f'无效 DXF 组码，行 {line}') from None
            v = b.strip().decode('latin-1')
            if k == 0:
                if current is not None:
                    yield current
                current = (v.upper(), line, [])
            elif k != 999:
                require(current is not None, f'DXF 缺少起始实体，行 {line}')
                current[2].append((k, v))
            line += 2
        if current is not None:
            yield current
    meta['sha256'] = digest.hexdigest()


def entities(path, meta):
    section = None
    seen = eof = False
    for kind, line, pairs in dxf_records(path, meta):
        require(not eof, f'EOF 后仍有数据，行 {line}')
        if kind == 'SECTION':
            require(not section and pairs and pairs[0][0] == 2, f'分段损坏，行 {line}')
            section = pairs[0][1].upper()
            if section == 'ENTITIES':
                require(not seen, '出现多个 ENTITIES 段')
                seen = True
            elif section == 'HEADER':
                for (k, name), (key, value) in zip(pairs, pairs[1:]):
                    if k == 9 and name in ('$INSUNITS', '$DWGCODEPAGE', '$ACADVER'):
                        require(name not in meta, f'重复字段 {name}')
                        meta[name] = integer(value) if name == '$INSUNITS' else value
        elif kind == 'ENDSEC':
            require(section and not pairs, f'分段结束标志损坏，行 {line}')
            section = None
        elif kind == 'EOF':
            require(not section and not pairs, f'EOF 无效，行 {line}')
            eof = True
        elif section == 'ENTITIES':
            yield Entity(kind, line, pairs)
        elif not section:
            raise ValueError(f'分段外出现实体，行 {line}')
    require(seen and eof, '缺少 ENTITIES 或 EOF')


class Entity:
    def __init__(self, kind, line, pairs):
        self.kind, self.line, self.pairs = kind, line, pairs
        self.tags = defaultdict(list)
        for k, value in pairs:
            self.tags[k].append(value)

    def get(self, k, default=None):
        vals = self.tags.get(k, ())
        require(len(vals) <= 1, f'第 {self.line} 行实体中组码 {k} 重复')
        require(vals or default is not None, f'第 {self.line} 行实体缺组码 {k}')
        return vals[0] if vals else default

    def flag(self, k=70, default='0'):
        return integer(self.get(k, default))

    def xyz(self, i=0):
        return tuple(number(self.get(k+i)) for k in (10, 20, 30))

    def layer(self, meta):
        raw = self.get(8, '0').encode('latin-1')
        cp = meta.get('$DWGCODEPAGE', '').upper().replace('ANSI_', 'cp')
        ver = meta.get('$ACADVER', '')
        codec = 'utf-8' if ver >= 'AC1021' or not cp else cp
        try:
            return raw.decode(codec)
        except (LookupError, UnicodeError):
            require(raw.isascii(), f'第 {self.line} 行图层编码不明')
            return raw.decode('ascii')

    def check(self):
        require(not self.flag(67) and self.get(410, 'Model').lower() == 'model',
                f'选中了图纸空间对象，行 {self.line}')
        require(all(number(self.get(k, v)) == int(v) for k, v in
                    ((210, '0'), (220, '0'), (230, '1'), (39, '0'))),
                f'仅支持默认法向和零厚度，行 {self.line}')


def groups(path, meta):
    it = entities(path, meta)
    for e in it:
        require(e.kind not in ('VERTEX', 'SEQEND'), f'孤立的 {e.kind}，行 {e.line}')
        children = []
        if e.kind == 'POLYLINE' or e.kind == 'INSERT' and e.flag(66):
            expected = 'VERTEX' if e.kind == 'POLYLINE' else 'ATTRIB'
            for child in it:
                if child.kind == 'SEQEND':
                    break
                require(child.kind == expected, f'不完整的 {e.kind}，行 {e.line}')
                children.append(child)
            else:
                raise ValueError(f'缺 SEQEND，行 {e.line}')
        yield e, children


def polyface(e, children):
    require(e.flag() == 64, f'仅支持普通 POLYFACE，行 {e.line}')
    points, refs = [], []
    for v in children:
        v.check()
        if v.flag() == 192:
            require(not refs and not any(k in v.tags for k in (71, 72, 73, 74)),
                    f'POLYFACE 顶点顺序或索引有误，行 {v.line}')
            points.append(v.xyz())
        elif v.flag() == 128:
            idx = [abs(v.flag(k)) for k in (71, 72, 73, 74)]
            require(not idx[3] or idx[3] == idx[2], f'不拆分四边面，行 {v.line}')
            require(all(1 <= i <= len(points) for i in idx[:3]),
                    f'POLYFACE 索引越界，行 {v.line}')
            refs.append((v.line, tuple(points[i-1] for i in idx[:3])))
        else:
            raise ValueError(f'无效 POLYFACE 顶点标志，行 {v.line}')
    require(refs and e.flag(71, str(len(points))) == len(points)
            and e.flag(72, str(len(refs))) == len(refs),
            f'POLYFACE 点面计数不符或无面，行 {e.line}')
    return refs


def boundary_ring(e, children):
    flags = e.flag()
    require(flags in ((1, 129) if e.kind == 'LWPOLYLINE' else (1, 9, 129, 137)),
            f'要求闭合直线段边界，行 {e.line}')
    require(all(number(s) == 0 for v in [e, *children]
                for k in (40, 41, 42, 43) for s in v.tags.get(k, [])),
            '不支持圆弧或有宽度的边界')
    if e.kind == 'LWPOLYLINE':
        coords = [(k, number(s)) for k, s in e.pairs if k in (10, 20)]
        require([k for k, x in coords] == [10, 20] * e.flag(90), '轻量多段线坐标不完整')
        pts = [(x, y) for (_, x), (_, y) in zip(coords[::2], coords[1::2])]
    else:
        pts = []
        for v in children:
            v.check()
            require(v.flag() == (32 if flags & 8 else 0), f'边界顶点类型错误，行 {v.line}')
            pts.append((number(v.get(10)), number(v.get(20))))
    if pts and pts[0] == pts[-1]:
        pts.pop()
    require(3 <= len(pts) and len(set(pts)) == len(pts), '边界点不足或有复点')
    pts = ccw(pts)
    require(all(orient(a, b, p) > 0 for a, b in edges(pts)
                for p in pts if p != a and p != b), '边界须严格凸，无共线点、自交或凹角')
    return pts


def read_dxf(path, layer=None, boundary=False):
    meta = {'path': str(Path(path).resolve())}
    data, ignored, layers = [], Counter(), set()
    for e, children in groups(path, meta):
        name = e.layer(meta)
        typ = e.kind
        if typ == 'POLYLINE' and e.flag() & 64:
            typ = 'POLYFACE'
        if layer is not None and layer != name:
            ignored[f'{name}/{typ}'] += 1
            continue
        e.check()
        if boundary and typ in ('POLYLINE', 'LWPOLYLINE'):
            data.append(boundary_ring(e, children))
        elif not boundary and typ == 'POLYFACE':
            data.extend(polyface(e, children))
        elif not boundary and typ == '3DFACE':
            tri = tuple(e.xyz(i) for i in range(3))
            if any(k in e.tags for k in (13, 23, 33)):
                require(e.xyz(3) == tri[2], f'不拆分四边面，行 {e.line}')
            data.append((e.line, tri))
        elif typ in ('POINT', 'TEXT', 'MTEXT', 'LINE', 'ARC', 'CIRCLE', 'LWPOLYLINE') or (
                not boundary and typ == 'POLYLINE' and not e.flag() & 16):
            ignored[f'{name}/{typ}'] += 1
            continue
        else:
            raise ValueError(f'第 {e.line} 行有不支持的 {typ}，请单独导出所需数据或选择图层')
        layers.add(name)
    require(len(layers) <= 1, f'多个候选图层，请明确选择 {sorted(layers)}')
    require(data, f'未找到所选类型或图层 {layer!r} 的对象')
    require(not boundary or len(data) == 1, '边界必须只有一条闭合折线')
    meta.update(layer=next(iter(layers)), ignored=dict(ignored))
    if boundary:
        return meta, data[0]
    return meta, [n for n, t in data], [t for n, t in data]


# Exact geometry --------------------------------------------------------------
def edges(poly):
    return zip(poly, poly[1:] + poly[:1])


def orient(a, b, c):
    return (b[0]-a[0]) * (c[1]-a[1]) - (b[1]-a[1]) * (c[0]-a[0])


def area2(poly):
    return sum(orient(poly[0], b, c) for b, c in zip(poly[1:], poly[2:]))


def ccw(poly):
    return poly[::-1] if area2(poly) < 0 else poly


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def normal(t):
    u, v = sub(t[1], t[0]), sub(t[2], t[0])
    return (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])


def z_at(t, p):
    a, b, c = t
    return (a[2] + ((b[2]-a[2]) * orient(a, p, c)
                     + (c[2]-a[2]) * orient(a, b, p)) / orient(a, b, c))


def blend(a, b, s, t):
    return tuple(x + (y-x)*s/(s-t) for x, y in zip(a, b))


def clip(poly, side):
    """Closed half-plane. Crossing on an existing vertex produces one point."""
    out = []
    for a, b in edges(poly):
        s, t = side(a), side(b)
        if s >= 0:
            out.append(a)
        if s*t < 0:
            out.append(blend(a, b, s, t))
    return out


def intersect(poly, mask):
    for a, b in edges(mask):
        poly = clip(poly, lambda p: orient(a, b, p))
        if len(poly) < 3:
            return []
    return poly if area2(poly) > 0 else []


def candidates(first, second=None, dim=2, strict=False):
    """Sweep AABBs. Retain touching boxes in QA, skip them during integration."""
    boxes = []
    for src, mesh in enumerate((first,) if second is None else (first, second)):
        for i, tri in enumerate(mesh):
            if not tri:
                continue
            lo = tuple(map(min, *tri))[:dim]
            hi = tuple(map(max, *tri))[:dim]
            boxes.append((lo[0], hi[0], lo[1:], hi[1:], src, i))
    active = []
    for box in sorted(boxes):
        x, right, lo, hi, src, i = box
        active = [prev for prev in active if prev[1] >= x and (not strict or prev[1] > x)]
        for _, _, low, high, other, j in active:
            if second is not None and src == other:
                continue
            if strict:
                valid = all(a < d and c < b for a, b, c, d in zip(lo, hi, low, high))
            else:
                valid = all(a <= d and c <= b for a, b, c, d in zip(lo, hi, low, high))
            if valid:
                yield (j, i) if src else (i, j)
        active.append(box)


def planar_conflict(t, u):
    """CCW convex triangles. Return positive-area overlaps or nonconforming contacts."""
    touch = False
    # Exact separating axes, then collinear segment contacts on a supporting line.
    for left, right in ((t, u), (u, t)):
        for a, b in edges(left):
            d = [orient(a, b, p) for p in right]
            far = max(d)
            if far < 0:
                return None
            if not far:
                touch = True
                line = [p for p, value in zip(right, d) if not value]
                if (any(min(a, b) < p < max(a, b) for p in line) or
                        any(min(line) < p < max(line) for p in (a, b))):
                    return 't_junction'
    return None if touch else 'overlap'


def drop(p, axis):
    return p[:axis]+p[axis+1:]


def shell_conflict(t, u, n, m):
    # Intersections may consist only of a shared vertex or a full shared edge.
    shared = set(t) & set(u)
    du = [dot(n, sub(p, t[0])) for p in u]
    dt = [dot(m, sub(p, u[0])) for p in t]
    if any(min(d) > 0 or max(d) < 0 for d in (du, dt)):
        return False
    if not any(du):
        k = max(range(3), key=lambda i: abs(n[i]))
        return bool(planar_conflict(*(ccw([drop(p, k) for p in tri]) for tri in (t, u))))
    if len(shared) == 2:
        return False
    for left, right, norm, heights in ((t, u, m, dt), (u, t, n, du)):
        k = max(range(3), key=lambda i: abs(norm[i]))
        plane = ccw([drop(p, k) for p in right])
        for (a, b), (s, r) in zip(edges(left), edges(heights)):
            if s and s*r >= 0:
                continue
            p = a if not s else blend(a, b, s, r)
            if p not in shared and all(orient(x, y, drop(p, k)) >= 0 for x, y in edges(plane)):
                return True
    return False


def components(nodes, adjacency):
    todo = set(nodes)
    count = 0
    while todo:
        count += 1
        stack = [todo.pop()]
        while stack:
            i = stack.pop()
            for j in adjacency.get(i, ()):
                if j in todo:
                    todo.remove(j)
                    stack.append(j)
    return count


def xyz_text(p):
    return ','.join(format(float(v), '.17g') for v in p)


LABELS = {
    'degenerate': '三维退化面',
    'vertical': '投影面积为零',
    'duplicate': '相同三角面',
    'multi_z': '同一 XY 多个 Z',
    'nonmanifold': '一条边关联超过两面',
    'pinch': '顶点处邻面不连通',
    'open': '壳体有开放边',
    'orientation': '相邻面沿共边同向',
    'overlap': '同一地表投影重叠',
    't_junction': '顶点落在另一条边内部',
    'self_cross': '壳体面相交或部分相接',
    'parts': '存在多个分离部分',
    'zero_volume': '壳体有向体积为零',
    'unused': '源文件还有未纳入的对象，见 ignored',
}


class Review:
    def __init__(self, path, layer=None, shell=False):
        self.meta, self.lines, self.tris = read_dxf(path, layer)
        self.summary = {'source': self.meta, 'mode': 'shell' if shell else 'tin'}
        self.shell = shell
        self.issues = []
        self.edges = defaultdict(list)
        self.xy = []
        self.normals = []
        self.rings = []
        self.check()

    def issue(self, kind, ids=(), at=(), warning=False):
        level = 'warning' if warning else 'error'
        self.issues.append((level, kind, LABELS[kind], ','.join(str(i+1) for i in ids),
                            xyz_text(at)))

    def check(self):
        points = defaultdict(set)
        z_levels = defaultdict(set)
        index = {}
        projected = []
        slope = []
        neighbors = defaultdict(set)
        border = defaultdict(set)
        if self.meta['ignored']:
            self.issue('unused', warning=True)
        for i, t in enumerate(self.tris):
            key = tuple(sorted(t))
            if key in index:
                self.issue('duplicate', (index[key], i))
            index[key] = i
            n = normal(t)
            self.normals.append(n)
            self.xy.append(ccw([p[:2] for p in t]) if n[2] else [])
            projected.append(abs(n[2])/2)
            slope.append(math.hypot(*n)/2)
            for a, b in edges(t):
                points[a].add(i)
                z_levels[a[:2]].add(a[2])
                if a != b:
                    self.edges[min(a, b), max(a, b)].append((i, a < b))
            if not any(n):
                self.issue('degenerate', (i,))
            elif not n[2] and not self.shell:
                self.issue('vertical', (i,))

        for p, zs in z_levels.items():
            if len(zs) > 1 and not self.shell:
                self.issue('multi_z', sorted(i for z in zs for i in points[p+(z,)]), p)
        n_open = n_many = n_same = 0
        for (a, b), uses in self.edges.items():
            ids = [i for i, forward in uses]
            if len(ids) == 1:
                n_open += 1
                border[a].add(b)
                border[b].add(a)
                if self.shell:
                    self.issue('open', ids, a)
            elif len(ids) == 2:
                if uses[0][1] == uses[1][1]:
                    n_same += 1
                    self.issue('orientation', ids, a, warning=not self.shell)
            else:
                n_many += 1
                self.issue('nonmanifold', ids, a)
            for j in ids[1:]:
                neighbors[j].add(ids[0])
                neighbors[ids[0]].add(j)

        count = components(range(len(self.tris)), neighbors)
        if count != 1:
            self.issue('parts', warning=not self.shell)
        for p, ids in points.items():
            if components(ids, neighbors) != 1:
                self.issue('pinch', sorted(ids), p)
        if self.shell:
            for i, j in candidates(self.tris, dim=3):
                n, m = self.normals[i], self.normals[j]
                if any(n) and any(m) and shell_conflict(self.tris[i], self.tris[j], n, m):
                    self.issue('self_cross', (i, j))
            origin = self.tris[0][0]
            vol = sum(dot(sub(t[0], origin), n) for t, n in zip(self.tris, self.normals))/6
            if not vol:
                self.issue('zero_volume')
        else:
            for i, j in candidates(self.xy):
                conflict = planar_conflict(self.xy[i], self.xy[j])
                if conflict:
                    self.issue(conflict, (i, j))

        self.valid = not any(r[0] == 'error' for r in self.issues)
        lo = [min(axis) for axis in zip(*points)]
        hi = [max(axis) for axis in zip(*points)]
        self.summary.update(valid=self.valid, vertices=len(points), triangles=len(self.tris),
            edges=len(self.edges), open_edges=n_open, nonmanifold_edges=n_many,
            same_direction_edges=n_same, components=count,
            min_xyz=lo, max_xyz=hi, relief=hi[2]-lo[2],
            raw_projected_area=sum(projected), raw_surface_area=math.fsum(slope),
            errors=Counter(r[1] for r in self.issues if r[0] == 'error'),
            warnings=Counter(r[1] for r in self.issues if r[0] == 'warning'))
        if self.valid and self.shell:
            self.summary.update(signed_volume=vol, volume=abs(vol),
                                orientation='outward' if vol > 0 else 'inward')
        if self.valid and not self.shell:
            loops = components(border, border)
            # Follow the open half-edges with terrain on the left. A hole can
            # therefore be identified even in a surface with several components.
            successors = {}
            for (a, b), uses in self.edges.items():
                if len(uses) != 1:
                    continue
                i, fwd = uses[0]
                if fwd != (self.normals[i][2] > 0):
                    a, b = b, a
                require(a not in successors, '边界分叉，未得到唯一有向环')
                successors[a] = (b, i+1)
            while successors:
                start = a = next(iter(successors))
                ring = []
                while True:
                    require(a in successors, '边界未闭合')
                    b, face = successors.pop(a)
                    ring.append((face, a, b))
                    a = b
                    if a == start:
                        break
                signed_area = area2([a for face, a, b in ring])/2
                self.rings.append((signed_area, ring))
            self.rings.sort(key=lambda item: -item[0])
            require(len(self.rings) == loops and sum(s for s, r in self.rings) == sum(projected)
                    and sum(s > 0 for s, r in self.rings) == count,
                    '边界环面积与地表投影不一致')
            self.summary.update(boundary_loops=loops, holes=loops-count,
                                projected_area=sum(projected), surface_area=math.fsum(slope),
                                ring_areas=[s for s, r in self.rings])

    def sample(self, x, y):
        p = x, y
        matches = []
        for i, tri in enumerate(self.xy):
            if tri and all(orient(a, b, p) >= 0 for a, b in edges(tri)):
                matches.append(i)
        z = z_at(self.tris[matches[0]], p) if matches else None
        return dict(x=x, y=y, z=z, faces=[i+1 for i in matches],
                    status='inside' if matches else 'outside')


# Volume over common support --------------------------------------------------
def integral(poly):
    """Exact integral of linear dz on each convex polygon (XY, after minus before)."""
    if len(poly) < 3:
        return Q(0), Q(0)
    a = poly[0]
    area = vol = Q(0)
    for b, c in zip(poly[1:], poly[2:]):
        size = orient(a, b, c)/2
        area += size
        vol += size * (a[2]+b[2]+c[2])/3
    return area, vol


def split_patch(poly):
    a, net = integral(poly)
    lo, hi = min(p[2] for p in poly), max(p[2] for p in poly)
    empty = Q(0), Q(0)
    up = clip(poly, lambda p: p[2]) if hi > 0 else []
    down = clip(poly, lambda p: -p[2]) if lo < 0 else []
    ua, fill = integral(up) if up else empty
    da, neg = integral(down) if down else empty
    unchanged = a if lo == hi == 0 else Q(0)
    require(a == da+ua+unchanged and net == fill+neg and fill >= 0 >= neg,
            '局部积分守恒检查失败')
    zero = {p[:2] for p in chain(up, down) if not p[2]}
    segment = (min(zero), max(zero)) if len(zero) > 1 else None
    return (a, da, ua, unchanged, -neg, fill, net), segment


def prepare_boundary(args):
    if args.rect:
        a, b, c, d = map(number, args.rect)
        require(c > a and d > b, '矩形须满足 xmin<xmax 且 ymin<ymax')
        return {'rect': [a, b, c, d]}, [(a, b), (c, b), (c, d), (a, d)]
    if args.boundary:
        return read_dxf(args.boundary, args.boundary_layer, True)
    return {}, []


def calculate(before, after, mask, patches, zeros):
    # Boundary clipping first also bounds the candidates for each face.
    def within(tin):
        return [intersect(t, mask) for t in tin.xy] if mask else tin.xy
    left, right = within(before), within(after)
    for i, j in candidates(left, right, strict=True):
        poly = intersect(left[i], right[j])
        if not poly:
            continue
        delta = [(x, y, z_at(after.tris[j], (x, y)) - z_at(before.tris[i], (x, y)))
                 for x, y in poly]
        amounts, seg = split_patch(delta)
        if seg:
            zeros.add(tuple((*p, z_at(before.tris[i], p)) for p in seg))
        patches.append((i+1, j+1, *amounts, delta))
    require(patches, '所选范围内无正面积公共投影，拒绝报告零方量')
    # Keep each patch exact. Avoid the giant common denominators which an exact
    # sum across unrelated meshes can require; only round for aggregation/output.
    area, da, ua, unchanged, cut, fill, net = [
        math.fsum(row[k] for row in patches) for k in range(2, 9)]
    la, ra = [math.fsum(area2(t)/2 for t in mesh if t) for mesh in (left, right)]
    bound = float(area2(mask)/2) if mask else None
    warnings = []
    for name, cap in [('before', la), ('after', ra), ('boundary', bound)]:
        if cap is None:
            continue
        if not math.isclose(area, cap, rel_tol=1e-12):
            require(area < cap, '公共投影超过输入范围，积分检查失败')
            warnings.append(f'partial_{name}')
    require(math.isclose(area, da+ua+unchanged, rel_tol=1e-12)
            and abs((fill-cut)-net) <= (cut+fill)*1e-12, '分区汇总守恒检查失败')
    return dict(common_area=area, before_area=la, after_area=ra, boundary_area=bound,
                cut_area=da, fill_area=ua, unchanged_area=unchanged, cut=cut, fill=fill,
                net_fill=net, total_movement=math.fsum((cut, fill)), patches=len(patches),
                zero_segments=len(zeros), warnings=warnings)


# Reporting -------------------------------------------------------------------
def as_number(x):
    if isinstance(x, Q):
        return int(x) if x.denominator == 1 else float(x)
    raise TypeError(type(x).__name__)


def fmt(x):
    if x is None:
        return '—'
    if isinstance(x, (float, Q)):
        return format(float(x), '.15g')
    return str(x)


def table(path, header, rows):
    with path.open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(header.split())
        for row in rows:
            writer.writerow([format(float(x), '.17g') if isinstance(x, Q) else x for x in row])


def write_tables(out, prefix, obj):
    table(out / f'{prefix}faces.csv',
          'face dxf_line x1 y1 z1 x2 y2 z2 x3 y3 z3 projected_area surface_area normal_z',
          ((i, line, *chain.from_iterable(t), abs(n[2])/2, math.hypot(*n)/2, n[2])
           for i, (line, t, n) in enumerate(zip(obj.lines, obj.tris, obj.normals), 1)))
    table(out / f'{prefix}edges.csv', 'x1 y1 z1 x2 y2 z2 incidences faces',
          ((*a, *b, len(v), ','.join(str(i+1) for i, fwd in v))
           for (a, b), v in obj.edges.items()))
    table(out / f'{prefix}qa.csv', 'severity code description faces location', obj.issues)
    if obj.rings:
        table(out / f'{prefix}rings.csv', 'ring kind signed_area edge face x1 y1 z1 x2 y2 z2',
              ((i, 'outer' if area > 0 else 'hole', area, j, face, *a, *b)
               for i, (area, ring) in enumerate(obj.rings, 1)
               for j, (face, a, b) in enumerate(ring, 1)))


def markdown(result):
    rows = ['# 三角面独立复算', '',
            '只按 DXF 模型坐标复算。长度、面积、体积分别用原坐标单位、平方单位和立方单位。'
            '图纸单位字段仅供核对，未换算。', '']
    if result.get('error'):
        rows += ['**停止计算**　' + result['error'], '']
    for key, title in [('mesh', '单面或壳体'), ('before', '前期'), ('after', '后期')]:
        if key not in result:
            continue
        s = result[key]
        src = s['source']
        rows += ['## ' + title, '', f"来源 {src['path']}  ",
                 f"图层 {src['layer']}　INSUNITS {src.get('$INSUNITS', '未指定')}  ",
                 'SHA-256 ' + src['sha256'], '',
                 '|检查项|读数|', '|---|---:|']
        for label, field in [
                ('是否通过', 'valid'), ('顶点', 'vertices'), ('三角面', 'triangles'),
                ('独立边', 'edges'), ('开放边', 'open_edges'), ('非流形边', 'nonmanifold_edges'),
                ('共边同向', 'same_direction_edges'), ('连通部分', 'components'),
                ('边界环', 'boundary_loops'), ('孔洞', 'holes'), ('高差', 'relief'),
                ('各面投影面积绝对值之和', 'raw_projected_area'),
                ('各面斜面积之和', 'raw_surface_area'), ('有向体积', 'signed_volume'),
                ('封闭体积', 'volume'), ('朝向', 'orientation')]:
            if field in s:
                rows.append(f'|{label}|{fmt(s[field])}|')
        rows += ['', f"XYZ 最小值 {xyz_text(s['min_xyz'])}，最大值 {xyz_text(s['max_xyz'])}。", '']
        if not s['valid']:
            rows += ['检查未通过。逐面求和可能重复，只用于定位问题。', '']
        for kind, title2 in [('errors', '错误'), ('warnings', '提示')]:
            for code, num in s[kind].items():
                rows.append(f"- {title2}　{LABELS[code]} × {num}")
        if src['ignored']:
            rows += ['- 未计入对象 ' + str(src['ignored'])]
        rows += ['']
    if result.get('samples'):
        rows += ['## 高程内插', '', '|X|Y|Z|状态|命中面|', '|---:|---:|---:|---|---|']
        for p in result['samples']:
            rows.append('|' + '|'.join(fmt(p[k]) for k in ('x', 'y', 'z', 'status', 'faces')) + '|')
        rows += ['']
    if 'volume' in result:
        v = result['volume']
        bnd = result['boundary']
        rows += ['## 两期公共投影', '',
                 '后期减前期为正计填，为负计挖。仅对两期都有覆盖的部分积分。', '',
                 '范围 ' + (bnd.get('path') or
                          (', '.join(map(fmt, bnd['rect'])) if bnd else '两期公共范围')), '',
                 '|检查项|读数|', '|---|---:|']
        for label, field in [
            ('边界面积', 'boundary_area'), ('范围内前期面积', 'before_area'),
            ('范围内后期面积', 'after_area'), ('公共面积', 'common_area'),
            ('挖方面积', 'cut_area'), ('填方面积', 'fill_area'), ('无变化面积', 'unchanged_area'),
            ('挖方', 'cut'), ('填方', 'fill'), ('净填（填减挖）', 'net_fill'),
            ('挖填合计', 'total_movement'), ('正面积相交片', 'patches'),
            ('零差线段', 'zero_segments')]:
            rows.append(f'|{label}|{fmt(v[field])}|')
        if 'overlay' in v:
            rows += ['', '零差线 ' + v['overlay']]
        if v['warnings']:
            rows += ['', '**覆盖不完整**　' + '、'.join(v['warnings']) + '。未覆盖处没有外推。']
    return '\n'.join(rows) + '\n'


def save(out, result, objects, patches, zeros):
    out.mkdir(exist_ok=False)
    for prefix, obj in objects:
        write_tables(out, prefix, obj)
    if result.get('samples'):
        table(out/'points.csv', 'x y z status faces',
              ((p['x'], p['y'], p['z'], p['status'], ','.join(map(str, p['faces'])))
               for p in result['samples']))
    if 'volume' in result:
        table(out/'patches.csv',
              'before_face after_face area cut_area fill_area unchanged_area cut fill net_fill xy_dz',
              ((*r[:-1], ' | '.join(xyz_text(p) for p in r[-1])) for r in patches))
        table(out/'zero_segments.csv', 'x1 y1 z1 x2 y2 z2', ((*a, *b) for a, b in sorted(zeros)))
        if zeros:
            if len(zeros) > 10000:
                status = '超过转换器单次 10000 对象限制，仅保存 CSV。'
            elif any(tuple(map(float, a)) == tuple(map(float, b)) for a, b in zeros):
                status = '双精度下有端点重合，仅保存 CSV，需核查坐标精度。'
            else:
                details = {'schema': '3dmine-geometry/1',
                           'objects': [dict(type='polyline', layer='TIN_ZERO', vertices=seg)
                                       for seg in sorted(zeros)]}
                with (out/'zero_lines.json').open('x', encoding='utf-8') as stream:
                    json.dump(details, stream, default=as_number, allow_nan=False)
                    stream.write('\n')
                status = '可用 geometry_to_dxf.py 转换 zero_lines.json，图层 TIN_ZERO。'
            result['volume']['overlay'] = status
    with (out/'report.md').open('x', encoding='utf-8') as stream:
        stream.write(markdown(result))
    with (out/'result.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, default=as_number, allow_nan=False)
        stream.write('\n')


def options(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='action', required=True)
    one = commands.add_parser('inspect', help='三角地表检查、内插或封闭壳核对', allow_abbrev=False)
    one.add_argument('file', type=Path)
    one.add_argument('--layer', help='完全匹配的面图层名称')
    use = one.add_mutually_exclusive_group()
    use.add_argument('--xy', nargs=2, action='append', metavar=('X', 'Y'), help='可重复，越界不外推')
    use.add_argument('--shell', action='store_true', help='改按一个封闭三角网壳体核对')
    two = commands.add_parser('volume', help='两期公共投影上的挖填量', allow_abbrev=False)
    two.add_argument('before', type=Path)
    two.add_argument('after', type=Path)
    two.add_argument('--before-layer')
    two.add_argument('--after-layer')
    limit = two.add_mutually_exclusive_group()
    limit.add_argument('--rect', nargs=4, metavar=('XMIN', 'YMIN', 'XMAX', 'YMAX'))
    limit.add_argument('--boundary', type=Path, help='严格凸的闭合直线段 DXF 边界')
    two.add_argument('--boundary-layer')
    for command in (one, two):
        command.add_argument('--out', type=Path, help='新目录，父目录须已存在。省略时只打印 JSON')
    args = parser.parse_args(argv)
    if getattr(args, 'boundary_layer', None) and not args.boundary:
        parser.error('--boundary-layer requires --boundary')
    return args


def main(argv=None):
    args = options(argv)
    result = dict(schema='tin-review/1', action=args.action, units='raw drawing coordinates')
    objects, patches, zeros = [], [], set()
    try:
        if args.action == 'inspect':
            obj = Review(args.file, args.layer, args.shell)
            objects.append(('', obj))
            result['mesh'] = obj.summary
            require(obj.valid, '三角面检查失败，拒绝内插或计算实体体积')
            result['samples'] = [obj.sample(number(x), number(y)) for x, y in args.xy or ()]
        else:
            before = Review(args.before, args.before_layer)
            objects.append(('before_', before))
            result['before'] = before.summary
            after = Review(args.after, args.after_layer)
            objects.append(('after_', after))
            result['after'] = after.summary
            require(before.valid and after.valid, '地表检查失败，拒绝计算挖填量')
            meta, mask = prepare_boundary(args)
            result['boundary'] = meta
            units = {m.get('$INSUNITS') for m in (before.meta, after.meta, meta)} - {None, 0}
            require(len(units) <= 1, '输入文件的非零 INSUNITS 不一致，请先核实并统一单位')
            result['volume'] = calculate(before, after, mask, patches, zeros)
    except (ValueError, OSError, ArithmeticError) as err:
        result['error'] = str(err)
    result['ok'] = 'error' not in result
    if args.out:
        try:
            save(args.out, result, objects, patches, zeros)
        except (FileExistsError, OSError, ValueError) as err:
            print(f'无法新建完整报告，未覆盖已有文件。{err}', file=sys.stderr)
            return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, default=as_number, allow_nan=False))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    sys.exit(main())
