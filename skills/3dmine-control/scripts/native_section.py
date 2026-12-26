"""Axis-aligned sections of a native geometry model. No files or GUI required."""
from __future__ import annotations

from collections import defaultdict
from itertools import pairwise
import math

import native_geometry as geom


def _number(n):
    if type(n) not in (float, int) or not -1e9 <= n <= 1e9:
        raise ValueError("剖切坐标必须是 ±10⁹ 内的有限数")
    return float(n) if n else 0.0


def _groups(model):
    if (not isinstance(model, geom.Model) or not isinstance(model.layers, dict)
            or not 1 <= len(model.layers) <= 1000
            or not all(isinstance(v, (tuple, list)) for v in (model.strings, model.meshes, model.closures))):
        raise ValueError("需要含 1 至 1000 个图层的点线或三角网模型")
    groups = defaultdict(list)
    count = 0
    for objects, kind in ((model.strings, geom.String), (model.meshes, geom.Mesh)):
        for obj in objects:
            if (not isinstance(obj, kind) or not isinstance(obj.layer, str) or obj.layer not in model.layers
                    or not isinstance(obj.vertices, (list, tuple)) or not obj.vertices
                    or kind is geom.Mesh and not isinstance(obj.faces, (list, tuple))):
                raise ValueError("剖切对象类型、顶点或图层有误")
            count += len(obj.vertices) + (len(obj.faces) if kind is geom.Mesh else 0)
            if count > geom._MAX_ITEMS:
                raise ValueError("剖切输入顶点与面总数超限，请分图层处理")
            groups[obj.layer].append(obj)
    if (len(model.closures) > len(model.strings)
            or any(type(i) is not int or not 1 <= i <= len(model.strings) for i in model.closures)
            or len(set(model.closures)) != len(model.closures)):
        raise ValueError("闭线编号无效")
    for i in model.closures:
        pts = model.strings[i-1].vertices
        if len(pts) < 4 or pts[0] != pts[-1]:
            raise ValueError("原生闭线需要重复首点")
    names = set()
    for layer in groups:
        rgb = model.layers[layer]
        if (geom._check_layer(layer).casefold() in names
                or not isinstance(rgb, (list, tuple)) or len(rgb) != 3
                or not all(type(n) is int and 0 <= n <= 255 for n in rgb)):
            raise ValueError("图层重名或颜色无效")
        names.add(layer.casefold())
    return groups


def _crossing(a, b, normal, level, axes):
    """Strict crossing only. Interpolate dyadic coordinates with one final rounding.

    Weights are (b-normal minus level) and (level minus a-normal) expressed
    over the same denominator. Reversing a shared edge gives the same node.
    """
    x, dx = a[normal].as_integer_ratio()
    y, dy = b[normal].as_integer_ratio()
    z, dz = level.as_integer_ratio()
    wa = (y*dz - z*dy)*dx
    wb = (z*dx - x*dz)*dy

    def mix(i):
        u, du = a[i].as_integer_ratio()
        v, dv = b[i].as_integer_ratio()
        return (wa*u*dv + wb*v*du) / ((wa + wb)*du*dv)

    return tuple(mix(i) for i in axes)


def _homogeneous(p):
    x, dx = p[0].as_integer_ratio()
    y, dy = p[1].as_integer_ratio()
    return x*dy, y*dx, dx*dy


