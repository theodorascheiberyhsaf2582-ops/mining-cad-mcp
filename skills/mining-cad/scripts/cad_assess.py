"""Assess one exchanged preset against the editable fields of a single sheet.

This module never loads a project or service. A checklist is a description, not
proof of the drawing. Only identifiers from the local catalog can reach output.
"""
import json
import math
import re

import cad_appearance as ink
import cad_standards as standards
import cad_style_transfer as transfer


CHECK_LIMIT = 128 * 1024
_CHECK = '核对表格式、版本或可调字段不匹配，请重新复制本页核对表。'
_PRESET = '样式内容、格式或字形无效，请提供一份工作台导出的样式。'
_COLOR = re.compile('#[0-9a-f]{6}')
_MM = {'width': 'width_mm', 'dash': 'dash_mm', 'size': 'size_mm', 'point': 'radius_mm'}
_TEXT = set(ink.STRINGS)


def _need(ok):
    if not ok:
        raise ValueError(_CHECK)


def _pairs(pairs):
    obj = dict(pairs)
    _need(len(pairs) == len(obj))
    return obj


def _safe(obj, depth=0):
    _need(depth <= 12)
    if type(obj) is dict:
        for key, value in obj.items():
            _need(key.isprintable() and key not in ('__proto__', 'constructor', 'prototype'))
            _safe(value, depth+1)
    elif type(obj) is list:
        for value in obj:
            _safe(value, depth+1)
    elif type(obj) is str:
        _need(obj.isprintable())
    elif type(obj) is float:
        _need(math.isfinite(obj))
    elif type(obj) is int:
        _need(abs(obj) < 2**53)


def _decode(text, limit):
    _need(type(text) is str and 0 < len(text) <= limit and len(text.encode('utf8')) <= limit)
    obj = json.loads(text.removeprefix('\ufeff'), object_pairs_hook=_pairs)
    _need(type(obj) is dict)
    _safe(obj)
    return obj


def _fields(names, allowed):
    _need(type(names) is list and len(set(names)) == len(names) and set(names) <= set(allowed))
    return set(names)


def _value(key, value):
    if key in ink.INK:
        _need(type(value) is str and _COLOR.fullmatch(value))
    elif key == 'sync':
        _need(type(value) is bool)
    else:
        allowed = ink.VALUES[key]
        _need(type(value) is type(next(iter(allowed))) and value in allowed)


def _style(row, allowed):
    style = row['style']
    _need(type(style) is dict and style.keys() <= set(allowed) - _TEXT - {'items'})
    for k, v in style.items():
        _value(k, v)


def _samples(row, base):
    # A paper symbol can be visible but fixed, even on a point with editable radius.
    allowed = {_MM.get(k, k) for k in base}
    if 'point' in base:
        allowed.add('symbol')
    approx = _fields(row.get('approximate', []), base.keys() & {'dash', 'width'})

    def sample(k, v):
        if k == 'dash_mm':
            _need(type(v) is list and len(v) <= 64 and all(type(n) in (int, float) and n > 0 for n in v))
        elif k.endswith('_mm'):
            _need(type(v) in (int, float) and v > 0)
        else:
            _value(k, v)

    for name, multiple, keys in (('paper', 'mixed', allowed),
                                 ('original', 'original_mixed', {_MM[k] for k in approx})):
        values = row.get(name, {})
        groups = row.get(multiple, {})
        _need(type(values) is dict and values.keys() <= keys and type(groups) is dict)
        for key, v in values.items():
            if v is not None:
                sample(key, v)
        for key, group in groups.items():
            _need(key in values and values[key] is None and type(group) is list and 2 <= len(group) <= 3)
            for v in group:
                sample(key, v)


def _group(rows, spec, legend=False):
    names = spec['legend_keys' if legend else 'layer_keys']
    symbols = spec['symbol_legends' if legend else 'symbol_layers']
    _need(type(rows) is dict and rows.keys() <= set(names))
    for name, row in rows.items():
        base = row['base']
        _need(type(base) is dict and base and base.keys() <= ink.PEN | ink.TYPE)
        _need('symbol' not in base or name in symbols)
        for key, v in base.items():
            if v is not None:
                _value(key, v)
        allowed = set(base)
        if legend:
            _need(row['layer'] in ('', name))
            allowed.add('label')
            if row['layer'] and ink.PEN.intersection(base):
                allowed.add('sync')
            _need(_fields(row['fields'], allowed) == allowed)
        _style(row, allowed)
        _samples(row, base)


