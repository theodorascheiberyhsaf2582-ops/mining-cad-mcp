"""Prepare 3DMine H text inputs and compare centroid estimates for lesson 01."""
import argparse
import csv
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
import math
import json
from pathlib import Path
import sys

from check_drillholes import check
from h_grid import H_FIELDS, number, require, table, triples

DRILL = {
    "collar": ("定位表", "孔号 东坐标 北坐标 孔口高程 终孔深度", "工程号 开孔坐标E 开孔坐标N 开孔坐标R 最大孔深"),
    "survey": ("测斜表", "孔号 测深 方位角 倾角", "工程号 深度 方位角 倾角"),
    "assay": ("化验表", "孔号 从 至 品位", "工程号 从 至 TFE"),
    "lith": ("岩性表", "孔号 从 至 岩性", "工程号 从 至 岩性名称"),
}
EST = {"ok": "45_OK估值.csv", "idw": "47_IDW估值.csv"}


def source(path, meta):
    record = meta.setdefault(str(path.name), {})
    fields, rows = table(path, 'utf-8-sig', False, record)
    return [row for n, row in rows]


def xyz(row):
    return triples(row[k] for k in "ENZ")


def indexed(rows, key):
    result = {r[key]: r for r in rows}
    require(result and '' not in result and len(result) == len(rows), f'{key}重复或缺失')
    return result


def inputs(geo, meta):
    full = source(geo/'41_全模型.csv', meta)
    indexed(full, '块号')
    blocks = indexed(source(geo/'44_待估块.csv', meta), '块号')
    ore = {}
    for slot, r in enumerate(full, 1):
        if r['材料'] != 'ORE':
            continue
        uid, point = r['块号'], xyz(r)
        require(point not in ore and uid in blocks and point == xyz(blocks[uid]), f'矿块坐标不符 {uid}')
        require(r['入选']=='1' and number(r['体积m3'])==number(blocks[uid]['体积m3'])==100
                and number(r['密度t每m3'])*100==number(r['吨位t'])>0, f'体积或吨位 {uid}')
        require(all(blocks[uid][k+'品位百分数']=='' for k in ('OK','IDW')), f'待估表已有品位 {uid}')
        ore[point] = (slot, r)
    require(len(full)==1440 and len(ore)==len(blocks)==198, '仅适配课程01默认网格与矿块')
    return ore


def samples(geo, meta):
    holes = geo/'39_校正'
    _, collars, issues = check(holes)
    require(not issues, f'钻孔预检异常 {issues[:2]}')
    groups = {}
    for label, (name, keys, dest) in DRILL.items():
        f = holes/(name+'.csv')
        require(f.read_bytes()==(geo/'35_四表'/f.name).read_bytes(), f'原表与校正表不同，请先复查 {name}')
        rows = source(f, meta)
        require({r['孔号'] for r in rows} == set(collars), f'{name}孔号集合不符')
        groups[label] = (dest.split(), [[r[k] for k in keys.split()] for r in rows])
    raw = source(geo/'43_组合样.csv', meta)
    indexed(raw,'样号')
    require(len(raw)==len({xyz(r) for r in raw})==44 and len(collars)==10
            and {r['孔号'] for r in raw}==set(collars), '仅适配课程01默认组合样')
    intervals = defaultdict(list)
    for r in raw:
        hole, sid = r['孔号'], r['样号']
        a,b,length,grade = map(number,(r['从'],r['至'],r['长度'],r['品位百分数']))
        require(0<=a<b<=collars[hole][1] and 0<length<=2 and abs(b-a-length)<D('1e-8')
                and 0<=grade<=100, f'样品区间或品位异常 {sid}')
        weighted = D(0)
        covered = D(0)
        for h, start, end, value in groups['assay'][1]:
            if h == hole:
                overlap = max(D(0), min(b,number(end)) - max(a,number(start)))
                weighted += overlap * number(value)
                covered += overlap
        require(covered==b-a and abs(weighted/covered-grade)<=D('1e-9'), f'组合品位回算异常 {sid}')
        intervals[hole].append((a,b))
    for hole, spans in intervals.items():
        spans.sort()
        require(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])), f'{hole} 样段重叠')
    groups['points'] = ('TFE X Y Z HOLE SID FROM TO LEN'.split(),
                        [[r[k] for k in '品位百分数 E N Z 孔号 样号 从 至 长度'.split()] for r in raw])
    # Both itext layouts below are retained only for reproducing field corruption on H.
    # Use the STR interchange below and verify native readback before estimating.
    groups['xyz_first'] = ('X Y Z TFE HOLE SID FROM TO LEN'.split(),
            [[*(format(number(r[k]),'.12f') for k in 'ENZ'),*(r[k] for k in '品位百分数 孔号 样号 从 至 长度'.split())] for r in raw])
    groups['xyzt'] = ('X Y Z TFE'.split(), [[r[k] for k in ('E','N','Z','品位百分数')] for r in raw])
    meta['samples'] = dict(total=len(raw), holes=len(collars), grade_range=[
        str(fn(number(r['品位百分数']) for r in raw)) for fn in (min,max)])
    return groups


