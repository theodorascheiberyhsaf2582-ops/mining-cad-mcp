"""Traceable block accounting and level-loaded production scenarios for design v2."""
from __future__ import annotations

import csv
import json
import math
import unicodedata
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path


_BLOCK = "id x y z dx dy dz material grade_pct density category".split()
_PROD = "ore_per_year_t recovery dilution workdays cutoff_pct categories order".split()
_ECON = "price_yuan_t cost_yuan_t waste_yuan_t fixed_yuan_y capex_yuan".split()
_MASS = "ore_t contained_t waste_t excluded_t".split()
_ZERO = F(0)


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _record(value, name, fields=None, optional=()):
    _require(isinstance(value, dict), f"{name} 应为对象")
    if fields is not None:
        missing = [key for key in fields if key not in value]
        extra = [key for key in value if key not in fields and key not in optional]
        _require(not missing, f"{name} 缺少字段 {missing}")
        _require(not extra, f"{name} 未约定字段 {extra}，请复核单位与来源")
    return value


def _list(value, name):
    _require(isinstance(value, list) and value, f"{name} 应为非空数组")
    return value


def _text(value, name, empty=False):
    _require(isinstance(value, str) and (empty or value) and value == value.strip()
             and value.isprintable(), f"{name} 需为有效文本，检查空值、空格和控制字符")
    return value


def _distinct(values, name):
    items = [_text(item, f"{name}[{i}]") for i, item in enumerate(_list(values, name))]
    _require(len(set(items)) == len(items), f"{name} 存在重复值")
    return items


def _integer(value, name):
    _require(type(value) is int and value > 0, f"{name} 需为正整数")
    return value


def _float(value, name):
    try:
        x = float(value)
    except OverflowError:
        raise ValueError(f"{name} 超出数值范围") from None
    _require(math.isfinite(x) and (x or not value), f"{name} 非有限或超出数值精度")
    return x


def _num(obj, key, name, *, positive=False, nonnegative=False, limit=None):
    value = obj.get(key)
    field = f"{name}.{key}"
    _require(type(value) in (int, float), f"{field} 缺失或非数值")
    _float(value, field)
    q = F(str(value))
    if positive:
        _require(q > 0, f"{field} 应大于零")
    if nonnegative:
        _require(q >= 0, f"{field} 不应为负")
    if limit is not None:
        _require(q <= limit, f"{field} 不应大于 {limit}")
    return q


def _parameters(spec, warnings):
    _record(spec, "spec")
    _require(spec.get("schema") == "3dmine-design/2", "设计输入 schema 不匹配")
    mode = spec.get("mode")
    _require(mode in ("open", "underground"), "缺少明确的 mode")
    if mode == "underground" and isinstance(spec.get("open"), dict) and set(spec["open"]) == {"terrain"}:
        warnings.append("地下项目附带地表资料，当前仅存档。未按地表切割采场或校验开拓标高。")
    else:
        _require(("open" in spec) != ("underground" in spec), "开采模式混用或缺少几何")
    model = _record(spec.get(mode), mode)
    p = _record(spec.get("production"), "production", _PROD)
    order = _distinct(p["order"], "production.order")
    categories = set(_distinct(p["categories"], "production.categories"))
    if mode == "open":
        n = _integer(model.get("benches"), "open.benches")
        for g in order:
            s = g[1:]
            _require(s.isascii() and s.isdigit() and len(s) <= len(str(n)) + 1
                     and 1 <= int(s) <= n and g == f"B{int(s):02d}",
                     f"production.order 中的 {g} 不是有效台阶")
    else:
        stopes = _list(model.get("stopes"), "underground.stopes")
        names = set(_distinct([_record(v, "stope").get("id") for v in stopes], "stopes.id"))
        for g in order:
            _require(g in names, f"production.order 中的 {g} 无对应采场")
    capacity = _num(p, "ore_per_year_t", "production", positive=True)
    days = _integer(p["workdays"], "production.workdays")
    _require(days <= 366, "production.workdays 超过全年日数")
    recovery = _num(p, "recovery", "production", positive=True, limit=1)
    dilution = _num(p, "dilution", "production", nonnegative=True)
    _require(dilution < 1, "production.dilution 须小于 1")
    cutoff = _num(p, "cutoff_pct", "production", nonnegative=True, limit=100)
    if dilution:
        warnings.append("贫化按所列废石块以外的零品位物料混入，未从明确废石中扣减。"
                        "混入源须核实，若与废石块重合应先消除重复，不能据此推算总采剥量。")
    e = _record(spec.get("economics", {}), "economics", [], _ECON)
    costs = {key: _num(e, key, "economics", nonnegative=True) for key in e}
    missing = [key for key in _ECON if key not in costs]
    if missing:
        warnings.append("经济参数缺少 " + "、".join(missing) + "，未估算经济指标。")
    else:
        warnings.append("按混合矿当年全部销售、明确废石单独计费、每个生产年全额固定费试算。"
                        "未计税费、折现等，收支差额仅供方案比较。")
    return order, categories, cutoff, capacity, days, recovery, dilution, costs, missing


