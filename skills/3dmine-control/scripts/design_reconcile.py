"""Reconcile a design study without importing its calculation or scheduling code."""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import design_inputs as inputs  # Same skill, original source locators and unit dictionary only.

MASS = ("ore_t", "contained_t", "waste_t", "excluded_t")
ERRORS = (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError, OSError, csv.Error)
MODEL = {"model_ore_t": "模型原矿", "model_waste_t": "模型废石", "model_grade_pct": "原矿品位"}
FLOW = ("ore_t", "contained_t", "waste_t", "excluded_t", "loss_t", "recovered_t",
        "dilution_t", "mixed_t", "mixed_contained_t", "grade_pct", "mixed_grade_pct")
LABELS = ("入选原矿 t", "含量 t", "废石 t", "未纳入 t", "损失 t", "回收原矿 t",
          "混入 t", "出矿 t", "出矿含量 t", "原品位 %", "出矿品位 %")


def require(test, msg):
    if not test:
        raise ValueError(msg)


def number(value):
    return float(inputs.dec(value))


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-8)


def unique(rows, *fields):
    result = {}
    for row in rows:
        key = tuple(row[f] for f in fields)
        key = key[0] if len(fields) == 1 else key
        require(key not in result, f"重复键 {key}")
        result[key] = row
    return result


def no_dupes(items):
    out = {}
    for k, v in items:
        require(k not in out, f"JSON 重复键 {k}")
        out[k] = v
    return out


def load(path):
    def invalid(value):
        raise ValueError(f"JSON 非有限数 {value}")
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=no_dupes,
                      parse_constant=invalid, parse_float=number, parse_int=lambda n: int(inputs.dec(n)))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f, strict=True)
        require(r.fieldnames and len(set(r.fieldnames)) == len(r.fieldnames), f"{path.name} 无表头或重列")
        for line in r:
            require(None not in line and None not in line.values(), f"{path.name} 第 {r.line_num} 行缺列或多列")
            yield line


def safe(v):
    if isinstance(v, str) and unicodedata.normalize("NFKC", v).lstrip().startswith(("=", "-", "+", "@")):
        return "'" + v
    return v


def grade(mass, component):
    return 100 * component / mass if mass else None


def flow(m, prod):
    ore, component = m["ore_t"], m["contained_t"]
    recovered = ore * prod["recovery"]
    mixed = recovered / (1 - prod["dilution"])
    metal = component * prod["recovery"]
    return dict(m, loss_t=ore-recovered, recovered_t=recovered, dilution_t=mixed-recovered,
                mixed_t=mixed, mixed_contained_t=metal, grade_pct=grade(ore, component),
                mixed_grade_pct=grade(mixed, metal))


