"""Offline 3dmine-drifts/2 -> unsolved educational rectangular Ventsim input.

Pure conversion. No template, file access, boundary conditions or solver.
See references/drift-network.md for the input contract and approximation limits.
"""
from __future__ import annotations

from collections import defaultdict
import math
import re
import unicodedata


# The source generator merges 3-D intersections within 1e-7 m. A length
# measured between two merged nodes can differ from chainage by twice that.
EPS = 1e-7
MIN = 1e-5


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _label(value, field):
    _require(isinstance(value, str) and value and value.strip() == value
             and all(unicodedata.category(c) not in ("Cc", "Cs", "Zl", "Zp") for c in value),
             f"{field} 需要有效的非空文本")
    return value


def _num(value, field, positive=False):
    _require(type(value) in (int, float) and -math.inf < value < math.inf
             and (not positive or value > 0), f"{field} 需要有限{'正' if positive else ''}数")
    try:
        return float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} 超出浮点范围") from exc


def _integer(value, field):
    _require(type(value) is int and value > 0, f"{field} 需要正整数")
    return value


def _point(value, count, field):
    _require(isinstance(value, list) and len(value) == count, f"{field} 点维数错误")
    coords = [_num(x, field) for x in value]
    _require(max(map(abs, coords)) <= 1e8, f"{field} 坐标超出源格式范围")
    return coords


def _check(actual, expected, label, tol=1e-10):
    _require(math.isclose(_num(actual, label), expected, abs_tol=tol, rel_tol=1e-13),
             f"{label} 不一致，记录 {actual}，复算 {expected}")


def _rows(value, field):
    _require(isinstance(value, list) and value and all(isinstance(v, dict) for v in value),
             f"{field} 应为非空对象数组")
    return value


def _index(rows, field, key="id", numeric=False):
    result = {}
    for row in _rows(rows, field):
        ident = (_integer if numeric else _label)(row.get(key), f"{field}.{key}")
        _require(ident not in result, f"{field} 编号重复 {ident}")
        result[ident] = row
    return result


def _edges(points):
    return zip(points, points[1:] + points[:1])


def _cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def _area(points):
    return math.fsum(_cross(points[0], a, b) for a, b in _edges(points)) / 2


def _outline(value, name):
    _require(isinstance(value, list) and 3 <= len(value) <= 128, f"{name} 断面顶点数无效")
    return [_point(p, 2, name) for p in value]


def _dimensions(condition, *keys):
    values = [_num(condition.get(k), k) for k in keys]
    _require(all(MIN <= v <= 1e8 for v in values), "断面尺寸超出源格式范围")
    return values