def _selection(selection, order):
    groups = set(order)
    result = {}
    for i, row in enumerate(_list(selection, "selection")):
        name = f"selection[{i}]"
        _record(row, name)
        key = _text(row.get("id"), name + ".id")
        _require(key not in result, f"selection 重复块号 {key}")
        status = row.get("status")
        _require(status in ("inside", "outside", "partial"), f"块 {key} 选入状态无效")
        group = _text(row.get("group"), f"块 {key} group", empty=status != "inside")
        if status == "inside":
            _require(group in groups, f"块 {key} 所在分组 {group} 未列入 production.order")
        result[key] = status, group
    return result


# Disjoint bounding boxes prune entire subtrees. Endpoints use exact decimal
# input values so touching faces at large projected coordinates remain legal.
def _check_boxes(boxes):
    def bounds(items):
        return tuple((min(b[a][0] for b in items), max(b[a][1] for b in items))
                     for a in range(3))

    def tree(items):
        box = bounds(items)
        if len(items) <= 8:
            return box, items, None
        axis = max(range(3), key=lambda a: box[a][1] - box[a][0])
        items.sort(key=lambda b: b[axis])
        mid = len(items) // 2
        return box, None, (tree(items[:mid]), tree(items[mid:]))

    def intersects(a, b):
        return all(a[i][0] < b[i][1] and b[i][0] < a[i][1] for i in range(3))

    def check(a, b):
        if a is b and a[2]:
            left, right = a[2]
            check(left, left)
            check(right, right)
            check(left, right)
        elif intersects(a[0], b[0]):
            if a[2]:
                for child in a[2]:
                    check(child, b)
            elif b[2]:
                for child in b[2]:
                    check(a, child)
            else:
                for i, row in enumerate(a[1]):
                    for other in b[1][i+1:] if a is b else b[1]:
                        if intersects(row, other):
                            raise ValueError(f"块 {row[3]} 与 {other[3]} 三维重叠，复核中心及尺寸")
    root = tree(boxes)
    check(root, root)


def _records(spec, selected, parts, remainder):
    boxes, seen = [], set()
    for i, b in enumerate(_list(spec.get("blocks"), "blocks")):
        name = f"blocks[{i}]"
        _record(b, name, _BLOCK, ("source", "source_id"))
        key = _text(b["id"], name + ".id")
        _require(key not in seen, f"块号重复 {key}")
        seen.add(key)
        if selected is not None:
            _require(key in selected, f"selection 缺少块 {key}")
            status, group = selected[key]
        name = f"块 {key}"
        for field in ("source", "source_id"):
            if field in b:
                _text(b[field], name + "." + field)
        mat = b["material"]
        _require(mat in ("ore", "waste"), f"{name} material 应为 ore 或 waste")
        cat = _text(b["category"], name + ".category")
        density = _num(b, "density", name, positive=True)
        grade = _num(b, "grade_pct", name, nonnegative=True, limit=100)
        volume, box = F(1), []
        for axis in "xyz":
            center = _num(b, axis, name)
            size = _num(b, "d" + axis, name, positive=True)
            lo, hi = center - size / 2, center + size / 2
            _require(_float(lo, name) < _float(hi, name), f"{name} {axis} 坐标精度不足")
            box.append((lo, hi))
            volume *= size
        boxes.append((*box, key))
        if selected is not None:
            yield b, status, group, volume, density, grade
        else:
            yield from _split_block(b, volume, density, grade, parts.get(key, {}), remainder)
    if selected is not None:
        _require(len(seen) == len(selected), f"selection 含未知块 {sorted(selected.keys() - seen)[:5]}")
    else:
        _require(parts.keys() <= seen, f"交量含未知块 {sorted(parts.keys() - seen)[:5]}")
    _check_boxes(boxes)


