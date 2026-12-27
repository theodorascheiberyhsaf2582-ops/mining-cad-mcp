"""Typed geometry adapters for private, versioned 3DMine and Ventsim copies.

No GUI, process, simulation, macro or input paths from the caller. Incoming files
supply numbers only. Outputs come from a reconstructed network and the verified
local DESIGN template. Vendor results and extra tables never propagate.
"""
from __future__ import annotations

import hashlib
import math
import os
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import mine_link as L
from mine_link import need
import native_geometry as G
import sync_model as M
import sync_sites as P
import sync_store as S

MINE, VENT = "3dmine", "ventsim"
APPS = (MINE, VENT)
MAX_BYTES = {MINE: 2 * 1024**2, VENT: 8 * 1024**2}
# H grid shows five decimals. DESIGN native saves may round coordinates to mm.
NOISE = {MINE: .0000051, VENT: .00055}


def _write(path, raw):
    with S.local(path).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    need(S.file(path).read_bytes() == raw, "生成副本期间数据发生变化。")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _axis_label(i, token):
    return f"AX_V{i}_{token}"


def names(token, sites=False):
    return {MINE:("Sites_" if sites else "Axis_")+token+".3ds",
            VENT:("Icons_" if sites else "Network_")+token+".vsm", "view":f"View_{token}.3dp"}


def axes(spec, token, external=(), focus=(), *, sites=False):
    """One labelled two-point line per airway. The H string format stores N,E,H."""
    points = M.xyz(spec)
    lines, layers = [], {}
    for edge in spec["airways"]:
        i = edge["id"]
        label = _axis_label(i, token)
        layers[label] = ((255, 211, 75) if i in focus else
                         (183, 140, 241) if i in external else (56, 196, 202))
        ends = tuple(tuple(points[edge[k]]) for k in ("from", "to"))
        lines.append(G.String(label, ends))
    if sites:
        P.leaders(spec, token, lines, layers)
    data = G._write_strings(G.Model(lines, [], layers, [])).replace(
        G.cab.STRINGS.encode("ascii") + b", ", names(token, sites)[MINE].encode("ascii")+b", ", 1)
    need(G._read_strings(data) == lines, "3DS 轴线往返核对失败。")
    return data


def _mine_records(raw, token, original, marks=None):
    by_label = {_axis_label(e["id"], token): e for e in original["airways"]}
    points = M.xyz(original)
    group = defaultdict(list)
    for obj in G._read_strings(raw):
        if marks is not None and obj.layer.startswith(P.PREFIX):
            marks.append(obj)
            continue
        edge = by_label.pop(obj.layer, None)
        need(edge and len(obj.vertices) == 2, "轴线副本批号、图层或点数不符，不能增删线。")
        a, b = obj.vertices
        u, v = edge["from"], edge["to"]
        # Refuse ambiguous ends and backwards digitisation. Never silently rotate
        # a coincident level or switch endpoints using a nearest-node search.
        direct = math.dist(points[u], a) + math.dist(points[v], b)
        reverse = math.dist(points[u], b) + math.dist(points[v], a)
        need(direct + 1e-7 < reverse, f"V{edge['id']:03d} 轴线方向反转或无法区分端点。")
        group[u].append(a)
        group[v].append(b)
    need(not by_label, "3DS 缺少轴线，已保留原文件。")
    return group


def _coordinates(app, group, original, *, initial=False):
    points = M.xyz(original)
    need(group.keys() == points.keys(), "共点组不全。")
    patch = {}
    noise = 1e-9 if initial else NOISE[app]
    for node, records in group.items():
        point = records[0]
        need(all(len(x) == 3 and all(M.finite(v) for v in x)
                 and math.dist(point, x) <= 1e-7 for x in records),
             f"共点 {node} 未在所有相连风路同时更新，未接收。")
        old = points[node]
        new = [o if abs(v-o) <= noise else v for o, v in zip(old, point)]
        if not M.same(old, new):
            patch["node:" + node] = new
    return patch


