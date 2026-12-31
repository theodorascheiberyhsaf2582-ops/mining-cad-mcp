"""Offline record of one verified teaching comparison. No CAD files or absolute paths."""
from __future__ import annotations

import csv
from datetime import datetime
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
from string import Template
import tempfile
import unicodedata
import uuid

import mine_link as L
from mine_link import need
import sync_model as M
import sync_store as S

SCHEMA = "mine-live-airflow/1"
HERE = Path(__file__).resolve().parent
NAMES = {"door":"风门","stopping":"密闭","regulator":"调节风窗","curtain":"风帘"}
STATES = {"closed":"关闭有漏风","open":"开启","leaky":"有漏风","sealed":"完全密闭",
          "throttled":"调节中","raised":"掀起","lowered":"放下"}


def signature(pair, summary, reference):
    """Bind the group, all checked readings and the optional in-memory reference."""
    room = pair.room
    return M.digest([SCHEMA,room.name,room.revision,summary["live_revision"],summary["head"],
                     summary["version"],summary["token"],summary["received"],summary["sha256"],
                     pair.flow_cache[1],reference])


def report(pair, spec, summary):
    need(summary["file_checks_passed"] and len(summary["rows"])==summary["total"],
         "只有核对完成的整网记录可以导出。")
    net = M.ways(spec)
    rows = []
    for row in summary["rows"]:
        i = row["id"]
        edge = net[i]
        item = edge.get("control") or {}
        rows.append(dict(row,name=edge["name"],fixed_m3s=edge.get("fixed_flow_m3s"),
                         position=item.get("position"), basis=item.get("basis"),
                         recorded_from=row["end"] if row["file_axis_reversed"] else row["start"],
                         recorded_to=row["start"] if row["file_axis_reversed"] else row["end"]))
    need([r["id"] for r in rows]==sorted(net),"风量清单不完整。")
    header = {k:v for k,v in summary.items() if k not in ("rows","selected","offset","next_offset")}
    if pair.flow_reference:
        before=M.fields(pair.flow_reference[1])
        header["input_changes"]=[dict(field=M.describe(k),before=before[k],after=v)
                                  for k,v in M.diff(pair.flow_reference[1],spec).items()]
    return dict(header,schema=SCHEMA,session=pair.room.name,revision=pair.room.revision,
                units=dict(flow="m³/s",pressure="Pa",resistance="N·s²/m⁸"),
                rows=rows, teaching_only=True)


def _cell(value):
    if not isinstance(value,str):
        return "" if value is None else value
    clean="".join(ch if ch.isprintable() else " " for ch in value)
    if unicodedata.normalize("NFKC",clean).lstrip().startswith(("=","+","-","@")):
        return "'"+clean
    return clean


def facility_name(kind,door_type=None):
    if kind != "door":
        return NAMES.get(kind)
    names=L.mod("vent_bridge").VC.DOOR_TYPES
    return names.get(door_type,"风门（门型待核）") if type(door_type) is str else "风门（门型待核）"


def _caption(kind,state,door_type=None):
    return " · ".join(x for x in [facility_name(kind,door_type),STATES.get(state)] if x)


def table(data):
    stream = io.StringIO(newline="")
    out = csv.writer(stream)
    out.writerow(["风路编号","名称","设计起点","设计终点","设施","距起点比例","附加风阻 N·s²/m⁸","设施依据",
                  "定风量 m³/s","文件起点","文件终点","文件轴反向","文件原值 m³/s","设计方向存档 m³/s",
                  "独立试算 m³/s","存档减试算 m³/s","参照设施","参照附加风阻 N·s²/m⁸","设计方向参照 m³/s",
                  "按设计方向增减 m³/s","按风量大小增减 m³/s","VSM SHA256","参照 VSM SHA256","核对摘要"])
    for r in data["rows"]:
        values=[r["id"],r["name"],r["start"],r["end"],_caption(r["kind"],r["state"],r.get("door_type")),r["position"],
                None if r["state"]=="sealed" else r["resistance_ns2_m8"],r["basis"],r["fixed_m3s"],
                r["recorded_from"],r["recorded_to"],"是" if r["file_axis_reversed"] else "否",
                r["file_quantity_m3s"],r["saved_m3s"],r["trial_m3s"],r["delta_m3s"],
                _caption(r.get("reference_kind"),r.get("reference_state"),r.get("reference_door_type")),
                None if r.get("reference_state")=="sealed" else r.get("reference_resistance_ns2_m8"),
                r.get("reference_m3s"),r.get("change_m3s"),r.get("magnitude_change_m3s"),data["sha256"],
                (data.get("reference") or {}).get("sha256"),data["flow_sha256"]]
        out.writerow([_cell(x) for x in values])
    return stream.getvalue().encode("utf-8-sig")


def _json(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2).encode("utf8")


