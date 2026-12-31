"""UG-04. Read only the selected revision's physical design axes and readings."""
from __future__ import annotations

from collections import defaultdict
import math

import cad_sheet as cad


# vent_controls.LABELS, kept local so rendering does not start a solver or load a project.
_CONTROLS = {
    'door': ('风门', {'open': '开启', 'closed': '关闭有漏风'}),
    'regulator': ('调节风窗', {'open': '全开', 'throttled': '调节中'}),
    'stopping': ('密闭', {'sealed': '完全密闭', 'leaky': '有漏风'}),
    'curtain': ('风帘', {'raised': '掀起', 'lowered': '放下'}),
}
# Door type is a recorded attribute. Keep the existing VENT_DOOR pen and
# symbol for every subtype, independent of position, state and flow.
_DOORS = {'ordinary': '普通风门', 'automatic': '自动风门',
          'regulating': '调节风门', 'unknown': '风门（门型待核）'}
_SOURCE = {'saved': 'VSM 存档', 'independent': '独立试算', 'none': '无风量来源'}
_EPS = 1.e-7  # desk_view.flowSign and sync_flow_map._symbol
_LIMIT = 7

# Each symbol is made of pen strokes. The same strokes are used in
# callouts, the register and the editable legend, including in monochrome.
_BOX = ((-3.6, 2.45), (-3.6, -2.45), (3.6, -2.45), (3.6, 2.45), (-3.6, 2.45))
LEGEND = {
    'VENT_DOOR': ('风门', '#9b4a07', .48, (
        ((-3.5, 2.5), (-3.5, -2.5), (3.5, -2.5), (3.5, 2.5)),
        ((-2, 2.5), (-2, -1.4), (1.6, -.5), (1.6, 2.5), (-2, 2.5)))),
    'VENT_REGULATOR': ('调节风窗', '#1255a0', .46, (
        _BOX, ((-1.1, -2.45), (-1.1, 2.45)), ((1.1, -2.45), (1.1, 2.45)))),
    'VENT_STOPPING': ('密闭', '#ab282d', .5, (
        _BOX, ((-3.6, 2.45), (3.6, -2.45)), ((-3.6, -2.45), (3.6, 2.45)))),
    'VENT_CURTAIN': ('风帘', '#633491', .48, (
        ((-4, -2.5), (4, -2.5)), ((-3.6, -2.5), (-3.6, 2.5), (-2.4, 1.1),
        (-1.2, 2.5), (0, 1.1), (1.2, 2.5), (2.4, 1.1), (3.6, 2.5), (3.6, -2.5)))),
    'VENT_FOCUS': ('选中风路', '#154362', .86, (((-6, 0), (6, 0)),)),
    'VENT_FORWARD': ('正向   设计起点至终点', '#00665a', .72, (((-2, -2.2), (1.5, 0), (-2, 2.2)),)),
    'VENT_REVERSE': ('反向   设计终点至起点', '#a03863', .67, (
        ((-3, -2.2), (.25, 0), (-3, 2.2)), ((-.25, -2.2), (3, 0), (-.25, 2.2)))),
    'VENT_ZERO': ('零或近零   无方向', '#48566c', .47, (
        ((0, -2.4), (2.4, 0), (0, 2.4), (-2.4, 0), (0, -2.4)),)),
    'VENT_MISSING': ('缺测或冲突   不标风向', '#775316', .52, (
        ((-2, -2), (-2, 2)), ((2, -2), (2, 2)))),
}


def _symbol(h, key, center, unit=(1, 0), *, legend=False):
    _, color, weight, strokes = LEGEND[key]
    x, y = center
    dx, dy = unit
    for stroke in strokes:
        h.path([(x + dx*u - dy*v, y + dx*v + dy*u) for u, v in stroke],
               'LEGEND' if legend else key, color, weight)


def _number(v):
    return type(v) in (float, int) and -1.e9 <= v <= 1.e9


def _xyz(p):
    return isinstance(p, (list, tuple)) and len(p) == 3 and all(map(_number, p))


def _source(status, model):
    source = model.get('flow_source', status.get('flow_source'))
    if not isinstance(source, str) or source not in _SOURCE or source != status.get('flow_source', source):
        return 'none'
    # A save was already normalised to the original design axis by sync_model.
    # Never reverse saved_m3s again based on reversed_airways.
    if source == 'saved':
        axes = model.get('saved_axes', {})
        if not isinstance(axes, dict) or axes.get('flow_axis', 'source') not in ('source', 'design'):
            return 'none'
    return source


