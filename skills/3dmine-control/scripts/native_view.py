"""Derive an H view from pinned source geometry or the original centroid table.

Selections and sections are working copies. They never replace a design, a
resource estimate, or the presentation and evidence in a sealed project.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

import h_session
import native_cab as cab
import native_geometry as geo
import native_project as project
import native_return
import native_scene
import native_subset
import native_surface

need = project.need
GRID_KEYS = frozenset(("material","category","min_grade","max_grade","min_z","max_z"))
GEO_KEYS = frozenset(("layers", "section_axis", "coordinate"))
DIRECTIONS = ("default", "plan", "iso", "side", "front")
VIEW_ONLY = "仅用于观察与另存核对。点、线、网沿用源坐标，不能将切片、叠合图或筛选原块计作可采量。"


@dataclass
class Render:
    payload: bytes
    model: geo.Model | None
    source_hash: str
    direction: str
    bounds: list | None
    details: dict


def _manifest(result):
    need(result["ok"], "完整原生基线不可用。")
    raw = geo._bytes(Path(result["folder"]) / project.MANIFEST, 16*1024**2)
    need(geo._digest(raw) == result["native_sha256"], "交付基线已变化。")
    return json.loads(raw)


def _source(p, scene, manifest):
    rows = {s["key"]: s for s in manifest["scenes"]}
    need(scene in rows, "请从本轮清单选择几何场景。")
    row = rows[scene]
    if scene == "overview":
        sources = [(k, p / rows[k]["source"]) for k, _ in row["source"]]
        sig, model, _, _ = native_scene.combined_source(sources)
    else:
        sig, model = geo._source(p / row["source"])
    need(sig == row["source_sha256"], "生成视图前源图已变化。")
    return sig, model


def inspect(p, scene, expected_sha256=None, native_sha256=None, offset=0, limit=48):
    result = project.verify(p, expected_sha256, native_sha256)
    manifest = _manifest(result)
    info = dict(ok=True, project=p.name, scene=scene, teaching=result["teaching"],
                baseline_sha256=result["baseline_sha256"], native_sha256=result["native_sha256"])
    if scene in ("model", "block_surface"):
        need(manifest["blocks"] and not offset, "未形成原块表或不支持当前分页。")
        data = native_subset.catalog(p / project.GRID)
        need(data["source_sha256"] == manifest["blocks"]["source_sha256"], "原块表有变化。")
        return {**info, "model":data, "note":VIEW_ONLY}
    sig, model = _source(p, scene, manifest)
    stats = geo._summary(sig, model, {})
    layers = [dict(layer=k, **v) for k,v in sorted(stats["by_layer"].items())]
    rows = layers[offset:offset+limit]
    return dict(**info, source_sha256=sig, bounds_xyz=stats["bounds_xyz"], layers=rows, total_layers=len(layers),
                next_offset=(offset+len(rows) if offset+len(rows) < len(layers) else None),
                counts={k:stats[k] for k in ("points","lines","meshes","faces")}, note=VIEW_ONLY)


def _focus(model, layers):
    if not layers:
        return model
    names = set(layers)
    need(names <= model.layers.keys(), "选择的图层不在本场景内。")
    selected = [(i, s) for i, s in enumerate(model.strings, 1) if s.layer in names]
    closed = set(model.closures)
    meshes = [m for m in model.meshes if m.layer in names]
    need(selected or meshes, "所选图层没有几何对象。")
    return geo.Model([s for i,s in selected], meshes,
                     {k:v for k,v in model.layers.items() if k in names},
                     [n for n,(i,_) in enumerate(selected, 1) if i in closed])


def _check_selection(scene, direction, select):
    """Enforce the same domain even when a selection comes from an on-disk receipt."""
    need(type(select) is dict and direction in DIRECTIONS, "视图请求格式有误。")
    if scene in ("model", "block_surface"):
        need(select.keys() <= GRID_KEYS and (scene != "model" or direction == "default"), "块体仅接受原块属性条件。")
        return
    need(select.keys() <= GEO_KEYS, "几何场景不可使用块体条件。")
    if "layers" in select:
        names = select["layers"]
        need(type(names) is list and 1 <= len(names) <= 128 and
             all(type(k) is str and 1 <= len(k) <= 128 for k in names) and len(set(names)) == len(names),
             "请选择 1 至 128 个不重复的图层。")
    need(("section_axis" in select) == ("coordinate" in select), "请同时指定剖切轴与坐标。")
    if "section_axis" in select:
        need(select["section_axis"] in ("x","y","z") and type(select["coordinate"]) in (int,float)
             and abs(select["coordinate"]) <= 1e9, "请核对剖切轴和坐标。")


def render(p, result, scene, direction, select, *, legacy_camera=False):
    _check_selection(scene, direction, select)
    manifest = _manifest(result)
    output = Path(result["folder"])
    if scene == "model":
        data = manifest["blocks"]
        need(data, "本轮无可用原块文件。")
        if select:
            raw, info = native_subset.select(p / project.GRID, **select)
            need(info["source_sha256"] == data["source_sha256"] and info["sha256"] == geo._digest(raw),
                 "筛选后原始质心或 BLK 校验不符。")
        else:
            raw = geo._bytes(output / "model.blk", h_session.LIMIT)
            need(geo._digest(raw) == data["sha256"], "原始 BLK 与基线不符。")
            info = data
        return Render(raw, None, data["source_sha256"], direction, None, info)
    if scene == "block_surface":
        need(manifest["blocks"], "本轮没有原块模型。")
        sig,model,extra = native_surface.surface(p / project.GRID, **select)
        need(sig == manifest["blocks"]["source_sha256"], "原块表已变化。")
    else:
        sig, model = _source(p, scene, manifest)
        model = _focus(model, select.get("layers"))
        extra = {}
    if "section_axis" in select:
        from native_section import section
        axis = select["section_axis"]
        model, extra["section"] = section(model, axis, select["coordinate"])
        if direction == "default":
            direction = {"x":"side", "y":"front", "z":"plan"}[axis]
    if not select and scene != "block_surface":
        # Match the original scene byte for byte, including the overview camera.
        row = next(s for s in manifest["scenes"] if s["key"] == scene)
        raw = geo._bytes(output / scene / cab.PROJECT, 65*1024**2)
        need(geo._digest(raw) == row["files"][cab.PROJECT], "场景文件已发生变化。")
    else:
        raw = geo._render(model, legacy_camera=legacy_camera)[cab.PROJECT]
        if scene in ("overview","block_surface") and direction == "default":
            direction = "iso"
    members = cab.unpack(raw)
    strings = geo._read_strings(members[cab.STRINGS]) if cab.STRINGS in members else []
    meshes = geo._read_meshes(members[cab.MESHES]) if cab.MESHES in members else []
    need(strings == model.strings and meshes == model.meshes, "工作副本几何回读不一致。")
    stats = geo._summary(sig, model, {})
    info = {k:stats[k] for k in ("points","lines","meshes","faces","layers","bounds_xyz")}
    info.update(**extra, note=VIEW_ONLY)
    return Render(raw, model, sig, direction, stats["bounds_xyz"], info)


def create(p, scene, expected_sha256=None, native_sha256=None, direction="default",
           open_in_3dmine=False, **selection):
    result = project.verify(p, expected_sha256, native_sha256)
    view = render(p, result, scene, direction, selection)
    return h_session.work_copy(view.payload, project.side_root(p, project.RUNS), result, scene,
                               direction=view.direction, bounds=view.bounds, selection=selection,
                               details=view.details, open_in_3dmine=open_in_3dmine)


def replay(p, result, scene, req):
    """Reconstruct the requested scope from sealed sources, never from returned geometry."""
    need(req["project"] == p.name and req["scene"] == scene and
         req["baseline_sha256"] == result["baseline_sha256"] and req["native_sha256"] == result["native_sha256"],
         "运行编号与项目、场景或基线不一致。")
    rule = req.get("camera_rule", "centre")
    need(rule in ("centre", "first_vertex"), "未知视图定位方式。")
    legacy = rule == "centre"
    ref = req.get("reopened_from") or {}
    scope_rule = ref.get("scope_camera_rule", rule)
    need(scope_rule in ("centre", "first_vertex"), "未知来源视图定位方式。")
    view = render(p, result, scene, req["direction"], req.get("selection", {}),
                  legacy_camera=scope_rule == "centre")
    if req.get("reopened_from"):
        # Scope always traces back to the verified design. No file is accepted
        # as a replacement for the authoritative original.
        ref = req["reopened_from"]
        need(geo._digest(view.payload) == ref["scope_sha256"] and
             re.fullmatch(r"[a-f0-9]{64}",ref["return_sha256"]), "回读范围与来源不符。")
        need(re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{12}",req["run_id"]), "运行编号无效。")
        marker = "m"+req["run_id"][-7:]
        filename = marker + (".blk" if scene == "model" else ".3dp")
        copy = project.side_root(p,project.RUNS) / req["run_id"] / filename
        data = geo._bytes(copy,h_session.LIMIT)
        need(geo._digest(data)==req["copy_sha256"], "重开的工作副本已变化，改用最初的范围编号核对。")
        if scene == "model":
            need(data == view.payload, "回读原块内容已变化。")
        else:
            s,m,_,_,_ = native_return._decode(data)
            geo._compare_geometry(view.model,s,m,by_layer=True)
        return view
    need(geo._digest(view.payload) == req["source_sha256"], "筛选范围与记录不符。")
    raw = view.payload
    if scene != "model":
        raw, _ = h_session._stamped(raw, "m"+req["run_id"][-7:], view.direction, view.bounds,
                                    legacy_camera=legacy)
    need(geo._digest(raw) == req["copy_sha256"], "无法从原项目重现同一运行副本。")
    return view



def rebuild_return(p, result, scene, req, path, return_sha256):
    """Read and validate the return, keeping its coordinates but no untrusted CAB metadata."""
    view = replay(p,result,scene,req) if req else render(p,result,scene,"default",{})
    is_grid = scene=="model"
    need(path.suffix.lower()==(".blk" if is_grid else ".3dp"), "回件类型与场景不符。")
    payload = geo._bytes(path, h_session.LIMIT if is_grid else 65*1024**2)
    digest = geo._digest(payload)
    need(digest == return_sha256.lower(), "回件与独立摘要不符。")
    scope_rule = ((req.get("reopened_from") or {}).get("scope_camera_rule", req.get("camera_rule", "centre"))
                  if req else "first_vertex")
    record = dict(return_sha256=digest,scope_sha256=geo._digest(view.payload),
                  scope_run_id=req["run_id"] if req else None,scope_camera_rule=scope_rule,provenance_verified=False)
    if is_grid:
        # BLK supported here has a single canonical encoding. Never launch a
        # path or any extra records supplied by a caller.
        need(payload == view.payload, "仅允许逐字节匹配原块及所选范围的 BLK。")
        record["method"] = "verified_blk"
        return view,record
    strings, meshes, _, _, _ = native_return._decode(payload)
    delta = geo._compare_geometry(view.model, strings, meshes, by_layer=True)
    returned = geo.Model(strings, meshes, view.model.layers, [])
    # Use the saved coordinates (including H's decimal rounding) and topology,
    # and the project's known colors and camera. Drop external archive metadata.
    fresh = geo._render(returned)[cab.PROJECT]
    decoded_s, decoded_m, _, _, _ = native_return._decode(fresh)
    need(decoded_s == strings and decoded_m == meshes, "重新封装改变了另存几何。")
    record.update(method="verified_geometry",max_coordinate_delta=delta,
                  returned_coordinates=True, original_container_launched=False)
    orient = view.direction
    if orient == "default" and scene in ("overview","block_surface"):
        orient = "iso"
    detail = dict(view.details)
    detail.update(reopen_note="已核对并使用回件中的几何坐标和拓扑，使用本轮图层颜色和视角重新封装，不继承外部容器及显示配置。")
    return Render(fresh,returned,view.source_hash,orient,geo._bounds(returned),detail),record


def reopen(p, result, scene, req, path, return_sha256):
    view, record = rebuild_return(p,result,scene,req,path,return_sha256)
    selection = req.get("selection",{}) if req else {}
    return h_session.work_copy(view.payload, project.side_root(p, project.RUNS), result, scene,
                               direction=view.direction, bounds=view.bounds, selection=selection,
                               details=view.details, open_in_3dmine=True, reopened_from=record)