def _inventory(spec, selected, order, categories, cutoff, warnings, *, parts=None, remainder=None):
    rows, found = [], set()
    graded_waste = set()
    sums = {g: dict.fromkeys(_MASS, _ZERO) for g in order}
    classes = defaultdict(lambda: dict(count=0, volume_m3=_ZERO, tonnes=_ZERO, component_t=_ZERO))
    ledger = defaultdict(F)
    for b, status, group, volume, density, grade in _records(spec, selected, parts, remainder):
        mat, cat = b["material"], b["category"]
        tonnes = volume * density
        component = tonnes * grade / 100
        if mat == "ore":
            found.add(cat)
        if status != "inside":
            bucket = status
        elif mat == "waste":
            bucket = "waste"
            if grade > 0:
                graded_waste.add(b["id"])
        elif cat not in categories:
            bucket = "excluded_category"
        elif grade < cutoff:
            bucket = "below_cutoff"
        else:
            bucket = "ore"
        if status == "inside":
            mass = sums[group]
            if bucket == "ore":
                mass["ore_t"] += tonnes
                mass["contained_t"] += component
            elif bucket == "waste":
                mass["waste_t"] += tonnes
            else:
                mass["excluded_t"] += tonnes
        stat = classes[status, mat, cat, bucket]
        stat["count"] += 1
        stat["volume_m3"] += volume
        stat["tonnes"] += tonnes
        stat["component_t"] += component
        ledger["total_t"] += tonnes
        ledger[bucket + "_t"] += tonnes
        rows.append({**{k: b[k] for k in _BLOCK}, "source": b.get("source", ""),
                     "source_id": b.get("source_id", ""), "status": status, "group": group,
                     "category_ok": int(cat in categories), "grade_ok": int(grade >= cutoff),
                     "bucket": bucket, "volume_m3": volume, "tonnes": tonnes, "component_t": component})
    if categories - found:
        warnings.append("所列矿块未出现以下指定类别 " + "、".join(sorted(categories - found)) + "。")
    if ledger["partial_t"]:
        warnings.append("跨界或跨组块按整块单列，未作体积比例分摊，需先切块复核。")
    if ledger["excluded_category_t"] or ledger["below_cutoff_t"]:
        warnings.append("组内未纳入的矿块未计入废石或采出量，其采运去向和费用待核。")
    if graded_waste:
        warnings.append(f"组内 {len(graded_waste)} 个明确废石块的品位大于零，保留原物料分类。"
                        "请复核物料划分，勿把这些块直接当作零品位混入物。")
    class_rows = [dict(status=s, material=m, category=c, bucket=k, **v,
                       grade_pct=v["component_t"] * 100 / v["tonnes"])
                  for (s, m, c, k), v in sorted(classes.items())]
    return rows, sums, class_rows, ledger


def _sum_mass(rows):
    result = dict.fromkeys(_MASS, _ZERO)
    for r in rows:
        for key in _MASS:
            result[key] += r[key]
    return result