def _edge(rows, a, b, third=None):
    """Group exact collinear intervals, including differently subdivided edges."""
    if a == b:
        raise ValueError("剖切产生零长度边，请核对退化几何或切面容差")
    if a > b:
        a, b = b, a
    # The cross product gives Ax + By + C = 0. Ordered endpoints fix the
    # sign, division by the gcd makes the line key independent of edge length.
    x, y, w = _homogeneous(a)
    u, v, t = _homogeneous(b)
    A, B, C = y*t-w*v, w*u-x*t, x*v-y*u
    g = math.gcd(A, B, C)
    kind = 1  # explicit line or non-coplanar triangle intersection
    if third is not None:
        i, j, k = _homogeneous(third)
        side = A*i + B*j + C*k
        if side == 0:
            raise ValueError("共面三角形投影退化，请核对切面容差")
        kind = 2 if side > 0 else 3
    rows[A//g, B//g, C//g].append((a, b, kind))


def _intervals(rows, stats):
    """Sweep each line. Coplanar faces on both sides cover an internal seam."""
    while rows:
        _, runs = rows.popitem()
        if len(runs) == 1:
            a, b, _ = runs[0]
            yield a, b
            continue
        events = [(a, kind) for a, _, kind in runs]
        events.extend((b, -kind) for _, b, kind in runs)
        counts = [0, 0, 0, 0]
        prev = None
        for p, kind in sorted(events):
            if prev != p and any(counts):
                internal = counts[2] and counts[3]
                if internal:
                    stats["internal_edges"] += 1
                if counts[1] or not internal:
                    if sum(counts) > 1:
                        stats["overlap_edges"] += 1
                    yield prev, p
            counts[abs(kind)] += 1 if kind > 0 else -1
            prev = p


def _paths(graph):
    """Trace degree-two chains first from ends/junctions, then remaining loops."""
    stops = {p for p, neighbors in graph.items() if len(neighbors) != 2}
    for start in sorted(graph, key=lambda p: (p not in stops, p)):
        for q in sorted(graph[start]):
            if q not in graph[start]:  # a loop already consumed both directions
                continue
            path = [start]
            p = start
            while True:
                graph[p].remove(q)
                graph[q].remove(p)
                path.append(q)
                if q in stops or q == start:
                    break
                p, q = q, next(iter(graph[q]))
            yield path


def _slice(objects, normal, level, tol, axes, stats):
    rows = defaultdict(list)
    points = set()
    explicit = set()

    def project(p):
        return tuple(p[i] for i in axes)

    def cross(a, b):
        return _crossing(a, b, normal, level, axes)

    for obj in objects:
        pts = obj.vertices
        for p in pts:
            if not isinstance(p, (list, tuple)) or len(p) != 3:
                raise ValueError("剖切顶点需要 XYZ 三个坐标")
            for n in p:
                _number(n)
        sides = [0 if abs(p[normal]-level) <= tol else (1 if p[normal] > level else -1)
                 for p in pts]
        stats["snapped_vertices"] += sum(not s and p[normal] != level for p, s in zip(pts, sides))
        if isinstance(obj, geom.String):
            if len(pts) == 1 and not sides[0]:
                explicit.add(project(pts[0]))
            for i, (a, b) in enumerate(pairwise(pts)):
                if a == b:
                    raise ValueError("剖切源图含零长度线段")
                u, v = sides[i:i+2]
                if not u and not v:
                    _edge(rows, project(a), project(b))
                elif u*v < 0:
                    points.add(cross(a, b))
                elif not u or not v:
                    points.add(project(b if u else a))
            continue

        if any(not isinstance(face, (list, tuple)) or len(face) != 3
               or any(type(i) is not int for i in face) for face in obj.faces):
            raise ValueError("仅支持三角面和整数索引")
        geom._mesh(obj.layer, pts, obj.faces)
        for face in obj.faces:
            on = [project(pts[i]) for i in face if not sides[i]]
            i, j, k = face
            if len(on) == 3:
                stats["coplanar_faces"] += 1
                a, b, c = on
                _edge(rows, a, b, c)
                _edge(rows, a, c, b)
                _edge(rows, b, c, a)
                continue
            for u, v in ((i, j), (j, k), (k, i)):
                if sides[u]*sides[v] < 0:
                    on.append(cross(pts[u], pts[v]))
            if len(on) == 2:
                _edge(rows, *on)
            elif on:  # a face touches the plane at just one vertex
                points.add(on[0])

    graph = defaultdict(set)
    for a, b in _intervals(rows, stats):
        stats["segments"] += 1
        if stats["segments"] > geom._MAX_ITEMS:
            raise ValueError("剖切边数超限，请分图层处理")
        graph[a].add(b)
        graph[b].add(a)
    stats["branch_nodes"] += sum(len(row) > 2 for row in graph.values())
    # Keep explicit source point symbols even at a path endpoint. Suppress
    # incidental touches from adjacent triangles and polyline segments there.
    points.difference_update(graph)
    points.update(explicit)
    for p in sorted(points):
        yield [p]
    yield from _paths(graph)


def section(model: geom.Model, axis: str, coordinate: float) -> tuple[geom.Model, dict]:
    """Return only cut geometry, in source XYZ units, plus diagnostic counts.

    The axis names the plane normal. Only the normal coordinate snaps to the
    plane. In-plane topology uses identical endpoints, without bridging gaps,
    guessing through junctions or intersecting unrelated crossing lines.
    """
    if axis not in ("x", "y", "z"):
        raise ValueError("剖切轴仅支持 x、y 或 z")
    level = _number(coordinate)
    geom._decimal(level)
    normal = "xyz".index(axis)
    axes = tuple(i for i in range(3) if i != normal)
    tol = max(1e-9, 4*math.ulp(level))
    groups = _groups(model)
    stats = dict(axis=axis, coordinate=level, tolerance=tol, snapped_vertices=0,
                 source_strings=len(model.strings), source_faces=sum(len(m.faces) for m in model.meshes),
                 coplanar_faces=0, internal_edges=0, overlap_edges=0, segments=0,
                 branch_nodes=0, points=0, lines=0, closed=0, string_vertices=0, rounding_collisions_5dp=0,
                 scope="原单位与绝对 XYZ。只沿法向在容差内贴合切面。按层合并精确共线的重叠边，"
                       "共面三角形略去两侧都有面的内部边，独立交线保留。只在相同端点拼接，"
                       "分叉处分段，不补缝、推断交叉点或求重叠面的并集。五位小数重合数按同一线内试算，"
                       "保留原精度。仅供几何核对，不作地质或工程量推断。")
    result = geom.Model([], [], {}, [])
    for layer, objects in groups.items():
        for path in _slice(objects, normal, level, tol, axes, stats):
            stats["string_vertices"] += len(path)
            if stats["string_vertices"] > geom._MAX_ITEMS:
                raise ValueError("剖切点线顶点总数超限，请分图层处理")
            if len(path) > 1:
                distinct = len({(round(x, 5), round(y, 5)) for x, y in path})
                stats["rounding_collisions_5dp"] += len(path) - (path[0] == path[-1]) - distinct
            vertices = []
            for p in path:
                xyz = list(map(_number, p))
                for n in xyz:
                    geom._decimal(n)
                xyz.insert(normal, level)
                vertices.append(tuple(xyz))
            result.strings.append(geom.String(layer, tuple(vertices)))
            result.layers[layer] = model.layers[layer]
            stats["points" if len(path) == 1 else "lines"] += 1
            if len(path) > 1 and path[0] == path[-1]:
                result.closures.append(len(result.strings))
    if not result.strings:
        raise ValueError("所选图层与切面无交点或交线，请核对轴和坐标")
    stats["closed"] = len(result.closures)
    return result, stats