def _sample(row, source):
    i = row['airway_id']
    control = row.get('control')
    c = control if isinstance(control, dict) else {}
    kind, state = c.get('kind'), c.get('state')
    if not isinstance(kind, str) or kind not in _CONTROLS:
        kind = None
    if not kind or not isinstance(state, str) or state not in _CONTROLS[kind][1]:
        state = None
    ratio = c.get('position')
    point = None
    if (kind and _number(ratio) and 0 < ratio < 1 and
            type(c.get('airway_id', i)) is int and c.get('airway_id', i) == i):
        expected = [a + ratio*(b-a) for a, b in zip(row['start_m'], row['end_m'])]
        supplied = c.get('point_m', expected)
        if _xyz(supplied) and math.dist(expected, supplied) <= 1.e-5:
            point = expected

    q = row.get(source+'_m3s') if source != 'none' else None
    if not _number(q):
        q = None
        direction = 'missing'
    elif state == 'sealed' and abs(q) > 1.e-9:
        direction = 'conflict'
    elif q == 0:
        direction = 'zero'
    elif abs(q) <= _EPS:
        direction = 'near'
    else:
        direction = 'forward' if q > 0 else 'reverse'
    sample = dict(id=i, control=control is not None, kind=kind, state=state,
                  position=ratio if point else None, point_m=point, q=q,
                  direction=direction, arrow=False)
    if kind == 'door':
        value = c.get('door_type')
        sample['door_type'] = value if type(value) is str and value in _DOORS else 'unknown'
    return sample


def _physical(status, model, focus_id):
    rows = model.get('segments')
    if not isinstance(rows, (list, tuple)) or not 0 < len(rows) <= 6000:
        return None
    excluded = set()
    if status.get('example') == 'yunxiu_air':
        excluded.update((239, 240, 241))
    for doc in (status, model):
        report = doc.get('report_air') or {}
        if not isinstance(report, dict):
            return None
        ids = report.get('external_ids', ())
        if not isinstance(ids, (tuple, list)) or any(type(i) is not int for i in ids):
            return None
        excluded.update(ids)
    physical, seen = {}, set()
    for row in rows:
        if not isinstance(row, dict):
            return None
        i = row.get('airway_id')
        if type(i) is not int or not 0 < i < 10**9 or i in seen:
            return None
        seen.add(i)
        if i in excluded or row.get('role') == 'external':
            continue
        a, b = row.get('start_m'), row.get('end_m')
        if not _xyz(a) or not _xyz(b) or math.dist(a, b) < 1.e-7:
            return None
        physical[i] = row
    return physical if focus_id in physical else None


def _local(rows, focus_id):
    """Two junctions maximum. Never infer a connection from crossing plan lines."""
    nodes = defaultdict(list)
    for i, row in rows.items():
        for side in ('start', 'end'):
            key = cad._node_key(row, side)
            if key is not None:
                nodes[key].append(i)
    shown = [focus_id]
    frontier = [focus_id]
    visited = set()
    for _ in range(2):
        candidates = set()
        for i in frontier:
            for side in ('start', 'end'):
                key = cad._node_key(rows[i], side)
                if key is not None and key not in visited:
                    candidates.update(nodes[key])
                    visited.add(key)
        candidates.difference_update(shown)
        frontier = sorted(candidates, key=lambda k: (rows[k].get('control') is None, k))[:_LIMIT-len(shown)]
        shown.extend(frontier)
        if not frontier or len(shown) == _LIMIT:
            break
    return shown


def _facility(sample):
    if not sample['control']:
        return '无设施记录'
    if not sample['kind']:
        return '类型待核'
    name, states = _CONTROLS[sample['kind']]
    if sample['kind'] == 'door':
        name = _DOORS[sample['door_type']]
    return name+' · '+states.get(sample['state'], '状态待核')


def _quantity(q):
    if q is None:
        return '缺测'
    if q == 0:
        return '0.000'
    return f'{q:+.3e}' if abs(q) < .0005 else f'{q:+.3f}'


def _position(sample):
    p = sample['position']
    if p is None:
        return '位置待核' if sample['control'] else '—'
    value = f'{100*p:.2f}'
    return ('<0.01' if value == '0.00' else '>99.99' if value == '100.00' else value)+' %'


def _axis(row):
    # Keep design node order even for a negative reading.
    names = []
    for side in ('start_node', 'end_node'):
        node = row.get(side)
        if type(node) not in (str, int) or not str(node).strip():
            return '节点未列'
        names.append(cad._short(node, 12))
    return ' → '.join(names)