def prepare(geo, out):
    meta = {}
    groups = samples(geo, meta)
    ore = inputs(geo, meta)
    out.mkdir(parents=True, exist_ok=False)
    for label, (head, rows) in groups.items():
        require(all(x.strip() and not set(x).intersection(',\t\r\n"') for row in rows for x in row), label)
        for suffix, sep in [('',','), ('_tab','\t')]:
            for raw in ('','_raw'):
                f = out/(label+suffix+raw+'.txt')
                with f.open('x', encoding='gb18030', newline='') as stream:
                    writer = csv.writer(stream, delimiter=sep)
                    if not raw:
                        writer.writerow(head)
                    writer.writerows(rows)
        print(label,len(rows),','.join(head))
    # One point per string, Y before X, attributes TFE HOLE SID FROM TO LEN.
    # Preserve the source precision. Native 3DS and STR saves may quantize separately.
    with (out/'samples.str').open('x',encoding='gb18030',newline='') as stream:
        stream.write('COMPOSITES 44\r\n0,0.000,0.000,0.000,0.000,0.000,0.000\r\n')
        for g,x,y,z,hole,sid,a,b,l in groups['points'][1]:
            stream.write(f'1,{y},{x},{z},{g},{hole},{sid},{a},{b},{l}\r\n0,0.000,0.000,0.000,\r\n')
        stream.write('0, 0.000, 0.000, 0.000, END\r\n')
    (out/'先读.txt').write_text('实机先用 samples.str 并复开核验。points 与 xyz_first 系列仅供复现实测导入错误。'
            '切勿用有差异的数据估值。其余表头与指令见技能 references/h-samples.md。',encoding='utf-8-sig')
    fields = H_FIELDS + 'SLOT UNIT MAT DENS TFE'.split()
    with (out/'ore.txt').open('x',encoding='gb18030',newline='') as stream:
        stream.write('3DMine块体模型,旋转角度0.0000\r\n '+','.join(fields)+',\r\n')
        for slot,r in ore.values():
            stream.write(','.join([r['E'],r['N'],r['Z'],'10','5','2',str(slot),'1','1',r['密度t每m3'],'-1'])+',\r\n')
    print('ore',len(ore),','.join(fields))
    (out/'sources.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')



def references(geo, ore, method, meta):
    pts = samples(geo, meta)['points'][1]
    lookup = {row[5]: row for row in pts}
    params = (geo/'参数.json').read_bytes()
    p = json.loads(params.decode('utf-8-sig'))
    meta['参数.json'] = dict(sha256=sha256(params).hexdigest(), params=p)
    require(all(p[k]==v for k,v in dict(power=2,radius=36,vertical_ratio=3,range=45,
            nugget=0.4,partial_sill=18,composite=2,block_z=2).items()), '需课程01默认估值参数')
    refs = indexed(source(geo/EST[method],meta),'块号')
    neighbors = defaultdict(list)
    for row in source(geo/'45_47_邻样权重.csv',meta):
        neighbors[row['块号']].append(row)
    require(set(refs)==set(neighbors)=={r['块号'] for slot,r in ore.values()}, '参考表或邻样表块号不匹配')
    # Replicate the specified distance and sample-ID order without reading reference weights.
    sample_xyz = {sid: (float(v[1]),float(v[2]),3*float(v[3])) for sid,v in lookup.items()}
    meta['ties'] = {}
    for pt, (slot, block) in ore.items():
        uid = block['块号']
        r = refs[uid]
        rows = neighbors[uid]
        holes = Counter(n['孔号'] for n in rows)
        require(xyz(r)==pt and r['状态']=='已估' and 3<=len(rows)==number(r['样数'])<=8
                and len(holes)==number(r['孔数'])>=2 and max(holes.values())<=2
                and len(indexed(rows,'样号'))==len(rows), f'参考位置或选样异常 {uid}')
        center = (float(pt[0]),float(pt[1]),3*float(pt[2]))
        by_hole = defaultdict(list)
        for sid, location in sample_xyz.items():
            h = math.dist(center,location)
            if h<=36:
                by_hole[lookup[sid][4]].append((h,sid))
        pools = [sorted(items) for items in by_hole.values()]
        eligible = sorted(item for pool in pools for item in pool[:2])
        require({sid for _,sid in eligible[:8]}=={n['样号'] for n in rows}, f'参考邻样集合不符 {uid}')
        ties = [pool[1][1]+'/'+pool[2][1] for pool in pools if len(pool)>2
                and pool[1] in eligible[:8] and abs(pool[1][0]-pool[2][0])<=1e-10]
        if len(eligible)>8 and abs(eligible[7][0]-eligible[8][0])<=1e-10:
            ties.append('8:'+eligible[7][1]+'/'+eligible[8][1])
        if ties:
            meta['ties'][uid] = ties
        total = weighted = D(0)
        for n in rows:
            v = lookup[n['样号']]
            delta = [x-y for x,y in zip(pt,triples(v[1:4]))]
            dist = (delta[0]**2+delta[1]**2+9*delta[2]**2).sqrt()
            require(n['孔号']==v[4] and number(n['样品位'])==number(v[0])
                    and dist<=36 and abs(dist-number(n['椭球距m']))<D('1e-8'), f'邻样异常 {uid}')
            w = number(n[method.upper()+'权'])
            total += w
            weighted += w*number(v[0])
        require(abs(total-1)<D('1e-10') and abs(weighted-number(r['品位百分数']))<D('1e-9'),
                f'参考权重或品位异常 {uid}')
    return refs


