"""Editable sheet appearance. Style a fresh display list, never its engineering source."""
from __future__ import annotations

import json
import re
import unicodedata

import cad_keys as keys
import cad_plot as plot

need = plot.require
FAMILIES = {'OP-01', 'OP-02', 'UG-01', 'UG-02', 'UG-03', 'UG-04', 'RD-01', 'RD-02', 'RD-03',
            'PLAN', 'SECTION', 'BENCH', 'LEVEL', 'BLOCK_SECTION', 'BLOCK_PLAN', 'OTHER'}
SCOPES = ('layers', 'frame', 'legend')
FRAME = {'FRAME', 'TITLE', 'PANEL', 'PANEL_TEXT'}
LOCKED = FRAME | {'PAPER', 'LABEL_BOX', 'LEGEND', 'LEGEND_TEXT'}
DASH = {'solid': (), 'dash': (3., 1.5), 'dot': (.5, 1.2), 'axis': (6., 1.5, 1., 1.5)}
# Line weights are the standard hundredths of mm in a DXF layer or entity.
WIDTHS = (9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100, 106, 120)
WEIGHT = {'regular', 'bold'}
INK = {'color', 'fill', 'textColor', 'accent', 'panel'}
STRINGS = {'heading': 14, 'banner': 32, 'reference': 14, 'label': 32}
VALUES = {'width': WIDTHS, 'dash': DASH, 'weight': WEIGHT, 'size': (80, 85, 90, 95, 100, 105, 110),
          'point': (60, 80, 100, 120, 140, 160), 'border': ('single', 'double', 'corner'),
          'sample': ('short', 'normal', 'long'), 'symbol': ('circle', *plot.SYMBOLS)}
PEN = {'color', 'width', 'dash', 'point', 'fill', 'symbol'}
TYPE = {'textColor', 'weight', 'size'}


def _string(value, limit):
    need(type(value) is str and 0 < len(value) <= limit and value.strip() == value and
         unicodedata.normalize('NFC', value) == value and
         all(c.isprintable() and not unicodedata.category(c).startswith('C') for c in value) and
         plot.clean_text(value) == value and not re.search('[<>]', value),
         f'请使用 1 至 {limit} 个可见字符，去掉开头、结尾的空格或 CAD 控制符。')
    return value


def _fields(data, allowed):
    need(type(data) is dict and set(data) <= allowed, '样式含未支持的属性，请重新选择。')
    out = {}
    for k, v in data.items():
        if k in INK:
            need(type(v) is str and re.fullmatch(r'#[0-9a-fA-F]{6}', v), '请用六位十六进制颜色。')
            out[k] = v.lower()
        elif k in VALUES:
            choices = VALUES[k]
            need(type(v) is type(next(iter(choices))) and v in choices, '线型、字形或尺寸超出可用范围。')
            out[k] = v
        elif k == 'sync':
            need(type(v) is bool, '图例同步选项无效。')
            out[k] = v
        else:
            out[k] = _string(v, STRINGS[k])
    return out


def _rules(data, legend=False):
    need(type(data) is dict and len(data) <= (64 if legend else 192), '图例或图层条目过多。')
    result = {}
    for name, style in data.items():
        need(type(name) is str and re.fullmatch(r'[A-Z][A-Z_0-9-]{0,39}', name) and
             (legend or name not in LOCKED), '图层名称或图例标识无效。')
        rule = _fields(style, PEN | TYPE | ({'label', 'sync'} if legend else set()))
        if rule:
            result[name] = rule
    return result


def validate(scope, data):
    """Validate independent library records. Inactive entries survive a change of sheet."""
    need(type(data) is dict and scope in SCOPES, '找不到该样式类别。')
    if scope == 'layers':
        return _rules(data)
    if scope == 'frame':
        return _fields(data, TYPE | {'color', 'width', 'dash', 'border', 'panel', 'accent', 'banner', 'reference'})
    out = _fields({k: v for k, v in data.items() if k != 'items'}, TYPE | {'heading', 'sample'})
    rows = _rules(data.get('items', {}), True)
    if rows:
        out['items'] = rows
    return out


def check_lettering(scope, data):
    # Validate new lettering only. Reading or deleting a previously saved library
    # entry remains possible when this machine's font coverage differs.
    if scope == 'frame':
        for key, label in (('banner', '图签附注'), ('reference', '图签编号')):
            if key in data:
                plot.require_plot_glyphs(data[key], label)
    elif scope == 'legend':
        if 'heading' in data:
            plot.require_plot_glyphs(data['heading'], '图例标题')
        for item in data.get('items', {}).values():
            if 'label' in item:
                plot.require_plot_glyphs(item['label'], '图例条目')


