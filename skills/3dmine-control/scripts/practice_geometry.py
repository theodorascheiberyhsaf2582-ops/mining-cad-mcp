"""Read-only DXF checks for additional default classroom assignments.

Checks the submitted geometry, not the application used or the editing history.
Coordinates are compared after rounding to six decimal places in metres.
"""
from collections import Counter, defaultdict
from itertools import pairwise
from math import dist
from pathlib import Path
from types import SimpleNamespace

import practice_returns as base
import tin_review as tin
import view_dxf


RULES = {
    "P13": "只导出落面后的两个 POINT 到同一 DXF",
    "V20": "单一 DXF，BEFORE、AFTER 各一张原范围三角网，LIMIT 为计算闭环",
    "V02": "只导出变换后的有向线段 A→B（Z=0）到 DXF",
    "V04": "只导出清理后的三条折线与两处交点标记 POINT 到 DXF（标记核 XY）",
    "V05": "导出接好断口的四顶点折线 DXF，可保留另三条候选",
    "P03": "导出矩形闭环、中线和 M 点 POINT 的 DXF",
    "P04": "导出两区闭环和修剪后中线的 DXF，可保留扣除三角形",
    "V11": "只导出 TOE、CREST 各三个合格闭环到 DXF",
    "V13": "导出 TOE、CREST 各三个闭环到 DXF，可带完整 SLOPE、BERM 面",
    "V14": "导出 TOE、CREST 各三个闭环到 DXF，可带完整 SLOPE、BERM 面",
}


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _read(path):
    """Keep explicit model objects, including POINT and two-vertex LINE."""
    lines, faces, points = defaultdict(list), defaultdict(list), []
    records = iter(view_dxf._records(path))
    count = 0
    for kind, record in records:
        _need(kind in {"POINT", "LINE", "LWPOLYLINE", "POLYLINE", "3DFACE"},
              f"含未要求或不支持的图元 {kind[:32]}，请检查选择集")
        fields = base._fields(kind, record)
        vertices = []
        if kind == "POLYLINE":
            for tag, data in records:
                if tag == "SEQEND":
                    break
                _need(tag == "VERTEX" and len(vertices) < 128, "折线或多面网格记录超出本题范围")
                vertices.append(base._fields(tag, data))
            else:
                raise ValueError("折线或多面网格缺 SEQEND")
            if int(fields.get(70, 0)) & 64:
                base._polyface(fields, vertices)
        try:
            layer, group, objects = view_dxf._entity(kind, record, vertices)
        except view_dxf._Skip as exc:
            raise ValueError(f"含不支持的图元（{exc}）") from None
        except (KeyError, OverflowError) as exc:
            raise ValueError(f"{kind} 坐标或字段有误（{exc}）") from None
        _need(kind != "3DFACE" or len(objects) == 1, "需三角形，不能用四边面替代")
        count += len(objects)
        _need(count <= 100, "图元超过教学范围，请仅导出要求的对象")
        for obj in objects:
            if group == "points":
                points.append(_round(obj))
            else:
                _need(len(obj) <= 20, "单条线顶点过多，请按原转折点导出")
                dest = lines if group == "lines" else faces
                dest[layer.upper()].append(tuple(map(_round, obj)))
    _need(count, "图中未发现模型空间图元")
    return lines, faces, points


def _round(point):
    return tuple(round(v, 6) for v in point)


def _rect(x0, y0, x1, y1, z=0):
    return ((x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z))


def _closed(nodes):
    return nodes + nodes[:1]


def _key(line):
    # A repeated end point is allowed because the H export can lose the
    # closed bit. Do not silently close an open polyline.
    if line[0] == line[-1]:
        ring = line[:-1]
        return ("ring", min(seq[i:]+seq[:i] for seq in (ring,ring[::-1]) for i in range(len(seq))))
    return ("line", min(line, line[::-1]))


def _compare(actual, expected, label):
    _need(len(actual) == len(expected), f"{label}共 {len(actual)} 条，应为 {len(expected)} 条")
    missing = Counter(map(_key, expected)) - Counter(map(_key, actual))
    if missing:
        _, coords = next(iter(missing))
        raise ValueError(f"{label}缺少匹配的线，请检查闭合、点序和坐标。目标顶点为 {coords}")


