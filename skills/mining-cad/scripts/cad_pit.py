"""Extract original 3-D linework for the fictional 青峰露天矿 teaching bundle.

Use extract_plan(verified_full_project_model). No I/O or third-party packages.
Closed paths repeat their initial vertex once. The coordinates are not shifted.
"""
from collections import Counter, defaultdict
from itertools import chain
from math import atan2, degrees


def _edge(a, b):
    return (a, b) if a < b else (b, a)


def _boundary(row, predicate=None):
    """Keep only free mesh edges. Compare shared vertices by exact XYZ."""
    edges = Counter()
    for vertices, faces in row['solids']:
        vertices = [tuple(v) for v in vertices]
        for i, j, k in faces:
            a, b, c = vertices[i], vertices[j], vertices[k]
            if predicate and not predicate(a, b, c):
                continue
            edges[_edge(a, b)] += 1
            edges[_edge(b, c)] += 1
            edges[_edge(c, a)] += 1
    return {edge for edge, n in edges.items() if n == 1}


def _paths(edges):
    """Return ordered connected components without bridging any gap."""
    neighbours = defaultdict(set)
    for a, b in edges:
        neighbours[a].add(b)
        neighbours[b].add(a)
    if any(len(adj) > 2 for adj in neighbours.values()):
        raise ValueError('青峰教学模型的边线出现分叉，请核对图层版本。')
    output = []
    while neighbours:
        start = min((v for v, adj in neighbours.items() if len(adj) == 1),
                    default=min(neighbours))
        line = [start]
        current = start
        while current in neighbours:
            other = min(neighbours[current])
            for a, b in ((other, current), (current, other)):
                neighbours[a].remove(b)
                if not neighbours[a]:
                    del neighbours[a]
            current = other
            line.append(current)
        output.append(line)
    return output


def _mode(line):
    return Counter(p[2] for p in line).most_common(1)[0][0]


def _feature(kind, line, label, row, **metadata):
    points = [list(p) for p in line]
    elevations = [p[2] for p in points]
    # Choose an actual vertex at the representative level, away from the ramp.
    indices = range(1, len(points)-1) if len(points) > 2 else range(1)
    level = metadata.get('level')
    j = min(indices, key=lambda i: (level is not None and points[i][2] != level,
                                    abs(i - (len(points)-1)/2)))
    p, q = points[j-1 if j else 0], points[j+1]
    tangent = degrees(atan2(q[1]-p[1], q[0]-p[0]))
    return dict(kind=kind, points=points, closed=points[0] == points[-1],
                label=label, anchor=points[j].copy(), angle=(tangent+90) % 180-90,
                source=row['layer'], zmin=min(elevations), zmax=max(elevations),
                **metadata)


def extract_plan(model):
    """Return dictionaries ready for an XY plan; see README.md for semantics."""
    if model.get('version') != '青峰露天矿 · 全矿模型':
        raise ValueError('仅适用于青峰露天矿的教学全矿模型。')
    layers = model['layers']
    def layer(key):
        matches = [l for l in layers if l['label'].split()[0] == key]
        if len(matches) != 1:
            raise ValueError('青峰教学图层未找到或重名：' + key)
        return matches[0]

    result = []
    def add(kind, line, label, row, **meta):
        result.append(_feature(kind, line, label, row, **meta))

    soil = layer('表土层')
    ground = set().union(*(_boundary(layer(k)) for k in ('缓坡草地', '山麓林地', '山脊')))
    outline, = _paths(ground & _boundary(soil))
    add('terrain', outline, '地表模型范围', soil)
    contours = layer('地形等高线')
    for _, line in contours['paths']:
        add('contour', line, f'{line[0][2]:g}', contours, level=line[0][2])
    rim = layer('采场境界')
    for _, line in rim['paths']:
        add('rim', line, '采场境界', rim)

    # The original display traces continue across the ramp. Use only actual
    # slope/platform seams, keeping the open ends at the ramp on every tier.
    platforms = _boundary(layer('台阶平台'))
    for stage in range(1, 8):
        slope = layer(f'第{stage}级坡面')
        crest, toe = sorted(_paths(platforms & _boundary(slope)), key=_mode, reverse=True)
        for kind, label, line in [('crest', '坡顶', crest), ('toe', '坡脚', toe)]:
            add(kind, line, f'第{stage}级{label}', slope, tier=stage, level=_mode(line))

    # Display deck and centreline are slightly raised. Provide the coincident
    # subgrade vertices separately, never subtract an assumed vertical offset.
    bed = {tuple(p[:2]): list(p) for v, _ in layer('螺旋坡道路基')['solids'] for p in v}
    axis = layer('连续中线')
    for _, line in axis['paths']:
        add('axis', line, '环坑道路中线', axis, bed_points=[bed[tuple(p[:2])] for p in line])
    paving = set(chain.from_iterable(_boundary(layer('环坑路面'))))
    shoulder = layer('两侧路缘')
    for line in _paths((a, b) for a, b in _boundary(shoulder) if a not in paving and b not in paving):
        add('road', line, '环坑道路外缘', shoulder, bed_points=[bed[p[:2]] for p in line])

    route = layer('连接道中线')
    for _, line in route['paths']:
        add('axis', line, '场区连接道中线', route)
    axis_xy = {tuple(p[:2]) for _, line in route['paths'] for p in line}
    access = layer('场区连接道')
    for line in _paths((a, b) for a, b in _boundary(access)
                       if a[:2] not in axis_xy and b[:2] not in axis_xy):
        add('road', line, '场区连接道外缘', access)

    for kind, key in [('yard', '坑底回车场'), ('pad', '东侧台坪'),
                      ('pile', '露天料堆'), ('mineral', '矿化带'),
                      ('building', '厂房与转运站'), ('silo', '双仓')]:
        item = layer(key)
        for line in _paths(_boundary(item)):
            # The wall mesh also includes top rings and silo collars.
            if kind in ('building', 'silo'):
                bottom = min(p[2] for v, _ in item['solids'] for p in v)
                if not all(p[2] == bottom for p in line):
                    continue
            add(kind, line, key, item)

    bridge = layer('连廊')
    roof = {}
    for vertices, _ in bridge['solids']:
        for x, y, z in vertices:
            roof[x, y] = max(roof.get((x, y), z), z)
    def top(*points):
        return all(roof[x, y] == z for x, y, z in points)
    for line in _paths(_boundary(bridge, top)):
        add('conveyor', line, '连廊上缘', bridge)
    return result
