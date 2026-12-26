"""原方案明细复算。仅使用标准库，不生成缺省单价或判断投资可行性。"""
import argparse
import csv
import datetime
import hashlib
import html
import io
import json
import os
import re
import sys
import tempfile
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from pathlib import Path


BASE = "03_方案/"
P = "parts/"
MODES = {"open": ("露天", "06_道路/road.json"), "underground": ("地下", "06_井巷/drifts.json")}
PRICES = dict(price_yuan_t="元/t", cost_yuan_t="元/t", waste_yuan_t="元/t",
              fixed_yuan_y="元/年", capex_yuan="元")
MONEY = "revenue_yuan variable_cost_yuan waste_cost_yuan fixed_cost_yuan operating_balance_yuan".split()
MASS = "ore_t loss_t recovered_t dilution_t mixed_t waste_t excluded_t".split()
OTHER = ("设备购置", "安装", "其余建设费")
SPLIT, INPUT, BACK, FINAL, REUSE, RATE = (
    "逐建设年投资占比_%", "流动资金投入_元", "流动资金回收_元", "闭坑支出_元", "资产残值回收_元", "年折现率_%")
CENT = D(".01")
ZERO = D(0)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    data = {}
    for k, v in pairs:
        require(k not in data, f"JSON 键重复 {k}")
        data[k] = v
    return data


def load(raw):
    def fail(s):
        raise ValueError("非有限数 " + s)
    return json.loads(raw.decode("utf-8-sig"), parse_float=D, object_pairs_hook=unique, parse_constant=fail)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def number(x, label, negative=False):
    require(type(x) in (int, D), f"{label} 须显式填写数字")
    x = D(x)
    require(x.is_finite() and abs(x) <= 10**22 and (negative or x >= 0), f"{label} 数值越界")
    return x


def same(x, y, label, eps=None):
    if eps is None:
        eps = D("1e-7") + abs(y) * D("1e-12")
    require(abs(x - y) <= eps, f"{label} 不平衡，{x} 与 {y}")


def cents(x):
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def printable(value):
    return re.sub(r"([\\[\]()*_`#|!])", r"\\\1", html.escape(" ".join(value.splitlines())))


def real_path(path):
    path = path.absolute()
    for p in (path, *path.parents):
        require(not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(), f"禁止链接 {p}")
    return path.resolve()


def rows(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)), "CSV 表头异常")
    for row in reader:
        require(None not in row and None not in row.values(), "CSV 列数异常")
        yield row