def _direction(row, sample):
    direction = sample['direction']
    if direction not in ('forward', 'reverse'):
        return {'missing': '缺测', 'conflict': '密闭读数冲突', 'zero': '零风量', 'near': '近零'}[direction]
    a, b = row['start_m'], row['end_m']
    result = '正向' if direction == 'forward' else '反向'
    if math.dist(a[:2], b[:2]) < 1.e-7:
        up = (b[2] > a[2]) == (direction == 'forward')
        return result + (' · 上行' if up else ' · 下行')
    return result


def _marker(h, sample, axes, anchors):
    i = sample['id']
    a, b = axes[i]
    length = math.dist(a, b)
    if length < 11:
        return
    direction = sample['direction']
    key = {'forward': 'VENT_FORWARD', 'reverse': 'VENT_REVERSE', 'near': 'VENT_ZERO',
           'zero': 'VENT_ZERO'}.get(direction, 'VENT_MISSING')
    sign = -1 if direction == 'reverse' else 1
    unit = tuple(sign*(v-u)/length for u, v in zip(a, b))
    for t in (.69, .31, .5, .83, .17):
        center = tuple(u+t*(v-u) for u, v in zip(a, b))
        if min(t, 1-t)*length < 4 or any(math.dist(center, p) < 6 for p in anchors):
            continue
        if any(cad._nearest_point(center, line)[1] < 4 for j, line in axes.items() if j != i):
            continue
        _symbol(h, key, center, unit)
        anchors.append(center)
        h.protect([center, center], 3.5)
        x, y = center
        h.blocked.append((x-3.3, y-3.3, x+3.3, y+3.3))
        sample['arrow'] = key in ('VENT_FORWARD', 'VENT_REVERSE')
        return


def _callout(h, row, sample, anchor, focus, gaps):
    """Attach a label to a known facility or identify the airway alone."""
    key = 'VENT_'+sample['kind'].upper() if sample['point_m'] else None
    color = LEGEND[key][1] if key else cad.INK
    tag = cad._air(row)
    titles = []
    if key:
        titles.append((tag+'   '+_facility(sample), 3.25))
        if key == 'VENT_DOOR':
            # Keep the full register and detail even where the plan can fit
            # only a compact label, or just the ID of the corresponding row.
            name = '门型待核' if sample['door_type'] == 'unknown' else _DOORS[sample['door_type']]
            state = _CONTROLS['door'][1].get(sample['state'], '状态待核')
            titles.extend(((tag+' '+name+'·'+state, 2.95), (tag+' '+name, 2.95)))
    titles.append((tag, 3.25))
    x, y = anchor
    l, t, r, b = h.extent
    for title, size in titles:
        w = cad.plot.text_width(title, size, True) + (14 if key else 5)
        for gap in gaps:
            for dx, dy in ((1, -1), (-1, 1), (1, 1), (-1, -1), (0, -1), (0, 1), (1, 0), (-1, 0),
                           (1, -.5), (-1, .5), (1, .5), (-1, -.5),
                           (.5, -1), (-.5, 1), (.5, 1), (-.5, -1),
                           (1, -.25), (-1, .25), (1, .25), (-1, -.25)):
                u, v = x+dx*gap, y+dy*gap
                a = u if dx > 0 else u-w if dx < 0 else u-w/2
                top, bottom = v-4.6, v+4.6
                if a < l+1 or a+w > r-1 or top < t+1 or bottom > b-1:
                    continue
                if h.clashes(a, top, a+w, bottom):
                    continue
                if any(a < x2+1 and a+w > x1-1 and top < y2+1 and bottom > y1-1
                       for x1, y1, x2, y2 in h.blocked):
                    continue
                end = (u, v if dx else v-dy*4.6)
                # Preserve the original sampling density for longer leaders.
                steps = max(20, math.ceil(20*gap/51))
                if any(x1 <= x+(end[0]-x)*s/steps <= x2 and y1 <= y+(end[1]-y)*s/steps <= y2
                       for x1, y1, x2, y2 in h.blocked for s in range(1, steps)):
                    continue
                h.blocked.append((a, top, a+w, bottom))
                h.line(anchor, end, 'LEADER', color, .22)
                h.protect([anchor, end], .5)
                h.rect(a, top, a+w, bottom, 'LABEL_BOX', color if focus else cad.GRID,
                       .4 if focus else .2, cad.WHITE)
                if key:
                    _symbol(h, key, (a+6, v))
                h.text(a+(11 if key else 2.5), v+1.1, title, size, 'VENT_LABEL', color, True)
                return True
    return False


