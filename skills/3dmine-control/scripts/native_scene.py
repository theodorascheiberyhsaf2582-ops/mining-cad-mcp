"""Derived axonometric assembly for H. Full engineering scenes stay separate."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import json
from struct import Struct

import native_cab as cab
import native_geometry as geom


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _orient(bounds, direction="iso", anchor=None):
    """H camera offsets apply only to the view, never to model coordinates."""
    lo, hi = bounds
    x, y, z = [(a + b) / 2 for a, b in zip(lo, hi)]
    ox, oy = cab.view_origin(bounds, anchor)
    x, y = x - ox, y - oy
    size = max(1.0, 1.18 * math.dist(lo, hi))
    if direction == "plan":
        return cab.view_config(bounds, anchor)
    # v = target to eye. Project +Z into image plane for an upright view.
    vectors = {"iso": (1, -1.4, 1.18), "front": (0, -1, 0), "side": (1, 0, 0)}
    v = vectors[direction]
    dx, dy, dz = [c / math.hypot(*v) for c in v]
    k = math.hypot(dx, dy)
    up = (-dz * dx / k, -dz * dy / k, k)
    eye = (x + 2.5*size*dx, y + 2.5*size*dy, z + 2.5*size*dz)
    return Struct("<11fB6d").pack(*eye, x, y, z, *up, size, size, 0, 0., 0., 1., 0., 25., 25.)


def _combine(sources):
    model = geom.Model([], [], {}, [])
    records, removed = [], []
    extent = None
    for key, source in sources:
        if key not in ("design", "road", "drifts", "drilling"):
            continue
        sig, raw = geom._source(source)
        records.append([key, sig])
        bbox = geom._bounds(raw)
        if key == "design":
            extent = bbox
        else:
            _require(extent is not None, "联合场景缺少设计图")
            # Source units must agree. Keep isolated survey sheets separate.
            for axis in range(2):
                _require(bbox[0][axis] <= extent[1][axis] and extent[0][axis] <= bbox[1][axis],
                         "配套图与设计平面范围不相交，需核对轴序和坐标基准。")
        prefix = {"design": "", "road": "R_", "drifts": "U_", "drilling": "G_"}[key]
        existing = set(model.strings) if key in ("road", "drifts") else set()
        closures = set(raw.closures)
        for i, item in enumerate(raw.strings, 1):
            if item in existing:
                continue
            name = geom._check_layer(prefix + item.layer)
            model.strings.append(geom.String(name, item.vertices))
            model.layers[name] = raw.layers[item.layer]
            if i in closures:
                model.closures.append(len(model.strings))
        for m in raw.meshes:
            if m.layer == "DTM" and key in ("design", "road"):
                removed.append(dict(scene=key, layer=m.layer, count=len(m.faces), reason="地表遮挡"))
                continue
            if key == "road" and m.layer == "PIT_SHELL":
                removed.append(dict(scene=key, layer=m.layer, count=len(m.faces), reason="重复坑壳"))
                continue
            layer = geom._check_layer(prefix + m.layer)
            faces = m.faces
            vertices = m.vertices
            if key == "design" and m.layer == "PIT_SHELL":
                z = max(p[2] for p in vertices)
                keep = tuple(f for f in faces if not all(vertices[j][2] == z for j in f))
                if keep and len(keep) != len(faces):
                    removed.append(dict(scene=key, layer=m.layer, count=len(faces) - len(keep),
                                        reason="最高水平封盖"))
                    used = sorted({j for f in keep for j in f})
                    index = {old: new for new, old in enumerate(used)}
                    vertices = tuple(vertices[j] for j in used)
                    faces = tuple(tuple(index[j] for j in f) for f in keep)
                    layer = "PIT_VIEW"
            model.meshes.append(geom.Mesh(layer, vertices, faces))
            model.layers[layer] = ((196, 155, 101) if layer == "PIT_VIEW" else
                                   (66, 185, 192) if key == "drifts" else
                                   (224, 182, 70) if key == "road" else
                                   raw.layers[m.layer])
    _require(extent and (model.meshes or model.strings), "设计几何为空")
    return model, records, removed


def combined_source(sources):
    model, records, removed = _combine(sources)
    version = hashlib.sha256(json.dumps(records, ensure_ascii=True).encode()).hexdigest()
    return version, model, records, removed


def assembly(sources, out: Path, *, create=False):
    """Regenerate against all sources, even when verifying a pre-existing assembly."""
    version, model, records, removed = combined_source(sources)
    files = geom._render(model)
    members = cab.unpack(files[cab.PROJECT])
    bounds = geom._bounds(model)
    anchor = geom._anchor(model)
    members[cab.CONFIG] = _orient(bounds, anchor=anchor)
    files[cab.PROJECT] = cab.pack(members)
    legacy = False
    if not create and cab.view_origin(bounds, anchor) != cab.view_origin(bounds):
        geom._plain(out, directory=True)
        prior = geom._bytes(out / cab.PROJECT, 65*1024**2)
        if prior != files[cab.PROJECT]:
            # Only accept the exact previous deterministic project AND manifest.
            members[cab.CONFIG] = _orient(bounds)
            files[cab.PROJECT] = cab.pack(members)
            legacy = True
    report = geom._summary(version, model, files, legacy_camera=legacy)
    report.update(sources=records, visibility_changes=removed, scope=(
        "联合场景仅供观察。正交轴测，原坐标。图层 R、U、G 前缀分别表示道路、井巷和钻孔。"
        "省去遮挡地表与坑顶水平封盖，合并完全重合的同名辅助线。"
        "禁止以此场景的开口面或叠合体计算工程量。完整几何见分项场景。"))
    files["manifest.json"] = geom._manifest(report)
    if create:
        out.mkdir()
        for name, data in files.items():
            with (out / name).open("xb") as fd:
                fd.write(data)
    geom._plain(out, directory=True)
    _require({p.name for p in out.iterdir()} == set(files), "联合场景缺少或新增了文件")
    for name, data in files.items():
        _require(geom._bytes(out / name, 65*1024**2) == data, "联合场景与本轮源图不一致")
    unpacked = cab.unpack(geom._bytes(out / cab.PROJECT, 65*1024**2))
    if model.strings:
        _require(geom._read_strings(unpacked[cab.STRINGS]) == model.strings, "联合点线回读不符")
    if model.meshes:
        _require(geom._read_meshes(unpacked[cab.MESHES]) == model.meshes, "联合网格回读不符")
    return report
