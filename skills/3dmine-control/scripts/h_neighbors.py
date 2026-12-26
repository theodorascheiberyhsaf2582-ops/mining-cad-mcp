from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations, groupby
import json
import math
from pathlib import Path
import sys

from h_grid import H_FIELDS, number, require, table, triples
from h_samples import inputs, samples
from lab_geo import solve


SCALE = 100000
LIMIT = (36 * SCALE)**2
TOL = D('0.00005')


def fixed(coords):
    scaled = [x * SCALE for x in coords]
    require(all(x == int(x) for x in scaled), '仅支持最多五位小数的点坐标')
    return tuple(map(int, scaled))


def d2(a, b):
    return (a[0]-b[0])**2 + (a[1]-b[1])**2 + 9*(a[2]-b[2])**2


def read_points(path, geo, meta):
    """Read the actual Y,X,Z record, checking its identity against lesson 43."""
    _, rows = samples(geo, meta)['points']
    ref = {r[5]: r for r in rows}
    require(path.stat().st_size <= 1048576, '样点文件过大')
    data = path.read_bytes()
    meta['3ds'] = dict(path=str(path.resolve()), sha256=sha256(data).hexdigest())
    lines = data.decode('gb18030').splitlines()
    require(len(lines)==92 and lines[0].endswith('3DMine String File')
            and lines[1]=='file_version=3DMine_2009' and lines[3].startswith('0,'),
            '应为 H 单层 44 个单点的文本 3DS')
    points = {}
    for i in range(4, len(lines), 2):
        row = next(csv.reader([lines[i]], strict=True))
        require(len(row)==10 and row[0]=='1' and lines[i+1].startswith('0,'), f'点记录异常，行 {i+1}')
        sid, hole = row[6], row[5]
        require(sid in ref and sid not in points, f'样号缺失、重复或未知 {sid}')
        expected = ref[sid]
        xyz = triples(row[j] for j in (2,1,3))
        require(hole==expected[4] and row[7:]==expected[6:] and number(row[4])==number(expected[0])
                and all(abs(x-number(y))<=D('0.000005') for x,y in zip(xyz, expected[1:4])),
                f'组合样身份、区间、品位或坐标不符 {sid}')
        points[sid] = (hole, fixed(xyz), float(row[4]))
    return points


def choices(center, points):
    """Each equal-distance group must fill all possible seats before going farther."""
    ranked = sorted((d2(center, p[1]), sid) for sid,p in points.items())
    groups = [tuple(s for _,s in g) for dist,g in groupby(ranked, key=lambda t:t[0]) if dist<=LIMIT]

    def extend(i, prefix):
        if len(prefix)==8 or i==len(groups):
            require(len(prefix)>=3, '课程样本不足 3')
            yield prefix
            return
        used = Counter(points[s][0] for s in prefix)
        pool = [s for s in groups[i] if used[points[s][0]]<2]
        by_hole = Counter(points[s][0] for s in pool)
        k = min(8-len(prefix), sum(min(n,2-used[h]) for h,n in by_hole.items()))
        for subset in combinations(pool, k):
            counts = Counter(points[s][0] for s in subset)
            if all(used[h]+n<=2 for h,n in counts.items()):
                yield from extend(i+1, prefix+subset)

    yield from extend(0, ())


def gamma(d):
    if d==0:
        return 0.
    u = min(d/45, 1.)
    return .4 + 18*(1.5*u - .5*u**3)


def estimate(center, points, selection):
    chosen = [points[s] for s in selection]
    n = len(chosen)
    distances = [math.sqrt(d2(center,p))/SCALE for _,p,_ in chosen]
    raw = [(distances[0]/d)**2 if d else 1. for d in distances]
    idw = math.fsum(w*g for w,(_,_,g) in zip(raw,chosen))/math.fsum(raw)
    matrix = [[gamma(math.sqrt(d2(p,q))/SCALE) for _,q,_ in chosen]+[1.]
              for _,p,_ in chosen]+[[1.]*n+[0.]]
    rhs = [gamma(d) for d in distances]+[1.]
    solution = solve(matrix,rhs)
    w = solution[:-1]
    ok = math.fsum(a*g for a,(_,_,g) in zip(w,chosen))
    var = math.sumprod(solution,rhs)
    require(abs(math.fsum(w)-1)<1e-8 and var>=-1e-8, '普通克里格无偏性或方差异常')
    return dict(NS=n, NH=len({p[0] for p in chosen}), DMIN=distances[0],
                DAVG=math.fsum(distances)/n, IDW=idw, OK=ok, OKVAR=var)


def read_export(path, method, ore, meta, encoding):
    file_info = meta[method] = {}
    fields, rows = table(path, encoding, True, file_info)
    checks = ['NS','DMIN','DAVG','TFE']
    if 'NH' in fields:
        checks.append('NH')
    if method=='OK' and 'OKVAR' in fields:
        checks.append('OKVAR')
    require(set(checks)<=set(fields), f'{method} 必须有 NS、DMIN、DAVG、TFE')
    result = {}
    for n,row in rows:
        pos = triples(row[k] for k in 'XYZ')
        require(pos in ore and pos not in result, f'{method} 未知或重复质心，行 {n}')
        slot, ref = ore[pos]
        require(triples(row[k] for k in H_FIELDS[3:])==(10,5,2), f'{method} 边长不符，行 {n}')
        for key, expected in dict(SLOT=slot, UNIT=1, MAT=1, DENS=number(ref['密度t每m3'])).items():
            if key in row:
                require(number(row[key])==expected, f'{method} {key} 不符，行 {n}')
        result[pos] = (n, {k:number(row[k]) for k in checks})
    require(len(result)==len(ore), f'{method} 缺块，实际为 {len(result)}')
    file_info['checked'] = checks
    file_info['not_observed'] = [k for k in (['NH','OKVAR'] if method=='OK' else ['NH']) if k not in checks]
    return result