def _flow(mass, recovery, dilution):
    ore, component = mass["ore_t"], mass["contained_t"]
    recovered = ore * recovery
    mixed = recovered / (1 - dilution)
    result = dict(**mass, loss_t=ore - recovered, recovered_t=recovered, dilution_t=mixed - recovered,
                  mixed_t=mixed, mixed_contained_t=component * recovery,
                  grade_pct=component * 100 / ore if ore else None,
                  mixed_grade_pct=component * recovery * 100 / mixed if mixed else None)
    _require(0 <= component <= ore and 0 <= recovered <= ore
             and mixed * dilution == result["dilution_t"]
             and mixed == ore - result["loss_t"] + result["dilution_t"]
             and (not ore or result["mixed_grade_pct"] == result["grade_pct"] * (1 - dilution)),
             "原矿、采出量或组分不平衡")
    return result


def _money(flow, costs, years):
    sales = flow["mixed_t"] * costs["price_yuan_t"]
    variable = flow["mixed_t"] * costs["cost_yuan_t"]
    waste = flow["waste_t"] * costs["waste_yuan_t"]
    fixed = costs["fixed_yuan_y"] * years
    return dict(revenue_yuan=sales, variable_cost_yuan=variable, waste_cost_yuan=waste,
                fixed_cost_yuan=fixed, operating_balance_yuan=sales - variable - waste - fixed)


def _geometric_limits(cut, blocks, remainder, recovery, dilution):
    """No blanket tolerance: protect exact loads and independently tiny parts."""
    if (cut.get("schema") != "3dmine-design-cutblocks/2" or
            cut.get("basis") not in ("ideal_pit", "terrain", "stopes") or
            not cut.get("max_check_error_m3", 0) > 0):
        return {}
    partial = {r["id"] for r in remainder if r["used_m3"] and r["remaining_m3"]}
    amounts = {"mixed_t": _ZERO, "freight_t": _ZERO}
    minimum = {}
    for row in blocks:
        category = row["bucket"]
        if category not in ("ore", "waste"):
            continue
        tonnes = row["tonnes"] * (recovery/(1-dilution) if category == "ore" else 1)
        for key in (("mixed_t", "freight_t") if category == "ore" else ("freight_t",)):
            minimum[key] = min(minimum.get(key, tonnes), tonnes)
            if row["id"] in partial:
                amounts[key] += tonnes
    limits = {}
    for key, value in amounts.items():
        if value:
            limit = 4*math.ulp(float(value))
            if minimum[key] > limit:
                limits[key] = limit
    return limits


def dispatch(demand, annual, haul=None, max_years=10000, *, geometric=None):
    """Fill slots from exact mixed and waste tonnes. Keep every positive share."""
    _require(annual > 0 and (haul is None or haul > 0), "年能力须为正")
    rows = []
    mixed = freight = _ZERO
    last = next((key for key in reversed(demand)
                 if demand[key][0] or (haul is not None and demand[key][1])), None)
    tail = None
    final_done = False
    for key, (ore, waste, active) in demand.items():
        if not active:
            continue
        load, left = ore + waste, F(1)
        while left:
            if (not rows or (mixed >= annual and (ore or (haul is None and not final_done)))
                    or (haul is not None and load and freight >= haul)):
                _require(len(rows) < max_years, f"排产超过 {max_years} 年，请复核年能力与单位")
                rows.append([])
                mixed = freight = _ZERO
            piece = left
            if ore:
                piece = min(piece, (annual - mixed) / ore)
            if haul is not None and load:
                piece = min(piece, (haul - freight) / load)
            _require(piece > 0, "分年份额无效")
            # A geometric integral is a double. Resolve only a final split
            # within a few ulps of BOTH the cumulative limit and group fraction.
            # Never discard a separate group, or apply this to exact inputs.
            if geometric and key == last and piece < left:
                n = len(rows)
                extra = mixed + ore*left - annual
                over = freight + load*left - haul if haul is not None else _ZERO
                if (left-piece <= 4*n*F(math.ulp(1.))
                        and extra <= min(geometric.get("mixed_t", 0.), 4*math.ulp(float(n*annual)))
                        and (haul is None or over <= min(geometric.get("freight_t", 0.),
                                                         4*math.ulp(float(n*haul))))):
                    tail = dict(group=key, year=n, share=float(left-piece),
                                mixed_t=float(ore*(left-piece)), waste_t=float(waste*(left-piece)),
                                mixed_excess_t=float(max(extra, 0)), freight_excess_t=float(max(over, 0)))
                    piece = left
            rows[-1].append((key, piece))
            mixed += ore*piece
            freight += load*piece
            left -= piece
            if left:
                _require(mixed == annual or freight == haul, "年度能力分摊未闭合")
        if key == last:
            final_done = True
    return rows, tail


