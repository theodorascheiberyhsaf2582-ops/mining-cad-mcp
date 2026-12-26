"""Check only the exported contents of the default 3DMine H classroom exercises.

Reading a file does not attest to its origin or establish which command was run.
"""
from collections import Counter, defaultdict
from decimal import localcontext
from itertools import product
from pathlib import Path
import re
from types import SimpleNamespace

import h_grid
import native_geometry
import view_dxf


RULES = {
    "V06": "五条已赋高程的等高线 DXF",
    "V07": "仅含完整地表三角网的 DXF",
    "V08": "修补后的完整地表三角网 DXF（仅核最终几何）",
    "V09": "SOURCE 原三线与 PREDICTED 加密两线的 DXF",
    "V10": "仅含五条零高程地形线的 DXF",
    "P02": "仅含五条零高程地形线的 DXF",
    "P12": "仅含完整地表三角网的 DXF",
    "P21": "H 版新建网格未加属性、未展开的质心 TXT",
    "P22": "H 版全域赋值、未展开的质心 TXT（MAT、TFE）",
}
_MESH = {"V07", "V08", "P12"}
_FLAT = {"V10", "P02"}
_EPS = 1e-6  # metres, absolute tolerance for exported DXF coordinates
V06_SUFFIXES = (".dxf", ".3ds")
V06_HINT = RULES["V06"] + "，或 H 版 3DS（仅限历史 CONTOUR 单层样式）"


def _result(ok, summary, *details):
    return dict(ok=ok, summary=summary, details=list(details))


def _polyface(fields, vertices):
    # The preview triangulates quads and drops unused nodes. Neither is a
    # valid export for this exercise. Allow split meshes and hidden edges.
    faces = [v for v in vertices if 71 in v]
    n = len(vertices) - len(faces)
    if int(fields.get(71, n)) != n or int(fields.get(72, len(faces))) != len(faces):
        raise ValueError("多面网格声明的节点或面片数量与实际记录不符")
    used = set()
    for face in faces:
        ids = [abs(int(face.get(k, 0))) for k in range(71, 75)]
        if ids[3] or len(set(ids[:3])) != 3:
            raise ValueError("需要三角面，检查四边面或重复顶点")
        used.update(ids[:3])
    if used != set(range(1, n + 1)):
        raise ValueError("多面网格存在孤立节点或无效索引")
    try:
        nodes = {view_dxf._xyz(v) for v in vertices if 71 not in v}
    except KeyError as exc:
        raise ValueError(f"多面网格节点缺少坐标组码 {exc}") from None
    if len(nodes) != n:
        raise ValueError("同一个多面网格内存在重复节点")


def _fields(kind, record):
    # Use the same scalar/vertex checks as native import. dict(record)
    # alone would silently replace an earlier conflicting LINE endpoint.
    if kind != "LWPOLYLINE" and sum(k == 42 for k, _ in record) > 1:
        raise ValueError(f"{kind} 的凸度组码重复")
    if kind == "LWPOLYLINE" and any(k == 30 for k, _ in record):
        raise ValueError("轻量折线请使用同一高程 38，不能混入逐点 Z 坐标")
    try:
        return native_geometry._fields(kind, record)
    except ValueError as exc:
        raise ValueError(f"{kind} 导出内容有误。{exc}") from None


def _objects(path, mesh):
    """Read H POLYFACE/LWPOLYLINE and the lab's POLYLINE/3DFACE subset."""
    records = iter(view_dxf._records(path))
    expected = "faces" if mesh else "lines"
    for kind, record in records:
        if kind not in ("POLYLINE", "LWPOLYLINE", "3DFACE"):
            raise ValueError(f"多余或不支持的图元 {kind[:40]}，请只导出题目要求的对象")
        fields = _fields(kind, record)
        vertices = []
        if kind == "POLYLINE":
            for tag, values in records:
                if tag == "SEQEND":
                    break
                if tag != "VERTEX":
                    raise ValueError("折线或多面网格缺 SEQEND")
                vertices.append(_fields(tag, values))
                if len(vertices) > 128:
                    raise ValueError("单个网格或折线的顶点记录超过本题范围")
            else:
                raise ValueError("折线或多面网格未结束")
            if int(fields.get(70, 0)) & 64:
                _polyface(fields, vertices)
        try:
            layer, group, values = view_dxf._entity(kind, record, vertices)
        except view_dxf._Skip as exc:
            raise ValueError(f"导出中有不支持的图元（{exc}）") from None
        except (KeyError, OverflowError) as exc:
            raise ValueError(f"{kind} 缺少必要字段或数值越界（{exc}）") from None
        if group != expected:
            raise ValueError("请仅导出三角网" if mesh else "请仅导出五条折线")
        if group == "lines" and int(fields.get(70, 0)) & 1:
            raise ValueError("地形线应为开口折线，请检查闭合位")
        if kind == "3DFACE" and len(values) != 1:
            raise ValueError("请导出三角形，不能用四边面替代")
        for obj in values:
            yield layer.upper(), obj


