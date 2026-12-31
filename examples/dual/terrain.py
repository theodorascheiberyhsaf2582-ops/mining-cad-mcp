"""青峰露天矿虚构教学几何。只用于工作台读图练习，不可用于工程设计。

The dimensions, harmonics and construction details are invented for this
lesson. The caller provides native_geometry on the Python import path.
"""
import codecs
import math
from math import sin, cos, pi, exp

import native_geometry as ng

# Load the native text encoding at import time, not during generation.
codecs.lookup('gbk')

N = 96       # angular samples per revolution
STEP = 12    # radial subdivisions per bench
LEVELS = 7
END = STEP * LEVELS
TURN = 0.52
ROT = 0.48


def point(x, y, z):
    """Rotate the local XY grid, then round every vertex to a millimetre."""
    return (round(1000 + x * cos(ROT) - y * sin(ROT), 3), round(1000 + x * sin(ROT) + y * cos(ROT), 3), round(z, 3))


def limit(q):
    return max(0, min(1, q))


def angle(i):
    return TURN + i % N * 2 * pi / N


def xy(t, r):
    """Vary the radius with harmonics except at the industrial terrace."""
    a = limit((0.89 - cos(t)) * 3)
    wave = 0.063 * sin(3 * t + 0.42) + 0.042 * cos(5 * t + 0.71) + 0.027 * sin(7 * t + 0.35) + 0.011 * cos(11 * t)
    r *= 1 + a * wave
    return (1.12 * r * cos(t), 0.87 * r * sin(t))


def radius(j):
    return 342 - j * 2.55


def polar(i, j, z):
    return point(*xy(angle(i), radius(j)), z)


class Layer:

    def __init__(self, rows, name, color):
        self.tag = '教学_' + name
        ng._check_layer(self.tag)
        rows.append(self)
        self.indices = {}
        self.faces = []
        self.lines = []
        self.color = tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))

    def tri(self, a, b, c):
        self.faces.append(tuple(self.indices.setdefault(p, len(self.indices)) for p in (a, b, c)))

    def quad(self, a, b, c, d):
        self.tri(a, b, c)
        self.tri(a, c, d)

    def line(self, pts):
        self.lines.append(ng.String(self.tag, tuple(pts)))

    def band(self, lower, upper):
        for a, b, c, d in zip(lower, lower[1:], upper, upper[1:]):
            self.quad(a, b, d, c)

    def cap(self, row, centre):
        for a, b in zip(row, row[1:]):
            self.tri(centre, a, b)


def _pack(rows):
    colors = {r.tag: r.color for r in rows}
    lines = [s for r in rows for s in r.lines]
    meshes = [ng._mesh(r.tag, list(r.indices), r.faces) for r in rows if r.faces]
    return ng._render(ng.Model(lines, meshes, colors, []))['geometry.3dp']


def ramp(i):
    return 600 - 98 * limit(i / END)


