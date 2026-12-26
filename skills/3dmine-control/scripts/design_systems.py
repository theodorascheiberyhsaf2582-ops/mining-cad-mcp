"""Offline, evidence-linked utility balances for a verified 3DMine design package."""
from __future__ import annotations

import argparse
import csv
import json
import math
import tempfile
from collections import defaultdict
from html import escape
from pathlib import Path

import design
from design_inputs import csv_write, json_write

SCHEMA = '3dmine-systems/2'
TOPICS = dict(water='给排水', power='供电', land='用地', materials='排弃与回用', air='地下通风')
SCHEDULE = dict(baseline='原计划', scenario='能力约束试算')
FIELDS = {
    'water': ('process_m3_t other_m3_y peak_feed_t_h other_peak_m3_h inflow_m3_y inflow_peak_m3_h '
              'reuse_m3_y reuse_peak_m3_h supply_cap_m3_y supply_cap_peak_m3_h '
              'drain_cap_m3_y drain_cap_peak_m3_h outlet_cap_m3_y outlet_cap_peak_m3_h'),
    'power': 'supply_kw supply_kva',
    'land': 'available_m2',
    'materials': ('waste_reuse_fraction waste_accept_m3_y residue_reuse_fraction '
                  'residue_accept_t_y residue_storage_t'),
    'air': ''
}
CHILDREN = {
    'power': {'loads': 'id driver pf count kw_each coincident equivalent_h_y'},
    'land': {'plots': 'id net_m2'},
    'air': {'nodes': 'id external_m3_s', 'branches': 'id start end flow_m3_s target_m3_s'}
}
DRIVERS = dict(feed='混合矿', supply='新水', drain='总排水', outlet='外排水', reuse='回用水')
SCOPE = [
    '只比较所列需求与给定能力。缺项不补零，缺口不自动转移至其他设施。各工况独立计算，不改动原方案。',
    '各年度使用工况中给定的年度总量和同一时刻的高峰值。末年固定量不按产量折算。峰值不从年均值推导。',
    '废石按松方，残余物按吨，分别核算。用地只加总各期净占地，不核查地块交叠、权属或位置。',
    '配套数据的出处由填表人声明，未复查外部原件。供水水质、时序调蓄、电网工况及工程适用性需专题复核。',
    '下表不作安全、合规、选型或施工判断。上游的采序、运输、资料和几何限制仍然适用。'
]
MISSING = '待补'
GAP = '有缺口'
DIFF = '不闭合'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def keys(obj, fields, path):
    require(isinstance(obj, dict), path+' 应为对象')
    extra = obj.keys() - set(fields)
    require(not extra, path+' 出现未知字段 '+', '.join(sorted(extra)))


def finite(x, path):
    require(type(x) in (int, float) and math.isfinite(x), path+' 应为有限数')
    return x


def number(x, path, field):
    if x is None:
        return None
    finite(x, path)
    require(x >= 0 or field == 'external_m3_s', path+' 不能为负数')
    if field in ('pf', 'coincident') or field.endswith('_fraction'):
        require(x <= 1 and (field != 'pf' or x > 0), path+' 比例越界')
    if field == 'count':
        require(type(x) is int and x > 0, path+' 台数应为正整数')
    return x


def compute(fn, *args):
    if None in args:
        return None
    return finite(fn(*args), '计算值，请复核量纲')


def sum_all(xs):
    return None if not xs or None in xs else finite(math.fsum(xs), '合计')


def template(spec, digest):
    case = {'name': None}
    for name, fields in FIELDS.items():
        if name == 'air' and spec['mode'] != 'underground':
            continue
        item = dict.fromkeys(['source']+fields.split())
        for k, row in CHILDREN.get(name, {}).items():
            item[k] = [dict.fromkeys(row.split())]
        case[name] = item
    return dict(schema=SCHEMA, project=spec['name'], design_sha256=digest, schedule=None, cases=[case])


