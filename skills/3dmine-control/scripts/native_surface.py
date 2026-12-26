"""Build an H surface view of a pinned, axis-aligned original block selection."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import native_blocks as blk
import native_geometry as geo
import native_subset as sub

# Accessible high-contrast colors on H's black viewport. Colors are categorical,
# assigned by the MAT code, not a grade ramp, reserve class, or inferred lithology.
COLORS = ((233,168,71),(70,166,190),(185,118,173),(158,194,98),(222,112,85),
          (102,140,216),(213,210,177),(94,190,152))
MAX_LAYERS = 128


def _build(selected):
    counts = sub.boundary_counts(selected)
    geo._require(counts["exposed_quads"]*2 < geo._MAX_ITEMS, "外表面超过单场景上限，请收窄原块筛选。")
    groups = {}
    cell = selected.cell
    # Every edge length is a multiple of .001 m. Half lengths are exact here.
    half = tuple(x//2 for x in cell)
    n_items = 0
    material_count = Counter(row[1] for row in selected.points.values())
    geo._require(len(material_count) <= MAX_LAYERS, "请每次选择不超过 128 个 MAT 编号。")
    for point in sorted(selected.points):
        mat = selected.points[point][1]
        for axis in range(3):
            u, v = (axis+1)%3, (axis+2)%3
            for sign in (-1,1):
                other = list(point)
                other[axis] += sign * cell[axis]
                if tuple(other) in selected.points:
                    continue
                if mat not in groups:
                    groups[mat] = ({}, [])
                vertices, faces = groups[mat]
                quad = []
                for s,t in ((-1,-1),(1,-1),(1,1),(-1,1)):
                    pos = list(point)
                    pos[axis] += sign * half[axis]
                    pos[u] += s * half[u]
                    pos[v] += t * half[v]
                    key = tuple(pos)
                    if key not in vertices:
                        vertices[key] = len(vertices)
                        n_items += 1
                    quad.append(vertices[key])
                if sign < 0:
                    quad.reverse()
                a,b,c,d = quad
                faces.extend(((a,b,c),(a,c,d)))
                n_items += 2
                geo._require(n_items <= geo._MAX_ITEMS, "表面顶点和三角面超过单图上限，请缩小范围。")
    model = geo.Model([], [], {}, [])
    legend = []
    for mat, n in sorted(material_count.items()):
        name = "MAT_" + str(mat)
        color = COLORS[(mat-1) % len(COLORS)]
        points, faces = groups.get(mat, ({}, []))
        legend.append(dict(material=mat, layer=name if points else None, count=n, rgb=list(color), quads=len(faces)//2))
        if not points:
            # Enclosed cells of this code have no exposed surface.
            continue
        xyz = [geo._xyz(tuple(n / blk._SCALE for n in p)) for p in points]
        model.meshes.append(geo._mesh(name, xyz, faces))
        model.layers[name] = color
    geo._require(sum(len(m.faces) for m in model.meshes) == counts["exposed_quads"]*2, "外表面邻接复核失败。")
    return model, dict(**counts, material_legend=legend)


def surface(centroids: Path, **selection):
    """Coincident faces are suppressed, even across different MAT codes."""
    with sub._source(centroids) as grid:
        selected, params = sub._subset(grid, **selection) if selection else (grid,{})
        model, info = _build(selected)
        info.update(source_count=len(grid.points), count=len(selected.points), filters=params,
                    surface_note="按 MAT 编号着色，同余编号可同色。只绘制没有邻块的矩形面，每面分为两片。"
                    "完全被包围的物料保留格数，无显示面。不同编号共面也剔除，不以分层网格单独算量。")
        return grid.source_sha256, model, info
