"""Exact geometric clipping of supplied AABBs against 3DMine design v2.

Two calculations: piecewise-affine vertical integration and a clipped convex
polyhedron sum. The allocation key is always the original block ID and group.
This module never changes whole-block status or invents reserve attributes.
"""
from __future__ import annotations

import csv
import json
import math
from fractions import Fraction
from pathlib import Path

import design_geometry as geo

REL = 1.e-8
ABS = 1.e-8
TINY = 1.e-10


def tolerance(ref):
    return max(REL*abs(ref), min(ABS, abs(ref)*1.e-5))


def disjoint(raw):
    # Compare exact decimal endpoints. Boundaries which touch are permitted.
    boxes = []
    for src in raw:
        intervals = []
        for axis in "xyz":
            c = Fraction(str(src[axis]))
            d = Fraction(str(src["d"+axis]))/2
            intervals.append((c-d, c+d))
        boxes.append((*intervals, src["id"]))
    active = []
    for box in sorted(boxes):
        active = [b for b in active if b[0][1] > box[0][0]]
        for other in active:
            if all(box[i][0] < other[i][1] and other[i][0] < box[i][1] for i in (1, 2)):
                raise ValueError(f"原块 {other[3]} 与 {box[3]} 有体积重叠")
        active.append(box)


def split(poly, fn):
    """Partition a convex cell into fn>=0 and fn<0. Own coplanar ties once."""
    if len(poly) < 3:
        return [], []
    values = [fn(p) for p in poly]
    if min(values) >= 0:
        return poly, []
    if max(values) <= 0:
        return [], poly
    return geo.clip(poly, fn), geo.clip(poly, lambda p: -fn(p))


def integrate(poly, lower, upper):
    # Positive part of an affine thickness over a convex XY cell.
    if len(poly) < 3:
        return 0.
    def amount(p):
        return upper(p)-lower(p)
    wet, _ = split(poly, amount)
    if len(wet) < 3 or max(amount(p) for p in wet) <= TINY:
        return 0.
    area = geo.area(wet)
    if area <= TINY*max(geo.length(a, b) for a, b in geo.edges(wet)):
        return 0.
    return max(0., geo.integral(wet, amount))


def fragments(unit):
    """The core has a flat base. Pit side strips have inclined planar bases."""
    yield unit.foot, lambda p: unit.lo
    if unit.run_per_m:
        for (a, b), (s, t) in zip(geo.edges(unit.foot), geo.edges(unit.crest)):
            yield [a, s, t, b], lambda p, a=a, b=b: unit.lo-geo.side(a, b, p)/unit.run_per_m


def integrate_block(unit, rect, l, h, terrain):
    # Top = min(h, DTM). Bottom = max(l, sloping face).
    def lo(_):
        return l

    def hi(_):
        return h

    contributions = []
    for patch, surface in fragments(unit):
        polygon = geo.intersection(rect, patch)
        if not polygon:
            continue
        slope, flat = split(polygon, lambda p: surface(p)-l)
        for part, bottom in ((slope, surface), (flat, lo)):
            if len(part) < 3:
                continue
            if terrain:
                for cell, f in geo.ground_cells(part, terrain):
                    capped, ground = split(cell, lambda p: f.z(p)-h)
                    contributions.extend((integrate(capped, bottom, hi), integrate(ground, bottom, f.z)))
            else:
                contributions.append(integrate(part, bottom, hi))
    return math.fsum(contributions)


# Independent check. Clip the 3D box directly by supporting half-spaces
# without constructing strips, integrating heights, or using a midpoint sample.
def delta(p, q):
    return p[0]-q[0], p[1]-q[1], p[2]-q[2]


def cross(u, v):
    return u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]


def dot(u, v):
    return u[0]*v[0]+u[1]*v[1]+u[2]*v[2]


def center(points):
    return tuple(math.fsum(t)/len(t) for t in zip(*points))


def cap_polygon(pts):
    unique = []
    for p in pts:
        if not any(math.dist(p, q) <= TINY for q in unique):
            unique.append(p)
    if len(unique) < 3:
        return []
    mid = center(unique)
    vectors = [delta(p, mid) for p in unique]
    u = max(vectors, key=lambda a: dot(a, a))
    n = max((cross(u, t) for t in vectors), key=lambda a: dot(a, a))
    length = math.hypot(*n)
    if length == 0:
        return []
    v = cross(tuple(a/length for a in n), u)
    return sorted(unique, key=lambda p: math.atan2(dot(v, delta(p, mid)), dot(u, delta(p, mid))))


def cut_solid(faces, fn):
    if not faces:
        return []
    values = {p: fn(p) for face in faces for p in face}
    if max(values.values()) <= TINY:
        return []
    if min(values.values()) >= -TINY:
        return faces
    out, rim = [], []
    for face in faces:
        clipped = []
        for a, b in geo.edges(face):
            x, y = values[a], values[b]
            if x >= 0:
                clipped.append(a)
                if x == 0:
                    rim.append(a)
            if x*y < 0:
                p = geo.at(a, b, x/(x-y))
                clipped.append(p)
                rim.append(p)
        if len(clipped) >= 3:
            out.append(clipped)
    cap = cap_polygon(rim)
    if not cap:
        return []
    out.append(cap)
    return out


def solid_volume(faces):
    if not faces:
        return 0.
    o = center([p for face in faces for p in face])
    return math.fsum(abs(dot(delta(face[0], o), cross(delta(a, o), delta(b, o))))/6
                     for face in faces for a, b in geo.pairs(face[1:]))