def section(name, raw, path, evidence):
    """Collect locations once. Unknown units/fields fail, incomplete records never imply zero."""
    fields = FIELDS[name].split()
    children = CHILDREN.get(name, {})
    raw = {} if raw is None else raw
    keys(raw, ['source', *fields, *children], path)
    source = raw.get('source')
    require(source is None or isinstance(source, str), path+'.source 应为文件、版本及定位说明')
    absent = [] if text(source) else ['source']
    data = {}
    for k in fields:
        data[k] = number(raw.get(k), path+'.'+k, k)
        if data[k] is None:
            absent.append(k)
    for kind, head in children.items():
        rows = raw.get(kind)
        require(rows is None or isinstance(rows, list), path+'.'+kind+' 应为数组')
        data[kind] = []
        if not rows:
            absent.append(kind)
        ids = set()
        for i, row in enumerate(rows or []):
            here = f'{kind}[{i}]'
            required = head.split()
            if kind == 'loads' and isinstance(row, dict) and row.get('driver') not in (None, 'equipment'):
                require(row['driver'] in DRIVERS, path+'.'+here+' 缺少有效的负荷驱动方式')
                required = ['id', 'driver', 'pf', 'kwh_t' if row['driver'] == 'feed' else 'kwh_m3']
            keys(row, required, path+'.'+here)
            record = {}
            for k in required:
                value = row.get(k)
                loc = here+'.'+k
                if value is None:
                    absent.append(loc)
                elif k in ('id', 'driver', 'start', 'end'):
                    require(text(value) and value.strip() == value, path+'.'+loc+' 需为无首尾空格的名称')
                else:
                    number(value, path+'.'+loc, k)
                record[k] = value
            if record['id'] is not None:
                require(record['id'] not in ids, path+'.'+here+' 编号重复')
                ids.add(record['id'])
            elif kind == 'plots':
                record['net_m2'] = None
            elif kind == 'loads':
                record['driver'] = None
            data[kind].append(record)
    evidence.append(dict(path=path, topic=TOPICS[name], source=source, missing=absent, values=raw))
    if not text(source):
        data = dict.fromkeys(fields)
        data.update({k: [] for k in children})
    return data