def tail_note(tail, costs, label):
    text = (f"{label}有几何数值尾差，第 {tail['year']} 年将末组 {tail['group']} 的"
            f"混矿 {tail['mixed_t']:.9g} t、废石 {tail['waste_t']:.9g} t 留在当年，总量未扣减。")
    if costs and "fixed_yuan_y" in costs:
        text += f"若另计一年，固定费增加 {float(costs['fixed_yuan_y']):,.2f} 元。"
    return text + "请回查交量精度和整年费用后再比选。"


def _schedule(sums, ledger, capacity, days, recovery, dilution, costs, missing, warnings, *, split=False, geometric=None):
    def flow(mass):
        return _flow(mass, recovery, dilution)

    total = flow(_sum_mass(sums.values()))
    _require(total["ore_t"] > 0, "无纳入矿石，请复核几何、类别和边界品位")
    _require(total["ore_t"] == ledger["ore_t"] and total["waste_t"] == ledger["waste_t"]
             and total["excluded_t"] == ledger["excluded_category_t"] + ledger["below_cutoff_t"]
             and total["ore_t"] + total["waste_t"] + total["excluded_t"] +
             ledger["outside_t"] + ledger["partial_t"] == ledger["total_t"], "块量分类不平衡")
    life = total["mixed_t"] / capacity
    demand = {key: (mass["ore_t"] * recovery / (1-dilution), mass["waste_t"], any(mass.values()))
              for key, mass in sums.items()}
    plan, tail = dispatch(demand, capacity, geometric=geometric)
    years = len(plan)
    metrics = dict(**total, life_y=life, years=years, mixed_t_per_day=capacity / days,
                   strip_ratio_t_t=total["waste_t"] / total["ore_t"],
                   total_t=ledger["total_t"], outside_t=ledger["outside_t"],
                   partial_t=ledger["partial_t"], below_cutoff_t=ledger["below_cutoff_t"],
                   excluded_category_t=ledger["excluded_category_t"], economics_complete=not missing,
                   economics_missing=missing)
    if not missing:
        metrics.update(_money(total, costs, years), capex_yuan=costs["capex_yuan"])
        metrics["balance_after_capex_yuan"] = metrics["operating_balance_yuan"] - costs["capex_yuan"]

    if tail:
        metrics.update(numeric_tail=tail, strict_years=math.ceil(life))
        warnings.append(tail_note(tail, costs, "原安排"))
    groups, allocations, annual = [], [], []
    by_year = defaultdict(list)
    shares = defaultdict(list)
    for year, entries in enumerate(plan, 1):
        for key, share in entries:
            shares[key].append((year, share))
    for i, (group, mass) in enumerate(sums.items(), 1):
        full = flow(mass)
        groups.append(dict(sequence=i, group=group, **full))
        if not any(mass.values()):
            empty = "无交量" if split else "无整块入选"
            warnings.append(f"分组 {group} {empty}，未安排产量。")
            continue
        parts = []
        for year, ratio in shares[group]:
            share = flow({key: v * ratio for key, v in mass.items()})
            row = dict(year=year, group=group, share=ratio, **share)
            by_year[year].append(row)
            parts.append(row)
            allocations.append(row)
        _require(_sum_mass(parts) == mass, f"分组 {group} 分摊不平衡")

    remaining = total["mixed_t"]
    for year in range(1, years + 1):
        parts = by_year[year]
        row = flow(_sum_mass(parts))
        mixed = row["mixed_t"]
        expected = remaining if tail and year == years else min(capacity, remaining)
        _require(mixed == expected and mixed > 0, f"第 {year} 年产量不平衡")
        remaining -= mixed
        row.update(equivalent_days=days * mixed / capacity,
                   utilization=mixed / capacity, remaining_mixed_t=remaining)
        if not missing:
            row.update(_money(row, costs, 1))
        annual.append(dict(year=year, groups=[p["group"] for p in parts], **row))
    check = [k for k in total if not k.endswith("_pct")]
    if not missing:
        check.extend(_money(total, costs, years))
    for key in check:
        _require(sum(r[key] for r in annual) == metrics[key], f"年度合计 {key} 不平衡")
    _require(remaining == 0, "累计产量与可供量不符")
    return metrics, groups, allocations, annual