def _vent_records(vent, info, rows, original, initial, issued_controls=None, *, sites=False):
    """Recover design direction after native saves. Ignore cached flow values."""
    net = M.ways(original)
    keys = ("Entry Node", "Exit Node")
    group, patch, aligned = defaultdict(list), {}, []
    need(not info["static_configured"] and info["title"] == original["name"],
         "VSM 标题不符或带静态脚本，请使用本轮副本。")
    need(len(rows) == len(net), "VSM 风路数量变化。")
    for r in rows:
        uid = int(r["Unique No"])
        e = net.get(uid)
        need(e and e["name"] == r["Branch Name"], "风路名称或唯一编号已变化。")
        vent.check_selection(e, r)
        pair = e["from"], e["to"]
        ends = tuple(r[k] for k in keys)
        need(float(r["shock factor"])==0,
             f"V{uid:03d} 出现未建模的局部损失。请核对 Ventsim 预设编辑后是否改为自动局损，保留文件并复核。")
        need(all(float(r[k]) == 0 for k in ("Branch Flags2", "Fan Type", "Fan Numbers",
             "Calc NVP Pressure", "Pressure Fix")),
             f"V{uid:03d} 带有不能传递的通风条件。")
        need("fixed_flow_m3s" in e or all(float(r[k]) == 0 for k in ("Fan Power", "Pressure Fan")),
             "无源风路上出现风机。")
        if ends != pair:
            need(not initial and ends == pair[::-1] and "fixed_flow_m3s" not in e
                 and float(r["Quantity"]) > 1e-9 and int(r["Branch Flags"]) == 257,
                 f"V{uid:03d} 节点身份或方向有歧义。")
            r = dict(r)
            for first, last in (keys, ("X1","X2"), ("Y1","Y2"), ("Z1","Z2")):
                r[first], r[last] = r[last], r[first]
            vent.VC.reverse_position(e,r)
        for j, node in enumerate(pair, 1):
            group[node].append([float(r[a+str(j)]) for a in "XYZ"])
        for kind, field in (("width","Width"), ("height","Height"), ("k","kFactor")):
            value = float(r[field])
            need(M.finite(value) and value > 0, "VSM 断面或摩擦系数无效。")
            eps = 1e-8 if kind == "k" else 5e-6
            if not math.isclose(value, e[kind], rel_tol=1e-8, abs_tol=eps):
                patch[f"edge:{uid}:{kind}"] = value
        issued = (issued_controls or {}).get(uid)
        if sites and "control" in e:
            need(issued, f"V{uid:03d} 缺少设施定位依据。")
            item = vent.VC.at_position(e["control"], issued, float(r.get("iconpos","nan")), f"V{uid:03d}")
        else:
            item = vent.VC.saved_control(e, info, r, issued=issued)
        if item != e.get("control"):
            patch[f"edge:{uid}:control"] = item
            e = dict(e, control=item)
        vent.VC.check_saved_loss(e, info, r, issued_at=issued if sites else None)
        aligned.append(r)
    patch.update(_coordinates(VENT, group, original, initial=initial))
    need(not sites or all(k.endswith(':control') for k in patch),
         '设施定位组只接收原风路上的位置。请使用普通组编辑几何和断面。')
    return patch, aligned


@dataclass
class Copy:
    """An independent per-editor ancestor, even when editing an older edition."""
    app: str
    path: Path
    token: str
    sha: str
    spec: dict
    identity: object = None
    tables: str = ""
    issued_controls: dict | None = None
    sites: bool = False

    def digest(self):
        return L.sha(S.file(self.path, MAX_BYTES[self.app]))

    def read(self, room, digest, *, initial=False):
        path = S.file(self.path, MAX_BYTES[self.app])
        if self.app == MINE:
            raw = path.read_bytes()
            need(_hash(raw) == digest, "正在保存 3DS。")
            marks = [] if self.sites else None
            delta = _coordinates(MINE, _mine_records(raw, self.token, self.spec, marks),
                                 self.spec, initial=initial)
            if self.sites:
                need(not delta, "设施定位组的 AX 轴线只供对照，请只移动 POS 定位线末点。")
                delta = P.changed(self.spec, self.token, marks, self.issued_controls or {})
            candidate = room.patch(self.spec, delta)
        else:
            vent = L.mod("vent_bridge")
            info, rows = vent.read(path, complete=True)
            need(info["sha256"] == digest, "正在保存 VSM。")
            need(self.tables == info["table_sha256"] and self.identity == vent._model_identity(rows),
                 "VSM 风路 GUID 或表结束标记与本批副本不符。")
            delta, aligned = _vent_records(vent, info, rows, self.spec, initial, self.issued_controls,
                                           sites=self.sites)
            candidate = room.patch(self.spec, delta)
            vent._geometry_rows(candidate, info, aligned, exact=initial,
                                site_origins=self.issued_controls if self.sites else None)
        need(self.digest() == digest, "读取期间副本已变化。")
        need(not initial or not delta, "新副本与联动草稿不一致。")
        return candidate


def _markers(room, data, spec, strings, layers, external):
    """Sectional symbols in the view only. Never add axes or excavated volume."""
    colors={"door":(251,177,63), "stopping":(243,94,92),
            "regulator":(53,181,252), "curtain":(165,136,241)}
    edges=M.ways(spec)
    vc=L.mod("vent_bridge").VC
    for seg in data["segments"]:
        i=int(seg["route"][1:])
        edge=edges[i]
        c=edge.get("control")
        if not c:
            continue
        need(i not in external and "fixed_flow_m3s" not in edge,"边界不能生成设施图层。")
        label=G._check_layer(f"CTRL_{c['kind'].upper()}_V{i}_{c['state'].upper()}")
        need(label not in layers and len(layers)<1000,"设施图层重名或超出图层上限。")
        layers[label]=colors[c["kind"]]
        center=vc.point(seg["start"],seg["end"],c["position"])
        u,v=seg["u_axis"],seg["v_axis"]
        floor=room.base["placement"]["axis_position"]=="floor_centre"
        def line(*pairs):
            line=[]
            for x,y in pairs:
                a=x*edge["width"]/2
                b=(y+int(floor))*edge["height"]/2
                # Keep the round-trippable string coordinates within 32 columns.
                line.append(tuple(round(p+a*j+b*k,9) for p,j,k in zip(center,u,v)))
            strings.append(G.String(label,tuple(line)))
        line((-1,-1),(-1,1),(1,1),(1,-1),(-1,-1))
        if c["kind"]=="stopping":
            line((-1,-1),(1,1))
            if vc.blocked(edge):line((1,-1),(-1,1))
        elif c["kind"]=="door":
            line((-1,-1),(0,1) if c["state"]=="closed" else (-.85,1))
        elif c["kind"]=="regulator":
            a=.32 if c["state"]=="throttled" else .86
            line((-a,-a),(-a,a),(a,a),(a,-a),(-a,-a))
        else:
            y=.7 if c["state"]=="raised" else -.78
            line(*[(x*.25,y+(.12 if x%2 else 0)) for x in range(-4,5)])


