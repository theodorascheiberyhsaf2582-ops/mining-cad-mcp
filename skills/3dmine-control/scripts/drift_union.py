"""Quantities for convex, planar underground cells. No voxel/grid approximation.

The inputs are the two ordered section rings of each *native* mesh segment.
Coordinates are metres in a translated orthonormal frame. Report coincident
contacts separately. No length, airway, mining or price parameters are changed.
"""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations
import math

from design_drifts import (EPS, clip_face, cross, dot, norm, possible, prism, sub)
from mine_link import need


# A bound on work, not on the number of tunnels in the user's project. Fail
# explicitly before returning a partial or truncated union for dense models.
_MAX_TERMS = 18000
_MAX_DEPTH = 10
_MAX_COST = 8_000_000


def _point(v):
    return (isinstance(v, (tuple, list)) and len(v) == 3 and
            all(type(x) in (float, int) and math.isfinite(x) and abs(x) <= 1.e7 for x in v))


def solid(i, a, b):
    """Build one closed, orientable convex ring-to-ring cell (also mitered)."""
    need(type(i) is int and i > 0 and 3 <= len(a) == len(b) <= 256 and
         all(_point(p) for ring in (a, b) for p in ring), "井巷编号、断面环或局部坐标无效。")
    a, b = [list(map(tuple, ring)) for ring in (a, b)]
    obj = prism("V%03d" % i, i, a, b, 0.)
    for face, (n, ref) in zip(obj.faces, obj.planes):
        # Planarity and supporting half-spaces are checked by prism(). Verify
        # each convex loop too. The cap may not cross itself or double back.
        need(len(set(face)) == len(face), "井巷断面有重复顶点。")
        for k, p in enumerate(face):
            chord = sub(face[(k+1) % len(face)], p)
            left = cross(n, chord)
            need(norm(chord) > EPS and all(dot(left, sub(q, p)) >= -EPS*norm(chord) for q in face),
                 "V%03d 环方向错误、非凸或有退化边。" % i)
    obj.volume = _properties(obj.faces)[0]
    need(obj.volume > 0., f"V{i:03d} 没有可核定的正体积。")
    return obj


def _properties(faces):
    """Oriented tetrahedra relative to an interior average avoid ENZ cancellation."""
    pts = [p for f in faces for p in f]
    if not pts:
        return 0., None, 0.
    c = tuple(math.fsum(row)/len(pts) for row in zip(*pts))
    volume, area, normals, moments = [], [], [], []
    for face in faces:
        if len(face) < 3:
            continue
        p = sub(face[0], c)
        for k in range(1, len(face)-1):
            q, r = sub(face[k], c), sub(face[k+1], c)
            n = cross(sub(q, p), sub(r, p))
            v = dot(p, n)/6.
            volume.append(v)
            area.append(norm(n)/2)
            normals.append(n)
            moments.append(tuple((x+y+z)*v/4. for x,y,z in zip(p,q,r)))
    v, surf = math.fsum(volume), math.fsum(area)
    threshold = EPS*surf
    if not surf or abs(v) <= threshold:
        return 0., c, threshold
    # A proper oriented polyhedron must close. Reject damaged partial skins,
    # inward triangles, or a wrong winding instead of summing absolute volumes.
    residual = norm(tuple(math.fsum(row) for row in zip(*normals)))
    extent = max((max(x)-min(x) for x in zip(*pts)), default=0.)
    need(v > 0. and min(volume) >= -threshold and residual <= max(1.e-9*surf, EPS*extent*24),
         "井巷交体未闭合或体积精度不足，请检查图层、接头和坐标。")
    centroid = tuple(x + math.fsum(col)/v for x, col in zip(c, zip(*moments)))
    need(math.isfinite(v) and _point(centroid), "交体积分超出数值范围。")
    return v, centroid, threshold


def _intersect(group):
    """Clip source faces by every other supporting plane, keeping one copy
    of a shared outward support. Opposite normals may indicate mere contact."""
    surfaces = []
    seen = []
    for part in group:
        constraints = [p for item in group if item is not part for p in item.planes]
        for f, (n, ref) in zip(part.faces, part.planes):
            if any(dot(n, m) > 1. - 1.e-12 and all(abs(dot(m, sub(pt, q))) <= EPS for pt in f)
                   for m, q in seen):
                continue
            poly = clip_face(f, constraints)
            if poly:
                surfaces.append(poly)
        seen.extend(part.planes)
    v, center, tol = _properties(surfaces)
    limit = min(obj.volume for obj in group)
    need(v <= limit+max(tol, 1.e-9*limit), "交体大于参与实体，请检查断面环和精度。")
    return min(v, limit), center, tol, surfaces


def _nz(v, limit):
    need(v >= -limit, "多重覆盖扣减未能闭合，未输出净量。")
    return 0. if v < 0 else v