def _output_row(row):
    return {key: _float(v, key) if isinstance(v, F) else v for key, v in row.items()}


def _cell(value):
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and unicodedata.normalize("NFKC", value).startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def build(spec: dict, selection: list, out: Path) -> dict:
    """Validate an original design spec and the matching geometry selection."""
    warnings = [
        "仅统计提供的整块。未覆盖空间的岩矿、废石量未知，未证明块模型完整性或资源可采性。",
        "品位按同一组分的质量百分数折算，损失品位取入选原矿品位，未推算选矿回收或产品量。",
        "年计划依输入顺序连续分组，各组按混合矿占比分摊原矿、组分、废石和排除量。"
        "无混矿组归下一个可用生产年，末尾归末年。排除量仅用于对账。",
        "未校核分期开拓、采序、剥离能力或达产安排。服务年限仅为等效满产年。"
    ]
    order, categories, cutoff, capacity, days, recovery, dilution, costs, missing = _parameters(spec, warnings)
    selected = _selection(selection, order)
    blocks, sums, classes, ledger = _inventory(spec, selected, order, categories, cutoff, warnings)
    metrics, groups, allocation, schedule = _schedule(
        sums, ledger, capacity, days, recovery, dilution, costs, missing, warnings)
    if spec["mode"] == "underground":
        warnings.append("地下仅按采场选块，未扣除巷道交叠。废矿质量比仅为所列块比值。")
    tables = {"blocks.csv": blocks, "categories.csv": classes, "groups.csv": groups,
              "allocation.csv": allocation, "schedule.csv": schedule}
    return _write(spec, out, metrics, warnings, tables)


def _write(spec, out, metrics, warnings, tables, *, geometric=None):
    schedule = tables["schedule.csv"]
    # The CSV is a display and exchange table. A rounded group total can lose
    # an explicit small remainder, so retain the exact ratios for replanning.
    exact = {row["group"]: [str(row["mixed_t"]), str(row["waste_t"])]
             for row in tables["groups.csv"]}
    for rows in tables.values():
        for i, item in enumerate(rows):
            rows[i] = _output_row(item)
    result = dict(metrics=_output_row(metrics), warnings=warnings, files=[*tables, "calc.json"],
                  schedule=schedule, mode=spec["mode"], production=spec["production"],
                  economics=spec.get("economics", {}))
    if "coverage.csv" in tables:
        result["dispatch"] = dict(geometric=geometric, mixed_waste_t=exact)
    payload = json.dumps(result, allow_nan=False, indent=2, ensure_ascii=False) + "\n"
    out = Path(out)
    _require(not out.exists(), f"输出目录已存在 {out}")
    out.mkdir(parents=True)
    for filename, rows in tables.items():
        with (out / filename).open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            keys = list(rows[0])
            writer.writerow(keys)
            writer.writerows([_cell(row[k]) for k in keys] for row in rows)
    (out / "calc.json").write_text(payload, encoding="utf-8")
    return result


def _tolerance(ref):
    """Same volume tolerance as design_cutblocks, including very small targets."""
    return max(ref / 10**8, min(F(1, 10**8), ref / 10**5))


