"""East–west section of the verified fictional 青峰 open-pit surface."""

from itertools import pairwise

import native_geometry as geom
import native_section
from cad_pit import _boundary, _paths
from cad_sheet import BLUE, GRAY, GRID, INK, PALE, RUST, TEAL, WARM, WHITE, Sheet, _num

_NORTH = 1000.0
_TERRAIN = ('缓坡草地', '山麓林地', '山脊')
_SLOPES = tuple(f'第{i}级坡面' for i in range(1, 8))
_SOURCE = {**dict.fromkeys(_TERRAIN, 'TERRAIN'), **dict.fromkeys(_SLOPES, 'SLOPE'),
           '采场上缘': 'BENCH', '台阶平台': 'BENCH', '螺旋坡道路基': 'ROAD', '坑底': 'FLOOR'}
_STYLE = {
    'TERRAIN': ('外围地表', '#437764', .40),
    'SLOPE': ('台阶坡面', '#913e1f', .60),
    'BENCH': ('平台与采场上缘', '#ad7535', .40),
    'ROAD': ('螺旋坡道路基', BLUE, .90),
    'FLOOR': ('坑底与接坡', INK, .60),
}


def _cut(model):
    """Require the complete teaching surface. Never include a display overlay."""
    if model.get('version') != '青峰露天矿 · 全矿模型':
        return None
    rows = {}
    for row in model['layers']:
        label = row['label'].split()[0]
        if label not in _SOURCE:
            continue
        if label in rows or row['module'] != ('geology' if label in _TERRAIN else 'pit'):
            return None
        if len(row['solids']) != 1:
            return None
        rows[label] = row
    if rows.keys() != _SOURCE.keys():
        return None

    meshes = [geom.Mesh(k, *rows[k]['solids'][0]) for k in _SOURCE]
    source = geom.Model([], meshes, dict.fromkeys(_SOURCE, (0, 0, 0)), [])
    section, stats = native_section.section(source, 'y', _NORTH)
    # An overhang, junction or coplanar patch cannot be read as one elevation per E.
    if any(stats[k] for k in ('branch_nodes', 'closed', 'coplanar_faces', 'rounding_collisions_5dp')):
        return None
    traces = sorted((s for s in section.strings if len(s.vertices) > 1), key=lambda s: s.vertices[0])
    if {s.layer for s in traces} != rows.keys():
        return None
    vertices = [p for s in traces for p in s.vertices]
    if any(a[0] >= b[0] for s in traces for a, b in pairwise(s.vertices)):
        return None
    touches = sorted({s.vertices[0] for s in section.strings if len(s.vertices) == 1} - set(vertices))
    gaps = []
    for left, right in pairwise(traces):
        a, b = left.vertices[-1], right.vertices[0]
        if a[0] > b[0]:
            return None
        if a != b:
            gaps.append((a, b))
    info = dict(north=_NORTH, east_min=vertices[0][0], east_max=vertices[-1][0],
                z_min=min(p[2] for p in vertices), z_max=max(p[2] for p in vertices),
                segments=stats['segments'], layers=len(rows), gaps=len(gaps), touches=len(touches))
    return rows, traces, touches, gaps, info