class Review:
    def __init__(self, root):
        self.root = root
        self.errors = []
        self.notes = []
        self.refs = {}
        self.data = {"schema": "3dmine-design-reconcile/1", "case": str(root),
                     "errors": self.errors, "review": self.notes, "resource": None}
        self.tables = {
            "矿量变动": [["阶段", "矿量 t", "较前项增减 t", "组分量 t", "品位 %", "口径或来源"]],
            "报告核对": [["指标", "原文换算", "原块复算", "复算减原文", "单位", "原文及定位"]],
            "逐年对账": [["年", "分组", *LABELS, "计划列出矿 t", "列值减复算 t"]],
            "分组复算": [["分组", *LABELS, "目标 m³", "交量 m³", "缺口 m³", "累计份额"]],
            "逐块追溯": [["原块", "原块出处", "类别", "去向", "原矿岩 t", "境界内 t", "境界外 t",
                          "原 m³", "扣回尾差 m³", "品位 %", "密度 t/m³", "组别与采用体积 m³"]],
            "依据定位": [["字段", "文件", "位置", "原值", "单位", "单位位置", "换算", "目标单位", "来源 SHA256"]],
        }

    def attempt(self, name, fn, *args):
        try:
            return fn(*args)
        except ERRORS as exc:
            self.errors.append(f"{name} 无法核对，{exc}")

    def compare(self, where, observed, expected):
        for k, value in expected.items():
            actual = observed.get(k)
            if k not in observed:
                self.errors.append(f"{where} 缺列 {k}")
                continue
            if value is None:
                ok = actual in ("", None)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                try:
                    ok = close(number(actual), value)
                except ERRORS:
                    ok = False
            else:
                ok = actual == value
            if not ok:
                self.errors.append(f"{where} {k} 列值 {actual!r}，应为 {value!r}")

    def table_check(self, name, keys, expected):
        actual = unique(rows(self.root / name), *keys)
        if name == "cut/parts.csv":
            for key, row in list(actual.items()):
                v, check = number(row["积分体积_m3"]), number(row["三维复算_m3"])
                diff = abs(v-check)
                self.compare(f"{name} {key}", row, {"绝对偏差_m3": diff})
                if min(v, check) < 0 or diff > max(1e-8, 1e-8*max(v, check)):
                    self.errors.append(f"{name} {key} 三维复算偏差 {diff} m³")
                elif v == 0 and check > 0:
                    del actual[key]  # Geometry retains a check-only contact, not a positive integral.
        for key in sorted(actual.keys() ^ expected.keys()):
            self.errors.append(f"{name} {'多列记录' if key in actual else '缺记录'} {key}")
        for key in sorted(expected.keys() & actual.keys()):
            self.compare(f"{name} {key}", actual[key], expected[key])

    def trace(self, resource):
        plan = load(self.root / "mapping.json")
        sources = load(self.root / "sources/sources.json")["sources"]
        items = plan["sources"]
        spec, trail, errors, notices = inputs.check_plan(plan, sources, [s["role"] for s in items])
        self.errors.extend(errors)
        self.notes.extend(notices)
        if spec != self.spec:
            self.errors.append("重取的来源值与 design.json 不同，核对 " +
                               "、".join(k for k in sorted(spec.keys() | self.spec.keys())
                                        if spec.get(k) != self.spec.get(k)))
        if load(self.root / "evidence.json") != trail:
            self.errors.append("evidence.json 与按原文定位重取的记录不符")
        self.refs = unique(trail, "field")
        meta = unique(items, "id")
        self.data["sources"] = items
        for r in trail:
            s = meta[r["source"]]
            k = r["field"]
            r["ref"] = f"{s['id']} {s['name']} / {r['loc']}"
            if k.startswith(("basis.model_", "production.")) or k in (
                "name", "basis.component", "basis.grade_basis", "basis.mineral", "site.asof", "site.mix"
            ):
                self.tables["依据定位"].append([k, s["name"], r["loc"], r["raw"], r["unit"], r["unit_loc"],
                                               str(r["value"]), r["target_unit"], s["sha256"]])
        if resource:
            self.attempt("独立地质总量", self.resource, load(resource), items, sources)

    def resource(self, r, items, sources):
        """Human-selected, separately stated ore tonnage in a table, never a guessed total."""
        s, src = next(((a, b) for a, b in zip(items, sources) if a["id"] == r["source"]), ({}, {}))
        require(s.get("role") in ("geo", "combined") and s["sha256"] == r["sha256"], "地质资料角色或摘要不符")
        records = unique(src["records"], "loc")
        v, u = (records[r[k]] for k in ("loc", "unit_loc"))
        require(v["loc"] != u["loc"] and "formula" not in v and "formula" not in u
                and v.get("numeric_format") != "percent", "须用独立数值和单位格，公式缓存或百分数不能作吨位")
        require(not any(t["source"] == s["id"] and t["loc"] == v["loc"] for t in self.refs.values()),
                "地质总量不得借用模型量或其他已绑定单元格")
        unit = inputs.canonical(u["text"])
        require(unit in ("t", "万吨", "万t") and v.get("group") and v["group"] == u.get("group"),
                "限同一表行独立的 t、吨、万t 或万吨单位格")
        tonnes = inputs.cook("basis.model_ore_t", v["text"], unit)
        require(tonnes > 0 and type(r["same_scope"]) is bool, "矿量须大于零，same_scope 须为布尔值")
        for key in ("model_date", "scope", "component", "grade_basis", "reason"):
            require(isinstance(r[key], str) and r[key].strip(), f"须说明 {key}")
        consistent = all(self.basis.get(k) == r[k] for k in ("model_date", "component", "grade_basis"))
        if r["same_scope"] and not consistent:
            self.errors.append("声明地质总量可比，但日期、组分或品位与密度基准不同")
        comparable = consistent and r["same_scope"]
        if not comparable:
            self.notes.append("地质总量与模型统计口径不同，分列且不计算差值。请另附范围、类别与期次调整明细。")
        ref = f"{s['name']} / {v['loc']} {v['text']} {u['text']}，{r['scope']}，{r['reason']}"
        self.data["resource"] = dict(r, tonnes=tonnes, comparable=comparable, ref=ref)
        self.tables["依据定位"].append(["地质资源量", s["name"], v["loc"], v["text"], u["text"], u["loc"],
                                       tonnes, "t", s["sha256"]])

    def audit(self):
        a = load(self.root / "audit.json")
        if a.get("status") != "study" or a.get("errors"):
            self.errors.append("原方案尚未完成或有阻断项，请查 audit.json")
        self.notes.extend(a.get("notices", []))
        if a.get("drilling"):
            m = load(self.root / "drilling/model.json")["metrics"]
            self.notes.append(f"钻孔估值中跨域 {m['partial']} 块，未估 {m['unestimated']} 块。核对未估空间。")

    def model(self):
        self.blocks = unique(self.spec["blocks"], "id")
        require(self.blocks, "没有原块")
        self.vol = {}
        totals = defaultdict(list)
        for k, b in self.blocks.items():
            require(isinstance(k, str) and k.strip() and b["material"] in ("ore", "waste"), f"块号或物料错误 {k}")
            require(all(number(b[f]) > 0 for f in ("dx", "dy", "dz", "density"))
                    and 0 <= number(b["grade_pct"]) <= 100, f"块 {k} 尺寸、密度或品位异常")
            self.vol[k] = b["dx"] * b["dy"] * b["dz"]
            mass = self.vol[k] * b["density"]
            totals[b["material"]].append(mass)
            if b["material"] == "ore":
                totals["contained"].append(mass * b["grade_pct"] / 100)
        ore, waste, component = (math.fsum(totals[t]) for t in ("ore", "waste", "contained"))
        require(ore > 0, "原矿为零")
        self.data["model"] = dict(model_ore_t=ore, model_waste_t=waste, model_grade_pct=grade(ore, component))
        resource = self.data["resource"]
        if not resource:
            self.notes.append("缺独立地质资源量定位。模型原矿总量不能代填全矿地质资源量。请按报告核准适用表行。")
        geo = resource["tonnes"] if resource else None
        comparable = resource and resource["comparable"]
        reference = resource["ref"] if resource else "未绑定独立表格"
        self.tables["矿量变动"].extend([
            ["地质资源量（矿石）", geo, None, None, None, reference],
            ["原块矿石", ore, ore-geo if comparable else None, component, grade(ore, component),
             self.basis.get("model_scope", "范围缺失")]])
        if comparable:
            self.compare("同口径地质总量", {"t": geo}, {"t": ore})
        for field, model in self.data["model"].items():
            e = self.refs.get("basis." + field)
            original = None
            if e:
                original = number(e["value"])
                self.compare(f"原文换算 / {e['ref']}", self.basis, {field: original})
                self.compare(f"原块复算 / {e['ref']}", self.data["model"], {field: original})
            elif field != "model_waste_t" or field in self.basis:
                self.errors.append(f"模型字段 {field} 缺原文定位")
            else:
                self.notes.append("未列模型废石总量，无法对照原块废石")
            self.tables["报告核对"].append([MODEL[field], original, model, model-original if e else None,
                "%" if field.endswith("pct") else "t", f"{e['raw']} {e['unit']} / {e['ref']}" if e else "缺原文"])
        for key in ("model_scope", "component", "grade_basis", "model_date"):
            if not self.basis.get(key):
                self.errors.append("原模型缺少 " + key)
        self.compare("资源采用日期", self.spec["site"], {"asof": self.basis["model_date"]})

    def cuts(self):
        cut = load(self.root / "cut/cutblocks.json")
        self.notes.extend(cut.get("warnings", []))
        if cut.get("coverage_complete") is not True:
            self.errors.append("切块包未确认覆盖，复算仅及已给交量")
        prod = self.prod
        order = prod["order"]
        require(isinstance(order, list) and order and len(set(order)) == len(order), "采序缺项或重复")
        require(isinstance(prod["categories"], list) and prod["categories"] and 0 <= number(prod["cutoff_pct"]) <= 100
                and 0 < number(prod["recovery"]) <= 1 and 0 <= number(prod["dilution"]) < 1
                and number(prod["ore_per_year_t"]) > 0, "类别、品位、回采率、贫化或年产参数不符")
        groups = unique(cut["groups"], "group")
        require(set(groups) == set(order), "采序和切块分组不符")
        parts = defaultdict(dict)
        for (k, g), row in unique(cut["parts"], "id", "group").items():
            require(k in self.blocks and g in groups and number(row["volume_m3"]) > 0, f"交量记录异常 {k}/{g}")
            parts[k][g] = row["volume_m3"]
        self.by_group = {g: dict.fromkeys(MASS, 0.) for g in order}
        raw, used = defaultdict(float), defaultdict(float)
        expected, remain, cut_csv, raw_blocks, raw_groups = {}, {}, {}, {}, {}
        buckets = defaultdict(float)
        for i, (k, b) in enumerate(self.blocks.items()):
            v, density, pct = self.vol[k], b["density"], b["grade_pct"]
            piece = parts[k]
            total = math.fsum(piece.values())
            excess = max(0., total-v)
            require(excess <= max(v*1e-8, min(1e-8, v*1e-5)), f"{k} 累计交量 {total} 超出原块 {v} m³")
            largest = max(piece, key=lambda g: (piece[g], g)) if excess else None
            bucket = ("waste" if b["material"] == "waste" else
                      "excluded_category" if b["category"] not in prod["categories"] else
                      "below_cutoff" if pct < prod["cutoff_pct"] else "ore")
            adopted = {}
            for g, original in piece.items():
                amount = original-excess if g == largest else original
                adopted[g] = amount
                raw[g] += original
                used[g] += amount
                mass = amount * density
                component = mass * pct / 100
                group = self.by_group[g]
                group[bucket + "_t" if bucket in ("waste", "ore") else "excluded_t"] += mass
                if bucket == "ore":
                    group["contained_t"] += component
                buckets[bucket] += mass
                buckets[bucket + "_component"] += component
                csv_key = (safe(k), safe(g))
                cut_csv[csv_key] = {"积分体积_m3": original}
                expected[csv_key] = dict(material=b["material"], category=safe(b["category"]), density=density,
                    grade_pct=pct, volume_m3=amount, raw_volume_m3=original, tonnes=mass, component_t=component,
                    bucket=bucket, rounding_excess_m3=original-amount, **{f:b[f] for f in ("x","y","z","dx","dy","dz")})
            inside = min(total, v)
            outside = v-inside
            buckets["outside_" + b["material"]] += outside * density
            raw_blocks[safe(k)] = {"原体积_m3": v, "交量_m3": total, "未计体积_m3": v-total, "正交量分组数": len(piece)}
            remain[safe(k)] = dict(original_m3=v, original_t=v*density, used_m3=inside, used_t=inside*density,
                                   remaining_m3=outside, remaining_t=outside*density, part_count=len(piece),
                                   raw_m3=total, rounding_excess_m3=excess)
            ref = self.refs.get(f"blocks.{i}.id", {}).get("ref", "缺定位")
            self.tables["逐块追溯"].append([k, ref, b["category"], bucket if inside else "outside",
                    v*density, inside*density, outside*density, v, excess, pct, density,
                    " / ".join(f"{g} {n:.12g}" for g, n in adopted.items())])
        for name, keys, checks in [
                ("cut/parts.csv", ("块号", "分组"), cut_csv),
                ("cut/per_block.csv", ("块号",), raw_blocks),
                ("parts/blocks.csv", ("id", "group"), expected),
                ("parts/remainder.csv", ("id",), remain)]:
            self.attempt(name, self.table_check, name, keys, checks)
        self.data["inventory_t"] = dict(buckets)
        self.group_checks = {}
        for n, g in enumerate(order, 1):
            target = number(groups[g]["target_m3"])
            require(target > 0, f"{g} 目标体积无效")
            self.compare("cut/cutblocks.json " + g, groups[g], dict(total_m3=raw[g], gap_m3=target-raw[g]))
            raw_groups[safe(g)] = {"交量_m3": raw[g], "目标体积_m3": target, "差额_m3": target-raw[g]}
            if abs(target-used[g]) > max(target*1e-8, min(1e-8, target*1e-5)):
                self.errors.append(f"{g} 缺口 {target-used[g]:.9g} m³，不能推算缺口吨位")
            self.group_checks[safe(g)] = dict(sequence=n, target_m3=target, total_m3=used[g], gap_m3=target-used[g],
                                               **flow(self.by_group[g], prod))
        self.compare("cut/cutblocks.json", cut, dict(total_m3=math.fsum(raw.values()),
                     target_m3=math.fsum(number(r["target_m3"]) for r in groups.values())))
        self.attempt("切块分组", self.table_check, "cut/per_group.csv", ("分组",), raw_groups)
        self.attempt("分组", self.table_check, "parts/groups.csv", ("group",), self.group_checks)
        total = flow({f: math.fsum(g[f] for g in self.by_group.values()) for f in MASS}, prod)
        self.data["flow"] = total
        self.compare("矿石去向", {"t": total["ore_t"]+total["excluded_t"]+buckets["outside_ore"]},
                     {"t": self.data["model"]["model_ore_t"]})
        self.compare("废石去向", {"t": total["waste_t"]+buckets["outside_waste"]},
                     {"t": self.data["model"]["model_waste_t"]})
        metal = total["contained_t"]
        before = total["ore_t"] + total["excluded_t"]
        after_cat = total["ore_t"] + buckets["below_cutoff"]
        cat_metal = metal + buckets["below_cutoff_component"]
        inside_metal = cat_metal + buckets["excluded_category_component"]
        self.tables["矿量变动"].extend([
            ["境界或采场内原矿", before, -buckets["outside_ore"], inside_metal, grade(before, inside_metal),
             "原块扣除界外矿石，单列废石不计入"],
            ["按资源类别筛选", after_cat, -buckets["excluded_category"], cat_metal, grade(after_cat, cat_metal),
             "纳入 " + "、".join(prod["categories"])],
            ["入选原矿", total["ore_t"], -buckets["below_cutoff"], metal, total["grade_pct"],
             f"品位不低于 {prod['cutoff_pct']}%"],
            ["可采试算（回收原矿）", total["recovered_t"], -total["loss_t"], total["mixed_contained_t"],
             total["grade_pct"], f"同品位损失，回采率 {prod['recovery']:.6%}"],
            ["混合出矿", total["mixed_t"], total["dilution_t"], total["mixed_contained_t"],
             total["mixed_grade_pct"], f"外部零品位混入物占出矿 {prod['dilution']:.6%}"]])

    def annual(self):
        total, prod = self.data["flow"], self.prod
        capacity = prod["ore_per_year_t"]
        calc = self.attempt("汇总表", load, self.root / "parts/calc.json")
        if calc:
            metrics = calc["metrics"]
            self.compare("parts/calc.json", metrics, total)
            self.compare("parts/calc.json 生产参数", calc["production"], prod)
            ledger = self.data["inventory_t"]
            self.compare("parts/calc.json", metrics,
                dict(outside_t=ledger.get("outside_ore", 0)+ledger.get("outside_waste", 0),
                     total_t=self.data["model"]["model_ore_t"]+self.data["model"]["model_waste_t"],
                     excluded_category_t=ledger.get("excluded_category", 0),
                     below_cutoff_t=ledger.get("below_cutoff", 0)))
        schedule = self.attempt("年度表", lambda: unique(rows(self.root / "parts/schedule.csv"), "year"))
        if schedule:
            amounts = [number(r["mixed_t"]) for r in schedule.values()]
            mixed = math.fsum(amounts)
            component = math.fsum(number(r["mixed_contained_t"]) for r in schedule.values())
            self.data["scheduled_t"] = mixed
            self.tables["矿量变动"].append(["分年计划合计", mixed, mixed-total["mixed_t"], component,
                                           grade(mixed, component), "parts/schedule.csv 各年列值相加"])
            self.compare("分年计划合计", dict(mixed_t=mixed, mixed_contained_t=component),
                         {k: total[k] for k in ("mixed_t", "mixed_contained_t")})
        else:
            self.errors.append("缺年度计划或年度计划无记录")
            schedule = {}
        shares = defaultdict(float)
        by_year = defaultdict(list)
        order = {safe(k): k for k in prod["order"]}
        allocations = unique(rows(self.root / "parts/allocation.csv"), "year", "group")
        require(allocations, "无分摊记录")
        for (year, key), row in allocations.items():
            require(re.fullmatch(r"[1-9][0-9]{0,4}", year) and key in order, f"年份或组别异常 {year}/{key}")
            frac = number(row["share"])
            require(0 < frac <= 1, f"分摊份额异常 {year}/{key}")
            group = order[key]
            portion = {k: value*frac for k, value in self.by_group[group].items()}
            self.compare(f"parts/allocation.csv {year}/{group}", row, flow(portion, prod))
            shares[group] += frac
            by_year[int(year)].append((group, portion))
        for g, mass in self.by_group.items():
            self.compare(f"分摊 {g}", {"share": shares[g]}, {"share": 1. if any(mass.values()) else 0.})
            a = self.group_checks[safe(g)]
            self.tables["分组复算"].append([g, *(a[k] for k in FLOW), a["target_m3"], a["total_m3"],
                                           a["gap_m3"], shares[g]])
        require(sorted(by_year) == list(range(1, len(by_year)+1)), "分摊年份必须从 1 起连续")
        if set(schedule) != {str(y) for y in by_year}:
            self.errors.append("分摊表和年度表年份不一致")
        recorded = unique(calc["schedule"], "year") if calc else {}
        if calc and (set(recorded) != set(by_year) or calc["metrics"]["years"] != len(by_year)):
            self.errors.append("parts/calc.json 年份不一致")
        result, previous = [], 0
        left = total["mixed_t"]
        for y in sorted(by_year):
            groups = [g for g, _ in by_year[y]]
            groups.sort(key=prod["order"].index)
            for g in groups:
                n = prod["order"].index(g)
                require(n >= previous, f"第 {y} 年 {g} 违反生产顺序")
                previous = n
            row = flow({f: math.fsum(p[f] for g, p in by_year[y]) for f in MASS}, prod)
            self.compare(f"第 {y} 年计划能力", row, {"mixed_t": min(capacity, left)})
            require(row["mixed_t"] > 0, f"第 {y} 年出矿为零")
            left -= row["mixed_t"]
            row.update(remaining_mixed_t=left, utilization=row["mixed_t"]/capacity,
                       equivalent_days=prod["workdays"]*row["mixed_t"]/capacity)
            stated = schedule.get(str(y))
            amount = None
            if stated:
                self.compare(f"parts/schedule.csv 第 {y} 年", stated, row)
                require(json.loads(stated["groups"]) == groups, f"年度分组异常 {y}")
                amount = number(stated["mixed_t"])
            if y in recorded:
                self.compare(f"parts/calc.json 第 {y} 年", recorded[y], dict(row, groups=groups))
            self.tables["逐年对账"].append([y, "、".join(groups), *(row[k] for k in FLOW), amount,
                                           amount-row["mixed_t"] if amount is not None else None])
            result.append(dict(row, groups=groups, year=y))
        self.data["years"] = result
        self.compare("逐年复算合计", {k: math.fsum(r[k] for r in result) for k in FLOW[:-2]},
                     {k: total[k] for k in FLOW[:-2]})

    def run(self, resource=None):
        self.spec = load(self.root / "design.json")
        require(self.spec["schema"] == "3dmine-design/2", "只核对第二版方案")
        self.basis = self.spec.get("basis", {})
        self.prod = self.spec.get("production", {})
        self.data.update(name=self.spec["name"], basis=self.basis, production=self.prod)
        self.attempt("原核查", self.audit)
        self.attempt("原文及定位", self.trace, resource)
        self.attempt("原块", self.model)
        if self.data.get("model"):
            self.attempt("切块及分组", self.cuts)
        if self.data.get("flow"):
            self.attempt("年度计划", self.annual)
        if not self.data.get("years"):
            self.errors.append("未完成分年复算，不能判断计划闭合")

    def write(self, out):
        self.data["status"] = "incomplete" if self.errors else "balanced"
        out.mkdir(parents=True, exist_ok=False)
        (out / "reconcile.json").write_text(json.dumps(self.data, ensure_ascii=False, indent=2,
                                                       allow_nan=False), encoding="utf8")
        for name, table in self.tables.items():
            with (out / (name + ".csv")).open("x", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows([safe(v) for v in row] for row in table)
        esc = lambda s: html.escape(str(s))
        def show(value):
            if value is None:
                return "—"
            if isinstance(value, float):
                return f"{value:,.6f}".rstrip("0").rstrip(".") if abs(value) >= 1e-6 else f"{value:.3g}"
            return esc(value)
        status = "差异或缺项，暂缓采用" if self.errors else "已核算的矿量与年度表相符"
        page = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>矿量与年度核对</title><style>
body{margin:3% auto;padding:0 3%;max-width:1350px;font:15px/1.6 system-ui;color:#163347}
h1,h2{line-height:1.25}h2{margin-top:2rem}a{color:#106857}section{overflow:auto}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{white-space:nowrap;padding:7px 11px;border-bottom:1px solid #ccdce0;text-align:right}
td:first-child,th:first-child,td:last-child{text-align:left}th{background:#153f4d;color:white}
td:last-child{white-space:normal;overflow-wrap:anywhere}tr:nth-child(even){background:#edf5f6}
strong{color:#0b6656} .bad{color:#a8321a}li{overflow-wrap:anywhere}
@media print{@page{size:A3 landscape}body{font-size:10pt}section{overflow:visible}td,th{padding:3px}}
</style><body>""",
            f"<h1>{esc(self.data.get('name', self.root.name))} · 矿量与年度核对</h1>",
            f"<strong class='{'bad' if self.errors else ''}'>{status}</strong>",
            "<p>表内显示至多六位小数。差值保留微小尾差，核对容差为绝对 10⁻⁸ 与相对 10⁻⁹ 两者较大值。几何覆盖另按切块容差核对。</p>",
            "<p>范围为原安排。破折号表示未提供、不适用或不可比。按均质块、同品位损失和外部零品位混入计算。"
            "可采试算仅指回收原矿，储量认定、巷道重叠、生产可行性与能力约束调整另核。</p>"]
        if self.errors:
            page += ["<h2 class=bad>差异及缺项</h2><ul>",
                     *(f"<li>{esc(s)}</li>" for s in self.errors), "</ul>"]
        if not self.data["resource"]:
            page.append("<p class=bad>未绑定独立地质资源量。模型合计不能代填该项。</p>")
        elif not self.data["resource"]["comparable"]:
            page.append("<p class=bad>地质总量与原块口径不可比，未求差。</p>")
        for name, table in self.tables.items():
            page.append(f"<h2>{name}</h2><a href='{name}.csv'>下载完整表（{len(table)-1} 行）</a>")
            if len(table) < 2 or name == "逐块追溯":
                continue
            page.append("<section><table>")
            for i, line in enumerate(table[:101]):
                tag = "td" if i else "th"
                page.append("<tr>" + "".join(f"<{tag}>{show(v)}</{tag}>" for v in line) + "</tr>")
            page.append("</table></section>")
            if len(table) > 101:
                page.append("<p>仅显示前 100 行。</p>")
        page += ["<h2>仍须核对</h2><ul>", *(f"<li>{esc(s)}</li>" for s in self.notes),
                 "</ul><a href='reconcile.json'>复算数据与来源清单</a></body></html>"]
        (out / "index.html").write_text("\n".join(page), encoding="utf8")


def main():
    p = argparse.ArgumentParser(description="从原文定位、原块与交量复算矿量及分年计划")
    p.add_argument("--case", type=Path, required=True, help="第二版方案目录")
    p.add_argument("--out", type=Path, required=True, help="包外未存在目录")
    p.add_argument("--resource", type=Path, help="独立地质资源量表行定位 JSON")
    args = p.parse_args()
    try:
        root, out = args.case.resolve(), args.out.resolve()
        require(root.is_dir() and (root / "design.json").is_file(), "找不到方案目录或 design.json")
        require(not out.exists() and not out.is_relative_to(root), "输出须为方案包外新目录")
        require(not args.resource or args.resource.is_file(), "找不到地质资源量定位文件")
        review = Review(root)
        review.attempt("方案", review.run, args.resource)
        review.write(out)
        print(review.data["status"], "差异或缺项", len(review.errors), "待复核", len(review.notes), out / "index.html")
        return int(bool(review.errors))
    except ERRORS as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