def _split_block(b, volume, density, grade, portions, remainder):
    key = b["id"]
    raw = sum(portions.values(), _ZERO)
    excess = max(_ZERO, raw - volume)
    _require(excess <= _tolerance(volume), f"块 {key} 的累计交量超过原块体积")
    # Keep all source measurements. Absorb only a positive rounding excess
    # in one largest part. Ties resolve by group ID, independent of CSV order.
    largest = max(portions, key=lambda g: (portions[g], g)) if excess else None
    for group, original in portions.items():
        used = original - excess if group == largest else original
        _require(used > 0, f"块 {key} 舍入调整后体积异常")
        yield b, "inside", group, used, density, grade
    used = raw - excess
    left = volume - used
    remainder.append(dict(**{k: b[k] for k in _BLOCK}, source=b.get("source", ""),
                          source_id=b.get("source_id", ""), part_count=len(portions),
                          original_m3=volume, original_t=volume * density, raw_m3=raw,
                          rounding_excess_m3=excess, used_m3=used, used_t=used * density,
                          remaining_m3=left, remaining_t=left * density))
    if left:
        yield b, "outside", "", left, density, grade


def _summary(entry, name, measured, *, subgroups_ok=None):
    target = _num(entry, "target_m3", name, nonnegative=True)
    total = _num(entry, "total_m3", name, nonnegative=True)
    gap = _num(entry, "gap_m3", name)
    tol = _tolerance(target)
    _require(total <= target + tol and measured <= target + tol,
             f"{name} 交量超过目标体积")
    _require(abs(measured - total) <= _tolerance(max(total, measured)),
             f"{name} 交量明细与合计不符")
    _require(abs(target - total - gap) <= max(target, total) / 10**12,
             f"{name} 目标、交量与缺口不平衡")
    complete = abs(gap) <= tol
    if subgroups_ok is not None:
        complete = complete and target > 0 and subgroups_ok
    _require(entry.get("coverage_complete") is complete, f"{name} 覆盖标识与体积不符")
    return dict(target_m3=target, raw_total_m3=total, raw_gap_m3=gap, coverage_complete=complete)


def _cut_inputs(spec, cut, order, warnings):
    _record(cut, "cut_result")
    if "schema" in cut:
        _require(cut["schema"] == "3dmine-design-cutblocks/2", "交量输入 schema 不匹配")
    for key in ("warnings", "files"):
        _require(isinstance(cut.get(key), list), f"cut_result.{key} 应为数组")
        for item in cut[key]:
            _text(item, f"cut_result.{key}")
            if key == "warnings":
                warnings.append(item)
    names = set(order)
    parts, totals = defaultdict(dict), defaultdict(F)
    for i, raw in enumerate(_list(cut.get("parts"), "cut_result.parts")):
        label = f"parts[{i}]"
        p = _record(raw, label, ("id", "group", "volume_m3"))
        key = _text(p["id"], label + ".id")
        group = _text(p["group"], label + ".group")
        _require(group in names, f"块 {key} 的交量组 {group} 未列入 production.order")
        _require(group not in parts[key], f"块 {key} 与分组 {group} 的交量记录重复")
        value = _num(p, "volume_m3", label, positive=True)
        parts[key][group] = value
        totals[group] += value

    summaries = {}
    for raw in _list(cut.get("groups"), "cut_result.groups"):
        row = _record(raw, "交量分组")
        g = _text(row.get("group"), "交量分组 group")
        _require(g not in summaries, f"交量汇总组 {g} 重复")
        summaries[g] = _summary(row, f"分组 {g}", totals[g])
    if spec["mode"] == "open":
        count = spec["open"]["benches"]
        _require(len(summaries) == count and all(f"B{i:02d}" in summaries for i in range(1, count+1)),
                 "交量分组与台阶不符")
    else:
        _require(set(summaries) == {s["id"] for s in spec["underground"]["stopes"]},
                 "交量分组与采场不符")
    whole = _summary(cut, "总体", sum(totals.values(), _ZERO),
                     subgroups_ok=all(v["coverage_complete"] for v in summaries.values()))
    for key in ("target_m3", "raw_total_m3"):
        _require(abs(whole[key] - sum(v[key] for v in summaries.values())) <= _tolerance(whole[key]),
                 f"分组与总体 {key} 不符")
    return parts, summaries, whole


