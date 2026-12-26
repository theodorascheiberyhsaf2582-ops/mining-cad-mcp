"""Teaching interchange for the H 3DMine_Block_Model_2.0 regular-grid subset.

Only the zero-rotation centroid dialect emitted by design_forms.export_h is
accepted. The block file contains full precision values, no paths or sidecars.
A file-level match does not establish that H opened, saved or exported it.
"""
from dataclasses import dataclass
from decimal import Decimal, localcontext
from hashlib import file_digest, sha256
import math
import os
from pathlib import Path
import re
import stat
from struct import Struct
from tempfile import NamedTemporaryFile

from h_grid import LIMIT, number, require, table


# Observed little-endian layout. A length-prefixed model name precedes two
# levels, the lower corner, two equal root spans and zero rotation/flags.
_MAGIC = b"\x163DMine_Block_Model_2.0"
_HEADER = Struct("<23sii3d3d3d9sI")
_UINT = Struct("<I")
_RECORD = Struct("<Qiiidd")
_TYPES = (1, 1, 1, 3, 3)
_TRAILER = bytes(8)
# Integer units keep fractional grid arithmetic exact at the H export precision.
_SCALE = 100_000


@dataclass
class _Grid:
    fields: list
    source_sha256: str
    origin: tuple
    cell: tuple
    shape: tuple
    level: int
    points: dict

    @property
    def length(self):
        descriptors = sum(1 + len(name) + _UINT.size for name in self.fields)
        return (_HEADER.size + descriptors + _UINT.size +
                len(self.points) * _RECORD.size + len(_TRAILER))


def _double(value, label):
    x = float(value)
    require(math.isfinite(x) and Decimal(str(x)) == value, f"{label} 超出双精度可回读范围")
    return x


def _units(value, digits, label):
    d = number(value)
    require(d == round(d, digits), f"{label} 超出 H 回导精度")
    x = _double(d, label)
    require(math.ulp(x) <= 1e-6, f"{label} 数量级过大，无法保证质心精度")
    return int(d * _SCALE)


