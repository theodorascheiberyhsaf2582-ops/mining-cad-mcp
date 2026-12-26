"""Three-way transfer of shared geometry. Incoming and receiving sessions remain immutable."""
from __future__ import annotations

from contextlib import contextmanager

import mine_link as L
from mine_link import need
import sync_model as M
import sync_scenarios as C
import sync_store as S


def _aligned(a, b):
    """Only a common sealed source or the two pinned projections of the same mine may pair."""
    x, y = (s["spec"] for s in (a, b))
    ax, ay = M.ways(x), M.ways(y)
    ids = sorted(ax.keys() & ay.keys())
    nodes = sorted({ax[i][side] for i in ids for side in ("from", "to")})
    if a["pin"] == b["pin"]:
        def origin(spec):
            return M.digest({k: v for k, v in spec.items() if k != "forked_from"})
        need(origin(a) == origin(b), "同源会话的封存基准不同，不能套用几何。")
    elif "report_air" in a or "report_air" in b:
        import sync_air
        sync_air.aligned(a, b)
        # The declared flow constraint exists in the air projection only.
        ax, ay = ({i: {k: v for k, v in e.items() if k != "fixed_flow_m3s"} for i, e in ways.items()}
                  for ways in (ax, ay))
        px, py = a["placement"], b["placement"]
        need(all(px[k] == py[k] for k in ("units", "crs", "axes", "z_datum", "axis_position", "up"))
             and all(px["up_by_id"][str(i)] == py["up_by_id"][str(i)] for i in ids),
             "同组井巷的坐标或断面基准不同。")
    else:
        def identity(base):
            key = M.training_id(dict(base, source_sha256=base["pin"]))
            need(key, "只支持同一原始批次的会话，或云岫实体井巷与通风教学的配对。")
            M.check_training(key, base)
            return key
        need({identity(a), identity(b)} == {"yunxiu_air", "yunxiu_physical"}
             and len(ids) == 196 and len(nodes) == 169, "没有找到完整的云岫共用轴线。")
        px, py = a["placement"], b["placement"]
        need(all(px[k] == py[k] for k in ("units", "crs", "axes", "z_datum", "axis_position", "up"))
             and all(px["up_by_id"].get(str(i)) == py["up_by_id"].get(str(i)) for i in ids),
             "共用轴线的坐标或断面基准不同。")
    nx, ny = M.xyz(x), M.xyz(y)
    need(ids and all(ax[i] == ay[i] for i in ids) and all(nx[n] == ny.get(n) for n in nodes)
         and x.get("surface_elevation_m") == y.get("surface_elevation_m"),
         "共用段原始方向、坐标、参数或地表高程不一致。")
    return ids, nodes, sorted(ax.keys() - ay), sorted(ay.keys() - ax)


def _values(spec, ids, nodes, rectangles):
    xyz, ways = M.xyz(spec), M.ways(spec)
    for n in nodes:
        yield "node:" + n, "节点 " + n + " · 东北高", xyz[n]
    if rectangles:
        for i in ids:
            yield f"section:{i}", f"V{i:03d} · 宽高", [ways[i]["width"], ways[i]["height"]]


def _same(x, y):
    return M.same(x, y) if len(x) == 3 else all(M.same(a, b) for a, b in zip(x, y))


def _choices(decisions):
    if decisions is None:
        return {}
    need(type(decisions) == list and len(decisions) <= 750, "冲突选择格式错误。")
    choices = {}
    for row in decisions:
        need(type(row) == dict and set(row) == {"key", "use"} and isinstance(row["key"], str)
             and row["use"] in ("source", "target") and row["key"] not in choices,
             "逐项选择来源或目标，同一处不能重复决定。")
        choices[row["key"]] = row["use"]
    return choices