def _drawing(code, lines, points):
    curves = [obj for objs in lines.values() for obj in objs]
    if code == "P13":
        _need(not curves and len(points) == 2, f"应仅有两个 POINT，读到 {len(points)} 个点和 {len(curves)} 条线")
        expected = {(50,30), (23,31)}
        _need({p[:2] for p in points} == expected, f"两点 XY 应保持为 (50,30)、(23,31)，读到 {points}")
        for x, y, z in points:
            target = 100 + x/4
            _need(z == target, f"({x:g},{y:g}) 的 Z 为 {z:g} m，按地表面内插应为 {target:g} m")
        return ("两点落面坐标均相符", "XY 未变，(50,30) 高程 112.5 m，(23,31) 高程 105.75 m")

    if code == "V04":
        _compare(curves, [
            ((0,0,100),(8,0,100),(12,0,100)),
            ((3,-5,105),(3,5,105)),
            ((5,2,100),(9,7,100),(5,7,100),(9,2,100)),
        ], "清理后的折线")
        _need(sorted(p[:2] for p in points) == [(3,0),(7,4.5)], "交点标记应仅有 (3,0) 和 (7,4.5)")
        return ("三条折线与两处平交标记相符", "异线交点 (3,0)，自交点 (7,4.5)，不核标记 Z")

    if code == "P03":
        _need(points == [(30,20,0)], "应只标一个 M 点 (30,20,0)")
        _compare(curves, [_closed(_rect(0,0,60,40)), ((30,-5,0),(30,45,0))], "矩形与中线")
        return ("矩形、中线和 M 相符", "面积 2400 m²，AC 平距 72.111 m，中线长 50 m")

    _need(not points, f"多出 {len(points)} 个点，请只导出要求的线")
    if code == "V02":
        _need(curves == [((310,220,0),(470,340,0))], "仅提交一条从 (310,220,0) 到 (470,340,0) 的有向线段")
        return ("有向 AB 与控制线相符", "平距 200 m，相对原 AB 放大 2 倍，逆时针旋转 36.8699°")
    if code == "V05":
        main = ((0,0,100),(10,0,100),(11,0,100),(20,0,100))
        expected = [main]
        if len(curves) > 1:
            expected += [((10.6,0,105),(15,0,105)), ((11,0.4,100),(11,9,100)), ((13,0,100),(15,0,100))]
        _compare(curves, expected, "补口后的折线及保留线")
        return ("断口已连接，端点与中间节点相符", f"补口 {dist(main[1],main[2]):g} m，整线长 20 m")
    if code == "P04":
        expected = [
            _closed(_rect(0,0,30,40)),
            _closed(((30,0,0),(60,0,0),(60,28,0),(48,40,0),(30,40,0))),
            ((30,0,0),(30,40,0)),
        ]
        if len(curves) == 4:
            expected.append(_closed(((60,28,0),(60,40,0),(48,40,0))))
        _compare(curves, expected, "分区与中线")
        return ("两区边界、倒角与修剪中线相符", "中线 40 m，左区 1200 m²，右区 1128 m²，扣除 72 m²")
    raise ValueError("没有该题的线图规则")


def _check_quads(faces, quads, layer):
    """Two triangles in each prescribed convex panel must share a diagonal."""
    _need(len(faces) == 2*len(quads), f"{layer} 有 {len(faces)} 片，目标为 {2*len(quads)} 片")
    triangles = [frozenset(t) for t in faces]
    _need(len(set(triangles)) == len(triangles) and all(len(t) == 3 for t in triangles),
          f"{layer} 存在重复或退化面")
    _need(len({tin.area2(t)>0 for t in faces}) == 1, f"{layer} 有局部翻面")
    for quad in quads:
        match = [tri for tri in triangles if tri.issubset(quad)]
        a,b,c,d = quad
        _need(len(match) == 2 and match[0] & match[1] in ({a,c}, {b,d}),
              f"{layer} 面片缺失、坐标有误或同格重叠，请检查 {a} 附近")