def _node(point, flat):
    x, y, z = point
    i, j = round(x / 20), round(y / 15)
    if not (0 <= i <= 4 and 0 <= j <= 4 and
            abs(x - 20*i) <= _EPS and abs(y - 15*j) <= _EPS):
        raise ValueError(f"点 ({x:g}, {y:g}) 偏离 20×15 m 网格或超出范围")
    target = 0 if flat else 100 + 5*i
    if abs(z - target) > _EPS:
        raise ValueError(f"点 ({x:g}, {y:g}) 高程为 {z:.12g} m，应为 {target} m")
    return i, j


def _h_contours(path):
    """V06 only. Match the observed styled H export without rewriting native data."""
    with path.open("rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("V06 的 H 版五线样本不应超过 4 KiB，请核对另存范围")
    try:
        rows = raw.decode("gbk").split("\r\n")
    except UnicodeDecodeError:
        raise ValueError("V06 仅支持 H 版 GBK 文本 3DS") from None
    # Require all 34 records and the final CRLF, with no trailing records.
    if len(rows) != 35 or rows[-1]:
        raise ValueError("V06 需要完整的 H 版五线 3DS，检查换行、缺行或多余记录")
    if (not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9_-]{1,100}\.3[dD][sS], 3DMine String File", rows[0])
            or rows[1:4] != ["file_version=3DMine_2009",
                             "1,7,0,1.00,1.00,0.00,0,0.5,0,Continuous,CONTOUR",
                             "0,0,0,0,0,0,0,0,"]):
        raise ValueError("文件头或图层不符，仅支持 H 版 2009 的 CONTOUR 教学样式")
    for start in range(4, 34, 6):
        if rows[start+5] != "0,0.000,0.000,0.000,-1,CONTINUOUS,1.00,0.000,1.00,0.41,0.71":
            raise ValueError(f"第 {start+6} 行不是本题的 H 版线结束记录")
        line = []
        for j in range(start, start+5):
            if not re.fullmatch(r"1,(?:(?:0|[1-9][0-9]{0,2})\.[0-9]{5},){3}", rows[j]):
                raise ValueError(f"第 {j+1} 行应为图层 1 上的北坐标、东坐标和高程，均保留五位小数")
            north, east, z = map(float, rows[j].split(",")[1:4])
            line.append((east, north, z))
        yield "CONTOUR", line


def _lines(code, path):
    found = set()
    is_h = code == "V06" and path.suffix.lower() == ".3ds"
    for layer, line in (_h_contours(path) if is_h else _objects(path, False)):
        if len(line) != 5:
            return _result(False, f"第 {len(found)+1} 条折线有 {len(line)} 点，应为 5 点")
        nodes = [_node(p, code in _FLAT) for p in line]
        i = nodes[0][0]
        column = [(i, j) for j in range(5)]
        if nodes not in (column, column[::-1]):
            return _result(False, "折线跨列、回折或点序错误", f"检查从 {line[0]} 开始的折线")
        if i in found:
            return _result(False, f"X={20*i} m 的地形线重复")
        if code == "V09":
            required = "PREDICTED" if i % 2 else "SOURCE"
            if layer != required:
                return _result(False, f"X={20*i} m 的线应在 {required} 层")
        found.add(i)
    if len(found) != 5:
        return _result(False, f"只找到 {len(found)}/5 条地形线",
                       f"缺少的 X 坐标为 {sorted(20*i for i in set(range(5))-found)} m")
    z = "全部为 0 m" if code in _FLAT else "由西向东依次为 100、105、110、115、120 m"
    note = "SOURCE 三条，PREDICTED 两条" if code == "V09" else "每条线的五个顶点按 Y 单调排列"
    if is_h:
        note += "，符合 H 版 3DS 的 CONTOUR 教学样式"
    return _result(True, "五条独立折线与 25 个顶点均相符", f"高程{z}", note)


def _surface(path):
    cells = defaultdict(list)
    seen = set()
    points = set()
    area = 0.0
    signs = set()
    for _, face in _objects(path, True):
        tri = frozenset(_node(p, False) for p in face)
        if len(tri) != 3:
            return _result(False, "存在退化三角面")
        if tri in seen:
            return _result(False, "三角面重复", f"重复面顶点为 {face}")
        seen.add(tri)
        points.update(tri)
        xs, ys = zip(*tri)
        lo = min(xs), min(ys)
        if max(xs)-lo[0] != 1 or max(ys)-lo[1] != 1:
            return _result(False, "三角面跨格或共线", f"检查顶点 {face}")
        cells[lo].append(tri)
        (x, y, _), (u, v, _), (w, t, _) = face
        cross = (u-x)*(t-y) - (v-y)*(w-x)
        signs.add(cross > 0)
        area += abs(cross) / 2
    # Each pair must share a diagonal, not a side. Adjacent cells then
    # necessarily match on full sides. Total area alone cannot detect overlap.
    bad = []
    for i, j in product(range(4), repeat=2):
        pair = cells[i, j]
        if len(pair) == 2:
            (x, y), (u, v) = pair[0] & pair[1]
            if x != u and y != v:
                continue
        bad.append((20*i, 15*j))
    counts = f"{len(points)}/25 个节点，{len(seen)}/32 片，投影 {area:.6f} m²（目标 4800）"
    if bad:
        return _result(False, f"{len(bad)} 个网格缺面、重叠或对角线不匹配",
                       counts, f"异常格左下角 XY 为 {bad}")
    if len(signs) > 1:
        return _result(False, "三角面法向不一致，请检查局部翻面", counts)
    if abs(area - 4800) > 0.002:
        return _result(False, "投影面积不符", counts)
    return _result(True, "16 格均完整覆盖，节点与高程相符", counts,
                   "每格两片共用对角线，外圈开放边 16 条",
                   "节点符合平面 Z=100+X/4，(50,30) 对应高程 112.5 m")


