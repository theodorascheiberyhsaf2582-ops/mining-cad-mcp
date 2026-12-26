"""Design-conditioned pit and stope alternatives. Geometry is a study result only."""
from __future__ import annotations

import argparse
import csv
import json
import math
import tempfile
from pathlib import Path

import design
import design_calc
import design_capacity
import design_cutblocks
import design_geometry as geo
import design_inputs as di

from design_geometry import EPS, array, keys, label, need, number

RULES = '3dmine-options-rules/2'
TABLE = {'open': ('bottom', '坑底拐点'), 'underground': ('stopes', '采场轮廓')}
OBJECTIVES = {
    'ore_t': ('原地纳入矿量从大到小', -1),
    'strip_ratio_t_t': ('明确废石与纳入原矿质量比从小到大', 1),
    'scenario_balance_after_capex_yuan': ('能力约束方案扣初始投资后收支差从大到小', -1),
}
LIMITS = 'min_ore_t max_waste_ratio min_mixed_grade_pct max_years baseline_required'
COLUMNS = {
    'ore_t': '原地纳入矿量_t', 'waste_t': '明确废石_t', 'strip_ratio_t_t': '废矿质量比_t每t',
    'excluded_t': '界内未纳入矿_t', 'target_m3': '目标体积_m3', 'gap_m3': '覆盖差_m3',
    'mixed_t': '采出混合矿_t', 'mixed_grade_pct': '混合矿品位_pct', 'life_y': '等效满产年',
    'fleet_gap_t': '原安排最大年运输缺口_t', 'plant_gap_t': '原安排最大年加工缺口_t',
    'space_balance_m3': '接纳余量_m3', 'scenario_years': '能力约束年数',
    'scenario_balance_after_capex_yuan': '能力约束扣投资收支差_元',
}
NOTICE = (
    '仅对列明的候选和指标进行试算。未作工程选定、许可或安全判定。',
    '矿岩量采用分块交量，界内未纳入矿体去向不明时不排序。空间覆盖不证明地质可信度。',
    '道路仅查给定外部中心线与坑顶接点。未嵌路、未计道路土方，不证明坑内外运输系统贯通。',
    '地下检查中段巷道中心线与采场底的接触，含点接触。未扣井巷重叠，未核实支护、矿柱、通风及通行条件。',
    '能力试算限于所列物料。收支差按同一组单价和投资、按年全额固定费计算，未计税费和折现。',
)


def validate_tree(value, path=''):
    """Use the same canonical field definitions as the source mapper."""
    if path == 'schema':
        need(value == di.VER, 'design.json 版本不符')
    elif path in ('production.categories', 'production.order'):
        for item in array(value, path):
            label(item, path)
        need(len(set(value)) == len(value), path+' 重复')
    elif isinstance(value, dict):
        for key, item in value.items():
            validate_tree(item, f'{path}.{key}' if path else key)
    elif isinstance(value, list):
        for index, item in enumerate(array(value, path)):
            validate_tree(item, f'{path}.{index}')
    else:
        field = di.identify(path)
        unit = di.FIELDS[field][2]
        if unit == '文本':
            need(isinstance(value, str) and value.strip(), path+' 需要非空文本')
        else:
            need(type(value) in (int, float) and math.isfinite(value), path+' 需要有限数')
        need(di.cook(field, str(value), unit) == value, path+' 与设计字段口径不一致')


def read_rules(spec, rules):
    mode = spec.get('mode')
    need(mode in TABLE and spec.get('schema') == di.VER, '缺少明确的开采方式或设计版本')
    required = 'schema source project revision mode replace_existing objective limits patterns'
    keys(rules, '比选条件', required + (' bands' if mode == 'underground' else ''),
         'ore_ids' if mode == 'open' else '')
    need(rules['schema'] == RULES, '比选条件版本不匹配')
    for key in ['project', 'mode', 'revision']:
        label(rules[key], key)
    need(label(rules['source'], '条件出处') not in ('待定', '未知', '无', '-', '?'), '须给出比选条件出处')
    need(type(rules['replace_existing']) is bool, 'replace_existing 应为布尔值')
    need(rules['objective'] in OBJECTIVES, '未知排序指标')
    limits = rules['limits']
    keys(limits, '筛选限值', LIMITS)
    for name in ('min_ore_t', 'max_waste_ratio', 'min_mixed_grade_pct'):
        v = limits[name]
        need(type(v) in (float, int) and math.isfinite(v) and v >= 0, name+' 需要非负有限数')
    need(limits['min_mixed_grade_pct'] <= 100, '混合矿品位下限不能超过 100%')
    need(type(limits['max_years']) is int and limits['max_years'] > 0, 'max_years 需要正整数')
    need(type(limits['baseline_required']) is bool, 'baseline_required 应为布尔值')
    for p in array(rules['patterns'], '候选组'):
        keys(p, '候选', 'angle_deg margins_m')
        need(0 <= number(p['angle_deg'], 'angle_deg') < 180, '方向角取东向起逆时针 [0,180) 度')
        for margin in array(p['margins_m'], '四边增减距', exact=4):
            number(margin, '增减距')
    return mode, TABLE[mode][0]