def evaluate(actual, method, options):
    matches = []
    for predicted in options:
        diff = {k:D(str(predicted[method if k=='TFE' else k]))-v for k,v in actual.items()}
        failed = [k for k,x in diff.items() if abs(x)>(0 if k in ('NS','NH') else TOL)]
        matches.append((diff,failed))
    return matches


def indexes(seq):
    return '|'.join(str(k+1) for k in sorted(seq))


def write_csv(path, rows):
    with path.open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def audit(args):
    meta = {}
    ore = inputs(args.geo, meta)
    points = read_points(args.points, args.geo, meta)
    exports = {name:read_export(path,name,ore,meta,args.encoding)
               for name,path in [('IDW',args.idw),('OK',args.ok)] if path}
    require(exports, '至少提供 --idw 或 --ok')
    blocks, candidates = [], []
    by_method = {}
    for method in exports:
        by_method[method] = {
            'fields': {f:dict(first=0, any=0, max_min_abs_error=0.) for f in meta[method]['checked']},
            'unobserved': meta[method]['not_observed'],
            'all_fields_first': 0, 'all_fields_any': 0, 'all_fields_unique': 0, 'unmatched': [],
        }
    counts = Counter()
    conflicts = []
    unmatched = []
    for xyz,(slot, row) in ore.items():
        center = fixed(xyz)
        ids = list(choices(center,points))
        values = [estimate(center,points,seq) for seq in ids]
        counts[len(ids)] += 1
        base = dict(block=row['块号'], SLOT=slot, X=xyz[0], Y=xyz[1], Z=xyz[2])
        block = dict(base, options=len(ids))
        items = [dict(base, option=i+1, samples='|'.join(seq),
                      distances='|'.join(str(math.sqrt(d2(center,points[s][1]))/SCALE) for s in seq), **v)
                 for i,(seq,v) in enumerate(zip(ids,values))]
        common = set(range(len(ids)))
        separate = True
        for method, data in exports.items():
            line, actual = data[xyz]
            block[method+'_line'] = line
            runs = evaluate(actual,method,values)
            valid = {j for j,(_,failed) in enumerate(runs) if not failed}
            common &= valid
            separate &= bool(valid)
            stats = by_method[method]
            for field,obs in actual.items():
                block[method+'_'+field] = obs
                info = stats['fields'][field]
                info['first'] += field not in runs[0][1]
                info['any'] += any(field not in failed for _,failed in runs)
                best = min(abs(diff[field]) for diff,_ in runs)
                info['max_min_abs_error'] = max(info['max_min_abs_error'], float(best))
            stats['all_fields_first'] += 0 in valid
            stats['all_fields_any'] += bool(valid)
            stats['all_fields_unique'] += len(valid)==1
            if not valid:
                stats['unmatched'].append(base['block'])
            block[method+'_matches'] = indexes(valid)
            for item,(diff,failed) in zip(items,runs):
                item.update({method+'_delta_'+k:v for k,v in diff.items()})
                item[method+'_failed'] = '|'.join(failed)
        block['common_matches'] = indexes(common)
        block['common_count'] = len(common)
        if not common:
            unmatched.append(base['block'])
            if separate:
                conflicts.append(base['block'])
        for i,item in enumerate(items):
            item['common'] = int(i in common)
        candidates.extend(items)
        blocks.append(block)
    report = dict(
        scope='课程01，44 个组合样，198 个矿块。固定参数假设下的数值相容性，无法还原 H 内部选样次序。',
        model=dict(search=[36,36,12], angles=[0,0,0], min_samples=3, max_samples=8,
                   max_per_hole=2, power=2, support='centroid', variogram='spherical',
                   ranges=[45,45,15], nugget=.4, partial_sill=18, coord_scale=SCALE,
                   abs_tolerance=str(TOL), counts_exact=True),
        blocks=len(blocks), candidates=len(candidates), options_per_block=dict(sorted(counts.items())),
        ambiguous_search=len(blocks)-counts[1], methods=by_method,
        common_any=len(blocks)-len(unmatched), common_unique=sum(b['common_count']==1 for b in blocks),
        common_missing=unmatched, disjoint_only=conflicts, inputs=meta)
    args.out.mkdir(parents=True, exist_ok=False)
    write_csv(args.out/'blocks.csv',blocks)
    write_csv(args.out/'candidates.csv',candidates)
    (args.out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    return report


def main():
    parser = argparse.ArgumentParser(description='核对 H 课程估值与等距选样，报告数值相容性')
    parser.add_argument('--geo', type=Path, required=True)
    parser.add_argument('--points', type=Path, required=True, help='H 另存的文本点 3DS')
    parser.add_argument('--idw', type=Path, help='IDW 质心回读')
    parser.add_argument('--ok', type=Path, help='OK 质心回读')
    parser.add_argument('--encoding', default='gb18030', help='质心回读编码')
    parser.add_argument('--out', type=Path, required=True, help='新建输出目录')
    args = parser.parse_args()
    try:
        report = audit(args)
    except (ValueError, OSError, LookupError, csv.Error) as exc:
        print('输入或计算失败', exc, file=sys.stderr)
        return 2
    print('候选组数分布',report['options_per_block'])
    for method, stats in report['methods'].items():
        print(method,'全字段首组/任一组/唯一组',stats['all_fields_first'],
              stats['all_fields_any'],stats['all_fields_unique'],'未观察',stats['unobserved'])
    print('所有回读同组相容',report['common_any'],'/',report['blocks'],'唯一',report['common_unique'])
    return int(bool(report['common_missing']))


if __name__=='__main__':
    sys.exit(main())
