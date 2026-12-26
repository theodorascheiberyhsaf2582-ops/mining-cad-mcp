"""Oriented, station-based mine alignment queries and read-only graph edits.

The only payload that can be committed is the ordinary, version-bound list of
M.manual edits checked by C.preview. Station distance is horizontal, not 3-D.
"""
from __future__ import annotations

import math
from collections import defaultdict

from mine_link import need
import sync_model as M
import sync_quantities as Q
import sync_scenarios as C

MAX_NODES = 64
MIN_RUN = 1e-5
MODES = ("shift", "grade", "interpolate", "section")


def _nodes(nodes, coordinates):
    need(type(nodes) is list and 1 <= len(nodes) <= MAX_NODES, "请按行进顺序指定 1 至 64 个节点。")
    need(all(type(k) is str and 0 < len(k) <= 128 and k in coordinates for k in nodes),
         "路线含未知节点。请使用工程中的原始节点名，数字编号也用字符串。")
    need(len(set(nodes)) == len(nodes), "同一条路线不能重复节点，请拆开闭合环路。")


def _json_number(value):
    # A JavaScript hop cannot distinguish e.g. 4.0 from 4 or -0 from 0.
    # Canonicalize the proposed values before pinning, never change an existing version.
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _stats(a, b):
    de, dn, dz = (y-x for x, y in zip(a, b))
    run = math.hypot(de, dn)
    return dict(run_m=run, length_m=math.hypot(run, dz), rise_m=dz,
                grade_pct=None if run < MIN_RUN else 100*dz/run,
                azimuth_deg=None if run < MIN_RUN else math.degrees(math.atan2(de, dn)) % 360)