def _shape(condition, raw):
    """Reconstruct original contour and validate the stored chordal mesh."""
    name = condition["id"]
    kind = _label(condition.get("shape"), name+".shape")
    _require(kind == raw.get("shape") and kind in {"rectangle", "polygon", "three_center"},
             f"{name} 断面类型不一致或不支持")
    source = _label(condition.get("source"), name+".source")
    _require(source == raw.get("source"), f"{name} 断面来源不一致")
    points = _outline(raw.get("points"), name)
    arcs = []
    extra_area = sagitta = 0.
    if kind == "polygon":
        expected = _outline(condition.get("points"), name)
        if _area(expected) < 0:
            expected = expected[:1] + expected[:0:-1]
    elif kind == "rectangle":
        w, h = _dimensions(condition, "width", "height")
        expected = [[-w/2, 0], [w/2, 0], [w/2, h], [-w/2, h]]
    else:
        w, spring, rise, r = _dimensions(condition, "width", "spring_height", "rise", "side_radius")
        n = _integer(condition.get("segments_per_arc"), name+".segments_per_arc")
        a = w/2
        _require(n <= 40 and r+MIN <= rise and rise+MIN <= a, f"{name} 三心拱尺寸或分段无效")
        crown = r + ((a-r)**2 + (rise-r)**2)/(2*(rise-r))
        theta = math.atan2(crown-rise, a-r)
        expected = [[-a, 0], [a, 0], [a, spring]]
        for u, v, radius, start, end in (
            (a-r, spring, r, 0., theta),
            (0., spring+rise-crown, crown, theta, math.pi-theta),
            (r-a, spring, r, math.pi-theta, math.pi),
        ):
            arcs.append(dict(u_m=u, v_m=v, radius_m=radius, start_rad=start, end_rad=end))
            step = (end-start)/n
            sagitta = max(sagitta, 2*radius*math.sin(step/4)**2)
            extra_area += n*radius**2*(step-math.sin(step))/2
            for j in range(1, n+1):
                t = start+j*step
                expected.append([u+radius*math.cos(t), v+radius*math.sin(t)])
        expected[-1] = [-a, spring]
    _require(len(points) == len(expected) and
             all(math.dist(p, q) <= 1e-9 for p, q in zip(points, expected)),
             f"{name} 断面顶点与条件不一致")
    _require(isinstance(raw.get("arcs"), list) and len(raw["arcs"]) == len(arcs),
             f"{name} 圆弧数不一致")
    for record, arc in zip(raw["arcs"], arcs):
        _require(isinstance(record, dict), f"{name} 圆弧记录无效")
        for key, value in arc.items():
            _check(record.get(key), value, f"{name} 圆弧 {key}")

    # A strict convex polygon has every nonincident vertex on the left of
    # each oriented edge. This also excludes self-crossing star polygons.
    for i, (a, b) in enumerate(_edges(points)):
        length = math.dist(a, b)
        _require(length >= MIN and _cross(a, b, points[(i+2) % len(points)]) > EPS*length and all(
            _cross(a, b, p) > 0 for j, p in enumerate(points) if j not in (i, (i+1) % len(points))
        ), f"{name} 轮廓退化或非严格凸")
    x, y = zip(*points)
    width, mesh_height = max(x)-min(x), max(y)-min(y)
    height = spring+rise if arcs else mesh_height
    mesh_area = _area(points)
    mesh_perimeter = math.fsum(math.dist(a, b) for a, b in _edges(points))
    area = mesh_area+extra_area
    perimeter = (w+2*spring+math.fsum(t["radius_m"]*(t["end_rad"]-t["start_rad"]) for t in arcs)
                 if arcs else mesh_perimeter)
    checks = dict(width_m=width, height_m=height, mesh_height_m=mesh_height,
                  mesh_area_m2=mesh_area, true_area_m2=area, max_sagitta_m=sagitta)
    for key, value in checks.items():
        _check(raw.get(key), value, f"{name}.{key}")
    _require(area > EPS**2 and perimeter > 0, f"{name} 面积或周长退化")
    return dict(id=name, shape=kind, source=source, points=points, arcs=arcs, **checks,
                area_m2=area, perimeter_m=perimeter, mesh_perimeter_m=mesh_perimeter,
                mesh_area_error_m2=mesh_area-area, mesh_perimeter_error_m=mesh_perimeter-perimeter)


def _rectangle(p, policy, review, warnings):
    """Return a geometric and k mapping, only under an explicit policy."""
    name, shape = p["id"], p["shape"]
    w, h = p["width_m"], p["height_m"]
    area, perimeter = p["area_m2"], p["perimeter_m"]
    if shape == "rectangle":
        policy = "exact"
    elif policy == "exact":
        review.append(f"{name} 为 {shape}，默认不得按矩形生成。")
        return None
    elif policy == "area_perimeter":
        # Solve t² - P*t/2 + A = 0. Use A/larger for the small root.
        disc = perimeter**2 - 16*area
        if disc < -8*math.ulp(perimeter**2):
            review.append(f"{name} 的 P²−16A={disc:.9g} m² 小于零，无等面积、等周长矩形。")
            return None
        longer = (perimeter+math.sqrt(max(0., disc)))/4
        shorter = area/longer
        w, h = (longer, shorter) if w >= h else (shorter, longer)
    else:
        h = area/w
    rect_area, rect_perimeter = w*h, 2*(w+h)
    ratio = perimeter/rect_perimeter if policy == "area_resistance" else 1.
    if shape != "rectangle":
        warnings.append(f"{name} 使用 {policy} 矩形近似，仅供教学。不可据此定型或论证风速、摩擦工况，"
                        "禁止混用原周长、原 k 与矩形周长、等效 k。")
    return dict(policy=policy, approximate=shape != "rectangle", width_m=w, height_m=h,
                area_m2=rect_area, perimeter_m=rect_perimeter, k_multiplier=ratio,
                area_error_m2=rect_area-area, perimeter_error_m=rect_perimeter-perimeter,
                width_error_m=w-p["width_m"], height_error_m=h-p["height_m"])