def normalize(styles):
    need(type(styles) is dict and set(styles) <= FAMILIES, '图种样式与当前工作台不匹配。')
    result = {}
    for family, scopes in styles.items():
        need(type(scopes) is dict and set(scopes) <= set(SCOPES), '出图样式分组不正确。')
        cleaned = {key: validate(key, data) for key, data in scopes.items()}
        cleaned = {k: v for k, v in cleaned.items() if v}
        if cleaned:
            result[family] = cleaned
    need(len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode('utf8')) <= 56000,
         '本次样式过多，请先将各图种分开保存并分别应用。')
    for scopes in result.values():
        for scope, data in scopes.items():
            check_lettering(scope, data)
    return result


def _dash(d):
    return 'solid' if not d else 'axis' if len(d) >= 4 else 'dot' if d[0] < 1 else 'dash'


def _sample(target, op, fam, group=None):
    """Report only relevant controls. Keep a marker when the original has several styles."""
    def note(k, v):
        if group is not None:
            group.add(k)
        if k not in target:
            target[k] = v
        elif target[k] != v:
            target[k] = None
    if op['type'] == 'text':
        note('textColor', op['color'].lower())
        note('weight', 'bold' if op['bold'] else 'regular')
        note('size', 100)
        return
    if op.get('color'):
        note('color', op['color'].lower())
        note('width', min(WIDTHS, key=lambda n: abs(n - 100*op['width'])))
        if op['type'] == 'path':
            note('dash', _dash(op['dash']))
    if op.get('fill'):
        note('fill', op['fill'].lower())
    if op['type'] == 'circle':
        note('point', 100)
        if keys.symbol_allowed(fam, op['layer']):
            note('symbol', 'circle')


def _protected(entry):
    return entry['key'] == 'PROFILE_GROUND' and entry['label'] == '原地面缺测，未绘线'


def _heading(op, native):
    return (op['type'] == 'text' and op['layer'] == ('PANEL_TEXT' if native else 'LEGEND') and
            op['value'] in ('图例', '图例与读图', '图  例', '图例及说明', '设施与风向图例', '本图图例', '剖面交线'))


def _sample_line(op):
    if op['type'] != 'path' or len(op['xy']) != 2 or op.get('closed'):
        return False
    (x, y), (u, v) = op['xy']
    return x == 320 and u == 335 and y == v


def describe(sheet):
    fam = keys.family(sheet['code'])
    layers = {}
    links = keys.linked(sheet)
    bindings = {}
    for i, op in enumerate(sheet['ops']):
        k = op['layer']
        if k in LOCKED:
            continue
        if k not in layers:
            layers[k] = dict(key=k, label=keys.label(k), count=0, source={})
        row = layers[k]
        row['count'] += 1
        group = None
        if links and op['type'] != 'text':
            # Include unlinked geometry as well: a layer may contain both
            # pending and verified endpoints, or anchors for several controls.
            group = bindings.setdefault(k, {}).setdefault(links.get(i, ''), set())
        _sample(row['source'], op, fam, group)
    for key, groups in bindings.items():
        if any(groups):
            layers[key]['bindings'] = {name: sorted(fields) for name, fields in groups.items()}
    native = fam.startswith(('OP-', 'RD-', 'UG-'))
    legend = []
    sample = False
    for entry in keys.entries(sheet):
        original = {}
        for i in entry['mark'] + [entry['text']]:
            _sample(original, sheet['ops'][i], fam)
        fixed = _protected(entry)
        if native and not fixed and len(entry['mark']) == 1 and _sample_line(sheet['ops'][entry['mark'][0]]):
            sample = True
        legend.append(dict(key=entry['key'], label=entry['label'], layer=entry['layer'], source=original, fixed=fixed))
    return dict(family=fam, framed=native, layers=list(layers.values()),
                legend=legend, widths=list(WIDTHS), sample=sample,
                heading=bool(legend) and any(_heading(o, native) for o in sheet['ops']))


def _text(op, data, max_width=None, *, max_size=None):
    if 'textColor' in data:
        op['color'] = data['textColor']
    if 'weight' not in data and 'size' not in data and max_width is None:
        return
    old = op['size']
    w = plot.text_width(op['value'], old, op['bold']) if max_width is None else max_width
    if 'weight' in data:
        op['bold'] = data['weight'] == 'bold'
    # Stay within the original collision rectangle, including for wider typefaces.
    requested = old * data.get('size', 100)/100
    cap = max_size if max_size is not None else old
    advance = max(.01, plot.text_width(op['value'], old, op['bold']))
    size = min(requested, cap, old*w/advance)
    need(size >= min(1.95, old*.7), '文字在预留位置放不下，请缩短图例或图签内容。')
    op['size'] = size