class Source:
    def __init__(self, root):
        self.root = real_path(root)
        self.bound = {}
        raw = real_path(root / "manifest.json").read_bytes()
        manifest = load(raw)
        require(manifest["schema"] == "3dmine-project-manifest/1" and manifest["status"] == "study",
                "须使用 study 版项目成果，先补齐核查、设计与单项工程")
        self.inventory = manifest["files"]
        self.manifest_hash = digest(raw)
        project = load(self.read("project.json"))
        design = load(self.read(BASE + "design.json"))
        audit = load(self.read(BASE + "audit.json"))
        calc = load(self.read(BASE + P + "calc.json"))
        mode = design["mode"]
        label, path = MODES[mode]
        require(project["schema"] == "3dmine-project-result/1" and design["schema"] == "3dmine-design/2"
                and project["status"] == audit["status"] == "study" and not audit["errors"]
                and project["mode"] == label and mode == calc["mode"]
                and type(project["teaching"]) is bool and project["teaching"] is audit["teaching"]
                and design["production"] == calc["production"], "方案版本、状态、计划或类型不一致")
        job = load(self.read(path))
        require(project["name"] == design["name"] == job["name"] and job["units"] == "m"
                and all(job[k] == design[k] for k in ("crs", "z_datum")), "单项工程身份或坐标单位冲突")
        self.origin = project["files"]
        self.prices = self.check_prices(design, calc)
        self.lines = self.measure(mode, path, job, design)
        self.plan = self.production(calc)
        self.notices = list(dict.fromkeys(audit["notices"] + calc["warnings"] + job["notes"] + job.get("warnings", [])))
        self.identity = {"项目": design["name"], "方式": label, "教学": project["teaching"],
                         "方案": design["site"]["revision"], "基准": design["site"]["asof"],
                         "输入SHA256": digest(encode(self.bound))}

    def read(self, key):
        raw = real_path(self.root / key).read_bytes()
        meta = self.inventory[key]
        self.bound[key] = digest(raw)
        require(meta["bytes"] == len(raw) and meta["sha256"] == self.bound[key], f"清单不符 {key}")
        return raw

    def check_prices(self, design, calc):
        e = design["economics"]
        require(e == calc["economics"] and set(e) == PRICES.keys(), "须有相同且完整的原方案价格")
        docs = {}
        for row in rows(self.read(BASE + "资料清单.csv")):
            key = row["资料号"]
            require(key not in docs and any(f["sha256"] == row["SHA-256"] and Path(f["file"]).name == row["来源文件"]
                                           for f in self.origin), f"原资料登记异常 {key}")
            docs[key] = row
        prices, self.refs = {}, {}
        for row in rows(self.read(BASE + "字段出处.csv")):
            if not row["字段"].startswith("economics."):
                continue
            key = row["字段"].split(".", 1)[1]
            require(key in PRICES and key not in prices and row["定位"].strip() and row["计算单位"] == PRICES[key],
                    f"给价出处重复、单位或定位错误 {key}")
            prices[key] = number(e[key], key)
            require(prices[key] == D(row["计算值"]), f"原给价不符 {key}")
            self.refs[key] = {**docs[row["资料号"]], **row}
        require(prices.keys() == PRICES.keys(), "原给价缺定位")
        return prices

    def measure(self, mode, path, job, design):
        m, seg = job["metrics"], job["segments"]
        items = []
        if mode == "open":
            require(job["schema"] == "3dmine-road/2" and load(self.read("06_道路/design.json")) == design
                    and job["road_source"] == "open.road", "道路方案不一致或另有补充线位")
            require(m["coverage_complete"] is True and m["pit_overlap_m2"] == 0 and m["above_cap_m3"] == 0
                    and m["land_inside"] is True and m["mine_inside"] is True and seg
                    and all(s["segment"] == i and s["coverage_complete"] is True for i, s in enumerate(seg, 1)),
                    "仅接收界内、覆盖完整、与坑壳无平面重叠的外部道路")
            for name, unit, key in (("平台增挖", "m³", "additional_cut_m3"), ("平台填方", "m³", "fill_m3"),
                                    ("路面铺筑", "m²", "surface_m2")):
                field = "quantities." + key if unit == "m³" else key
                q = number((m["quantities"] if unit == "m³" else m)[key], key)
                same(q, sum(number((s["quantities"] if unit == "m³" else s)[key], field) for s in seg), key)
                items.append((name, unit, q, path + " / segments[]." + field))
        else:
            require(job["schema"] == "3dmine-drifts/2" and job["design_sha256"] == self.bound[BASE + "design.json"]
                    and seg and all(s["within_boundary"] is True for s in seg), "井巷越界或设计不匹配")
            lengths = {}
            for s in seg:
                key = (s["route"], s["segment"])
                require(key not in lengths, "井巷分段重复")
                lengths[key] = number(s["length_m"], "轴长")
            for name, field, access in (("开拓轴长", "access_length_m", True), ("巷道轴长", "drift_length_m", False)):
                q = number(m[field], field)
                same(q, sum(v for (route, _), v in lengths.items() if (route == "ACCESS") == access), field)
                items.append((name, "m", q, path + " / metrics." + field))
            same(sum(lengths.values()), number(m["length_m"], "轴长总量"), "井巷总长")
        return items + [(name, "项", D(1), "独立条件一次包干") for name in OTHER]

    def production(self, calc):
        m, years = calc["metrics"], calc["schedule"]
        require(m["coverage_complete"] is True and m["measured_complete"] is True and m["economics_complete"] is True
                and 0 < len(years) == m["years"] <= 10000, "几何覆盖、计量、给价或生产期不完整")
        groups = {}
        for g in rows(self.read(BASE + P + "groups.csv")):
            key = g["group"]
            require(key not in groups and g["coverage_complete"] == g["measured_complete"] == "True",
                    f"组重复或覆盖不全 {key}")
            groups[key] = {k: number(D(g[k]), k) for k in MASS}
        parts = [{} for _ in years]
        shares = dict.fromkeys(groups, ZERO)
        for r in rows(self.read(BASE + P + "allocation.csv")):
            year, name, frac = int(r["year"]), r["group"], number(D(r["share"]), "分配占比")
            require(0 < year <= len(years) and name not in parts[year-1] and 0 < frac <= 1, "分组分年重复或越界")
            values = {k: number(D(r[k]), k) for k in MASS}
            for k, v in values.items():
                same(v, groups[name][k] * frac, name + "." + k)
            parts[year-1][name] = values
            shares[name] += frac
        for name, frac in shares.items():
            if any(groups[name].values()) or frac:
                same(frac, D(1), name + " 分配占比", D("1e-12"))
        schedule = list(rows(self.read(BASE + P + "schedule.csv")))
        require(len(schedule) == len(years), "生产年表条数不一致")
        e, plan = self.prices, []
        for i, (row, allocations, entry) in enumerate(zip(years, parts, schedule), 1):
            label = f"生产年{i} "
            require(type(row["year"]) is int and row["year"] == i == int(entry["year"])
                    and list(allocations) == row["groups"] == json.loads(entry["groups"]), label + "序号或采组不一致")
            require(all(D(entry[k]) == row[k] for k in MASS + MONEY), label + "原年表与计算记录不一致")
            for k in MASS:
                same(number(row[k], k), sum(r[k] for r in allocations.values()), label + k)
            mix, waste = D(row["mixed_t"]), D(row["waste_t"])
            same(mix, row["ore_t"] - row["loss_t"] + row["dilution_t"], label + "混合矿")
            raw = [mix*e["price_yuan_t"], mix*e["cost_yuan_t"], waste*e["waste_yuan_t"], e["fixed_yuan_y"]]
            for key, x in zip(MONEY, raw + [raw[0]-sum(raw[1:])]):
                same(x, number(row[key], key, True), label + key, D(".005"))
            plan.append((mix, waste, *map(cents, raw)))
        for k in MASS + MONEY:
            same(sum(r[k] for r in years), number(m[k], k, k in MONEY), k, D(".005") if k in MONEY else None)
        require(m["capex_yuan"] == e["capex_yuan"], "原投资不符")
        same(m["balance_after_capex_yuan"], m["operating_balance_yuan"] - e["capex_yuan"], "原投资差额", D(".005"))
        return plan

