"""Read-only quantities from the section rings in a pinned 3DMine revision."""
from __future__ import annotations

from collections import Counter
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

import drift_union as U
import mine_link as L
from mine_link import need
import sync_model as M
import sync_scenarios as C
import sync_store as S

METHOD = "drift-coverage/1"
SCOPE = {
    "report": "报告井巷",
    "supplement": "补表井巷",
    "yunxiu_physical": "云岫实体井巷",
    "yunxiu_air": "云岫共用井巷子集",
    "network": "风网断面几何",
}


def _scope(base, doc, rows):
    training = M.training_id(dict(base, source_sha256=base['pin']))
    link = base.get('report_air')
    if training:
        M.check_training(training, base)
        full = set(range(1, 239))
        if training == "yunxiu_air":
            excluded = {239, 240, 241}
            need(rows.keys() == set(range(1,197)) | excluded, "云岫风路范围不符。")
            return training, excluded
        need(rows.keys() == full, "云岫实体范围不完整。")
        return training, set()
    if link:
        need(doc.get("report_air") == link and link["variant"] in ("physical","air"),
             "通风补件与封存来源不符。")
        external = set(link["external_ids"])
        excluded = external if link["variant"] == "air" else set()
        need(external & rows.keys() == excluded and
             {i for i,s in rows.items() if s.get("role") == "external"} == excluded,
             "通风外部边界与补充表不符。")
        return "supplement", excluded
    need(not doc.get("report_air") and not any(s.get("role") == "external" for s in rows.values()),
         "无法核对外部风路的原始范围。")
    return ("report" if base["kind"] == "report" else "network"), set()


def _cells(path, doc, rows, excluded, *, dxf=None):
    """Use the native model rather than the ventilation-equivalent section.
    Check every retained DTM vertex and its projection onto the section plane."""
    if dxf is None:
        need(doc["components"]["3dmine"] and doc["components"]["strings"], "本版缺少原生井巷或断面环。")
        axes,meshes=M.shared._mine_files(path)
    else:
        native=M.shared.ng._parse(dxf)
        axes={}
        for item in native.strings:
            axes.setdefault(item.layer,[]).append(item.vertices)
        meshes={m.layer:set(m.vertices) for m in native.meshes}
        need(len(meshes)==len(native.meshes),"预览断面中存在重复实体层。")
    origin = doc["origin_m"]
    solids, shifts, seen = {}, {}, set()
    for i in sorted(rows.keys() - excluded):
        s = rows[i]
        pair = (s["axis_layer"], s["section_layer"], s["mesh_layer"], s["segment"])
        need(pair not in seen, "存在重复的原生井巷分段编号。")
        seen.add(pair)
        route = dict(axis_layer=pair[0], section_layer=pair[1], solid_layer=pair[2])
        section = dict(segment=pair[3], start=s["start_m"], end=s["end_m"])
        M.shared._mine_segment(axes,meshes,route,section,s)
        rings = axes[pair[1]]
        u, v = s["u_axis"], s["v_axis"]
        direction = U.cross(u,v)
        a, b = section["start"], section["end"]
        need(abs(math.dist(a,b)-s["length_m"]) < 2.e-6 and abs(U.norm(direction)-1.) < 1.e-6 and
             math.dist(U.sub(b,a),[s["length_m"]*x for x in direction]) < 2.e-6, "断面轴向和原生里程不一致。")
        cuts = [rings[j][:-1] for j in (pair[3]-1,pair[3])]
        shifts[i] = max(abs(U.dot(direction,U.sub(point,center)))
                        for center,ring in zip((a,b),cuts) for point in ring)
        solids[i] = U.solid(i,*[[U.sub(point, origin) for point in ring] for ring in cuts])
        if shifts[i] <= 1.e-6:
            need(math.isclose(solids[i].volume, s['prism_m3'], rel_tol=1.e-6, abs_tol=1.e-5),
                 "直段原生体积与总装断面不一致。")
    return solids, shifts


