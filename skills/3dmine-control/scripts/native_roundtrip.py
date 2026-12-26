"""Independent comparison of a scoped H centroid return or dblock reading."""
from decimal import Decimal, localcontext, ROUND_HALF_UP
from hashlib import file_digest
import re

import h_grid
import native_blocks
import native_subset

need = h_grid.require


def _select(grid, filters):
    return native_subset._subset(grid, **filters)[0] if filters else grid


def compare_export(centroids, returned, filters, grade_decimals=None):
    """Check every row and reject duplicates. Do not assume H preserves row order."""
    need(grade_decimals in (None,4), "只支持精确回导和显式指定的四位品位。")
    returned = native_subset._file(returned)
    need(returned.suffix.lower() == ".txt", "请选择独立回导质心文本。")
    with native_subset._source(centroids) as original:
        grid = _select(original, filters)
        reference = {row[0]: (point,row) for point,row in grid.points.items()}
        meta = {}
        head, rows = h_grid.table(returned,"gb18030",True,meta)
        need(head == h_grid.H_FIELDS + grid.fields, "回导表结构与原件不符。")
        rounded = 0
        for _, values in rows:
            xyz = tuple(h_grid.number(values[k]) * native_blocks._SCALE for k in head[:6])
            slot, mat, cat, dens, grade = [h_grid.number(values[k]) for k in head[6:]]
            item = reference.pop(slot,None)
            need(item is not None, "SLOT 重复或不在所选范围。")
            point, attrs = item
            need(xyz == (*point,*grid.cell) and (mat,cat,dens) == (*attrs[1:3],Decimal(str(attrs[3]))),
                 "回导坐标、尺寸、MAT、CAT 或 DENS 不符。")
            expected = Decimal(str(attrs[4]))
            if grade != expected:
                with localcontext(prec=128):
                    need(grade_decimals == 4 and grade == expected.quantize(Decimal("0.0001"),rounding=ROUND_HALF_UP),
                         "回导品位不符。")
                    rounded += 1
        need(not reference, "回导表缺少原块。")
        native_blocks._plain(returned)
        with returned.open("rb") as stream:
            need(file_digest(stream,"sha256").hexdigest() == meta["sha256"], "核对期间回导文件已变化。")
        return dict(ok=True, source_sha256=grid.source_sha256, sha256=meta["sha256"],
                    count=len(grid.points), matched=len(grid.points), h_rounded_blocks=rounded,
                    h_precision="grade-4" if grade_decimals == 4 else "exact")


def compare_display(centroids, filters, req, object_name, message):
    """Compare a transcribed H display reading, never infer an independent origin."""
    need(req and req["scene"] == "model", "需提供 model 的运行编号。")
    expected = "块体模型_m" + req["run_id"][-7:]
    need(object_name == expected, "应使用本次点浏览器中显示的模型名。")
    matches = re.fullmatch(r"\s*(?:(?:命令\s*[:：]\s*)?dblock\s*(?:显示块体模型)?\s*)?"
                           r"块体个数\s*[:：]?\s*(\d{1,8})\s*[,，]\s*显示\s*(\d{1,9})\s*个面\s*",
                           message,re.I)
    need(matches, "请仅交 dblock 末次的块数和显示面数。")
    with native_subset._source(centroids) as base:
        grid = _select(base, filters)
        counts = native_subset.boundary_counts(grid)
        cells, faces = map(int, matches.groups())
        return dict(ok=(cells == len(grid.points) and faces == counts["exposed_quads"]),
                    observed_blocks=cells, observed_faces=faces, expected_blocks=len(grid.points),
                    source_sha256=grid.source_sha256, evidence_kind="transcribed_display",
                    **counts)