def _settings(settings, routes, count):
    opts = {} if settings is None else settings
    _require(isinstance(opts, dict), "settings 应为对象")
    fields = {"section_policy", "equivalent_rectangle", "k_kg_m3", "k_by_route", "k_by_id", "source"}
    _require(not (opts.keys()-fields), f"不支持的设置 {sorted(map(str, opts.keys()-fields))}")
    _require("section_policy" not in opts or "equivalent_rectangle" not in opts,
             "section_policy 与 equivalent_rectangle 不可同时使用")
    old = opts.get("equivalent_rectangle", False)
    _require(type(old) is bool, "equivalent_rectangle 必须为布尔值")
    policy = opts.get("section_policy", "area_perimeter" if old else "exact")
    _require(policy in ("exact", "area_perimeter", "area_resistance"), "section_policy 无效")
    source = _label(opts["source"], "settings.source") if "source" in opts else None
    default = _num(opts["k_kg_m3"], "k_kg_m3", True) if "k_kg_m3" in opts else None

    def factors(field, valid):
        values = opts.get(field, {})
        _require(isinstance(values, dict) and values.keys() <= valid, f"{field} 存在未知标识或键类型错误")
        return {k: _num(v, f"{field}.{k}", True) for k, v in values.items()}

    by_route = factors("k_by_route", routes.keys())
    by_id = factors("k_by_id", {str(i) for i in range(1, count+1)})
    return policy, source, default, by_route, by_id


def _coordinates(data):
    rows = _index(data.get("nodes"), "nodes", numeric=True)
    coords = {i: _point(n.get("xyz"), 3, f"节点 {i}") for i, n in rows.items()}
    _require(len(set(map(tuple, coords.values()))) == len(coords), "不同节点共用相同坐标")
    return rows, coords


