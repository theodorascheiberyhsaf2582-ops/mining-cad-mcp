"""只核对本套教学数据导出的模型空间几何，不鉴定操作过程或工程成果。

与 practice_geometry 共用 DXF 解析和坐标取整。保留每个点、每条线和
每片三角形的重数。不得把残缺选择集按面积、体积或数量近似放行。
"""
from collections import Counter
from itertools import pairwise
from math import atan2, cos, pi, sin
from pathlib import Path

import practice_geometry as geo
from practice_returns import _result
import view_dxf


RULES = {
    "V12": "仅交恢复出的四角底界闭环，附两条线段分别连接东西、南北剖面的低端点。",
    "V19": "仅交落面后的九顶点中线及 X=25 m 处连接两侧路缘的横线，保留原高程至少六位小数。",
    "V22": "只交 X=0 断面正 Y 路缘到首次接地的四顶点折线，按原空间坐标，不带路面和地面延长线。",
    "V25": "按各站原 X 作纵剖面，图上 Y 用高程、Z 置零。只交地面、沟底两条五顶点折线及五条同站竖距线。",
    "V28": "只交 Y=0 空间剖面两侧最高坡顶之间的连续折线，仅留坡折点，不含两端平地延长线。",
    "V31": "只交九个 ROOF 控制点按原格网建的顶板三角网，另附指定剖切起终点在顶板上的两点直线。",
    "V33": "只交三孔确定的顶板、底板三角面各一片，另以 POINT 标记两检查孔与顶底板的四个交点。",
    "V60": "只交四条原 OFFSETS 线段和依次连接四站 VERTICAL 下端点的底中折线。",
    "V62": "按站恢复原空间线段，每站各连 LEFT 至 RIGHT、TOP 至 BASE。只交这八条两点线。",
    "V63": "各站左右腰线点竖直下移一个腰高后横向连接。只交这四条两点底宽线。",
    "V71": "只交保留边界并同步平滑一轮后的地表三角网，按原网格分格，每格用两片三角形。",
    "V79": "将 RAMP、LINK 顺接为一条沿正 X 的三顶点空间折线，仅导出此线，保留变坡点。",
    "P05": "只交展开后的 A 至 B 折线和坑底起点、B 端两个 POINT。折线只留两端及坡折点，图上 X 为里程、Y 为原高程、Z 为零。",
    "P20": "只交顶底板及外缘侧壁组成的完整闭壳。顶底按原格网、侧壁按外缘相邻节点分格，每格两片三角形，法向一致。",
    "P38": "从起点到终点每 10 m 导出一条两点线，含首末站。只交腰高处左右交点间的线段，不留断面延长线。",
    "P39": "依次连接四站底中点、四站顶中点，另连各站底中至顶中。只交两条四顶点折线和四条竖线。",
    "P41": "从进入线起点正向连到离开线终点，保留切点，弧分 16 等角弦。只交一条三维折线，坐标至少六位小数，读数用解析弧长。",
    "P42": "仅交两条线的去重顶点，每处用一个 POINT 表示。另从共用接点向支线下一点画一条两点线，标明接入位置。",
}
RULES = {code: "文本 DXF。" + task for code, task in RULES.items()}
SUFFIXES = {code: (".dxf",) for code in RULES}


def _lines(actual, expected, directed=False):
    if len(actual) != len(expected):
        raise ValueError(f"读到 {len(actual)} 条线，应交 {len(expected)} 条。检查拆线、重复或漏选。")
    # Match whole objects, not an unordered bag of vertices.
    key = tuple if directed else geo._key
    expected = [tuple(map(geo._round, obj)) for obj in expected]
    missing = Counter(map(key, expected)) - Counter(map(key, actual))
    if missing:
        index = next(i for i, obj in enumerate(expected) if key(obj) in missing)
        line = expected[index]
        note = "起点及方向" if directed else "闭合" if line[0] == line[-1] else "端点"
        raise ValueError(f"未匹配第 {index+1} 个目标线对象，起点附近 {line[0]}。请查{note}、点序、顶点数及高程。")


def _points(actual, expected):
    if Counter(actual) != Counter(expected):
        raise ValueError(f"POINT 不符，收到 {len(actual)} 个，应有 {len(expected)} 个。请查三维坐标、漏点和重复点。")


