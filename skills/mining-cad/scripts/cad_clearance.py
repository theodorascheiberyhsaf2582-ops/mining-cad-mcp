"""Bounded screening of parallel strokes on the final paper drawing (mm).

Only solid, unfilled main paths are in scope. Do not bridge separate paths,
sampled-out vertices, ground gaps or the spaces in dashed strokes. Counts
describe pairs of straight runs, not locations, objects or a compliance test.
"""
import math
import re
from typing import NamedTuple


_LAYERS = {
    'RD-01': frozenset(('PAVEMENT_EDGE', 'ALIGNMENT')),
    'RD-02': frozenset(('DESIGN_LINE', 'EXISTING_GROUND', 'CENTER_LINE')),
    'RD-03': frozenset(('PROFILE_TRACE', 'PROFILE_GROUND')),
}
_MAX_OPS = 8192
_MAX_EDGES = 2048
_MAX_CHECKS = 4096
_OVERLAP = 1.0
_EPS = 1e-9


class _Run(NamedTuple):
    layer: str
    width: float
    x: float
    y: float
    ux: float
    uy: float
    length: float


def _number(v):
    return type(v) in (int, float) and -1e6 < v < 1e6


def _point(p):
    return isinstance(p, (tuple, list)) and len(p) == 2 and _number(p[0]) and _number(p[1])


