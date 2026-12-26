"""Read-only preflight for the local drill-hole CSV interchange format."""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path


COLLAR = "定位表.csv"
SURVEY = "测斜表.csv"
SCHEMAS = {
    COLLAR: ("孔号", "东坐标", "北坐标", "孔口高程", "终孔深度"),
    SURVEY: ("孔号", "测深", "方位角", "倾角"),
    "岩性表.csv": ("孔号", "从", "至", "岩性"),
    "化验表.csv": ("孔号", "从", "至", "品位"),
}
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


def check(directory):
    issues = []
    counts = {}
    collars = {}
    stations = defaultdict(dict)

    def report(name, line, hole, message, level="错误"):
        issues.append(dict(level=level, file=name, line=line, hole=hole, message=message))

    def rows(name):
        required = SCHEMAS[name]
        line = None
        try:
            with (directory / name).open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream, strict=True)
                line = 1
                headers = [v.strip() for v in next(reader, [])]
                missing = [key for key in required if key not in headers]
                if missing:
                    report(name, line, "", "缺少列 " + "、".join(missing))
                    return
                if "" in headers or len(set(headers)) != len(headers):
                    report(name, line, "", "列名为空或重复")
                    return
                counts[name] = 0
                while True:
                    line = reader.line_num + 1
                    raw = next(reader, None)
                    if raw is None:
                        break
                    if not raw:
                        continue
                    counts[name] += 1
                    if len(raw) != len(headers):
                        report(name, line, "", f"本行有 {len(raw)} 列，表头有 {len(headers)} 列")
                        continue
                    data = dict(zip(headers, (v.strip() for v in raw)))
                    hole = data["孔号"]
                    values = {}
                    for key in required:
                        value = data[key]
                        if not value:
                            report(name, line, hole, f"{key}为空")
                        elif key not in ("孔号", "岩性"):
                            try:
                                if not NUMBER.fullmatch(value):
                                    raise InvalidOperation
                                values[key] = Decimal(value)
                            except InvalidOperation:
                                report(name, line, hole, f"{key}须为有限数值")
                    if hole:
                        yield line, hole, values
                if not counts[name] and name in (COLLAR, SURVEY):
                    report(name, 1, "", "只有表头，没有数据")
        except FileNotFoundError:
            if name in (COLLAR, SURVEY):
                report(name, None, "", "缺少必需文件")
        except UnicodeDecodeError:
            report(name, None, "", "无法按 UTF-8 读取，请核对编码")
        except csv.Error as exc:
            report(name, line, "", f"CSV 格式错误（{exc}）")
        except OSError as exc:
            report(name, None, "", f"读取失败（{exc}）")

    if not directory.is_dir():
        report(str(directory), None, "", "目录不存在或无法访问")
        return counts, collars, issues

    for line, hole, values in rows(COLLAR):
        depth = values.get("终孔深度")
        if depth is not None and depth <= 0:
            report(COLLAR, line, hole, "终孔深度应大于 0 m")
            depth = None
        if hole in collars:
            first, old_depth = collars[hole]
            report(COLLAR, line, hole, f"孔号重复，首次在第 {first} 行")
            if old_depth != depth:
                collars[hole] = (first, None)  # No unambiguous depth for cross-checking.
        else:
            collars[hole] = (line, depth)

    def limit(name, line, hole):
        if hole in collars:
            return collars[hole][1]
        if COLLAR in counts:
            report(name, line, hole, "孤孔，定位表中找不到此孔号")
        return None

    for line, hole, values in rows(SURVEY):
        end = limit(SURVEY, line, hole)
        azimuth, dip = values.get("方位角"), values.get("倾角")
        if azimuth is not None and not 0 <= azimuth < 360:
            report(SURVEY, line, hole, "方位角应在 [0, 360) 度内")
        if dip is not None and not -90 <= dip <= 90:
            report(SURVEY, line, hole, "倾角应在 [-90, 90] 度内")
        depth = values.get("测深")
        if depth is None:
            continue
        if depth < 0:
            report(SURVEY, line, hole, "测深不能为负数")
        elif end is not None and depth > end:
            report(SURVEY, line, hole, f"测深 {depth} m 超过终孔深度 {end} m")
        seen = stations[hole]
        if depth in seen:
            report(SURVEY, line, hole, f"测深重复，首次在第 {seen[depth]} 行")
        else:
            if seen and depth < next(reversed(seen)):
                report(SURVEY, line, hole, "同一孔的测深应逐站递增")
            seen[depth] = line

    if SURVEY in counts:
        for hole, (line, end) in collars.items():
            seen = stations[hole]
            if not seen:
                report(COLLAR, line, hole, "测斜表缺少此孔的有效测深，须核对 0 m 首站")
            elif 0 not in seen:
                report(SURVEY, next(iter(seen.values())), hole, "缺少测深 0 m 的首站")

    for name in ("岩性表.csv", "化验表.csv"):
        spans = defaultdict(list)
        for line, hole, values in rows(name):
            end = limit(name, line, hole)
            grade = values.get("品位")
            if grade is not None and not 0 <= grade <= 100:
                report(name, line, hole, "百分数品位应在 [0, 100] 内")
            start, stop = values.get("从"), values.get("至")
            if start is None or stop is None:
                continue
            if not 0 <= start < stop:
                report(name, line, hole, "区间应满足 0 ≤ 从 < 至")
                continue
            if end is not None and stop > end:
                report(name, line, hole, f"区间终点 {stop} m 超过终孔深度 {end} m")
            spans[hole].append((start, stop, line))

        if name not in counts:
            continue
        for hole, (collar_line, end) in collars.items():
            if not spans[hole]:
                report(COLLAR, collar_line, hole, f"{name} 缺少此孔的有效区间", "提醒")
                continue
            covered, owner = 0, None
            for start, stop, line in sorted(spans[hole]):
                if start < covered:
                    report(name, line, hole, f"与第 {owner} 行区间重叠")
                elif start > covered:
                    report(name, line, hole, f"区间缺口 {covered} 至 {start} m", "提醒")
                if stop > covered:
                    covered, owner = stop, line
            if end is not None and covered < end:
                report(name, owner, hole, f"区间缺口 {covered} 至 {end} m", "提醒")
    return counts, collars, issues


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="离线检查钻孔 CSV 中间表，仅读取文件。")
    parser.add_argument("directory", type=Path, metavar="DIRECTORY", help="CSV 所在目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()
    counts, collars, issues = check(args.directory)
    errors = sum(i["level"] == "错误" for i in issues)
    warnings = len(issues) - errors
    if args.json:
        print(json.dumps(dict(rows=counts, holes=len(collars), errors=errors,
                              warnings=warnings, issues=issues), ensure_ascii=False))
    else:
        for name, count in counts.items():
            print(f"{name}  {count} 条记录")
        for i in issues:
            where = i["file"]
            if i["line"]:
                where += f" 第 {i['line']} 行"
            if i["hole"]:
                where += f"（{i['hole']}）"
            print(f"【{i['level']}】{where}  {i['message']}")
        print(f"定位表共 {len(collars)} 个不同孔号，{errors} 个错误，{warnings} 条提醒。")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
