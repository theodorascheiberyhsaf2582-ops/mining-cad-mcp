"""Offline standard references and checks of a rendered sheet.

Only public metadata and short working notes are distributed. No tab, project,
drawing, user preference or network resource is opened to answer catalog().
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import re

import cad_appearance as ink
import cad_keys as keys

SCHEMA = 'mining-cad-standards/1'
PIN = '355f942106ab49aa6e1c477d9d67b1d23f060047d7ae669a331cae6839d0b3e1'
FAMILIES = ('OP-01','OP-02','UG-01','UG-02','UG-03','UG-04','RD-01','RD-02','RD-03','REPORT')
VENT_KEYS = ('VENT_DOOR','VENT_REGULATOR','VENT_STOPPING','VENT_CURTAIN','VENT_FOCUS',
             'VENT_FORWARD','VENT_REVERSE','VENT_ZERO','VENT_MISSING')


@lru_cache(maxsize=1)
def _reference():
    # Keep portable metadata readable by a client without Python. A new release
    # changes the data, its version and this pin together, never a local preset.
    path = Path(__file__).resolve().with_name('cad_standards.json')
    ink.need(path.resolve() == path and path.is_file() and path.stat().st_size < 131072,
             '制图依据文件不可用。请核对本机安装版本。')
    raw = path.read_bytes()
    ink.need(hashlib.sha256(raw).hexdigest() == PIN, '制图依据版本有变化，请核验程序文件。')
    doc = json.loads(raw.decode('utf-8'))
    ink.need(doc['schema'] == SCHEMA and tuple(doc['sheets']) == FAMILIES and
             all(r['source'] in doc['sources'] for r in doc['rules']), '制图依据索引与工作台版本不一致。')
    return doc


def _summary(doc):
    return {k: copy.deepcopy(doc[k]) for k in
            ('schema','version','verified_on','scope','limits','width_unit','notes')}


def _legend(sheet):
    if sheet == 'UG-04':
        return list(VENT_KEYS)
    pairs = keys._REPORT if sheet == 'REPORT' else keys._CAPTIONS.get(sheet,{})
    return list(dict.fromkeys(pairs.values()))


def _applies(rule, sheet):
    return any(item in ('*',sheet,sheet.split('-')[0]) for item in rule['families'])


def _fields(sheet, has_legend):
    frame=['color','width','dash','textColor','weight','size']
    if sheet!='REPORT':
        frame=['border',*frame,'accent','panel','banner','reference']
    legend=['heading']
    if sheet not in ('REPORT','UG-04'):
        legend.append('sample')
    legend+=['textColor','weight','size','items']
    return dict(color_format='#rrggbb', width_unit='0.01 mm', point_and_size_unit='%',
                values={k:sorted(values) if isinstance(values,set) else list(values) for k,values in ink.VALUES.items()},
                text_limits=dict(ink.STRINGS), pen=sorted(ink.PEN), typography=sorted(ink.TYPE),
                size_max=dict(default=100, native_legend_item=110),
                frame=frame, legend=legend if has_legend else [],
                legend_item=sorted(ink.PEN | ink.TYPE | {'label','sync'}),
                scope='图种范围。图页缺测、图例是否存在和单个对象的字段以 editable 为准。',
                sync='开启同步时条目指定的画笔覆盖相应主图符号。关闭时主图改回图层画笔。')


def search(query, sheet=None):
    """Find public rule summaries. No project, session or user history enters the index."""
    import unicodedata
    ink.need(type(query) is str and len(query)<=64 and query.strip() and
             query.isprintable() and (sheet is None or sheet in FAMILIES), '请指定检索词或图种。')
    doc = _reference()
    def clean(s):
        return unicodedata.normalize('NFKC',s).casefold().replace(' ','').replace('—','-')
    terms = [clean(t) for t in query.split()]
    ink.need(1<=len(terms)<=8 and all(terms), '请用不超过八个简短关键词。')
    def match(s):
        target = clean(s)
        return all(t in target for t in terms)
    coal = any(re.search(r'(?<!非)煤矿|煤炭矿井|50593',t) for t in terms)
    rules = []
    refs = set()
    for row in doc['rules']:
        if coal or sheet and not _applies(row, sheet):
            continue
        source = row['source']
        text = ' | '.join([source,doc['sources'][source]['label'],row['id'],row['title'],
                           row['clause'],row['text'],*row.get('keywords',())])
        if match(text):
            rules.append(copy.deepcopy(row))
            refs.add(source)
    # A scope-only reference, such as the separate coal discipline, has no
    # assigned sheet. Keep it discoverable without applying it to this mine.
    if coal:
        # A substring match in “非煤矿山” would invert applicability.
        if sheet is None:refs.add('GB/T 50593-2010')
    elif sheet is None:
        refs.update(k for k,v in doc['sources'].items() if match(k+' | '+v['label']))
    return dict(schema=SCHEMA,version=doc['version'],verified_on=doc['verified_on'],sheet=sheet,
                rule_count=len(rules),rules=rules,limits=doc['limits'],
                scope_note='煤矿须另查煤炭专业标准，当前图种不提供煤矿规则。' if coal else doc['scope'],
                sources={k:copy.deepcopy(v) for k,v in doc['sources'].items() if k in refs},
                note='只检索本地索引。多个词用空格分开，均需命中。来源若没有对应规则，只供核实专业范围。'
                     '未找到时请简化检索词，另查适用版本和正式条文。')


def catalog(sheet=None):
    """Return an isolated, JSON-safe view of the referenced drawing family."""
    doc = _reference()
    out = _summary(doc)
    if sheet is None:
        return dict(out, sheets=[dict(sheet=k,label=v['label']) for k,v in doc['sheets'].items()],
                    sources=copy.deepcopy(doc['sources']), rule_count=len(doc['rules']),
                    next_tool='cad_standards', example=dict(sheet='RD-02'))
    ink.need(type(sheet) is str and sheet in FAMILIES, '请用 cad_standards 无参查看可用图号。')
    out.update(copy.deepcopy(doc['sheets'][sheet]))
    rows = [{k:v for k,v in rule.items() if k!='families'} for rule in doc['rules'] if _applies(rule,sheet)]
    available = {r['id'] for r in rows}
    targets = doc['style_reviews']
    out['style_reviews'] = {group:{k:[x for x in choices if x in available] for k, choices in
                                     targets[group].items()} for group in ('scope', 'field')}
    out['style_reviews']['sheet'] = [x for x in targets['sheet'].get(sheet, []) if x in available]
    refs = {r['source'] for r in rows}
    names = out['layer_keys']
    legend = _legend(sheet)
    sym = [s for s in names if keys.symbol_allowed('PLAN' if sheet=='REPORT' else sheet,s)]
    labels = {k:keys.label(k) for k in dict.fromkeys(names+legend)}
    if 'INDUSTRY_AND_MINERAL' in labels:
        labels['INDUSTRY_AND_MINERAL'] = '工业设施及矿化带'
    out.update(sheet=sheet, appearance_families=sorted(keys._REPORTS) if sheet=='REPORT' else [sheet],
               sources={k:copy.deepcopy(v) for k,v in doc['sources'].items() if k in refs},
               rules=rows, legend_keys=legend, labels=labels, symbol_layers=sym,
               symbol_legends=['OPEN_END','SELECTED'] if sheet=='RD-01' else [],
               style_fields=_fields(sheet, bool(legend)), reference_widths=list(doc['reference_widths']) if sheet.startswith('RD-') else [])
    out['output_pens'] = dict(dxf_widths=list(ink.plot.WEIGHTS), width_unit='0.01 mm',
                              dash_mm={k:list(v) for k,v in ink.DASH.items()},
                              note='宽度按最邻近的 DXF 线宽档写入，等距取细档。线型保留纸上线段及间距，按锁定视口复核。')
    out['output_pens']['road_series'] = width_series(out)
    return out

_PENS = {'solid':'实线','axis':'点划线','dot':'点线','dash':'虚线'}
_PLAN = {'OP-01','UG-01','UG-02','UG-04','RD-01','PLAN','LEVEL','BENCH','BLOCK_PLAN'}


def width_series(spec):
    """GB 50162 series, expressed in the same unit as the editor."""
    for row in spec.get('rules', ()):
        if row['id']=='road-pens':
            return [round(x*100) for x in row['parameters']['series']]
    return []


def check_width(spec, value):
    """Screen one width only. Ignore templates, line roles and drawing complexity."""
    series = width_series(spec)
    if not series:
        return None
    return dict(source='GB 50162-92', clause='2.4.1', unit='0.01 mm', value=value,
                listed=value in series if value is not None else None)


def _road_metrics(add, spec, ops, widths):
    series = width_series(spec)
    rule = next(r for r in spec['rules'] if r['id']=='road-pens')
    off = sorted({v for v in widths if round(v*100,4) not in series})
    if off:
        names = '、'.join(f'{n:g}' for n in off[:5])
        desc = names+(' 等' if len(off)>5 else '')+' mm 未列在 2.4.1 系列中。请复核图线用途。'
    else:
        desc = '本页检出的线宽均在 2.4.1 系列中。另查图线用途和粗细搭配。'
    limit = rule['parameters']['preferred_count_max']
    if len(widths)>limit:
        desc += f'共 {len(widths)} 档，超过建议的 {limit} 档，按图面复杂程度复核。'
    add('road-pens','道路图线系列',desc,'attention' if off or len(widths)>limit else 'observed')
    from cad_clearance import scan
    gap = next(r['parameters']['minimum_clearance'] for r in spec['rules'] if r['id']=='road-clear')
    result = scan(ops, spec['sheet'], gap)
    n = result['pairs']
    desc = f'初筛 {n} 对，{result["near"]} 对小于 {gap:g} mm。' if n else '未找到可比的平行实线片段。'
    if result['minimum_mm'] is not None:
        desc += f'样本最小净距约 {result["minimum_mm"]:.3f} mm。'
    if result['status']=='partial':
        desc += '仅完成部分抽查。'
    if result['examples']:
        row = result['examples'][0]
        desc += '请核对'+'、'.join(dict.fromkeys(spec['labels'][row[k]] for k in ('a','b')))+'。'
    desc += '仅查主图部分平行实线，虚线和其余图元另核。'
    add('road-clear','图线净距初筛',desc,'attention' if result['near'] else 'manual')
    return dict(series=series, unit='0.01 mm', outside_mm=off, count=len(widths),
                preferred_count_max=limit, clearance=dict(result, unit='mm', threshold=gap))

def _paper_pen(o, mono):
    dash = tuple(o.get('dash', ()))
    pattern = next((k for k,v in ink.DASH.items() if v == dash), 'custom')
    return (round(o['width'], 6), pattern, ink.plot.style_color(o['color'], mono, o['layer']))


def _describe_pen(pen):
    return f"{pen[0]:.2f} mm " + _PENS.get(pen[1], '自定义线型')


def _binding(add, spec, ops, size):
    params = next(r['parameters'] for r in spec['rules'] if r['id']=='road-page')
    target = [params['binding']]+[params['other']]*3
    ref = ['frame','','border']
    outer = [o for o in ops if o['layer']=='FRAME' and o['type']=='path' and o.get('color')]
    if not outer or not outer[0].get('closed') or len(outer[0]['xy'])!=4:
        add('road-page','道路图框','未识别纸面主框，请对照图纸核实。','attention',ref)
        return
    points = outer[0]['xy']
    w,h = size
    xs,ys = zip(*points)
    margins = [min(xs),w-max(xs),min(ys),h-max(ys)]
    block = set(points)=={(x,y) for x in (min(xs),max(xs)) for y in (min(ys),max(ys))}
    label = f'左 {margins[0]:g}，右 {margins[1]:g}，上 {margins[2]:g}，下 {margins[3]:g} mm。'
    if not block or margins!=target:
        add('road-page','主框留边',label+'请核对装订方向和尺寸。','attention',ref)
    else:
        decorate = any(x<min(xs) or x>max(xs) or y<min(ys) or y>max(ys)
                       for o in outer[1:] for x,y in o['xy'])
        add('road-page','主框留边',label+('外框装饰伸入留边，请按用途确认。' if decorate else ''),
            'difference' if decorate else 'observed',ref)
    if outer[0]['color'].lower()=='#ffffff':
        add('road-page','图框线色','白色主框在白纸上可能不可见。','attention',['frame','','color'])


def _road_facts(add, spec, ops, original, config, mono):
    """Compare final strokes, including legend overrides. Never infer missing ground."""
    rows = {e['key']:e for e in keys.entries(original)}
    items = config.get('legend',{}).get('items',{})
    kind = {'RD-01':'road-plan','RD-02':'road-cross','RD-03':'road-long'}[spec['sheet']]
    for layer, target in spec['recommended_layers'].items():
        label = spec['labels'][layer]
        focus = rows.get(layer)
        actual = {_paper_pen(o,mono) for o in ops if o['layer']==layer and o['type']=='path' and o.get('color')}
        if not actual:
            add(kind, label, '本页无可比线段。核对资料覆盖范围和孤立点。', 'attention')
            continue
        style = items.get(layer,{})
        strokes = {v[:2] for v in actual}
        base = target['width']/100, target['dash']
        changed = sorted(strokes - {base})
        differences = {key for k,key in enumerate(('width','dash')) if any(p[k]!=base[k] for p in strokes)}
        prop = 'width' if 'width' in differences else 'dash'
        linked = differences.intersection(style) if style.get('sync') else set()
        if linked:
            prop = 'width' if 'width' in linked else 'dash'
        ref = ['legend' if style.get('sync') and prop in style else 'layers', layer, prop]
        desc = '、'.join(_describe_pen(p) for p in sorted(strokes)[:3])
        if changed:
            desc += '。工作台参考值为 ' + _describe_pen(base)
        add(kind, label, desc, 'difference' if changed else 'observed', ref)
        if focus and focus['layer']==layer:
            swatch = {_paper_pen(ops[i],mono) for i in focus['mark'] if ops[i].get('color')}
            if swatch != actual:
                fields = [(k,name) for k,name in enumerate(('width','dash','color'))
                          if {p[k] for p in swatch}!={p[k] for p in actual}]
                prop = fields[0][1] if fields else 'color'
                title = {'width':'线宽','dash':'线型','color':'当前输出颜色'}[prop] if fields else '画法'
                add(kind, label+'图例', f'图例与主图的{title}不同，请确认独立设置。',
                    'difference',['legend',layer,prop])
        if any(p[2]=='#ffffff' for p in actual):
            add(kind, label+'颜色', '存在白色图线，检查白纸打印可见性。','attention',
                ['legend' if style.get('sync') and 'color' in style else 'layers',layer,'color'])


def _white_facts(add, spec, ops, original, config):
    """Route each warning to the control that actually turned that ink white."""
    before = original['ops']
    white = [i for i, op in enumerate(ops) if (op.get('color') or '').lower() == '#ffffff'
             and (i >= len(before) or (before[i].get('color') or '').lower() != '#ffffff')
             and not (op['type']=='path' and op['layer'] in spec['recommended_layers'])]
    if not white:
        return
    legend = config.get('legend', {})
    items = legend.get('items', {})
    links = keys.linked(original) if items else {}
    marks = {i: (e['key'], e['layer']) for e in keys.entries(original)
             for i in [*e['mark'],e['text']]}
    native = spec['sheet'] != 'REPORT'

    def owner(i):
        op = ops[i]
        layer = op['layer']
        prop = 'textColor' if op['type']=='text' else 'color'
        if i in marks:
            key, source = marks[i]
            if prop in items.get(key, {}):
                return 'legend', key, prop
            if prop == 'textColor':
                return 'legend', '', prop
            return 'layers', source, prop
        if i < len(before) and ink._heading(before[i], native) and 'textColor' in legend:
            return 'legend', '', prop
        if layer in ink.FRAME:
            if (i < len(before) and 'accent' in config.get('frame', {}) and
                    ink._frame_field(before[i], native, i == 0) == 'accent'):
                return 'frame', '', 'accent'
            return 'frame', '', prop
        key = links.get(i)
        if items.get(key, {}).get('sync') and prop in ink.PEN and prop in items[key]:
            return 'legend', key, prop
        return 'layers', layer, prop

    counts = {}
    for i in white:
        target = owner(i)
        counts[target] = counts.get(target, 0) + 1
    for target, n in counts.items():
        group, key, prop = target
        title = {'layers':'图层','frame':'图框','legend':'图例'}[group]
        attr = {'color':'线色','accent':'强调色','textColor':'文字颜色'}[prop]
        label = spec['labels'].get(key, '')
        add('linework', ' · '.join(v for v in (title, label, attr) if v),
            f'本次样式有 {n} 处图线或文字改为白色。核对底色和打印效果。', 'attention', list(target))


def _vent_facts(add, info):
    rows = info['rows']
    controls = [r for r in rows if r['control']]
    count = lambda name: sum(r['direction']==name for r in rows)
    absent = sum(r.get('point_m') is None for r in controls)
    source = {'saved':'VSM 存档','independent':'独立试算','none':'无风量来源'}.get(info['source'],'来源待核')
    add('vent','本图范围',f"选列 {len(rows)}/{info['physical_count']} 条实体风路，"
        f"设施 {len(controls)}/{info['control_count']} 处。全矿设备、构筑物和隔离区域需另核。",'manual')
    add('vent','风量来源',source+'。本次出图未运行原厂解算。','manual')
    add('vent','风向判读',f"正向 {count('forward')}，反向 {count('reverse')}，零 {count('zero')}，"
        f"近零 {count('near')}，缺测 {count('missing')}，冲突 {count('conflict')}。",
        'attention' if count('missing')+count('conflict') else 'observed')
    if absent:
        add('vent','设施位置',f'{absent} 处未定位，请对照设施表逐项核实。','attention')
    # Describe only the selected portion. Do not infer a door class from
    # pressure, state, a label, or records outside this local sheet.
    types = dict(ordinary=0,automatic=0,regulating=0,unknown=0)
    for row in controls:
        if row.get('kind') == 'door':
            key = row.get('door_type')
            types[key if type(key) is str and key in types else 'unknown'] += 1
    stated = info.get('door_types')
    if stated is not None:
        ink.need(type(stated) is dict and stated == types and
                 all(type(n) is int for n in stated.values()), '本页门型汇总与通风明细不一致。')
    if sum(types.values()):
        add('vent-door-type','本页风门',
            '普通 {ordinary}，自动 {automatic}，调节 {regulating}，门型待核 {unknown}。'
            '按选列表统计，调节风窗另列。'.format(**types),
            'attention' if types['unknown'] else 'observed')
    else:
        add('vent-door-type','本页风门','本页无风门记录，不能推断全矿没有风门。','manual')
    missing = sum(not r.get('arrow') and r['direction'] in ('forward','reverse') for r in rows)
    if missing:
        add('vent','图面标记',f'{missing} 条有方向的风路未绘箭头，请对照风路表。','attention')
    return dict(scope='local',door_types=types,door_count=sum(types.values()),airways=len(rows))


def _collect(samples, field, value):
    """Keep a bounded, order-independent sample even on a dense report page."""
    bucket = samples.get(field)
    if bucket is None:
        samples[field] = {value}
    elif value not in bucket and (len(bucket) < 3 or value < max(bucket)):
        bucket.add(value)
        if len(bucket) > 3:
            bucket.remove(max(bucket))


def _emit(row, name, samples):
    if not samples:
        return
    single, mixed = {}, {}
    for field, bucket in sorted(samples.items()):
        values = [list(v) if isinstance(v, tuple) else v for v in sorted(bucket)]
        single[field] = values[0] if len(values) == 1 else None
        if len(values) > 1:
            mixed[field] = values
    row[name] = single
    if mixed:
        row['mixed' if name == 'paper' else name+'_mixed'] = mixed


def _paper_sample(paper, original, approx, dxf, delta, before, after, mono):
    """Only display properties cross this boundary. Never copy an op or its coordinates."""
    def colour(o, prop='color'):
        return ink.plot.style_color(o[prop], mono, o['layer'], prop == 'fill')

    if not after.get('color') and not after.get('fill'):
        return
    if after['type'] == 'text':
        _collect(paper, 'textColor', colour(after))
        _collect(paper, 'weight', 'bold' if after['bold'] else 'regular')
        _collect(paper, 'size_mm', round(after['size'], 6))
        return
    if before.get('color'):
        width = round(before['width'], 6)
        _collect(original, 'width_mm', width)
        if round(width * 100, 4) not in ink.WIDTHS:
            approx.add('width')
        if before['type'] == 'path':
            dash = tuple(round(v, 6) for v in before['dash'])
            _collect(original, 'dash_mm', dash)
            if dash != ink.DASH[ink._dash(dash)]:
                approx.add('dash')
    if after.get('color'):
        _collect(paper, 'color', colour(after))
        width = round(after['width'], 6)
        actual = ink.plot.dxf_weight(after['width'])/100
        _collect(paper, 'width_mm', width)
        _collect(dxf, 'width_mm', actual)
        if actual!=width:
            delta.add('width')
        if after['type'] == 'path':
            dash = tuple(round(v, 6) for v in after['dash'])
            steps = tuple(round(v, 6) for v in ink.plot.dxf_pattern(after['dash']))
            _collect(paper, 'dash_mm', dash)
            _collect(dxf, 'dash_mm', steps)
    if after.get('fill'):
        _collect(paper, 'fill', colour(after, 'fill'))
    if after['type'] == 'circle':
        _collect(paper, 'radius_mm', round(after['radius'], 6))
        shape = after.get('symbol', 'circle')
        if shape in ink.VALUES['symbol']:
            _collect(paper, 'symbol', shape)


def _paper_rows(layers, legend, original, sheet, mono):
    # The style engine preserves indices, appending only frame decorations and banners.
    # Find samples by the original legend caption, never by a user's replacement text.
    marks = {i: row['key'] for row in keys.entries(original) if row['key'] in legend
             for i in [*row['mark'], row['text']]}
    by_layer = {key: ({}, {}, set(), {}, set()) for key in layers}
    by_item = {key: ({}, {}, set(), {}, set()) for key in legend}
    for i, before in enumerate(original['ops']):
        target = by_item[marks[i]] if i in marks else by_layer.get(before['layer'])
        if target is not None:
            _paper_sample(*target, before, sheet['ops'][i], mono)
    for entries, groups in ((layers, by_layer), (legend, by_item)):
        for key, (paper, old, approx, dxf, delta) in groups.items():
            row = entries[key]
            _emit(row, 'paper', paper)
            _emit(row, 'dxf', dxf)
            if delta:
                row['dxf_delta'] = sorted(delta)
            if approx:
                row['approximate'] = sorted(approx)
                _emit(row, 'original', {field+'_mm': old[field+'_mm'] for field in approx})


def _bindings(layer, row, source, legend, items):
    # Groups describe applicability per pen field. A path-only dash override can be
    # complete even when the layer also contains unrelated circles or text.
    default = {'': ink.PEN.intersection(row['base'])}
    groups = {}
    for key, fields in source.get('bindings', default).items():
        visible = ink.PEN.intersection(fields, row['base'])
        if visible:
            groups.setdefault(key if key in legend else '', set()).update(visible)
    if not groups:
        return
    row['bindings'] = {key: sorted(fields) for key, fields in sorted(groups.items())}
    for field in sorted(ink.PEN.intersection(row['base'])):
        relevant = [key for key, fields in row['bindings'].items() if field in fields]
        owners = [key for key in relevant if key and items.get(key, {}).get('sync') and field in items[key]]
        if not owners:
            continue
        scope = 'all' if len(owners) == len(relevant) else 'partial'
        row.setdefault('overrides', {})[field] = dict(scope=scope, keys=owners)
        for key in owners:
            legend[key].setdefault('controls', {}).setdefault(layer, []).append(field)


def _editable(spec, appearance, config, original, sheet, mono):
    """Allowlisted style metadata for external assistants. No names or lettering."""
    from cad_style_transfer import SCHEMA as transfer
    groups = spec['style_fields']
    pen = ink.PEN | ink.TYPE
    # Alias keys, fixed labels and the inherited/default pen can differ by page.
    # Offer only members the editor can actually load from a single group.
    layers = {}
    legend = {}
    def values(source, keys):
        # No free text, custom labels, paths, team names or style identifiers.
        visible = set(keys) & (ink.INK | set(ink.VALUES) | {'sync'})
        return {k:source[k] for k in sorted(visible) if k in source}
    for r in appearance['layers']:
        key = r['key']
        if key not in spec['layer_keys']:
            continue
        layer = values(r['source'], pen)
        if layer:
            layers[key] = dict(label=spec['labels'][key], base=layer,
                               style=values(config.get('layers',{}).get(key,{}),layer))
    rules = config.get('legend',{})
    for r in appearance['legend']:
        key = r['key']
        if r['fixed'] or key not in spec['legend_keys']:
            continue
        base = values(r['source'],pen)
        sync = bool(r['layer'] and ink.PEN.intersection(base))
        fields = [*base,'label']+(['sync'] if sync else [])
        legend[key] = dict(label=spec['labels'][key],layer=r['layer'] if r['layer'] in layers else '',base=base,
                           fields=fields,style=values(rules.get('items',{}).get(key,{}),fields))
    layers = dict(sorted(layers.items()))
    legend = dict(sorted(legend.items()))
    _paper_rows(layers, legend, original, sheet, mono)
    for source in sorted(appearance['layers'], key=lambda r: r['key']):
        key = source['key']
        if key in layers:
            _bindings(key, layers[key], source, legend, rules.get('items', {}))
    framed = appearance['framed']
    frame_fields = groups['frame'] if framed else ['color','width','dash','textColor','weight','size']
    heading = (['heading'] if appearance['heading'] else []) + (['sample'] if framed and appearance['sample'] else [])
    common = heading+['textColor','weight','size','items'] if legend else []
    # Synchronisation is a family setting. A page can bear the sample without
    # its companion layer, e.g. a cross section with no ground survey.
    family_sync = sorted(key for key in spec['legend_keys']
                         if rules.get('items', {}).get(key, {}).get('sync') is True)
    name = spec['sheet']+' 示例'
    example = dict(schema=transfer,name=name,scope='frame',data={'color':'#17566e'})
    return dict(preset_schema=transfer, example=example, values=groups['values'], text_limits=groups['text_limits'],
                size_max=dict(default=100,legend_item=110 if framed else 100),
                layers=layers, frame=dict(fields=frame_fields,style=values(config.get('frame',{}),frame_fields)),
                legend=dict(fields=common,style=values(rules,common),items=legend,family_sync=family_sync),
                note='每次返回一个分组的样式 JSON，只传要改变的字段。layers 按图层键填写。'
                     'base 是可调控件的候选值，切勿整组回填。approximate 标出近似项，original 给出对应原始笔画。'
                     'paper 是预览和 PDF 的标称纸面值，灰度时以转换后的颜色为准。_mm 表示毫米，dash_mm 空数组为实线。'
                     'dxf 是将写入的线宽和完整线型周期。DXF 按 A3 锁定视口复核，打印样式可能覆盖笔宽。'
                     'dxf_delta 列出与 PDF 不同的字段。空值表示多种画法，mixed、dxf_mixed 和 original_mixed 每项至多列三种样值。'
                     'bindings 按图例键列出可关联的画笔字段，空键表示未关联。overrides 标明实际接管的图例，'
                     'all 和 partial 指可用该字段的全部或部分图元。controls 列出图例实际接管的层和字段。'
                     '图例条目放在 legend 分组的 data.items。style 仅列本页明确指定的非文字样式，原文字未随表发送。'
                     '颜色用小写 #rrggbb，线宽单位 0.01 mm。点大小和字号为百分比。仅原生图例条目可选择大于 100 的字号。'
                     '图例 sync=true 时，明确设置的符号属性优先于所关联图层。借助核对表查实际输出，勿更改缺测及安全提示。')


def review(sheet, *, original=None, config=None, mono=False, appearance=None):
    """Read the final paper operations. This checklist cannot certify a drawing."""
    fam = keys.family(sheet['code'])
    family = 'REPORT' if fam in keys._REPORTS or fam == 'OTHER' else fam
    spec = catalog(family)
    facts = []
    ids = {r['id'] for r in spec['rules']}

    def add(key,label,value,state='observed',ref=None):
        ink.need(key in ids, '制图核对项与图种不一致。')
        facts.append(dict(rule=key, label=label, value=value, state=state, ref=ref))

    ops = sheet['ops']
    w,h = ink.plot.PAPER
    add('sheet','输出纸幅',f'A3 横向 {w:g} × {h:g} mm。按实际大小打印。')
    long = sheet.get('longitudinal')
    if long:
        ratio = f"横向 1∶{long['horizontal']:g}，纵向 1∶{long['vertical']:g}"
    else:
        ratio = sheet.get('ratio') or '按原图签复核'
    add('scale','主图比例',ratio+' · '+(sheet.get('unit') or '图面毫米'),
        'manual' if family=='REPORT' else 'observed')
    if original and config:
        _white_facts(add, spec, ops, original, config)
    if fam in _PLAN:
        present = any(o['layer']=='NORTH' and o['type']=='path' and
                      any((o.get(k) or '').lower() not in ('','#ffffff') for k in ('color','fill')) for o in ops)
        add('road-plan' if fam=='RD-01' else 'mine-view','指北标志',
            '检出指北图层，仍须按坐标基准核向。' if present else '未检出非白色指北线，请核对原图、底色与方向说明。',
            'observed' if present else 'attention')
    text = [o for o in ops if o['type']=='text' and o.get('color')]
    if text:
        smallest = min(text,key=lambda o:o['size'])
        add('road-font' if family.startswith('RD-') else 'lettering','最小字号',
            f"图面标称 {smallest['size']:.2f} mm。按打印件核实字形和可读性。")
    widths = sorted({round(o['width'],6) for o in ops if o['type']!='text' and o.get('color')
                     and o['layer']!='PAPER'},reverse=True)
    is_road = fam.startswith('RD-')
    if widths:
        desc = ('、'.join(f'{v:.2f}' for v in widths)+' mm' if len(widths)<=5 else
                f'{len(widths)} 档，范围 {widths[-1]:.3f}～{widths[0]:.3f} mm')
        changed = is_road and any(round(v*100,4) not in spec['reference_widths'] for v in widths)
        if changed:
            desc += '。部分线宽与工作台参考组不同。'
        rule = 'road-pens' if is_road else 'pen'
        add(rule,'全图笔宽',desc,'difference' if changed else 'observed')
        # Include non-editable strokes too. Widths belong to the final pens, not
        # the layer's editable control or to a plotter's CTB/STB overrides.
        rounded = sorted({(round(o['width'],6), ink.plot.dxf_weight(o['width'])/100)
                          for o in ops if o['type']!='text' and o.get('color') and o['layer']!='PAPER'})
        differing = [(a,b) for a,b in rounded if a!=b]
        desc = '线宽相同。'
        if differing:
            desc = '、'.join(f'{a:g} → {b:.2f}' for a,b in differing[:4])
            desc += (' 等 '+str(len(differing))+' 组' if len(differing)>4 else '')+' mm。'
        add(rule,'PDF → DXF 笔宽',desc+'按 A3 锁定视口复核，打印样式可能覆盖线宽。',
            'difference' if differing else 'observed')
    if 'cut-view' in ids and (fam in ('OP-02','UG-03','RD-02','SECTION','BLOCK_SECTION')):
        add('cut-view','剖切位置','请按同一剖切位置、观察方向及标注单位，对照平面图和剖面或断面。','manual')
    road_metrics = {}
    if is_road:
        road_metrics = _road_metrics(add, spec, ops, widths)
        _binding(add, spec, ops, (w,h))
        _road_facts(add, spec, ops, original or sheet, config or {}, mono)
        if long:
            n, t = long['ground_count'],long['stations']
            add('road-long','原地面覆盖',f'{n}/{t} 个中桩有高程。缺失处保留断线。' if n<t else f'{n}/{t} 个中桩有高程。',
                'attention' if n<t else 'observed')
        if sheet.get('cross'):
            status = sheet['cross']['status']
            add('road-earth','断面端点',f'左侧{status[0]}，右侧{status[1]}。高差不代表工程量。',
                'attention' if any(s!='已对照' for s in status) else 'observed')
    vent_metrics = None
    if fam=='UG-04':
        vent_metrics = _vent_facts(add, sheet['vent'])
        add('vent-current','图纸更新','本页无全矿图更新台账或签字。按实际矿山阶段核实最近修订。','manual')
    if fam=='UG-03':
        add('mine-view','断面标注','尺寸标注为毫米，局部 U、V 坐标及模型单位为米。核实断面基准与视向。','manual')
    if family=='REPORT':
        add('title','原报告图签','请对照封存图原件核实图签和原比例，逐图确认纸面缩放。','manual')
    else:
        values = {o['value'] for o in text if o['layer']=='TITLE'}
        missing = [k for k,v in [('图号',sheet['code']),('图名',sheet['title']),('比例',sheet['ratio']),
                                  ('单位',sheet['unit'])] if v not in values]
        add('title','图签','确认图签是否完整，涉及'+ '、'.join(missing)+'。' if missing else
            '图号、图名、比例和单位已显示。阶段、日期、版本和签字另核。',
            'attention' if missing else 'manual')
    return dict(schema='mining-cad-check/1',sheet=family,label=spec['label'],mono=bool(mono),
                page_family=fam,editable=_editable(spec, appearance or ink.describe(original or sheet),
                                                   config or {}, original or sheet, sheet, mono),
                version=spec['version'],verified_on=spec['verified_on'],scope=spec['scope'],limits=spec['limits'],
                facts=facts,rules=spec['rules'],sources=spec['sources'],style_reviews=spec['style_reviews'],
                reference=spec['recommended_layers'],width_unit=spec['width_unit'],road_metrics=road_metrics,
                **({'vent_metrics':vent_metrics} if vent_metrics else {}))
