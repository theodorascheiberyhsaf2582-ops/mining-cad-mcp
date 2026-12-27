"""Position-only editor copies for paired 3DMine H and Ventsim models.

A leader is a dimension line, never an airway. Its first vertex is tied to
the original centre line. Its second vertex must project onto that exact 3D
line. The normal Axis return path never allows extra polylines.
"""
from __future__ import annotations

import math

import mine_link as L
from mine_link import need
import native_geometry as G
import sync_model as M

PREFIX = "POS_"
FIXED = 0.000010   # m, the H coordinate editor displays five decimals
ON_AXIS = 0.000010
COLORS = {"door": (255, 190, 62), "stopping": (248, 92, 85),
          "regulator": (62, 175, 252), "curtain": (185, 140, 251)}


def available(spec):
    return any("control" in e for e in spec["airways"])


def label(edge, token):
    return G._check_layer(f"{PREFIX}{edge['control']['kind'][0].upper()}_V{edge['id']}_{token}")


def anchor(a, b):
    # Offset the fixed end sideways in plan. For a vertical shaft take east.
    dx, dy = b[0] - a[0], b[1] - a[1]
    horizontal = math.hypot(dx, dy)
    side = (-dy/horizontal, dx/horizontal, 0.) if horizontal > 1e-9 else (1., 0., 0.)
    offset = min(16., max(4., .09 * math.dist(a, b)))
    return tuple(round((x+y)*.5 + offset*z, 9) for x,y,z in zip(a,b,side))


def leaders(spec, token, lines, layers):
    points = M.xyz(spec)
    vc = L.mod("vent_bridge").VC
    for edge in spec["airways"]:
        if "control" not in edge:
            continue
        item = edge["control"]
        name = label(edge, token)
        need(name not in layers and len(layers)<1000, "设施定位图层重名或数量超限。")
        a,b = points[edge["from"]],points[edge["to"]]
        layers[name] = COLORS[item["kind"]]
        tip = tuple(round(n,9) for n in vc.point(a,b,item["position"]))
        lines.append(G.String(name, (anchor(a,b), tip)))


def changed(spec, token, marks, issued):
    points = M.xyz(spec)
    expected = {label(e,token):e for e in spec["airways"] if "control" in e}
    patch = {}
    vc = L.mod("vent_bridge").VC
    for line in marks:
        edge = expected.pop(line.layer, None)
        need(edge and len(line.vertices)==2, "定位线的批号、设施图层或点数不符。请保留每个 POS 图层原有的一条两点线。")
        uid = edge["id"]
        tag = f"V{uid:03d}"
        a,b = points[edge["from"]],points[edge["to"]]
        start,tip = line.vertices
        need(all(len(v)==3 and all(M.finite(x) for x in v) for v in (start,tip)), tag+" 定位坐标无效。")
        need(math.dist(start,anchor(a,b))<=FIXED, tag+" 定位线首点被移动，请只改 POS 线的末点。")
        diff = [y-x for x,y in zip(a,b)]
        size = math.hypot(*diff)
        need(size>2*ON_AXIS, tag+" 风路过短，无法定位。")
        along = math.fsum((p-x)*d for p,x,d in zip(tip,a,diff))/(size*size)
        need(math.dist(tip,vc.point(a,b,along))<=ON_AXIS, tag+" 定位末点偏离原风路，请核对东、北和高程。")
        item = edge["control"]
        original = issued.get(uid)
        need(original and original["kind"]==item["kind"] and original["state"]==item["state"],
             tag+" 设施与首次发出的定位副本不符。")
        unchanged = vc.point(a,b,item["position"])
        if math.dist(tip,unchanged)<=ON_AXIS:
            continue
        need(ON_AXIS < along*size < size-ON_AXIS, tag+" 定位末点必须严格在本风路两端之间。")
        ratio = original["position"] if math.dist(tip,vc.point(a,b,original["position"]))<=ON_AXIS else along
        updated = vc.at_position(item, original, ratio, tag)
        if item != updated:
            patch[f"edge:{uid}:control"] = updated
    need(not expected, "3DS 缺少 POS 定位线，请从该组原副本重试。")
    return patch


def check_target(copy, current, patch):
    """Do not reinterpret a dimension on a moved axis or resurrect a replaced device."""
    if not copy.sites or not patch:
        return
    old,new = M.ways(copy.spec), M.ways(current)
    a,b = M.xyz(copy.spec), M.xyz(current)
    for key,value in patch.items():
        need(key.endswith(":control") and isinstance(value,dict),
             "本组仅接收设施位置，编辑轴线、断面或风阻请另开普通组。")
        uid = int(key.split(":")[1])
        source,target = old[uid],new[uid]
        same_device = target.get("control") and all(
            target["control"][k] == value[k] for k in value if k != "position")
        need(same_device and all(source[k]==target[k] and M.same(a[source[k]], b[target[k]])
                                 for k in ("from","to")),
             f"V{uid:03d} 设施、取值或轴线已经变化。请恢复旧件并从最新定位组操作。")