def audit_inputs(spec, rules, source):
    """Only a missing generated contour may be repaired by this stage."""
    mode, field = read_rules(spec, rules)
    validate_tree(spec)
    key = mode+'.'+field
    current = di.inspect_spec(spec)
    missing, blockers = [], []
    for k, target in [('project', 'name'), ('mode', 'mode'), ('revision', 'site.revision')]:
        if di.field(spec, target) is not None and rules[k] != di.field(spec, target):
            blockers.append(k+' 与设计输入不一致')
    for k in current['missing'] + current['supplement']:
        if k == key:
            continue
        if k.startswith('economics.') and rules['objective'] != 'scenario_balance_after_capex_yuan':
            continue
        missing.append(di.title(k))
    for report in (current, source.get('audit', {})):
        for error in report.get('errors', []):
            if error == '缺少 '+di.title(key):
                continue
            if error not in ('缺少 '+v for v in missing):
                blockers.append(error)
    if di.field(spec, key) is not None and not rules['replace_existing']:
        blockers.append(di.title(key)+' 已存在，替换试算需显式设置 replace_existing')
    if abs(current['verified'].get('area_difference_m2', 0)) > max(
            1e-5, 1e-10*current['verified'].get('area_m2', 0)):
        blockers.append('登记面积与拐点复算面积不符')
    if mode == 'underground' and not missing:
        access = spec[mode]['access']
        if any(geo.length(a, b) > EPS and abs(a[2]-b[2]) > EPS for a, b in geo.pairs(access)):
            if 'access_limit_pct' not in spec['site']:
                missing.append(di.title('site.access_limit_pct'))
    return dict(missing=list(dict.fromkeys(missing)), blockers=list(dict.fromkeys(blockers)),
                notices=current['notices'], supplement=current['supplement'], verified=current['verified'])


def seeds(spec, rules):
    """Use block faces for a geometric seed, never as the tonnage calculation."""
    mode = spec['mode']
    obj, prod = spec[mode], spec['production']
    order = prod['order']
    if mode == 'open':
        n = obj['benches']
        need(type(n) is int and n > 0 and n == len(order) and
             {f'B{i+1:02d}' for i in range(n)} == set(order), '台阶与生产顺序不匹配')
        bands = [dict(id='pit', zmin=obj['floor_z'], zmax=obj['floor_z'] + n*obj['height'])]
        if 'ore_ids' in rules:
            bands[0]['ore_ids'] = rules['ore_ids']
    else:
        bands = array(rules['bands'], '中段设计分带')
        for band in bands:
            keys(band, '采场分带', 'id zmin zmax', 'ore_ids')
            name = label(band['id'], '采场号')
            need(di.safe_cell(name) == name, '采场号含电子表格公式前缀')
            z1, z2 = [number(band[k], k) for k in ('zmin', 'zmax')]
            need(z1 < z2 and z1 in obj['levels'] and z2 in obj['levels'], name+' 需有明确上下中段')
        need(len(bands) == len(order) and {b['id'] for b in bands} == set(order),
             '采场号须与生产顺序逐一对应')
    ore = {b['id']: b for b in spec['blocks'] if b['material'] == 'ore'
           and b['category'] in prod['categories'] and b['grade_pct'] >= prod['cutoff_pct']}
    result = []
    for band in bands:
        low, high = band['zmin'], band['zmax']
        subset = {k: b for k, b in ore.items()
                  if min(high, b['z']+b['dz']/2) > max(low, b['z']-b['dz']/2)}
        if 'ore_ids' in band:
            ids = array(band['ore_ids'], '种子矿块号')
            need(len(set(ids)) == len(ids) and all(k in subset for k in ids),
                 band['id']+' 的种子块重复、缺失或不满足分带纳入条件')
            subset = {k: subset[k] for k in ids}
        need(subset, band['id']+' 无满足标高、品位及类别的矿块')
        result.append(dict(id=band['id'], zmin=low, zmax=high, ore_ids=list(subset)))
    return result