def schedule(package, spec, kind, calc, cap):
    """The original schedule has no annual volume. Use its exact group fractions."""
    if kind == 'scenario':
        rows = cap['scenario']
        require(rows, '原方案没有能力约束年表，请补全运力和加工能力或明确改选 baseline')
    else:
        rows = calc['schedule']
        groups = {g['group']: g['waste_m3'] for g in cap['groups']}
        pieces = defaultdict(list)
        with (package/'parts/allocation.csv').open(encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                group = r['group']
                if group not in groups and group.startswith("'"):
                    group = group[1:]
                pieces[int(r['year'])].append(groups[group]*float(r['share']))
        rows = [dict(r, waste_m3=math.fsum(pieces[r['year']])) for r in rows]
    result = []
    site = spec['site']
    for year, r in enumerate(rows, 1):
        require(year == r['year'], '年序不连续')
        mixed, waste = r['mixed_t'], r['waste_m3']
        product = compute(lambda m, y: m*y, mixed, site.get('yield_rate'))
        residue = compute(lambda m, p: m-p, mixed, product)
        loose = compute(lambda w, s: w*s, waste, site.get('swell'))
        result.append(dict(year=year, mixed_t=mixed, waste_t=r['waste_t'], waste_m3=waste,
                           loose_m3=loose, product_t=product, residue_t=residue, excluded_t=r['excluded_t']))
    for k in ('mixed_t', 'waste_t', 'waste_m3', 'excluded_t'):
        require(math.isclose(math.fsum(r[k] for r in result), calc['metrics'][k],
                             rel_tol=2e-9, abs_tol=1e-6), '与原方案总量不符 '+k)
    return result


class Ledger:
    def __init__(self, name):
        self.name = name
        self.rows = []
        self.used = {'waste': 0., 'residue': 0.}

    def add(self, key, item, unit, need, cap, formula, *, same=False, info=False, note=None):
        delta = compute(lambda a, b: a-b, cap, need)
        if delta is not None and abs(delta) <= 4 * max(math.ulp(cap), math.ulp(need)):
            delta = 0.
        gap = None
        if info:
            status = '计量' if need is not None else MISSING
        elif delta is None:
            status = MISSING
        elif same:
            status = DIFF if delta else '闭合'
            gap = abs(delta)
        else:
            gap = max(0., -delta)
            status = GAP if gap else '未超给定量'
        source = self.path
        if self.topic == 'power' and self.driven:
            source += '、'+self.water_path
        self.rows.append(dict(case=self.name, year=self.year, topic=TOPICS[self.topic], id=key,
                              item=item, unit=unit, need=need, capacity=cap, balance=delta,
                              gap=gap, status=note or status, formula=formula, evidence=source, metric=info))
        return delta

    def metric(self, key, item, unit, value, formula):
        self.add(key, item, unit, value, None, formula, info=True)


def water(book, w, mixed):
    flows = {}
    book.water_path = book.path
    for t, suffix, title, unit in [(0, '_m3_y', '全年', 'm³/年'), (1, '_peak_m3_h', '高峰', 'm³/h')]:
        feed = w['peak_feed_t_h'] if t else mixed
        gross = compute(lambda a, b, c: a*b+c, feed, w['process_m3_t'], w['other'+suffix])
        inflow, reuse = w['inflow'+suffix], w['reuse'+suffix]
        book.metric('gross'+suffix, title+'用水', unit, gross, '混合矿处理量 × 单耗 + 其他用水')
        limit = compute(min, gross, inflow)
        check = book.add('reuse'+suffix, title+'计划回用', unit, reuse, limit, '与用水量、矿井或采场来水量的较小值比')
        if check is None or check < 0:
            reuse = None
        fresh = compute(lambda a, b: max(0., a-b), gross, reuse)
        outlet = compute(lambda a, b: max(0., a-b), inflow, reuse)
        for k, label, value, desc in [
            ('supply', '新水', fresh, '用水 − 回用'),
            ('drain', '总排水', inflow, '全部来水先排至处理或分流点'),
            ('outlet', '外排水', outlet, '来水 − 回用')]:
            book.add(k+suffix, title+label, unit, value, w[k+'_cap'+suffix], desc)
        for k, value in dict(feed=feed, supply=fresh, drain=inflow, reuse=reuse, outlet=outlet).items():
            flows.setdefault(k, []).append(value)
    return flows


def power(book, p, flows):
    active, reactive, energy = [], [], []
    for i, r in enumerate(p['loads']):
        driver = r['driver']
        book.driven = driver in DRIVERS
        name = r['id'] or f'缺编号[{i}]'
        if driver == 'equipment':
            base = compute(lambda n, k: n*k, r['count'], r['kw_each'])
            kw = compute(lambda b, c: b*c, base, r['coincident'])
            kwh = compute(lambda b, h: b*h, base, r['equivalent_h_y'])
            p_rule, e_rule = '台数 × 单台输入功率 × 同时系数', '台数 × 单台输入功率 × 等效满载小时'
        elif driver is not None:
            annual, peak = flows[driver]
            factor = r['kwh_t'] if driver == 'feed' else r['kwh_m3']
            kw = compute(lambda a, b: a*b, peak, factor)
            kwh = compute(lambda a, b: a*b, annual, factor)
            p_rule = DRIVERS[driver]+'高峰量 × 单耗'
            e_rule = DRIVERS[driver]+'年量 × 单耗'
        else:
            kw = kwh = None
            p_rule = e_rule = '缺驱动方式'
        q = compute(lambda a, pf: a*math.sqrt((1-pf)*(1+pf))/pf, kw, r['pf'])
        active.append(kw)
        reactive.append(q)
        energy.append(kwh)
        book.metric('load.kw.'+name, name+' 高峰有功', 'kW', kw, p_rule)
        book.metric('load.kvar.'+name, name+' 高峰无功', 'kvar', q, '有功 × tan(arccos 功率因数)，仅滞后')
        book.metric('load.kwh.'+name, name+' 年电量', 'kWh/年', kwh, e_rule)
    book.driven = any(r['driver'] in DRIVERS for r in p['loads'])
    total_p, total_q = sum_all(active), sum_all(reactive)
    book.metric('energy', '全年电量', 'kWh/年', sum_all(energy), '各项年电量之和')
    book.metric('reactive', '高峰无功合计', 'kvar', total_q, '各项同一时刻无功之和')
    book.add('active', '高峰有功', 'kW', total_p, p['supply_kw'], '各项同一时刻有功之和')
    book.add('apparent', '高峰视在功率', 'kVA', compute(math.hypot, total_p, total_q),
             p['supply_kva'], '√(总有功² + 总无功²)')


def land(book, data):
    book.add('land', '净占地', 'm²', sum_all([r['net_m2'] for r in data['plots']]),
             data['available_m2'], '当期去重后的在用地块净面积合计')


def materials(book, data, row, site):
    for key, label, unit, volume, accept, cap in [
        ('waste', '废石松方', 'm³', row['loose_m3'], 'waste_accept_m3_y', site.get('dump_m3')),
        ('residue', '残余物', 't', row['residue_t'], 'residue_accept_t_y', data['residue_storage_t'])]:
        reuse = compute(lambda v, f: v*f, volume, data[key+'_reuse_fraction'])
        rest = compute(lambda a, b: a-b, volume, reuse)
        book.add(key+'.reuse', label+'回用接纳', unit+'/年', reuse, data[accept], label+'年量 × 计划回用比例')
        book.metric(key+'.rest', label+'排弃', unit+'/年', rest, '当年产生 − 计划回用，回用不足未改派')
        book.used[key] = compute(lambda a, b: a+b, book.used[key], rest)
        book.add(key+'.store', label+'累计排弃', unit, book.used[key], cap,
                 '历年计划排弃之和，对比截至当年可用总量。回用接纳有缺口时仅为条件量')


def reachable(seeds, graph):
    pending = list(seeds)
    seen = set(pending)
    while pending:
        for other in graph[pending.pop()]:
            if other not in seen:
                seen.add(other)
                pending.append(other)
    return seen


def air(book, data):
    nodes, branches = data['nodes'], data['branches']
    q = 'm³/s'
    if (not nodes or not branches or any(None in r.values() for r in nodes)
            or any(None in [r[k] for k in ('id', 'start', 'end', 'flow_m3_s')] for r in branches)):
        book.add('network', '节点与支路', q, None, None, '缺网络资料，不能复核守恒')
        return
    incoming, outgoing = defaultdict(list), defaultdict(list)
    upstream, downstream = defaultdict(set), defaultdict(set)
    ext = {r['id']: r['external_m3_s'] for r in nodes}
    for r in branches:
        a, b, flow = r['start'], r['end'], r['flow_m3_s']
        require(a in ext and b in ext and a != b, book.path+' 支路端点缺失或自环 '+r['id'])
        incoming[b].append(flow)
        outgoing[a].append(flow)
        if flow:
            downstream[a].add(b)
            upstream[b].add(a)
        book.add('branch.'+r['id'], f"{r['id']}（{a} → {b}）", q, r['target_m3_s'], flow, '所给目标量与所给支路量对比')
    feed = {k for k, v in ext.items() if v > 0}
    exhaust = {k for k, v in ext.items() if v < 0}
    through = reachable(feed, downstream) & reachable(exhaust, upstream)
    outside = [k for k, v in ext.items() if k not in through and (v or upstream[k] or downstream[k])]
    if not feed or not exhaust or outside:
        detail = '缺外部进风或出风' if not feed or not exhaust else '有流量但不在外部进出通路上'
        book.add('path', '进出风通路', '', None, None, detail+'，复核 '+ '、'.join(outside), note='待核通路')
    book.add('external', '外部进出平衡', q, math.fsum(-v for v in ext.values() if v < 0),
             math.fsum(v for v in ext.values() if v > 0), '左列外出，右列外入，差值为进 − 出', same=True)
    for k, v in ext.items():
        book.add('node.'+k, k+' 节点平衡', q, math.fsum(outgoing[k]+[max(-v, 0.)]),
                 math.fsum(incoming[k]+[max(v, 0.)]), '左列总出，右列总入，含外部交换', same=True)


def evaluate(case, schedule_rows, spec, evidence):
    topics = [k for k in TOPICS if k != 'air' or spec['mode'] == 'underground']
    keys(case, ['name', 'overrides', *topics], '工况')
    book = Ledger(case['name'])
    defaults = {}
    overrides = case.get('overrides', {})
    keys(overrides, map(str, range(1, len(schedule_rows)+1)), book.name+'.overrides')
    for k in topics:
        if k in case or len(overrides) != len(schedule_rows) or not all(k in o for o in overrides.values()):
            path = book.name+'.'+k
            defaults[k] = (path, section(k, case.get(k), path, evidence))
    for row in schedule_rows:
        book.year = row['year']
        scoped = overrides.get(str(book.year), {})
        keys(scoped, topics, book.name+f'.overrides.{book.year}')
        for k in topics:
            book.topic = k
            if k in scoped:
                book.path = book.name+f'.overrides.{book.year}.'+k
                data = section(k, scoped[k], book.path, evidence)
            else:
                book.path, data = defaults[k]
            if k == 'water':
                flows = water(book, data, row['mixed_t'])
            elif k == 'power':
                power(book, data, flows)
            elif k == 'land':
                land(book, data)
            elif k == 'materials':
                materials(book, data, row, spec['site'])
            elif k == 'air':
                air(book, data)
    return book.rows


ANNUAL = dict(year='年', mixed_t='混合矿 t', waste_t='废石 t', waste_m3='废石实方 m³',
              loose_m3='废石松方 m³', product_t='产品 t', residue_t='残余物 t', excluded_t='排除量 t')
DETAIL = dict(case='工况', year='年', topic='专题', id='项目键', item='项目', unit='单位', need='计量或需求',
              capacity='给定量或上限', balance='差值', gap='缺口或绝对偏差', status='结果', formula='复算口径', evidence='出处键')
COMPARE = dict(topic='专题', item='项目', unit='单位', case='工况', years='列示年数', first='首次异常年',
               worst='最大缺口或偏差', year='对应年', pending='待补年数')
OVERVIEW = dict(case='工况', shortage='能力缺口', mismatch='不闭合', paths='待核通路', pending='待补')
SOURCES = dict(path='出处键', topic='专题', source='资料及定位', missing='缺项', values='给定条件')
FLAGS = {GAP, DIFF, '待核通路'}


def summarize(rows):
    items = defaultdict(list)
    for r in rows:
        if not r['metric']:
            items[r['topic'], r['id'], r['item'], r['case']].append(r)
    for _, records in sorted(items.items()):
        r = records[0]
        bad = [x for x in records if x['status'] in FLAGS]
        worst = max((x for x in records if x['gap'] is not None), key=lambda x: x['gap'], default=None)
        yield dict(topic=r['topic'], item=r['item'], unit=r['unit'], case=r['case'], years=len(records),
                   first=bad[0]['year'] if bad else None, worst=worst and worst['gap'],
                   year=worst['year'] if worst and worst['gap'] else None,
                   pending=sum(x['status'] == MISSING for x in records))


def cell(x):
    if x is None:
        return '—'
    if isinstance(x, float):
        x = f'{x:,.8g}'
    if isinstance(x, list):
        x = '、'.join(x)
    if isinstance(x, dict):
        x = json.dumps(x, ensure_ascii=False)
    return escape(str(x))


def table(head, rows):
    parts = ['<div class="scroll"><table><thead><tr>']
    parts += ['<th>'+cell(k)+'</th>' for k in head.values()]
    parts.append('</tr></thead><tbody>')
    for r in rows:
        flag = 'bad' if r.get('status') in FLAGS or r.get('first') else (
            'miss' if r.get('status') == MISSING or r.get('pending') or r.get('missing') else '')
        parts.append(f'<tr class="{flag}">'+''.join('<td>'+cell(r[k])+'</td>' for k in head)+'</tr>')
    return ''.join(parts)+'</tbody></table></div>'


def report(out, result):
    rows = result['rows']
    issues = [r for r in rows if r['status'] in FLAGS | {MISSING}]
    evidence = [dict(r, values=json.dumps(r['values'], ensure_ascii=False)) for r in result['evidence']]
    for name, cols, records in [
        ('生产年表', ANNUAL, result['annual']), ('逐项复算', DETAIL, rows), ('异常与缺项', DETAIL, issues),
        ('工况对照', COMPARE, result['comparison']), ('工况出处', SOURCES, evidence)]:
        csv_write(out/(name+'.csv'), [list(cols.values())]+[[r[k] for k in cols] for r in records])
    json_write(out/'systems.json', result)
    src = result['source']
    label = cell(src['project'])+' · '+('地下' if src['mode'] == 'underground' else '露天')+' · '+cell(SCHEDULE[src['schedule']])
    if src['teaching']:
        label += ' · 虚拟教学资料'
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>配套系统复算</title><style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1480px;padding:1.6rem;color:#142f3c;font:16px/1.55 "Microsoft YaHei",sans-serif}
header{border-top:6px solid #146c67;background:#edf6f3;padding:1rem 1.4rem}h1{margin:.2rem 0;font-size:1.75rem}
h2{font-size:1.2rem;margin:1.5rem 0 .5rem}summary,a{cursor:pointer;color:#065d66;font-weight:600}
.scroll{overflow:auto;max-height:67vh;margin:.6rem 0}table{border-collapse:separate;border-spacing:0;min-width:100%;font-size:.9rem}
th,td{padding:.5rem .65rem;text-align:left;min-width:5em;max-width:33em;overflow-wrap:anywhere;border-bottom:1px solid #d9e5ea}
th{position:sticky;top:0;color:white;background:#224e5f;white-space:nowrap}td{font-variant-numeric:tabular-nums}
.bad{background:#ffebe4;color:#822c0d}.miss{background:#fff6d6}details{margin:.5rem 0;padding:.5rem;border:1px solid #d9e5ea}
code{overflow-wrap:anywhere}li{margin:.25rem 0}@media print{.scroll{max-height:none;overflow:visible}td,th{font-size:8pt;padding:.2rem;min-width:0;white-space:normal}}
</style><body><header><div>矿山设计方案复核</div><h1>配套系统复算</h1>''', label, '</header>',
             '<h2>工况汇总</h2>', table(OVERVIEW, result['overview']),
             '<p>汇总按逐年明细行计数，含关联缺项。零项只说明所列口径下未记录对应问题。</p>',
             '<h2>工况对照</h2><p>橙色为已知缺口、差额或待核通路，黄色为缺项。最大值只统计可计算年份。单位不同的缺口不可相加。</p>',
             table(COMPARE, result['comparison']), '<h2>取值范围与限制</h2><ul>',
             *['<li>'+cell(x)+'</li>' for x in result['scope']], '</ul>',
             '<details><summary>上游方案提示</summary><ul>', *['<li>'+cell(x)+'</li>' for x in result['upstream']],
             '</ul></details><h2>生产年表</h2>', table(ANNUAL, result['annual']),
             '<p>'+cell(result['basis'])+'</p><h2>逐年复算</h2>',
             '<p>差值取右列减左列。节点表左列为总出、右列为总入，闭合偏差取差值绝对值。计量项不作能力判断。破折号表示无值或不适用。</p>']
    by_year = defaultdict(list)
    for r in rows:
        by_year[r['case'], r['year']].append(r)
    cols = {k: v for k, v in DETAIL.items() if k not in ('case', 'year', 'id')}
    for i, ((case, year), group) in enumerate(by_year.items()):
        count = sum(x['status'] in FLAGS for x in group)
        missing = sum(x['status'] == MISSING for x in group)
        parts += ['<details'+(' open' if i == 0 else '')+f'><summary>{cell(case)} · 第 {year} 年 · 异常 {count} 项，待补 {missing} 项</summary>',
                  table(cols, group), '</details>']
    parts += ['<h2>资料与工况</h2>', table(SOURCES, result['evidence']),
              '<p>方案与工况 SHA-256</p><code>'+cell(src['design_sha256'])+'<br>'+cell(src['conditions_sha256'])+'</code>',
              '<p><a href="systems.json">完整复算记录</a> · <a href="逐项复算.csv">逐项复算</a> · <a href="异常与缺项.csv">异常与缺项</a> · <a href="工况出处.csv">工况出处</a></p></body></html>']
    (out/'index.html').write_text(''.join(parts), encoding='utf-8')
    json_write(out/'systems-files.json', dict(schema=SCHEMA, files=design.inventory(out)))


def read_design(path):
    require(path.name.lower() == 'design.json', '请指定核验包中的 design.json')
    manifest = path.parent/'manifest.json'
    stamp = design.sha(manifest)
    digest = design.sha(path)
    verified = design.verify(path.parent)
    require(verified['status'] == 'study', '只接受通过复算的 study 方案包')
    spec = design.load(path)
    require(spec['mode'] in ('open', 'underground'), '开采方式不支持')
    return spec, digest, stamp, verified


def run(path, condition_path, out):
    root = path.parent
    spec, digest, stamp, verified = read_design(path)
    chash = design.sha(condition_path)
    inputs = design.load(condition_path)
    keys(inputs, ('schema', 'project', 'design_sha256', 'schedule', 'cases'), '工况文件')
    require(inputs.get('schema') == SCHEMA, '工况格式应为 '+SCHEMA)
    require(inputs.get('project') == spec['name'] and inputs.get('design_sha256') == digest, '工况与当前方案项目或摘要不符')
    kind = inputs.get('schedule')
    require(kind in SCHEDULE, '必须明确选用 baseline 或 scenario 年表')
    cases = inputs.get('cases')
    require(isinstance(cases, list) and cases, '工况需为非空数组')
    require(all(isinstance(c, dict) and text(c.get('name')) and c['name'].strip() == c['name'] for c in cases),
            '工况名称不能为空或有首尾空白')
    require(len({c['name'] for c in cases}) == len(cases), '工况名称重复')
    calc = design.load(root/'parts/calc.json')
    cap = design.load(root/'capacity/capacity.json')
    audit = design.load(root/'audit.json')
    annual = schedule(root, spec, kind, calc, cap)
    evidence, rows, overview = [], [], []
    for c in cases:
        group = evaluate(c, annual, spec, evidence)
        rows.extend(group)
        states = [r['status'] for r in group]
        overview.append(dict(case=c['name'], shortage=states.count(GAP), mismatch=states.count(DIFF),
                             paths=states.count('待核通路'), pending=states.count(MISSING)))
    basis = ('能力年表取 capacity/capacity.json 的 scenario。' if kind == 'scenario' else
             '原计划取 parts/calc.json 的 schedule。废石实方按 parts/allocation.csv 的分组份额乘 capacity/capacity.json 组实方。')
    basis += '松方为实方 × site.swell，产品为混合矿 × site.yield_rate，余额为残余物。废石总接纳量取 site.dump_m3。'
    site = {k: spec['site'].get(k) for k in ('swell', 'yield_rate', 'dump_m3')}
    basis += ' 给定值（松散系数、产品率、总接纳量 m³）为 '+ '、'.join('缺' if x is None else str(x) for x in site.values())+'。'
    scope = list(SCOPE)
    if spec['mode'] == 'underground':
        scope.append('通风仅按给定有向支路和外部交换量对账。未据此求解风阻、风压、风机能力或实际风量。')
    for k in site:
        if site[k] is None:
            scope.insert(0, '上游缺项 site.'+k+'，有关派生值保留空白。')
    if not calc['metrics']['coverage_complete'] or not calc['metrics']['measured_complete']:
        scope.insert(0, '块体覆盖不完整，数量只代表可计量部分。')
    if calc['metrics']['excluded_t']:
        scope.insert(0, '另有排除量未确定去向，未纳入废石或残余物。')
    source = dict(project=spec['name'], mode=spec['mode'], schedule=kind, teaching=audit['teaching'],
                  design_sha256=digest, manifest_sha256=stamp, conditions_sha256=chash,
                  package=verified, site=site)
    upstream = list(dict.fromkeys(audit['notices']+calc['warnings']+cap['warnings']))
    result = dict(schema=SCHEMA, source=source, annual=annual, basis=basis, scope=scope, upstream=upstream,
                  evidence=evidence, rows=rows, overview=overview, comparison=list(summarize(rows)))
    report(out, result)
    require(stamp == design.sha(root/'manifest.json') and digest == design.sha(path)
            and chash == design.sha(condition_path) and design.inventory(root) == design.load(root/'manifest.json')['files'],
            '执行期间输入有变化，请重新复核')
    return result


def build(design_path, conditions, out, *, verify=False):
    path, condition_path = Path(design_path).resolve(), Path(conditions).resolve()
    target = Path(out).absolute()
    require(not target.resolve().is_relative_to(path.parent), '请将复算成果放在原方案包之外')
    if verify:
        require(target.is_dir() and (target/'systems-files.json').is_file(), '请指定已生成的复算成果目录')
    else:
        require(not target.exists() and not target.is_symlink(), '输出目录须为新路径')
        target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.systems-', dir=None if verify else target.parent) as td:
        stage = Path(td)/'result'
        stage.mkdir()
        try:
            result = run(path, condition_path, stage)
        except (KeyError, TypeError, IndexError, ArithmeticError, AttributeError, RecursionError) as e:
            raise ValueError('输入结构或量级不正确 '+str(e)) from e
        if verify:
            actual, expected = design.inventory(target), design.inventory(stage)
            if (target/'manifest.json').exists():
                raise ValueError('复算成果中出现额外 manifest.json')
            diff = [k for k in sorted(set(actual)|set(expected)) if actual.get(k) != expected.get(k)]
            require(not diff, '复核重算不一致 '+', '.join(diff[:6]))
        else:
            require(not target.exists() and not target.is_symlink(), '输出目录已被占用')
            stage.rename(target)
    return result


def main():
    parser = argparse.ArgumentParser(description='配套系统年度与高峰复算，须有可核验的方案包')
    parser.add_argument('--design', required=True, type=Path, help='方案包内的 design.json')
    parser.add_argument('--conditions', type=Path, help='另附的有出处工况 JSON')
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--template', type=Path, help='新建项目工况空表')
    actions.add_argument('--out', type=Path, help='新建复算成果目录')
    actions.add_argument('--verify', type=Path, help='重算并逐文件核对已有的复算成果目录')
    opt = parser.parse_args()
    try:
        if opt.template:
            require(not opt.conditions, '生成空表无需 --conditions')
            path = opt.design.resolve()
            require(not opt.template.resolve().is_relative_to(path.parent), '工况文件应放在方案包之外')
            spec, digest, _, _ = read_design(path)
            opt.template.parent.mkdir(parents=True, exist_ok=True)
            json_write(opt.template, template(spec, digest))
            print('已生成空表 '+str(opt.template))
            return 0
        require(opt.conditions, '复算或核验需要 --conditions')
        result = build(opt.design, opt.conditions, opt.out or opt.verify, verify=bool(opt.verify))
        summary = dict(action='重算一致' if opt.verify else '已生成复算稿',
                       years=len(result['annual']), cases=len({r['case'] for r in result['rows']}),
                       exceptions=sum(r['status'] in FLAGS for r in result['rows']),
                       pending=sum(r['status'] == MISSING for r in result['rows']),
                       out=str(opt.out or opt.verify))
        print(json.dumps(summary, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError, RecursionError) as e:
        parser.exit(2, '未完成复算。'+str(e)+'\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

