"""Audit axis-aligned 3DMine H centroid text against an explicitly defined lattice."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import re
import sys


H_FIELDS = ['X', 'Y', 'Z', 'X长度', 'Y长度', 'Z长度']
AXES = 'XYZ'
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?')
# Limits also bound diagnostic reports for malformed or duplicate data.
LIMIT = 500_000


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def number(value):
    s = value.strip()
    require(len(s) <= 80 and NUMBER.fullmatch(s), f'需要有限十进制数，读到 {value!r}')
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f'非法数值 {value!r}') from None
    require(abs(d.as_tuple().exponent) <= 48 and len(d.as_tuple().digits) <= 36,
            f'超出支持精度 {value!r}')
    return d


def triples(values):
    return tuple(map(number, values))


def assignments(values):
    result = {}
    for pair in values:
        key, sep, val = pair.partition('=')
        require(sep and key and val and key not in result, f'应逐次指定不重复的 列名=值，读到 {pair!r}')
        result[key] = val
    return result


def table(path, encoding, native, meta):
    require(path.stat().st_size < 128 * 1024**2, '单表上限为 128 MiB')
    data = path.read_bytes()
    meta.update(path=str(path.resolve()), sha256=sha256(data).hexdigest(), encoding=encoding)
    require(len(data) < 128 * 1024**2, '单表上限为 128 MiB')
    lines = data.decode(encoding).splitlines()
    require(len(lines) >= (3 if native else 2), f'{path} 缺表头或数据行')
    require(len(lines) <= LIMIT + (2 if native else 1), f'单表数据行超过 {LIMIT}')
    # Physical line numbers are required. Embedded record separators are unsupported.
    def read_line(n):
        try:
            return next(csv.reader([lines[n-1]], strict=True))
        except csv.Error as exc:
            raise ValueError(f'{path} 第 {n} 行 CSV 错误 {exc}') from exc

    if native:
        row = read_line(1)
        require(len(row) == 2 and row[0].strip() == '3DMine块体模型'
                and row[1].strip().startswith('旋转角度'), 'H 第 1 行模型或旋转声明缺失')
        angle = row[1].strip()[len('旋转角度'):]
        meta['rotation_deg'] = angle
        require(number(angle) == 0, f'H 第 1 行旋转角度为 {angle}，仅支持 0°')
    head = 2 if native else 1
    fields = [s.strip() for s in read_line(head)]
    if native:
        require(lines[1].endswith(',') and fields[-1] == '', 'H 第 2 行表头缺末尾逗号')
        fields.pop()
    meta['fields'] = fields
    require(fields and all(fields) and len({k.casefold() for k in fields}) == len(fields),
            f'{path} 第 {head} 行表头有空列或重复列')
    if native:
        require(fields[:6] == H_FIELDS, f'H 第 2 行必须以 {H_FIELDS} 开头')
    meta['data_rows'] = len(lines) - head

    def records():
        for n in range(head + 1, len(lines) + 1):
            row = read_line(n)
            # H records always end in a delimiter in the observed dialect.
            if native:
                require(lines[n-1].endswith(','), f'{path} 第 {n} 行缺末尾逗号')
                row.pop()
            require(len(row) == len(fields), f'{path} 第 {n} 行列数 {len(row)}，应为 {len(fields)}')
            yield n, dict(zip(fields, row))

    return fields, records()


class Grid:
    def __init__(self, args):
        require(args.unit == 'm', '坐标和边长仅支持 m，不换算')
        require((args.ref_unit == 'm') if args.ref else args.ref_unit is None,
                '有参考表须声明 --ref-unit m，无参考表请省略')
        self.lo, self.hi, self.cell = map(triples, (args.origin, args.end, args.cell))
        self.shape = tuple(self.dimension(*v) for v in zip(AXES, self.lo, self.hi, self.cell))
        self.total = math.prod(self.shape)
        require(self.total <= LIMIT, f'范围超过 {LIMIT} 格，请按已界定的教学范围另取样')
        self.volume = math.prod(self.cell)
        self.axes = tuple(range(n) for n in self.shape)

    @staticmethod
    def dimension(axis, lo, hi, cell):
        require(cell > 0 and hi > lo and (hi-lo) % cell == 0,
                f'{axis} 原点至上界须为正，且为正格长的整数倍')
        return int((hi-lo) // cell)

    def ranges(self, center, size):
        result = []
        for axis, x, length, lo, hi, step in zip(AXES, center, size, self.lo, self.hi, self.cell):
            a, b = x - length/2, x + length/2
            require(length > 0 and length % step == 0, f'{axis} 边长 {length} 非正或非整倍')
            require(lo <= a and b <= hi, f'{axis} 越界 [{a}, {b}]')
            require((a-lo) % step == 0 and (b-lo) % step == 0, f'{axis} 边界未对齐 [{a}, {b}]')
            result.append(range(int((a-lo)//step), int((b-lo)//step)))
        return result

    def center(self, key):
        return tuple(x+(2*i+1)*s/2 for x,i,s in zip(self.lo, key, self.cell))


def ref_schema(fields):
    lookup = {name.casefold(): name for name in fields}
    axes = [[lookup[k] for k in keys] for keys in ('xyz', 'enz') if set(keys) <= lookup.keys()]
    require(len(axes) == 1, '参考表应有唯一一组 E,N,Z 或 x,y,z')
    dims = [lookup[k] for k in ('dx','dy','dz') if k in lookup]
    require(len(dims) in (0, 3), '参考表 dx,dy,dz 须完整')
    ids = [lookup[k] for k in ('块号', 'id') if k in lookup]
    return axes[0], dims, ids


def matching(args, attrs, fields):
    mapping = assignments(args.map)
    tolerances = {k:number(v) for k,v in assignments(args.tol).items()}
    expect = assignments(args.expect)
    text = set(args.text) | {k for k in attrs if k.casefold() in ('id', '块号')}
    for names in (mapping, tolerances, expect, text):
        require(set(names) <= set(attrs), f'H 未找到属性 {set(names)-set(attrs)}')
    require(not (set(tolerances) & text), '文本不能设数值容差')
    require(not any(k.upper() in ('SLOT','CODE','UNIT','MAT','CAT') for k in tolerances),
            '编号与分类码不得设容差')
    require(all(v >= 0 for v in tolerances.values()), '属性容差须非负')
    require(not (set(tolerances) - set(expect)) or fields and not args.geometry_only,
            '容差须有对照值或对应参考列')
    if not fields or args.geometry_only:
        require(not mapping, '指定列映射需要启用属性对照')
    else:
        lookup = {name.casefold():name for name in fields}
        for name in attrs:
            mapping.setdefault(name, lookup.get(name.casefold()))
            require(mapping[name] in fields, f'请指定 --map {name}=参考列，或显式 --geometry-only')
        require(len(set(mapping.values())) == len(mapping), '同一参考列不得重复映射')
    for key, val in expect.items():
        if key not in text:
            number(val)
    return mapping, tolerances, expect, text


def equal(name, raw, other, tolerances, text):
    if name in text:
        return raw == other
    if name.upper() in ('SLOT','CODE') and any(re.match(r'[+-]?0[0-9]', s.strip()) for s in (raw, other)):
        return raw == other
    a, b = number(raw), number(other)
    # Never turn a negative missing-value code into grade zero via tolerance.
    if a < 0 or b < 0:
        return a == b
    return abs(a-b) <= tolerances.get(name, 0)


def write_csv(dest, headers, rows):
    with dest.open('x', encoding='utf-8-sig', newline='') as stream:
        out = csv.writer(stream)
        out.writerow(headers)
        out.writerows(rows)

def audit(args, result):
    g = Grid(args)
    result.update(origin=g.lo, end=g.hi, cell=g.cell, shape=g.shape, capacity=g.total,
                  capacity_m3=g.total*g.volume, mode=args.mode, unit=args.unit,
                  ref_unit=args.ref_unit, h={})
    h_fields, h_rows = table(args.input, args.encoding, True, result['h'])
    attrs = h_fields[6:]
    if args.fields is not None:
        require(attrs == args.fields, f'H 属性名或顺序不同，期望 {args.fields}，实际 {attrs}')
    r_fields, r_rows, r_ids = [], [], []
    if args.ref:
        result['ref'] = {}
        r_fields, r_rows = table(args.ref, args.ref_encoding, False, result['ref'])
        r_xyz, r_dims, r_ids = ref_schema(r_fields)
        result['ref'].update(axes=r_xyz, sizes=r_dims, identifiers=r_ids)
    mapping, tol, expect, text = matching(args, attrs, r_fields)
    result.update(mapping=mapping, tolerance=tol, expect=expect, text=sorted(text),
                  reference_attributes_compared=bool(mapping))

    errors = Counter()
    blocks = {}
    owners, references = defaultdict(list), defaultdict(list)
    details = defaultdict(Counter)
    samples = {}
    issues = []
    size_count = Counter()
    total_expanded = 0
    raw_volume = Decimal(0)
    values = {k: Counter() for k in attrs}

    def issue(kind, line='', other='', note='', *, more_lines=()):
        errors[kind] += 1
        affected = [line] if line else more_lines
        issues.append((kind,'|'.join(map(str,affected)),other,note))
        for n in affected:
            details[n][kind] += 1
            samples.setdefault(n, note)

    for line, row in h_rows:
        blocks[line] = (row,0)
        for k in attrs:
            raw = row[k]
            values[k][raw] += 1
            try:
                require(raw.strip(), f'{k} 空白')
                if k not in text:
                    number(raw)
                if k in expect and not equal(k, raw, expect[k], tol, text):
                    issue('常量不符', line, note=f'{k}={raw} 应为 {expect[k]}')
            except ValueError as exc:
                issue('H属性异常', line, note=f'{k} {exc}')
        try:
            center = triples(row[k] for k in H_FIELDS[:3])
            size = triples(row[k] for k in H_FIELDS[3:])
            ranges = g.ranges(center, size)
        except ValueError as exc:
            issue('H几何异常', line, note=str(exc))
            continue
        count = math.prod(map(len, ranges))
        total_expanded += count
        require(total_expanded <= 2*LIMIT, '展开包含重复格超过安全上限')
        raw_volume += math.prod(size)
        size_count[size] += 1
        blocks[line] = (row,count)
        for key in product(*ranges):
            owners[key].append(line)

    ids_seen = defaultdict(dict)
    bad_identifiers = set()
    for rn, r in r_rows:
        for field in r_ids:
            uid = r[field]
            if not uid.strip() or uid in ids_seen[field]:
                bad_identifiers.add(rn)
                if uid in ids_seen[field]:
                    bad_identifiers.add(ids_seen[field][uid])
                issue('参考编号异常', other=rn,
                      note=f'{field}={uid!r} 空白或重复，前行 {ids_seen[field].get(uid,"")}')
            ids_seen[field][uid] = rn
        try:
            point = triples(r[k] for k in r_xyz)
            if r_dims:
                require(triples(r[k] for k in r_dims) == g.cell, '参考格长不同')
            if '体积m3' in r:
                require(number(r['体积m3']) == g.volume, '参考格体积不同')
            idx = tuple(rng.start for rng in g.ranges(point, g.cell))
        except ValueError as exc:
            issue('参考几何异常', other=rn, note=str(exc))
            continue
        references[idx].append((rn, r))

    def comparison():
        counts = Counter()
        invalid_lines = set(details)
        for key in product(*g.axes):
            hs, rs = owners.get(key, []), references.get(key, [])
            xyz = g.center(key)
            desc = ','.join(map(str, xyz))
            flags = []
            h_line = hs[0] if len(hs)==1 else ''
            r_line, refrow = rs[0] if len(rs)==1 else ('', {})
            hrow = blocks[h_line][0] if h_line else {}
            if h_line in invalid_lines:
                flags.append('H属性或常量异常')
            if r_line in bad_identifiers:
                flags.append('参考编号异常')

            def error(kind, note=''):
                flags.append(kind)
                issue(kind, other='|'.join(str(n) for n,_ in rs),
                      note=f'{desc} {note}'.rstrip(), more_lines=hs)

            if not hs:
                counts['uncovered'] += 1
                if args.mode=='full' or rs:
                    error('H缺格')
            elif len(hs)>1:
                error('H重叠')
            if args.ref:
                if not rs and (args.mode=='full' or hs):
                    error('参考缺格')
                elif len(rs)>1:
                    error('参考重格','参考行 '+','.join(str(rn) for rn,_ in rs))
                if h_line and r_line:
                    counts['paired'] += 1
                    for k, rk in mapping.items():
                        try:
                            same = equal(k,hrow[k],refrow[rk],tol,text)
                        except ValueError:
                            same = False
                        if not same:
                            error('属性差异.'+k, f'{k}={hrow[k]!r}，参考 {rk}={refrow[rk]!r} 行{r_line}')
            if flags:
                counts['conflict_cells'] += 1
            elif hs:
                counts['clean_cells'] += 1
            yield [*key,*xyz,'|'.join(map(str,hs)), '|'.join(str(n) for n,_ in rs),
                   '|'.join(flags) if flags else ('覆盖' if hs else '子集外'),
                   *(hrow.get(k,'') for k in attrs),*(refrow.get(k,'') for k in ref_keys)]
        result.update({k:counts[k] for k in ('paired','uncovered','conflict_cells','clean_cells')})

    ref_keys = list(dict.fromkeys([*r_ids,*mapping.values()]))
    write_csv(args.out/'cells.csv', ['i','j','k','x','y','z','H行','参考行','检查',
                                    *('H.'+k for k in attrs),*('参考.'+k for k in ref_keys)], comparison())
    write_csv(args.out/'blocks.csv', ['H行', *h_fields, '展开格数', '差异次数', '首个问题'],
              ([n, *r.values(), count, json.dumps(details[n],ensure_ascii=False), samples.get(n,'')]
               for n,(r,count) in blocks.items()))
    write_csv(args.out/'issues.csv', ['问题','H行','参考行','详情'], issues)
    result.update(issues=errors, valid_sizes=[dict(size=k,blocks=v) for k,v in size_count.items()],
                  expanded_with_repeats=total_expanded, valid_blocks_m3_with_repeats=raw_volume,
                  covered=len(owners), covered_m3=len(owners)*g.volume, ref_cells=len(references),
                  blocks_with_issues=sum(bool(v) for v in details.values()),
                  attributes={k:dict(distinct=len(c), top10=c.most_common(10)) for k,c in values.items()})
    result['ok'] = not errors
    unresolved = [f'{kind}，参考行 {rn or "无"}，{note}' for kind,h,rn,note in issues if not h]
    lines = [f'H 第 {n} 行，{count} 格，{dict(details[n])}。{samples[n]}'
             for n,(_,count) in blocks.items() if details[n]]
    if unresolved:
        lines.append(f'另有 {len(unresolved)} 项无对应 H 行，以下最多列 10 项。')
        lines.extend(unresolved[:10])
    return lines


def main():
    p = argparse.ArgumentParser(allow_abbrev=False,
                                description='核查 H 版两行表头质心导出。边界必须精确对齐，属性容差只对指定列有效。')
    p.add_argument('input', type=Path, help='H 版质心 TXT')
    p.add_argument('out', type=Path, help='必须为新目录')
    for name, label in [('origin','范围下界'),('end','范围上界'),('cell','基本格长度')]:
        p.add_argument('--'+name, nargs=3, required=True, metavar=('X','Y','Z'), help=label)
    p.add_argument('--unit', required=True, help='确认 H 的坐标和边长为 m')
    p.add_argument('--mode', choices=('full','subset'), default='full')
    p.add_argument('--encoding', default='gb18030')
    p.add_argument('--fields', nargs='*', help='断言 H 全部属性名及顺序，留空断言无属性')
    p.add_argument('--ref', type=Path, help='逐基本格参考 CSV')
    p.add_argument('--ref-unit', help='有参考表时确认坐标和边长为 m')
    p.add_argument('--ref-encoding', default='utf-8-sig')
    p.add_argument('--geometry-only', action='store_true', help='不与参考表比属性，仍执行 --expect')
    for name, label in [('map','H列=参考列，默认同名'), ('expect','H列=全表期望值'),
                        ('tol','H列=绝对数值容差，默认 0'), ('text','按原字符串精确比较的 H 列')]:
        p.add_argument('--'+name, action='append', default=[], help=label+'，可重复')
    args = p.parse_args()
    try:
        args.out.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        p.error(str(exc))
    result = dict(ok=False, arguments=sys.argv[1:])
    try:
        with localcontext() as ctx:
            ctx.prec = 512
            differences = audit(args, result)
        summary = [f'核对{"通过" if result["ok"] else "有差异"}，{args.mode}，长度 m，体积 m³。',
                   f'H 共 {result["h"]["data_rows"]} 行，覆盖 {result["covered"]}/{result["capacity"]} 格，'
                   f'去重覆盖体积 {result["covered_m3"]} m³。未覆盖 {result["uncovered"]} 格。',
                   f'参考表 {args.ref or "未提供"}，唯一配对 {result["paired"]} 格。',
                   f'比对属性 {result["mapping"] or "无"}，常量断言 {result["expect"] or "无"}。',
                   f'问题 {dict(result["issues"]) or "无"}。各问题逐项见 issues.csv。', *differences]
        if args.mode == 'subset' and not args.ref:
            summary.append('未提供目标子集，无法确定是否漏选或多选。')
        code = 0 if result['ok'] else 1
    except (OSError, ValueError, LookupError, csv.Error, ArithmeticError) as exc:
        result['ok'] = False
        result['fatal'] = str(exc)
        summary = [f'无法完成核对，{exc}。请勿采信同目录中间表。']
        code = 2
    (args.out/'summary.txt').write_text('\n'.join(summary)+'\n',encoding='utf-8-sig')
    (args.out/'report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str)+'\n',
                                         encoding='utf-8')
    print(summary[0], args.out)
    return code


if __name__ == '__main__':
    sys.exit(main())
