"""Lossless 3DMine vertex exchange for QGIS and CloudCompare (standard library).

Only trusted native_geometry.Model objects are inputs. verify() is a strict
readback of this exporter, not a general-purpose SQLite or GeoPackage reader.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from itertools import chain
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import struct
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
import unicodedata

from mine_publish import publish_folder

if TYPE_CHECKING:
    from native_geometry import Model


# OGC GeoPackage 1.3.0, core features only. Feature IDs and layer IDs start at 1.
_APP, _VERSION = 0x47504B47, 10300
_SRS = -1
_KINDS = {"points": "POINT", "lines": "LINESTRING", "faces": "POLYGON",
          "vertical_faces": "LINESTRING"}
_TYPES = {"POINT": 1001, "LINESTRING": 1002, "POLYGON": 1003}
_COLUMNS = ["X", "Y", "Z", "R", "G", "B", "layer_id", "kind", "object_id", "vertex_id"]
_FILES = ("mine.gpkg", "points.xyz", "coordinates.json")
_MAX_ITEMS = 300_000

# 4326 is a required catalogue row. No feature references it.
_WGS84 = ('GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
          'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],'
          'AXIS["Latitude",NORTH],AXIS["Longitude",EAST],AUTHORITY["EPSG","4326"]]')
_CRS_ROWS = [
    ("Undefined Cartesian SRS", -1, "NONE", -1, "undefined", "Source coordinates in metres"),
    ("Undefined geographic SRS", 0, "NONE", 0, "undefined", "Not used by features"),
    ("WGS 84", 4326, "EPSG", 4326, _WGS84, "Not used by features"),
]
_SCHEMA = """
CREATE TABLE gpkg_spatial_ref_sys(
    srs_name TEXT NOT NULL, srs_id INTEGER PRIMARY KEY,
    organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,
    definition TEXT NOT NULL, description TEXT
);
CREATE TABLE gpkg_contents(
    table_name TEXT PRIMARY KEY NOT NULL, data_type TEXT NOT NULL,
    identifier TEXT UNIQUE, description TEXT DEFAULT '',
    last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE,
    srs_id INTEGER REFERENCES gpkg_spatial_ref_sys(srs_id)
);
CREATE TABLE gpkg_geometry_columns(
    table_name TEXT NOT NULL UNIQUE REFERENCES gpkg_contents(table_name),
    column_name TEXT NOT NULL, geometry_type_name TEXT NOT NULL,
    srs_id INTEGER NOT NULL REFERENCES gpkg_spatial_ref_sys(srs_id),
    z TINYINT NOT NULL, m TINYINT NOT NULL, PRIMARY KEY(table_name,column_name)
);
"""


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _label(value, field):
    _need(isinstance(value, str) and 0 < len(value) <= 2048 and value.strip() == value
          and all(unicodedata.category(c) not in ("Cc", "Cs", "Zl", "Zp") for c in value),
          f"{field} 须为非空可打印文本")
    return value


def _validate(model):
    _need(0 < len(model.layers) <= 1000, "图层数量不符")
    for name, color in model.layers.items():
        _label(name, "图层名")
        _need(isinstance(color, (tuple, list)) and len(color) == 3 and
              all(type(c) is int and 0 <= c <= 255 for c in color), "图层 RGB 无效")
    _need(all(type(i) is int and 1 <= i <= len(model.strings) for i in model.closures)
          and len(set(model.closures)) == len(model.closures), "闭线编号无效或重复")
    count = 0
    low, high = [math.inf]*3, [-math.inf]*3
    for item in chain(model.strings, model.meshes):
        _need(item.layer in model.layers and len(item.vertices) > 0, "图层缺失或对象无顶点")
        count += len(item.vertices)
        _need(count <= _MAX_ITEMS, "超出 300000 个顶点与面记录")
        for p in item.vertices:
            _need(len(p) == 3 and all(type(v) in (int, float) and abs(v) <= 1e9 for v in p),
                  "三维坐标无效或超出 ±10⁹")
            for j, v in enumerate(p):
                low[j], high[j] = min(low[j], v), max(high[j], v)
    _need(count, "没有可导出的几何")
    for i in model.closures:
        pts = model.strings[i-1].vertices
        _need(len(pts) >= 4 and pts[0] == pts[-1] and len(set(map(tuple, pts))) >= 3,
              f"第 {i} 个对象的闭合标志与顶点不一致")
    for mesh in model.meshes:
        count += len(mesh.faces)
        _need(mesh.faces and count <= _MAX_ITEMS, "空网格或超出 300000 个顶点与面记录")
        for face in mesh.faces:
            _need(len(face) == 3 and all(type(i) is int and 0 <= i < len(mesh.vertices) for i in face),
                  "三角面顶点索引越界")
    return [low, high]


def _features(model, ids):
    """Yield table, vertices, attributes, retaining source object and face order."""
    closed = set(model.closures)
    for i, item in enumerate(model.strings, 1):
        pts = item.vertices
        fields = (item.layer, ids[item.layer], i)
        if len(pts) == 1:
            yield "points", pts, fields
        else:
            _need(all(a != b for a, b in zip(pts, pts[1:])), f"第 {i} 条点线含零长段")
            vertical = all(p[:2] == pts[0][:2] for p in pts)
            yield "lines", pts, fields+(int(i in closed), int(pts[0] == pts[-1]), int(vertical))
    for i, mesh in enumerate(model.meshes, 1):
        for j, face in enumerate(mesh.faces, 1):
            a, b, c = [mesh.vertices[v] for v in face]
            x, y, z = (q-p for p, q in zip(a, b))
            u, v, w = (q-p for p, q in zip(a, c))
            projected = x*v-y*u
            _need(math.hypot(y*w-z*v, z*u-x*w, projected) > 0, f"网格 {i} 面 {j} 三维退化")
            # Vertical triangles cannot be nondegenerate XY polygons. Keep their
            # closed 3-D outlines, original winding, and vertex IDs separately.
            table = "faces" if projected != 0 else "vertical_faces"
            yield table, (a, b, c, a), (mesh.layer, ids[mesh.layer], i, j, *(n+1 for n in face))


def _prepare(model, crs, z_datum, scene):
    for value, key in ((crs, "crs"), (z_datum, "z_datum"), (scene, "scene")):
        _label(value, key)
    bounds = _validate(model)
    ids = {layer: i for i, layer in enumerate(model.layers, 1)}
    counts = dict.fromkeys(_KINDS, 0)
    boxes = {}
    vertical_lines = 0
    for table, pts, fields in _features(model, ids):
        counts[table] += 1
        if table == "lines":
            vertical_lines += fields[-1]
        box = boxes.setdefault(table, [math.inf, math.inf, -math.inf, -math.inf])
        for x, y, _ in pts:
            box[0], box[1] = min(box[0], x), min(box[1], y)
            box[2], box[3] = max(box[2], x), max(box[3], y)
    summary = dict(points=counts["points"], lines=counts["lines"], vertical_lines=vertical_lines,
                   faces=counts["faces"]+counts["vertical_faces"], polygon_faces=counts["faces"],
                   vertical_faces=counts["vertical_faces"], meshes=len(model.meshes),
                   cloud_points=sum(len(obj.vertices) for obj in chain(model.strings, model.meshes)),
                   closed=len(model.closures), layers=len(ids), bounds_xyz=bounds)
    return ids, boxes, summary


def _cloud(model, ids):
    for typ, items in (("strings", model.strings), ("meshes", model.meshes)):
        for i, item in enumerate(items, 1):
            kind = 3 if typ == "meshes" else (1 if len(item.vertices) == 1 else 2)
            rgb = model.layers[item.layer]
            for j, pt in enumerate(item.vertices, 1):
                yield (*map(float, pt), *rgb, ids[item.layer], kind, i, j)


def _sidecar(model, ids, summary, crs, z_datum, scene, timestamp):
    info = dict(schema="3dmine-gis/1", scene=scene, crs=crs, z_datum=z_datum, units="m",
                axes=["E","N","H"], gpkg_srs_id=_SRS, created_utc=timestamp,
                coordinate_note="按原东、北、高数值导出，未转换坐标或高程。要素使用未定义笛卡尔坐标系。",
                summary=summary, cloud_columns=_COLUMNS, kind={"1":"point","2":"line","3":"mesh"},
                cloud_note="原点、折线各顶点和各网格顶点。保留重合点和闭线重复终点。编号从 1 起。",
                face_note="faces 为平面投影有面积的三角面。vertical_faces 以闭合三维边线保存竖直三角面。",
                layers=[dict(layer_id=i, name=name, rgb=model.layers[name]) for name, i in ids.items()])
    return (json.dumps(info, ensure_ascii=False, allow_nan=False, indent=2)+"\n").encode("utf-8")


def _encode(kind, pts):
    # No envelope for points. Lines and polygons have an XYZ envelope (code 2).
    header = struct.pack("<2sBBi", b"GP", 0, 1 if kind == "POINT" else 5, _SRS)
    if kind != "POINT":
        header += struct.pack("<6d", *(v for axis in zip(*pts) for v in (min(axis), max(axis))))
    wkb = struct.pack("<BI", 1, _TYPES[kind])
    if kind == "POLYGON":
        wkb += struct.pack("<I", 1)
    if kind != "POINT":
        wkb += struct.pack("<I", len(pts))
    return header+wkb+b"".join(struct.pack("<3d", *p) for p in pts)


def _database(model, ids, boxes, scene, timestamp):
    params = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(f"PRAGMA application_id={_APP}")
        db.execute(f"PRAGMA user_version={_VERSION}")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(_SCHEMA)
        db.executemany("INSERT INTO gpkg_spatial_ref_sys VALUES(?,?,?,?,?,?)", _CRS_ROWS)
        for table, box in boxes.items():
            kind = _KINDS[table]
            fields = ["layer TEXT", "layer_id INTEGER", "source_id INTEGER"]
            if table == "lines":
                fields.extend(["closed_flag INTEGER", "closed_xyz INTEGER", "vertical INTEGER"])
            elif table in ("faces", "vertical_faces"):
                fields.extend(["face_id INTEGER", "v1 INTEGER", "v2 INTEGER", "v3 INTEGER"])
            attrs = ", ".join(field+" NOT NULL" for field in fields)
            db.execute(f"CREATE TABLE {table}(fid INTEGER PRIMARY KEY AUTOINCREMENT, "
                       f"geom {kind} NOT NULL, {attrs})")
            params[table] = f"INSERT INTO {table} VALUES(NULL,"+",".join(["?"]*(1+len(fields)))+")"
            db.execute("INSERT INTO gpkg_contents VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (table, "features", table, scene, timestamp, *box, _SRS))
            db.execute("INSERT INTO gpkg_geometry_columns VALUES(?,?,?,?,?,?)",
                       (table, "geom", kind, _SRS, 1, 0))
        for table, pts, attrs in _features(model, ids):
            db.execute(params[table], (_encode(_KINDS[table], pts), *attrs))
        db.commit()
        return db.serialize()


def _decode(blob, kind, expected):
    """Read back the GP header and ISO WKB Z, independently of encoding."""
    _need(blob[:3] == b"GP\x00" and blob[3] == (1 if kind == "POINT" else 5)
          and int.from_bytes(blob[4:8],"little",signed=True) == -1, "GPKG 几何头或坐标系错误")
    pos = 8
    if kind != "POINT":
        extent = struct.unpack_from("<dddddd", blob, pos)
        pos += 48
        for j in range(3):
            _need(extent[2*j:2*j+2] == (min(p[j] for p in expected), max(p[j] for p in expected)),
                  "要素三维范围不符")
    code = {"POINT": 1001, "LINESTRING": 1002, "POLYGON": 1003}[kind]
    _need(blob[pos] == 1 and int.from_bytes(blob[pos+1:pos+5], "little") == code, "WKB 类型错误")
    pos += 5
    if kind == "POLYGON":
        _need(struct.unpack_from("<I", blob, pos)[0] == 1, "三角面环数不符")
        pos += 4
    if kind != "POINT":
        _need(struct.unpack_from("<I", blob, pos)[0] == len(expected), "几何顶点数不符")
        pos += 4
    _need(len(blob) == pos+24*len(expected), "WKB 长度错误")
    for p, q in zip(struct.iter_unpack("<ddd", memoryview(blob)[pos:]), expected, strict=True):
        _need(p == tuple(q), "GPKG 坐标或顺序不符")


def _inspect(raw, model, ids, boxes):
    """Called only after byte-for-byte equality with the trusted reconstruction."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(raw)
        db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        db.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)
        db.execute("PRAGMA query_only=ON")
        _need(db.execute("PRAGMA application_id").fetchone() == (_APP,)
              and db.execute("PRAGMA user_version").fetchone() == (_VERSION,), "GPKG 文件头不符")
        _need(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
              and not db.execute("PRAGMA foreign_key_check").fetchall(), "SQLite 表或外键损坏")
        _need(db.execute("SELECT * FROM gpkg_spatial_ref_sys ORDER BY srs_id").fetchall() == _CRS_ROWS,
              "坐标系登记不一致")
        _need(set(db.execute("SELECT * FROM gpkg_geometry_columns")) ==
              {(table, "geom", _KINDS[table], -1, 1, 0) for table in boxes}, "几何列登记不一致")
        _need(set(db.execute("SELECT table_name,data_type,min_x,min_y,max_x,max_y,srs_id FROM gpkg_contents"))
              == {(table, "features", *box, -1) for table, box in boxes.items()}, "要素登记或图层范围不一致")
        cursors = {name: db.execute(f"SELECT * FROM {name} ORDER BY fid") for name in boxes}
        counts = dict.fromkeys(boxes, 0)
        for table, pts, attrs in _features(model, ids):
            counts[table] += 1
            row = cursors[table].fetchone()
            _need(row and row[0] == counts[table] and row[2:] == attrs, f"{table} 要素编号或属性不符")
            _decode(row[1], _KINDS[table], pts)
        _need(all(c.fetchone() is None for c in cursors.values()), "GPKG 含额外记录")