def _profile(unfold):
    # XZ turns common to the spatial cut and the station/elevation trace.
    west = [(-76, 98), (-70, 92), (-66, 92), (-60, 86), (-56, 86), (-50, 80)]
    turns = west + [(-x, z) for x, z in reversed(west)]
    if unfold:
        return [(round(x+85.12, 6), z, 0) for x, z in [(-85.12, 98), *turns, (85.12, 98)]]
    return [(x, 0, z) for x, z in turns]


def _station_lines(code):
    # 60_marks, 62_groups and 63_waist share floor levels and offsets.
    # Traverses, four-point side marks and waist points have different Z.
    widths = []
    verticals = []
    for i, (left, right, floor, top, mark, side) in enumerate((
        (2.2, -2.1, 50.6, 53.9, 52.0, 52.5),
        (2.4, -2.2, 50.4, 53.5, 51.7, 52.1),
        (2.0, -2.1, 50.0, 53.1, 51.5, 51.7),
        (2.1, -2.3, 49.6, 52.9, 51.0, 51.5),
    )):
        x, mid = 10*i, (left+right)/2
        z = {"V60": mark, "V62": side, "V63": floor}[code]
        widths.append([(x, right, z), (x, left, z)])
        verticals.append([(x, mid, floor), (x, mid, top)])
    if code == "V60":
        return widths + [[v[0] for v in verticals]]
    return widths + (verticals if code == "V62" else [])


def _drawing(code):
    if code == "V12":
        bottom = geo._closed(geo._rect(-50, -30, 50, 30, 80))
        return [bottom, [(-50, 0, 80), (50, 0, 80)], [(0, -30, 80), (0, 30, 80)]], []
    if code == "V19":
        center = [(i*12.5, 0, 80+0.375*i+3*cos(pi*i/8)) for i in range(9)]
        return [center, [(25, y, center[2][2]) for y in (-4, 4)]], []
    if code == "V22":
        return [[(0, 4, 80), (0, 11.5, 86), (0, 15.5, 86), (0, 20, 89.6)]], []
    if code == "V25":
        ground = [(20*i, 80-0.3*i, 0) for i in range(5)]
        invert = [(x, y-1.2, 0) for x, y, _ in ground]
        return [ground, invert, *zip(ground, invert)], []
    if code == "V28":
        return [_profile(False)], []
    if code in {"V60", "V62", "V63"}:
        return _station_lines(code), []
    if code == "V79":
        return [[(0, 30, 110), (130, 30, 100), (180, 30, 100)]], []
    if code == "P05":
        trace = _profile(True)
        return [trace], [trace[6], trace[-1]]
    if code == "P38":
        # Unit direction (0.8,0.6), left normal (-0.6,0.8).
        spans = [(2, 1.9), (2.4, 2.15), (2.5, 2.4), (2.3, 2.5), (2.1, 2)]
        return [[(10+8*i-0.6*d, 20+6*i+0.8*d, 51.2) for d in (left, -right)]
                for i, (left, right) in enumerate(spans)], []
    if code == "P39":
        base = [(120+0.6*s, 80+0.8*s, 45+0.02*s) for s in (0, 8, 20, 30)]
        top = [(x, y, z+h) for (x, y, z), h in zip(base, (3.3, 3.5, 3.6, 3.4))]
        return [base, top, *zip(base, top)], []
    if code == "P41":
        theta = atan2(40, 30)
        arc = [(44+12*sin(i*theta/16), 12-12*cos(i*theta/16), 60) for i in range(17)]
        return [[(0, 0, 60), *arc, (80, 40, 60)]], []
    if code == "P42":
        junction, next_point = (50, 0, 60), (62, -12, 59)
        return [[junction, next_point]], [(0, 0, 60), junction, (80, 40, 60), next_point, (80, -12, 59)]
    raise ValueError("没有本题的点线核对规则。")


def _grid(xs, ys, node):
    return [[node(x, y) for x, y in ((a, c), (b, c), (b, d), (a, d))]
            for a, b in pairwise(xs) for c, d in pairwise(ys)]


def _roof(x, y):
    return x, y, round(105-0.15*x+0.05*y, 6)


def _floor(x, y):
    return x, y, round(99-0.2*x+0.03*y, 6)


def _smoothed(x, y):
    # One synchronous pass. The +3 m source anomaly contributes half to
    # itself and one eighth to each of its four orthogonal neighbours.
    steps = abs(x-40)//20 + abs(y-30)//15
    return x, y, 100+x/4+{0: 1.5, 1: 0.375}.get(steps, 0)


