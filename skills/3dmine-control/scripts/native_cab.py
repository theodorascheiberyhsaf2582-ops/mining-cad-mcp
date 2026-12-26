"""One-folder H geometry projects. No filesystem extraction or external packer."""
from __future__ import annotations

from io import BytesIO
import math
from struct import Struct
import zlib

_HEAD = Struct("<4sIIIIIBBHHHHH")
_FOLDER = Struct("<IHH")
_FILE = Struct("<IIHHHH")
_BLOCK = Struct("<IHH")
_VIEW = Struct("<11fB6d")
_CHUNK = 32768
_MAX = 64 * 1024**2
CONFIG = "3dmine_config.dat"
STRINGS = "geometry.3ds"
MESHES = "geometry.3dm"
PROJECT = "geometry.3dp"


def _require(ok, what):
    if not ok:
        raise ValueError(f"3DP {what}")


def view_origin(bounds, anchor=None):
    """H chooses a 10 km tile at load time. Never shift model coordinates.

    The centre-only calculation is retained for reproducing older receipts.
    """
    if anchor is None:
        return [math.trunc((a+b)/20000)*10000 for a, b in zip(*bounds)][:2]
    _require(len(anchor) == 3 and all(math.isfinite(v) and abs(v) <= 1e9 for v in anchor),
             "视图定位点异常")
    return [math.trunc(v / 10000) * 10000 for v in anchor[:2]]


def view_config(bounds, anchor=None) -> bytes:
    """Orthographic plan view with a margin. Configuration contains numbers only."""
    lo, hi = bounds
    _require(len(lo) == len(hi) == 3 and all(-1e9 <= a <= b <= 1e9 for a, b in zip(lo, hi)),
             "模型范围有误")
    ox, oy = view_origin(bounds, anchor)
    lo, hi = [[v-d for v, d in zip(row, (ox, oy, 0))] for row in bounds]
    x, y, z = ((a+b)/2 for a, b in zip(lo, hi))
    # Geometry uses doubles. Allow for rounding of the single precision view centre.
    pad = max(abs(x), abs(y), abs(z)) * 2**-22
    span = max(1., math.dist(lo, hi) * 1.25 + pad)
    return _VIEW.pack(x, y, z + 2.5*span, x, y, z, 0., 1., 0., span, span,
                      0, 0., 0., 1., 0., 25., 25.)


def _names(members):
    names = [name for name in (CONFIG, STRINGS, MESHES) if name in members]
    _require(len(names) == len(members) and len(names) >= 2 and CONFIG in names,
             "仅允许视图配置及点线或三角网")
    _require(len(members[CONFIG]) == _VIEW.size, "视图配置长度错误")
    return names


def pack(members: dict[str, bytes]) -> bytes:
    """Deterministic MSZIP, independent deflate streams per block."""
    names = _names(members)
    total = 0
    directory = bytearray()
    for name in names:
        size = len(members[name])
        _require(0 < size <= _MAX-total, "成员为空或工程太大")
        # Ordinary files, constant DOS epoch, no user or filesystem metadata.
        directory += _FILE.pack(size, total, 0, 33, 0, 32) + name.encode("ascii") + b"\0"
        total += size
    payload = b"".join(members[name] for name in names)
    at = _HEAD.size + _FOLDER.size
    blocks = bytearray()
    for i in range(0, total, _CHUNK):
        raw = payload[i:i+_CHUNK]
        encoded = b"CK" + zlib.compress(raw, 6, wbits=-15)
        blocks += _BLOCK.pack(0, len(encoded), len(raw)) + encoded
    off = at + len(directory)
    header = _HEAD.pack(b"MSCF", 0, off+len(blocks), 0, at, 0, 3, 1, 1, len(names), 0, 0, 0)
    return header + _FOLDER.pack(off, (total+_CHUNK-1)//_CHUNK, 1) + directory + blocks


def unpack(data: bytes) -> dict[str, bytes]:
    """Read this writer's bounded subset only. Disallow paths and unknown members."""
    _require(len(data) < _MAX + 1024**2, "工程超出容量")
    stream = BytesIO(data)

    def take(n):
        part = stream.read(n)
        _require(len(part) == n, "文件被截断")
        return part

    header = _HEAD.unpack(take(_HEAD.size))
    n = header[9]
    _require(n in (2, 3) and header == (b"MSCF", 0, len(data), 0, _HEAD.size+_FOLDER.size,
                                      0, 3, 1, 1, n, 0, 0, 0), "文件头异常")
    off, blocks, compression = _FOLDER.unpack(take(_FOLDER.size))
    index = {}
    total = 0
    for _ in range(n):
        size, pos, folder, date, time, flags = _FILE.unpack(take(_FILE.size))
        end = data.find(b"\0", stream.tell(), stream.tell()+32)
        _require(end > stream.tell(), "成员名错误")
        name = take(end-stream.tell()+1)[:-1].decode("ascii")
        _require(name in (CONFIG, STRINGS, MESHES) and name not in index and
                 (pos, folder, date, time, flags) == (total, 0, 33, 0, 32)
                 and 0 < size <= _MAX-total, "成员目录异常")
        index[name] = (total, total+size)
        total += size
    _require(compression == 1 and blocks == (total+_CHUNK-1)//_CHUNK
             and stream.tell() == off, "分块位置或方式有误")
    body = bytearray()
    for _ in range(blocks):
        check, length, size = _BLOCK.unpack(take(_BLOCK.size))
        _require(check == 0 and size == min(_CHUNK, total-len(body))
                 and 2 < length <= _CHUNK+6144 and take(2) == b"CK", "压缩块头异常")
        codec = zlib.decompressobj(wbits=-15)
        try:
            chunk = codec.decompress(take(length-2), size+1)
        except zlib.error as exc:
            raise ValueError("3DP 压缩块损坏") from exc
        _require(codec.eof and not codec.unconsumed_tail and not codec.unused_data
                 and len(chunk) == size, "解压长度或结束标志异常")
        body.extend(chunk)
    _require(stream.tell() == len(data) and len(body) == total, "文件末尾或长度异常")
    members = {k: bytes(body[i:j]) for k, (i, j) in index.items()}
    _require(list(members) == _names(members), "成员顺序不一致")
    return members