class Alignment:
    def __init__(self, base, doc, nodes, prior=None):
        self.rows = {s["airway_id"]: s for s in doc["segments"]}
        self.scope, self.external = Q._scope(base, doc, self.rows)
        self.doc = doc
        self.network = base["kind"] == "network"
        self.original = M.xyz(doc["spec"])
        self.points = dict(self.original)
        self.dim = {}
        self.nodes = nodes
        _nodes(nodes, self.original)
        self.links = defaultdict(list)
        pairs = defaultdict(list)
        self.picks = []
        for i, r in sorted(self.rows.items()):
            u, v = r["start_node"], r["end_node"]
            self.links[u].append((i, "start_m", v))
            self.links[v].append((i, "end_m", u))
            pairs[frozenset((u, v))].append(i)
        for u, v in zip(nodes, nodes[1:]):
            ids = pairs[frozenset((u, v))]
            need(len(ids) == 1, f"{u} 与 {v} 之间没有唯一的直接连接，请逐段选取相邻节点。")
            self.picks.append(ids[0])
        need(all(self.links[k] for k in nodes), "请选取接入井巷的节点。")
        if prior is not None:
            need(type(prior) is list and len(prior) <= 250, "图上改线的输入已超过 250 项。")
            if prior:
                M.manual(doc, prior)
            for item in prior:
                i, key, x = item["airway_id"], item["field"], item["value"]
                r = self.rows[i]
                need(i not in self.external, "外部风路不能作为改线依据。")
                if key in ("start_m", "end_m"):
                    self.points[r[key[:-1]+"node"]] = x
                else:
                    need(key in ("width_m", "height_m"), "请在图上只调整节点和断面。")
                    self.dim[i, key] = x

    def profile(self):
        records, legs, station, chain = [], [], 0., 0.
        for j, n in enumerate(self.nodes):
            if j:
                prev, i = self.nodes[j-1], self.picks[j-1]
                r = self.rows[i]
                geom = _stats(self.points[prev], self.points[n])
                station += geom["run_m"]
                chain += geom["length_m"]
                legs.append(dict(airway_id=i, start=prev, end=n, forward=r["start_node"] == prev,
                                 external=i in self.external, **geom,
                                 width_m=self.dim.get((i, "width_m"), r["width_m"]),
                                 height_m=self.dim.get((i, "height_m"), r["height_m"]),
                                 equivalent=bool(r.get("equivalent"))))
            records.append(dict(node=n, enz_m=self.points[n], station_m=station, chain_m=chain,
                                neighbors=[dict(airway_id=i, node=v, external=i in self.external)
                                           for i, _, v in self.links[n]]))
        ends = self.points[self.nodes[-1]][2] - self.points[self.nodes[0]][2]
        steep = [leg["airway_id"] for leg in legs if leg["grade_pct"] is None]
        return dict(nodes=records, legs=legs, horizontal_m=station, length_m=chain, rise_m=ends,
                    overall_grade_pct=None if steep or station < MIN_RUN else 100*ends/station,
                    vertical=steep, scope=self.scope,
                    external=[i for i in self.picks if i in self.external],
                    editable=self.network and not self.external.intersection(self.picks) and
                    all(any(i not in self.external for i, _, _ in self.links[k]) for k in self.nodes))

    def amend(self, mode, args):
        need(mode in MODES, "请选择平移、指定坡度、两端定高或调整断面。")
        profile = self.profile()
        need(self.network, "报告断面与线位受原资料控制。可查路线，另建矩形风网后再改线。")
        need(profile["editable"], "所选路线包含外部计算风路或仅连接边界的节点，请改选实体井巷。")
        if mode == "shift":
            v = args.get("delta_m")
            need(set(args) == {"delta_m"} and type(v) is list and len(v) == 3 and
                 all(M.finite(x) for x in v), "平移只接受东、北、高三个有限增量，单位 m。")
            for n in self.nodes:
                self.points[n] = [x + dx if dx else x for x, dx in zip(self.points[n], v)]
        elif mode == "section":
            need(self.picks and args and set(args) <= {"width_m", "height_m"} and
                 all(M.finite(x) and x > 0 for x in args.values()),
                 "请至少选择一段实体井巷，仅指定正数宽度、高度或两者。")
            for i in self.picks:
                self.dim.update({(i, k): x for k, x in args.items()})
        else:
            need(self.picks and not profile["vertical"],
                 "设坡需要至少一段有水平长度的井巷。竖直或近竖直段请在立面单独调整。")
            if mode == "grade":
                need(set(args) == {"grade_pct"} and M.finite(args["grade_pct"]),
                     "指定坡度只接受一个百分数，沿选点方向上升为正。")
                slope, end = args["grade_pct"]/100, len(self.nodes)
            else:
                need(not args and len(self.nodes) >= 3, "两端定高至少需要三个节点，且不接受其他参数。")
                slope, end = profile["rise_m"]/profile["horizontal_m"], len(self.nodes)-1
            z0 = self.points[self.nodes[0]][2]
            for j in range(1, end):
                n = self.nodes[j]
                z = z0 + slope*profile["nodes"][j]["station_m"]
                self.points[n] = [*self.points[n][:2], z]

    def edits(self):
        changes, moved = [], set()
        for n, pt in self.points.items():
            need(all(M.finite(x) for x in pt), "调整后坐标越界。")
            if M.same(self.original[n], pt):
                self.points[n] = self.original[n]
                continue
            ref = next(((i, k) for i, k, _ in self.links[n] if i not in self.external), None)
            need(ref, "外部计算风路的独立节点不参与井巷改线。")
            moved.add(n)
            changes.append(dict(airway_id=ref[0], field=ref[1], value=list(map(_json_number, pt))))
        resized = set()
        for (i, key), value in sorted(self.dim.items()):
            if M.same(value, self.rows[i][key]):
                self.dim[i, key] = self.rows[i][key]
            else:
                resized.add(i)
                changes.append(dict(airway_id=i, field=key, value=_json_number(value)))
        if changes:
            M.manual(self.doc, changes)
        affected = {i for n in moved for i, _, _ in self.links[n]} | resized
        return changes, dict(moved=sorted(moved), resized=sorted(resized),
                             affected=sorted(affected), external=sorted(affected & self.external))


