"""Read-only comparison of a DXF against a simple H geometry project.

Only flat, single-volume, bounded MSZIP projects are accepted. No files are
extracted. Matching bytes or geometry do not establish who saved a project.
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
import math
from pathlib import Path
import re
import struct
import unicodedata
import zlib

import native_cab as cab
import native_geometry as geom

_MAX_FILES = 256
_MAX_TOTAL = 64 * 1024**2
_SIZE = 32768


def _require(ok, message):
    if not ok:
        raise ValueError("3DP " + message)


def _name(key, attr):
    _require(not attr & ~0x1a1, "成员属性不支持")
    name = key.decode("utf-8" if attr & 0x80 else "gbk")
    name = unicodedata.normalize("NFKC", name).casefold()
    _require(name and len(name) <= 254 and name.strip() == name and not name.startswith(".")
             and not re.search(r'[\x00-\x1f\x7f/\\:*?"<>|]', name)
             and not re.match(r"^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])\s*\.", name)
             and (name == cab.CONFIG or name.endswith((".3ds", ".3dm"))),
             "仅允许根目录下的配置及点线、三角网文件")
    return name


def _checksum(length, actual, compressed):
    # CAB XOR checksum: trailing 1-3 bytes have the opposite byte order.
    end = len(compressed) & ~3
    result = length ^ (actual << 16) ^ int.from_bytes(compressed[end:], "big")
    for (word,) in struct.iter_unpack("<I", compressed[:end]):
        result ^= word
    return result


def _read_folder(take, blocks, length):
    _require(blocks == (length+_SIZE-1)//_SIZE and blocks, "压缩块数量不符")
    raw = bytearray()
    for _ in range(blocks):
        check, size, actual = cab._BLOCK.unpack(take(cab._BLOCK.size))
        _require(2 < size <= _SIZE+6144 and actual == min(_SIZE, length-len(raw)), "压缩块大小错误")
        compressed = take(size)
        _require(compressed.startswith(b"CK"), "不是 MSZIP 数据块")
        _require(not check or _checksum(size, actual, compressed) == check, "压缩块校验错误")
        # MSZIP may refer to the last 32 KiB of *this* folder's previous output.
        codec = zlib.decompressobj(wbits=-15, zdict=bytes(raw[-_SIZE:]))
        try:
            part = codec.decompress(compressed[2:], actual+1)
        except zlib.error as exc:
            raise ValueError("3DP 压缩数据有误") from exc
        _require(len(part) == actual and codec.eof and not codec.unused_data
                 and not codec.unconsumed_tail, "解压边界错误")
        raw.extend(part)
    _require(len(raw) == length, "解压长度错误")
    return raw


def _view(raw):
    _require(len(raw) == cab._VIEW.size, "视图长度不符")
    values = cab._VIEW.unpack(raw)
    _require(all(math.isfinite(v) for v in values) and min(values[9:11]) > 0
             and math.hypot(*values[6:9]) > 0, "视图数值异常")
    return dict(eye=list(values[:3]), target=list(values[3:6]), up=list(values[6:9]),
                window=list(values[9:11]), flag=values[11], params=list(values[12:]))


def _decode(data):
    stream = BytesIO(data)

    def take(n):
        part = stream.read(n)
        _require(len(part) == n, "数据截断")
        return part

    head = cab._HEAD.unpack(take(cab._HEAD.size))
    sig, r1, total, r2, start, r3, minor, major, nf, count, flags, _, volume = head
    _require(sig == b"MSCF" and not (r1 or r2 or r3 or flags or volume)
             and (minor, major) == (3, 1) and total == len(data)
             and 2 <= count <= _MAX_FILES and 1 <= nf <= count
             and start == cab._HEAD.size + nf*cab._FOLDER.size, "不支持的单卷工程头")
    folders = [cab._FOLDER.unpack(take(cab._FOLDER.size)) for _ in range(nf)]
    items, names, lengths = [[] for _ in folders], set(), [0]*nf
    total = 0
    for _ in range(count):
        size, pos, folder, _, _, attr = cab._FILE.unpack(take(cab._FILE.size))
        end = data.find(b"\0", stream.tell(), stream.tell()+256)
        _require(end > stream.tell(), "成员名过长或缺少结束符")
        name = _name(take(end-stream.tell()+1)[:-1], attr)
        _require(name not in names and 0 < size <= _MAX_TOTAL-total and folder < nf
                 and pos == lengths[folder], "成员重复、重叠或越界")
        names.add(name)
        items[folder].append((name, pos, pos+size))
        lengths[folder] += size
        total += size
    _require(cab.CONFIG in names, "缺少视图配置")
    strings, meshes, view = [], [], None
    records = 0
    for i, (off, blocks, method) in enumerate(folders):
        _require(off == stream.tell() and method == 1, "压缩区偏移异常或非 MSZIP")
        raw = _read_folder(take, blocks, lengths[i])
        for name, a, b in items[i]:
            part = bytes(raw[a:b])
            if name == cab.CONFIG:
                view = _view(part)
            elif name.endswith(".3ds"):
                _require(b"\x00" not in part, "点线不可含空字符")
                found = geom._read_strings(part)
                strings.extend(found)
                records += sum(len(s.vertices) for s in found)
            else:
                found = geom._read_meshes(part)
                meshes.extend(found)
                records += sum(len(m.vertices)+len(m.faces) for m in found)
            _require(records <= geom._MAX_ITEMS, "顶点与面总量超限")
    _require(stream.tell() == len(data) and view is not None, "压缩区尾部异常")
    return strings, meshes, view, names, nf


def compare_project(dxf: Path, project: Path) -> dict:
    """Check decoded layers and object order within each layer. Writes nothing."""
    dxf, project = Path(dxf), Path(project)
    _require(dxf.suffix.lower() == ".dxf" and project.suffix.lower() == ".3dp"
             and all(":" not in part and part != ".." for path in (dxf, project)
                     for part in path.parts if part != path.anchor), "需要 DXF 和 3DP 文件")
    source_hash, model = geom._source(dxf)
    return compare_model(model, source_hash, project)


def compare_model(model, source_hash, project):
    """Compare with a freshly reconstructed design, view, or section."""
    project = Path(project)
    _require(project.suffix.lower() == ".3dp", "需要另存工程 .3dp")
    data = geom._bytes(project, _MAX_TOTAL+1024**2)
    strings, meshes, view, names, nf = _decode(data)
    delta = geom._compare_geometry(model, strings, meshes, by_layer=True)
    # An exact local reproduction is useful for detecting resubmission of the input.
    # A difference is equally compatible with another writer or a changed camera.
    writer = (nf == 1 and names <= {cab.CONFIG, cab.STRINGS, cab.MESHES}
              and data == geom._render(model)[cab.PROJECT])
    points = sum(len(s.vertices) == 1 for s in strings)
    return dict(ok=True, source_sha256=source_hash, project_sha256=geom._digest(data),
                writer_match=writer, provenance_verified=False, members=len(names), folders=nf,
                string_files=sum(k.endswith(".3ds") for k in names),
                mesh_files=sum(k.endswith(".3dm") for k in names), view=view, layers=len(model.layers),
                points=points, lines=len(strings)-points, meshes=len(meshes),
                faces=sum(len(m.faces) for m in meshes), max_coordinate_delta=delta,
                scope="按图层、层内顺序及网格索引核对，点线允许五位小数舍入。"
                      "writer_match 仅表示是否与本版直接生成件逐字节一致。"
                      "文件核对无法证明执行过 H 版打开、另存或重开。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dxf", type=Path)
    parser.add_argument("project", type=Path)
    opts = parser.parse_args()
    try:
        result = compare_project(opts.dxf, opts.project)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