def balance(base, doc, *, path=None, dxf=None):
    """The same intersection rules apply to the projected drawing and to
    the published mesh. Never mark a preview as a native read-back."""
    need((path is None) != (dxf is None), "计量来源不明确。")
    rows=C._rows(doc)
    scope,excluded=_scope(base,doc,rows)
    out=dict(method=METHOD,basis="design_dxf" if dxf is not None else "native_3dp",
             skipped=sorted(excluded),scope=scope)
    try:
        cells,_=_cells(path,doc,rows,excluded,dxf=dxf)
        result=U.measure(cells)
    except ValueError as exc:
        return dict(out,verified=False,reason=str(exc)[:180])
    return dict(out,verified=True,per_segment={r['id']:r for r in result['rows']},
                **{k:result['summary'][k] for k in
        ("gross_m3","union_m3","deduction_m3","pairs","touches_or_thin","max_multiplicity")})


def summary_only(stats):
    return {k:v for k,v in stats.items() if k!="per_segment"}


def check_balance(preview, native):
    need(preview["basis"]=="design_dxf" and native["basis"]=="native_3dp" and
         all(native[k]==preview[k] for k in ("method","skipped","scope","verified")),
         "回读工程和预览的井巷计量范围或状态不一致。")
    if not preview["verified"]:
        return
    need(all(native[k]==preview[k] for k in ("pairs","touches_or_thin","max_multiplicity")) and
         all(math.isclose(native[k],preview[k],rel_tol=1.e-10,abs_tol=1.e-6)
             for k in ("gross_m3","union_m3","deduction_m3")),
         "回读工程中的井巷交叠或合并体积与预览不符，未发布。")
    if "per_segment" in preview:
        a,b=preview["per_segment"],native["per_segment"]
        need(a.keys()==b.keys() and all(math.isclose(a[i][k],b[i][k],rel_tol=1.e-10,abs_tol=1.e-6)
                                       for i in a for k in C.MEASURES),
             "回读工程中的分段体积与预览不符，未发布。")


def confirm(base, doc, path, dxf):
    design=balance(base,doc,dxf=dxf)
    native=balance(base,doc,path=path)
    check_balance(design,native)
    return summary_only(native)


def attach(seed, base, tagged):
    tag,doc=tagged
    head=S._record(seed.parent)
    path,_=S.receipt(seed.parent,head,tag["no"])
    need(head['history'][tag["no"]-1]['sha256']==tag["revision"], "计量版本已更改。")
    return tag,dict(doc,quantity=balance(base,doc,path=path))


def _inspection(check, bodies, native):
    names = {s["body"]:s["id"] for s in bodies}
    need(check["checked"] == len(names) and check["count"] == len(check["interferences"]) and
         not any(check.get(k) for k in ("budget_exceeded","truncated","unchecked","omitted",
                                        "pairs_not_checked","skipped_pairs","pairs_excluded","pairs_below_threshold")),
         "SolidCraft 相交检查未覆盖所有选定实体。")
    measured = {}
    for item in check["interferences"]:
        key = tuple(sorted(names[k] for k in (item["a"],item["b"])))
        need(key not in measured and key[0] != key[1], "SolidCraft 相交记录重复。")
        measured[key] = item["volume_mm3"]*1.e-9
    expected = {tuple(r["ids"]):r["volume_m3"] for r in native["overlaps"] if len(r["ids"]) == 2}
    need(measured.keys() == expected.keys(), "SolidCraft 与原生断面识别的相交段对不一致。")
    errors = [abs(measured[k]-expected[k]) for k in expected]
    need(all(math.isclose(measured[k], expected[k], rel_tol=1.e-7, abs_tol=1.e-6) for k in expected),
         "SolidCraft 交体与原生断面几何量不一致。")
    return len(measured), max(errors, default=0.)