def _links(data, coords, routes, route_conditions, profiles, review):
    """Check all chainage intervals, including multiple cuts of one segment."""
    segments, links = defaultdict(dict), defaultdict(list)
    for seg in _rows(data.get("segments"), "segments"):
        route = _label(seg.get("route"), "segments.route")
        index = _integer(seg.get("segment"), "segments.segment")
        _require(route in routes and index not in segments[route], f"{route} 段号重复或路线未知")
        segments[route][index] = seg
    _require(routes.keys() == segments.keys(), "路线与分段不对应")
    for link in _rows(data.get("network"), "network"):
        route = _label(link.get("route"), "network.route")
        index = _integer(link.get("segment"), "network.segment")
        _require(route in routes and index in segments[route], f"{route} 网络引用未知分段")
        _num(link.get("from_m"), "network.from_m")
        links[route, index].append(link)
    pairs = set()
    result = []
    for route in sorted(routes, key=lambda x: (x != "ACCESS", x)):
        record, cond = routes[route], route_conditions[route]
        profile = profiles[cond["profile"]]
        _require(record.get("profile") == profile["id"], f"{route} 引用断面不一致")
        _label(cond.get("source"), f"{route}.source")
        anchor = _point(cond.get("anchor"), 2, f"{route}.anchor")
        up = _point(cond.get("up"), 3, f"{route}.up")
        _require(all(_cross(a, b, anchor) >= -EPS*math.dist(a, b) for a, b in _edges(profile["points"])),
                 f"{route} 锚点超出断面")
        _check(record.get("area_m2"), profile["mesh_area_m2"], f"{route} 入网面积")
        contained = record.get("within_boundary") is True
        station, plan, last, last_id = 0., 0., None, None
        for j in range(1, len(segments[route])+1):
            label = f"{route} 第 {j} 段"
            _require(j in segments[route] and (route, j) in links, f"{label} 缺少分段或风路")
            seg = segments[route][j]
            contained &= seg.get("within_boundary") is True
            a, b = [_point(seg.get(key), 3, label+"."+key) for key in ("start", "end")]
            length = math.dist(a, b)
            _require(length >= MIN, f"{label} 长度过短")
            if last is None:
                x, y, z = (q-p for p, q in zip(a, b))
                u, v, w = up
                product = math.hypot(v*z-w*y, w*x-u*z, u*y-v*x)
                _require(math.hypot(*up) > 1e-12 and product > length*math.hypot(*up)*1e-6,
                         f"{label} 首段参考方向不稳定")
            else:
                _require(math.dist(last, a) <= EPS, f"{label} 与前一分段不连续")
            _check(seg.get("normal_area_m2"), profile["mesh_area_m2"], label+" 法面积")
            _check(seg.get("length_m"), length, label+" 三维实长", EPS)
            horizontal = math.dist(a[:2], b[:2])
            plan += horizontal
            if "plan_m" in seg:
                _check(seg["plan_m"], horizontal, label+" 平距", EPS)
            if "dz_m" in seg:
                _check(seg["dz_m"], b[2]-a[2], label+" 高差", EPS)
            _check(seg.get("from_m"), station, label+" 起点里程", EPS)
            _check(seg.get("to_m"), station+length, label+" 终点里程", EPS)
            lower = station
            for link in sorted(links[route, j], key=lambda x: x["from_m"]):
                i1 = _integer(link.get("start_node"), label+".start_node")
                i2 = _integer(link.get("end_node"), label+".end_node")
                _require(i1 in coords and i2 in coords and i1 != i2, f"{label} 节点缺失或自环")
                _require(last_id is None or i1 == last_id, f"{label} 节点链不连续")
                pair = tuple(sorted((i1, i2)))
                _require(pair not in pairs, f"{label} 与其他风路端点重合")
                pairs.add(pair)
                start = _num(link.get("from_m"), label+".from_m")
                end = _num(link.get("to_m"), label+".to_m")
                _require(0 <= start < end and end-start > EPS, f"{label} 里程无效")
                _check(start, lower, label+" 拆分里程", 2*EPS)
                recorded = _num(link.get("length_m"), label+".length_m", True)
                _check(recorded, end-start, label+" 拆分长度", 1e-8)
                measured = math.dist(coords[i1], coords[i2])
                _require(measured > EPS, f"{label} 零长或过短风路")
                _check(recorded, measured, label+" 节点间三维长度", 2*EPS)
                for node, chain in ((i1, start), (i2, end)):
                    t = (chain-station)/length
                    expected = [x+(y-x)*t for x, y in zip(a, b)]
                    _require(math.dist(expected, coords[node]) <= 2*EPS, f"{label} 节点 {node} 偏离对应里程")
                result.append(dict(id=len(result)+1, route=route, segment=j, profile=profile["id"],
                                   shape=profile["shape"], from_m=start, to_m=end,
                                   length_m=measured, source_length_m=recorded,
                                   area_m2=profile["area_m2"], perimeter_m=profile["perimeter_m"],
                                   **{"from": str(i1), "to": str(i2)}))
                lower, last_id = end, i2
            _check(lower, station+length, label+" 拆分终点", 2*EPS)
            last, station = b, station+length
        _check(record.get("length_m"), station, f"{route} 路线实长", 2*EPS)
        if "plan_m" in record:
            _check(record["plan_m"], plan, f"{route} 线路平距", 2*EPS)
        if not contained:
            review.append(f"{route} 的路线或分段未确认在给定平面和标高范围内，须复核边界。")
    return result