def rectangle(blocks, pattern):
    """Tight rectangle parallel to given axes, then apply signed edge offsets."""
    a = math.radians(pattern['angle_deg'])
    c, s = math.cos(a), math.sin(a)
    ox, oy = blocks[0]['x'], blocks[0]['y']
    bounds = []
    for u, v in ((c, s), (-s, c)):
        lo, hi = math.inf, -math.inf
        for b in blocks:
            center = (b['x']-ox)*u + (b['y']-oy)*v
            d = (abs(u)*b['dx'] + abs(v)*b['dy'])/2
            lo, hi = min(lo, center-d), max(hi, center+d)
        bounds.extend([lo, hi])
    l, r, b, t = bounds
    dl, dr, db, dt = pattern['margins_m']
    l, r, b, t = l-dl, r+dr, b-db, t+dt
    need(r-l >= geo.MIN and t-b >= geo.MIN, '增减距使矩形边长退化或反向')
    return [[ox+(x*c-y*s), oy+(x*s+y*c)] for x, y in ((l, b), (r, b), (r, t), (l, t))]


def generate(spec, groups, pattern):
    blocks = {b['id']: b for b in spec['blocks']}
    shapes = []
    for g in groups:
        ring = rectangle([blocks[k] for k in g['ore_ids']], pattern)
        if spec['mode'] == 'open':
            return ring
        shapes.append(dict(id=g['id'], zmin=g['zmin'], zmax=g['zmax'], ring=ring))
    return shapes


def classify_segment(a, b, ring):
    """Clip the centerline against a convex plan and distinguish edge overlap from intrusion."""
    lo, hi = 0., 1.
    for u, v in geo.edges(ring):
        p, q = geo.side(u, v, a), geo.side(u, v, b)
        p, q = (0. if abs(d) <= EPS else d for d in (p, q))
        if max(p, q) < 0:
            return '外部'
        if min(p, q) < 0:
            t = p/(p-q)
            if p < 0:
                lo = max(lo, t)
            else:
                hi = min(hi, t)
    length = (hi-lo)*geo.length(a, b)
    if length < -EPS:
        return '外部'
    if length <= EPS:
        return '点接触'
    middle = geo.at(a, b, (lo+hi)/2)
    return '穿入' if all(geo.side(u, v, middle) > EPS for u, v in geo.edges(ring)) else '共边'


def connection(model):
    m, errors = model.metrics, []
    detail = {}
    if model.open:
        for k, reason in [('road_grade_ok', '道路纵坡超过给定限值'),
                          ('road_corridor_inside_xy', '道路平面半宽超出矿界'),
                          ('road_center_inside_z', '道路中心线标高超出矿权')]:
            if not m[k]:
                errors.append(reason)
        if m['terrain_above_top_m'] > EPS or m['terrain_below_floor_m'] > EPS:
            errors.append('地形超出坑顶或坑底标高，切方范围不完整')
        path = [model.xyz(p) for p in model.spec['open']['road']]
        crest = model.units[-1].crest
        contacts = [classify_segment(a, b, crest) for a, b in geo.pairs(path)]
        detail['road_segments'] = contacts
        if '穿入' in contacts:
            errors.append('外部道路穿入坑顶投影，未嵌路')
        if '共边' in contacts:
            errors.append('道路沿坑顶共边，断面关系待核')
        points = []
        for i in (0, len(path)-1):
            p = path[i]
            if min(geo.dist_seg(p, a, b) for a, b in geo.edges(crest)) <= EPS:
                levels = [f.z(p) for f in model.ground if geo.within(p, f.triangle)]
                points.append(dict(vertex=i+1, road_z=p[2], top_z=m['top_z'], terrain_z=levels))
                if not levels or any(abs(z-p[2]) > EPS for z in [m['top_z'], *levels]):
                    errors.append('道路接点与坑顶、地表高程未闭合')
        detail['road_endpoints'] = points
        if len(points) != 1 or contacts.count('点接触') != 1:
            errors.append('外部道路须且仅有一个端点收束于坑顶边界')
    else:
        if m['drift_count'] != m['reachable_drifts']:
            errors.append('存在未与主开拓连通的巷道')
        table = model.tables['alignment.csv']
        fields = ['中心线界内', '标高界内', '平面半宽包络界内']
        for row in table[1:]:
            if not all(row[table[0].index(k)] for k in fields):
                errors.append(f'{row[1]} 第 {row[2]} 段中心线、标高或半宽越界')
        obj = model.spec['underground']
        limit = model.spec['site'].get('access_limit_pct')
        if limit is not None:
            need(limit >= 0, '开拓坡度核对值应非负')
            for i, (a, b) in enumerate(geo.pairs(obj['access']), 1):
                run = geo.length(a, b)
                if run > EPS and abs(a[2]-b[2])*100/run > limit+1e-9:
                    errors.append(f'主开拓第 {i} 段超过给定纵坡')
        drifts = {d['id']: [model.xyz(p) for p in d['path']] for d in obj['drifts']}
        reached = {r[1] for r in model.tables['drifts.csv'][1:] if r[-1]}
        for unit in model.units:
            hits = [k for k, path in drifts.items() if k in reached
                    and abs(path[0][2]-unit.lo) <= EPS and geo.touches_plan(path, unit.foot)]
            detail[unit.name] = hits
            if not hits:
                errors.append(unit.name+' 采场底未接触可达的同水平巷道')
    return detail, errors