def _basis(tag, doc):
    return dict(source=tag, crs=doc["crs"], z_datum=doc["z_datum"], axes="ENZ",
                teaching=doc["teaching"], production_approval=False,
                conventions="坐标和轴长用米。桩距沿水平投影累计，坡度百分数沿选点顺序上升为正，方位角从北顺时针。竖直段坡度和方位角留空。")


def read(work, session, revision, nodes, *, revision_no=None):
    with C._current(work, session, revision) as (_, base, fetch, _):
        tag, doc = fetch(revision_no)
        route = Alignment(base, doc, nodes).profile()
        result = dict(ok=True, read_only=True, **_basis(tag, doc), route=route)
        if tag["revision"] == revision and route["editable"]:
            result["open_args"] = dict(session=session, alignment=dict(nodes=nodes, revision=revision))
        return result


def step(work, session, revision, nodes, mode, *, prior=None, **args):
    """Return a transient edit list to the diagram. Preview is a separate, required operation."""
    with C._current(work, session, revision) as (_, base, fetch, _):
        tag, doc = fetch()
        route = Alignment(base, doc, nodes, prior)
        before = route.profile()
        route.amend(mode, args)
        edits, impact = route.edits()
        return dict(ok=True, mode=mode, **_basis(tag, doc), before=before, after=route.profile(),
                    edits=edits, impact=impact, checked=False)


def preview(work, session, revision, nodes, mode, **args):
    need("prior" not in args, "路线预览只读取当前版本。")
    r = step(work, session, revision, nodes, mode, **args)
    need(r["edits"], "输入与当前版本一致，没有要预览的改动。")
    # Recheck under the same revision lock. This also blocks an intervening save.
    result = C.preview(work, session, revision, r["edits"])
    r.update(checked=True, read_only=True, preview_sha256=result["preview_sha256"],
             summary=result["summary"], quantity_basis=result.get("quantity_basis"),
             invalidates_saved=result["invalidates_saved"], independent_check=result["independent_check"],
             native_solver_verified=False,
             next_step="逐段差异用 edits 作为 changes 调 sync_preview。复核后用同样的 changes 与 preview_sha256 调 sync_fork 或 sync_batch。")
    r["open_args"] = dict(session=session, alignment=dict(nodes=nodes, revision=revision, mode=mode,
                        preview_sha256=result["preview_sha256"], **args))
    return r


def for_editor(work, session, alignment):
    """Rebuild an incoming MCP proposal on the current files. Opening never writes a project."""
    required = {"revision", "nodes"}
    op = {"mode", "preview_sha256"}
    need(type(alignment) is dict and required <= alignment.keys() and
         (set(alignment) == required or required | op <= alignment.keys() <=
          required | op | {"width_m", "height_m", "delta_m", "grade_pct"}), "改线定位需要当前版本和有序节点。预演改动需同时提供方式和预览摘要。")
    request = dict(alignment)
    revision = request.pop("revision")
    nodes = request.pop("nodes")
    if request:
        expected = request.pop("preview_sha256")
        proposed = preview(work, session, revision, nodes, **request)
        need(proposed["preview_sha256"] == expected, "改线参数与预览摘要不符，请重新预演。")
        edits = proposed["edits"]
        profile = proposed["after"]
    else:
        profile = read(work, session, revision, nodes)["route"]
        need(profile["editable"], "报告线位或外部计算边界只允许查询。")
        edits = []
    if profile["legs"]:
        ref = profile["legs"][0]["airway_id"]
    else:
        ref = next(q["airway_id"] for q in profile["nodes"][0]["neighbors"] if not q["external"])
    return dict(session=session, revision=revision, nodes=nodes, airway_id=ref, mode=request.get("mode"),
                edits=edits, read_only=True)