def _topology(rows, coords, routes, airways, review, warnings):
    adj, members = defaultdict(set), defaultdict(set)
    for airway in airways:
        a, b = int(airway["from"]), int(airway["to"])
        adj[a].add(b)
        adj[b].add(a)
        members[a].add(airway["route"])
        members[b].add(airway["route"])
    _require(adj.keys() == coords.keys(), "存在未使用节点")
    component = {}
    count = 0
    for root in [int(airways[0]["from"]), *sorted(coords)]:
        if root in component:
            continue
        count += 1
        pending = [root]
        while pending:
            node = pending.pop()
            if node not in component:
                component[node] = count
                pending.extend(adj[node])
    if count != 1:
        review.append(f"轴线网络不连通，共 {count} 个连通分量。")
    cycles = len(airways)-len(rows)+count
    if cycles == 0:
        warnings.append("轴线网络未成环，未提供完整回风通路及通风边界，不可直接解算。")
    nodes = []
    reached = set()
    for number in sorted(coords):
        row = rows[number]
        degree = len(adj[number])
        connected = component[number] == 1
        route_ids = sorted(members[number])
        if connected:
            reached.update(route_ids)
        _require(_integer(row.get("degree"), "degree") == degree and row.get("routes") == route_ids
                 and row.get("reachable") is connected, f"节点 {number} 的度数、路线或可达性不一致")
        x, y, z = coords[number]
        nodes.append(dict(id=str(number), x=x, y=y, z=z, degree=degree, routes=route_ids,
                          reachable=connected, component=component[number]))
    for route, record in routes.items():
        _require(record.get("reachable") is (route in reached), f"{route} 路线可达性不一致")
    return nodes, count, cycles


def _apply_friction(edge, rect, default, by_route, by_id, missing):
    key, route = str(edge["id"]), edge["route"]
    k = by_id.get(key, by_route.get(route, default))
    if k is None:
        missing.append(f"风路 {key}（{route}）缺 k_kg_m3")
        return
    edge["k_kg_m3"] = k
    edge["k_basis"] = "k_by_id" if key in by_id else "k_by_route" if route in by_route else "k_kg_m3"
    if rect is None:
        return
    length = edge["length_m"]
    effective = _num(k*rect["k_multiplier"], "等效 k", True)
    original_r = _num(k*length*edge["perimeter_m"]/edge["area_m2"]**3, "原简化风阻", True)
    rectangle_r = _num(effective*length*rect["perimeter_m"]/rect["area_m2"]**3, "矩形简化风阻", True)
    _require(math.isclose(original_r, rectangle_r, rel_tol=1e-10), f"风路 {key} 简化风阻复核失败")
    edge.update(model_k_kg_m3=effective, reference_r_kg_m7=original_r, model_r_kg_m7=rectangle_r,
                r_error_kg_m7=rectangle_r-original_r)


def _spec(name, nodes, airways):
    branches = []
    for edge in airways:
        rectangle = edge["rectangle"]
        label = f'{edge["route"]} / {edge["segment"]} / {edge["id"]}'
        if rectangle["approximate"]:
            label += " [" + rectangle["policy"] + "]"
        branches.append({"id": edge["id"], "name": label, "from": edge["from"], "to": edge["to"],
                         "width": rectangle["width_m"], "height": rectangle["height_m"],
                         "k": edge["model_k_kg_m3"]})
    return dict(name=name+" · 教学初始模型（未解算）",
                nodes=[{k: n[k] for k in ("id", "x", "y", "z")} for n in nodes], airways=branches)