def evaluate(spec, rules, directory, record):
    model = geo.Model(spec)
    g = model.save(directory/'geometry')
    detail, errors = connection(model)
    record.update(connection=detail, warnings=g['warnings'])
    if errors:
        record.update(reasons=errors, reason_type='连通或几何')
        return
    cuts = design_cutblocks.build(spec, directory/'cut')
    record['coverage'] = cuts['groups']
    if not cuts['coverage_complete']:
        record.update(reasons=[f"分块未完整覆盖目标几何，差量 {cuts['gap_m3']:.9g} m³"],
                      reason_type='覆盖不足')
        return
    calc = design_calc.build_parts(spec, cuts, directory/'parts')
    cap = design_capacity.build(spec, calc, directory/'parts/groups.csv', directory/'capacity')
    design.verify_values(spec, g, cuts, calc, cap)
    record['warnings'].extend(calc['warnings'] + cap['warnings'])
    need(not cap['missing'] and cap['scenario'], '能力核对未完成')
    metrics = {**calc['metrics'], **cap['metrics']}
    for key in ('fleet_gap_t', 'plant_gap_t'):
        metrics[key] = max(row[key] for row in cap['baseline'])
    record['metrics'] = {k: metrics.get(k) for k in COLUMNS}
    if not metrics['measured_complete']:
        errors.append('计量体积未达到各分组及总体覆盖要求')
    if metrics['excluded_t'] > 0:
        errors.append('存在未纳入矿石，去向与计价需复核')
    if spec['mode'] == 'underground':
        for group in cap['groups']:
            if group['ore_t'] <= 0:
                errors.append(group['group']+' 采场无纳入矿石')
    if errors:
        record.update(reasons=errors, reason_type='计量或物料去向')
        return
    limits = rules['limits']
    tests = [('ore_t', '>=', limits['min_ore_t']),
             ('strip_ratio_t_t', '<=', limits['max_waste_ratio']),
             ('mixed_grade_pct', '>=', limits['min_mixed_grade_pct']),
             ('scenario_years', '<=', limits['max_years']),
             ('space_balance_m3', '>=', 0.)]
    if limits['baseline_required']:
        tests.extend([('fleet_gap_t', '<=', 0.), ('plant_gap_t', '<=', 0.)])
    for key, op, threshold in tests:
        value = metrics[key]
        violates = value > threshold if op == '<=' else value < threshold
        if violates and not math.isclose(value, threshold, abs_tol=1e-7, rel_tol=1e-10):
            errors.append(f'{COLUMNS[key]} 实算 {value:.12g}，要求 {op} {threshold:.12g}')
    if errors:
        record.update(reasons=errors, reason_type='超出限值')
    else:
        record['status'] = 'comparable'


def basis_csv(base, mode, contour):
    field, name = TABLE[mode]
    rows = [di.headers(name)]
    if mode == 'open':
        for point in contour:
            rows.append([len(rows), *point])
    else:
        for s in contour:
            for point in s['ring']:
                rows.append([len(rows), s['id'], s['zmin'], s['zmax'], *point])
    base.mkdir()
    path = base/(name+'.csv')
    di.csv_write(path, rows)
    # Round-trip the actual CSV with the same mapping and unit checks as design.py.
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        records = [dict(loc=f'R{i}C{j}', text=text)
                   for i, row in enumerate(csv.reader(f), 1) for j, text in enumerate(row, 1)]
    sources = [dict(name=path.name, sha256=design.sha(path), records=records)]
    plan = di.propose(sources, ['basis'])
    data, _, problems, _ = di.check_plan(plan, sources, ['basis'])
    need(not problems and di.field(data, mode+'.'+field) == contour, '候选表回读与原轮廓不符')
    return dict(file=path.relative_to(base.parent.parent).as_posix(), sha256=design.sha(path))