def _model(room, spec, out, external):
    """Produce the physical 3DP view. Calculation boundaries remain axes only."""
    data, _, raw = M._geometry(room.seed, room.base, spec)
    model = G._parse(raw)
    hidden = {f"SOL_V{i}" for i in external} | {f"CUT_V{i}" for i in external}
    strings = [s for s in model.strings if s.layer not in hidden]
    meshes = [m for m in model.meshes if m.layer not in hidden]
    expected = set(M.ways(spec)) - set(external)
    need(len(meshes) == len(expected) and {m.layer for m in meshes} == {f"SOL_V{i}" for i in expected},
         "实体图层与物理井巷不一致。")
    _markers(room,data,spec,strings,model.layers,external)
    visible = G.Model(strings, meshes, model.layers, [])
    payload = G._render(visible)[G.cab.PROJECT]
    _write(out, payload)
    parts = G.cab.unpack(S.file(out).read_bytes())
    lines = G._read_strings(parts[G.cab.STRINGS])
    bodies = G._read_meshes(parts[G.cab.MESHES]) if meshes else []
    need(lines == strings and bodies == meshes, "3DP 解包复读失败。")
    axes = defaultdict(list)
    for obj in lines:
        axes[obj.layer].append(obj.vertices)
    solids = {m.layer: set(m.vertices) for m in bodies}
    routes = {row["route"]: row for row in data["routes"]}
    edges = M.ways(spec)
    pts = M.xyz(spec)
    for seg in data["segments"]:
        route = routes[seg["route"]]
        i = int(seg["route"][1:])
        ends = axes[route["axis_layer"]]
        need(len(ends) == 1 and len(ends[0]) == 2 and
             all(M.same(ends[0][j], pts[edges[i][k]]) for j, k in enumerate(("from", "to"))),
             f"V{i:03d} 的 3DP 轴线与节点不一致。")
        if i in expected:
            w, h = edges[i]["width"]*500, edges[i]["height"]*500
            y = -h if room.base["placement"]["axis_position"] != "floor_centre" else 0
            section = [[-w, y], [w, y], [w, y+2*h], [-w, y+2*h]]
            M.shared._mine_segment(axes, solids, route, seg, dict(seg, section_xy_mm=section))
    return len(bodies), _hash(payload)


def build(room, spec, folder, *, focus=(), sites=False):
    """Only in a new, caller-owned staging folder. Never overwrite an input."""
    vent = L.mod("vent_bridge")
    token = uuid.uuid4().hex[:12].upper()
    folder = S.local(folder)
    external = room.external
    paths = names(token, sites)
    h, v, body = (S.local(folder/paths[k]) for k in (MINE, VENT, "view"))
    _write(h, axes(spec, token, external, focus, sites=sites))
    vent._script("build-model").build(spec, vent.template(), v)
    info, rows = vent.read(S.file(v, MAX_BYTES[VENT]), complete=True)
    copies = [Copy(MINE, h, token, L.sha(h), spec),
              Copy(VENT, v, token, info["sha256"], spec, vent._model_identity(rows), info["table_sha256"],
                   {e["id"]: dict(e["control"]) for e in spec["airways"] if "control" in e})]
    for item in copies:
        if sites:
            item.sites = True
            item.issued_controls = copies[1].issued_controls
        item.read(room, item.sha, initial=True)
    count, sha = _model(room, spec, body, external)
    points = M.xyz(spec)
    controls = [dict(vent.VC.summary(e,points[e["from"]],points[e["to"]]),
                     native_name=vent.VC.native_name(e)) for e in spec["airways"] if "control" in e]
    if sites:
        indexed = M.ways(spec)
        for item in controls:
            item["layer"] = P.label(indexed[item["airway_id"]], token)
    return copies, dict(token=token, airways=len(rows), solids=count, boundaries=sorted(external), focus=sorted(focus),
                        **({"sites":True} if sites else {}),
                        control_count=len(controls),controls=controls,
                        digests={**{c.app:c.sha for c in copies}, "view":sha},
                        files={**{c.app:c.path.name for c in copies}, "view":body.name})