def _windows(count, take):
    """Take contiguous windows across a dense path, never chords over omissions."""
    if take == count:
        yield 0, count
        return
    # A typical profile spans ~200 paper mm. Prefer longer runs as the
    # vertex count rises. The actual 1 mm overlap is always measured below.
    blocks = max(1, min(take//32, take*200//count))
    if blocks == 1:
        start = (count-take)//2
        yield start, start+take
        return
    for i in range(blocks):
        offset = (count - take) * i // (blocks-1)
        yield offset + take*i//blocks, offset + take*(i+1)//blocks


def _runs(points, start, stop, layer, width, state):
    # Merge only contiguous, collinear, forward edges in this sampled window.
    # This keeps a densely subdivided straight line measurable on small sheets.
    first = last = None
    for i in range(start, stop+1):
        p = points[i % len(points)]  # the last edge of a closed outline
        if not _point(p):
            state['status'] = 'partial'
            if first is not None:
                yield _run(first, last, layer, width)
            first = last = None
            continue
        if last is None:
            last = p
            continue
        dx, dy = p[0]-last[0], p[1]-last[1]
        length = math.hypot(dx, dy)
        if length <= _EPS:
            continue
        if first is not None:
            distance = (p[0]-first[0])*uy - (p[1]-first[1])*ux
            if abs(distance) > _EPS or dx*ux+dy*uy <= 0:
                yield _run(first, last, layer, width)
                first = None
        if first is None:
            first = last
            ux, uy = dx/length, dy/length
        last = p
    if first is not None:
        yield _run(first, last, layer, width)


def _run(a, b, layer, width):
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = math.hypot(dx, dy)
    return _Run(layer, width, a[0], a[1], dx/length, dy/length, length)


def _paths(ops, layers, state):
    paths = []
    count = len(ops)
    if count > _MAX_OPS:
        state['status'] = 'partial'
    for i in range(min(count, _MAX_OPS)):
        op = ops[i if count <= _MAX_OPS else i*(count-1)//(_MAX_OPS-1)]
        if not isinstance(op, dict):
            state['status'] = 'partial'
            continue
        layer = op.get('layer')
        if not isinstance(layer, str) or layer not in layers or op.get('type') != 'path':
            continue
        color = op.get('color')
        if not color or op.get('fill') or op.get('dash'):
            continue
        if not isinstance(color, str) or not re.fullmatch('#[0-9a-fA-F]{6}', color):
            state['status'] = 'partial'
            continue
        if color.lower() == '#ffffff':
            continue
        points, width = op.get('xy'), op.get('width')
        if not (isinstance(points, (list, tuple)) and len(points) >= 2 and
                _number(width) and 0 < width <= 4 and type(op.get('closed', False)) is bool):
            state['status'] = 'partial'
            continue
        paths.append((len(points)-1+bool(op.get('closed')), layer, width, points))
    if len(paths) > _MAX_EDGES:
        state['status'] = 'partial'
        paths = [paths[i*(len(paths)-1)//(_MAX_EDGES-1)] for i in range(_MAX_EDGES)]
    # Reserve a share for each path, even when one long survey precedes the design.
    budget = _MAX_EDGES
    for i, (count, layer, width, points) in enumerate(sorted(paths, key=lambda p: p[0])):
        take = min(count, budget//(len(paths)-i))
        budget -= take
        if take < count:
            state['status'] = 'partial'
        for start, stop in _windows(count, take):
            yield from _runs(points, start, stop, layer, width, state)


def _gap(a, b):
    # Numerical parallelism only. Require distinct axes throughout the run,
    # including the ends, so a shared node, intersection or retrace is excluded.
    sine = a.ux*b.uy - a.uy*b.ux
    if abs(sine) > _EPS:
        return None
    dx, dy = b.x-a.x, b.y-a.y
    lo = dx*a.ux + dy*a.uy
    hi = lo + b.length*(a.ux*b.ux + a.uy*b.uy)
    if hi < lo:
        lo, hi = hi, lo
    if min(a.length, hi)-max(0., lo) < _OVERLAP-_EPS:
        return None
    d0 = a.ux*dy - a.uy*dx
    d1 = d0 + b.length*sine
    if d0*d1 <= 0 or min(abs(d0), abs(d1)) <= _EPS or abs(d0-d1) > _EPS:
        return None
    return max(0., min(abs(d0), abs(d1)) - (a.width+b.width)/2)


def _candidates(runs, state):
    # Use each run's own tangent, oriented by its dominant component so
    # opposite traversals agree. A sheet X/Y sweep would drop offset diagonals.
    # Cap comparisons even when every projected interval overlaps the others.
    groups = ([], [])
    for i, run in enumerate(runs):
        if run.length < _OVERLAP-_EPS:
            continue
        vertical = abs(run.uy) > abs(run.ux)+_EPS
        start = run.x*run.ux + run.y*run.uy
        end = start + run.length
        if (run.uy if vertical else run.ux) < 0:
            start, end = -end, -start
        groups[vertical].append((start, end, i, run))
    remaining = _MAX_CHECKS
    for group in groups:
        group.sort()
        for i, (_, high, _, a) in enumerate(group):
            for j in range(i+1, len(group)):
                low, _, _, b = group[j]
                if high-low < _OVERLAP-1e-5:
                    break
                if not remaining:
                    state['status'] = 'partial'
                    return
                remaining -= 1
                gap = _gap(a, b)
                if gap is not None:
                    yield a.layer, b.layer, gap


def scan(ops, family, minimum):
    """Screen final paper ops; partial takes precedence even with no measured pair."""
    result = dict(status='insufficient', pairs=0, near=0, minimum_mm=None, examples=[])
    if not isinstance(family, str) or not isinstance(ops, (list, tuple)):
        return result
    if re.fullmatch(r'RD-02-[0-9]+', family):
        family = 'RD-02'
    if family not in _LAYERS or not _number(minimum) or minimum <= 0:
        return result
    examples = []
    runs = _paths(ops, _LAYERS[family], result)
    for a, b, gap in _candidates(runs, result):
        result['pairs'] += 1
        if result['minimum_mm'] is None or gap < result['minimum_mm']:
            result['minimum_mm'] = gap
        if gap < minimum-_EPS:
            result['near'] += 1
            examples.append((gap, a, b))
            examples.sort()
            del examples[3:]
    if result['pairs']:
        if result['status'] != 'partial':
            result['status'] = 'sampled'
        result['minimum_mm'] = round(result['minimum_mm'], 9)
        result['examples'] = [dict(a=a, b=b, gap_mm=round(gap, 9)) for gap, a, b in examples]
    return result
