"""饰面石材体积平衡试算。输入约定见 references/stone-balance.md。"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re

UNITS = {"m3": 1, "m³": 1, "万m3": 10000, "万m³": 10000}
HEADER = ("id,material,stone,category,review,volume,unit,area1_m2,area2_m2,"
          "spacing_m,rough,rough_unit,yield_rate,recovery,source").split(",")
CUT_HEADER = "块号,原体积_m3,交量_m3,未计体积_m3,正交量分组数".split(",")
FIELDS = ("cut_m3 resource_m3 geo_rough_m3 excluded_m3 excluded_rough_m3 "
          "included_m3 included_rough_m3 recovered_m3 loss_m3 product_m3 "
          "offcut_m3 waste_m3").split()
SOURCE_FIELDS = "original_resource_m3 original_rough_m3 original_waste_m3 unallocated_m3".split()
NOTICE = "体积条件试算。资源类别、采矿参数及可采性由项目专业人员复核。本表不认定工程储量或安全条件。"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def label(s, at):
    need(isinstance(s, str) and s and s == s.strip() and s.isprintable()
         and s[0] not in "=+-@'", f"{at} 应为非空、无首尾空格的安全文本")
    return s


def keys(obj, req, at, opt=""):
    need(isinstance(obj, dict), f"{at} 须为对象")
    absent = set(req.split()) - obj.keys()
    extra = obj.keys() - set((req + " " + opt).split())
    need(not absent, f"{at} 缺少 {sorted(absent)}")
    need(not extra, f"{at} 有未定义字段 {sorted(extra)}")


def rows(seq, at, empty=False):
    need(isinstance(seq, list) and (seq or empty), f"{at} 须为列表，请检查缺项")
    return seq


def number(v, at, positive=False):
    if isinstance(v, str):
        need(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", v),
             f"{at} 缺值或数字格式错误")
    else:
        need(type(v) in (int, float), f"{at} 须为数值")
    try:
        x = float(v)
    except OverflowError as exc:
        raise ValueError(f"{at} 超出数值范围") from exc
    need(math.isfinite(x) and (x > 0 if positive else x >= 0),
         f"{at} 须为有限{'正' if positive else '非负'}数")
    return x


def fraction(v, at):
    x = number(v, at)
    need(x <= 1, f"{at} 须为 0～1 小数")
    return x


def volume(v, unit, at, positive=False):
    need(isinstance(unit, str) and unit in UNITS, f"{at} 体积单位须为 m³ 或万m³")
    return number(number(v, at, positive) * UNITS[unit], at, positive)


def same(a, b, at):
    need(math.isclose(a, b, rel_tol=1e-8, abs_tol=0),
         f"{at} 不符，给定 {a:.12g}，复算 {b:.12g}")


def load_json(path):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            need(k not in obj, f"{path.name} 重复 JSON 键 {k}")
            obj[k] = v
        return obj

    def finite(x):
        f = float(x)
        need(math.isfinite(f), f"{path.name} 非有限数 {x}")
        return f
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=finite, parse_float=finite)


def csv_rows(path, header):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp, strict=True)
        need(sorted(reader.fieldnames or []) == sorted(header), f"{path.name} 表头应为 {','.join(header)}")
        for r in reader:
            need(None not in r and None not in r.values(), f"{path.name} 第 {reader.line_num} 行列数错误")
            yield r, f"{path.name} 第 {reader.line_num} 行"


def parse_blocks(path, source, included):
    data = {}
    for r, at in csv_rows(path, HEADER):
        block = label(r["id"], at)
        ref = source(r, at)
        at += f" 块 {block} 来源 {ref}"
        need(not re.fullmatch(r"合计|小计|总计|汇总|total|subtotal|grand total", block, re.I),
             f"{at} 汇总行须放在 checks，不能作为原块")
        need(block not in data, f"{at} 重复原块，已见 {data.get(block, {}).get('source')}")
        need(r["material"] in ("ore", "waste"), f"{at} 只收 ore、waste 明细，不收合计")
        ore = r["material"] == "ore"
        stone = label(r["stone"], at)
        area = [r[k] for k in ("area1_m2", "area2_m2", "spacing_m")]
        need(bool(r["volume"]) != any(area), f"{at} 原体积和两断面量须且只能选一种")
        if any(area):
            need(not r["unit"], f"{at} 断面法不填体积单位")
            a, b, d = [number(v, at+" 断面参数") for v in area]
            base = number((a+b)*d/2, at+" 断面体积", True)
        else:
            base = volume(r["volume"], r["unit"], at, True)
        rough = 0.0
        recovery = None
        decision = "waste"
        if ore:
            category = label(r["category"], at+" 类别")
            need(r["review"] in ("reviewed", "pending"), f"{at} 缺少明确审定状态")
            decision = ("pending" if r["review"] == "pending" else
                        "included" if (stone, category) in included else "excluded")
            need(bool(r["rough"]) == bool(r["rough_unit"]), f"{at} 地质荒料量和单位须配套")
            rate = fraction(r["yield_rate"], at+" 荒料率") if r["yield_rate"] else None
            if r["rough"]:
                rough = volume(r["rough"], r["rough_unit"], at)
                need(rough <= base, f"{at} 地质荒料量超过资源量")
                if rate is not None:
                    same(rough, base*rate, at+" 地质荒料量与荒料率")
            else:
                need(rate is not None, f"{at} 缺地质荒料量及荒料率")
                rough = base*rate
            if r["recovery"]:
                recovery = fraction(r["recovery"], at+" 回采率")
        else:
            need(not any(r[k] for k in ("category", "review", "rough", "rough_unit", "yield_rate", "recovery")),
                 f"{at} 废石不能填资源类别、审定状态、荒料或回采参数")
        data[block] = dict(id=block, stone=stone, material=r["material"], category=r["category"],
                           review=r["review"], decision=decision, source=ref, base_m3=base,
                           method="mean_area" if any(area) else "volume",
                           original_resource_m3=base if ore else 0.0, original_rough_m3=rough,
                           original_waste_m3=0.0 if ore else base,
                           yield_rate=rough/base if ore else None,
                           declared_yield_rate=rate if ore else None, recovery=recovery,
                           rough_basis=("volume" if r["rough"] else "rate") if ore else "")
    need(data, f"{path.name} 缺明细")
    return data


def cut_parts(folder, blocks, groups, src):
    """Read the original cutblocks pair. Reconcile geometry independently of ore classes."""
    c = load_json(folder/"cutblocks.json")
    need(isinstance(c, dict) and c.get("schema") == "3dmine-design-cutblocks/2" and
         c.get("basis") in ("ideal_pit", "terrain", "stopes"), f"{src} 切块版本或目标空间不符")
    by_block, by_group = defaultdict(list), defaultdict(list)
    parts = {}
    for p in rows(c.get("parts"), "parts", True):
        keys(p, "id group volume_m3", "切块明细")
        i, g = label(p["id"], "id"), label(p["group"], "group")
        at = f"切块 {i}/{g} 来源 {src}"
        need(i in blocks and g in groups, f"{at} 未知原块或分组")
        need((i, g) not in parts, f"{at} 重复交量")
        v = number(p["volume_m3"], at, True)
        parts[i, g] = (v, src)
        by_block[i].append(v)
        by_group[g].append(v)
    checked = set()
    for r, at in csv_rows(folder/"per_block.csv", CUT_HEADER):
        i = r["块号"]
        at += f" {i} 来源 {src}"
        need(i in blocks and i not in checked, f"{at} 原块不匹配或重复")
        checked.add(i)
        base = number(r["原体积_m3"], at, True)
        same(base, blocks[i]["base_m3"], at+" 原体积")
        total = math.fsum(by_block[i])
        same(number(r["交量_m3"], at), total, at+" 交量")
        need(number(r["正交量分组数"], at) == len(by_block[i]), at+" 交量组数不符")
        need(abs(float(r["未计体积_m3"])-(base-total)) <= base*1e-8, at+" 未计体积不符")
    need(checked == blocks.keys(), f"切块与原块清单有差异 {sorted(blocks.keys()-checked)}")

    def reconcile(record, actual, at):
        target = number(record.get("target_m3"), at+" 目标量")
        same(number(record.get("total_m3"), at), actual, at+" 交量")
        gap = target-actual
        given = record.get("gap_m3")
        need(type(given) in (int, float) and abs(given-gap) <= target*1e-8, at+" 缺口不符")
        tol = max(1e-8*target, min(1e-8, 1e-5*target))
        need(gap >= -tol, at+" 交量超过目标量")
        return target, abs(gap) <= tol

    targets = {}
    complete = True
    for g in rows(c.get("groups"), "groups"):
        need(isinstance(g, dict), "切块组格式错误")
        name = label(g.get("group"), "group")
        need(name in groups and name not in targets, f"切块分组 {name} 缺映射或重复")
        targets[name], flag = reconcile(g, math.fsum(by_group[name]), name)
        need(g.get("coverage_complete") is flag, f"{name} 覆盖标志不符")
        complete &= flag
    need(groups.keys() == targets.keys(), "切块分组与分期分组不一致")
    target, flag = reconcile(c, math.fsum(v for v, _ in parts.values()), "切块全区")
    same(target, math.fsum(targets.values()), "切块总目标量")
    need(c.get("coverage_complete") is (complete and flag and target > 0), "切块整体覆盖标志不符")
    warnings = rows(c.get("warnings"), "warnings", True)
    need(all(isinstance(w, str) for w in warnings), "切块警告格式错误")
    return parts, {k: c[k] for k in ("basis", "groups", "total_m3", "target_m3",
                                     "gap_m3", "coverage_complete", "warnings")}


def balance(block, group, v, ref, phase, given, ratio):
    i = block["id"]
    at = f"块 {i}/{group} 原始来源 {block['source']} 交量来源 {ref} 实量来源 {given.get('source', '无')}"
    record = {k: block[k] for k in ("id", "stone", "category", "decision", "source")}
    record.update(group=group, phase=phase, cut_source=ref, measured_source=given.get("source", ""),
                  recovered_basis="", product_basis="", **dict.fromkeys(FIELDS, 0.0))
    record["cut_m3"] = v
    decision = block["decision"]
    if decision != "included" or not v:
        need(not given, f"{at} 无计入量，不得给定采出量或成品量")
    if decision == "waste":
        record["waste_m3"] = v
        return record
    geo = min(v, block["original_rough_m3"] * ratio)
    record.update(resource_m3=v, geo_rough_m3=geo)
    if decision != "included":
        record.update(excluded_m3=v, excluded_rough_m3=geo)
        return record
    record.update(included_m3=v, included_rough_m3=geo)
    if not v:
        return record
    recovery = block["recovery"]
    if "recovered" in given:
        rec = volume(given["recovered"], given["unit"], at+" 采出原岩量")
        need(rec <= v, at+" 采出原岩超过计入资源量")
        if recovery is not None:
            same(rec, v*recovery, at+" 采出原岩量与回采率")
        record["recovered_basis"] = "given"
    else:
        need(recovery is not None, at+" 缺回采率或采出原岩量")
        rec = v*recovery
        record["recovered_basis"] = "rate"
    expected = min(rec, geo*(rec/v))
    if "product" in given:
        prod = volume(given["product"], given["unit"], at+" 采出荒料量")
        need(prod <= rec and prod <= geo, at+" 采出荒料超过原岩或地质荒料量")
        same(prod, expected, at+" 采出荒料与均匀回采结果")
        record["product_basis"] = "given"
    else:
        prod = expected
        record["product_basis"] = "proportional"
    record.update(recovered_m3=rec, loss_m3=v-rec, product_m3=prod, offcut_m3=rec-prod)
    return record


def add(items, fields):
    return {k: math.fsum(r[k] for r in items) for k in fields}


def totals(items, at, basis, annual):
    t = add(items, FIELDS)
    same(t["cut_m3"], math.fsum(t[k] for k in ("waste_m3", "excluded_m3", "loss_m3", "product_m3", "offcut_m3")),
         at+" 体积平衡")
    same(t["geo_rough_m3"], t["included_rough_m3"]+t["excluded_rough_m3"], at+" 地质荒料平衡")
    t["effective_yield"] = t["product_m3"]/t["recovered_m3"] if t["recovered_m3"] else None
    t["equivalent_years"] = number(t[basis]/annual, at+" 等效年数")
    return t


def check_control(config, tables, source):
    results, checked = [], set()
    for r in rows(config.get("checks", []), "checks", True):
        keys(r, "scope key field value unit source", "对照量")
        src = source(r, "对照量")
        s, k, f = [label(r[n], "对照量") for n in ("scope", "key", "field")]
        at = f"对照 {s}/{k}/{f} 来源 {src}"
        need((s, k, f) not in checked, f"{at} 重复汇总对照")
        checked.add((s, k, f))
        need(s in tables and k in tables[s] and f in SOURCE_FIELDS+FIELDS and f in tables[s][k],
             f"{at} 无对应汇总项")
        v = volume(r["value"], r["unit"], at)
        actual = tables[s][k][f]
        same(v, actual, at)
        results.append(dict(scope=s, key=k, field=f, source=src, reference_m3=v,
                            calculated_m3=actual, delta_m3=actual-v))
    return results


def evaluate(path, cfg, folder):
    keys(cfg, "schema name sources include inclusion_source groups phase_source capacity uniform_source",
         "配置", "allocations cut_source measured checks")
    need(cfg["schema"] == "stone-balance/1", "配置版本须为 stone-balance/1")
    name = label(cfg["name"], "项目名")
    sources = cfg["sources"]
    need(isinstance(sources, dict) and sources, "须给 sources 来源编号和定位")
    for k, v in sources.items():
        label(k, "来源编号")
        label(v, "来源定位")

    def source(obj, at, key="source"):
        code = label(obj.get(key), f"{at} {key}")
        need(code in sources, f"{at} 未登记来源 {code}")
        return code

    for k in ("inclusion_source", "phase_source", "uniform_source"):
        source(cfg, "配置", k)
    included = set()
    for r in rows(cfg["include"], "include", True):
        keys(r, "stone category", "include")
        pair = label(r["stone"], "矿种"), label(r["category"], "类别")
        need(pair not in included, f"重复类别 {pair}")
        included.add(pair)
    groups = cfg["groups"]
    need(isinstance(groups, dict) and groups, "缺分组与分期映射")
    for g, p in groups.items():
        label(g, "组名")
        label(p, "期名")
    cap = cfg["capacity"]
    keys(cap, "basis value unit source", "capacity")
    source(cap, "capacity")
    need(cap["basis"] in ("recovered", "product"), "年产能口径须为 recovered 或 product")
    basis = cap["basis"]+"_m3"
    annual = volume(cap["value"], cap["unit"], "年产能", True)
    blocks = parse_blocks(path, source, included)
    unmatched = included - {(b["stone"], b["category"]) for b in blocks.values()}
    need(not unmatched, f"纳入类别未匹配明细 {sorted(unmatched)}")
    geometry = None
    if folder is not None:
        need("allocations" not in cfg, "切块与人工计入量不得叠加")
        parts, geometry = cut_parts(folder, blocks, groups, source(cfg, "切块", "cut_source"))
    else:
        need("cut_source" not in cfg, "已给切块来源，请传 --cutblocks 目录")
        parts = {}
        for r in rows(cfg.get("allocations"), "allocations"):
            keys(r, "id group volume unit source", "人工交量")
            ref = source(r, "人工交量")
            i, g = label(r["id"], "块号"), label(r["group"], "组名")
            at = f"人工交量 {i}/{g} 来源 {ref}"
            need(i in blocks and g in groups, f"{at} 未知块或组")
            need((i, g) not in parts, f"{at} 重复交量")
            parts[i, g] = (volume(r["volume"], r["unit"], at), ref)
        missing = blocks.keys() - {i for i, g in parts}
        need(not missing, f"原块缺人工交量，界外须显式给零 {sorted(missing)}")
    given = {}
    for r in rows(cfg.get("measured", []), "measured", True):
        keys(r, "id group unit source", "给定采出量", "recovered product")
        ref = source(r, "给定采出量")
        pair = label(r["id"], "块号"), label(r["group"], "分组")
        need(("recovered" in r or "product" in r) and pair in parts and pair not in given,
             f"给定采出量缺项、重复或无对应交量 {pair} 来源 {ref}")
        given[pair] = r

    warnings = [NOTICE]
    if geometry:
        warnings.extend(geometry["warnings"])
        if not geometry["coverage_complete"]:
            warnings.append("切块覆盖不足，差额不补入任何矿岩量。")
    else:
        warnings.append("人工交量按来源计入。空间重叠、界线和完整性须独立复核。")
    detail = []
    by_block, by_group, by_stone, by_phase, cross = (defaultdict(list) for _ in range(5))
    for (i, g), (v, ref) in parts.items():
        b, phase = blocks[i], groups[g]
        share = v/b["base_m3"]
        need(share <= (1+1e-8 if geometry else 1), f"{i}/{g} 交量超过原块，来源 {ref}")
        row = balance(b, g, v, ref, phase, given.get((i, g), {}), share)
        detail.append(row)
        for bucket, k in ((by_block, i), (by_group, g), (by_stone, b["stone"]),
                          (by_phase, phase), (cross, (phase, b["stone"]))):
            bucket[k].append(row)

    def agg(data, at):
        return totals(data, at, basis, annual)

    original = defaultdict(list)
    for i, b in blocks.items():
        b.update(agg(by_block[i], i))
        left = b["base_m3"] - b["cut_m3"]
        need(left >= (-1e-8*b["base_m3"] if geometry else -1e-14*b["base_m3"]),
             f"块 {i} 交量合计超过原块，来源 {b['source']}，交量来源 {[p['cut_source'] for p in by_block[i]]}")
        if left < 0:
            warnings.append(f"块 {i} 交量在数值容差内略超原块，保留有符号余量 {left:.9g} m³。")
        b["unallocated_m3"] = left
        original[b["stone"]].append(b)
        if b["decision"] in ("pending", "excluded"):
            warnings.append(f"块 {i} 类别 {b['category']} 状态 {b['decision']}，未纳入生产，来源 {b['source']}。")
    if not any(b["material"] == "waste" for b in blocks.values()):
        warnings.append("未提供废石块。废石栏仅汇总已给块，不能据此确认剥离量为零。")
    stones = {s: dict(stone=s, **add(items, SOURCE_FIELDS), **agg(by_stone[s], s))
              for s, items in original.items()}
    benches = {g: dict(group=g, phase=p, **agg(by_group[g], g)) for g, p in groups.items()}
    phases = {p: dict(phase=p, **agg(by_phase[p], p)) for p in dict.fromkeys(groups.values())}
    joint = [dict(phase=p, stone=s, **agg(data, p+"/"+s)) for (p, s), data in cross.items()]
    total = dict(**add(blocks.values(), SOURCE_FIELDS), **agg(detail, "全区"))
    if not total[basis]:
        warnings.append("所选产能口径没有正产出，无法推定服务年限。")
    checks = check_control(cfg, {"block": blocks, "group": benches, "stone": stones,
                                 "phase": phases, "total": {"all": total}}, source)
    if not checks:
        warnings.append("未提供独立对照量，仅完成内部平衡检查。")
    return dict(schema="stone-result/1", name=name, notice=NOTICE, config=cfg,
                capacity_m3_y=annual, basis=basis, geometry=geometry, warnings=warnings,
                total=total, blocks=list(blocks.values()), parts=detail, groups=list(benches.values()),
                stones=list(stones.values()), phases=list(phases.values()), phase_stones=joint, checks=checks)


def fingerprint(paths):
    data = {}
    for key, path in paths.items():
        h = hashlib.sha256()
        with path.open("rb") as fp:
            for buf in iter(lambda: fp.read(65536), b""):
                h.update(buf)
        data[key] = {"file": path.name, "sha256": h.hexdigest()}
    return data


def build(blocks, config, out, cutblocks=None):
    """All arguments are paths. Input errors leave the result directory uncreated."""
    blocks, config, out = Path(blocks), Path(config), Path(out)
    need(not out.exists(), "输出目录已存在，请换新目录")
    folder = Path(cutblocks) if cutblocks is not None else None
    inputs = dict(blocks=blocks, config=config)
    if folder:
        inputs.update(cutblocks=folder/"cutblocks.json", per_block=folder/"per_block.csv")
    try:
        hashes = fingerprint(inputs)
        result = evaluate(blocks, load_json(config), folder)
        need(hashes == fingerprint(inputs), "试算期间输入发生变化，请重新核对")
        result["inputs"] = hashes
        names = "blocks parts groups stones phases phase_stones checks".split()
        result["files"] = ["stone.json"]+[n+".csv" for n in names]
        payload = json.dumps(result, allow_nan=False, ensure_ascii=False, indent=2)+"\n"
    except (OverflowError, csv.Error, TypeError) as exc:
        raise ValueError(f"输入格式或数值范围异常，{exc}") from exc
    empty_header = {
        "parts": "id stone category decision source group phase cut_source measured_source recovered_basis product_basis".split()+FIELDS,
        "phase_stones": ["phase", "stone"]+FIELDS+["effective_yield", "equivalent_years"],
        "checks": "scope key field source reference_m3 calculated_m3 delta_m3".split()
    }
    out.mkdir(parents=True, exist_ok=False)
    created = []
    try:
        for n in names:
            data = result[n]
            cols = list(data[0]) if data else empty_header[n]
            path = out/(n+".csv")
            with path.open("x", encoding="utf-8-sig", newline="") as fp:
                created.append(path)
                writer = csv.DictWriter(fp, fieldnames=cols)
                writer.writeheader()
                writer.writerows(data)
        path = out/"stone.json"
        with path.open("x", encoding="utf-8") as fp:
            created.append(path)
            fp.write(payload)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        out.rmdir()
        raise
    return result


def main():
    parser = argparse.ArgumentParser(description=NOTICE)
    parser.add_argument("--blocks", required=True, help="原块 CSV")
    parser.add_argument("--config", required=True, help="试算 JSON")
    parser.add_argument("--cutblocks", help="可选 design_cutblocks 输出目录")
    parser.add_argument("--out", required=True, help="未存在的新目录")
    args = parser.parse_args()
    try:
        r = build(args.blocks, args.config, args.out, args.cutblocks)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: r[k] for k in ("name", "basis", "capacity_m3_y", "total", "warnings")},
                     ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
