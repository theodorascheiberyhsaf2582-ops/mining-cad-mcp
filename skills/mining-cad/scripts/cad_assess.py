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
_RESULT_LIMIT = 256 * 1024
_EFFECT_LIMIT = 128
_TOO_MANY = '影响项过多，请将样式按对象拆分后逐份核对。'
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
        elif k == 'width_mm':
            _need(type(v) in (int, float) and 0 < v <= 4)
        elif k.endswith('_mm'):
            _need(type(v) in (int, float) and v > 0)
        else:
            _value(k, v)

    for name, multiple, keys in (('paper', 'mixed', allowed),
                                 ('dxf', 'dxf_mixed', allowed & {'width_mm', 'dash_mm'}),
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
    _need(doc['version'] in (spec['version'], '2027.01.01.3', '2027.01.01.2', '2027.01.01.1'))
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
    if 'family_sync' in legend:
        # Historical checklists have no family state. Never let this read-only
        # summary grant permission to edit a field absent on the source page.
        linked = _fields(legend['family_sync'], spec['legend_keys'])
        for key, item in items.items():
            if 'sync' in item['fields']:
                _need((key in linked) == (item['style'].get('sync') is True))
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
    'earlier': '收到旧版目录的核对表。可调字段按原表收窄，参考索引已更新，请重新核对来源。',
    'overridden': '此项全部由图例条目接管，单改当前字段不能改变对应图面。',
    'partial': '部分对象受图例条目接管，其他对象仍用当前设置。',
    'sync': '图例同步开启，明确设置的画笔优先于所关联的主图图元。',
    'approximate': '控件值近似原始笔画，套用后即使同档也可能改变图面。',
    'mixed': '本项存在多种画法，统一设置可能消除原有差别。',
    'monochrome': '当前按灰度输出，不同颜色可能显示成同一灰度。',
    'text': '文字或字号仍须核对排版、缩放及留白。',
    'family': '本册同组还有其他页。此处只核对所给图页，请在试用中查看「逐页影响」。',
    'family_link': '同组图例已开启同步。本页缺少对应主图笔画，改图例仍可能连带改变其他页的主图。请查逐页影响。',
    'legacy_link': '本页缺少对应主图笔画，旧核对表未记录同组是否已同步。其他页可能联动，请重新复制核对表或在试用中逐页检查。',
    'legacy': '核对表未提供完整纸面或关联信息，无法确定原笔画和图例影响范围。',
    'unknown_pages': '核对表未标明同图种页数，请另核其他图页。',
    'empty_sync': '单独开启同步时，只有条目已明确指定的画笔会传到主图。',
    'unavailable': '包含本页不能套用的字段，请调整后再评估。',
    'release': '关闭同步会释放此前接管的全部主图属性，包括这次未指定的线宽、颜色等。',
    'uncertain': '关联资料不完整，不能排除其他图层受同步影响，请更新本页核对表后复核。',
    'outside': '请求的线宽未列在 GB 50162-92 第 2.4.1 条的系列中，请核对线条用途。',
    'effective': '主图有效画笔与工作台参考值不同，请核对图面和交付要求。',
    'unknown_pen': '部分画笔无法从核对表还原，请在工作台对照主图确认。'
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


def _groups(row, field):
    return {k for k, fields in row.get('bindings', {}).items() if field in fields}


def _coverage(name, row, field, items):
    explicit = row.get('overrides', {}).get(field)
    if explicit:
        return explicit['scope'], explicit['keys']
    groups = _groups(row, field)
    if not groups:
        return 'unknown', []
    owners = [k for k in sorted(groups) if k and (field in items[k].get('controls', {}).get(name, ()) or
              items[k]['style'].get('sync') and field in items[k]['style'])]
    if owners:
        return ('all' if len(groups) == len(owners) else 'partial'), owners
    return None, []


def _underlying(row, field):
    """Recover the unlinked pen, never a nearest control or a rendered grey."""
    if field in row['style']:
        return row['style'][field]
    if field in row.get('approximate', ()):
        mm = row.get('original', {}).get('width_mm')
        if field == 'width' and mm is not None:
            return round(mm * 100, 4) or None
        return None  # No enum for a custom dash pattern.
    if 'paper' not in row and field in ('width', 'dash'):
        return None
    return row['base'].get(field)


def _effective(spec, layer, field, value, scope='all'):
    expected = spec['recommended_layers'].get(layer, {}).get(field)
    unit = spec['width_unit'] if field == 'width' else '%' if field == 'point' else ''
    if scope != 'all':
        value = None  # A group may have a value without defining the whole layer.
    status = 'partial' if scope == 'partial' else 'unknown' if value is None else 'known'
    result = dict(layer=layer, field=field, status=status, value=value, reference=expected, unit=unit,
                  differs=value != expected if value is not None and expected is not None else None)
    if field == 'width':
        width = standards.check_width(spec, value)
        if width:
            result['width_check'] = width
    return result


def _layer_result(spec, name, field, value, coverage, owners, items):
    if coverage == 'all':
        values = {items[k]['style'].get(field) for k in owners}
        value = values.pop() if len(values) == 1 else None
    return _effective(spec, name, field, value, coverage or 'all')


_ACTIONS = {
    'takeover': '图例开始接管该画笔。',
    'update': '已同步的图例画笔随本次调整更新。',
    'release': '解除图例接管，恢复图层设置或原始画笔。'
}


def _effects(spec, edit, data, changes, warnings):
    """Compare ownership per legend, layer and field, including aliases.

    Unspecified item properties survive a preset merge. Toggling sync changes
    *all* explicit pens, not only the ones present in the incoming record.
    """
    items, layers = edit['legend']['items'], edit['layers']
    effects = []
    pending = data.get('items', {})
    for key in sorted(items.keys() & pending.keys()):
        item = items[key]
        if 'sync' not in item['fields']:
            continue
        old = item['style']
        patch = {f:v for f,v in pending[key].items() if f in item['fields']}
        merged = old | patch
        was, now = old.get('sync', False), merged.get('sync', False)
        if not (was or now) or was == now and not ink.PEN.intersection(patch):
            continue
        start = len(effects)
        for layer, row in sorted(layers.items()):
            for field in sorted(ink.PEN.intersection(row['base'])):
                groups = _groups(row, field)
                marked = (field in item.get('controls', {}).get(layer, ()) or
                          key in row.get('overrides', {}).get(field, {}).get('keys', ()))
                if not groups:
                    # Legacy pages do not enumerate aliases or partial ownership.
                    warnings.add('uncertain')
                    if layer != item['layer'] and not marked:
                        continue
                    scope = 'unknown'
                elif key in groups:
                    scope = 'all' if groups == {key} else 'partial'
                else:
                    continue
                owned = marked or was and field in old
                controls = now and (owned or field in merged)
                if not (owned or controls):
                    continue
                fallback = _underlying(row, field)
                before = old.get(field) if owned else fallback
                after = merged.get(field) if controls else fallback
                effective = _effective(spec, layer, field, after, scope)
                direct = changes.get('items.' + key + '.' + field)
                if direct and layer == item['layer'] and field in patch:
                    direct['effective_reference'] = effective
                    if effective['differs']:
                        warnings.add('effective')
                if owned and controls and before == after:
                    continue
                action = 'release' if not controls else 'update' if owned else 'takeover'
                message = _ACTIONS[action]
                if action == 'release':
                    warnings.add('release')
                if before is None or after is None:
                    warnings.add('unknown_pen')
                    message += '缺少可还原的画笔值，请核对。'
                if scope == 'unknown':
                    message += '作用范围待核。'
                if after == '#ffffff' and field == 'color':
                    warnings.add('white')
                if effective['differs']:
                    warnings.add('effective')
                effects.append(dict(legend=key, layer=layer, field=field, action=action, scope=scope,
                                    before=before, after=after, effective_reference=effective, message=message))
                if len(effects) > _EFFECT_LIMIT:
                    raise _TooMany()
        if was and not now and len(effects) > start:
            changes['items.' + key + '.sync']['message'] += _NOTES['release']
    return effects


def _review_scope(doc, edit):
    page = doc.get('page', {})
    active = edit['legend'].get('family_sync')
    return dict(checked_page=page.get('number'), total=page.get('total'),
                family_count=page.get('family_count'), includes_all=page.get('family_count') == 1,
                family_sync=sorted(active) if active is not None else None,
                possible_links=[])


def _evaluate(doc, spec, edit, preset):
    scope, data = preset['scope'], preset['data']
    items = edit['legend']['items']
    changes, warnings = [], set()
    review_scope = _review_scope(doc, edit)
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
        effective = None
        if scope == 'layers' and field in ink.PEN:
            coverage, owners = _coverage(name, row, field, items)
            if coverage == 'unknown':
                warnings.add('uncertain')
            elif coverage:
                flags.append('overridden' if coverage == 'all' else 'partial')
            if coverage or field in spec['recommended_layers'].get(name, {}):
                effective = _layer_result(spec, name, field, value, coverage, owners, items)
                if effective['differs']:
                    warnings.add('effective')
                if effective['status'] == 'unknown':
                    warnings.add('unknown_pen')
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
            if field in ink.PEN and 'sync' not in allowed and not review_scope['includes_all']:
                active = review_scope['family_sync']
                if active is None or name in active:
                    flags.append('legacy_link' if active is None else 'family_link')
                    review_scope['possible_links'].append(path)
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
        if field == 'width':
            width = standards.check_width(spec, value)
            if width:
                change['width_check'] = width
                if not width['listed']:
                    warnings.add('outside')
        if effective:
            change['effective_reference'] = effective
        if scope == 'layers' and field in spec['recommended_layers'].get(name, {}):
            recommended = spec['recommended_layers'][name][field]
            change['reference'] = dict(value=recommended, differs=value != recommended,
                                        unit=spec['width_unit'] if field == 'width' else '')
        changes.append(change)
    effects = []
    if scope == 'legend':
        changes_by_path = {c['path']:c for c in changes if c['status'] != 'unavailable'}
        effects = _effects(spec, edit, data, changes_by_path, warnings)
        if doc['mono'] and any(e['field'] in ink.INK for e in effects):
            warnings.add('monochrome')
    touched = {k for change in changes for k in change.get('rule_ids', ())}
    lookup = {r['id']:{k:r[k] for k in ('source','clause','title','evidence')} for r in spec['rules'] if r['id'] in touched}
    return dict(ok=True, sheet=spec['sheet'], page_family=doc['page_family'], scope=scope,
                reference_index=lookup, standards_version=spec['version'], review_scope=review_scope,
                legend_effects=effects, legend_effects_complete='uncertain' not in warnings,
                applicable='unavailable' not in warnings, changes=changes,
                warnings=[_NOTES[k] for k in sorted(warnings)],
                notice='只按核对表评估本页样式参数。图例影响是否列全仅指本页，其他页需看逐页影响。联动值为画笔设置，颜色按转灰前记录。'
                       '未打开工程、渲染图纸或保存样式，结果不能作为合规结论。')


class _TooMany(Exception):
    pass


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
        result = _evaluate(doc, spec, edit, preset)
        if len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode('utf8')) > _RESULT_LIMIT:
            raise _TooMany()
        return result
    except _TooMany:
        raise ValueError(_TOO_MANY) from None
    # Font loaders can raise their own exception types with paths or lettering.
    # Keep this public boundary opaque, including errors from bundled libraries.
    except Exception:
        raise ValueError(error) from None