def _centroids(code, path):
    try:
        fields, rows = h_grid.table(path, "utf-8-sig", True, {})
    except UnicodeDecodeError:
        fields, rows = h_grid.table(path, "gb18030", True, {})
    attrs = {k.upper(): k for k in fields[6:]}
    required = {"MAT", "TFE"} if code == "P22" else set()
    grid = h_grid.Grid(SimpleNamespace(unit="m", ref=None, ref_unit=None,
                       origin=("0","0","72"), end=("60","40","132"), cell=("10","5","2")))
    coverage = Counter()
    sizes = Counter()
    total = 0
    misplaced = errors = 0
    first_error = ""
    for n, row in rows:
        center = h_grid.triples(row[k] for k in fields[:3])
        size = h_grid.triples(row[k] for k in fields[3:6])
        try:
            axes = grid.ranges(center, size)
        except ValueError as exc:
            return _result(False, f"第 {n} 行实块边界有误", str(exc))
        sizes[size] += 1
        # H merges 4×4×4 basic cells in the lower 40×40×56 m prism.
        # The east and upper margins contain aligned 2×2×2 groups.
        step = 4 if axes[0].start < 4 and axes[2].start < 28 else 2
        misplaced += any(a.start % step or len(a) != step for a in axes)
        coverage.update(product(*axes))
        total += len(axes[0]) * len(axes[1]) * len(axes[2])
        if code == "P22" and required <= attrs.keys():
            mat, tfe = h_grid.triples([row[attrs["MAT"]], row[attrs["TFE"]]])
            if mat != 2 or tfe != -1:
                errors += 1
                if not first_error:
                    first_error = f"第 {n} 行 MAT={mat}、TFE={tfe}，应为 2、-1"
        if total > 2 * grid.total:
            return _result(False, "累计覆盖超过 2880 格，存在大量重叠")
    count = sizes.total()
    desc = f"{count}/82 个实块，覆盖 {len(coverage)}/1440 格，去重体积 {len(coverage)*100} m³"
    missing = grid.total - len(coverage)
    repeated = sum(v > 1 for v in coverage.values())
    if missing or repeated:
        examples = []
        for label, condition in (("漏格", lambda n: n == 0), ("重格", lambda n: n > 1)):
            key = next((k for k in product(*grid.axes) if condition(coverage[k])), None)
            if key is not None:
                examples.append(f"{label}示例的基本格中心为 {tuple(map(float, grid.center(key)))} m")
        return _result(False, f"缺少 {missing} 个基本格，重复覆盖 {repeated} 格", desc, *examples)
    if count != 82:
        return _result(False, "基本格覆盖一致，分块数量与H版练习不符", desc)
    if misplaced:
        return _result(False, f"{misplaced} 个实块的尺寸或位置与 H 版分块不符", desc)
    if attrs.keys() != required:
        note = "P21 应为未添加属性的六列质心表" if not required else "P22 应仅增加 MAT 和 TFE 两列"
        return _result(False, note, desc)
    if errors:
        return _result(False, f"{errors} 个实块的赋值不符", desc, first_error)
    return _result(True, "H 版分块和本题属性相符", desc,
                   "14 块 40×20×8 m，68 块 20×10×4 m，零旋转，无漏格或重格",
                   "全域 MAT=2、TFE=-1" if required else "仅有质心坐标及三轴长度")


def check(code: str, path: Path) -> dict:
    """Check one default lesson export, without modifying or executing it."""
    path = Path(path)
    if code not in RULES:
        raise ValueError(f"当前无该课回读规则（{code}）")
    table = code in ("P21", "P22")
    exts = V06_SUFFIXES if code == "V06" else (".txt",) if table else (".dxf",)
    if not path.is_file() or path.suffix.lower() not in exts:
        raise ValueError(f"请提供 {V06_HINT if code == 'V06' else RULES[code]}")
    if table:
        if path.stat().st_size > 2 * 1024**2:
            raise ValueError("本题质心表超过 2 MiB，请核实导出范围")
        with localcontext() as ctx:
            ctx.prec = 160
            return _centroids(code, path)
    try:
        return _surface(path) if code in _MESH else _lines(code, path)
    except ValueError as exc:
        return _result(False, str(exc)[:240])