def _directory(out):
    out = Path(out)
    _need(out.name and all(p not in (".", "..") and ":" not in p for p in out.parts if p != out.anchor),
          "需要独立数据目录")
    out = out.absolute()
    for p in (out, *out.parents):
        _need(not p.is_symlink() and not p.is_junction(), "输出目录不能经过链接")
    return out


def _regular(path):
    info = path.lstat()
    _need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not path.is_symlink()
          and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
          f"{path.name} 不是独立的普通文件")


def _check_cloud(path, model, ids):
    checksum = sha256()
    with path.open("rb") as stream:
        for expected in _cloud(model, ids):
            raw = stream.readline(256)
            _need(raw == _cloud_row(expected), "点云记录缺失、顺序或内容不符")
            fields = raw.split()
            xyz = tuple(map(float, fields[:3]))
            values = tuple(map(int, fields[3:]))
            _need(len(fields) == 10 and xyz+values == expected, "点云坐标或属性回读不符")
            checksum.update(raw)
        _need(not stream.read(1), "点云末尾存在额外数据")
    return checksum.hexdigest()


def _cloud_row(record):
    return (" ".join(map(str, record))+"\n").encode("ascii")


def _verify(model, out, crs, z_datum, scene, prepared, trusted=None):
    ids, boxes, summary = prepared
    _need(out.is_dir() and set(p.name for p in out.iterdir()) == set(_FILES), "GIS 目录缺件或含额外文件")
    gpkg, cloud, metadata = [out/name for name in _FILES]
    for p in (gpkg, cloud, metadata):
        _regular(p)
    with metadata.open("rb") as src:
        note = src.read(2**20+1)
    _need(len(note) <= 2**20, "坐标说明超限")
    try:
        timestamp = json.loads(note)["created_utc"]
        parsed = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S.%fZ")
        _need(parsed.isoformat(timespec="milliseconds")+"Z" == timestamp, "时间格式无效")
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise ValueError("坐标说明或时间格式无效") from error
    _need(note == _sidecar(model, ids, summary, crs, z_datum, scene, timestamp), "坐标说明与模型不符")
    if trusted is None:
        trusted = _database(model, ids, boxes, scene, timestamp)
    # Never attach or open a user-supplied SQLite file. Compare ordinary bytes
    # before deserializing a verified snapshot, without re-opening its path.
    with gpkg.open("rb") as src:
        raw = src.read(len(trusted)+1)
    _need(raw == trusted, "GeoPackage 与源模型重建结果不一致，请用原版运行环境复核")
    _inspect(raw, model, ids, boxes)
    files = {gpkg.name: sha256(raw).hexdigest(), cloud.name: _check_cloud(cloud, model, ids),
             metadata.name: sha256(note).hexdigest()}
    return dict(ok=True, files=files, summary=summary)


