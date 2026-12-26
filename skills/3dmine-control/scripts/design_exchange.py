"""Reproducible block and clipped-solid exchange for 3DMine design v2.

Each non-empty convex component owns a mesh, even when neighbours touch.
All units are metres. No block-model API or GUI is invoked.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import bundle_dxf
import design_calc as calc
import design_capacity as capacity
import design_cutblocks as cut
import design_geometry as geo
from design_geometry import need
from design_inputs import safe_cell

NUMERIC = "x y z dx dy dz code material_code category_code density grade_pct".split()
MATERIAL = {"ore": 1, "waste": 2}
PALETTE = {"ORE": 1, "WASTE": 4, "LOW": 2, "EXCL": 6}
MAX_BYTES = 12 * 1024**2
EPS = cut.TINY


def _write_csv(file, rows):
    with file.open("x", encoding="utf-8-sig", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=list(rows[0]))
        out.writeheader()
        for row in rows:
            out.writerow({k: safe_cell(v) for k, v in row.items()})


def _centres(spec, out):
    categories, entries = {}, {}
    with (out / "numeric.csv").open("x", newline="", encoding="ascii") as stream:
        writer = csv.writer(stream)
        for i, b in enumerate(spec["blocks"], 1):
            c = categories.setdefault(b["category"], len(categories)+1)
            label = b["material"].upper()
            row = dict(code=i, id=b["id"], material_code=MATERIAL[b["material"]],
                       category_code=c, **{k: b[k] for k in NUMERIC if not k.endswith("code")},
                       material=b["material"], category=b["category"],
                       source=b.get("source", ""), source_id=b.get("source_id", ""),
                       layer=f"RAW_{label}_C{c:03d}")
            need(b["id"] not in entries, "块号重复")
            entries[b["id"]] = row
            writer.writerow([row[k] for k in NUMERIC])
    return categories, entries


def _box(rectangle, lo, hi):
    lower, upper = geo.on_z(rectangle, lo), geo.on_z(rectangle, hi)
    walls = [[a, b, d, c] for (a, b), (c, d) in zip(geo.edges(lower), geo.edges(upper))]
    return [lower[::-1], upper, *walls]


def _clip(faces, signed):
    """Keep signed >= 0. Opposite half-edges reuse the exact same intercept."""
    if not faces:
        return []
    distances = {p: signed(p) for face in faces for p in face}
    if max(distances.values()) <= EPS:
        return []
    if min(distances.values()) >= -EPS:
        return faces
    for p, d in distances.items():
        if abs(d) <= EPS:
            distances[p] = 0.
    sections, clipped = {}, []
    for face in faces:
        ring = []
        for p, q in geo.edges(face):
            a, b = distances[p], distances[q]
            if a >= 0:
                ring.append(p)
            if a*b < 0:
                pair = (p, q) if p < q else (q, p)
                if pair not in sections:
                    sections[pair] = geo.at(p, q, a/(a-b))
                ring.append(sections[pair])
        if len(ring) >= 3:
            clipped.append(ring)
    # In a convex polyhedron a proper plane cut leaves exactly one cycle.
    edges = Counter(edge for face in clipped for edge in geo.edges(face))
    rim = {}
    for p, q in edges:
        need(edges[p, q] == 1 and p != q, "裁切留下重叠边或退化边")
        if (q, p) not in edges:
            need(q not in rim, "切口发生分叉")
            rim[q] = p
    need(len(rim) >= 3, "切口不能形成封面")
    cap = [next(iter(rim))]
    while rim:
        need(cap[-1] in rim, "切口不连通")
        p = rim.pop(cap[-1])
        if p == cap[0]:
            need(not rim, "同一凸体出现多个切口")
            break
        cap.append(p)
    need(p == cap[0], "封面不闭合")
    return [*clipped, cap]


def _regions(unit, block, model, terrain_ids):
    rect, box, low, high = block
    l, h = max(unit.lo, low), min(unit.hi, high)
    if h <= l or not geo.overlap(box, unit.box):
        return
    shell = _box(rect, l, h)
    k = unit.run_per_m
    for a, b in geo.edges(unit.foot):
        shell = _clip(shell, lambda p: (geo.side(a, b, p)+(p[2]-unit.lo)*k)/math.hypot(1., k))
        if not shell:
            return
    if not model.ground:
        yield 0, shell
        return
    patches = list(model.ground.candidates(box))
    need(patches, "坑内块缺地形覆盖")
    if all(z >= h for f in patches for x, y, z in f.triangle):
        yield 0, shell
        return
    # Each TIN triangle defines a vertical prism. Its top is the true affine
    # plane of that triangle. Different prisms have disjoint interiors.
    for f in patches:
        piece = shell
        for a, b in geo.edges(f.triangle):
            piece = _clip(piece, lambda p: geo.side(a, b, p))
            if not piece:
                break
        if piece:
            scale = math.hypot(1., f.grad_x, f.grad_y)
            piece = _clip(piece, lambda p: (f.z(p)-p[2])/scale)
            if piece:
                yield terrain_ids[id(f)], piece


def _normal(t):
    a, b, c = t
    return cut.cross(cut.delta(b, a), cut.delta(c, a))


def _triangles(faces):
    for face in faces:
        need(len(set(face)) == len(face) >= 3, "存在重复顶点或残缺面")
        # Avoid a short diagonal when the cut passes close to a corner.
        def fan(i):
            seq = face[i:] + face[:i]
            return [(seq[0], a, b) for a, b in geo.pairs(seq[1:])]
        def quality(tris):
            return min(math.hypot(*_normal(t))/max(math.dist(p, q) for p, q in geo.edges(t))
                       for t in tris)
        yield from max((fan(i) for i in range(len(face))), key=quality)


def _volume(triangles):
    """Prove closed oriented manifold incidence and convex support per mesh."""
    nodes = set(p for t in triangles for p in t)
    need(4 <= len(nodes) <= geo.LIMIT and 4 <= len(triangles) <= geo.LIMIT,
         "单实体顶点或三角面数量越界")
    need(all(math.isfinite(x) for p in nodes for x in p), "实体有非有限坐标")
    need(len({frozenset(t) for t in triangles}) == len(triangles), "实体有重复三角面")
    edges = Counter(edge for t in triangles for edge in geo.edges(t))
    need(all(a != b and n == edges[b, a] == 1 for (a, b), n in edges.items()),
         "网面有开口、非流形边或方向不一致")
    need(len(nodes)-len(edges)//2+len(triangles) == 2, "欧拉示性数异常")
    # Each vertex link must form one cycle, not two shells pinched at a node.
    links = defaultdict(dict)
    for t in triangles:
        for v, a, b in (t, t[1:]+t[:1], t[2:]+t[:2]):
            links[v][a] = b
    for cycle in links.values():
        start = x = next(iter(cycle))
        while x in cycle:
            x = cycle.pop(x)
        need(x == start and not cycle, "顶点邻面不成单环")
    todo = [next(iter(nodes))]
    connected = set(todo)
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
    while todo:
        new = graph[todo.pop()] - connected
        connected.update(new)
        todo.extend(new)
    need(connected == nodes, "单网存在分离壳体")
    # Translation before determinants avoids catastrophic cancellation at
    # survey coordinates, especially in zone-prefixed eastings.
    origin = cut.center(sorted(nodes))
    eps = max(EPS*8, 32*math.ulp(max(abs(x) for p in nodes for x in p)))
    terms = []
    for tri in triangles:
        a = tri[0]
        n = _normal(tri)
        size = math.hypot(*n)
        need(size > 0, "实体退化三角面")
        dist = cut.dot(n, cut.delta(a, origin))
        need(dist > 0, "实体面朝内或体积不可分辨")
        need(all(cut.dot(n, cut.delta(p, a)) <= size*eps for p in nodes),
             "顶点越出支撑面，实体非凸或坐标精度不足")
        terms.append(dist/6)
    volume = math.fsum(terms)
    need(math.isfinite(volume) and volume > 0, "无有效正体积")
    return volume


def _equal(actual, expected, label):
    error = abs(actual-expected)
    need(math.isfinite(error) and error <= cut.tolerance(abs(expected)),
         f"{label} 超差，读数 {actual:.15g}，对照 {expected:.15g}")
    return error


def _ascii(*fields):
    return ("".join((format(x, ".17g") if type(x) is float else str(x)) + "\r\n"
                    for x in fields)).encode("ascii")


def _header(layers):
    data = bytearray(_ascii(0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009",
                            0, "ENDSEC", 0, "SECTION", 2, "TABLES",
                            0, "TABLE", 2, "LTYPE", 70, 1, 0, "LTYPE", 2, "CONTINUOUS",
                            70, 0, 3, "Solid line", 72, 65, 73, 0, 40, 0, 0, "ENDTAB",
                            0, "TABLE", 2, "LAYER", 70, len(layers)+1))
    for name, color in [("0", 7), *layers.items()]:
        data.extend(_ascii(0, "LAYER", 2, name, 70, 0, 62, color, 6, "CONTINUOUS"))
    data.extend(_ascii(0, "ENDTAB", 0, "ENDSEC", 0, "SECTION", 2, "BLOCKS",
                       0, "ENDSEC", 0, "SECTION", 2, "ENTITIES"))
    return data


def _encode(layer, triangles):
    vertices = dict.fromkeys(p for t in triangles for p in t)
    data = bytearray(_ascii(0, "POLYLINE", 8, layer, 66, 1, 70, 64,
                            71, len(vertices), 72, len(triangles), 10, 0, 20, 0, 30, 0))
    for i, p in enumerate(vertices, 1):
        vertices[p] = i
        data.extend(_ascii(0, "VERTEX", 8, layer, 70, 192, 10, p[0], 20, p[1], 30, p[2]))
    for a, b, c in triangles:
        data.extend(_ascii(0, "VERTEX", 8, layer, 70, 128, 10, 0, 20, 0, 30, 0,
                           71, vertices[a], 72, vertices[b], 73, vertices[c]))
    data.extend(_ascii(0, "SEQEND", 8, layer))
    return data, len(vertices)


def read_meshes(path):
    """Read independent indexed entities without welding across coincident faces."""
    refs, result = {}, {}
    groups, _ = bundle_dxf._read(Path(path), meshes=refs)
    for layer, entities in groups.items():
        for entity, ref in zip(entities, refs[layer], strict=True):
            need(ref and entity.kind == "faces", "DXF 含非 POLYFACE 实体")
            n, vertex_count, face_count = ref
            item = result.setdefault(n, dict(layer=layer, vertices=vertex_count, faces=face_count,
                                             triangles=[]))
            item["triangles"].append(entity.nodes)
    meshes = []
    for n in range(1, len(result)+1):
        item = result[n]
        tris = item["triangles"]
        need(len(tris) == item["faces"] and len(set(p for t in tris for p in t)) == item["vertices"],
             "读回有重复顶点或网面数不符")
        item["volume_m3"] = _volume(tris)
        meshes.append(item)
    return meshes


class _Batches:
    def __init__(self, folder, stem):
        self.folder, self.stem = folder, stem
        self.data, self.layers, self.queue = bytearray(), {}, []
        self.batches = []

    def current(self):
        i = len(self.batches)+1
        return self.stem + ("" if i == 1 else f"_{i:04d}") + ".dxf"

    def add(self, model, faces, layer, bucket):
        local = list(_triangles(faces))
        local_v = _volume(local)
        world = [tuple(model.world(p) for p in tri) for tri in local]
        v = _volume(world)
        _equal(v, local_v, "世界坐标转换")
        need(len(layer) <= 31, "图层名超出 R12 限制")
        data, nv = _encode(layer, world)
        if self.data and (len(self.data)+len(data) > MAX_BYTES
                          or (len(self.layers) >= 120 and layer not in self.layers)):
            self.flush()
        need(len(data) <= MAX_BYTES, "单体超过交换文件上限，请拆分源几何")
        self.layers[layer] = PALETTE[bucket]
        self.data.extend(data)
        self.queue.append((layer, world))
        return dict(file=self.current(), entity=len(self.queue), vertices=nv, faces=len(local),
                    local_m3=local_v, dxf_m3=v)

    def flush(self):
        if not self.queue:
            return
        target = self.folder / self.current()
        with target.open("xb") as f:
            f.write(_header(self.layers))
            f.write(self.data)
            f.write(_ascii(0, "ENDSEC", 0, "EOF"))
        meshes = read_meshes(target)
        need(len(meshes) == len(self.queue), "DXF 读回实体数不符")
        for m, (layer, triangles) in zip(meshes, self.queue):
            need(m["layer"] == layer and m["triangles"] == triangles,
                 "DXF 顶点、面序或图层与导出值不符")
        self.batches.append(dict(file=target.name, entities=len(meshes), layers=list(self.layers),
                                 faces=sum(m["faces"] for m in meshes),
                                 volume_m3=math.fsum(m["volume_m3"] for m in meshes)))
        self.data.clear()
        self.layers.clear()
        self.queue.clear()


def _digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _load(path):
    def unique(items):
        result = {}
        for k, v in items:
            need(k not in result, f"{path.name} 字段重复 {k[:60]}")
            result[k] = v
        return result

    def reject(value):
        raise ValueError(f"{path.name} 存在非有限数 {value}")

    with path.open(encoding="utf-8-sig") as f:
        return json.load(f, object_pairs_hook=unique, parse_constant=reject)


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def _source(folder, tmp, spec):
    """Reproduce versioned ledgers instead of trusting stale or edited totals."""
    inputs = {}
    file = folder / "design.json"
    if file.is_file():
        inputs["design.json"] = _digest(file)
        source = _load(file)
        need(spec is None or spec == source, "传入方案与 design.json 不符")
        spec = source
    need(isinstance(spec, dict) and spec.get("schema") == "3dmine-design/2",
         "缺少 3dmine-design/2 方案")
    m = geo.Model(spec)
    rings = m.open_pit() if m.open else m.underground()
    m.choose()
    m.section(rings)
    inputs["geometry/design.dxf"] = hashlib.sha256(m.dxf()).hexdigest()
    info = folder / "geometry/geometry.json"
    inputs["geometry/geometry.json"] = _digest(info)
    g = _load(info)
    need(g.get("schema") == "3dmine-design-geometry/2" and g["name"] == m.name and
         g["mode"] == spec["mode"] and g["crs"] == m.crs and g["z_datum"] == m.datum and
         g["units"] == "m" and g["groups"] == m.details and g["selection"] == m.selection
         and g["metrics"] == m.metrics,
         "几何成果与当前设计不符")
    cuts = cut.build(spec, tmp / "cut")
    parts = calc.build_parts(spec, cuts, tmp / "parts")
    cap = capacity.build(spec, parts, tmp / "parts/groups.csv", tmp / "capacity")
    for path in tmp.glob("*/*"):
        if path.is_file():
            inputs[path.relative_to(tmp).as_posix()] = _digest(path)
    _validate_sources(folder, inputs)
    return m, cuts, parts, cap, inputs


def _validate_sources(folder, expected):
    for rel in ("capacity/分组调整.csv", "capacity/能力约束试算.csv"):
        need(rel in expected or not (folder/rel).exists(), f"目录中有失效的能力试算表 {rel}")
    for rel, digest in expected.items():
        path = folder / rel
        need(path.is_file() and _digest(path) == digest,
             f"源成果缺失或与同版复算不一致，请重建整套方案。文件 {rel}")


def _years(table, schedules, ratio):
    result = defaultdict(list)
    listed = ((r["year"], g) for r in schedules for g in r["groups"])
    for row, (year, group) in zip(_rows(table), listed, strict=True):
        need(int(row["year"]) == year, "年份次序与分组表不符")
        result[group].append([year, float(row[ratio])])
    for group, pairs in result.items():
        _equal(math.fsum(v for _, v in pairs), 1., group+" 年度比例")
    return result


def _summarize(m, folder, parts, cap, cuts, pairs, prefixes):
    scheduled = _years(folder/"parts/allocation.csv", parts["schedule"], "share")
    adjusted = (_years(folder/"capacity/分组调整.csv", cap["scenario"], "fraction")
                if cap["scenario"] else {})
    groups = {u.name: u for u in m.units}
    covered = {g["group"]: g for g in cuts["groups"]}
    by_group = defaultdict(list)
    for pair in pairs:
        by_group[pair["group"]].append(pair)
    summary = []
    order = m.spec["production"]["order"]
    for i, (name, c, p) in enumerate(zip(order, cap["groups"], _rows(folder/"parts/groups.csv"),
                                          strict=True), 1):
        need(name == c["group"] and name in groups, "能力分组与设计不符")
        rows = by_group[name]
        total = math.fsum(r["dxf_m3"] for r in rows)
        cut_ref = covered[name]
        _equal(total, cut_ref["total_m3"], name+" 交量合计")
        _equal(total, float(p["total_m3"]), name+" 计量合计")
        values = {}
        for key in ("ore", "waste", "excluded"):
            matches = [r for r in rows if r["class"] == key]
            values[key+"_m3"] = math.fsum(r["dxf_m3"] for r in matches)
            values[key+"_t"] = math.fsum(r["dxf_t"] for r in matches)
        for k, val in values.items():
            _equal(val, float(p[k]), name+" 计量 "+k)
            _equal(val, c[k], name+" 能力 "+k)
        u = groups[name]
        summary.append(dict(sequence=i, group=name, layer_prefix=prefixes[name],
                            zmin=u.lo, zmax=u.hi, pairs=len(rows), pieces=sum(r["pieces"] for r in rows),
                            target_m3=cut_ref["target_m3"], cut_m3=cut_ref["total_m3"],
                            parts_m3=float(p["total_m3"]), dxf_m3=total,
                            gap_m3=cut_ref["target_m3"]-total, coverage_complete=cut_ref["coverage_complete"],
                            **values, baseline_year_fraction=json.dumps(scheduled.get(name, [])),
                            capacity_year_fraction=json.dumps(adjusted[name]) if name in adjusted else ""))
    # Empty geometric groups can legitimately be absent from the mining order.
    # Preserve their uncovered target, without manufacturing a scheduled row.
    for name, u in groups.items():
        if name in order:
            continue
        ref = covered[name]
        need(not by_group[name] and ref["total_m3"] == 0., "正交量分组漏列采序 "+name)
        summary.append(dict(sequence=None, group=name, layer_prefix=prefixes[name],
                            zmin=u.lo, zmax=u.hi, pairs=0, pieces=0, target_m3=ref["target_m3"],
                            cut_m3=0., parts_m3=None, dxf_m3=0., gap_m3=ref["target_m3"],
                            coverage_complete=ref["coverage_complete"],
                            ore_m3=0., ore_t=0., waste_m3=0., waste_t=0., excluded_m3=0.,
                            excluded_t=0., baseline_year_fraction="[]", capacity_year_fraction=""))
    return summary


def _export(folder, out, model, cuts, parts, cap, source_hashes):
    categories, entries = _centres(model.spec, out)
    index = {id(f): i for i, f in enumerate(model.ground, 1)}
    prefixes = {u.name: "CUT_" + (u.name if model.open else f"ST{i:03d}")
                for i, u in enumerate(model.units, 1)}
    baseline = {(c["id"], c["group"]): (c["volume_m3"], r)
                for c, r in zip(cuts["parts"], _rows(folder/"parts/blocks.csv"), strict=True)}
    labels = {"ore": "ORE", "waste": "WASTE", "below_cutoff": "LOW", "excluded_category": "EXCL"}
    raw, clipped = _Batches(out, "blocks"), _Batches(out, "cut")
    pieces, pairs = [], []
    for name, block, source in model.blocks():
        rect, box, lo, hi = block
        row = entries[name]
        info = raw.add(model, _box(rect, lo, hi), row["layer"], row["material"].upper())
        _equal(info["dxf_m3"], source, "原块 "+name)
        row.update(**info, source_m3=source)
        volumes = []
        for unit in model.units:
            key = (name, unit.name)
            regions = list(_regions(unit, block, model, index))
            if not regions:
                continue
            need(key in baseline, f"裁出未列入交量表的块 {key}")
            ref, refrow = baseline.pop(key)
            bucket = refrow["bucket"]
            label = labels[bucket]
            layer = f"{prefixes[unit.name]}_{label}_C{row['category_code']:03d}"
            record = dict(code=row["code"], id=name, group=unit.name, layer=layer,
                          material=row["material"], category=row["category"], bucket=bucket,
                          grade_pct=row["grade_pct"], density=row["density"])
            readings = []
            for j, (tin, shell) in enumerate(regions, 1):
                try:
                    info = clipped.add(model, shell, layer, label)
                except ValueError as exc:
                    raise ValueError(f"块 {name} 分组 {unit.name} 地形面 {tin}，{exc}") from exc
                readings.append(info["dxf_m3"])
                pieces.append(dict(**record, piece=j, terrain_triangle=tin, **info,
                                   dxf_t=info["dxf_m3"]*row["density"]))
            total = math.fsum(readings)
            volumes.append(total)
            delta = _equal(total, ref, f"交量 {key}")
            _equal(total, float(refrow["raw_volume_m3"]), f"原交量 {key}")
            measured = float(refrow["volume_m3"])
            _equal(total, measured, f"计量 {key}")
            tonnes = total*row["density"]
            _equal(tonnes, float(refrow["tonnes"]), f"吨位 {key}")
            pairs.append(dict(**record, pieces=len(readings), cut_m3=ref, parts_m3=measured,
                              dxf_m3=total, abs_error_m3=delta, dxf_t=tonnes,
                              parts_t=float(refrow["tonnes"]),
                              **{"class": bucket if label in ("ORE", "WASTE") else "excluded"}))
        row.update(cut_dxf_m3=math.fsum(volumes), groups=len(volumes))
        need(row["cut_dxf_m3"] <= source+cut.tolerance(source), "累计交量超过原块 "+name)
    if baseline:
        raise ValueError(f"缺少裁切实体 {next(iter(baseline))}，请核对薄层与几何容差")
    raw.flush()
    clipped.flush()
    centres = list(entries.values())
    for row, ref in zip(centres, _rows(folder/"parts/remainder.csv"), strict=True):
        _equal(row["cut_dxf_m3"], float(ref["used_m3"]), "累计计量 "+row["id"])
        _equal(row["dxf_m3"], float(ref["original_m3"]), "原块计量 "+row["id"])
    summary = _summarize(model, folder, parts, cap, cuts, pairs, prefixes)
    for file, rows in [("centroids.csv", centres), ("pieces.csv", pieces),
                       ("pairs.csv", pairs), ("groups.csv", summary)]:
        _write_csv(out/file, rows)
    full = math.fsum(b["volume_m3"] for b in raw.batches)
    total = math.fsum(b["volume_m3"] for b in clipped.batches)
    _equal(full, parts["metrics"]["original_m3"], "原块总量")
    _equal(total, cuts["total_m3"], "交量总量")
    _equal(total, parts["metrics"]["total_m3"], "计量总量")
    warnings = list(cuts["warnings"]) + [
        "原块与交量为独立图纸。共面邻体各有封面，禁止跨网焊接顶点或累加重复界面面积。",
        "年度分配为分组数量比例，无法据此确定年末空间推进界。",
        "仅检查交换文件的离线读回。原生块属性、选集、另存和切割须在软件内另验。"]
    outputs = {p.name: _digest(p) for p in sorted(out.iterdir())}
    return dict(schema="3dmine-design-exchange/2", name=model.name, mode=model.spec["mode"],
                crs=model.crs, z_datum=model.datum, units="m", basis=cuts["basis"],
                blocks=len(centres), pairs=len(pairs), pieces=len(pieces), original_m3=full,
                total_m3=total, target_m3=cuts["target_m3"], coverage_complete=cuts["coverage_complete"],
                max_error_m3=max(r["abs_error_m3"] for r in pairs), groups=summary,
                numeric_columns=NUMERIC, material_codes=MATERIAL, category_codes=categories,
                colors=PALETTE, raw_batches=raw.batches, cut_batches=clipped.batches,
                tolerance=cuts["tolerance"], warnings=warnings, sources=source_hashes,
                sha256=outputs, files=[*outputs, "exchange.json"])


def build(folder, out, *, spec=None):
    """Verify the package and publish a new exchange directory only on success."""
    folder, out = Path(folder).resolve(strict=True), Path(out).absolute()
    if out.exists() or out.is_symlink():
        raise FileExistsError(f"输出路径已存在 {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="exchange-", dir=out.parent) as temp:
            tmp = Path(temp)
            model, cuts, parts, cap, hashes = _source(folder, tmp, spec)
            dest = tmp/"data"
            dest.mkdir()
            result = _export(folder, dest, model, cuts, parts, cap, hashes)
            _validate_sources(folder, hashes)
            with (dest/"exchange.json").open("x", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write("\n")
            if out.exists() or out.is_symlink():
                raise FileExistsError(f"输出路径已存在 {out}")
            dest.rename(out)
            return result
    except (KeyError, IndexError, TypeError, ArithmeticError, csv.Error) as exc:
        raise ValueError(f"交换源数据不完整、异常或几何不可分辨，{exc}") from exc


def main():
    parser = argparse.ArgumentParser(description="复核方案并新建原块及裁切实体交换目录")
    parser.add_argument("folder", type=Path, help="含 design.json 及配套成果的方案目录")
    parser.add_argument("out", type=Path, help="尚不存在的输出目录")
    args = parser.parse_args()
    try:
        r = build(args.folder, args.out)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: r[k] for k in ("blocks", "pairs", "pieces", "original_m3",
                                        "total_m3", "max_error_m3", "files")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