def _links(layers, items):
    for name, row in layers.items():
        pen = ink.PEN.intersection(row['base'])
        groups = row.get('bindings', {})
        _need(type(groups) is dict and groups.keys() <= set(items) | {''})
        for fields in groups.values():
            _need(_fields(fields, pen))
        overrides = row.get('overrides', {})
        _need(type(overrides) is dict and overrides.keys() <= pen)
        for field, info in overrides.items():
            owners = _fields(info['keys'], items)
            _need(owners and info['scope'] in ('all', 'partial'))
            for key in owners:
                item = items[key]
                _need('sync' in item['fields'] and item['style'].get('sync') is not False)
                if 'controls' in item:
                    _need(field in item['controls'].get(name, ()))
            if groups:
                possible = {k for k, fields in groups.items() if field in fields}
                _need(owners <= possible and (info['scope'] == 'all') == (owners == possible))
    for key, item in items.items():
        _need(not item['layer'] or key in layers)
        controls = item.get('controls', {})
        _need(type(controls) is dict and controls.keys() <= layers.keys())
        for name, fields in controls.items():
            layer = layers[name]
            _need(_fields(fields, ink.PEN.intersection(layer['base'])))
            if 'bindings' in layer:
                _need(set(fields) <= set(layer['bindings'].get(key, ())))
            if 'overrides' in layer:
                _need(all(key in layer['overrides'][f]['keys'] for f in fields))


def _check(doc):
    _need(doc['schema'] == 'mining-cad-check/1' and type(doc['mono']) is bool)
    spec = standards.catalog(doc['sheet'])
    report = spec['sheet'] == 'REPORT'
    _need(doc['page_family'] in spec['appearance_families'] or report and doc['page_family'] == 'OTHER')
    _need(doc['version'] in (spec['version'], '2027.01.01.1'))
    if 'page' in doc:
        page = doc['page']
        _need(all(type(page[k]) is int and 1 <= page[k] <= page['total']
                  for k in ('number', 'total', 'family_count')))
        _need(page['total'] <= 512 and page['scope'] == 'family')
    # Do not use instructions, links, descriptions, captions or pasted reference
    # values to infer capabilities. The local version owns the field vocabulary.
    sources = {r['id']: r['source'] for r in spec['rules']}
    _need(type(doc['sources']) is dict and type(doc['rules']) is list and type(doc['facts']) is list)
    ids = {r['id'] for r in doc['rules']}
    _need(doc['rules'] and doc['facts'] and len(ids) == len(doc['rules']))
    _need(all(r['source'] == sources[r['id']] and type(doc['sources'][r['source']]) is dict
              for r in doc['rules']))
    _need(all(f['rule'] in ids and f['state'] in ('observed', 'manual', 'attention', 'difference')
              for f in doc['facts']))
    edit, local = doc['editable'], spec['style_fields']
    _need(edit['preset_schema'] == transfer.SCHEMA and edit['values'] == local['values'] and
          edit['text_limits'] == local['text_limits'])
    cap = local['size_max']
    _need(edit['size_max'] == dict(default=cap['default'],
          legend_item=cap['default' if report else 'native_legend_item']))
    layers, frame, legend = edit['layers'], edit['frame'], edit['legend']
    items = legend['items']
    _group(layers, spec)
    _group(items, spec, True)
    _links(layers, items)
    frame_fields = {'color', 'width', 'dash', *ink.TYPE} if report else set(local['frame'])
    _need(_fields(frame['fields'], frame_fields) == frame_fields)
    common = _fields(legend['fields'], local['legend'])
    _need((common >= ink.TYPE | {'items'} if items else not common) and not (report and 'sample' in common))
    _style(frame, frame_fields)
    _style(legend, common)
    return spec, edit


_NOTES = {
    'adjustable': '本页可调。',
    'white': '使用纯白画笔时，部分线条或文字可能消失在白纸上。请放大查看并试印。',
    'earlier': '收到上一版目录的核对表。可调字段按原表收窄，参考索引已更新，请重新核对来源。',
    'overridden': '此项全部由图例条目接管，单改当前字段不能改变对应图面。',
    'partial': '部分对象受图例条目接管，其他对象仍用当前设置。',
    'sync': '图例同步开启，明确设置的画笔优先于所关联的主图图元。',
    'approximate': '控件值近似原始笔画，套用后即使同档也可能改变图面。',
    'mixed': '本项存在多种画法，统一设置可能消除原有差别。',
    'monochrome': '当前按灰度输出，不同颜色可能显示成同一灰度。',
    'text': '文字或字号仍须核对排版、缩放及留白。',
    'family': '同图种还有其他页。本次只核对所给图页，套用前请逐页复核。',
    'legacy': '核对表未提供完整纸面或关联信息，无法确定原笔画和图例影响范围。',
    'unknown_pages': '核对表未标明同图种页数，请另核其他图页。',
    'empty_sync': '单独开启同步时，只有条目已明确指定的画笔会传到主图。',
    'unavailable': '包含本页不能套用的字段，请调整后再评估。'
}


def _targets(spec, edit, scope, data):
    """One row per supplied leaf, including absent and unknown targets."""
    if scope != 'layers':
        row = edit[scope]
        for field in sorted(data.keys() - {'items'}):
            yield field, '', row, field, data[field], row['fields']
        if scope == 'frame':
            return
    legend = scope == 'legend'
    table = edit['legend']['items'] if legend else edit['layers']
    known = spec['legend_keys' if legend else 'layer_keys']
    rows = data.get('items', {}) if legend else data
    for i, name in enumerate(sorted(rows), 1):
        key = name if name in known else '@' + str(i)
        row = table.get(name, {})
        allowed = row.get('fields' if legend else 'base', {})
        for field, value in sorted(rows[name].items()):
            path = ('items.' if legend else '') + key + '.' + field
            yield path, name, row, field, value, allowed