def _plan(h, rows, samples):
    coords = [rows[s['id']][side] for s in samples for side in ('start_m', 'end_m')]
    east, north = zip(*(p[:2] for p in coords))
    scale = max(100, cad._scale(max(east)-min(east), max(north)-min(north), 254, 106))
    h.frame(coords, equal=scale, bounds=(34, 44, 305, 168))
    for op in h.ops:
        if op['layer'] == 'GRID_TEXT' and op['value'] == 'E / m':
            op.update(x=280, y=39)
    h.text(34, 39, '选列风路平面', 4.1, 'INSET_TITLE', cad.INK, True)
    h.text(75, 39, '带设施符号的引线落点为设施位置', 3.1, 'INSET_TITLE', cad.GRAY)
    focus = samples[0]['id']
    axes, anchors = {}, []
    for s in reversed(samples):
        i = s['id']
        a, b = axes[i] = tuple(h.xy(rows[i][side]) for side in ('start_m', 'end_m'))
        color = LEGEND['VENT_FOCUS'][1] if i == focus else '#638190'
        layer = 'VENT_FOCUS' if i == focus else 'VENT_AXIS'
        if math.dist(a, b) > 1.e-7:
            h.line(a, b, layer, color, .86 if i == focus else .42)
        else:
            h.dot(a, 1.85, layer, color, .5)
        h.protect([a, b], 1.3)
        for p in (a, b):
            h.dot(p, .98 if i == focus else .64, 'VENT_NODE', color, .32)
            anchors.append(p)
        if s['point_m']:
            anchors.append(h.xy(s['point_m']))
        else:
            # Reserve the airway label's leader origin separately from its
            # direction marker. An unlocated control gets no facility symbol.
            anchors.append(tuple((u+v)/2 for u, v in zip(a, b)))
    for s in samples:
        _marker(h, s, axes, anchors)
    # A longer door description can occupy the last nearby spot for a neighbour.
    # Keep the original positions first, then allow two more leader lengths.
    gaps = (8, 14, 21, 29, 39, 51)
    if any(s['kind'] == 'door' and s['point_m'] for s in samples):
        gaps += (68, 87)
    for s in samples:
        a, b = axes[s['id']]
        anchor = h.xy(s['point_m']) if s['point_m'] else tuple((u+v)/2 for u, v in zip(a, b))
        s['labelled'] = _callout(h, rows[s['id']], s, anchor, s['id'] == focus, gaps)
    for s in reversed(samples):
        if s['point_m']:
            key = 'VENT_'+s['kind'].upper()
            h.dot(h.xy(s['point_m']), 1.25, 'VENT_ANCHOR', LEGEND[key][1], .48)

def _register(h, rows, samples):
    h.line((10, 179), (314, 179), 'FRAME', cad.LINE, .28)
    h.rect(15, 181, 308, 190, 'PANEL', None, 0, cad.PALE)
    columns = [(18, '风路', 22), (44, '设计起点 → 终点', 58), (105, '设施类别与状态', 56),
               (163, '距设计起点 / 全长', 36), (246, '风量 / m³/s', 42), (254, '相对设计轴向', 50)]
    for j, (x, title, _) in enumerate(columns):
        h.text(x, 187, title, 3.28, 'TABLE_TEXT', cad.TEAL, True, 'end' if j == 4 else 'start')
    for n, s in enumerate(samples):
        row = rows[s['id']]
        y = 196.8+n*10.0
        if not n:
            h.rect(15, y-6.3, 308, y+3.5, 'PANEL', None, 0, '#fdf0dd')
        h.line((15, y+3.5), (308, y+3.5), 'TABLE_LINE', cad.GRID, .14)
        values = [cad._air(row), _axis(row), _facility(s), _position(s),
                  _quantity(s['q']), _direction(row, s)]
        for j, ((x, _, w), text) in enumerate(zip(columns, values)):
            ink = cad.INK
            if j == 2 and s['kind']:
                key = 'VENT_'+s['kind'].upper()
                _symbol(h, key, (x+4.5, y-1.1))
                ink = LEGEND[key][1]
                x += 11
                w -= 11
            if j == 3 and s['control'] and s['position'] is None:
                ink = cad.WARM
            if j >= 4:
                ink = {'forward': cad.TEAL, 'reverse': '#a03863', 'conflict': cad.RUST,
                       'missing': cad.WARM}.get(s['direction'], cad.GRAY)
            # The full unknown-door notice, including the leakage state, must
            # fit the 45 mm remaining after the symbol without ellipses.
            size = 3.05 if j == 2 and s.get('door_type') == 'unknown' else 3.36
            h.text(x, y, text, size, 'VENT_REGISTER', ink, not n or j in (2, 5),
                   'end' if j == 4 else 'start', w)