def stats(values):
    if not values:
        return None
    return dict(n=len(values),lo=min(values),hi=max(values),mean=sum(values)/len(values))


def compare(args):
    meta = {}
    ore = inputs(args.geo, meta)
    refs = references(args.geo, ore, args.method, meta)
    result = dict(method=args.method, field=args.field, sources=meta, export={}, full=args.full,
                  digits=args.digits, sentinel=args.sentinel, sample_count_field=args.count)
    fields, records = table(args.input, args.encoding, True, result['export'])
    require(args.field in fields[6:] and (not args.count or args.count in fields[6:]), '找不到品位或样数列')
    require(args.field not in ('SLOT','UNIT','MAT','DENS',args.count), '品位字段不能与检查字段重名')
    present = [k for k in ('SLOT','UNIT','MAT','DENS') if k in fields]
    result['identity_columns'] = present
    all_blocks = {}
    if args.full:
        full = source(args.geo/'41_全模型.csv',meta)
        all_blocks = {xyz(r):(slot,r) for slot,r in enumerate(full,1)}
        require(len(all_blocks)==1440, '全模型坐标重复')
    grouped = defaultdict(list)
    for line, r in records:
        grouped[triples(r[k] for k in 'XYZ')].append((line,r))
    quantum = D(1).scaleb(-args.digits)
    sentinel = number(args.sentinel)
    require(sentinel<0, '未估标记必须为负数。0 单独标记为疑似未估')
    issues, counts = Counter(), Counter()
    pairs, details = [], []
    expected = all_blocks if args.full else ore
    for point in sorted(set(expected) | set(grouped)):
        target = expected.get(point)
        block_id = target[1]['块号'] if target else ''
        ref = refs.get(block_id)
        baseline = number(ref['品位百分数']) if ref else ''
        actuals = grouped.get(point, [])
        if not actuals:
            issues['缺块'] += 1
            details.append([block_id,*point,'','缺块','',baseline,'','','',''])
            continue
        for line, row in actuals:
            flags = []
            value = row[args.field].strip()
            count = row[args.count] if args.count else ''
            diff = ''
            if len(actuals)>1:
                flags.append('重复行')
            if not target:
                flags.append('多余块')
            if triples(row[k] for k in H_FIELDS[3:])!=(10,5,2):
                flags.append('边长不符')
            if target:
                slot, block = target
                mat = block['材料']
                checks = dict(SLOT=slot,UNIT=('ORE','FOOT','HANG','Q','AIR','DEEP').index(mat)+1,
                              MAT=1 if ref else 2 if block['入选']=='1' else 0,
                              DENS=number(block['密度t每m3'] or '-1'))
                for key in present:
                    if number(row[key])!=checks[key]:
                        flags.append(key+'不符')
            if args.count and ref and (not count.strip() or number(count)!=number(ref['样数'])):
                flags.append('样数不符')
            if not target or len(actuals)>1:
                status = '不配对'
            elif not ref:
                status = '非矿块'
                if not value or number(value)!=sentinel:
                    flags.append('非矿块变动')
            elif not value or number(value)==sentinel:
                status = '未估'
            elif number(value)==0:
                status = '零值待查'
            elif not 0<number(value)<=100:
                status = '越界'
            else:
                grade = number(value)
                diff = grade-baseline
                pairs.append((grade,baseline,diff,block_id))
                if not diff:
                    status = '相同'
                elif abs(diff)<=quantum/2 and grade==grade.quantize(quantum):
                    status = '舍入可解释'
                elif abs(diff)<=quantum/2:
                    status = '精度内微差'
                else:
                    status = '超出舍入'
            counts[status] += 1
            issues.update(flags)
            details.append([block_id,*point,line,status,value,baseline,diff,count,
                            ref['样数'] if ref else '','|'.join(flags)])
    errors = [t[2] for t in pairs]
    result.update(status=dict(counts),issues=dict(issues),paired=len(pairs),
                  h=stats([t[0] for t in pairs]),ref_paired=stats([t[1] for t in pairs]),
                  ref_all=stats([number(r['品位百分数']) for r in refs.values()]),
                  tolerance_pp=quantum/2, ok=not issues and len(pairs)==len(ore)
                  and not counts['超出舍入'])
    if errors:
        worst = max(pairs,key=lambda x:abs(x[2]))
        result.update(bias_pp=sum(errors)/len(errors), mae_pp=sum(map(abs,errors))/len(errors),
                      rmse_pp=(sum(d*d for d in errors)/len(errors)).sqrt(),
                      max_abs_pp=abs(worst[2]),worst_id=worst[3])
    args.out.mkdir(parents=True,exist_ok=False)
    with (args.out/'detail.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow('块号 X Y Z H行号 状态 H品位% 参考品位% 差值百分点 H样数 参考样数 核查项 等距候选'.split())
        for item in details:
            writer.writerow([*item, '|'.join(meta['ties'].get(item[0], []))])
    (args.out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    print(args.method, args.field, f'有效矿块 {len(pairs)}/{len(ore)}', dict(counts), dict(issues))
    if errors:
        print('H范围',result['h']['lo'],result['h']['hi'],'平均偏差、MAE、RMSE、最大绝对差（百分点）',
              *(f'{result[k]:.8f}' for k in ('bias_pp','mae_pp','rmse_pp','max_abs_pp')),worst[3])
    return 0 if result['ok'] else 1


def point_check(args):
    """Compare a plain point export in arbitrary order. Only explicit numeric columns."""
    meta = {}
    fields, rows = samples(args.geo, meta)['points']
    requested = [*args.cols,args.hole,args.sid]
    cols = [i for i in requested if i is not None]
    require(min(cols)>=0 and len(set(cols))==len(cols) and args.skip>=0, '列号和跳行需非负，列不能重复')
    require(args.input.stat().st_size<=4*1024*1024, '仅用于小型课程点表')
    data = args.input.read_bytes()
    lines = data.decode(args.encoding).splitlines()
    require(len(lines)>args.skip and len(lines)-args.skip<=1000, '需要1至1000条样品记录')
    xyz_tol = D(1).scaleb(-args.coord_digits)/2
    tfe_tol = D(1).scaleb(-args.digits)/2
    ref = {row[5]:dict(zip(fields,row)) for row in rows}
    coords = {sid:triples(r[k] for k in 'XYZ') for sid,r in ref.items()}
    found = Counter()
    details = []
    issues = Counter()
    sep = ',' if args.sep=='comma' else '\t'
    numbered=list(enumerate(lines[args.skip:],args.skip+1))
    native=getattr(args,'native',None)
    if native:
        require(args.skip==0 and args.sep=='comma' and args.cols==[2,1,3,4] and
                args.hole==5 and args.sid==6,'只支持单层 44 点的实测格式，指定 --cols 2 1 3 4 --hole 5 --sid 6')
        if native=='3ds':
            require(len(lines)>4 and lines[0].endswith('3DMine String File') and lines[1]=='file_version=3DMine_2009'
                    and lines[3].startswith('0,'),'仅支持 H 版另存的文本点 3DS')
            numbered=numbered[4:]
        else:
            require(len(lines)>3 and lines[1].startswith('0,') and lines[-1].strip().endswith('END'),'STR 头尾异常')
            numbered=numbered[2:-1]
        require(len(numbered)>0 and len(numbered)%2==0 and all(v.startswith('0,') for n,v in numbered[1::2])
                and all(v.startswith('1,') for n,v in numbered[::2]), '要求单点与结束行交替，不能含线或多子层')
        numbered=numbered[::2]
    for n,line in numbered:
        r = next(csv.reader([line],delimiter=sep,strict=True))
        require(len(r)>max(cols),f'第 {n} 行列数不足')
        x,y,z,grade = map(number,(r[k] for k in args.cols))
        hits = [sid for sid,pt in coords.items()
                if all(abs(a-b)<=xyz_tol for a,b in zip(pt,(x,y,z)))]
        flags = []
        sid = hits[0] if len(hits)==1 else ''
        difference = ''
        if not sid:
            flags.append('位置无匹配' if not hits else '位置不唯一')
        else:
            found[sid]+=1
            if found[sid]>1:
                flags.append('重复样点')
            source_row = ref[sid]
            difference = grade-number(source_row['TFE'])
            if abs(difference)>tfe_tol:
                flags.append('品位超差')
            if args.hole is not None and r[args.hole].strip()!=source_row['HOLE']:
                flags.append('孔号不符')
            if args.sid is not None and r[args.sid].strip()!=sid:
                flags.append('样号不符')
            if native:
                if len(r)!=10 or any(r[j].strip()!=source_row[k] for j,k in enumerate(['FROM','TO','LEN'],7)):
                    flags.append('样长或区间不符')
        issues.update(flags)
        details.append([n,sid,x,y,z,grade,difference,'|'.join(flags)])
    missing = sorted(set(ref)-set(found))
    if missing:
        issues['缺样']=len(missing)
    result = dict(ok=not issues, export=str(args.input.resolve()), sha256=sha256(data).hexdigest(),
                  arguments=vars(args),sources=meta,tolerance_m=xyz_tol,tolerance_pp=tfe_tol,
                  matched_ids=len(found),missing=missing,issues=dict(issues))
    args.out.mkdir(parents=True,exist_ok=False)
    with (args.out/'points.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow('行号 匹配样号 X Y Z 品位% 差值百分点 核查项'.split())
        writer.writerows(details)
    (args.out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    print('位置匹配样号',len(found),'/',len(ref),dict(issues))
    return 1 if issues else 0


def main():
    p = argparse.ArgumentParser(description='课程01合成数据。准备 H 文本或逐质心复核估值。')
    commands = p.add_subparsers(dest='mode', required=True)
    build = commands.add_parser('prepare',help='生成钻孔四表、点、质心输入')
    test = commands.add_parser('compare',help='比较导出质心与课程估值')
    pts = commands.add_parser('points',help='核对组合样明文点表')
    for parser in (build,test,pts):
        parser.add_argument('geo',type=Path,help='课程01/geo')
    test.add_argument('method',choices=EST)
    test.add_argument('input',type=Path,help='H 两行表头质心 TXT，坐标和边长为米')
    pts.add_argument('input',type=Path,help='逗号或制表分隔的点表')
    pts.add_argument('--cols',type=int,nargs=4,required=True,metavar=('X','Y','Z','TFE'),help='列号从0起')
    pts.add_argument('--hole',type=int,help='孔号列')
    pts.add_argument('--sid',type=int,help='样号列')
    pts.add_argument('--native',choices=('3ds','str'),help='H 版单层明文点文件，限定本课点格式，核对区间及长度')
    pts.add_argument('--skip',type=int,default=0,help='跳过表头行数')
    pts.add_argument('--sep',choices=('comma','tab'),default='comma')
    pts.add_argument('--coord-digits',type=int,choices=range(1,13),default=5)
    for parser in (build,test,pts):
        parser.add_argument('out',type=Path,help='新建目录')
    test.add_argument('--field',default='TFE',help='百分数值品位字段')
    test.add_argument('--count',help='可选，核对 H 样品数属性')
    for parser in (test,pts):
        parser.add_argument('--encoding',default='gb18030')
        parser.add_argument('--digits',type=int,choices=range(0,13),default=4,help='品位小数位数')
    test.add_argument('--sentinel',default='-1',help='未估负值')
    test.add_argument('--full',action='store_true',help='要求导出1440格且非矿块保持未估值')

    args = p.parse_args()
    try:
        if args.mode=='prepare':
            prepare(args.geo,args.out)
            return 0
        if args.mode=='points':
            return point_check(args)
        return compare(args)
    except (OSError, ValueError, ArithmeticError, csv.Error, LookupError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    sys.exit(main())