def _shell(faces, panels):
    # Vertical sides cannot be checked using the sign of the XY projection.
    triangles = {frozenset(face) for face in faces}
    if len(faces) != 2*len(panels) or len(triangles) != len(faces) or any(len(t) != 3 for t in triangles):
        raise ValueError("闭壳应有 32 个互异的非退化三角面。请检查顶底、侧壁、重复面与漏面。")
    for a, b, c, d in panels:
        pair = [t for t in triangles if t.issubset((a, b, c, d))]
        if len(pair) != 2 or pair[0] & pair[1] not in ({a, c}, {b, d}):
            raise ValueError(f"闭壳在 {a} 附近的面片不符。核实四角、对角线和相邻格。")
    edges = Counter((a, b) for t in faces for a, b in pairwise((*t, t[0])))
    if any(n != 1 or edges[b, a] != 1 for (a, b), n in edges.items()):
        raise ValueError("闭壳存在未反向配对的边，请检查局部翻面或接缝。")


def _surface(code, faces, lines, points):
    if code == "V33":
        control = ((0, 0), (60, 0), (0, 40))
        want = [frozenset(node(*p) for p in control) for node in (_roof, _floor)]
        if Counter(map(frozenset, faces)) != Counter(want):
            raise ValueError("顶底两片三角面不符。只以 ZK01、ZK07、ZK03 为控制孔，分别配对上下穿层点。")
        _lines(lines, [])
        _points(points, [node(*p) for p in ((0, 20), (30, 0)) for node in (_roof, _floor)])
        return "三孔控制面和两检查孔的交点相符。"
    _points(points, [])
    _lines(lines, [[_roof(0, 0), _roof(30, 40)]] if code == "V31" else [])
    if code == "V71":
        geo._check_quads(faces, _grid(range(0, 81, 20), range(0, 61, 15), _smoothed), "平滑网")
        return "平滑网相符，中心、四邻、其余节点和各格覆盖均已检查。"
    xs, ys = (0, 30, 60), (0, 20, 40)
    panels = _grid(xs, ys, _roof)
    if code == "V31":
        geo._check_quads(faces, panels, "顶板")
        return "顶板格网和指定剖切端点相符。"
    panels += _grid(xs, ys, _floor)
    perimeter = [(0, 0), (30, 0), (60, 0), (60, 20), (60, 40), (30, 40), (0, 40), (0, 20), (0, 0)]
    panels.extend([_roof(*a), _roof(*b), _floor(*b), _floor(*a)] for a, b in pairwise(perimeter))
    _shell(faces, panels)
    return "顶底板和外缘侧壁相符，所有边均反向配对。"


def _preflight(path):
    # The shared reader checks first coordinates and face fields. In LINE
    # the second endpoint also needs protection against last-value-wins.
    for kind, record in view_dxf._records(path):
        if kind == "LINE":
            for key in (11, 21, 31):
                if sum(k == key for k, value in record) > 1:
                    raise ValueError("LINE 终点坐标组码重复，请重新导出。")
        if any(view_dxf._number(value) for key, value in record if key == 39):
            raise ValueError("含非零厚度图元，请仅导出普通点线和三角面。")


def check(code, path):
    """Read one bounded classroom DXF. Reject unknown tasks and all extra objects."""
    if code not in RULES:
        return _result(False, "未登记的图件核对题。")
    try:
        path = Path(path)
        if path.suffix.lower() != ".dxf" or path.is_symlink() or not path.is_file():
            raise ValueError("请选择单个本地文本 DXF 文件。")
        _preflight(path)
        by_line, by_face, points = geo._read(path)
        lines = [obj for group in by_line.values() for obj in group]
        faces = [obj for group in by_face.values() for obj in group]
        if code in {"V31", "V33", "V71", "P20"}:
            summary = _surface(code, faces, lines, points)
        else:
            if faces:
                raise ValueError("请排除三角网，只导出要求的点线。")
            expected, marks = _drawing(code)
            _points(points, marks)
            _lines(lines, expected, directed=code in {"V79", "P05", "P41", "P42"})
            summary = "作业的点线坐标、顶点顺序和对象数相符。"
        return _result(True, summary, f"模型空间共 {len(lines)} 条线、{len(points)} 个点、{len(faces)} 个三角面。",
                       "坐标按米取小数点后六位比较。只核几何，不核图层、操作过程或软件来源。")
    except (ValueError, TypeError, OSError, ArithmeticError, IndexError, KeyError) as exc:
        return _result(False, str(exc)[:240], RULES[code])
