"""Compare an acknowledged Ventsim save and an independent trial, read-only.

The editor is chosen by the owner and a one-based group number.  Its committed
inputs, bytes, schema and airway identities must still describe the live draft.
No unacknowledged file, arbitrary path or cached result is a model input.
"""
from __future__ import annotations

from copy import deepcopy
import math

import mine_link as L
from mine_link import need
import sync_model as M
import sync_native_files as F

PAGE = 12


def editions(pair):
    if not pair.checkpoint:
        return []
    return [i for i,row in enumerate(pair.checkpoint.rows,1) if F.VENT in row["saved"]]


def _diagnostic(spec, editor):
    vent = L.mod("vent_bridge")
    result = vent.editor_values(spec, editor.path, digest=editor.sha,
                                tables=editor.tables, identity=editor.identity,
                                **({"site_origins":editor.issued_controls} if editor.sites else {}))
    if not result["file_checks_passed"]:
        messages = {
            "zero_flow":"只有零风量初值。请在对应 VSM 计算后保存。",
            "resistance_review":"保存的风阻与本轮输入不一致，请核对预设值并重算后保存。",
            "pressure_review":"支路压差与保存风量不一致，请核对工况。",
            "flow_mismatch":"定风量、节点守恒或回路压差未通过，请重算并检查收敛。"
        }
        status = result["status"]
        return dict(status=status, message=messages[status],
                    review_ids=(result["resistance_review"] or result["pressure_review"])[:PAGE])
    by_id = M.ways(spec)
    saved = {r["id"]:r["saved_m3s"] for r in result["flows"]}
    M.check_observation(spec,saved)
    try:
        independent = vent._script("solve-network").solve(spec)
    except ArithmeticError as exc:
        raise L.LinkError("试算未平衡，暂不能对照保存风量。") from exc
    trial = {r["id"]:r["flow_m3s"] for r in independent["airways"]}
    M.check_observation(spec,trial)
    proof = result["proof"]
    tol = proof["flow_tolerance_m3s"]
    rows = []
    for r in result["flows"]:
        i = r["id"]
        edge = by_id[i]
        item = edge.get("control") or {}
        delta = saved[i] - trial[i]
        need(math.isfinite(delta), "试算差值无效。")
        rows.append(dict(id=i, start=edge["from"], end=edge["to"],
                         kind=item.get("kind"), state=item.get("state"),
                         **({"door_type":item["door_type"]} if "door_type" in item else {}),
                         resistance_ns2_m8=item.get("resistance_ns2_m8"),
                         saved_m3s=saved[i], trial_m3s=trial[i], delta_m3s=delta,
                         file_quantity_m3s=r["file_quantity_m3s"],
                         file_axis_reversed=r["file_axis_reversed"]))
    worst = max(rows,key=lambda r:abs(r["delta_m3s"]))
    err = abs(worst["delta_m3s"])
    return dict(status="compared" if err<=tol else "difference", rows=rows,
                message="仅对照当前输入下的存档数值与独立试算。无法据此确认 F5 运行或收敛。",
                total=len(rows), reversed_count=len(result["reversed_airways"]),
                sealed_count=sum(r["state"]=="sealed" for r in rows),
                control_ids=[r["id"] for r in rows if r["kind"]],
                worst_id=worst["id"], max_abs_delta_m3s=err,
                max_node_residual_m3s=proof["max_node_residual_m3s"],
                max_loop_residual_pa=proof["max_loop_residual_pa"],
                flow_tolerance_m3s=tol, pressure_tolerance_pa=proof["pressure_tolerance_pa"],
                trial_node_residual_m3s=independent["max_flow_residual_m3s"],
                trial_loop_residual_pa=independent["max_passive_cycle_residual_pa"])


