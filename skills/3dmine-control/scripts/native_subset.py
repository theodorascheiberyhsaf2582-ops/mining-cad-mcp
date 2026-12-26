"""Select whole source cells from a regular H centroid table, without regridding.

The text must be the original, unrounded export accepted by native_blocks.
The returned bytes and the saved-file check are independent of any H session.
"""
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal, localcontext
from hashlib import sha256
from heapq import nsmallest
from io import BytesIO
from pathlib import Path

from h_grid import require
import native_blocks as blk


MAX_CODES = 128
MAX_TOP = 12
_NOTICE = ("仅统计未裁切的原块格数。Z 按质心高程（米）取闭区间。"
           "品位按原值筛选，负值也参与比较。请按项目核实单位、缺测码和 MAT、CAT 含义。"
           "不能据此认定境界内矿量或储量。")


def _file(value):
    require(isinstance(value, (str, Path)) and str(value).strip(), "需要文件路径")
    path = Path(value)
    require(all(p != ".." and ":" not in p for p in path.parts if p != path.anchor),
            "路径不能包含上级目录或数据流")
    path = path.absolute()
    blk._plain(path)
    return path


@contextmanager
def _source(centroids):
    try:
        with localcontext(prec=128):
            path = _file(centroids)
            grid = blk._load(path)
            yield grid
            blk._unchanged(path, grid)
    except OSError as exc:
        raise ValueError("无法读取质心表或 BLK 文件") from exc


def _distribution(values):
    # Keep only one high-cardinality histogram live. Break ties by value so the
    # same cells in another row order give the same suggested filter values.
    counts = Counter(values)
    top = nsmallest(MAX_TOP, counts, key=lambda v: (-counts[v], v))
    return dict(min=min(counts), max=max(counts), distinct=len(counts),
                top=[dict(value=v, count=counts[v]) for v in top],
                truncated=len(counts) > MAX_TOP)


def _attributes(grid):
    return {
        "MAT": _distribution(row[1] for row in grid.points.values()),
        "CAT": _distribution(row[2] for row in grid.points.values()),
        grid.fields[-1]: _distribution(row[4] for row in grid.points.values()),
        "Z": _distribution(point[2] / blk._SCALE for point in grid.points),
    }


def boundary_counts(grid):
    """Count neighbour-free rectangular faces along each axis, in original grid units."""
    points = grid.points
    a,b,c = grid.cell
    shared = [0,0,0]
    for x,y,z in points:
        shared[0] += (x+a,y,z) in points
        shared[1] += (x,y+b,z) in points
        shared[2] += (x,y,z+c) in points
    faces = [2*(len(points)-n) for n in shared]
    return dict(exposed_quads=sum(faces), exposed_by_axis=dict(zip("xyz",faces)),
                adjacent_pairs=sum(shared))


def catalog(centroids: Path) -> dict:
    """Return bounded value frequencies and complete ranges of the source cells."""
    with _source(centroids) as grid:
        return dict(ok=True, source_sha256=grid.source_sha256, count=len(grid.points),
                    fields=grid.fields, grade=grid.fields[-1], attributes=_attributes(grid),
                    notice=_NOTICE, **boundary_counts(grid))


def _codes(value, name):
    if value is None:
        return None
    values = [value] if type(value) is int else value
    require(type(values) in (list, tuple) and 1 <= len(values) <= MAX_CODES and
            all(type(v) is int and 1 <= v < 2**31 for v in values),
            f"{name} 需为 32 位正整数或含 1 至 {MAX_CODES} 个此类编号的列表")
    codes = frozenset(values)
    require(len(codes) == len(values), f"{name} 编号重复")
    return codes


def _bounds(lo, hi, name):
    for v in (lo, hi):
        require(v is None or (type(v) in (int, float) and abs(v) <= 1e60),
                f"{name} 界限需要绝对值不超过 1e60 的有限数值")
    a = Decimal("-Infinity") if lo is None else Decimal(str(lo))
    b = Decimal("Infinity") if hi is None else Decimal(str(hi))
    require(a <= b, f"{name} 下限不能超过上限")
    return a, b


def _subset(grid, material=None, category=None, min_grade=None, max_grade=None, min_z=None, max_z=None):
    mat, cat = _codes(material, "MAT"), _codes(category, "CAT")
    lo, hi = _bounds(min_grade, max_grade, "品位")
    z0, z1 = _bounds(min_z, max_z, "质心 Z")
    z0, z1 = z0 * blk._SCALE, z1 * blk._SCALE
    filters = dict(material=sorted(mat) if mat else None, category=sorted(cat) if cat else None,
                   min_grade=min_grade, max_grade=max_grade, min_z=min_z, max_z=max_z)
    filters = {k: v for k, v in filters.items() if v is not None}
    require(filters, "请至少指定一项筛选条件")
    for key, codes, index in (("MAT", mat, 1), ("CAT", cat, 2)):
        if codes:
            missing = codes.difference(row[index] for row in grid.points.values())
            require(not missing, f"原表中没有 {key} 编号 {sorted(missing)}")

    # _load requires Decimal(str(grade)) to equal the unrounded input value.
    # Keep the source envelope, origin, level and indexes even for a single cell.
    points = {point: row for point, row in grid.points.items()
              if (mat is None or row[1] in mat) and (cat is None or row[2] in cat)
              and z0 <= point[2] <= z1 and lo <= Decimal(str(row[4])) <= hi}
    require(points, "按这些条件未选中任何原块")
    return replace(grid, points=points), filters


def _check(stream, grid, selected, filters):
    report = blk._check(stream, selected, None)
    report.pop("path")
    report.update(source_count=len(grid.points), filters=filters, attributes=_attributes(selected),
                  **boundary_counts(selected),
                  provenance_verified=False,
                  notice="已逐格核对 BLK 与原表所选记录，保留原网格范围。"
                         "文件一致无法证明 H 已打开或另存。" + _NOTICE)
    return report


def select(centroids: Path, *, material=None, category=None, min_grade=None, max_grade=None,
           min_z=None, max_z=None) -> tuple[bytes, dict]:
    """Match any listed integer within MAT/CAT and all supplied conditions together."""
    with _source(centroids) as grid:
        selected, filters = _subset(grid, material, category, min_grade, max_grade, min_z, max_z)
        with BytesIO() as stream:
            blk._write(stream, selected)
            stream.seek(0)
            report = _check(stream, grid, selected, filters)
            return stream.getvalue(), report


def verify_selected(centroids: Path, saved: Path, *, material=None, category=None, min_grade=None,
                    max_grade=None, min_z=None, max_z=None) -> dict:
    """Recompute the subset and check a saved BLK without invoking the writer."""
    with _source(centroids) as grid:
        path = _file(saved)
        require(path.suffix.lower() == ".blk", "需要另存的 .blk 文件")
        selected, filters = _subset(grid, material, category, min_grade, max_grade, min_z, max_z)
        with path.open("rb") as stream:
            report = _check(stream, grid, selected, filters)
        blk._plain(path)
        with path.open("rb") as stream:
            require(sha256(stream.read(selected.length + 1)).hexdigest() == report["sha256"],
                    "核对期间 BLK 文件已改变")
        return report