def _merge(src, dst, choices):
    # A node and a rectangular section are atomic. Never merge just one coordinate or dimension.
    a, (source, left) = src
    b, (target, right) = dst
    ids, nodes, source_only, target_only = _aligned(a, b)
    def values(spec):
        return _values(spec, ids, nodes, b["kind"] == "network")
    def live(doc, base):
        need(all(doc[k] == base[k] for k in ("kind", "teaching"))
             and set(M.fields(doc["spec"])) == set(M.fields(base["spec"])), "会话结构和来源不符。")
        edges, original = M.ways(doc["spec"]), M.ways(base["spec"])
        need(all(edges[i][k] == e[k] for i, e in original.items() for k in ("from", "to")),
             "轴线方向或端点编号与封存基准不同。")
        return {k: v for k, _, v in values(doc["spec"])}
    current, receiving = live(left, a), live(right, b)
    need(left["crs"] == right["crs"] and left["z_datum"] == right["z_datum"],
         "平面和高程基准不一致。")
    rows, patch = [], {}
    conflicts, unresolved, adopted = [], [], []
    for key, name, base in values(b["spec"]):
        x, y = current[key], receiving[key]
        if _same(x, y):
            continue
        if _same(x, base):
            kind, apply = "target", "target"
        elif _same(y, base):
            kind, apply = "source", "source"
        else:
            kind, apply = "conflict", choices.get(key)
            conflicts.append(key)
            if apply is None:
                unresolved.append(key)
        rows.append(dict(key=key, label=name, baseline=base, source=x, target=y, kind=kind, use=apply))
        if apply == "source":
            adopted.append(key)
            if key.startswith("node:"):
                patch[key] = x
            else:
                i = key.split(":")[1]
                patch[f"edge:{i}:width"], patch[f"edge:{i}:height"] = x
    need(choices.keys() <= set(conflicts), "选择中含有本轮不存在的冲突，请重新预览。")
    ls, rs = M.ways(left["spec"]), M.ways(right["spec"])
    preserved = [i for i in ids if not M.same(ls[i]["k"], rs[i]["k"])]
    status = "conflict" if unresolved else "ready" if patch else "unchanged"
    result = dict(schema="mine-shared-geometry/1", ok=True, state=status, source=source, target=target,
                  kind=b["kind"], teaching=b["teaching"], shared_axes=len(ids), shared_nodes=len(nodes),
                  source_only=source_only, target_only=target_only, retained_friction=preserved,
                  conflicts=conflicts, unresolved=unresolved, adopted=adopted, fields=rows,
                  linked_target_only=[], geometry_ids=[], comparison=None, preview_sha256=None,
                  production_approval=False, native_solver_verified=False,
                  notes=["仅传递共用节点和可编辑的矩形断面。两边的原会话均保留。",
                         "保留目标的风阻参数、固定风量和专属轴线。共用节点移动会牵动相邻段。",
                         "新方案重建风路标识，不继承任何 VSM 存档风量。独立试算不能代替原生 F5。"])
    return result, patch

def _check(session, target_session, new_session=None):
    names = [session, target_session]
    if new_session is not None:
        names.append(new_session)
    need(len({L.single(name).name.casefold() for name in names}) == len(names),
         "来源、目标和新方案必须是不同的会话。")


@contextmanager
def _review(work, session, revision, target_session, target_revision, decisions, *, writing=False):
    _check(session, target_session)
    choices = _choices(decisions)
    with C._current(work, session, revision, writing=writing) as (seed_a, a, read_a, stable_a), \
         C._current(work, target_session, target_revision, writing=writing) as (seed_b, b, read_b, stable_b):
        left, right = read_a(), read_b()
        target, doc = right
        result, patch = _merge((a, left), (b, right), choices)
        spec = None
        if result["state"] == "ready":
            spec = M.patch(b, doc["spec"], patch)
            need(M.diff(doc["spec"], spec), "没有可传递的几何改动。")
            draft = C._draft(seed_b, b, spec)
            tag = dict(session=target["session"], no=None, revision=M.draft_pin(target_session, target_revision, spec),
                       source_sha256=b["pin"], flow_source=draft["flow_source"])
            import sync_quantities as Q
            comparison = C._pair(Q.attach(seed_b, b, right), (tag, draft), "draft")
            touched = [r["airway_id"] for r in comparison["changes"] if "geometry" in r["groups"]]
            need(touched, "本次变化未达到几何差异判定精度。")
            result.update(geometry_ids=touched, linked_target_only=sorted(set(touched) & set(result["target_only"])),
                          comparison=comparison, independent_check=draft["independent_check"])
            result["preview_sha256"] = M.digest(result)
        def stable():
            # Check both sealed revisions again just before publishing. External programs do not obey our locks.
            for check, seed, (tag, _) in ((stable_a, seed_a, left), (stable_b, seed_b, right)):
                check()
                head = S._record(seed.parent)
                need(head["history"][-1]["sha256"] == tag["revision"], "会话已更新，请重新预览。")
                S.source(seed.parent, head)
                S.version(seed.parent, head)
                check()
        yield result, (seed_b, b, target, doc, spec, stable)


def preview(work, session, revision, target_session, target_revision, *, decisions=None):
    with _review(work, session, revision, target_session, target_revision, decisions) as (result, _):
        return result


def fork(work, session, revision, target_session, target_revision, *, new_session, preview_sha256,
         decisions=None, reason=""):
    _check(session, target_session, new_session)
    need(type(reason) == str and len(reason) <= 256 and (not reason or reason.isprintable()), "变更依据限单行 256 字。")
    with _review(work, session, revision, target_session, target_revision, decisions, writing=True) as (result, ctx):
        seed, base, tag, doc, spec, stable = ctx
        need(result["state"] == "ready" and result["preview_sha256"] == preview_sha256,
             "预览不符、冲突尚未解决或没有可传递的几何，请重新核对。")
        need(base["teaching"] or reason.strip(), "实际项目必须填写变更依据。")
        origin = {k: result[k] for k in ("source", "preview_sha256", "shared_axes", "shared_nodes", "adopted",
                                         "geometry_ids", "linked_target_only", "retained_friction")}
        origin["decisions"] = _choices(decisions)
        note = reason.strip() or f"合入 {session} 第 {result['source']['no']} 版的共用几何，保留目标通风条件。"
        return C._branch(work, new_session, seed, base, tag, doc, spec, note, stable, shared_geometry=origin)
