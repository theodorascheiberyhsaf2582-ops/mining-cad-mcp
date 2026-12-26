"""Bind displayed H scene objects to checked design values, with no text extraction at pick time."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
from itertools import product
import json
import re

import mine_link as L
from mine_link import need

PLAN = "成果/03_方案/"


def _verified(path, pin, maximum):
    source = L.api().regular(path, maximum)
    raw = source.read_bytes()
    need(len(raw) <= maximum and L.match(sha256(raw).hexdigest(), pin), "图元定位来源自核查后发生变化。")
    api = L.api()
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=api.unique, parse_constant=api.invalid_constant)


def _corners(vertices):
    if len(vertices) != 8:
        return None
    points = frozenset(tuple(round(a, 6) for a in p) for p in vertices)
    return points if len(points) == 8 else None


def _box(row):
    return _corners(list(product(*[[row[k] - row["d"+k]/2, row[k] + row["d"+k]/2] for k in "xyz"])))


def _lookup(mapping):
    names = {r["id"]:str(r["name"])[:128] for r in mapping.get("sources", [])}
    fields = {}
    for field in mapping.get("bindings", []):
        if not field.get("field") or field.get("source") not in names:
            continue
        key = field["field"]
        code = str(field.get("loc", ""))
        if not code or len(code)>128:
            continue
        word = re.fullmatch(r"T(\d+)R(\d+)C(\d+)", code)
        label = ("表 %d · 行 %d · 列 %d" % tuple(map(int,word.groups()))) if word else code
        source = dict(file=names[field["source"]], location=code, label=label)
        fields[key] = None if key in fields else source
    return fields


def _records(folder, baseline_sha256):
    base = _verified(folder / "移交基线.json", baseline_sha256, 8*1024**2)
    sealed = base["files"]
    need(all(sealed[k].get("sha256") for k in (PLAN+"design.json",L.GEO)), "缺少方案版本。")
    def read(key):
        if key not in sealed:
            return {}
        pin = sealed[key]["sha256"]
        need(isinstance(pin,str) and re.fullmatch(L.HASH,pin), "方案来源摘要格式不符。")
        return _verified(folder/key,pin,128*1024**2)
    design = read(PLAN+"design.json")
    refs = _lookup(read(PLAN+"mapping.json"))
    inputs = {r["role"]:r for r in read("本轮资料.json").get("files", [])}
    return design, refs, read(L.GEO), read(L.DRIFT), inputs


def _block_index(design):
    blocks = defaultdict(list)
    for i,row in enumerate(design.get("blocks", [])):
        k = _box(row)
        if k is not None:
            blocks[k].append((i,row))
    return blocks


def _block(vertices, blocks, refs):
    choices = blocks.get(_corners(vertices),[])
    if len(choices) != 1:
        return None
    i,row = choices[0]
    r = dict(kind="block", id=str(row["id"])[:96], grade_pct=row["grade_pct"],
             density=row["density"], material=row["material"], category=str(row.get("category",""))[:60],
             volume_m3=row["dx"]*row["dy"]*row["dz"])
    r["in_situ_t"] = r["volume_m3"] * r["density"]
    for field in ("grade_pct","density","id"):
        if (loc := refs.get(f"blocks.{i}.{field}")):
            r[field+"_source"] = loc
    return r


def _labels(design, refs, geo, drift, inputs):
    underground = design.get("underground") or {}
    labels = {}
    for i,row in enumerate(underground.get("drifts", []),1):
        prefix = f"underground.drifts.{i-1}."
        labels[f"DRIFT_{i:03}"] = dict(kind="axis",id=str(row["id"])[:96],source=refs.get(prefix+"id"))
    if underground.get("access"):
        labels["ACCESS"] = dict(kind="axis",id="ACCESS",source=refs.get("underground.access.0.0"))
    positions = {str(r["id"]):i for i,r in enumerate(underground.get("stopes", []))}
    for g in geo.get("groups",[]):
        if "layer" not in g or str(g.get("group")) not in positions:
            continue
        i = positions[str(g["group"])]
        row = dict(kind="stope",id=str(g["group"])[:96], source=refs.get(f"underground.stopes.{i}.id"),
                   volume_m3=g.get("volume_m3"))
        for ending in ("_SHELL","_BASE","_TOP","_SIDE"):
            labels[g["layer"]+ending] = row
    profiles = {r["id"]:r for r in drift.get("profiles", [])}
    attachment = inputs.get("drifts")
    for route in drift.get("routes", []):
        r = profiles[route["profile"]]
        item = dict(kind="route",id=str(route["route"])[:96],profile=str(route["profile"])[:64],
                    width_m=r["width_m"],height_m=r["height_m"],length_m=route["length_m"])
        axis = labels.get(route.get("axis_layer"))
        if axis and axis["id"] == item["id"]:
            item["source"] = axis["source"]
        if attachment and attachment["sha256"] == drift.get("conditions_sha256"):
            item["conditions"] = attachment["name"]
        for key in ("solid_layer","section_layer","axis_layer"):
            labels[route[key]] = item
    return labels


def attach(folder, baseline_sha256, layers):
    """Only exact source layers or a unique match of all eight raw block corners receive properties."""
    if not any(t["scene"] in ("overview","design","drifts","blocks") for t in layers):
        return {}
    design, refs, geo, drift, inputs = _records(folder,baseline_sha256)
    blocks = _block_index(design) if any(x["scene"]=="blocks" for x in layers) else {}
    labels = _labels(design,refs,geo,drift,inputs)
    matched = total = 0
    for layer in layers:
        if layer["scene"] == "blocks":
            meta = [_block(v,blocks,refs) for v,f in layer["solids"]]
            matched += sum(x is not None for x in meta)
            total += len(meta)
            layer["properties"] = meta
        elif layer["scene"] in ("overview","design","drifts"):
            label = layer["layer"]
            if layer["scene"] == "overview":
                label = label.removeprefix("U_")
            if label in labels:
                layer["object"] = labels[label]
    return dict(blocks=total, located=matched, crs=str(design.get("crs",""))[:160],
                z_datum=str(design.get("z_datum",""))[:120])