def verify(model: Model, out: Path, *, crs: str, z_datum: str, scene: str) -> dict:
    """Strict read-only verification with the same source model and runtime."""
    out = _directory(out)
    return _verify(model, out, crs, z_datum, scene, _prepare(model, crs, z_datum, scene))


def build(model: Model, out: Path, *, crs: str, z_datum: str, scene: str) -> dict:
    """Stage and verify before publishing a new directory. Never replace an output."""
    out = _directory(out)
    if os.path.lexists(out):
        raise FileExistsError(out)
    prepared = _prepare(model, crs, z_datum, scene)
    ids, boxes, summary = prepared
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    raw = _database(model, ids, boxes, scene, now)
    note = _sidecar(model, ids, summary, crs, z_datum, scene, now)
    out.parent.mkdir(parents=True, exist_ok=True)
    _directory(out)
    with TemporaryDirectory(prefix=".mine-gis-", dir=out.parent) as temp:
        stage = Path(temp)/"data"
        stage.mkdir()
        gpkg, cloud, metadata = [stage/name for name in _FILES]
        with gpkg.open("xb") as stream:
            stream.write(raw)
        with cloud.open("xb") as stream:
            stream.writelines(_cloud_row(item) for item in _cloud(model, ids))
        with metadata.open("xb") as stream:
            stream.write(note)
        report = _verify(model, stage, crs, z_datum, scene, prepared, raw)
        if os.path.lexists(out):
            raise FileExistsError(out)

        def recheck():
            _directory(out)
            _need(_verify(model, stage, crs, z_datum, scene, prepared, raw) == report,
                  "重试发布前 GIS 文件发生变化。")

        publish_folder(stage, out, recheck)
    return report