def _volume_totals(summary, volumes):
    total = sum(volumes.values(), _ZERO)
    target = summary["target_m3"]
    gap = target - total
    _require(gap >= -_tolerance(target), "计量体积超过几何目标体积")
    return dict(**summary, **volumes, total_m3=total, gap_m3=gap,
                measured_complete=abs(gap) <= _tolerance(target))


def build_parts(spec: dict, cut_result: dict, out: Path) -> dict:
    """Account for supplied positive block/geometry intersections once each."""
    warnings = [
        "按原块与各组的交量核算，假定块内密度、品位均匀。覆盖判据仅检查几何体积。",
        "按入选原矿同品位损失，混入物零品位，未计选矿回收与产品量。",
        "按给定顺序和各组混矿份额分年，无混矿组归下一可用生产年，末尾归末年。"
        "未校核采序、开拓、剥离能力或达产安排。排除量仅用于对账。"
    ]
    order, categories, cutoff, capacity, days, recovery, dilution, costs, missing = _parameters(spec, warnings)
    parts, summaries, whole = _cut_inputs(spec, cut_result, order, warnings)
    remainder = []
    rows, sums, classes, ledger = _inventory(
        spec, None, order, categories, cutoff, warnings, parts=parts, remainder=remainder)
    blocks = [r for r in rows if r["status"] == "inside"]
    volumes = {g: dict.fromkeys(("ore_m3", "waste_m3", "excluded_m3"), _ZERO) for g in summaries}
    for row in blocks:
        group, bucket = row["group"], row["bucket"]
        raw = parts[row["id"]][group]
        row.update(raw_volume_m3=raw, rounding_excess_m3=raw - row["volume_m3"])
        item = bucket if bucket in ("ore", "waste") else "excluded"
        volumes[group][item + "_m3"] += row["volume_m3"]
    by_group = {g: _volume_totals(summaries[g], v) for g, v in volumes.items()}
    totals = _volume_totals(whole, {k: sum(v[k] for v in volumes.values()) for k in volumes[order[0]]})
    totals["measured_complete"] = totals["measured_complete"] and all(
        v["measured_complete"] for v in by_group.values())
    for key in ("original_m3", "remaining_m3", "rounding_excess_m3"):
        totals[key] = sum(r[key] for r in remainder)
    _require(totals["original_m3"] == totals["remaining_m3"] + totals["total_m3"]
             and sum(r["original_t"] for r in remainder) == ledger["total_t"]
             and sum(r["remaining_t"] for r in remainder) == ledger["outside_t"],
             "原块、交量与余量不平衡")
    if totals["rounding_excess_m3"]:
        warnings.append("个别交量和在容差内略超原块，已从该块最大交量中扣回微差。详见余量表。")
    if not totals["coverage_complete"] or not totals["measured_complete"]:
        warnings.append("设计空间覆盖不足，缺口物料及吨位未知。仅核算已有交量，不能据此确定全矿工程量。")
    if spec["mode"] == "underground":
        warnings.append("地下仅按采场交量，未扣除巷道交叠。废矿质量比仅为所列块比值。")
    geometric = _geometric_limits(cut_result, blocks, remainder, recovery, dilution)
    metrics, groups, allocation, schedule = _schedule(
        sums, ledger, capacity, days, recovery, dilution, costs, missing, warnings,
        split=True, geometric=geometric)
    if len(schedule) > 1 and schedule[-1]["utilization"] <= F(1, 10**8):
        warnings.append("末年有极小余量，产能利用率不超过 0.000001%，可能受交量尾差影响。"
                        "已保留余量，请复核服务年限及整年固定费。")
    metrics.update(totals)
    for row in groups:
        row.update(by_group[row["group"]])
    tables = {"blocks.csv": blocks, "remainder.csv": remainder,
              "coverage.csv": [dict(group=g, **v) for g, v in by_group.items()],
              "categories.csv": classes, "groups.csv": groups,
              "allocation.csv": allocation, "schedule.csv": schedule}
    return _write(spec, out, metrics, warnings, tables, geometric=geometric)