def _load(path):
    meta = {}
    fields, rows = table(Path(path), "gb18030", True, meta)
    names = fields[6:]
    require(len(names) == 5 and names[:4] == ["SLOT", "MAT", "CAT", "DENS"]
            and re.fullmatch("[A-Z][A-Z0-9_]{0,7}", names[-1]),
            "仅支持 SLOT,MAT,CAT,DENS 和一个 1 至 8 位大写品位列，不能省略或追加属性")
    points, slots, cell = {}, set(), None
    for line, row in rows:
        label = f"质心第 {line} 行"
        center = tuple(_units(row[k], 5, label) for k in fields[:3])
        size = tuple(_units(row[k], 3, label) for k in fields[3:6])
        if cell is None:
            cell = size
        require(size == cell and min(size) > 0, f"{label} 需要同尺寸、正边长原块")
        require(center not in points, f"{label} 重复格")
        codes = []
        for key in names[:3]:
            text = row[key]
            require(re.fullmatch("[1-9][0-9]{0,9}", text) and int(text) < 2**31,
                    f"{label} 的 {key} 应为无前导零的 32 位正整数")
            codes.append(int(text))
        require(codes[0] not in slots, f"{label} 重复 SLOT")
        slots.add(codes[0])
        density, grade = (_double(number(row[k]), f"{label} 的 {k}") for k in names[3:])
        require(density > 0, f"{label} 密度须为正")
        points[center] = (*codes, density, grade)
    require(points, "缺少质心数据")
    origin = tuple(min(p[i] for p in points) - d // 2 for i, d in enumerate(cell))
    shape = []
    for i, d in enumerate(cell):
        first = origin[i] + d // 2
        require(all((p[i] - first) % d == 0 for p in points), f"{'XYZ'[i]} 轴质心未对齐")
        shape.append(1 + (max(p[i] for p in points) - first) // d)
    require(math.prod(shape) <= LIMIT, f"包围网格超过 {LIMIT} 格")
    # H leaves room beyond the occupied upper face even for exact powers of two.
    level = max(shape).bit_length()
    return _Grid(names, meta["sha256"], origin, cell, tuple(shape), level, points)


def _write(stream, grid):
    origin = [_double(Decimal(v) / _SCALE, "原点") for v in grid.origin]
    span = [_double(Decimal(v << grid.level) / _SCALE, "根块边长") for v in grid.cell]
    stream.write(_HEADER.pack(_MAGIC, grid.level, grid.level, *origin, *span, *span,
                              bytes(9), len(grid.fields)))
    for name, kind in zip(grid.fields, _TYPES):
        stream.write(bytes([len(name)]) + name.encode("ascii") + _UINT.pack(kind))
    stream.write(_UINT.pack(len(grid.points)))
    for point in sorted(grid.points):
        i, j, k = ((v - o) // d for v, o, d in zip(point, grid.origin, grid.cell))
        address = (i << 43) | (j << 24) | (k << 5) | grid.level
        stream.write(_RECORD.pack(address, *grid.points[point]))
    stream.write(_TRAILER)


def _check(stream, grid, filename):
    # Decode from disk against the original text centers. No comparison to
    # another invocation of the writer, and no reliance on input row order.
    data = stream.read(grid.length + 1)
    require(len(data) == grid.length, "BLK 长度异常，可能截断、追加或属性布局不同")
    magic, depth, last, *values, flags, nfields = _HEADER.unpack_from(data)
    require(magic == _MAGIC and depth == last == grid.level and flags == bytes(9),
            "BLK 版本、层级或旋转标志不同")
    require(all(math.isfinite(x) for x in values) and values[3:6] == values[6:9],
            "BLK 模型范围无效")
    lower = tuple(Decimal(str(x)) * _SCALE for x in values[:3])
    step = tuple(Decimal(str(x)) * _SCALE / (1 << depth) for x in values[3:6])
    require(lower == grid.origin and step == grid.cell, "BLK 原点或块尺寸不同")
    require(nfields == len(grid.fields), "BLK 属性数量不同")
    pos = _HEADER.size
    for name, kind in zip(grid.fields, _TYPES):
        n = data[pos]
        require(n == len(name) and data[pos + 1:pos + 1 + n] == name.encode("ascii"),
                f"BLK 属性名或顺序不同，期望 {name}")
        pos += 1 + n
        require(_UINT.unpack_from(data, pos)[0] == kind, f"BLK 属性 {name} 类型不同")
        pos += _UINT.size
    count, = _UINT.unpack_from(data, pos)
    pos += _UINT.size
    require(count == len(grid.points) and data.endswith(_TRAILER), "BLK 格数或尾部异常")

    first = [int(o + d / 2) for o, d in zip(lower, step)]
    widths = list(map(int, step))
    previous = -1
    for row in range(1, count + 1):
        address, *actual = _RECORD.unpack_from(data, pos)
        pos += _RECORD.size
        require(address > previous and address & 31 == depth, f"BLK 第 {row} 格重复、乱序或层级异常")
        previous = address
        indices = (address >> 43, (address >> 24) & 0x7ffff, (address >> 5) & 0x7ffff)
        require(max(indices) < 1 << depth, f"BLK 第 {row} 格越界")
        center = tuple(o + i * d for o, i, d in zip(first, indices, widths))
        expected = grid.points.get(center)
        require(expected is not None, f"BLK 第 {row} 格质心与原表不同")
        for name, a, b in zip(grid.fields, actual, expected):
            require(a == b and (a != 0 or math.copysign(1, a) == math.copysign(1, b)),
                    f"BLK 第 {row} 格 {name} 与原表不同")
    end = [o + d * n for o, d, n in zip(grid.origin, grid.cell, grid.shape)]
    capacity = math.prod(grid.shape)
    return dict(ok=True, path=filename, count=count, matched=count, fields=grid.fields,
                grade=grid.fields[-1], shape=list(grid.shape), capacity=capacity,
                mode="full" if count == capacity else "subset", unit="m",
                origin=[v / _SCALE for v in grid.origin], cell=[v / _SCALE for v in grid.cell],
                end=[v / _SCALE for v in end], bytes=len(data), sha256=sha256(data).hexdigest(),
                source_sha256=grid.source_sha256, native_tested=False,
                notice="已从 BLK 逐格核对原始质心、尺寸和全部属性。尚未验证 H 版打开、保存或回导。")


def _plain(path, directory=False):
    for item in (*reversed(path.parents), path):
        info = item.lstat()
        require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and not stat.S_ISLNK(info.st_mode), "不读写链接或目录联接")
        if item == path:
            require(stat.S_ISDIR(info.st_mode) if directory else
                    stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "需要普通文件或目录")


def _paths(centroids, out):
    source, target = Path(centroids), Path(out)
    require(target.suffix.lower() == ".blk" and all(
        part != ".." and ":" not in part
        for p in (source, target) for part in p.parts if part != p.anchor),
        "需要质心文件和独立 .blk 文件，路径不能包含上级目录或数据流")
    source, target = source.absolute(), target.absolute()
    _plain(source)
    _plain(target.parent, directory=True)
    return source, target


def _unchanged(source, grid):
    _plain(source)
    with source.open("rb") as stream:
        require(os.fstat(stream.fileno()).st_size < 128 * 1024**2
                and file_digest(stream, "sha256").hexdigest() == grid.source_sha256,
                "核对期间质心源文件已改变")


def build(centroids: Path, out: Path) -> dict:
    """Create a new BLK only after reading back and verifying a temporary file."""
    source, path = _paths(centroids, out)
    if os.path.lexists(path):
        raise FileExistsError("拒绝覆盖现有 BLK")
    with localcontext() as ctx:
        ctx.prec = 128
        grid = _load(source)
        with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as stream:
            _write(stream, grid)
            stream.close()
            temp = Path(stream.name)
            with temp.open("rb") as check:
                report = _check(check, grid, path.name)
            _unchanged(source, grid)
            # No replacement even if the name was claimed during verification.
            if os.name == "nt":
                temp.rename(path)
            else:
                os.link(temp, path)
            return report


def verify(centroids: Path, out: Path) -> dict:
    """Independently compare the existing BLK to the unrounded source text."""
    source, path = _paths(centroids, out)
    _plain(path)
    with localcontext() as ctx:
        ctx.prec = 128
        grid = _load(source)
        with path.open("rb") as stream:
            report = _check(stream, grid, path.name)
        _unchanged(source, grid)
        return report


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="新建或核对 H 版教学规则原块 BLK，零旋转、同尺寸。")
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("centroids", type=Path, help="原始质心.txt，保留未舍入品位")
    parser.add_argument("--out", required=True, type=Path, help="已有目录下的 .blk 路径")
    args = parser.parse_args()
    try:
        result = (build if args.action == "build" else verify)(args.centroids, args.out)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