def compare(spec, rules, audit, root):
    mode = spec['mode']
    field = TABLE[mode][0]
    groups, seen, rows = [], {}, []
    if not audit['blockers'] and not audit['missing']:
        try:
            groups = seeds(spec, rules)
        except (ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
            audit['blockers'].append(str(exc))
    for i, pattern in enumerate(rules['patterns'], 1):
        code = f'P{i:03d}'
        row = dict(id=code, pattern=pattern, status='rejected', reasons=[], reason_type='', metrics={})
        rows.append(row)
        if audit['missing'] or audit['blockers']:
            row.update(reason_type='依据不足' if audit['missing'] else '输入冲突',
                       reasons=['缺少 '+v for v in audit['missing']] + audit['blockers'])
            continue
        try:
            contour = generate(spec, groups, pattern)
            row['contour'] = contour
            rings = [contour] if mode == 'open' else [item['ring'] for item in contour]
            signature = tuple(tuple(sorted((round(x, 7), round(y, 7)) for x, y in ring)) for ring in rings)
            previous = seen.get(signature)
            if previous:
                row.update(reason_type='重复', reasons=['与 '+previous+' 生成相同轮廓'])
                continue
            seen[signature] = code
            trial = {**spec, mode: {**spec[mode], field: contour}}
            with tempfile.TemporaryDirectory(prefix='trial-', dir=root) as td:
                folder = Path(td)/code
                folder.mkdir()
                evaluate(trial, rules, folder, row)
                if row['status'] == 'comparable':
                    row['basis'] = basis_csv(folder/'basis', mode, contour)
                    folder.rename(root/code)
        except (ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
            row.update(status='rejected', reason_type='几何或计算复核', reasons=[str(exc)])
    objective = rules['objective']
    ordered = sorted((r for r in rows if r['status'] == 'comparable'),
                     key=lambda r: OBJECTIVES[objective][1]*r['metrics'][objective])
    best, rank = None, None
    for i, row in enumerate(ordered, 1):
        value = row['metrics'][objective]
        if best is None or not math.isclose(value, best, rel_tol=1e-10, abs_tol=1e-9):
            rank, best = i, value
        row['rank'] = rank
    return dict(groups=groups, options=rows, comparable=[r['id'] for r in ordered])


def report(out, result):
    rules = result['rules']
    mode = rules['mode']
    rows = [['编号', '筛选', '排序', '方向角_deg', '负一轴_m', '正一轴_m', '负二轴_m', '正二轴_m',
             '类别', '未列入原因', *COLUMNS.values(), '回读表']]
    for r in result['options']:
        rows.append([r['id'], '可比较' if r.get('rank') else '剔除', r.get('rank'), r['pattern']['angle_deg'],
                     *r['pattern']['margins_m'], r['reason_type'], '。'.join(r['reasons']),
                     *(r['metrics'].get(k) for k in COLUMNS), r.get('basis', {}).get('file')])
    di.csv_write(out/'方案比选.csv', rows)
    limits = rules['limits']
    title = '露天' if mode == 'open' else '地下'
    notes = [f'# {title}方案比选复核稿', '', '## 范围与条件', '',
             f"共 {len(rows)-1} 组。按{OBJECTIVES[rules['objective']][0]}排列，可比较 {len(result['comparable'])} 组。",
             f"原地纳入矿量至少 {limits['min_ore_t']} t，混合矿品位至少 {limits['min_mixed_grade_pct']}%，"
             f"废矿质量比至多 {limits['max_waste_ratio']}，能力约束年数至多 {limits['max_years']} 年。"
             "累计明确废石松方不得超过接纳空间。",
             '原安排逐年须满足运输和加工能力。' if limits['baseline_required']
             else '允许按运输和加工能力重新分年，原安排缺口另列。', '',
             '## 结果', '', '| 候选 | 排序 | 原地纳入矿量 t | 废矿质量比 | 能力约束年数 | 结果 |',
             '|---|---:|---:|---:|---:|---|']
    for r in result['options']:
        def fmt(k):
            v = r['metrics'].get(k)
            return f'{v:,.6g}' if v is not None else '—'
        state = '可比较' if r.get('rank') else '剔除，'+r['reason_type']
        notes.append(f"| {r['id']} | {r.get('rank', '—')} | {fmt('ore_t')} | {fmt('strip_ratio_t_t')} |"
                     f" {fmt('scenario_years')} | {state} |")
    notes.extend(['', '具体限值、拒绝原因和原安排缺口见《方案比选.csv》。空白表示未计算。',
                  '条件出处、原件摘要、种子块、轮廓和连接检查见 options.json。', '',
                  '## 使用限制', '', *('- '+n for n in NOTICE),
                  '', '## 回读', '',
                  '复核后一次只取一个候选目录下的 basis 表，用 design.py audit 追加一个 --basis 参数。'
                  '保留原始地质及其他依据，勿重复加入原轮廓或其他候选表。来源变化须重新核对映射并再运行 build。'])
    (out/'比选说明.md').write_text('\n'.join(notes)+'\n', encoding='utf-8')
    di.json_write(out/'options.json', result)


def run(path, rule_path, out):
    watched = {}
    def read(file):
        watched[file] = design.sha(file)
        return design.load(file)
    spec, rules = read(path), read(rule_path)
    need(isinstance(spec, dict) and isinstance(rules, dict), '设计输入与条件应为 JSON 对象')
    source = dict(design=path.name, design_sha256=watched[path], rules=rule_path.name,
                  rules_sha256=watched[rule_path], original_files=[], scope='独立设计快照，仅核对输入摘要和字段')
    manifest = path.with_name('manifest.json')
    if path.name.casefold() == 'design.json':
        if manifest.is_file():
            source['manifest_sha256'] = design.sha(manifest)
            watched[manifest] = source['manifest_sha256']
            source['package'] = design.verify(path.parent)
            source['scope'] = '核对设计包内清单及其原件索引，未重新打开外部原件'
        for name in ('audit.json', 'mapping.json'):
            file = path.with_name(name)
            if manifest.is_file() or file.is_file():
                obj = read(file)
                source[file.stem+'_sha256'] = watched[file]
                if name == 'audit.json':
                    source['audit'] = obj
                else:
                    source['original_files'] = obj['sources']
    audit = audit_inputs(spec, rules, source)
    result = compare(spec, rules, audit, out)
    result.update(schema='3dmine-options/2', source=source, rules=rules, audit=audit,
                  objective=OBJECTIVES[rules['objective']][0], warnings=NOTICE)
    report(out, result)
    for file, sha in watched.items():
        need(design.sha(file) == sha, '运行期间输入发生变化 '+file.name)
    di.json_write(out/'options-files.json', dict(schema='3dmine-options-files/2', files=design.inventory(out)))
    return result


def build(design, rules, out):
    """Read two local UTF-8 JSON files. Publish one new result directory."""
    path, rule_path, out = Path(design).resolve(), Path(rules).resolve(), Path(out).absolute()
    need(not out.exists() and not out.is_symlink(), '输出目录须为新路径')
    if path.name.casefold() == 'design.json' and path.with_name('manifest.json').is_file():
        need(not out.resolve().is_relative_to(path.parent), '请将比选结果置于原设计包之外')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.options-', dir=out.parent) as td:
        folder = Path(td)/'result'
        folder.mkdir()
        try:
            result = run(path, rule_path, folder)
        except (KeyError, TypeError, IndexError, ArithmeticError, AttributeError, RecursionError) as exc:
            raise ValueError('设计输入结构或量级错误 '+str(exc)) from exc
        need(not out.exists() and not out.is_symlink(), '输出目录已被占用')
        folder.rename(out)
    return result


def main():
    p = argparse.ArgumentParser(description='从地质块和给定工程条件生成比选复核稿')
    p.add_argument('--design', type=Path, required=True, help='设计核查的 design.json')
    p.add_argument('--rules', type=Path, required=True, help='显式比选条件 JSON')
    p.add_argument('--out', type=Path, required=True, help='新的输出目录')
    opt = p.parse_args()
    try:
        result = build(opt.design, opt.rules, opt.out)
    except (OSError, ValueError) as error:
        p.exit(2, '比选未执行。'+str(error)+'\n')
    print(json.dumps(dict(total=len(result['options']), comparable=result['comparable'],
                          out=str(opt.out)), ensure_ascii=False))
    return 0 if result['comparable'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