def _coverage(name, row, field, items):
    explicit = row.get('overrides', {}).get(field)
    if explicit:
        return explicit['scope']
    groups = [k for k, fields in row.get('bindings', {}).items() if field in fields]
    owners = [k for k in groups if k and (field in items[k].get('controls', {}).get(name, ()) or
              items[k]['style'].get('sync') and field in items[k]['style'])]
    if owners:
        return 'all' if len(groups) == len(owners) else 'partial'
    return None


def _evaluate(doc, spec, edit, preset):
    scope, data = preset['scope'], preset['data']
    items = edit['legend']['items']
    changes, warnings = [], set()
    if doc['version'] != spec['version']:
        warnings.add('earlier')
    if 'page' not in doc:
        warnings.add('unknown_pages')
    elif doc['page']['family_count'] > 1:
        warnings.add('family')
    if any('paper' not in r or ink.PEN.intersection(r['base']) and 'bindings' not in r
           for r in edit['layers'].values()):
        warnings.add('legacy')
    for path, name, row, field, value, allowed in _targets(spec, edit, scope, data):
        item = scope == 'legend' and bool(name)
        cap = edit['size_max']['legend_item' if item else 'default']
        reason = None
        if field not in allowed:
            reason = '本页缺少此对象或未开放该字段。'
        elif field == 'size' and value > cap:
            reason = '字号超过本页该项的可调上限。'
        if reason:
            warnings.add('unavailable')
            changes.append(dict(path=path, status='unavailable', flags=['unavailable'], message=reason))
            continue
        flags = []
        if scope == 'layers' and field in ink.PEN:
            coverage = _coverage(name, row, field, items)
            if coverage:
                flags.append('overridden' if coverage == 'all' else 'partial')
        if scope == 'legend' and not item and field in ink.TYPE:
            # Type specified on an individual caption wins over group settings.
            # A heading, when present, always follows the group.
            count = sum(field in r['style'] or field in data.get('items', {}).get(key, {})
                        for key, r in items.items())
            if count:
                flags.append('overridden' if count == len(items) and 'heading' not in allowed else 'partial')
        if item:
            # Loading merges supplied fields. A pasted false explicitly turns
            # off a link; omitting sync retains the existing state.
            merged = row['style'] | data['items'][name]
            if field in ink.PEN | {'sync'} and merged.get('sync') and 'sync' in allowed:
                flags.append('sync')
                if not ink.PEN.intersection(merged):
                    warnings.add('empty_sync')
        if field in row.get('approximate', ()):
            flags.append('approximate')
        if row.get('base', {}).get(field, False) is None or _MM.get(field, field) in row.get('mixed', {}):
            flags.append('mixed')
        if field in ('color','textColor') and value == '#ffffff':
            warnings.add('white')
        if doc['mono'] and field in ink.INK:
            flags.append('monochrome')
        if field in _TEXT | {'size', 'weight'}:
            warnings.add('text')
        warnings.update(flags)
        if not flags:
            flags.append('adjustable')
        links = spec['style_reviews']
        ids = list(dict.fromkeys(links['scope'][scope]+links['field'][field]+links['sheet']))
        change = dict(path=path, status=flags[0], flags=flags, rule_ids=ids,
                      message=''.join(_NOTES[f] for f in flags))
        if scope == 'layers' and field in spec['recommended_layers'].get(name, {}):
            recommended = spec['recommended_layers'][name][field]
            change['reference'] = dict(value=recommended, differs=value != recommended,
                                        unit=spec['width_unit'] if field == 'width' else '')
        changes.append(change)
    touched = {k for change in changes for k in change.get('rule_ids', ())}
    lookup = {r['id']:{k:r[k] for k in ('source','clause','title')} for r in spec['rules'] if r['id'] in touched}
    return dict(ok=True, sheet=spec['sheet'], page_family=doc['page_family'], scope=scope,
                reference_index=lookup, standards_version=spec['version'],
                applicable='unavailable' not in warnings, changes=changes,
                warnings=[_NOTES[k] for k in sorted(warnings)],
                notice='只按核对表评估本页样式参数。未打开工程、渲染图纸或保存样式，结果不能作为合规结论。')


def assess(check_json, preset_json):
    """Read only two bounded JSON strings. Never reveal parser, path or font errors."""
    error = _CHECK
    try:
        doc = _decode(check_json, CHECK_LIMIT)
        spec, edit = _check(doc)
        error = _PRESET
        raw = _decode(preset_json, transfer.LIMIT)
        preset = transfer.inspect(raw['scope'], preset_json)
        error = _CHECK
        return _evaluate(doc, spec, edit, preset)
    # Font loaders can raise their own exception types with paths or lettering.
    # Keep this public boundary opaque, including errors from bundled libraries.
    except Exception:
        raise ValueError(error) from None
