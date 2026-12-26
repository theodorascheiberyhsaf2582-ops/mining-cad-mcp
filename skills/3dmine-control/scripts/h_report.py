"""Reconcile H MAT and Z/MAT reports against native centroid exports, read-only."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from h_grid import H_FIELDS, number, require, table


UNIT = {'ORE': 1, 'FOOT': 2, 'HANG': 3, 'Q': 4}
COURSE_EDGES = list(range(70, 131, 10))
HALF_CENT = Decimal('0.005')
GROUP_LIMIT = 20000
ZERO = (0, 0)
TOTAL = (None, None)
METRICS = ('体积m3', '质量t', '块数')
COLUMNS = '来源 行号 Z分档 MAT或材料 项目 应有 实有 差值 允许绝对差 判定'.split()


def fmt(value):
    if value is None:
        return ''
    if isinstance(value, Decimal):
        return format(value.normalize(), 'f')
    return str(value)


def band_text(band):
    return '~'.join(map(fmt, band)) if band else '全域'


def code(value):
    mat = number(value)
    require(mat >= 0 and mat == int(mat), f'MAT 须为非负整数，读到 {value!r}')
    return int(mat)


def add(groups, key, amount):
    require(key in groups or len(groups) < GROUP_LIMIT, '分组数超过 20000，须缩小核对范围')
    previous = groups.get(key, (0,) * len(amount))
    groups[key] = tuple(a+b for a, b in zip(previous, amount))


def accumulate(groups, mat, band, pair):
    add(groups, TOTAL, pair)
    add(groups, (None, mat), pair)
    if band:
        add(groups, (band, None), pair)
        add(groups, (band, mat), pair)


def classify(z, edges, interval):
    if not edges:
        return None
    idx = (bisect_left if interval == 'right' else bisect_right)(edges, z)
    require(0 < idx < len(edges), f'Z={fmt(z)} 超出指定分档或落在不含端点')
    return edges[idx-1], edges[idx]


def parse_band(low, high):
    a, b = number(low), number(high)
    require(a < b, f'分档上下界无效 {low}~{high}')
    return a, b


class Audit:
    def __init__(self, args):
        self.args = args
        self.inputs = {}
        self.rows = []
        self.errors = []
        self.where = ''
        self.stats = {}

    def source(self, name):
        self.where = name
        self.inputs[name] = {}
        return self.inputs[name]

    def compare(self, source, line, key, metric, expected, actual, tolerance=0):
        band, mat = key
        delta = None if expected is None or actual is None else actual - expected
        passed = delta is not None and abs(delta) <= tolerance
        self.rows.append(dict(zip(COLUMNS, map(fmt, (
            source, line, band_text(band), mat if mat is not None else ('小计' if band else '合计'),
            metric, expected, actual, delta, tolerance, '通过' if passed else '不符')))))

    def groups(self, source, expected, observed, lines, tolerance=0):
        for key in dict.fromkeys([*expected, *observed]):
            a, b = expected.get(key), observed.get(key)
            for i in range(len(a or b)):
                self.compare(source, lines.get(key), key, METRICS[i],
                             a[i] if a else None, b[i] if b else None, tolerance)

    def read_csv(self, label, filename, fields):
        headers, rows = table(filename, 'utf-8-sig', False, self.source(label))
        require(set(fields.split()) <= set(headers), f'应有列 {fields}')
        for line, row in rows:
            self.where = f'{label} 第 {line} 行'
            yield line, row

    def course_reference(self):
        geo = self.args.geo
        blocks, by_mat, by_unit = {}, {}, {}
        for line, row in self.read_csv('41', geo/'41_开采子集.csv', 'E N Z 材料 入选 体积m3 密度t每m3 吨位t'):
            center = tuple(number(row[k]) for k in 'ENZ')
            require(center not in blocks, '重复质心')
            material = row['材料']
            require(row['入选'] == '1' and material in UNIT, '非入选块或未知材料')
            unit = UNIT[material]
            mat = 1 if unit == 1 else 2
            volume, dens, mass = (number(row[k]) for k in ('体积m3', '密度t每m3', '吨位t'))
            require(volume == 100 and dens > 0 and mass == volume * dens, '非 100 m³ 或密度、质量不平衡')
            band = classify(center[2], self.edges, 'right')
            blocks[center] = (mat, dens, unit)
            accumulate(by_mat, mat, band, (volume, mass))
            add(by_unit, (band, material), (volume, mass, 1))

        layers, lines = {}, {}
        for line, row in self.read_csv('42分层', geo/'42_分层报告.csv', '下界 上界 矿m3 岩m3 矿t 岩t'):
            if row['下界'] == '总计':
                require(not row['上界'], '总计上界应空')
                band = None
            else:
                band = parse_band(row['下界'], row['上界'])
            for mat, name in [(1, '矿'), (2, '岩')]:
                key = (band, mat)
                require(key not in layers, f'重复分档或总计 {band_text(band)}')
                layers[key] = number(row[name+'m3']), number(row[name+'t'])
                lines[key] = line
        # The course CSV has explicit ore and waste columns even when H omits zero groups.
        expected = {(b, m): by_mat.get((b, m), ZERO) for b in [None, *self.bands] for m in (1, 2)}
        self.groups('42分层 对 41', expected, layers, lines)
        material_groups, lines = {}, {}
        for line, row in self.read_csv('42材料', geo/'42_材料报告.csv', '下界 上界 材料 块数 体积m3 吨位t'):
            require(row['材料'] in UNIT, '未知课程材料')
            key = (parse_band(row['下界'], row['上界']), row['材料'])
            require(key not in material_groups, f'重复材料分组 {key}')
            material_groups[key] = tuple(number(row[k]) for k in ('体积m3', '吨位t', '块数'))
            lines[key] = line
        self.groups('42材料 对 41', by_unit, material_groups, lines)
        self.csv_totals = {'42分层': {}, '42材料': {}}
        for (band, mat), pair in layers.items():
            if pair != ZERO:
                self.csv_totals['42分层'][band, mat] = pair
            add(self.csv_totals['42分层'], (band, None), pair)
        for (band, material), (v, t, _) in material_groups.items():
            accumulate(self.csv_totals['42材料'], 1 if material == 'ORE' else 2, band, (v, t))
        return blocks, by_mat

    def centroids(self, label, path, reference=None):
        columns, rows = table(path, self.args.encoding, True, self.source(label))
        required = {'MAT', 'DENS'}
        if reference is not None:
            required.add('UNIT')
        require(required <= set(columns), f'缺少属性 {sorted(required-set(columns))}')
        groups, seen = {}, set()
        counts = Counter()
        for line, row in rows:
            self.where = f'{label} 第 {line} 行'
            center = tuple(number(row[k]) for k in H_FIELDS[:3])
            size = tuple(number(row[k]) for k in H_FIELDS[3:])
            require(center not in seen, f'重复质心 {center}')
            seen.add(center)
            require(min(size) > 0, '边长必须为正')
            if line == 3:
                origin, cell = center, size
            require(size == cell and all((v-u) % w == 0 for u, v, w in zip(origin, center, cell)),
                    '非等尺寸规则网格，需另核子块或错位')
            mat, dens = code(row['MAT']), number(row['DENS'])
            require(mat in self.codes, f'MAT={mat} 未声明')
            require(dens > 0, 'DENS 须为正密度，不代填无效值')
            if reference is not None:
                require(size == (10, 5, 2) and center in reference, f'尺寸或位置与 41 不符 {center}')
                expected = reference[center]
                for k, a, b in zip(('MAT', 'DENS', 'UNIT'), expected, (mat, dens, number(row['UNIT']))):
                    if a != b:
                        self.compare(label+' 对 41', line, (None, expected[0]), k+' @ '+','.join(map(fmt, center)), a, b)
            band = classify(center[2], self.edges, self.args.interval)
            counts[band] += 1
            volume = size[0]*size[1]*size[2]
            accumulate(groups, mat, band, (volume, volume*dens))
        if reference is not None:
            self.compare(label+' 对 41', None, TOTAL, '唯一质心数', len(reference), len(seen))
            missing = reference.keys() - seen
            if missing:
                self.errors.append(f'{label} 缺少 {len(missing)} 个质心，例如 {min(missing)}')
        for band in self.bands:
            require(counts[band], f'声明的 {band_text(band)} 没有质心，无法验证空档')
        self.stats[label] = dict(count=len(seen), cell_m=list(map(fmt, cell)),
                                 band_counts={band_text(k): v for k, v in counts.items()},
                                 volume_m3=fmt(groups[TOTAL][0]), mass_t=fmt(groups[TOTAL][1]))
        return groups

    def report(self, label, path, layered):
        meta = self.source(label)
        require(path.stat().st_size < 128*1024**2, '报告须小于 128 MiB')
        raw = path.read_bytes()
        meta.update(path=str(path.resolve()), sha256=sha256(raw).hexdigest(), encoding=self.args.encoding)
        rows = ((n, s.strip().split('\t')) for n, s in enumerate(raw.decode(self.args.encoding).splitlines(), 1)
                if s.strip())
        _, title = next(rows, (0, []))
        require(title and title[0].strip() == '3DMine块体模型报告', '缺 H 块体模型报告标题')
        _, header = next(rows, (0, []))
        fields = (['Z'] if layered else []) + ['MAT', '体积', '质量']
        require([s.strip() for s in header] == fields, f'预期制表符分隔的 {fields}')
        observed, lines = {}, {}
        for n, cells in rows:
            self.where = f'{label} 第 {n} 行'
            require(len(observed) < GROUP_LIMIT, '报告记录超过 20000 行')
            require(len(cells) == len(fields), '列数不符，检查分隔符')
            row = dict(zip(fields, (s.strip() for s in cells)))
            if row[fields[0]] in ('合计', '总计'):
                require(not layered or not row['MAT'], '合计的 MAT 应为空')
                key = TOTAL
            else:
                band = None
                if layered:
                    parts = re.split('[~～]', row['Z'])
                    require(len(parts) == 2, '需要 下界~上界 格式')
                    band = parse_band(*parts)
                mat = None if layered and row['MAT'] == '小计' else code(row['MAT'])
                key = (band, mat)
            require(key not in observed, f'重复报告行 {key}，前见第 {lines.get(key)} 行')
            pair = tuple(number(row[f]) for f in ('体积', '质量'))
            require(min(pair) >= 0, '体积和质量不能为负')
            require(all(v == v.quantize(Decimal('0.01')) for v in pair),
                    '报告精度超出两位小数，须先核定舍入精度')
            observed[key] = pair
            lines[key] = n
        meta['data_rows'] = len(observed)
        return observed, lines

    def run(self):
        args = self.args
        course = args.mode == 'course'
        if course:
            args.edges, args.interval, args.mat_codes = COURSE_EDGES, 'right', [1, 2]
            args.unit, args.density_unit = 'm', 't/m3'
            args.mat_report = args.native/'47_开采报告.txt'
            args.layer_report = args.native/'58_双面分层.txt'
        require(args.mat_report or args.layer_report, '须给出 MAT 或 Z/MAT 报告')
        require(bool(args.edges) == bool(args.interval) == bool(args.layer_report),
                '分层报告、分档端点与区间规则须同时提供或同时省略')
        self.edges = args.edges or []
        if self.edges:
            require(len(self.edges) >= 2 and all(a < b for a, b in zip(self.edges, self.edges[1:])),
                    '至少两个严格递增的分档端点')
        self.bands = list(zip(self.edges, self.edges[1:]))
        self.codes = set(args.mat_codes)
        require(len(self.codes) == len(args.mat_codes), '重复 MAT 声明')
        if course:
            reference, course_groups = self.course_reference()
            flat = self.centroids('49', args.native/'49_子集回读.txt', reference)
            levels = self.centroids('57', args.native/'57_双面约束80.txt', reference)
            for label, groups in [('49', flat), ('57', levels)]:
                self.groups(label+' 对 41', course_groups, groups, {})
        else:
            flat = levels = self.centroids('btxt', args.btxt)
        if args.mat_report:
            name = '47' if course else 'MAT报告'
            actual, lines = self.report(name, args.mat_report, False)
            sources = {'49': flat, **self.csv_totals} if course else {'btxt': flat}
            for source, raw in sources.items():
                expected = {k: v for k, v in raw.items() if k[0] is None}
                self.groups(name+' 对 '+source, expected, actual, lines, HALF_CENT)
        if args.layer_report:
            name = '58' if course else '分层报告'
            actual, lines = self.report(name, args.layer_report, True)
            sources = {'57': levels, **self.csv_totals} if course else {'btxt': levels}
            for source, raw in sources.items():
                expected = {k: v for k, v in raw.items() if k[0] or k == TOTAL}
                self.groups(name+' 对 '+source, expected, actual, lines, HALF_CENT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in ('course', 'check'):
        p = modes.add_parser(mode)
        p.add_argument('--out', type=Path, required=True, help='须用新目录')
        p.add_argument('--encoding', choices=['gb18030', 'utf-8-sig'], default='gb18030')
        if mode == 'course':
            p.add_argument('--native', type=Path, required=True)
            p.add_argument('--geo', type=Path, required=True)
        else:
            p.add_argument('--btxt', type=Path, required=True)
            p.add_argument('--mat-report', type=Path)
            p.add_argument('--layer-report', type=Path)
            p.add_argument('--edges', type=number, nargs='+')
            p.add_argument('--interval', choices=['right', 'left'], help='right 下开上闭，left 下闭上开')
            p.add_argument('--mat-codes', type=code, nargs='+', required=True)
            p.add_argument('--unit', choices=['m'], required=True)
            p.add_argument('--density-unit', choices=['t/m3'], required=True)
    args = parser.parse_args()
    audit = Audit(args)
    try:
        args.out.mkdir(parents=True, exist_ok=False)
        with localcontext() as context:
            context.prec = 640
            try:
                audit.run()
            except (ValueError, OSError, ArithmeticError) as exc:
                audit.errors.append(f'{audit.where} {exc}'.strip())
            failed = sum(row['判定'] != '通过' for row in audit.rows)
            status = 'BLOCKED' if audit.errors else 'FAIL' if failed else 'PASS'
            summary = dict(status=status, checks=len(audit.rows), failures=failed, errors=audit.errors,
                           arguments=vars(args), inputs=audit.inputs, centroids=audit.stats,
                           report_tolerance=str(HALF_CENT), comparisons=audit.rows)
            with (args.out/'checks.csv').open('x', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=COLUMNS)
                writer.writeheader()
                writer.writerows(audit.rows)
            (args.out/'audit.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str),
                                                encoding='utf8')
    except OSError as exc:
        print(f'BLOCKED 输出目录须为可写的新目录。{exc}', file=sys.stderr)
        return 2
    print(status, f'{len(audit.rows)} 项，{failed} 项不符', *audit.errors, str(args.out))
    return {'PASS': 0, 'FAIL': 1, 'BLOCKED': 2}[status]


if __name__ == '__main__':
    sys.exit(main())
