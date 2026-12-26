"""Convert model-space DXF geometry to H point/line, triangle and project files.

build(dxf, out) creates one new directory. verify(dxf, out) re-parses both
native files, checks geometry against the source and reads the project in memory.
Only the documented geometry subset is accepted. No installed application,
template, registry entry, source path or pre-existing project is needed.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
import os
from pathlib import Path
import re
import stat
from struct import Struct
from tempfile import TemporaryDirectory
from typing import NamedTuple

import native_cab as cab
import view_dxf as dxf_reader

_MIB = 1024**2
_MAGIC = b"\x0f3DMine_2011_Bin"
_END_LAYERS = "0,0,0,0,0,0,0,0,"
_END_POINT = "0,0.000,0.000,0.000,-1,CONTINUOUS,1.000,-1.00,-1.00,-1.00,6"
_END_LINE = "0,0.000,0.000,0.000,-1,CONTINUOUS,1.00,0.000,-1.00,-1.00,-1.00"
_VERSION = "file_version=3DMine_2009"
_INT = Struct("<I")
_NODE = Struct("<dddB")
_FACE = Struct("<IIII")
_PALETTE = ((255, 185, 70), (64, 193, 152), (64, 183, 240), (237, 114, 104),
            (181, 149, 246), (206, 210, 122), (235, 144, 188), (123, 180, 212))
_MANIFEST = "manifest.json"
_MAX_ITEMS = 300_000


class String(NamedTuple):
    layer: str
    vertices: tuple


class Mesh(NamedTuple):
    layer: str
    vertices: tuple
    faces: tuple


class Model(NamedTuple):
    strings: list[String]
    meshes: list[Mesh]
    layers: dict
    closures: list[int]


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _check_layer(name):
    _require(name and len(name) <= 128 and name.strip() == name
             and not re.search(r'[\x00-\x1f\x7f,<>:"/\\|?*]', name), "图层名称不支持")
    raw = name.encode("gbk")
    _require(len(raw) <= 128 and raw.decode("gbk") == name, "图层名称过长或 GBK 不能保真")
    return name


def _xyz(v):
    _require(len(v) == 3 and all(math.isfinite(n) and abs(n) <= 1e9 for n in v),
             "坐标非有限数或超出 ±10⁹")
    return v


def _mesh(layer, nodes, triangles):
    _require(3 <= len(nodes) <= _MAX_ITEMS and 1 <= len(triangles) <= _MAX_ITEMS, "网格大小有误")
    used = set()
    for face in triangles:
        _require(len(face) == 3 and min(face) >= 0 and max(face) < len(nodes), "三角面索引越界")
        a, b, c = (nodes[i] for i in face)
        x, y, z = (u-v for u, v in zip(b, a))
        i, j, k = (u-v for u, v in zip(c, a))
        _require(math.hypot(y*k-z*j, z*i-x*k, x*j-y*i) > 0., "退化三角面")
        used.update(face)
    _require(len(used) == len(nodes), "网格含孤立顶点")
    return Mesh(layer, tuple(nodes), tuple(triangles))


def _records(raw):
    """Read only model entities. Fail on truncated sections or data after EOF."""
    _require(b"\x00" not in raw, "只支持文本 DXF")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gb18030")
    stream = StringIO(text, newline=None)
    section, kind, fields = None, None, []
    seen = False
    for code in stream:
        value = stream.readline()
        _require(value and len(code) <= 32 and len(value) <= 65536, "DXF 字段缺失或过长")
        group, value = int(code), value.rstrip("\n")
        if group == 999:
            continue
        if section == "":
            _require(group == 2 and value.strip(), "DXF 缺少段名")
            section = value.strip().upper()
            if section == "ENTITIES":
                _require(not seen, "DXF 有多个 ENTITIES 段")
                seen = True
            continue
        if group == 0:
            if section == "ENTITIES" and kind:
                yield kind, fields
            kind, fields = value.strip().upper(), []
            if kind == "EOF":
                _require(section is None and not stream.read().strip(), "DXF 未正常结束")
                return
            if kind == "SECTION":
                _require(section is None, "DXF 段嵌套")
                section, kind = "", None
            elif kind == "ENDSEC":
                _require(section is not None, "DXF 结束段不匹配")
                section, kind = None, None
            else:
                _require(section and kind, "DXF 段外图元或空图元")
        elif section == "ENTITIES":
            _require(kind and len(fields) < 2*_MAX_ITEMS+32, "DXF 图元字段异常")
            fields.append((group, value))
    raise ValueError("DXF 缺少 EOF")


def _fields(kind, record):
    fields = {}
    last_vertex = {"LINE": 1, "3DFACE": 3}.get(kind, 0)
    for k, v in record:
        if 10 <= k <= 37:
            _require(k % 10 <= last_vertex, "DXF 存在未能映射的顶点字段")
        if k in (8, 38, 39, 67, 70, 71, 72, 73, 74, 90, 210, 220, 230) or 10 <= k <= 33:
            _require(k not in fields or (kind == "LWPOLYLINE" and k in (10, 20)), "DXF 重复字段")
        if 10 <= k <= 39 or k in (40, 41, 42, 43, 210, 220, 230):
            n = dxf_reader._number(v)
            if n == 0. and re.search(r"[1-9]", v.split("e")[0].split("E")[0]):
                raise ValueError("DXF 数值过小，转换为双精度时下溢")
            if k == 38 and kind != "LWPOLYLINE":
                _require(n == 0., "高程字段不能映射到此类图元")
            if k in (39, 40, 41, 42, 43):
                _require(n == 0., "不转换厚度、宽度或圆弧")
        fields[k] = v
    if kind == "3DFACE":
        _require(13 in fields or not ({23, 33} & fields.keys()), "3DFACE 第四点坐标残缺")
    if kind == "POLYLINE":
        _require(all(float(fields.get(k, 0)) == 0. for k in (10, 20))
                 and (not int(fields.get(70, 0)) & (8 | 64) or not float(fields.get(30, 0))),
                 "折线或网格头坐标非零，需核对高程和原点")
    _require(int(fields.get(67, 0)) == 0, "不转换图纸空间")
    normal = tuple(float(fields.get(k, int(k == 230))) for k in (210, 220, 230))
    _require(normal == (0., 0., 1.), "不转换非默认法向")
    return fields


def _polyface(layer, fields, vertices):
    nodes, faces = [], []
    for v in vertices:
        flags = int(v.get(70, 0))
        if 71 in v:
            _require(flags == 128, "POLYFACE 面标志错误")
            a, b, c, d = (abs(int(v.get(k, 0))) for k in range(71, 75))
            _require(d in (0, c), "仅支持三角网，请先核实四边面拆分")
            faces.append((a-1, b-1, c-1))
        else:
            _require(flags in (64, 192) and not any(k in v for k in (72, 73, 74)),
                     "POLYFACE 顶点标志错误")
            nodes.append(_xyz(dxf_reader._xyz(v)))
    _require(int(fields.get(71, len(nodes))) == len(nodes)
             and int(fields.get(72, len(faces))) == len(faces), "POLYFACE 数量不符")
    return _mesh(layer, nodes, faces)


def _parse(raw):
    strings, meshes, layers, closures = [], [], {}, []
    records = iter(_records(raw))
    count, names = 0, set()
    for kind, record in records:
        _require(kind in ("POINT", "LINE", "POLYLINE", "LWPOLYLINE", "3DFACE"),
                 f"不支持的 DXF 图元 {kind[:48]}，请单独准备几何图")
        fields = _fields(kind, record)
        layer = _check_layer(dxf_reader._text(fields.get(8, "0")))
        if layer not in layers:
            _require(layer.casefold() not in names and len(layers) < 1000, "图层重名或超过 1000 层")
            names.add(layer.casefold())
            layers[layer] = _PALETTE[len(layers) % len(_PALETTE)]
        flags = int(fields.get(70, 0))
        vertices = []
        if kind == "POLYLINE":
            _require(flags == 64 or not flags & ~137, "不支持曲线、多边形网格或无效标志")
            for tag, sub in records:
                if tag == "SEQEND":
                    break
                _require(tag == "VERTEX" and count+len(vertices) < _MAX_ITEMS, "顶点过多或缺少 SEQEND")
                v = _fields(tag, sub)
                _require(dxf_reader._text(v.get(8, layer)) in (layer, "0"), "顶点图层与折线不同")
                if flags != 64:
                    _require(int(v.get(70, 0)) in (0, 32) and not any(k in v for k in range(71, 75)),
                             "折线顶点标志或索引错误")
                    _require(flags & 8 or not float(v.get(30, 0)), "二维折线含独立顶点高程")
                vertices.append(v)
            else:
                raise ValueError("POLYLINE 未结束")
        if kind == "LWPOLYLINE":
            _require(not flags & ~129 and 30 not in fields, "LWPOLYLINE 标志或高程错误")
        if kind == "POLYLINE" and flags == 64:
            meshes.append(_polyface(layer, fields, vertices))
            count += len(vertices)
        else:
            _, key, values = dxf_reader._entity(kind, record, vertices)
            if key == "faces":
                _require(len(values) == 1, "不自动拆分四边面")
                meshes.append(_mesh(layer, [_xyz(v) for v in values[0]], [(0, 1, 2)]))
                count += 4
            else:
                pts = tuple(_xyz(v) for v in (values if key == "points" else values[0]))
                if key == "lines":
                    _require(all(a != b for a, b in zip(pts, pts[1:])), "零长度线段")
                    if kind != "LINE" and flags & 1:
                        _require(len(set(pts)) >= 3, "闭线顶点不足")
                        closures.append(len(strings)+1)
                strings.append(String(layer, pts))
                count += len(pts)
        _require(count <= _MAX_ITEMS, "顶点与面记录总数超过 300000，请分图导出")
    _require(strings or meshes, "DXF 没有模型空间几何")
    return Model(strings, meshes, layers, closures)


def _decimal(n):
    # Shortest round-trippable decimal. Avoid exponents in the H string format.
    text = format(Decimal(repr(n)), "f")
    _require(len(text) <= 32 and float(text) == n, "坐标精度超出点线文本字段")
    return text


def _write_strings(model):
    ids = {s.layer: None for s in model.strings}
    rows = [f"{cab.STRINGS}, 3DMine String File", _VERSION]
    for i, name in enumerate(ids, 1):
        ids[name] = i
        rgb = ",".join(f"{v/255:.2f}" for v in model.layers[name])
        rows.append(f"{i},7,0,{rgb},0,0.5,0,Continuous,{name}")
    rows.append(_END_LAYERS)
    for name, pts in model.strings:
        # The text file uses Northing, Easting, elevation. Mesh XYZ uses E,N,H.
        for e, n, h in pts:
            rows.append(f"{ids[name]},{_decimal(n)},{_decimal(e)},{_decimal(h)},")
        rows.append(_END_POINT if len(pts) == 1 else _END_LINE)
    return ("\r\n".join(rows)+"\r\n").encode("gbk")


def _read_strings(data):
    stream = StringIO(data.decode("gbk"), newline=None)
    _require(stream.readline().endswith(", 3DMine String File\n")
             and stream.readline() == _VERSION+"\n", "3DS 文件头错误")
    names = {}
    for line in stream:
        row = line.rstrip("\n")
        if row == _END_LAYERS:
            break
        cells = row.split(",", 11)
        _require(len(cells) == 11 and cells[0] == str(len(names)+1) and len(names) < 1000
                 and cells[1:3] == ["7", "0"] and cells[6:10] == ["0", "0.5", "0", "Continuous"]
                 and all(0 <= float(v) <= 1 for v in cells[3:6]), "3DS 图层表错误")
        names[cells[0]] = _check_layer(cells[-1])
    else:
        raise ValueError("3DS 图层表未结束")
    _require(len(set(names.values())) == len(names), "3DS 图层名重复")
    records, pts, name, count = [], [], None, 0
    for line in stream:
        row = line.rstrip("\n")
        if row in (_END_LINE, _END_POINT):
            _require(pts and (len(pts) == 1) == (row == _END_POINT), "3DS 点线结束标记错误")
            records.append(String(name, tuple(pts)))
            pts, name = [], None
            continue
        parts = row.split(",", 5)
        _require(len(parts) == 5 and not parts[-1] and parts[0] in names, "3DS 点线格式或图层号错误")
        _require(not pts or name == names[parts[0]], "3DS 对象跨图层")
        name = names[parts[0]]
        n, e, h = map(float, parts[1:4])
        pts.append(_xyz((e, n, h)))
        count += 1
        _require(count <= _MAX_ITEMS, "3DS 顶点超过上限")
    _require(not pts and records and {r.layer for r in records} == set(names.values()),
             "3DS 未完整结束或存在未用图层")
    return records


def _write_meshes(model):
    doc = BytesIO()
    doc.write(_MAGIC)

    def put(n):
        doc.write(_INT.pack(n))

    for name, vertices, faces in model.meshes:
        put(0)
        doc.write(b"\x08AcDbFace")
        put(6)
        raw = name.encode("gbk")
        doc.write(bytes([len(raw)]) + raw)
        put(4)
        doc.write(bytes((*model.layers[name], 0)))
        for n in (3, 0, 4, 0):
            put(n)
        for raw in (b"", b"solid", b"solid"):
            put(6)
            doc.write(bytes([len(raw)]) + raw)
        put(9)
        put(len(vertices))
        for pt in vertices:
            doc.write(_NODE.pack(*pt, 0))
        put(10)
        put(len(faces)*4)
        for face in faces:
            doc.write(_FACE.pack(3, *face))
    put(0xffffffff)
    return doc.getvalue()


def _read_meshes(data):
    stream = BytesIO(data)

    def take(n):
        part = stream.read(n)
        _require(len(part) == n, "3DM 数据截断")
        return part

    def number():
        return _INT.unpack(take(4))[0]

    def text():
        return take(take(1)[0])

    _require(take(len(_MAGIC)) == _MAGIC, "3DM 文件头错误")
    meshes, count = [], 0
    while (marker := number()) != 0xffffffff:
        _require(marker == 0 and text() == b"AcDbFace" and number() == 6, "3DM 网格记录错误")
        layer = _check_layer(text().decode("gbk"))
        _require(number() == 4 and number() <= 0xffffff and
                 [number() for _ in range(4)] == [3, 0, 4, 0], "3DM 网格样式不支持")
        for expected in (b"", b"solid", b"solid"):
            _require(number() == 6 and text() == expected, "3DM 网格属性不支持")
        _require(number() == 9, "3DM 顶点标志错误")
        nv = number()
        _require(3 <= nv <= _MAX_ITEMS-count and nv*_NODE.size <= len(data)-stream.tell(),
                 "3DM 顶点数错误")
        nodes = []
        for _ in range(nv):
            x, y, z, flag = _NODE.unpack(take(_NODE.size))
            _require(flag == 0, "3DM 顶点附加字段异常")
            nodes.append(_xyz((x, y, z)))
        _require(number() == 10, "3DM 索引标志错误")
        words = number()
        count += nv + words//4
        _require(words and words % 4 == 0 and count <= _MAX_ITEMS
                 and words*4 <= len(data)-stream.tell(), "3DM 索引长度错误")
        faces = []
        for _ in range(words//4):
            size, i, j, k = _FACE.unpack(take(_FACE.size))
            _require(size == 3, "3DM 非三角面索引")
            faces.append((i, j, k))
        meshes.append(_mesh(layer, nodes, faces))
    _require(meshes and not stream.read(1), "3DM 空文件或结束标志后有数据")
    return meshes


def _bounds(model):
    lo, hi = [math.inf]*3, [-math.inf]*3
    for items in (model.strings, model.meshes):
        for obj in items:
            for pt in obj.vertices:
                for i, val in enumerate(pt):
                    lo[i] = min(lo[i], val)
                    hi[i] = max(hi[i], val)
    return [lo, hi]


def _anchor(model, legacy_camera=False):
    # H loads 3DM before 3DS even if the archive directory lists 3DS first.
    # The first loaded vertex selects its XY tile. Fit the entire scene in that
    # coordinate frame. A tile chosen from the union centre can miss by 10 km.
    if legacy_camera:
        return None
    return (model.meshes or model.strings)[0].vertices[0]


def _render(model, *, legacy_camera=False):
    members = {cab.CONFIG: cab.view_config(_bounds(model), _anchor(model, legacy_camera))}
    if model.strings:
        members[cab.STRINGS] = _write_strings(model)
    if model.meshes:
        members[cab.MESHES] = _write_meshes(model)
    files = {k: v for k, v in members.items() if k != cab.CONFIG}
    files[cab.PROJECT] = cab.pack(members)
    return files


def _digest(data):
    return sha256(data).hexdigest()


def _plain(path, directory=False):
    # Avoid following redirected folders and file links during readback.
    for p in (path, *path.parents):
        _require(not p.is_symlink() and not p.is_junction(), "不读写链接或目录联接")
    info = path.lstat()
    _require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
             and (stat.S_ISDIR(info.st_mode) if directory else
                  stat.S_ISREG(info.st_mode) and info.st_nlink == 1), "需要普通文件或目录")


def _bytes(path, limit):
    _plain(path)
    with path.open("rb") as stream:
        data = stream.read(limit+1)
    _require(len(data) <= limit, "文件超过容量限制")
    return data


def _paths(dxf, out):
    dxf, out = Path(dxf), Path(out)
    _require(dxf.suffix.lower() == ".dxf" and out.name and out.name not in (".", "..")
             and all(":" not in item and item != ".." for p in (dxf, out)
                     for item in p.parts if item != p.anchor), "需要 DXF 文件和独立输出目录")
    return dxf.absolute(), out.absolute()


def _source(dxf):
    raw = _bytes(dxf, 16*_MIB)
    try:
        return _digest(raw), _parse(raw)
    except (dxf_reader._Skip, KeyError, OverflowError, UnicodeError) as exc:
        raise ValueError(f"DXF 缺字段、图层编码或数值错误，{exc}") from exc


def _summary(source_hash, model, files, *, legacy_camera=False):
    grouped = {name: dict(points=0, lines=0, faces=0, meshes=0) for name in model.layers}
    repeat = []
    for i, (layer, pts) in enumerate(model.strings, 1):
        grouped[layer]["points" if len(pts) == 1 else "lines"] += 1
        if len(pts) > 1 and pts[0] == pts[-1]:
            repeat.append(i)
    for mesh in model.meshes:
        grouped[mesh.layer]["meshes"] += 1
        grouped[mesh.layer]["faces"] += len(mesh.faces)
    totals = {k: sum(row[k] for row in grouped.values()) for k in ("points", "lines", "faces", "meshes")}
    bounds = _bounds(model)
    return dict(ok=True, format_version=1, source_sha256=source_hash,
                files={name: _digest(raw) for name, raw in files.items()},
                layers=len(grouped), **totals, bounds_xyz=bounds, view_offset_xy=cab.view_origin(bounds, _anchor(model, legacy_camera)),
                closed=len(model.closures), repeated_endpoints=len(repeat),
                mesh_vertices=sum(len(m.vertices) for m in model.meshes),
                string_vertices=sum(len(s.vertices) for s in model.strings),
                max_coordinate_delta=0, by_layer=grouped,
                closed_flag_string_ids=model.closures, repeated_endpoint_string_ids=repeat,
                scope="仅模型空间几何。原坐标原单位，点线文件列序 Y/X/Z，网格 X/Y/Z。"
                      "点线按文件顺序从 1 编号，闭合位转换为重复首点。"
                      "单个三角 3DFACE 各为独立网，POLYFACE 保留网组及索引拓扑。"
                      "颜色按图层分配，不保留线型、隐藏边和扩展属性。"
                      "平面偏移只用于初始视图，跨万位或负坐标时请在 H 版缩放全部并核对。"
                      "文件回读不代表实机重开、实体闭合或工程审定。")


def _manifest(report):
    return (json.dumps(report, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def _verify(source_hash, model, out):
    _plain(out, directory=True)
    expected = {cab.PROJECT, _MANIFEST}
    if model.strings:
        expected.add(cab.STRINGS)
    if model.meshes:
        expected.add(cab.MESHES)
    _require({p.name for p in out.iterdir()} == expected, "原生成果目录缺件或有额外文件")
    files = {}
    if model.strings:
        data = files[cab.STRINGS] = _bytes(out/cab.STRINGS, 64*_MIB)
        _require(_read_strings(data) == model.strings, "3DS 点线、顺序、坐标或图层与 DXF 不符")
        _require(data == _write_strings(model), "3DS 文件头、样式或编码与本版输出不符")
    if model.meshes:
        data = files[cab.MESHES] = _bytes(out/cab.MESHES, 64*_MIB)
        _require(_read_meshes(data) == model.meshes, "3DM 网组、顶点、面索引或图层与 DXF 不符")
        _require(data == _write_meshes(model), "3DM 样式或编码与本版输出不符")
    project = _bytes(out/cab.PROJECT, 65*_MIB)
    members = cab.unpack(project)
    bounds = _bounds(model)
    config = cab.view_config(bounds, _anchor(model))
    legacy = members[cab.CONFIG] != config
    if legacy:
        config = cab.view_config(bounds)
    _require(members == {cab.CONFIG: config, **files},
             "3DP 配置或解包几何与独立文件不符")
    files[cab.PROJECT] = project
    report = _summary(source_hash, model, files, legacy_camera=legacy)
    _require(_bytes(out/_MANIFEST, 16*_MIB) == _manifest(report), "DXF 指纹、文件指纹或清单不符")
    return report


def _compare_geometry(model, strings, meshes, *, by_layer=False):
    """Compare decoded native objects without reading paths or extracting a CAB."""
    expected = model.strings
    expected_meshes = model.meshes
    actual = strings
    if by_layer:
        # A project may save each layer in its own file. Retain within-layer order.
        expected = sorted(expected, key=lambda s: s.layer)
        actual = sorted(actual, key=lambda s: s.layer)
        expected_meshes = sorted(expected_meshes, key=lambda m: m.layer)
        meshes = sorted(meshes, key=lambda m: m.layer)
    delta = 0.
    if expected or actual:
        _require(len(actual) == len(expected), "3DS 对象数与 DXF 不符")
        for i, (src, dst) in enumerate(zip(expected, actual), 1):
            _require(src.layer == dst.layer and len(src.vertices) == len(dst.vertices),
                     f"3DS 第 {i} 个对象的图层、顺序或顶点数不符")
            # Repeated vertices must stay repeated and distinct nodes must not merge.
            correspondence = {}
            for a, b in zip(src.vertices, dst.vertices):
                _require(correspondence.setdefault(a, b) == b, f"3DS 第 {i} 个对象的重合顶点分离")
                for x, y in zip(a, b):
                    _require(abs(x-y) <= 0.000005 + math.ulp(x),
                             f"3DS 第 {i} 个对象的坐标偏差超过 H 版五位小数舍入范围")
                    delta = max(delta, abs(x-y))
            _require(len(set(correspondence.values())) == len(correspondence),
                     f"3DS 第 {i} 个对象存在顶点合并")
    _require(meshes == expected_meshes, "3DM 网组、顶点、面索引或图层与 DXF 不符")
    return delta


def compare_native(dxf: Path, strings: Path | None = None, meshes: Path | None = None) -> dict:
    """Compare separately saved H geometry, allowing H's 5-place text rounding.

    This strict geometric comparison requires the same object, vertex and
    triangle order. Color changes are disregarded. Unknown styles and extension
    records are rejected rather than stripped. It does not verify a project CAB.
    """
    source = Path(dxf)
    _require(source.suffix.lower() == ".dxf", "需要 DXF 原件")
    digest, model = _source(source)
    return compare_parts(model, digest, strings, meshes)


def compare_parts(model, digest, strings=None, meshes=None):
    """Read a complete set of independently saved model-space files."""
    _require(bool(model.strings) == (strings is not None) and bool(model.meshes) == (meshes is not None),
             "请按 DXF 几何类型提供完整的 3DS 和/或 3DM")
    files, read_strings, read_meshes = {}, [], []
    if strings is not None:
        strings = Path(strings)
        _require(strings.suffix.lower() == ".3ds", "点线须为 .3ds")
        raw = _bytes(strings, 64*_MIB)
        files["3ds"] = _digest(raw)
        read_strings = _read_strings(raw)
    if meshes is not None:
        meshes = Path(meshes)
        _require(meshes.suffix.lower() == ".3dm", "三角网须为 .3dm")
        raw = _bytes(meshes, 64*_MIB)
        files["3dm"] = _digest(raw)
        read_meshes = _read_meshes(raw)
    delta = _compare_geometry(model, read_strings, read_meshes)
    return dict(ok=True, source_sha256=digest, native_sha256=files, strings=len(model.strings),
                meshes=len(model.meshes), faces=sum(len(m.faces) for m in model.meshes),
                max_coordinate_delta=delta,
                scope="仅核对独立点线和网格，含图层、顺序及面索引。"
                      "点线允许五位小数舍入，网格坐标须完全相等。")


def verify(dxf: Path, out: Path) -> dict:
    """Read only. Mismatches raise ValueError, missing files raise OSError."""
    dxf, out = _paths(dxf, out)
    return _verify(*_source(dxf), out)


def build(dxf: Path, out: Path) -> dict:
    """Stage and verify all files before publishing one new output directory."""
    dxf, out = _paths(dxf, out)
    if os.path.lexists(out):
        raise FileExistsError(out)
    source_hash, model = _source(dxf)
    files = _render(model)
    report = _summary(source_hash, model, files)
    for parent in out.parents:
        _require(not parent.is_symlink() and not parent.is_junction(), "输出目录不能经过链接")
    out.parent.mkdir(parents=True, exist_ok=True)
    _plain(out.parent, directory=True)
    with TemporaryDirectory(prefix=".native-", dir=out.parent) as tmp:
        stage = Path(tmp)/"data"
        stage.mkdir()
        for name, data in (*files.items(), (_MANIFEST, _manifest(report))):
            with (stage/name).open("xb") as stream:
                stream.write(data)
        del files
        checked = _verify(source_hash, model, stage)
        _require(source_hash == _digest(_bytes(dxf, 16*_MIB)), "生成期间 DXF 已改变")
        if os.path.lexists(out):
            raise FileExistsError(out)
        stage.rename(out)
    return checked


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("build", "verify", "compare-native"):
        cmd = actions.add_parser(action)
        cmd.add_argument("dxf", type=Path)
        if action == "compare-native":
            cmd.add_argument("--strings", type=Path)
            cmd.add_argument("--meshes", type=Path)
        else:
            cmd.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "compare-native":
            result = compare_native(args.dxf, args.strings, args.meshes)
        else:
            result = (build if args.action == "build" else verify)(args.dxf, args.out)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