def _crosscheck(path, doc, result, solids):
    """Run a pinned local SolidCraft engine against a disposable copy only."""
    need(doc["components"]["solidcraft"], "缺少已核对的 SolidCraft 总装，无法执行交叉检查。")
    need(result["summary"]["mitered"] == 0,
         "本版含斜切接头。总装直棱柱与 3DMine 接头外形不同，不用它证明合并体积。")
    ds = L.mod("drift_solid")
    cli, reason = ds._engine(None)
    need(cli, reason or "未找到本机已核验的 SolidCraft 命令行组件。")
    folder = path/"shared/assembly"
    sc = S.file(folder/"mine.sc")
    meta = L.data(S.file(folder/"assembly.json"))
    pin = L.sha(sc)
    need(meta.get("verified") and meta.get("sc_sha256") == pin and meta["origin_m"]==doc["origin_m"],
         "总装未通过核对或坐标基准有变化。")
    records = result["rows"]
    target = [s["body"] for s in records]
    all_names = {s["body"] for s in doc["segments"]}
    need(len(all_names)==len(doc["segments"]) and set(target)<=all_names and
         all(re.fullmatch("S[0-9]{4,8}", n) for n in all_names), "总装实体编号不符。")
    opts = ("--validation","each_step","--fail-on-import-warnings")

    def feature_ok(sample):
        need(not any(f.get("error") or f.get("suppressed") or f.get("rolled_back") for f in sample["timeline"])
             and all(b.get("closed") for b in sample["bodies"]), "SolidCraft 有失败特征或未闭合实体。")

    def run(op, params, mode):
        script = json.dumps(dict(commands=[dict(command=op,params=params)]),allow_nan=False).encode()
        return ds._run(cli,tmp,mode,"-","--in","mine.sc",*opts,
                       *(["--results"] if mode=="run" else []),script=script)

    with tempfile.TemporaryDirectory(prefix="mining-quantity-") as folder_name:
        tmp = Path(folder_name)
        (tmp/"mine.sc").write_bytes(sc.read_bytes())
        need(L.sha(tmp/"mine.sc")==pin, "复制总装时文件有变化。")
        ds._run(cli,tmp,"--version")
        first = ds._run(cli,tmp,"eval","mine.sc",*opts)
        feature_ok(first)
        seen = {s["name"]:s for s in first["bodies"]}
        need(seen.keys()==all_names and first["body_count"]==len(all_names), "总装实体集合与封存模型不同。")
        for row in records:
            body = seen[row["body"]]
            lo,hi = zip(*solids[row["id"]].bounds)
            need(math.isclose(body["volume_mm3"]*1.e-9,row["gross_m3"],rel_tol=1.e-7,abs_tol=1.e-6)
                 and all(math.dist([x*.001 for x in body["bbox"][k]],v) < 2.e-5
                         for k,v in (("min",lo),("max",hi))), "SolidCraft 分段体积或包围盒位置不符。")
        gross = math.fsum(seen[name]["volume_mm3"]*1.e-9 for name in target)
        if len(target)==1:
            pairs, worst, net = 0,0.,gross
        else:
            inspected = run("inspect.interference",dict(bodies=target,limit=10000,budget_s=60),"run")[0]
            pairs,worst = _inspection(inspected,records,result)
            joined = run("solid.combine",dict(target=target[0],tools=target[1:],operation="join",
                                              name="MinedSpace"),"eval")
            feature_ok(joined)
            only = {b["name"]:b for b in joined["bodies"]}
            need(only.keys()==all_names-set(target[1:]) and joined["body_count"]==len(only)
                 and all(only[k]["bbox"]==seen[k]["bbox"] and only[k]["volume_mm3"]==seen[k]["volume_mm3"]
                         for k in all_names-set(target)), "合并对象、外部边界或实体数不符。")
            net = only[target[0]]["volume_mm3"]*1.e-9
    need(L.sha(sc)==pin and math.isclose(net,result["summary"]["union_m3"],rel_tol=1.e-8,abs_tol=1.e-6),
         "SolidCraft 合并体积与断面并集不一致或来源被改动。")
    return dict(state="matched",engine="SolidCraft CLI 0.72.0",file_sha256=pin,
                bodies=len(target),pairs=pairs,closed=True,gross_m3=gross,union_m3=net,
                max_pair_error_m3=worst,delta_m3=net-result["summary"]["union_m3"])