def _pen(op, data, fam=None):
    if op['type'] == 'text':
        return _text(op, data)
    if op.get('color'):
        if 'color' in data:
            op['color'] = data['color']
        if 'width' in data:
            op['width'] = data['width']/100.
        if 'dash' in data and op['type'] == 'path':
            op['dash'] = list(DASH[data['dash']])
    if op.get('fill') and 'fill' in data:
        op['fill'] = data['fill']
    if op['type'] == 'circle' and 'point' in data:
        op['radius'] = min(160., op['radius']*data['point']/100.)
    if op['type'] == 'circle' and 'symbol' in data and keys.symbol_allowed(fam, op['layer']):
        op['symbol'] = data['symbol']


def _caption(op, value, width, data, extra=1.):
    item = dict(op, value=value)
    _text(item, data, width, max_size=op['size']*extra)
    return item


def _title_field(op, native):
    if native:
        if op['y'] > 280 or op['value'] in ('教学复核', '设计复核'):
            return None
        if op['value'] == '420 x 297 mm' and op['x'] == 365 and op['y'] == 271.7:
            return 'reference'
        if op['color'].lower() == '#006f69':
            return 'accent'
    return 'textColor'


def _frame(ops, data, native, *, road=False):
    extra = []
    for i, op in enumerate(ops):
        layer = op['layer']
        if layer == 'FRAME':
            if native and i == 0:
                # Road pages start with the binding frame itself. Only append
                # optional decorations so model and legend picks stay indexed.
                border = data.get('border')
                left = 28 if road else 8
                if road and border == 'double':
                    extra.append(dict(op, xy=[(left, 8), (412, 8), (412, 289), (left, 289)], width=.35))
                if border == 'corner':
                    for x, y, dx, dy in ((left, 8, 1, 1), (412, 8, -1, 1), (left, 289, 1, -1), (412, 289, -1, -1)):
                        extra.append(dict(op, xy=[(x+13*dx, y), (x, y), (x, y+13*dy)], closed=False, width=.35))
                if not road and border in ('single', 'corner'):
                    op.update(color=None, fill=None)
            _pen(op, data)
        elif layer == 'TITLE':
            if op['type'] == 'text':
                # Keep safety and teaching notes distinct from ordinary title lettering.
                field = _title_field(op, native)
                if not field:
                    continue
                if field == 'reference' and 'reference' in data:
                    op.update(_caption(op, data['reference'], 40., data))
                elif field == 'accent' and 'accent' in data:
                    _text(op, data | {'textColor': data['accent']})
                else:
                    _text(op, data)
            elif op.get('fill') and 'accent' in data:
                op['fill'] = data['accent']
        elif layer == 'PANEL' and 'panel' in data and op.get('fill'):
            op['fill'] = data['panel']
        elif layer == 'PANEL_TEXT' and 'accent' in data and op['color'].lower() == '#006f69':
            op['color'] = data['accent']
    for item in extra:
        _pen(item, data)
    if native and 'banner' in data:
        line = [o for o in ops if o['layer'] == 'TITLE' and o['type'] == 'text' and o['y'] == 18.3]
        if line:
            sample = line[0]
            start = sample['x'] + plot.text_width(sample['value'], sample['size'], sample['bold']) + 6
            item = dict(sample, size=3.35, x=196., align='end', bold=False,
                        color=data.get('textColor', '#172f40'))
            extra.append(_caption(item, data['banner'], min(102., 196. - start), data))
    return extra


def _frame_field(op, native, outer):
    layer = op['layer']
    if layer == 'FRAME' and op.get('color'):
        return 'border' if native and outer else 'color'
    if layer == 'TITLE' and op['type'] == 'text':
        return _title_field(op, native)
    if native:
        if layer == 'PANEL' and op.get('fill'):
            return 'panel'
        if layer == 'TITLE' and op.get('fill'):
            return 'accent'
        if layer == 'PANEL_TEXT' and op['color'].lower() == '#006f69':
            return 'accent'
    return None


def _pick_fields(op, fam):
    # A split fill has no stroke. A logical circle may render as a closed
    # path but must still lead to the point controls, never the dash field.
    if op['type'] == 'text':
        return ['textColor']
    fields = []
    if op['type'] == 'circle' and keys.symbol_allowed(fam, op['layer']):
        fields.append('symbol')
    if op.get('color'):
        fields.extend(('color', 'width'))
        if op['type'] == 'path':
            fields.append('dash')
    if op.get('fill'):
        fields.append('fill')
    if op['type'] == 'circle':
        fields.append('point')
    return fields