def convert(data: dict, settings: dict | None = None) -> dict:
    """Return reviewable geometry; only ready_initial carries a build-model spec.

    Invalid records raise ValueError. Missing parameters never imply any k
    or ventilation boundary. The input objects are not modified.
    """
    _require(isinstance(data, dict) and data.get("schema") == "3dmine-drifts/2",
             "需要 3dmine-drifts/2 井巷成果")
    _require(data.get("units") == "m", "仅接受米制井巷成果")
    name, crs, datum = [_label(data.get(key), key) for key in ("name", "crs", "z_datum")]
    conditions = data.get("conditions")
    _require(isinstance(conditions, dict) and conditions.get("schema") == "3dmine-drift-conditions/2",
             "缺少 3dmine-drift-conditions/2 条件")
    for key in ("design_sha256", "conditions_sha256"):
        _require(re.fullmatch("[0-9a-f]{64}", _label(data.get(key), key)), f"{key} 格式不符")
    _require(conditions.get("design_sha256") == data["design_sha256"], "断面条件绑定的设计摘要不一致")
    warnings = ["仅供教学初始建模，按原东、北、高坐标和三维轴线拆分。轴线相接不证明实际贯通。",
                "未设置通风边界和动力，教学模型局部阻力取零，未解算。须另核有效净断面及实际通风条件。"]
    source_warnings = data.get("warnings", [])
    _require(isinstance(source_warnings, list), "warnings 应为数组")
    warnings.extend("井巷原记录：" + _label(w, "warnings") for w in source_warnings)
    review, missing = [], []
    routes = _index(data.get("routes"), "routes", "route")
    bindings = _index(conditions.get("routes"), "conditions.routes")
    profiles = _index(data.get("profiles"), "profiles")
    definitions = _index(conditions.get("profiles"), "conditions.profiles")
    _require("ACCESS" in routes and routes.keys() == bindings.keys(), "主开拓或路线条件不完整")
    used = {_label(c.get("profile"), "route.profile") for c in bindings.values()}
    _require(profiles.keys() == definitions.keys() == used, "断面与条件引用不一致")
    policy, source, default, by_route, by_id = _settings(
        settings, routes, len(_rows(data.get("network"), "network")))
    if source is None:
        missing.append("缺少摩擦系数及断面处理依据 source")
    for key in sorted(profiles):
        p = profiles[key] = _shape(definitions[key], profiles[key])
        p["rectangle"] = _rectangle(p, policy, review, warnings)

    rows, coords = _coordinates(data)
    airways = _links(data, coords, routes, bindings, profiles, review)
    nodes, count, cycles = _topology(rows, coords, routes, airways, review, warnings)
    total = math.fsum(a["length_m"] for a in airways)
    source_total = math.fsum(a["source_length_m"] for a in airways)
    metrics = data.get("metrics")
    _require(isinstance(metrics, dict), "缺少源 metrics")
    _check(metrics.get("length_m"), source_total, "网络总长", 2*EPS)
    _check(metrics.get("length_m"), total, "坐标复算总长", 2*EPS*len(airways))
    if "access_length_m" in metrics:
        _check(metrics["access_length_m"], routes["ACCESS"]["length_m"], "主开拓长度", 2*EPS)
    if "drift_length_m" in metrics:
        drift_length = math.fsum(r["length_m"] for key, r in routes.items() if key != "ACCESS")
        _check(metrics["drift_length_m"], drift_length, "中段巷道总长度", 2*EPS)
    contacts = data.get("contacts", [])
    _require(isinstance(contacts, list) and all(isinstance(c, dict) for c in contacts), "contacts 格式错误")
    if any(c.get("axis") == "shared_run" for c in contacts):
        review.append("原始接触记录存在共线重复里程，须先复核。")
    for edge in airways:
        rect = profiles[edge["profile"]]["rectangle"]
        edge["rectangle"] = dict(rect) if rect is not None else None
        _apply_friction(edge, rect, default, by_route, by_id, missing)
    status = "needs_conditions" if missing else "needs_review" if review else "ready_initial"
    spec = _spec(name, nodes, airways) if status == "ready_initial" else None
    return dict(status=status, spec=spec, name=name, crs=crs, z_datum=datum, units="m",
                design_sha256=data["design_sha256"], conditions_sha256=data["conditions_sha256"],
                section_policy=policy, source=source, warnings=warnings, review=review, missing=missing,
                routes=[dict(route=k, profile=v["profile"], source=v["source"], up=list(v["up"]),
                             anchor=list(v["anchor"]), length_m=routes[k]["length_m"])
                        for k, v in sorted(bindings.items())],
                profiles=[profiles[k] for k in sorted(profiles)], nodes=nodes, airways=airways,
                metrics=dict(total_length_m=total, source_length_m=source_total, cycles=cycles,
                             components=count, nodes=len(nodes), airways=len(airways),
                             ends=[n["id"] for n in nodes if n["degree"] == 1]))