def _readings(traces):
    """Select real section vertices, including the two separate cuts through the ramp."""
    start, end = traces[0].vertices[0], traces[-1].vertices[-1]
    mid = (start[0] + end[0]) / 2
    samples = [(start, '西端 A'), (end, '东端 A′')]
    for layer, title in [('采场上缘', '采场上缘'), ('螺旋坡道路基', '坡道路基'), ('坑底', '坑底')]:
        paths = [s.vertices for s in traces if s.layer == layer]
        if layer == '坑底':
            p = min((p for line in paths for p in line), key=lambda p: abs(p[0] - mid))
            samples.append((p, title))
        else:
            for line in (paths[0], paths[-1]) if len(paths) > 1 else paths:
                samples.append((line[len(line)//2], title))
    # Pick a level platform on either side, clear of the ramp transitions.
    floor = min(p[2] for s in traces if s.layer == '坑底' for p in s.vertices)
    benches = [s.vertices for s in traces if s.layer == '台阶平台' and s.vertices[0][2] > floor and
               all(p[2] == s.vertices[0][2] for p in s.vertices)]
    for west in (True, False):
        candidates = [line[len(line)//2] for line in benches if (line[0][0] < mid) == west]
        if candidates:
            p = max(candidates, key=lambda p: min(abs(p[0] - a[0]) for a, _ in samples))
            samples.append((p, '台阶平台'))
    return sorted(samples)


def _locator(sheet, rows, info):
    """Fit separate XY outlines in a non-measurable panel below the E/Z grid."""
    layer = 'PIT_LOCATOR'
    sheet.text(17, 165, '剖切位置', 4, layer, TEAL, True)
    sheet.text(145, 165, '平面示意   /   不按主图比例', 3, layer, GRAY, align='end')
    sheet.rect(17, 169, 145, 256, layer, GRID)
    east, north = zip(*[p[:2] for r in rows.values() for p in r['solids'][0][0]])
    cx, cy = (min(east)+max(east))/2, (min(north)+max(north))/2
    unit = max((max(east)-min(east))/102, (max(north)-min(north))/76)

    def xy(p):
        return 81 + (p[0]-cx)/unit, 212.5 - (p[1]-cy)/unit

    # Only fill unambiguous closed mesh outlines. A hole must not be patched.
    for keys, ink, fill in [(rows, '#739787', '#edf4ed'),
                            ([k for k in rows if k not in _TERRAIN], WARM, '#f6eada'),
                            (['坑底'], INK, '#fefefd'), (['螺旋坡道路基'], BLUE, '#9fbbd5')]:
        try:
            lines = _paths(_boundary(dict(solids=[rows[k]['solids'][0] for k in keys])))
        except ValueError:
            continue
        if len(lines) == 1 and lines[0][0] == lines[0][-1]:
            sheet.path([xy(p) for p in lines[0]], layer, ink, .23, fill=fill)
    # Draw the actual open seams, keeping the breaks at the ramp.
    platforms = _boundary(rows['台阶平台'])
    for k in _SLOPES:
        try:
            seams = _paths(_boundary(rows[k]) & platforms)
        except ValueError:
            continue
        for seam in seams:
            sheet.path([xy(p) for p in seam], layer, '#b49375', .13)
    a, b = (xy((info[k], _NORTH)) for k in ('east_min', 'east_max'))
    sheet.line(a, b, layer, RUST, .42, (6, 1, 1, 1))
    for (x, y), label, sign in [(a, 'A', -1), (b, 'A′', 1)]:
        sheet.line((x, y-2), (x, y+2), layer, RUST, .6)
        sheet.text(x+sign*5, y+1.3, label, 4, layer, RUST, True, 'middle')
    sheet.text(137, 177, 'N', 3.5, layer, INK, True, 'middle')
    sheet.path([(137, 179), (135, 188), (137, 186), (139, 188)], layer, INK, .2, fill=INK, closed=True)


def _readout(sheet, readings):
    sheet.text(154, 165, '剖面交点读数', 4, 'TABLE_TEXT', TEAL, True)
    sheet.text(306, 165, '局部坐标   /   m', 3, 'TABLE_TEXT', GRAY, align='end')
    sheet.rect(154, 169, 306, 178, 'TABLE', None, 0, PALE)
    columns = [(160, 'middle'), (168, 'start'), (230, 'end'), (259, 'end'), (303, 'end')]
    for i in range(len(readings)+1):
        if i == 0:
            values = ['序号', '交点位置', '东坐标 E', '高程 Z', '距 A 水平距离']
        else:
            (x, _, z), title = readings[i-1]
            values = [f'{i:02}', title, f'{x:.3f}', f'{z:.3f}', f'{x-readings[0][0][0]:.3f}']
        y = 175.1 + i*8.6
        for (x, align), value in zip(columns, values):
            sheet.text(x, y, value, 3.24, 'TABLE_TEXT', TEAL if x == 160 else INK, not i, align)
        sheet.line((154, y+2.9), (306, y+2.9), 'TABLE', GRID, .13)

def _profile(sheet, traces, touches, gaps, readings):
    points = [p for s in traces for p in s.vertices] + touches
    sheet.frame([(e, z) for e, _, z in points], north=False, axes=('E', 'Z'), bounds=(34, 42, 305, 144))
    for op in sheet.ops:
        if op['layer'] == 'GRID_TEXT' and op.get('value') == 'E / m':
            op['y'] = 156
    sheet.text(34, 39, 'A   西', 3.6, 'PIT_DIRECTION', TEAL, True)
    sheet.text(169.5, 39, '东西向剖面   /   水平与垂直同一比例', 3.3, 'PIT_DIRECTION', GRAY, align='middle')
    sheet.text(305, 39, '东   A′', 3.6, 'PIT_DIRECTION', TEAL, True, 'end')

    def xy(p):
        return sheet.xy((p[0], p[2]))

    # Short edge ticks aid reading the low relief without exaggerating Z.
    ox, oy, scale = sheet.world
    tick = scale * 12.5
    for index in range(int((oy-144*scale)//tick)+1, int((oy-42*scale)//tick)+1):
        z = index * tick
        y = sheet.xy((ox, z))[1]
        if 44 < y < 142 and not any(o['layer'] == 'GRID_TEXT' and o['value'] == _num(z) for o in sheet.ops):
            sheet.line((34, y), (36, y), 'PIT_TICK', GRAY, .15)
            sheet.text(31.4, y+1, _num(z), 2.8, 'PIT_TICK', GRAY, align='end')
    for s in traces:
        kind = _SOURCE[s.layer]
        _, color, width = _STYLE[kind]
        sheet.path([xy(p) for p in s.vertices], 'PIT_SEC_' + kind, color, width)
    # Alternate labels above and below the section. Never erase the measured strokes.
    last = {True: 20, False: 20}
    for i, (p, label) in enumerate(readings, 1):
        x, y = xy(p)
        u = max(49, min(290, x))
        above = i % 2 == 1
        if u-last[above] < 28 or (y < 66 if above else y > 114):
            continue
        last[above] = u
        v = 55 if above else 122
        ink = BLUE if label == '坡道路基' else INK
        sheet.line((x, y), (u, v+10 if above else v-5), 'LEADER', ink, .15)
        sheet.dot((x, y), 1, 'ANCHOR', ink, .22, None)
        sheet.rect(u-13, v-4, u+13, v+8, 'LABEL_BOX', None, 0, WHITE)
        sheet.text(u, v, f'{i:02}   {label}', 3.1, 'LABEL', ink, True, 'middle')
        sheet.text(u, v+6, f'Z {p[2]:.3f}', 3.2, 'LABEL', ink, False, 'middle')
    for a, b in gaps:
        for p in (a, b):
            x, y = xy(p)
            sheet.line((x, y-2), (x, y+2), 'PIT_SECTION_WARN', RUST, .35)
    for p in touches:
        x, y = xy(p)
        for dy in (1.4, -1.4):
            sheet.line((x-1.4, y-dy), (x+1.4, y+dy), 'PIT_SECTION_WARN', RUST, .3)


def pit_section_sheet(model, name, stamp):
    """Return an optional A3 sheet. Incomplete surfaces must leave OP-01 usable."""
    try:
        cut = _cut(model)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError):
        return None
    if not cut:
        return None
    rows, traces, touches, gaps, info = cut
    readings = _readings(traces)
    plane = f'N={_num(_NORTH)} m'
    sheet = Sheet('OP-02', '露天采场 A–A′ 剖面图', name, stamp, '露天开采   /   采场剖面', True, plane)
    # Give the printed cutting plane its own unambiguous DXF identifier.
    next(o for o in sheet.ops if o.get('value') == plane and o['y'] == 26.2)['layer'] = 'PIT_SECTION_ID'
    _profile(sheet, traces, touches, gaps, readings)
    _locator(sheet, rows, info)
    _readout(sheet, readings)
    sheet.section(31.3, 1, '剖面交线')
    sheet.legend(51, [(title, color, width, ()) for title, color, width in _STYLE.values()], 8.8)
    sheet.section(93, 2, '剖切核对')
    sheet.metrics(112, [
        ('剖切方向', '由西向东'),
        ('水平跨度', f"{info['east_max']-info['east_min']:.3f} m"),
        ('高程范围', f"{info['z_min']:.3f} ~ {info['z_max']:.3f} m"),
        ('参与图层', f"{info['layers']} 层"),
        ('交线 / 线段', f"{len(traces)} 条 / {info['segments']} 段"),
        ('缺口 / 孤立触点', f"{len(gaps)} 处 / {len(touches)} 点"),
    ], 9.5)
    sheet.section(169, 3, '读图提示')
    sheet.notes(188, [
        '沿左下位置图的 A–A′ 线竖直剖切。',
        '横轴为东坐标 E，纵轴为高程 Z。',
        '编号与交点读数表对应。',
        '坡道仅画路基，接坡处高程有变化。',
        '交线仅取自地表与采场三角网。',
    ], 7.6)
    warning = bool(gaps or touches)
    sheet.text(320, 228, '竖短线标缺口端点，叉号标孤立触点。' if warning else '本剖面未发现缺口或孤立触点。',
               3.12, 'PIT_SECTION_WARN' if warning else 'NOTES', RUST if warning else TEAL, True)
    sheet.data.update(pit_section=info, detail=f'{plane} · A–A′ 西向东 · {len(traces)} 条交线')
    return sheet.finish([
        f'固定北坐标 {plane}，由西向东剖切。主图按原比例表示高程，平面位置图仅供定位。',
        '局部教学坐标，单位为米。读数表保留三位小数。未推断地下地层、矿体边界或工程量。'
    ], unit='剖面 E、Z / m')