def _proof(path, doc, result, solids, requested):
    if not requested:
        return dict(state="not_requested")
    try:
        return _crosscheck(path, doc, result, solids)
    except L.LinkError as exc:
        return dict(state="unconfirmed", reason=str(exc)[:210])
    except (OSError, KeyError, RuntimeError, IndexError, TypeError, ValueError, subprocess.SubprocessError):
        return dict(state="unconfirmed", reason="总装重建、相交检查或布尔合并未完成。请核对引擎版本和实体。")


def _decorate(data, solids, shifts, rows, origin):
    output = data["rows"]
    geometry_budget = 38000
    incident = Counter(x for r in data["overlaps"] if len(r["ids"])==2 for x in r["ids"])
    for row in output:
        i = row["id"]
        s = rows[i]
        row.update(route=s.get("source_route",s["route"]),segment=s.get("source_segment",s["segment"]),
                   body=s["body"], mesh_layer=s["mesh_layer"], profile=s["profile"],
                   name=s["airway_name"], start_node=s["start_node"],end_node=s["end_node"],
                   start_m=s["start_m"],end_m=s["end_m"],shape=s["shape"],area_m2=s["mesh_area_m2"],
                   length_m=s["length_m"],prism_m3=s["prism_m3"],miter_m3=row["gross_m3"]-s["prism_m3"],
                   count=incident[i],max_end_shift_m=shifts[i])
        points = solids[i].vertices
        if geometry_budget >= len(points):
            row["rings"] = [tuple(round(q,7) for q in p) for p in points]
            geometry_budget -= len(points)
    unlinked = 0
    for r in data["overlaps"]:
        ids = r["ids"]
        common = set.intersection(*({rows[i]["start_node"],rows[i]["end_node"]} for i in ids))
        r["common_nodes"] = sorted(common)
        r["center_m"] = [x+y for x,y in zip(r.pop("center_local_m"),origin)]
        if len(ids)==2 and not common:
            unlinked += 1
    data["overlaps"].sort(key=lambda r:(-r["volume_m3"],r["ids"]))
    summary = data["summary"]
    summary.update(unlinked_pairs=unlinked,mitered=sum(s>1.e-6 for s in shifts.values()),
                   prism_m3=math.fsum(x["prism_m3"] for x in output),
                   length_m=math.fsum(x["length_m"] for x in output),
                   excluded_length_m=math.fsum(rows[i]["length_m"] for i in rows.keys()-solids.keys()))
    summary["miter_m3"] = summary["gross_m3"]-summary["prism_m3"]
    summary["without_preview"] = sum("mesh" not in r for r in data["overlaps"])


def _fingerprint(data):
    # Ignore process timings and sub-micrometre noise in an independent
    # SolidCraft re-evaluation. The native file hashes and inputs stay exact.
    proof = {k:(round(v,6) or 0.) if type(v) is float else v for k,v in data["solidcraft"].items()}
    return M.digest(dict(data,solidcraft=proof))