def template(src):
    fields = [f"{name}_元/{unit}" for name, unit, *_ in src.lines] + [SPLIT, INPUT, BACK, FINAL, REUSE, RATE]
    return {"schema": "3dmine-cost/1", "绑定": src.identity, "计价基准日": "", "范围及排除项": "",
            "已核费用边界及原价口径": False, "明细": {k: {"值": None, "出处及假设": ""} for k in fields}}


def checked(src, data):
    form = template(src)
    require(data.keys() == form.keys() and data["schema"] == form["schema"] and data["绑定"] == src.identity
            and type(data["绑定"]["教学"]) is bool,
            "绑定或模板不一致，请核对方案并重填条件")
    require(data["已核费用边界及原价口径"] is True, "尚未确认费用范围、归属、价格基准及重叠")
    require(datetime.date.fromisoformat(data["计价基准日"]).isoformat() == data["计价基准日"], "计价基准日须为 YYYY-MM-DD")
    def provided(s):
        return type(s) is str and s.strip() not in ("", "-", "?", "待定", "待填", "未知")
    require(provided(data["范围及排除项"]), "缺范围及排除项")
    terms, values = data["明细"], {}
    require(terms.keys() == form["明细"].keys(), "独立条件缺项、增项或单位不符")
    for key, item in terms.items():
        require(item.keys() == form["明细"][key].keys() and provided(item["出处及假设"]), f"{key} 缺出处及假设")
        x = item["值"]
        if key == SPLIT:
            require(type(x) is list and 1 <= len(x) <= 100, "建设占比需按年填数组")
            pct = [number(v, key) for v in x]
            require(sum(pct) == 100 and all(v.as_tuple().exponent >= -6 for v in pct), "建设年度占比和须为100%")
            values[key] = pct
        else:
            n = number(x, key)
            require(n.as_tuple().exponent >= (-2 if key.endswith("_元") else -6), f"{key} 超出小数位")
            values[key] = n
    require(values[BACK] <= values[INPUT], "流动资金回收高于投入")
    return values