def _benches(code, lines, faces):
    _need(set(lines) == {"TOE","CREST"}, "只保留 TOE 和 CREST 两层闭环，检查层名")
    rings = []
    for step in range(3):
        x, y, z = 50+step*10, 30+step*10, 80+step*6
        rings.extend((_rect(-x,-y,x,y,z), _rect(-x-6,-y-6,x+6,y+6,z+6)))
    for i, layer in enumerate(("TOE","CREST")):
        _compare(lines[layer], [_closed(r) for r in rings[i::2]], layer)
    notes = ["底界 100×60 m，Z=80 m，最高坡顶 152×112 m，Z=98 m，面积 17024 m²"]
    if faces:
        _need(code != "V11" and set(faces) == {"SLOPE","BERM"}, "只提交六条闭环或按题目保留完整坡面及平台")
        quads = defaultdict(list)
        for i,(a,b) in enumerate(pairwise(rings)):
            for j in range(4):
                quads["BERM" if i%2 else "SLOPE"].append((a[j-1],a[j],b[j],b[j-1]))
        for layer in quads:
            _check_quads(faces[layer], quads[layer], layer)
        notes.append("坡面 24 片，平台 16 片，均按各侧四角和共用对角线核对")
    else:
        notes.append("仅核六条闭环，不核坡面网")
    if code == "V14":
        notes.append("自上而下首级坡底宽 100 m，第二级坡底面积 9600 m²")
    return ("三条坡底环与三条坡顶环相符", *notes)


def _volume(lines, faces):
    _need(set(faces) == {"BEFORE","AFTER"}, "请分层导出 BEFORE 和 AFTER 两张三角网")
    mask = _rect(0,0,30,20)
    if set(lines) == {"LIMIT"}:
        _compare(lines["LIMIT"], [_closed(mask)], "LIMIT 计算边界")
        xs, ys = (-5,0,10,20,30,35), (-5,5,15,25)
    else:
        # Offline lesson plot carries the two 3-D edge loops instead of LIMIT.
        _need(set(lines) == {"EDGE_A","EDGE_B","ZERO"}, "原范围网须附 LIMIT 闭环，裁边例须有两期边线及零差线")
        xs, ys = (0,10,20,30), (0,20)
        _compare(lines["ZERO"], [((10,0,100),(10,20,100))], "ZERO 零差线")
        for layer in ("EDGE_A","EDGE_B"):
            ring = tuple((x,y,100 if layer == "EDGE_A" else 99+x/10)
                         for y in ys for x in (xs if y == 0 else xs[::-1]))
            _compare(lines[layer], [_closed(ring)], layer)
    meshes = []
    for layer in ("BEFORE","AFTER"):
        quads = [tuple((x,y,100 if layer == "BEFORE" else 99+x/10)
                       for x,y,_ in _rect(x0,y0,x1,y1))
                 for x0,x1 in pairwise(xs) for y0,y1 in pairwise(ys)]
        _check_quads(faces[layer], quads, layer)
        tris = [[tuple(map(tin.number,p)) for p in t] for t in faces[layer]]
        meshes.append(SimpleNamespace(tris=tris, xy=[tin.ccw([p[:2] for p in t]) for t in tris]))
    # The boundary has already been matched to the fixed XY rectangle.
    report = tin.calculate(*meshes, [tuple(map(tin.number,p[:2])) for p in mask], [], set())
    _need(not report["warnings"] and (report["common_area"],report["cut"],report["fill"]) == (600,100,400),
          "边界内覆盖或挖填积分与练习不符")
    return ("两期网格和计算范围相符", f"每期 {len(faces['BEFORE'])} 片，边界内公共投影 {report['common_area']:g} m²",
            f"按后期减前期积分，挖 {report['cut']:g} m³，填 {report['fill']:g} m³，净填 {report['net_fill']:g} m³")


def check(code: str, path: Path) -> dict:
    path = Path(path)
    _need(code in RULES, f"没有该课的几何检查规则（{code}）")
    _need(path.is_file() and path.suffix.lower() == ".dxf", "请提供单个文本 DXF 文件")
    try:
        lines, faces, points = _read(path)
        if code in {"V11","V13","V14","V20"}:
            _need(not points, f"多出 {len(points)} 个点，请检查导出范围")
            result = _volume(lines, faces) if code == "V20" else _benches(code, lines, faces)
        else:
            _need(not faces, "请排除三角网，仅导出题目要求的点或线")
            result = _drawing(code, lines, points)
        return base._result(True, *result)
    except ValueError as exc:
        return base._result(False, str(exc)[:240])