def render(data):
    # Interpolate escaped text and numeric values in one pass. No data in JS or CSS.
    def label(i):
        return f"V{i:03d}"
    def num(q, small=False):
        if q is None:return "—"
        if not q:return "0.000000"
        if small or abs(q)<1.e-6:return f"{q:.3e}"
        return f"{q:.6f}"
    lines=[]
    change=data.get("change")
    for r in data["rows"]:
        classes=[]
        if r["kind"]:classes.append("facility")
        if r["state"]=="sealed":classes.append("sealed")
        if r["file_axis_reversed"]:classes.append("flipped")
        if r["fixed_m3s"] is not None:classes.append("fixed")
        if change and abs(r["change_m3s"])>change["threshold_m3s"]:classes.append("changed")
        if change and min(abs(r["reference_m3s"]),abs(r["saved_m3s"]))>change["threshold_m3s"] and (
                r["reference_m3s"]*r["saved_m3s"]<0):classes.append("reversed")
        direction=escape(f'{r["start"]} → {r["end"]}')
        kind=_caption(r["kind"],r["state"],r.get("door_type")) or ("定风量" if "fixed" in classes else "")
        raw=num(r["file_quantity_m3s"])+(" ↶" if "flipped" in classes else "")
        values=[raw,num(r["saved_m3s"]),num(r["trial_m3s"]),num(r["delta_m3s"],True)]
        if change:values.extend(num(r[key]) for key in ("reference_m3s","change_m3s","magnitude_change_m3s"))
        cells="".join("<td>"+q+"</td>" for q in values)
        lines.append(f'<tr class="{" ".join(classes)}" data-id="{r["id"]}" data-error="{abs(r["delta_m3s"])}" '
                     f'data-change="{abs(r.get("change_m3s",0))}"><th scope="row">{label(r["id"])}</th>'
                     f'<td>{direction}<small>{escape(r["name"])}</small></td><td>{kind or "—"}</td>{cells}</tr>')
    warn = data["status"]!="compared"
    compare = fields = suffix = options = ""
    if change:
        ref=data["reference"]
        suffix="<th>参照</th><th>带符号增减</th><th>大小增减</th>"
        options='<option value="changed">超过变化阈值</option><option value="reversed">实际换向</option>'
        compare=(f'<section class="change"><h2>对照第 {ref["version"]} 组 · 接收 {ref["received"]} 次时的存档</h2>'
                 f'<p>按设计方向，绝对变化超过 {change["threshold_m3s"]:g} m³/s 的有 <b>{change["count"]} 条</b>。'
                 f'超过同一阈值的风量大小增加 {change["larger"]} 条，减小 {change["smaller"]} 条。'
                 f'两次风量大小均超过阈值且实际换向 {change["reversals"]} 条。</p>'
                 f'<p>共有 {change["input_changes"]} 项输入变化。带符号增减按本次减参照。大小增减按两次风量的绝对值相减。</p>'
                 f'<small>参照 VSM　{ref["sha256"]}</small></section>')
        if data["input_changes"]:
            def text(v):
                if type(v) is dict:
                    resistance="" if v["state"]=="sealed" else f'　R {v["resistance_ns2_m8"]:g} N·s²/m⁸'
                    return _caption(v["kind"],v["state"],v.get("door_type"))+resistance+f'　位置 {v["position"]:.2%}　'+escape(v["basis"])
                return "无" if v is None else escape(str(v))
            rows=''.join('<li>'+escape(r["field"])+'　'+text(r["before"])+' → '+text(r["after"])+'</li>'
                         for r in data["input_changes"])
            fields='<details open><summary>输入变化</summary><ol>'+rows+'</ol></details>'
    return Template((HERE/"saved_flows.html").read_text("utf8")).substitute(
        name=escape(data["session"]),version=data["version"],token=escape(data["token"]),total=data["total"],
        received=data["received"],reversed=data["reversed_count"],sealed=data["sealed_count"],
        controls=len(data["control_ids"]),error=num(data["max_abs_delta_m3s"],True),worst=label(data["worst_id"]),
        status="试算差异待复核" if warn else "存档与试算在容差内",tone="warn" if warn else "ok",
        mass=num(data["max_node_residual_m3s"],True),pressure=num(data["max_loop_residual_pa"],True),
        tol=data["flow_tolerance_m3s"],ptol=data["pressure_tolerance_pa"],comparison=compare,changes=fields,
        extra=suffix,options=options,airways="\n".join(lines),sha=data["sha256"],digest=data["flow_sha256"],
        sort='<option value="change">变化从大到小</option>' if change else "").encode("utf8")


def export(work, data, guard, *, drawing=None):
    out=S.local(L.folder(work)/"工作台导出")
    out.mkdir(exist_ok=True,parents=True)
    stamp=datetime.now().astimezone()
    title=("流向图-" if drawing else "风量核对-")+stamp.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]
    dest=S.local(out/title)
    parts={"index.html":render(data),"逐路风量.csv":table(data),"风量数据.json":_json(data)}
    if drawing is not None:
        need(set(drawing)=={"Flow.3dp","Flow.3ds","流向索引.csv","流向索引.json","流向图说明.txt"}
             and all(isinstance(v,bytes) and v for v in drawing.values()),"流向图文件不完整。")
        parts.update(drawing)
    hashes={name:sha256(raw).hexdigest() for name,raw in parts.items()}
    parts["校验清单.json"]=_json(dict(schema="mine-live-airflow-bundle/1",files=hashes,
        at=stamp.isoformat(timespec="seconds"),flow_sha256=data["flow_sha256"],production_approval=False,
        native_solver_verified=False,convergence_verified=False))
    hashes["校验清单.json"]=sha256(parts["校验清单.json"]).hexdigest()
    with tempfile.TemporaryDirectory(dir=out,prefix=".air-") as temp:
        stage=S.local(Path(temp)/"ready")
        stage.mkdir()
        for name,raw in parts.items():
            with (stage/name).open("xb") as f:f.write(raw)
        need(S.tree(stage)==hashes and not dest.exists(),"风量核对表写入不完整或目标已存在。")
        guard()
        stage.rename(dest)
    return dict(folder=dest.relative_to(work).as_posix(),files=hashes,flow_sha256=data["flow_sha256"],
                sha256=data["sha256"],airways=data["total"],native_solver_verified=False,production_approval=False)