def delta(i, j):
    """Unwrap the nearest pass of the spiral on the periodic ring."""
    return (j - i + N // 2) % N - N // 2


def elevation(i, j):
    """Blend seven stepped benches into the sloping road over the shoulder."""
    d = delta(i, j)
    k, f = divmod(max(0, min(END, j)), STEP)
    bench = 600 - 14 * (k + limit((f - 3) / 5))
    w = limit((abs(d) - 4) / 5)
    return bench * w + ramp(j - d) * (1 - w)


def pit_layers(pit, road):
    """The shared grid diagonals follow the spiral. Deck and axis overlays are raised for visibility."""
    palette = ['DFA576', 'D59569', 'CC8460', 'BC795A', 'A86C56', '946154', '83584B']
    slopes = [Layer(pit, f'第{k + 1}级坡面  {600 - 14 * k}～{586 - 14 * k} m', c) for k, c in enumerate(palette)]
    rim = Layer(pit, '采场境界  600 m', 'FFEDBB')
    shoulder = Layer(pit, '采场上缘', 'DDBD89')
    benches = Layer(pit, '台阶平台', 'F2C99A')
    base = Layer(pit, '螺旋坡道路基', 'EDB262')
    bottom = Layer(pit, '坑底  502 m', 'B98D73')
    traces = Layer(pit, '平台边线', 'FBE4BC')
    surface = Layer(road, '环坑路面', '455771')
    edges = Layer(road, '两侧路缘', 'FBDC8B')
    axis = Layer(road, '连续中线  600～502 m', 'FFD057')
    neck = Layer(road, '场区连接道', '455771')
    marks = Layer(road, '连接道中线', 'FFD057')

    def p(i, j):
        return polar(i, j, elevation(i, j))

    def original(j):
        if j < 0:
            return shoulder
        if j >= END:
            return bottom
        return slopes[j // STEP] if 3 <= j % STEP < 8 else benches
    # A mesh cell is split into two faces. The road follows their common diagonal.
    for i in range(N):
        for j in range(-8, END + 8):
            a, b, c, d = (p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1))
            for tri, value in [((a, b, c), delta(i, j) - 0.5), ((a, c, d), delta(i, j) + 0.5)]:
                is_road = abs(value) < 4 and -4 <= j - delta(i, j) < END + 4
                (base if is_road else original(j)).tri(*tri)
                if is_road:
                    style = edges if abs(value) > 3 else surface
                    style.tri(*[(x, y, round(z + 0.12, 3)) for x, y, z in tri])
    pts = lambda j: [p(i, j) for i in range(N + 1)]
    bottom.cap(pts(END + 8), point(0, 0, 502))
    rim.line(pts(-4))
    for j in range(3, END, STEP):
        traces.line(pts(j))
    axis.line([polar(i, i, ramp(i) + 0.17) for i in range(-4, END + 5)])
    start = [xy(angle(-4), radius(-4 + d)) for d in (-4, 0, 4)]
    lanes = [[], [], []]
    for k in range(17):
        t = k / 16
        for n, ((x, y), w) in enumerate(zip(start, (10, 0, -10))):
            a = 437 + w
            xx = x * (1 - t) ** 3 + 3 * (x + 9) * (1 - t) ** 2 * t + 3 * a * (1 - t) * t * t + a * t ** 3
            yy = y * (1 - t) ** 3 + 3 * (y - 34) * (1 - t) ** 2 * t + 3 * 19 * (1 - t) * t * t - 9 * t ** 3
            lanes[n].append((xx, yy))
    for n, w in enumerate((10, 0, -10)):
        lanes[n].append((437 + w, -86))
    for i in [0, 1]:
        neck.band(*[[point(x, y, 600.12) for x, y in lanes[n]] for n in (i, i + 1)])
    marks.line([point(x, y, 600.17) for x, y in lanes[1]])
    yard = Layer(road, '坑底回车场', '667789')
    row = [xy(angle(END + 4), radius(END + 4 + d)) for d in range(-4, 5)]
    for k in range(13):
        a = k * pi / 24
        pts = [point(x - 34 * (1 - cos(a)) + (n - 4) * 2.856 * (1 - cos(a)), y + 30 * sin(a) - (n - 4) * 2.22 * sin(a), 502.12) for n, (x, y) in enumerate(row)]
        if k:
            yard.band(prev, pts)
        prev = pts
    yard.band(prev, [point(74, y, 502.12) for y in [30 - (n - 4) * 2.22 for n in range(9)]])
    centre = point(74, 30, 502.12)
    disk = [point(74 + 16 * cos(pi * k / 12), 30 + 16 * sin(pi * k / 12), 502.12) for k in range(25)]
    yard.cap(disk, centre)


def terrain_layers(geo):
    """Build the outer hills, sliced contours, layered side walls and a fictional ore lens."""
    foot = Layer(geo, '缓坡草地', '86A976')
    middle = Layer(geo, '山麓林地', '59927B')
    ridge = Layer(geo, '山脊', '39736B')
    contours = Layer(geo, '地形等高线', 'B6DAC1')
    rock = [Layer(geo, name, c) for name, c in [('表土层', '987660'), ('上部岩层', '6B6968'), ('层间薄带', 'C48C61'), ('下部岩层', '4A5060')]]
    ore = Layer(geo, '倾斜矿体', '43BDAD')

    def site(i, k):
        t = angle(i)
        q = k / 8
        valley = limit((0.875 - cos(t)) * 6)
        outer = 67 + 24 * sin(2 * t + 2) + 13 * cos(6 * t - 1) + 6 * sin(11 * t)
        extent = 139 * (1 - valley) + valley * outer
        x, y = xy(t, radius(-8) + q * extent)
        hill = 8 + 39 * exp((cos(t - 1.85) - 1) * 4.6) + 19 * exp((cos(t - 3.4) - 1) * 14)
        z = 600 + valley * q * (hill * (1 + 0.33 * sin(8 * t + 0.8 * q) + 0.14 * cos(16 * t - q)) + 3 * cos(9 * q + 5 * t))
        return point(x, y, z)

    def border(a, b, z):
        if a[2] > b[2]:
            a, b = (b, a)
        f = (z - a[2]) / (b[2] - a[2])
        return tuple((round(x + f * (y - x), 3) for x, y in zip(a, b)))

    def divide(vertices, z):
        low, high = ([], [])
        for a, b in zip(vertices, vertices[1:] + vertices[:1]):
            if a[2] <= z:
                low.append(a)
            if a[2] >= z:
                high.append(a)
            if min(a[2], b[2]) < z < max(a[2], b[2]):
                split = border(a, b, z)
                low.append(split)
                high.append(split)
        return (low, high)

    def triangle(a, b, c):
        bottom, rest = divide([a, b, c], 605)
        mid, top = divide(rest, 620)
        for part, surf in [(bottom, foot), (mid, middle), (top, ridge)]:
            for i in range(1, len(part) - 1):
                surf.tri(part[0], part[i], part[i + 1])
    for i in range(N):
        for k in range(8):
            a, b, c, d = (site(i, k), site(i, k + 1), site(i + 1, k + 1), site(i + 1, k))
            triangle(a, b, c)
            triangle(a, c, d)
    # Join triangle intersections with horizontal planes into contour lines.
    for z in range(605, 666, 10):
        segments = {}
        for surf in [foot, middle, ridge]:
            vertices = list(surf.indices)
            for f in surf.faces:
                cut = []
                for j in range(3):
                    a, b = (vertices[f[j]], vertices[f[(j + 1) % 3]])
                    if min(a[2], b[2]) <= z < max(a[2], b[2]):
                        t = (z - a[2]) / (b[2] - a[2])
                        cut.append(tuple((round(x + t * (y - x), 3) for x, y in zip(a, b))))
                if len(set(cut)) == 2:
                    a, b = cut
                    segments.setdefault(a, set()).add(b)
                    segments.setdefault(b, set()).add(a)
        while segments:
            p = next((a for a, b in segments.items() if len(b) == 1), next(iter(segments)))
            run = [p]
            while p in segments:
                q = min(segments[p])
                for a, b in [(p, q), (q, p)]:
                    segments[a].remove(b)
                    if not segments[a]:
                        del segments[a]
                run.append(q)
                p = q
            contours.line(run)
    edge = []
    for i in range(N):
        a, b = (site(i, 8), site(i + 1, 8))
        edge.append(a)
        for z in [605, 620] if a[2] < b[2] else [620, 605]:
            if min(a[2], b[2]) < z < max(a[2], b[2]):
                edge.append(border(a, b, z))
    edge.append(edge[0])

    def section(k):
        if k == 0:
            return edge
        result = []
        for i, (x, y, h) in enumerate(edge):
            t = math.atan2(y - 1000, x - 1000) - ROT
            top = 537 + 13 * sin(2 * t) + 6 * cos(3 * t + 0.5)
            z = [h, h - 13, top + 10, top, 470][k]
            result.append((x, y, round(z, 3)))
        return result
    for k, layer in enumerate(rock):
        layer.band(section(k + 1), section(k))
    rock[-1].cap(section(4)[::-1], point(0, 0, 470))
    last = None
    for j in range(1, 14):
        t = pi * j / 14
        ring = []
        for i in range(33):
            a = 2 * pi * i / 32
            x = 61 * sin(t) * cos(a) + 4 * sin(3 * a) * sin(t)
            y = 19 * sin(t) * sin(a) + 0.16 * x + 6 * sin(2 * a + 0.5) * sin(t) + 18 * cos(t) - 9
            ring.append(point(x - 8, y, 490 + 17 * cos(t)))
        if last:
            ore.band(ring, last)
        else:
            ore.cap(ring, point(-8, 9, 507))
        last = ring
    ore.cap(last[::-1], point(-8, -27, 473))
    halo = Layer(geo, '矿化带', 'D5A044')
    outline = []
    for i in range(33):
        a = 2 * pi * i / 32
        x = 63 * cos(a) + 5 * sin(3 * a)
        y = 20 * sin(a) + 0.16 * x + 6 * sin(2 * a + 0.5) + 4
        outline.append(point(x - 8, y, 502.06))
    halo.cap(outline, point(-8, 4, 502.06))


def facility_layers(ind):
    """Construct buildings, ore bins, a conveyor and three stockpiles from elementary surfaces."""
    pad = Layer(ind, '东侧台坪', 'A4AFAC')
    walls = Layer(ind, '厂房与转运站', 'D9DBD1')
    roof = Layer(ind, '厂房屋面', '538BAB')
    tanks = Layer(ind, '双仓', 'F0AB4E')
    lines = Layer(ind, '连廊', '405565')

    def rect(x0, x1, y0, y1, z):
        return [point(x, y, z) for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
    pad.quad(*rect(421, 517, -112, 33, 600.06)[:4])

    def building(x, y, w, h, z):
        lower = rect(x, x + w, y, y + h, 600.06)
        upper = rect(x, x + w, y, y + h, z)
        walls.band(lower, upper)
        mid0 = point(x + w * 0.5, y, z + 3)
        mid1 = point(x + w * 0.5, y + h, z + 3)
        roof.quad(upper[0], mid0, mid1, upper[3])
        roof.quad(mid0, upper[1], upper[2], mid1)
        walls.tri(upper[0], upper[1], mid0)
        walls.tri(upper[2], upper[3], mid1)
    building(458, -94, 41, 53, 616)
    building(487, -22, 17, 37, 623)
    for x in [458, 476]:

        def circle(r, z):
            return [point(x + r * cos(pi * k / 10), 10 + r * sin(pi * k / 10), z) for k in range(21)]
        tanks.band(circle(7.5, 600.06), circle(7.5, 629))
        walls.band(circle(7.5, 629), circle(7.5, 632))
        roof.cap(circle(7.5, 632), point(x, 10, 636))

    def cross(y, z):
        return [point(x, y, h) for x, h in [(466, z), (472, z), (472, z + 4), (466, z + 4), (466, z)]]
    lines.band(cross(-47, 615), cross(10, 627))
    lines.quad(*rect(457, 478, 7, 13, 631)[:4])
    pile = Layer(ind, '露天料堆', 'C58C63')
    for x, y, r in [(432, 79, 20), (470, 84, 14), (454, 130, 19)]:
        row = [point(x + r * cos(pi * i / 11), y + r * 0.89 * sin(pi * i / 11), 600) for i in range(23)]
        top = [point(x + 0.29 * r * cos(pi * i / 11), y + 0.21 * r * sin(pi * i / 11), 600 + r * 0.67) for i in range(23)]
        pile.band(row, top)
        pile.cap(top, point(x, y, 600 + r * 0.71))


def generate() -> dict[str, bytes]:
    """Build the four fictional teaching models in memory using the native geometry writer."""
    geo, pit, road, ind = ([], [], [], [])
    pit_layers(pit, road)
    terrain_layers(geo)
    facility_layers(ind)
    modules = {'地质': geo, '采场': pit, '道路': road, '工业场地': ind}
    return {f'{name}/青峰教学_{name}.3dp': _pack(rows) for name, rows in modules.items()}
