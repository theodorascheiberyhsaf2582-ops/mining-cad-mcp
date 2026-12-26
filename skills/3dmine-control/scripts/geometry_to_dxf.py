"""Bounded, dependency-free geometry-to-DXF interchange for 3DMine imports.

This creates a standard geometry file, not a 3DMine database or ore/block model.
Coordinates retain the input coordinate system and units.
"""
import argparse
from decimal import Decimal
import json
import math
from pathlib import Path
import re


def xyz(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError('Each vertex needs exactly three coordinates')
    if any(isinstance(n, bool) or not isinstance(n, (int, float, Decimal)) for n in value):
        raise ValueError('Coordinates must be numbers')
    if any((isinstance(n, Decimal) and not n.is_finite()) or not -10**9 <= n <= 10**9
           for n in value):
        raise ValueError('Coordinates must be finite and within +/- 1e9')
    result = tuple(float(n) for n in value)
    if any(n != 0 and f == 0 for n, f in zip(value, result)):
        raise ValueError('Coordinate underflows double precision')
    return result


def _grids(source, output):
    """Check the source values and the doubles round-tripped by .17g."""
    # Scale by a common denominator for exact predicates, avoiding floating
    # point cancellation. These auxiliary integers never reach the DXF.
    for points in (output, source):
        ratios = [[(n, 1) if isinstance(n, int) else n.as_integer_ratio()
                   for n in p] for p in points]
        scale = 1
        for row in ratios:
            for _, den in row:
                scale = scale // math.gcd(scale, den) * den
        yield [tuple(num * (scale // den) for num, den in row) for row in ratios]
        if points is output and all(tuple(a) == b for a, b in zip(source, output)):
            break


def _sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def _cross(a, b):
    return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def _intersects(a, b, c, d):
    """Exact 3D segment test; caller has checked overlapping bounding boxes."""
    u, v, w = _sub(b, a), _sub(d, c), _sub(c, a)
    normal = _cross(u, v)
    if not any(normal):
        return not any(_cross(w, u))  # Parallel and collinear.
    if _dot(normal, w):
        return False  # Skew, even if a projection looks crossed.
    axis = next(i for i in range(3) if normal[i])
    lo, hi = sorted((0, normal[axis]))
    return lo <= _cross(w, v)[axis] <= hi and lo <= _cross(w, u)[axis] <= hi


def _check_ring(pts):
    edges = list(zip(pts, pts[1:] + pts[:1]))
    directions = [_sub(b, a) for a, b in edges]
    for i, v in enumerate(directions):
        u = directions[i-1]
        if not any(_cross(u, v)) and _dot(u, v) < 0:
            raise ValueError('Closed polyline has collinear backtracking edges')

    # Sweep the widest axis; test only non-neighbours with overlapping boxes.
    axis = max(range(3), key=lambda k: max(p[k] for p in pts) - min(p[k] for p in pts))
    boxes = [(tuple(map(min, a, b)), tuple(map(max, a, b)), i)
             for i, (a, b) in enumerate(edges)]
    active = []
    for lo, hi, i in sorted(boxes, key=lambda box: box[0][axis]):
        active = [box for box in active if box[1][axis] >= lo[axis]]
        for left, right, j in active:
            if abs(i-j) in (1, len(edges)-1):
                continue
            if any(hi[k] < left[k] or right[k] < lo[k] for k in range(3)):
                continue
            if _intersects(*edges[i], *edges[j]):
                raise ValueError('Closed polyline has intersecting non-adjacent edges')
        active.append((lo, hi, i))


def validate(spec):
    if not isinstance(spec, dict) or spec.get('schema') != '3dmine-geometry/1':
        raise ValueError('Expected schema 3dmine-geometry/1')
    objects = spec.get('objects')
    if not isinstance(objects, list) or not 1 <= len(objects) <= 10000:
        raise ValueError('Expected 1..10000 geometry objects')
    clean, vertices = [], 0
    layers, faces = {}, set()
    for item in objects:
        if not isinstance(item, dict) or set(item) - {'closed'} != {'type', 'layer', 'vertices'}:
            raise ValueError('Expected type, layer, vertices and optional polyline closed flag')
        kind, layer = item['type'], item['layer']
        if not isinstance(layer, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,30}', layer):
            raise ValueError('Use a 1..31 character ASCII layer name')
        if kind not in ('point', 'polyline', 'triangle') or not isinstance(item['vertices'], list):
            raise ValueError('Supported types: point, polyline, triangle')
        if layers.setdefault(layer.lower(), layer) != layer:
            raise ValueError('Layer names must not differ only by case: ' + layer)
        closed = item.get('closed', False)
        if 'closed' in item and (kind != 'polyline' or not isinstance(closed, bool)):
            raise ValueError('closed must be a boolean and is only allowed on polylines')
        count = len(item['vertices'])
        if kind == 'point' and count != 1 or kind == 'triangle' and count != 3:
            raise ValueError('Point needs 1 vertex; triangle needs 3')
        if kind == 'polyline' and not 2 <= count <= 10000:
            raise ValueError('Polyline needs 2..10000 vertices')
        vertices += count
        if vertices > 100000:
            raise ValueError('At most 100000 vertices per file')
        source = item['vertices']
        points = [xyz(p) for p in source]
        if kind == 'polyline':
            if any(a == b for a, b in zip(points, points[1:])):
                raise ValueError('Polyline has a zero-length edge')
            if closed:
                if points[0] == points[-1]:
                    if tuple(source[0]) != tuple(source[-1]):
                        raise ValueError('Distinct ring endpoints coincide at double precision')
                    points.pop()
                    source = source[:-1]
                if len(points) < 3 or len(set(points)) != len(points):
                    raise ValueError('Closed polyline needs at least three vertices and no repeated vertices')
                for grid in _grids(source, points):
                    _check_ring(grid)
        if kind == 'triangle':
            for a, b, c in _grids(source, points):
                if not any(_cross(_sub(b, a), _sub(c, a))):
                    raise ValueError('Triangle vertices must not be collinear')
            face = (layer, tuple(sorted(points)))
            if face in faces:
                raise ValueError('Duplicate triangle in layer ' + layer)
            faces.add(face)
        clean.append(dict(type=kind, layer=layer, vertices=points))
        if closed:
            clean[-1]['closed'] = True
    return clean


def to_dxf(spec):
    objects = validate(spec)
    parts = []
    def emit(*pairs):
        for code, value in pairs:
            parts.extend((str(code), format(value, '.17g') if isinstance(value, float) else str(value)))
    def point(p, offset=0):
        emit((10+offset, p[0]), (20+offset, p[1]), (30+offset, p[2]))
    emit((0, 'SECTION'), (2, 'HEADER'), (9, '$ACADVER'), (1, 'AC1009'), (0, 'ENDSEC'),
         (0, 'SECTION'), (2, 'TABLES'), (0, 'TABLE'), (2, 'LTYPE'), (70, 1),
         (0, 'LTYPE'), (2, 'CONTINUOUS'), (70, 0), (3, 'Solid line'), (72, 65), (73, 0), (40, 0.0), (0, 'ENDTAB'))
    layers = ['0'] + sorted({o['layer'] for o in objects})
    emit((0, 'TABLE'), (2, 'LAYER'), (70, len(layers)))
    for i, layer in enumerate(layers):
        emit((0, 'LAYER'), (2, layer), (70, 0), (62, 7 if not i else (i % 6) + 1), (6, 'CONTINUOUS'))
    emit((0, 'ENDTAB'), (0, 'ENDSEC'), (0, 'SECTION'), (2, 'BLOCKS'), (0, 'ENDSEC'),
         (0, 'SECTION'), (2, 'ENTITIES'))
    for item in objects:
        kind, layer, points = item['type'], item['layer'], item['vertices']
        if kind == 'point':
            emit((0, 'POINT'), (8, layer)); point(points[0])
        elif kind == 'polyline':
            flags = 9 if item.get('closed') else 8
            emit((0, 'POLYLINE'), (8, layer), (66, 1), (70, flags)); point((0.0, 0.0, 0.0))
            for p in points:
                emit((0, 'VERTEX'), (8, layer), (70, 32)); point(p)
            emit((0, 'SEQEND'), (8, layer))
        else:
            # A triangular polyface record has three indices. The tested 3DMine
            # 3DFACE path triangulates its repeated fourth corner, producing an
            # extra zero-area face. Avoid that ambiguous quad representation.
            emit((0, 'POLYLINE'), (8, layer), (66, 1), (70, 64), (71, 3), (72, 1))
            point((0.0, 0.0, 0.0))
            for p in points:
                emit((0, 'VERTEX'), (8, layer), (70, 192)); point(p)
            emit((0, 'VERTEX'), (8, layer), (70, 128)); point((0.0, 0.0, 0.0))
            emit((71, 1), (72, 2), (73, 3), (74, 0), (0, 'SEQEND'), (8, layer))
    emit((0, 'ENDSEC'), (0, 'EOF'))
    return '\n'.join(parts) + '\n'


def export(spec, destination):
    data = to_dxf(spec)
    with Path(destination).open('x', encoding='ascii', newline='\n') as handle:
        handle.write(data)
    return Path(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    export(json.loads(args.input.read_text(encoding='utf-8-sig'), parse_float=Decimal), args.output)
    print(args.output.resolve())