def table(header, lines):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(header.split())
    for row in lines:
        writer.writerow([format(v, "f") if isinstance(v, D) else v for v in row])
    return buf.getvalue().encode("utf-8-sig")


def compute(src, raw):
    data = load(raw)
    v = checked(src, data)
    details = []
    for name, unit, q, ref in src.lines:
        key = f"{name}_元/{unit}"
        price = v[key]
        details.append([name, q, unit, price, cents(q*price), ref, key])
    total = sum(r[4] for r in details)
    original = src.prices["capex_yuan"]
    years, cash, spent, share = len(v[SPLIT]), [], ZERO, ZERO
    for t, pct in enumerate(v[SPLIT], 1):
        share += pct
        budget = cents(total*share/100)
        cash.append(["建设", 0, 0, 0, 0, 0, 0, budget-spent, v[INPUT] if t == years else 0, 0, 0, 0])
        spent = budget
    for row in src.plan:
        cash.append(["生产", *row, 0, 0, 0, 0, 0])
    cash.append(["闭坑", 0, 0, 0, 0, 0, 0, 0, 0, v[FINAL], v[BACK], v[REUSE]])
    head = ("年末t 阶段 混合矿_t 明确废石_t 销售_元 变动费_元 废石费_元 固定费_元 "
            "建设费_元 流动投入_元 闭坑费_元 流动回收_元 残值_元 净额_元 累计净额_元 折现系数 现值_元 累计现值_元")
    rate = 1 + v[RATE]/100
    flow, net, pv = [], ZERO, ZERO
    for t, row in enumerate(cash, 1):
        delta = cents(row[3] + row[10] + row[11] - sum(row[4:10]))
        power = rate**t
        k = 1 / power
        current = cents(delta/power)
        net += delta
        pv += current
        flow.append([t, *row, delta, net, format(k, ".16g"), current, pv])
    sales, mine, rock, fixed, built, wc, close, back, salvage = [sum(col) for col in list(zip(*cash))[3:]]
    operating = sales - mine - rock - fixed
    require((built, wc, close, back, salvage) == (total, v[INPUT], v[FINAL], v[BACK], v[REUSE])
            and net == operating - total - wc - close + back + salvage, "现金流与分项不平")
    unrounded = ZERO
    for row in reversed(flow):
        unrounded = (unrounded + row[13])/rate
    diff = pv - cents(unrounded)
    require(abs(diff) <= CENT*(len(flow)+1)/2 and (rate != 1 or pv == net), "逐年现值与逆序复算差额异常")
    result = {"分项建设费": total, "原初始投资仅对照": original, "分项减原投资": total-original,
              "建设费及流动资金投入": total+wc, "销售": sales, "混矿变动费": mine, "明确废石费": rock,
              "固定费": fixed, "经营差额": operating, "闭坑支出": close, "流动资金回收": back, "资产残值": salvage,
              "不折现净额": net, "逐年现值之和": pv, "逆序复算现值": cents(unrounded), "逐年取分差": diff}
    evidence = {"schema": "3dmine-cost-check/1", "条件SHA256": digest(raw), "项目清单SHA256": src.manifest_hash,
                "核对的文件": src.bound, "原资料索引": src.origin, "给价与原投资": src.refs,
                "绑定": src.identity, "合计_元": result, "上游提示": src.notices}
    label = "虚构教学" if src.identity["教学"] else "给定条件复算"
    title = f'{src.identity["项目"]} · {src.identity["方式"]} · {src.identity["方案"]}'
    report = [f"# {label}｜{printable(title)}｜建设估算与现金流算术复核", "",
              f"计价基准日 {data['计价基准日']}。{printable(data['范围及排除项'])}",
              "仅按给定不变价，税费、融资、物价变动另核。",
              "不据此判断投资可行性、合规性或施工条件。原初始投资仅用于对照，未另计入支出。",
              "", "## 收支对照", "", "| 项目 | 金额（元） |", "|---|---:|"]
    report.extend(f"| {key} | {val:,.2f} |" for key, val in result.items())
    report += ["", "## 复核路径", "",
               f"建设 {years} 年，生产 {len(src.plan)} 年，闭坑 1 年。第 0 年末为折现基点，年折现率 {v[RATE]}%。",
               "先查《依据.json》的方案、资料号、给价位置和哈希，再按《条件.json》逐行核算《建设估算.csv》。",
               "按 03_方案/parts/calc.json 原计划逐年取混合矿、明确废石吨数，分组分配另核。混合矿当年全售，每个生产年计全年固定费。",
               "建设费按累计占比取分后作差。末建设年投入流动资金。闭坑年列支出、回收流动资金和资产残值。",
               "收支列均取正值。净额为销售及两项回收减六项支出。第 t 年现值为当年净额除以 (1 + 年折现率) 的 t 次方。",
               "建设费分项、逐年收支分项、逐年现值分别四舍五入到分。折现系数仅展示有效位。逆序复算在最后取分。",
               "", "## 仍须核对的上游条件", ""]
    report.extend("- " + printable(note) for note in src.notices)
    return {"建设估算.csv": table("项目 工程量 单位 单价_元每单位 分项支出_元 工程量依据 独立条件键", details),
            "逐年现金流.csv": table(head, flow), "依据.json": encode(evidence), "条件.json": raw,
            "复核说明.md": ("\n".join(report) + "\n").encode()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "run", "verify"))
    parser.add_argument("root", type=Path, help="design_project.py 生成的成果根目录")
    parser.add_argument("terms", type=Path, help="独立条件 JSON")
    parser.add_argument("output", nargs="?", type=Path, help="独立输出目录")
    args = parser.parse_args()
    require((args.action == "init") == (args.output is None), "init 不接受输出目录，run 和 verify 须指定目录")
    src = Source(args.root)
    terms = real_path(args.terms)
    target = terms if args.action == "init" else real_path(args.output)
    require(target != src.root and src.root not in target.parents and
            not any((p/"manifest.json").exists() for p in target.parents), "不得写入已有核验包")
    if args.action == "init":
        with terms.open("xb") as f:
            f.write(encode(template(src)))
        print("已生成待填条件，未计价", terms)
        return
    files = compute(src, terms.read_bytes())
    if args.action == "verify":
        require(set(files) == {p.name for p in target.iterdir()}, "输出文件增删")
        for key, raw in files.items():
            require(real_path(target/key).read_bytes() == raw, f"重算不符 {key}")
        print("逐文件重算一致", target)
    else:
        require(not target.exists(), "须新建输出目录")
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".cost-") as stage:
            for key, raw in files.items():
                (Path(stage)/key).write_bytes(raw)
            os.rename(stage, target)
        print("已完成给定条件算术复核", target)


if __name__ == "__main__":
    try:
        with localcontext() as ctx:
            ctx.prec = 64
            main()
    except (ValueError, TypeError, OSError, KeyError, ArithmeticError, AttributeError, csv.Error, RecursionError) as exc:
        sys.exit(f"未通过计量复核，请检查输入或清单：{exc}")