def page(pair, spec, version, offset, axis, *, full=False):
    need(type(version) is int and version in editions(pair), "请选择本轮已接收过 VSM 保存的副本组。")
    need(offset is None or type(offset) is int and 0 <= offset < len(spec["airways"]),
         "风量对照起点无效。")
    need(axis is None or type(axis) is int and axis in M.ways(spec), "请选择本风网的风路编号。")
    editor = pair.copies[version*2-1]
    row = pair.checkpoint.rows[version-1]
    need(editor.app==F.VENT and editor.token==row["token"] and row["saved"][F.VENT]["sha"]==editor.sha,
         "存档组与接收记录不符，请重新复核。")
    out = dict(source="saved_editor", version=version, token=editor.token,
               head=pair.latest["token"], live_revision=pair.latest["live_revision"],
               received=pair.accepted, sha256=editor.sha, flow_axis="design", rows=[],
               file_checks_passed=False, native_window_read=False, native_window_write=False,
               native_solver_verified=False, convergence_verified=False, production_approval=False)
    changes = M.diff(editor.spec,spec)
    if changes:
        return dict(out,status="inputs_changed", changed_fields=len(changes),
                    message=f"该组 VSM 与草稿有 {len(changes)} 项输入不同，已隐藏旧风量。请对照副本或用最新一组重算后保存。")
    # Only one result per owner. Service guards checkpoint, live pin and all
    # file hashes on every request, including a page hit and after evaluation.
    key = (out["live_revision"],version,editor.sha)
    if pair.flow_cache is None or pair.flow_cache[0]!=key:
        pair.flow_cache = key,_diagnostic(spec, editor)
    summary = pair.flow_cache[1]
    out.update({k:deepcopy(v) for k,v in summary.items() if k!="rows"})
    if "rows" not in summary:
        return out
    rows = summary["rows"]
    index = next((j for j,r in enumerate(rows) if r["id"]==axis),0)
    first = (index//PAGE)*PAGE if offset is None else offset
    return dict(out, file_checks_passed=True, selected=deepcopy(rows[index]),
                rows=deepcopy(rows if full else rows[first:first+PAGE]), offset=first,
                next_offset=first+PAGE if first+PAGE < len(rows) else None)

# A working reference belongs to this running connection only. The operator
# explicitly chooses it from a successful read. Keep no second model on disk.
CHANGE_EPS = 1.e-4


def reference(pair, spec, out, mode, ticket):
    """Prepare a new mark; the caller commits only after the second file guard."""
    baseline = pair.flow_reference
    if mode=="mark_flow":
        need(not baseline, "已有参照，请先清除旧参照。")
        need(ticket==out["sha256"] and out["status"]=="compared",
             "请选择输入相符且对照通过的当前存档，重新核对后再标记。")
        meta = {k:out[k] for k in ("version","token","received","sha256")}
        baseline = meta, deepcopy(spec), {r["id"]:r["saved_m3s"] for r in pair.flow_cache[1]["rows"]}
    elif mode=="clear_flow":
        need(baseline and baseline[0]["sha256"]==ticket, "参照已改变或已清除，请重新核对。")
        baseline = None
    else:
        need(mode=="flows" and ticket is None, "风量核对方式或摘要无效。")
    out["reference"] = dict(baseline[0]) if baseline else None
    if not baseline or not out["file_checks_passed"]:
        return baseline
    _,old,values = baseline
    prior = M.ways(old)
    rows = pair.flow_cache[1]["rows"]
    difference = {r["id"]:r["saved_m3s"]-values[r["id"]] for r in rows}
    magnitude = {r["id"]:abs(r["saved_m3s"])-abs(values[r["id"]]) for r in rows}
    largest = max(difference,key=lambda i:abs(difference[i]))
    for row in [out["selected"],*out["rows"]]:
        i=row["id"]
        previous=prior[i].get("control") or {}
        row.update(reference_m3s=values[i],change_m3s=difference[i],magnitude_change_m3s=magnitude[i],
                   reference_kind=previous.get("kind"),reference_state=previous.get("state"),
                   **({"reference_door_type":previous["door_type"]} if "door_type" in previous else {}),
                   reference_resistance_ns2_m8=previous.get("resistance_ns2_m8"))
    changes = M.diff(old,spec)
    out["change"] = dict(threshold_m3s=CHANGE_EPS,
            count=sum(abs(d)>CHANGE_EPS for d in difference.values()),
            positive=sum(d>CHANGE_EPS for d in difference.values()),
            negative=sum(d<-CHANGE_EPS for d in difference.values()),
            larger=sum(d>CHANGE_EPS for d in magnitude.values()),
            smaller=sum(d<-CHANGE_EPS for d in magnitude.values()),
            reversals=sum(min(abs(values[r["id"]]),abs(r["saved_m3s"]))>CHANGE_EPS
                          and values[r["id"]]*r["saved_m3s"]<0 for r in rows),
            max_id=largest, max_abs_m3s=abs(difference[largest]),
            largest_magnitude_id=max(magnitude,key=lambda i:abs(magnitude[i])),
            input_changes=len(changes), fields=[M.describe(k) for k in list(changes)[:8]])
    return baseline