def review(work, session, revision, *, revision_no=None, solidcraft=False):
    need(type(solidcraft) is bool, "交叉检查须使用布尔值。")
    with C._current(work,session,revision) as (seed,base,fetch,stable):
        tag,doc = fetch(revision_no)
        number = tag["no"]
        root = seed.parent
        head = S._record(root)
        folder, receipt = S.receipt(root,head,number)
        need(doc["components"].get("3dmine") and "3dmine" in doc["files"],"缺少 3DMine 工程。")
        source = receipt["files"][doc["files"]["3dmine"]]
        rows = C._rows(doc)
        scope, excluded = _scope(base, doc, rows)
        solids, shifts = _cells(folder,doc,rows,excluded)
        result = U.measure(solids,render=True)
        result.pop("detail")
        origin = doc["origin_m"]
        _decorate(result,solids,shifts,rows,origin)
        result.update(schema=METHOD, source=tag, origin_m=origin, crs=doc["crs"], z_datum=doc["z_datum"],
                      source_kind=doc["source_kind"], teaching=doc["teaching"], scope=scope, scope_name=SCOPE[scope],
                      native_sha256=source,production_approval=False,geometry_only=True,ok=True,
                      excluded=[dict(id=i,name=rows[i]["airway_name"],length_m=rows[i]["length_m"],
                                     reason="外部通风边界") for i in sorted(excluded)])
        result["solidcraft"] = _proof(folder,doc,result,solids,solidcraft)
        notes = [
            "按本版 3DMine 断面环和实体顶点计算。原生毛量含斜切接头，合并体积按每处空间只计一次。",
            "分段分摊将同一位置均分给覆盖它的各段，只用于汇总对账。相交段对的交体积不能直接逐对扣减。",
            "仅计本表的井巷几何。未扣采场、历史采空区或超欠挖，未核定净空、支护、矿量或结算工程量。",
        ]
        if scope=="network":
            notes.insert(0,"该风网未声明实体计量范围。仅统计模型断面几何，须核对是否包含等效风路。")
        if scope=="yunxiu_air":
            notes.insert(0,"本表只含 196 段共用井巷。全矿范围请选云岫实体井巷。")
        if result["summary"]["touches_or_thin"]:
            notes.append("面、线、点接触与低于数值容差的薄交叠单列待复核，未按正体积扣减。")
        if result["summary"]["unlinked_pairs"]:
            notes.append("相交但无共同端点的段对需回图核对。几何交叠不能证明实际贯通或改变通风连接。")
        if result["summary"]["without_preview"]:
            notes.append("部分交体超出交互绘图预算，仍参与完整计算。")
        result["notes"] = notes
        result["quantity_sha256"] = _fingerprint(result)
        stable()
        need(S.source(root,head)[1] == base and S.version(root,head,number)[1] == doc,
             "计算时来源或封存版本已发生变化，请重新核对。")
        return result


def page(data, *, view="summary", airway_id=None, node=None, offset=0, limit=12):
    """Return only the named table page. Keep the digest tied to the full model."""
    need(view in ("summary","segments","overlaps","unlinked","multi","contacts") and
         type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=30, "请核对计量表名称、页码和读取条数。")
    if airway_id is not None:
        need(type(airway_id) is int and any(r["id"]==airway_id for r in data["rows"]),
             "未找到该井巷，或该段属于外部风路。")
    if node is not None:
        need(view in ("segments","overlaps","multi") and isinstance(node,str) and
             node.isprintable() and 0<len(node)<=96 and node.strip()==node and
             any(node in (str(r["start_node"]),str(r["end_node"])) for r in data["rows"]),
             "须在分段或交体表中指定有效的节点编号，保留原始大小写。")
    if view=="summary":
        need(offset==0 and airway_id is None, "总览不支持筛选和翻页。")
        records=[]
    elif view=="segments":
        records=[r for r in data["rows"] if airway_id in (None,r["id"])
                 and (node is None or node in (str(r["start_node"]),str(r["end_node"])))]
    else:
        records=[r for r in data["contacts" if view=="contacts" else "overlaps"]
                 if (airway_id is None or airway_id in r["ids"])
                 and (node is None or node in map(str,r["common_nodes"]))
                 and (view!="multi" or len(r["ids"])>=3)
                 and (view!="unlinked" or (len(r["ids"])==2 and not r["common_nodes"]))]
    if view=="multi":
        records.sort(key=lambda r:(-len(r["ids"]),-r["volume_m3"],r["ids"]))
    need(offset==0 or offset<len(records), "起始位置超出当前表格。")
    items=[{k:v for k,v in r.items() if k not in ("rings","mesh")} for r in records[offset:offset+limit]]
    out={k:v for k,v in data.items() if k not in ("rows","contacts","overlaps")}
    return dict(out,view=view,offset=offset,node=node,airway_id=airway_id,items=items,count=len(records),
                next_offset=offset+limit if offset+limit<len(records) else None)