def solid_check(unit, rect, box, l, h, terrain):
    lower, upper = geo.on_z(rect, l), geo.on_z(rect, h)
    faces = [lower, upper]+[[a, b, v, u] for (a, b), (u, v) in zip(geo.edges(lower), geo.edges(upper))]
    k = unit.run_per_m
    scale = math.hypot(1., k)
    for a, b in geo.edges(unit.foot):
        faces = cut_solid(faces, lambda p: (geo.side(a, b, p)+(p[2]-unit.lo)*k)/scale)
        if not faces:
            return 0.
    if not terrain:
        return solid_volume(faces)
    terms = []
    for f in terrain.candidates(box):
        region = faces
        for a, b in geo.edges(f.triangle):
            region = cut_solid(region, lambda p: geo.side(a, b, p))
            if not region:
                break
        if region:
            mag = math.hypot(1., f.grad_x, f.grad_y)
            region = cut_solid(region, lambda p: (f.z(p)-p[2])/mag)
            terms.append(solid_volume(region))
    return math.fsum(terms)


def evaluate(model):
    if model.open:
        model.open_pit()
    else:
        model.underground()
    blocks = list(model.blocks())
    disjoint(model.spec["blocks"])
    parts, checks, summary, groups = [], [], [], []
    totals = {u.name: [] for u in model.units}
    candidate_pairs = 0
    max_error = 0.
    for name, (rect, box, low, high), source in blocks:
        each = []
        for u in model.units:
            l, h = max(low, u.lo), min(high, u.hi)
            if h <= l or not geo.overlap(box, u.box):
                continue
            candidate_pairs += 1
            v = integrate_block(u, rect, l, h, model.ground)
            check = solid_check(u, rect, box, l, h, model.ground)
            err = abs(v-check)
            max_error = max(max_error, err)
            geo.need(math.isfinite(v) and math.isfinite(check) and err <= max(ABS, REL*max(v, check)),
                     f"块 {name} 在 {u.name} 的投影积分与三维裁剪复算不符，误差 {err:g} m³")
            if v > 0 or check > 0:
                checks.append([name, u.name, v, check, err])
            if v > 0:
                each.append(v)
                totals[u.name].append(v)
                parts.append(dict(id=name, group=u.name, volume_m3=v))
        total = math.fsum(each)
        geo.need(total <= source+tolerance(source), f"块 {name} 的分组合计超过原块体积")
        summary.append([name, source, total, source-total, len(each)])
    warnings = []
    for u in model.units:
        target = u.cut if model.ground else u.volume
        vol = math.fsum(totals[u.name])
        gap = target-vol
        geo.need(gap >= -tolerance(target), f"{u.name} 分块合计超过几何体积，检查重叠或精度")
        complete = abs(gap) <= tolerance(target)
        groups.append(dict(group=u.name, total_m3=vol, target_m3=target,
                           gap_m3=gap, coverage_complete=complete))
    target = math.fsum(g["target_m3"] for g in groups)
    total = math.fsum(p["volume_m3"] for p in parts)
    gap = target-total
    geo.need(gap >= -tolerance(target), "分块合计超过目标体积")
    covered = target > 0 and abs(gap) <= tolerance(target) and all(g["coverage_complete"] for g in groups)
    if not target:
        warnings.append("目标无正体积，不据此认定完整覆盖")
    elif not covered:
        warnings.append(f"供给块未完整覆盖全部分组，差额共 {gap:.9g} m³，不补成矿石或废石")
    warnings.append("交量只说明几何覆盖。沿用原块属性须有均质性依据，不能据此升级资源类别")
    if model.open:
        if not model.ground:
            warnings.append("缺少地形，交量针对理想终了包络")
        else:
            warnings.append("地形切方受设计顶界与输入三角面双重限制")
            if model.metrics["terrain_above_top_m"] > geo.EPS:
                warnings.append("地表局部高于设计顶界，上覆部分未计入")
        warnings.append("道路未嵌入，未改变坡面与交量")
    else:
        warnings.append("仅以采场直棱柱求交，井巷未扣量")
    result = dict(schema="3dmine-design-cutblocks/2", parts=parts, groups=groups, total_m3=total,
                  target_m3=target, gap_m3=gap, coverage_complete=covered, warnings=warnings,
                  basis="terrain" if model.ground else "ideal_pit" if model.open else "stopes",
                  candidate_pairs=candidate_pairs, max_check_error_m3=max_error,
                  tolerance=dict(relative=REL, absolute_m3=ABS, clip_m=TINY),
                  files=["cutblocks.json", "parts.csv", "per_block.csv", "per_group.csv"])
    tables = {
        "parts.csv": [["块号", "分组", "积分体积_m3", "三维复算_m3", "绝对偏差_m3"], *checks],
        "per_block.csv": [["块号", "原体积_m3", "交量_m3", "未计体积_m3", "正交量分组数"], *summary],
        "per_group.csv": [["分组", "交量_m3", "目标体积_m3", "差额_m3", "容差内覆盖"],
                          *[list(g.values()) for g in groups]],
    }
    return result, tables


def build(spec, out):
    """Write the geometric apportionment in a new directory and return JSON-safe values."""
    try:
        geo.need(isinstance(spec, dict) and spec.get("schema") == "3dmine-design/2",
                 "设计输入 schema 须为 3dmine-design/2")
        result, tables = evaluate(geo.Model(spec))
    except (KeyError, TypeError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError(f"切块输入缺项、类型或范围异常，{exc}") from exc
    data = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n"
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        with (out/name).open("x", encoding="utf-8-sig", newline="") as fp:
            csv.writer(fp).writerows([geo.col_safe(x) for x in row] for row in rows)
    (out/"cutblocks.json").write_text(data, encoding="utf-8")
    return result

