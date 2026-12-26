"""Audit H drillhole tables against the supplied text inputs. Does not open an MDB."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal as D, localcontext
from hashlib import sha256
import io
import json
from pathlib import Path
import re

SCHEMA = {
    "定位表": ("collar", "工程号 开孔坐标E 开孔坐标N 开孔坐标R 最大孔深", 10),
    "测斜表": ("survey", "工程号 深度 方位角 倾角", 22),
    "岩性表": ("lith", "工程号 从 至 岩性名称", 34),
    "化验表": ("assay", "工程号 从 至 TFE", 60),
}
TEXT = {"工程号", "岩性名称", "轨迹类型"}


def number(token):
    if len(token) > 32 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,2})?", token):
        raise ValueError(f"非法数值 {token[:60]!r}")
    value = D(token)
    if value.as_tuple().exponent < -18 or abs(value) >= 10**12:
        raise ValueError(f"超出教学格式精度或范围 {token!r}")
    return value


def read_table(path, encoding, names, optional, info, issues):
    info.update(path=str(path.resolve()), encoding=encoding)
    if path.stat().st_size > 4 * 1024**2:
        raise ValueError("仅用于 4 MiB 以内的教学表")
    raw = path.read_bytes()
    info.update(sha256=sha256(raw).hexdigest(), size=len(raw))
    reader = csv.reader(io.StringIO(raw.decode(encoding), newline=""), strict=True)
    header = next(reader, [])
    info.update(header=header)
    if header != names and not (optional and header == names + ["轨迹类型"]):
        raise ValueError(f"表头不符，期望 {names}，实际 {header}")
    rows = {}
    precision = Counter()
    blanks = 0
    for cells in reader:
        n = reader.line_num
        if n > 10001:
            raise ValueError("超过 10000 行")
        try:
            if len(cells) != len(header):
                raise ValueError(f"字段数应为 {len(header)}，实际 {len(cells)}")
            row = {"line": n}
            for field, token in zip(header, cells):
                if field == "轨迹类型":
                    if token:
                        raise ValueError(f"源表无轨迹类型，需另核 {token!r}")
                    blanks += 1
                elif field in TEXT:
                    if not token or token.strip() != token or not token.isprintable():
                        raise ValueError(f"{field} 为空、含控制字符或首尾空格")
                    row[field] = token
                else:
                    try:
                        row[field] = number(token)
                    except ValueError as err:
                        raise ValueError(f"{field} {err}") from err
                    precision[field] = max(precision[field], -row[field].as_tuple().exponent)
            key = (row["工程号"], row.get("深度", row.get("从", D(0))))
            if key in rows:
                raise ValueError(f"重复键 {key[0]}@{key[1]}，首见行 {rows[key]['line']}")
            rows[key] = row
        except ValueError as err:
            issues.append(f"{path.name} 行 {n} {err}")
    info.update(rows=reader.line_num-1, unique_valid_keys=len(rows),
                max_decimal_places=dict(precision), blank_trajectory_cells=blanks)
    if not rows:
        raise ValueError("没有有效数据")
    return rows


def validate(data, label, lesson, issues):
    """Both filesets must independently describe complete, continuous holes."""
    errors = []
    grouped = {}
    for name, records in data.items():
        groups = defaultdict(list)
        for (hole, _), row in sorted(records.items()):
            groups[hole].append(row)
        grouped[name] = groups
        if lesson and len(records) != SCHEMA[name][2]:
            errors.append(f"{name} 课程行数应为 {SCHEMA[name][2]}，实际 {len(records)}")
    collar = grouped["定位表"]
    if lesson and set(collar) != {f"ZK{i:02d}" for i in range(1,11)}:
        errors.append("课程孔号应为 ZK01 至 ZK10")
    for name, groups in grouped.items():
        for hole in sorted(set(collar) ^ set(groups)):
            errors.append(f"{name} {hole} " + ("缺孔" if hole in collar else "无对应定位记录"))
    summary = {}
    for hole, anchors in collar.items():
        end = anchors[0]["最大孔深"]
        if end <= 0:
            errors.append(f"定位表 {hole} 非正孔深 {end}")
        stations = grouped["测斜表"].get(hole, [])
        if stations and (stations[0]["深度"] != 0 or stations[-1]["深度"] != end):
            errors.append(f"测斜表 {hole} 首末站应为 0、{end}")
        for r in stations:
            if not (0 <= r["深度"] <= end and 0 <= r["方位角"] < 360 and -90 <= r["倾角"] <= 90):
                errors.append(f"测斜表 {hole} 行 {r['line']} 测深、方位角或倾角越界")
        stats = dict(depth_m=end, survey_count=len(stations), ore_m=D(0), tfe_pct_m=D(0))
        for name, key in [("岩性表","lith"), ("化验表","assay")]:
            rows = grouped[name].get(hole, [])
            length = cursor = D(0)
            for r in rows:
                a, b = r["从"], r["至"]
                loc = f"{name} {hole} 行 {r['line']}"
                if not 0 <= a < b <= end:
                    errors.append(f"{loc} 无效区间 [{a},{b}]，孔深 {end}")
                if a != cursor:
                    errors.append(f"{loc} {'重叠' if a < cursor else '空档'}，上界 {cursor} 下段起点 {a}")
                if name == "化验表":
                    if not 0 <= r["TFE"] <= 100:
                        errors.append(f"{loc} TFE 超出 0 至 100")
                    stats["tfe_pct_m"] += (b-a)*r["TFE"]
                elif r["岩性名称"] == "ORE":
                    stats["ore_m"] += b-a
                cursor = b
                length += b-a
            if rows and cursor != end:
                errors.append(f"{name} {hole} 末段至 {cursor}，孔深 {end}")
            stats.update({key+"_count":len(rows), key+"_m":length})
        summary[hole] = stats
    issues.extend(f"{label} {msg}" for msg in errors)
    totals = {key: sum(s[key] for s in summary.values()) for key in
              ("depth_m","lith_m","assay_m","ore_m","tfe_pct_m")}
    return dict(holes=summary, totals=totals)


def compare_table(name, source, actual, issues, details):
    fields = SCHEMA[name][1].split()
    maximum = {field: None for field in fields if field not in TEXT}
    matched = 0
    for key in sorted(source.keys() | actual.keys()):
        a, b = source.get(key), actual.get(key)
        label = key[0] if name == "定位表" else f"{key[0]}@{key[1]}"
        record = dict(table=name, key=key, source=a, export=b)
        details.append(record)
        if not a or not b:
            issues.append(f"{name} {label} " + (f"缺记录，源行 {a['line']}" if a else f"多记录，导出行 {b['line']}"))
            continue
        matched += 1
        delta = {}
        for field in fields:
            if field not in TEXT:
                delta[field] = b[field] - a[field]
                maximum[field] = max(maximum[field] or D(0), abs(delta[field]))
            if a[field] != b[field]:
                issues.append(f"{name} {label} 源行 {a['line']} 导出行 {b['line']} "
                              f"{field} {a[field]} → {b[field]}")
        record.update(delta=delta)
    return dict(matched_keys=matched, compared_cells=matched*len(fields), max_abs_delta=maximum)


def audit(source, export, lesson=False):
    issues, files, checks, details = [], {}, {}, []
    results = {}
    with localcontext() as ctx:
        ctx.prec = 70
        for label, folder, encoding in [("source",source,"gb18030"),("export",export,"utf-8-sig")]:
            data, info = {}, {}
            files[label] = info
            for name, (stem, names, _) in SCHEMA.items():
                path = folder / (stem+".txt" if label=="source" else name+".csv")
                info[name] = {}
                try:
                    data[name] = read_table(path, encoding, names.split(), label=="export" and name=="定位表",
                                            info[name], issues)
                except (OSError, csv.Error, ValueError) as err:
                    issues.append(f"{path.name} {err}")
            if len(data) == len(SCHEMA):
                checks[label] = validate(data, label, lesson, issues)
            results[label] = data
        tables = {name:compare_table(name, results["source"][name], results["export"][name], issues, details)
                  for name in SCHEMA if name in results["source"] and name in results["export"]}
    report = dict(ok=not issues, lesson=lesson, files=files, checks=checks, tables=tables,
                  compared_cells=sum(v["compared_cells"] for v in tables.values()), issues=issues)
    return report, details


def save(out, report, details):
    out.mkdir(parents=True, exist_ok=False)
    for name, obj in [("records",details),("report",report)]:
        with (out/(name+".json")).open("x",encoding="utf-8") as stream:
            json.dump(obj, stream, ensure_ascii=False, default=str, indent=2)
    for issue in report["issues"][:12]:
        print(issue)
    print("通过" if report["ok"] else "未通过", "问题",len(report["issues"]),out/"report.json")
    return int(not report["ok"])


def main():
    cli = argparse.ArgumentParser(description="H 版教学四表核查。仅读取文本文件。")
    commands = cli.add_subparsers(dest="command", required=True)
    tables = commands.add_parser("tables", help="按孔号与测深、区间起点核对全部记录")
    tables.add_argument("source", type=Path, help="含表头的 GB18030 逗号文本目录")
    tables.add_argument("export", type=Path, help="四张 UTF-8 中文表名 CSV 所在目录")
    tables.add_argument("out", type=Path, help="新目录")
    tables.add_argument("--lesson", action="store_true", help="加查课程 01 孔号集合与各表行数")
    args = cli.parse_args()
    try:
        report, details = audit(args.source, args.export, args.lesson)
        print("比对字段数",report["compared_cells"])
        return save(args.out, report, details)
    except (OSError,ValueError,ArithmeticError,csv.Error) as err:
        cli.error(str(err))


if __name__ == "__main__":
    raise SystemExit(main())