def measure(bodies, *, focus=None, render=False):
    """Sparse inclusion-exclusion on cliques of the positive-overlap graph.

    T[j] = sum of j-way intersection volumes. A point covered by k cells
    contributes choose(k,j) times to T[j]. Binomial inversion gives the
    volume covered exactly k times. A share of 1/k is attributed to each
    participant for reconciliation, independent of enumeration order.
    """
    need(type(bodies) is dict and bodies and all(type(i) is int and i > 0 for i in bodies)
         and len(bodies) <= 1000, "没有计量实体或实体集合超出当前范围。")
    ids = sorted(bodies)
    if focus is not None:
        need(isinstance(focus, (tuple, list)) and 2 <= len(focus) <= _MAX_DEPTH
             and all(type(i) is int and i in bodies for i in focus) and len(set(focus)) == len(focus),
             "请选择同一工况内的有效交叠组合。")
        focus = tuple(sorted(focus))
    seen = {i: set() for i in ids}
    levels = defaultdict(list)
    touches = []
    terms = []
    share = defaultdict(list)
    unique = defaultdict(list)
    detail = None
    budget = 100000
    cost = 0
    checks = 0

    def add(members, vol, center, faces):
        nonlocal detail, budget
        k = len(members)
        need(k <= _MAX_DEPTH and len(terms) < _MAX_TERMS,
             "交汇密度过高，未给出局部扣减结果。请检查重复图层或按独立区域复核。")
        levels[k].append(vol)
        signed = vol if k % 2 else -vol
        for i in members:
            share[i].append(signed/k)
            unique[i].append(signed)
        if k == 1:
            return
        terms.append(dict(ids=list(members), volume_m3=vol, center_local_m=center))
        if render and budget > 0:
            points, loops = {}, []
            for polygon in faces:
                loop = []
                for p in polygon:
                    q = tuple(round(x,7) for x in p)
                    index = points.setdefault(q, len(points))
                    if index not in loop:
                        loop.append(index)
                if len(loop) >= 3:
                    loops.append(loop)
            if len(points) >= 4 and len(loops) >= 4:
                terms[-1]["mesh"] = [list(points), loops]
                budget -= len(points) + sum(map(len,loops))
        if members == focus:
            detail = [list(f) for f in faces if len(f) >= 3]

    def evaluate(members):
        nonlocal checks, cost
        checks += 1
        group = [bodies[k] for k in members]
        cost += sum(len(obj.planes) for obj in group)**2
        need(cost <= _MAX_COST, "断面交汇过于复杂，已停止整组计算。请分区复核或检查重复段。")
        vol, center, tol, faces = _intersect(group)
        if vol > 0:
            add(members, vol, center, faces)
            return True
        if len(members) == 2 and center is not None:
            touches.append(dict(ids=list(members), tolerance_m3=tol))
        return False

    # Each edge is directed from a lower to a higher id. Only a complete
    # subgraph can have a common interior. Recurse only after the prefix has
    # tested positive, enumerating every such subset once.
    def extend(prefix, candidates):
        for j in sorted(candidates):
            crew = (*prefix,j)
            if evaluate(crew):
                extend(crew, candidates & seen[j])

    for i in ids:
        add((i,), bodies[i].volume, None, None)
    for i, j in combinations(ids, 2):
        if possible(bodies[i], bodies[j]) and evaluate((i,j)):
            seen[i].add(j)
    for i in ids:
        for j in sorted(seen[i]):
            extend((i,j), seen[i] & seen[j])
    if focus is not None:
        need(detail, "所选段没有可核定的共同交体。")
    degree = max(levels)
    t = {j:math.fsum(levels[j]) for j in range(1,degree+1)}
    gross = t[1]
    tol = max(1.e-8, 2.e-11*gross)
    net = math.fsum((1 if j%2 else -1)*s for j,s in t.items())
    coverage = []
    for k in range(1,degree+1):
        exact = math.fsum((1 if (j-k)%2==0 else -1)*math.comb(j,k)*t[j] for j in range(k,degree+1))
        v = _nz(exact, tol)
        coverage.append(dict(multiplicity=k, space_m3=v, deduction_m3=(k-1)*v,
                             intersections=len(levels[k]), inclusive_m3=t[k]))
    rows = []
    for i in ids:
        volume = bodies[i].volume
        exclusive = _nz(math.fsum(unique[i]), tol)
        portion = _nz(math.fsum(share[i]), tol)
        need(exclusive <= portion+tol and portion <= volume+tol, "分段量无法与交叠范围对应。")
        rows.append(dict(id=i, gross_m3=volume, exclusive_m3=exclusive, allocated_m3=portion,
                         deduction_m3=_nz(volume-portion, tol)))
    need(0. < net <= gross+tol and net >= max(b.volume for b in bodies.values())-tol and
         abs(math.fsum(r["allocated_m3"] for r in rows)-net) <= tol and
         abs(math.fsum(r["space_m3"] for r in coverage)-net) <= tol and
         abs(math.fsum(r["space_m3"]*r["multiplicity"] for r in coverage)-gross) <= tol and
         abs(math.fsum(r["deduction_m3"] for r in coverage)-(gross-net)) <= tol,
         "分段分摊、覆盖层数与总体积未闭合，未输出净量。")
    pair_total = t.get(2,0.)
    summary = dict(segments=len(ids), gross_m3=gross, union_m3=net, deduction_m3=_nz(gross-net,tol),
                   pair_sum_m3=pair_total, pair_excess_m3=_nz(pair_total-(gross-net),tol),
                   pairs=sum(len(z) for z in seen.values()), max_multiplicity=degree,
                   touches_or_thin=len(touches), tested=checks, length_tolerance_m=EPS)
    return dict(summary=summary, rows=rows, coverage=coverage, overlaps=terms, contacts=touches, detail=detail)