def pick_resolver(sheet, config, catalog):
    """Bind the original identities to painted primitives of this preview only."""
    ops = sheet['ops']
    fam, native = catalog['family'], catalog['framed']
    layers = {r['key'] for r in catalog['layers']}
    legend = {r['key']: r for r in catalog['legend'] if not r['fixed']}
    rules = config.get('legend', {}).get('items', {})
    links = keys.linked(sheet) if rules else {}
    marks = {}
    for entry in keys.entries(sheet):
        key = entry['key']
        if key in legend:
            marks[entry['text']] = key
            for i in entry['mark']:
                marks[i] = key

    def resolve(i, painted):
        # apply() preserves every original position and appends only the
        # optional outer corners and banner. Suppressed strokes never get here.
        if i >= len(ops):
            if native and painted['layer'] == 'FRAME':
                return 'frame', '', 'border'
            if native and painted['layer'] == 'TITLE' and painted['type'] == 'text':
                return 'frame', '', 'banner'
            return None
        op = ops[i]
        layer = op['layer']
        if i in marks:
            key = marks[i]
            if op['type'] == 'text':
                return 'legend', key, 'label'
            return 'legend', key, _pick_fields(painted, fam)[0]
        if catalog['heading'] and _heading(op, native):
            return 'legend', '', 'heading'
        if layer in FRAME:
            field = _frame_field(op, native, i == 0)
            return ('frame', '', field) if field else None
        if layer not in layers:
            return None
        fields = _pick_fields(painted, fam)
        key = links.get(i)
        rule = rules.get(key, {})
        if key in legend and rule.get('sync'):
            # Check this particular symbol, not the union of a layer's pens.
            # An alias can inherit a property absent from the swatch itself.
            covered = [k for k in fields if k in PEN and k in rule]
            if covered:
                field = next((k for k in covered if k in legend[key]['source']), '')
                return 'legend', key, field
        return 'layers', layer, fields[0]

    return resolve


def _legend(ops, entries, layers, data, native, fam):
    for e in entries:
        # A missing survey is a fact, never a renameable line sample.
        if _protected(e):
            continue
        rule = data.get('items', {}).get(e['key'], {})
        key = e['layer']
        # An undecorated swatch follows the main layer, never a coincidental equal RGB.
        pen = {k: v for k, v in layers.get(key, {}).items() if k in PEN}
        style = pen | rule
        for i in e['mark']:
            o = ops[i]
            _pen(o, style, fam)
            # Change the sample length only for horizontal, two-point strokes.
            if native and 'sample' in data and len(e['mark']) == 1 and _sample_line(o):
                a, y = o['xy'][0]
                end = {'short': 330., 'normal': 335., 'long': 337.}[data['sample']]
                o['xy'] = [(a, y), (end, y)]
        row = ops[e['text']]
        label = rule.get('label', row['value'])
        if label != row['value'] or TYPE.intersection(data) or TYPE.intersection(rule):
            width = max(1., min(405. - row['x'], 65.)) if native and row['align'] == 'start' else (
                max(1., min(407. - row['x'], 61.)) if row['align'] == 'start' else
                plot.text_width(row['value'], row['size'], row['bold']))
            row.update(_caption(row, label, width, data | rule, extra=1.1 if native else 1.))
    if not data:
        return
    labels = {e['text'] for e in entries}
    for i, op in enumerate(ops):
        if i in labels or op['type'] != 'text':
            continue
        if _heading(op, native):
            if 'heading' in data:
                op.update(_caption(op, data['heading'], 72. if native else 58., data))
                # PANEL_TEXT also carries the selected airway identity. A
                # user caption like "V999 说明" must not become an airway ID.
                if fam in ('UG-01', 'UG-02'):
                    op['layer'] = 'LEGEND_TEXT'
            elif TYPE.intersection(data):
                _text(op, data)


def apply(sheet, config):
    """Return decorated operations and keep all model-space data and original page order."""
    if not config:
        return sheet
    layers = config.get('layers', {})
    legend = config.get('legend', {})
    frame = config.get('frame', {})
    fam = keys.family(sheet['code'])
    native = fam.startswith(('UG-', 'OP-', 'RD-'))
    entries = keys.entries(sheet)
    links = keys.linked(sheet) if legend.get('items') else {}
    # Copy only the style dictionaries. Any changed point sequence gets a fresh list.
    ops = [dict(o) for o in sheet['ops']]
    for i, op in enumerate(ops):
        style = layers.get(op['layer'], {})
        if i in links:
            rule = legend.get('items', {}).get(links[i], {})
            if rule.get('sync', False):
                style = style | {k: v for k, v in rule.items() if k in PEN}
        if style:
            _pen(op, style, fam)
    if frame:
        ops.extend(_frame(ops, frame, native, road=fam.startswith('RD-')))
    if entries and (layers or legend):
        _legend(ops, entries, layers, legend, native, fam)
    return dict(sheet, ops=ops)
