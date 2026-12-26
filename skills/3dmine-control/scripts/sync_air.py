"""Extend an exact rectangular report model with explicit, separately supplied air conditions."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import math
from types import SimpleNamespace

import air_conditions as F
import mine_link as L
from mine_link import need
import report_chain
import sync_model as M
import sync_scenarios as C
import sync_store as S

LINXI_DESIGN = "058a2ce74160288f55017cbe69dfa70eb8b07fb826d317839ff6836466e02383"
LINXI_GEOMETRY = "5433201ffa50d31b49bba011650fe073c7b0e75410e083fe9fd7b61c5edf0a43"
TYPES = {"physical": "实体井巷", "air": "通风方案"}
SCHEMA = "mine-report-air/1"


def _linxi(base, doc):
    if not (base["teaching"] and base["data"]["design_sha256"] == LINXI_DESIGN and
            doc["geometry_sha256"] == LINXI_GEOMETRY):
        return False
    xyz = {str(i+1): [36542935, 2896000, z] for i, z in enumerate((100, 110, 120, 130, 150))}
    xyz.update({str(i+6): [36542960, 2896000, z] for i, z in enumerate((100, 110, 120, 130))})
    links = {i: (str(6-i), str(5-i)) for i in range(1, 5)}
    links.update({i+4: (str(i), str(i+5)) for i in range(1, 5)})
    ways = M.ways(doc["spec"])
    return (M.xyz(doc["spec"]) == xyz and links.keys() == ways.keys() and
            all((e["from"], e["to"]) == links[i] and (e["width"], e["height"]) == (4, 3)
                for i, e in ways.items()))


def _position(doc):
    positions = set()
    for r in doc["segments"]:
        i = r["airway_id"]
        need(r["shape"] == "rectangle" and not r["equivalent"],
             f"V{i} 不是精确矩形。保留原断面，不将等效通风尺寸转成实体。")
        w, h = r["width_m"] * 500, r["height_m"] * 1000
        for key, y in (("centre", -h/2), ("floor_centre", 0)):
            ref = [[-w, y], [w, y], [w, y+h], [-w, y+h]]
            xy = r["section_xy_mm"]
            if len(xy) == 4 and all(math.dist(p, q) <= 1.e-5 for p, q in zip(ref, xy)):
                positions.add(key)
                break
        else:
            raise ValueError(f"V{i} 的锚点未落在中心或底板中点，不能原样复用。")
    need(len(positions) == 1, "此功能需要各段一致的断面轴线位置。")
    return next(iter(positions))


def _terminals(spec):
    count = Counter(e[k] for e in spec["airways"] for k in ("from", "to"))
    return [dict(id=n, enz_m=p) for n, p in M.xyz(spec).items() if count[n] == 1]


def _overview(tag, base, doc):
    need(base["kind"] == doc["kind"] == "report", "请从报告生成的井巷联用会话开始补充。")
    need(not doc["metrics"]["fixed_branches"], "原模型已有固定风量，不能二次叠加。")
    position = _position(doc)
    # Mitred bends cannot be represented by two independent straight prisms.
    need(all(abs(s["miter_delta_m3"]) < 1.e-7 for s in base["data"]["segments"]) and
         all(abs(j["turn_deg"]) < 1.e-6 for j in base["data"]["joints"]),
         "有斜接端面，不得以独立直棱柱取代。")
    return dict(ok=True, schema=SCHEMA, state="source", source=tag, source_metrics=doc["metrics"],
                crs=doc["crs"], z_datum=doc["z_datum"], axis_position=position, teaching=base["teaching"],
                linxi_ready=position == "centre" and _linxi(base, doc), terminals=_terminals(doc["spec"]),
                production_approval=False, native_solver_verified=False,
                warnings=["新增工程与边界必须另有依据，不从地质报告推定。",
                          "只核对中心线、输入及独立风量。实体交叠、施工条件与原设计待办仍须复核。"])


def template(work, session, revision, *, example=None):
    need(example in (None, "linxi"), "只可导出空表或明确选用林溪教学 B。")
    work = L.folder(work)
    with C._current(work, session, revision) as (seed, base, read, stable):
        tag, doc = read()
        state = _overview(tag, base, doc)
        need(example is None or state["linxi_ready"], "仅原始林溪教学布置可使用内置 B 表。")
        name = "林溪教学B-通风补充条件.docx" if example else "通风补充条件.docx"

        def write(folder):
            target = folder / name
            F.write(target, tag, doc, state["axis_position"], example=bool(example))
            if example:
                F.parse(target.read_bytes(), tag, doc, state["axis_position"])
            stable()
            return [name]
        file, = report_chain.publish(work, "通风条件", write)
        return dict(ok=True, file=file, sha256=L.sha(work / file), source=tag, example=example,
                    message="仅生成填写表。编辑保存后重新预览，不修改原模型。")


def _file(work, file):
    need(isinstance(file, str) and len(file) <= 512, "请提供工作区相对路径中的 Word 补充表。")
    api = L.api()
    p = api.document(work, file, (".docx",))
    need(not p.is_relative_to(S.directory(work, S.ROOT)), "补充表须置于联用会话之外。")
    return F.RS._load(p, 4 * F.RS.MIB)


def _check_axes(spec):
    points = M.xyz(spec)
    checked = []
    for edge in spec["airways"]:
        u, v = edge["from"], edge["to"]
        a, b = points[u], points[v]
        length = math.dist(a, b)
        need(1.e-5 <= length <= 1.e5, f"V{edge['id']} 轴长超限。")
        line = SimpleNamespace(a=a, b=b, length=length, nodes={u, v}, id=edge["id"])
        for other in checked:
            need(len(M.dr.axis_intersection(line, other)) == len(line.nodes & other.nodes),
                 f"V{line.id} 和 V{other.id} 存在重叠或未拆分的交点。请先明确连接关系。")
        checked.append(line)


def _retained(doc, draft):
    rows = {r["airway_id"]: r for r in draft["segments"]}
    for old in doc["segments"]:
        i = old["airway_id"]
        cur = rows[i]
        need(all(cur[k] == old[k] for k in ("start_node", "end_node", "width_m", "height_m", "k_kg_m3"))
             and all(M.same(cur[k], old[k]) for k in ("start_m", "end_m", "u_axis", "v_axis", "prism_m3"))
             and len(old["section_xy_mm"]) == len(cur["section_xy_mm"])
             and all(math.dist(p, q) < 1.e-5 for p, q in zip(old["section_xy_mm"], cur["section_xy_mm"])),
             f"V{i} 的位置、断面或原始参数无法原样保留。")


def _networks(doc, form):
    vent = L.mod("vent_bridge")
    air = deepcopy(doc["spec"])
    received = form.get("surface_elevation_m")
    original = air.get("surface_elevation_m")
    need(original is None or received is None or M.same(original, received),
         "补充条件与原模型地表标高不符，不能覆盖。")
    if received is not None:
        air["surface_elevation_m"] = received
    need(len(air["airways"]) + len(form["ways"]) <= 250, "两部分合计最多 250 段。")
    air["nodes"].extend(form["nodes"])
    up = {str(r["airway_id"]): r["v_axis"] for r in doc["segments"]}
    external = []
    for record in form["ways"]:
        edge = deepcopy(record["edge"])
        i = edge["id"]
        need(str(i) not in up, f"{record['row']} 的风路号 {i} 重复。")
        air["airways"].append(edge)
        up[str(i)] = record["up"]
        if record["role"] == "external":
            external.append(i)
    ways = M.ways(air)
    for item in form["bounds"]:
        i = item["id"]
        need(i in ways and "fixed_flow_m3s" not in ways[i], f"{item['row']} 的固定风量编号未知或重复。")
        ways[i]["fixed_flow_m3s"] = item["fixed_flow_m3s"]
    vent.validate(air, solve=True)
    ends = _terminals(air)
    need(not ends, "还有未闭合端点 " + "、".join(x["id"] for x in ends[:12]))
    _check_axes(air)
    physical = deepcopy(air)
    physical["airways"] = [e for e in physical["airways"] if e["id"] not in external]
    used = set()
    for e in physical["airways"]:
        e.pop("fixed_flow_m3s", None)
        used.update((e["from"], e["to"]))
    physical["nodes"] = [n for n in physical["nodes"] if n["id"] in used]
    vent.validate(physical)
    return dict(physical=physical, air=air), up, sorted(external)


def _inputs(base):
    return M.digest([base["spec"], base["placement"]])


def _pin(base):
    return M.digest({k: v for k, v in base.items() if k not in ("pin", "forked_from")})


def aligned(a, b):
    """Identity is tied to both sealed initial projections, not names or overlapping node numbers."""
    need(all(t.get("report_air") and t["pin"] == _pin(t) for t in (a, b)),
         "补充方案不属于同一封存来源。")
    x, y = a["report_air"], b["report_air"]
    need({x["variant"], y["variant"]} == set(TYPES) and
         {k: v for k, v in x.items() if k != "variant"} == {k: v for k, v in y.items() if k != "variant"}
         and all(_inputs(t) == x["projections"][t["report_air"]["variant"]] for t in (a, b)),
         "补充表、原始会话或版本不同，不可按同一组传递。")
    physical, air = (a, b) if x["variant"] == "physical" else (b, a)
    pw, aw = M.ways(physical["spec"]), M.ways(air["spec"])
    need(set(pw) == set(aw) - set(x["external_ids"]) and
         all(row == {k: v for k, v in aw[i].items() if k != "fixed_flow_m3s"} for i, row in pw.items()),
         "实体与通风版的轴线、方向或原始参数不同。")


def _prepare(state, doc, raw, file):
    tag = state["source"]
    form = F.parse(raw, tag, doc, state["axis_position"])
    specs, up, external = _networks(doc, form)
    components = {}
    projections = {}
    for variant, spec in specs.items():
        name = form["name"] + " · " + TYPES[variant]
        spec["name"] = name
        source = "报告井巷 · " + tag["session"] + " · " + TYPES[variant]
        info = dict(schema="mine-vent-placement/1", units="m", axes="ENZ", crs=doc["crs"],
                    z_datum=doc["z_datum"], axis_position=state["axis_position"], up=[0, 0, 1],
                    up_by_id={str(i): up[str(i)] for i in M.ways(spec)}, source=form["evidence"],
                    teaching=state["teaching"])
        rec = dict(kind="network", name=name, spec=spec, placement=info, teaching=state["teaching"], source=source)
        components[variant] = rec
        projections[variant] = _inputs(rec)
    origin = {k: tag[k] for k in ("session", "no", "revision", "source_sha256")}
    report = dict(schema=SCHEMA, origin=origin, external_ids=external, fixed=form["bounds"],
                  file_sha256=sha256(raw).hexdigest(), form_sha256=M.digest(form), projections=projections,
                  original={str(r["airway_id"]): [r["route"], r["segment"]] for r in doc["segments"]})
    report.update(surface_elevation_m=specs["air"].get("surface_elevation_m"),
                  surface_source=form["surface_source"] or ("原始会话" if "surface_elevation_m" in doc["spec"] else ""))
    state.update(surface_elevation_m=report["surface_elevation_m"], surface_source=report["surface_source"])
    if report["surface_elevation_m"] is None:
        state["warnings"].append("未注明地表标高，初始 VSM 可能沿用模板值。不得视为项目高程，请补充依据再准备 F5。")
    report["family_sha256"] = M.digest(report)
    summaries = {}
    for variant, rec in components.items():
        rec["report_air"] = dict(report, variant=variant)
        rec["pin"] = _pin(rec)
        draft = C._draft(None, rec, rec["spec"])
        _retained(doc, draft)
        rows = draft["segments"]
        info = L.mod("vent_bridge").validate(rec["spec"])
        M.mark_air(rec, rows, info)
        info.update(total_length_m=math.fsum(r["length_m"] for r in rows))
        import sync_quantities as Q
        info["quantity"]=Q.summary_only(draft["quantity"])
        summaries[variant] = info
        if variant == "air":
            need(draft["flow_source"] == "independent" and draft["independent_check"], "独立试算未完成。")
            state.update(independent_check=draft["independent_check"], flow_source="independent",
                         segments=[{k: r[k] for k in ("airway_id", "airway_name", "start_node", "end_node",
                                    "length_m", "role", "k_kg_m3", "width_m", "height_m", "fixed_flow_m3s",
                                    "independent_m3s")} for r in rows])
    state.update(state="ready", name=form["name"], file=file, evidence=form["evidence"], fixed=form["bounds"],
                 projections=summaries, external_ids=external, family_sha256=report["family_sha256"],
                 file_sha256=report["file_sha256"], retained=len(doc["segments"]))
    state["warnings"].extend(["外部支路只用于计算。通风版的图层与装配含示意几何，核对实体长度选实体井巷版。",
                              "独立试算不代表本次执行了原厂 F5。新文件不继承存档风量。"])
    state["preview_sha256"] = M.digest(state)
    return components, form


@contextmanager
def _review(work, session, revision, file, *, writing=False):
    work = L.folder(work)
    with C._current(work, session, revision, writing=writing) as (seed, base, read, stable):
        tag, doc = read()
        state = _overview(tag, base, doc)
        records, form = None, None
        if file is not None:
            records, form = _prepare(state, doc, _file(work, file), file)

        def check():
            stable()
            head = S._record(seed.parent)
            S.source(seed.parent, head)
            S.version(seed.parent, head)
            if file is not None:
                need(state["file_sha256"] == sha256(_file(work, file)).hexdigest(), "补充表已变化，请重新预览。")
            stable()
        if not writing:
            check()
        yield state, records, form, doc, check


def preview(work, session, revision, *, file=None):
    with _review(work, session, revision, file) as (state, *_):
        return state


def fork(work, session, revision, *, file, new_session, preview_sha256, variant):
    need(isinstance(variant, str) and variant in TYPES and file, "请选择实体井巷或通风方案，并指定补充表。")
    need(L.single(new_session).name.casefold() != L.single(session).name.casefold(), "请另取会话名。")
    with _review(work, session, revision, file, writing=True) as (state, records, form, doc, check):
        need(state["preview_sha256"] == preview_sha256, "预览已失效或补充表有变化，请重新预览。")
        base = records[variant]
        spec = base["spec"]
        report = base["report_air"]

        def prepare(dest):
            S.save(dest / "air-input.json", form)
            parent = {k: state["source"][k] for k in ("session", "revision", "no")}
            return dict(base, forked_from=parent), spec, "fork", TYPES[variant]+" · "+form["evidence"], {}

        def verify(fresh):
            check()
            _retained(doc, fresh)
            need(fresh["spec"] == spec and fresh["report_air"] == report and
                 fresh["generation"] != doc["generation"] and
                 fresh["flow_source"] == ("independent" if variant == "air" else "none") and
                 all(not x or fresh["components"][k] for k, x in doc["components"].items()),
                 "派生版本丢失原组件或参数与预览不符。")
            previous = {r["guid"] for r in doc["segments"] if r["guid"]}
            q = {r["airway_id"]: r["independent_m3s"] for r in state["segments"]}
            for r in fresh["segments"]:
                need(r["guid"] not in previous and r["saved_m3s"] is None and
                     (variant != "air" or M.same(r["independent_m3s"], q[r["airway_id"]])),
                     "新文件有复用风路标识、存档风量或试算差异。")
            import sync_quantities as Q
            projected=state["projections"][variant]
            Q.check_balance(projected["quantity"],fresh["metrics"]["quantity"])
            need(all(fresh["metrics"][k] == v for k, v in projected.items() if k!="quantity"),
                 "重建版本与预览中的长度或拓扑不符。")
        return S.new_session(work, new_session, prepare, verify)