def _panel(h, rows, info):
    focus = info['rows'][0]
    row = rows[focus['id']]
    h.section(31.3, 1, '选中风路   /   '+cad._air(row))
    h.text(320, 51, _facility(focus), 4.1, 'VENT_DETAIL', cad.INK, True, maxw=84)
    h.text(320, 59, '起点至终点    '+_axis(row), 3.28, 'VENT_DETAIL', cad.GRAY, maxw=84)
    reading = '风量缺测' if focus['q'] is None else _quantity(focus['q'])+' m³/s    '+_direction(row, focus)
    h.text(320, 68, _SOURCE[info['source']]+'    '+reading, 3.55, 'VENT_DETAIL',
           cad.WARM if focus['direction'] in ('conflict', 'missing') else cad.TEAL, True, maxw=84)
    p = focus['point_m']
    if p:
        h.text(320, 77, '设施位置     从设计起点起算  '+_position(focus), 3.23, 'VENT_DETAIL', cad.INK)
        h.text(320, 85, f'E {p[0]:.3f}    N {p[1]:.3f}    Z {p[2]:.3f} m', 3.15,
               'VENT_DETAIL', cad.GRAY, maxw=84)
    else:
        note = '设施位置待核，平面未定位' if focus['control'] else '所选风路无设施记录'
        h.text(320, 77, note, 3.24, 'VENT_DETAIL', cad.WARM)
        h.text(320, 85, f"起点 Z {row['start_m'][2]:.3f}    终点 Z {row['end_m'][2]:.3f} m",
               3.15, 'VENT_DETAIL', cad.GRAY, maxw=84)
    h.section(90, 2, '设施与风向图例')
    for j, (key, (caption, *_)) in enumerate(LEGEND.items()):
        y = 109+j*9
        _symbol(h, key, (327.5, y-1.2), (-1, 0) if key == 'VENT_REVERSE' else (1, 0), legend=True)
        h.text(339, y, caption, 3.25, 'LEGEND_TEXT', cad.INK)
    h.section(188, 3, '范围与判读')
    count = len(info['rows'])
    controls = sum(s['control'] for s in info['rows'])
    h.notes(206, [
        f"图列 / 实体风路   {count} / {info['physical_count']}     设施   {controls} / {info['control_count']}",
        f"只列两级内邻接风路，排除外部支路 {info['excluded']} 条。",
        '符号表示类别，状态与风向以表中记录为准。',
        '短线、重合或竖直投影可省略标记。',
        '本图为局部复核图，不能代替全矿通风系统图。'], 6.8)


def vent_sheet(status, focus_id):
    """Optional UG-04 in original EN coordinates. No solves or project I/O."""
    if not isinstance(status, dict) or type(focus_id) is not int:
        return None
    model = status.get('model')
    if (not isinstance(model, dict) or status.get('state', 'clean') != 'clean' or
            status.get('pending') or status.get('settling') or
            not all(isinstance(status.get(k), str) and status[k].strip() for k in ('session', 'revision'))):
        return None
    rows = _physical(status, model, focus_id)
    if not rows:
        return None
    source = _source(status, model)
    shown = _local(rows, focus_id)
    samples = [_sample(rows[i], source) for i in shown]
    if not any(s['control'] or s['q'] is not None for s in samples):
        return None
    n = sum(r.get('control') is not None for r in rows.values())
    # Count register rows, including unlocated doors, only in the local selection.
    door_types = dict.fromkeys(_DOORS, 0)
    for sample in samples:
        if sample['kind'] == 'door':
            door_types[sample['door_type']] += 1
    info = dict(source=source, physical_count=len(rows), control_count=n, door_types=door_types,
                excluded=len(model['segments'])-len(rows), rows=samples)
    selected = cad._air(rows[focus_id])
    title = '通风设施与风向复核图'
    subtitle = f"局部选列    {selected}    /    {_SOURCE[source]}"
    h = cad.Sheet('UG-04', title, status['session'], status['revision'], '地下开采   /   通风复核',
                  bool(status.get('teaching') or model.get('teaching')), subtitle)
    _plan(h, rows, samples)
    _register(h, rows, samples)
    _panel(h, rows, info)
    h.data.update(selected=focus_id, shown=shown, vent=info,
                  detail=f"{selected} · {_SOURCE[source]} · 选列 {len(shown)} 条风路")
    return h.finish([
        '风量按设计轴向带符号，绝对值不大于 0.0000001 m³/s 时不判方向。设施位置沿三维轴线起算。',
        '平面交叉不表示连通。试算仅供检查输入，存档读数不证明本次原厂解算或收敛。本图不作为生产依据。'])
