"""Local CAD reference and preset tools. CLI accepts one read-only UTF-8 JSON request on stdin.

Run python -I -B -X utf8 skills/mining-cad/scripts/cad_ai.py with one of:
{"tool":"cad_standards","arguments":{"sheet":"RD-02"}}
{"tool":"cad_style_preview","arguments":{"sheet":"RD-02","scope":"layers","name":"样例","use_reference":true,"data_json":"{}"}}
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here), str(here.parents[1] / '3dmine-control/scripts')]

REQUIRED = ('sheet', 'scope', 'name', 'data_json')
OPTIONS = {'base_name', 'use_reference'}
TICKET = {'revision', 'preview_sha256', 'confirm'}
LIMIT = 56 * 1024
INVALID = '请按工具说明提供图种、样式分组和单组 JSON 数据，不接受路径或其他参数。'
STALE = '样式库、制图参考或预览参数已改变，请重新预览并确认。'
NOTICE = ('只核对样式参数，未渲染，不修改工程或工作台默认图层。'
          '偏差为空也不能据此认定合规。请复核最终图面并由专业人员审核签字。')


class RequestError(ValueError):
    """Only fixed messages are returned outside this module."""


def _need(ok, message=INVALID):
    if not ok:
        raise RequestError(message)


def schemas(a):
    from cad_standards import FAMILIES
    sheet = a.string('图种代码。省略仅适用于查询目录。', 6, enum=list(FAMILIES))
    preview = dict(sheet=sheet,
                   scope=a.string('图框 frame、图层 layers 或图例 legend。', 6, enum=['frame', 'layers', 'legend']),
                   name=a.string('拟另存的样式名。每组内不可重名。', 40),
                   base_name=a.string('可选，仅以明确点名的本机同组样式为基础。', 40),
                   use_reference=a.flag('仅 layers 可开启。推荐值只补缺项，优先使用 data_json，其次是 base_name。'
                                        '如需完整推荐组，请省略 base_name 并传 data_json="{}"。'),
                   data_json=a.string('单行 JSON，仅传该组字段。例如 RD-02 的 layers 可传 '
                                      '{"DESIGN_LINE":{"width":70,"dash":"solid"}}。线宽单位 0.01 mm。'
                                      '有基础或推荐值时可传 {}。', LIMIT))
    save = dict(preview,
                revision=a.string('本次预览返回的样式库版本。', 64, pattern='^[a-f0-9]{64}$'),
                preview_sha256=a.string('同一组参数的预览摘要。', 64, pattern='^[a-f0-9]{64}$'),
                confirm=dict(type='boolean', enum=[True], description='用户确认另存本次预览后才可传 true。'))
    return {
        'cad_standards': a.tool('查制图参考', '只读内置目录。指定图种返回规则、来源、图层、图例和可调字段。'
                                '可按标准号、关键词或条款检索。无需工程或个人样式库。',
                                dict(sheet=sheet,
                                     query=a.string('可选，最多八个词，用空格隔开。例如 风门 或 GB 50162-92 2.4.1。',64),
                                     schema_scope=a.string('指定 sheet 后可查单组样式的 JSON Schema。不可同时传 query。',
                                                           6, enum=['frame','layers','legend']),
                                     object_key=a.string('仅查一个图层或图例键，须提供 schema_scope。',40,
                                                         pattern='^[A-Z][A-Z0-9_-]{0,39}$'),
                                     check_json=a.string('查样式结构时可附本页单行核对 JSON，按本页可调字段收窄。',128*1024))),
        'cad_style_assess': a.tool('核对本图拟改样式', '读取工作台复制的本页参数，检查单组样式是否适用。'
                                   '不读样式库或项目。先看 applicable 和 review_scope。只评估本页，同组其他页影响要在工作台试用中复核。'
                                   '传入单行 JSON 字符串，不要附图纸、路径或多余文字。',
                                   dict(check_json=a.string('本页核对 JSON，mining-cad-check/1，最多 128 KiB。', 128*1024),
                                        preset_json=a.string('单份样式 JSON，mining-cad-preset/1，最多 58 KiB。', 58*1024)),
                                   ('check_json','preset_json')),
        'cad_style_preview': a.tool('预览制图样式参数', '先查 cad_standards。返回规范化数据、字段差异、名称冲突、'
                                    '单条导入 JSON 和预览摘要。先看 comparison 的比对范围和补项，再看 deviations。'
                                    '未渲染，不能据此认定合规。',
                                    preview, REQUIRED),
        'cad_style_save_as': a.tool('另存本机制图样式', '先向用户展示预览和偏差。仅在用户明确同意后原样重传全部预览参数、'
                                    '版本和摘要，confirm=true。只新增，不覆盖，不应用到工程。',
                                    save, (*REQUIRED, 'revision', 'preview_sha256', 'confirm'), writes=True)
    }


def _catalog(sheet):
    import cad_standards
    _need(sheet is None or sheet in cad_standards.FAMILIES, '请先查制图参考目录，选择受支持的图种。')
    result = cad_standards.catalog(sheet)
    _need(isinstance(result, dict) and (result.get('sheet') == sheet if sheet else 'sheets' in result),
          '制图目录与图种不匹配。')
    return result


def _preset_schema(params):
    """Build a standalone schema. Every key, label and constraint comes from the local catalog."""
    import cad_appearance as ink
    import cad_style_transfer as transfer
    import cad_styles_store as store

    _need({'sheet', 'schema_scope'} <= params.keys() <=
          {'sheet', 'schema_scope', 'object_key', 'check_json'},
          '查询样式结构须指定图种和分组，不能同时检索条款。')
    sheet, scope = params['sheet'], params['schema_scope']
    _need(type(sheet) is str and type(scope) is str and scope in ink.SCOPES)
    focus = params.get('object_key', '')
    if 'object_key' in params:
        _need(type(focus) is str and focus and scope != 'frame',
              '单项查询只适用于图层或图例，请指定本图种的对象键。')
    spec = _catalog(sheet)
    edit = None
    if 'check_json' in params:
        import cad_assess as assess
        try:
            doc = assess._decode(params['check_json'], assess.CHECK_LIMIT)
            _, edit = assess._check(doc)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError, RecursionError, IndexError):
            raise RequestError(assess._CHECK) from None
        _need(doc['sheet'] == sheet, '核对表与查询的图种不一致，请按本页图号查询。')
    fields = spec['style_fields']
    defs = {}

    def prop(key, item=False):
        enlarged = key == 'size' and item and sheet != 'REPORT'
        ref = 'legend_size' if enlarged else key
        if ref not in defs:
            if key in ink.INK:
                rule = dict(type='string', minLength=7, maxLength=7, pattern='^#[0-9a-f]{6}$',
                            description='小写 #rrggbb')
            elif key == 'sync':
                rule = dict(type='boolean', description='同步时，显式指定的图例画笔优先于关联的主图画笔。')
            elif key in fields['text_limits']:
                rule = dict(type='string', minLength=1, maxLength=fields['text_limits'][key],
                            pattern=r'^[^<>\s\x00-\x1f\x7f](?:[^<>\x00-\x1f\x7f]*[^<>\s\x00-\x1f\x7f])?$')
            else:
                choices = fields['values'][key]
                if key == 'size':
                    limit = fields['size_max']['native_legend_item' if enlarged else 'default']
                    choices = [x for x in choices if x <= limit]
                rule = dict(type='integer' if type(choices[0]) is int else 'string', enum=choices)
                if key in ('point', 'size', 'width'):
                    rule['description'] = fields['width_unit'] if key == 'width' else fields['point_and_size_unit']
            defs[ref] = rule
        return {'$ref': '#/$defs/' + ref}

    def group(props, **extra):
        _need(props, '本页缺少此组可调字段。')
        return dict(type='object', minProperties=1, properties=props, additionalProperties=False, **extra)

    def entries(legend):
        names = spec['legend_keys' if legend else 'layer_keys']
        symbols = spec['symbol_legends' if legend else 'symbol_layers']
        default = set(fields['legend_item'] if legend else fields['pen'] + fields['typography'])
        table = (edit['legend']['items'] if legend else edit['layers']) if edit else None
        choices = {}
        for key in names:
            if (focus and key != focus) or (table is not None and key not in table):
                continue
            enabled = default if table is None else set(table[key]['fields' if legend else 'base'])
            props = {k: prop(k, legend) for k in sorted(enabled) if k != 'symbol' or key in symbols}
            choices[key] = group(props, title=spec['labels'][key])
        _need(choices, '当前图种或核对表缺少这一项，请核对对象键或选择其他分组。')
        return group(choices, maxProperties=64 if legend else 192)

    if scope == 'layers':
        data = entries(False)
    else:
        allowed = edit[scope]['fields'] if edit else fields[scope]
        if focus:
            allowed = ['items']
        data = group({k: entries(True) if k == 'items' else prop(k) for k in sorted(allowed)})
    label = {'frame': '图框', 'legend': '图例', 'layers': '图层'}[scope]
    name = dict(type='string', minLength=1, maxLength=40,
                pattern=r'^[^.\s<>:"/\\|?*\x00-\x1f\x7f](?:[^<>:"/\\|?*\x00-\x1f\x7f]*[^.\s<>:"/\\|?*\x00-\x1f\x7f])?$',
                **{'not': {'enum': list(store.RESERVED)}})
    props = {'schema': {'const': transfer.SCHEMA}, 'scope': {'const': scope}, 'name': name, 'data': data}
    note = ('已按核对表可调字段收窄。' if edit else '仅限定图种，实际图页可能缺少部分对象或字段。')
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema',
            'title': ' '.join(x for x in (sheet, spec['label'], label, focus) if x),
            'description': '参考索引 ' + spec['version'] + '。' + note +
                           '只传要修改的字段。单组单行 JSON，整数不用小数点。'
                           '实际字形、字符、字节数、图例接管和本页适用性须经 cad_style_assess 和图面复核。',
            '$defs': defs, **group(props, required=list(props))}


def _merge(base, patch):
    result = dict(base)
    for key, value in patch.items():
        result[key] = _merge(base.get(key, {}), value) if isinstance(value, dict) else value
    return result


def _changes(before, after, prefix=''):
    for key in sorted(after):
        value, old = after[key], before.get(key)
        path = prefix + key
        if isinstance(value, dict):
            yield from _changes(old or {}, value, path + '.')
        elif old != value:
            yield dict(path=path, before=old, after=value)


def _pen_values(rows):
    return {key + '.' + field: rule[field] for key, rule in rows.items()
            for field in ('width', 'dash') if field in rule}


def _compare(scope, data, recommended, base, patch, unit):
    # Compare preset fields only. Neither rendered geometry nor a project's defaults are read.
    actual = _pen_values(data) if scope == 'layers' else {}
    expected = _pen_values(recommended)
    shared = sorted(expected.keys() & actual.keys())
    missing = sorted(expected.keys() - actual.keys())
    extra = sorted(actual.keys() - expected.keys())
    deviations = [dict(path=p, reference=expected[p], actual=actual[p])
                  for p in shared if expected[p] != actual[p]]
    supplied = _pen_values(patch) if scope == 'layers' else {}
    inherited = _pen_values(base) if scope == 'layers' else {}
    reason = None
    if scope != 'layers':
        reason = 'not_layers'
    elif not expected:
        reason = 'no_reference'
    elif not shared:
        reason = 'no_shared_fields'
    status = 'not_compared' if reason else 'partial' if missing or extra else 'complete'
    return dict(status=status, reason=reason, compared_count=len(shared), compared_paths=shared,
                reference_count=len(expected), style_count=len(actual), deviation_count=len(deviations),
                missing_in_style=missing, missing_in_reference=extra,
                filled_from_reference=[p for p in shared if p not in supplied and p not in inherited],
                retained_base_deviations=[d['path'] for d in deviations
                                          if d['path'] in inherited and d['path'] not in supplied],
                fields=['width', 'dash'], width_unit=unit,
                basis='只比对合并后图层样式与推荐组均明确给出的同名线宽和线型。'
                      '未给出的字段不按工作台默认值推算。changes 相对指定基础样式，无基础时相对空样式。'), deviations


def _targets(scope, data, rules):
    def check_size(rule, maximum):
        _need('size' not in rule or type(rule['size']) is int and rule['size'] <= maximum,
              '字号超过本组可选范围。仅原生图例的单个条目支持大于 100% 的字号。')
    if scope != 'layers':
        check_size(data, 100)
    if scope == 'legend':
        _need(rules['legend_keys'], '该图种没有独立图例。请按本页可调字段选择分组。')
    if scope in ('frame','legend'):
        allowed = rules.get('style_fields',{}).get(scope)
        _need(allowed is None or data.keys() <= set(allowed),
              '该图种不支持这些图框或图例字段。请先查 cad_standards 的 style_fields。')
    if scope == 'frame':
        return
    rows = data if scope == 'layers' else data.get('items', {})
    valid = rules['layer_keys' if scope == 'layers' else 'legend_keys']
    symbols = rules.get('symbol_layers' if scope == 'layers' else 'symbol_legends', ())
    _need(type(rows) is dict and rows.keys() <= set(valid), '图层或图例不属于所选图种，请先查 cad_standards。')
    for key, rule in rows.items():
        _need(type(rule) is dict)
        check_size(rule, 110 if scope == 'legend' and rules['sheet'] != 'REPORT' else 100)
        _need('symbol' not in rule or key in symbols, '该图种未允许修改此点形，请保留原符号。')


def _pairs(pairs):
    obj = dict(pairs)
    _need(len(obj) == len(pairs), 'JSON 中有重复字段。')
    return obj


def _decode(text):
    try:
        return json.loads(text, object_pairs_hook=_pairs)
    except (ValueError, RecursionError):
        raise RequestError('请提供有效 JSON，不能包含重名字段。') from None


def _library(request):
    import cad_styles_store as store
    import cad_appearance as ink
    try:
        return store.service(request, ink.validate, check_lettering=ink.check_lettering)
    except ValueError as exc:
        if str(exc) in (store.STALE, store.DAMAGED, store.UNSAFE, store.TOO_BIG):
            raise RequestError(str(exc)) from None
        raise RequestError('无法访问样式库，请检查名称、库容量和写入权限后重新预览。') from None


def _preview(params):
    import cad_appearance as ink
    import cad_styles_store as store
    import cad_style_transfer as transfer

    _need(set(REQUIRED) <= params.keys() <= set(REQUIRED) | OPTIONS)
    _need(type(params['sheet']) is str)
    scope, text = params['scope'], params['data_json']
    reference = params.get('use_reference', False)
    _need(scope in store.SCOPES and type(reference) is bool)
    _need(not reference or scope == 'layers', '只有图层样式可用推荐值补缺。')
    _need(type(text) is str and 0 < len(text) <= LIMIT and len(text.encode('utf8')) <= LIMIT and
          not re.search(r'[\x00-\x1f]', text), '请传入不超过 56 KiB 的单行样式 JSON。')
    try:
        name = store._name(params['name'])
        selected = store._name(params['base_name']) if 'base_name' in params else None
    except ValueError:
        raise RequestError('名称请用 1 至 40 个可见字符，不含路径、首尾句点或首尾空格。') from None
    rules = _catalog(params['sheet'])
    raw = _decode(text)
    _need(type(raw) is dict)
    _targets(scope, raw, rules)
    try:
        patch = store._normalize(scope, raw, ink.validate)
    except ValueError:
        raise RequestError('样式字段或取值无效，请按 cad_standards 的可调字段核对。') from None

    library = _library({'op': 'list'})
    rows = [row for row in library['items'] if row['scope'] == scope]
    conflict = any(row['name'].casefold() == name.casefold() for row in rows)
    base = {}
    if selected is not None:
        base = next((row['data'] for row in rows if row['name'] == selected), None)
        _need(base is not None, '未找到明确指定的同组基础样式，请核对名称。')
    recommended = rules['recommended_layers'] if scope == 'layers' else {}
    merged = _merge(_merge(recommended, base) if reference else base, patch)
    _targets(scope, merged, rules)
    _need(merged, '样式为空，请指定基础样式、使用有推荐值的图种或填写样式字段。')
    try:
        data = store._normalize(scope, merged, ink.validate)
        document = store._encode(dict(schema=transfer.SCHEMA, scope=scope, name=name, data=data)).decode('utf8')
        transfer.inspect(scope, document)
    except ValueError:
        raise RequestError('合并后的样式无法导入，请核对字段、字体和样式大小。') from None
    revision = library['revision']
    comparison, deviations = _compare(scope, data, recommended, base, patch, rules['width_unit'])
    # The selectable DXF pen, the drafting series and the house reference are distinct.
    series = rules.get('output_pens',{}).get('road_series', ())
    if series:
        rows = data if scope == 'layers' else data.get('items', {}) if scope == 'legend' else {'':data}
        prefix = 'items.' if scope == 'legend' else ''
        comparison['width_check'] = dict(unit='0.01 mm', source='GB 50162-92', clause='2.4.1',
            series=series, fields=[dict(path=prefix+(key+'.' if key else '')+'width',
                                      value=rule['width'], listed=rule['width'] in series)
                                   for key, rule in sorted(rows.items()) if 'width' in rule],
            note='只筛查已指定的线宽档位。图面角色、样式联动和本页档数另核。')
    # Bind the reference used for comparison, independently of presentation order in field menus.
    basis = {k: rules[k] for k in ('schema', 'version', 'sheet', 'rules', 'recommended_layers')}
    digest = hashlib.sha256(store._encode(dict(params=params, basis=basis, document=document,
                                               comparison=comparison, revision=revision))).hexdigest()
    return dict(ok=True, sheet=params['sheet'], standards_version=rules['version'],
                scope=scope, name=name, base_name=selected,
                use_reference=reference, data=data, changes=list(_changes(base, data)),
                deviations=deviations, comparison=comparison,
                name_conflict=conflict, revision=revision, preview_sha256=digest,
                import_json=document, notice=NOTICE)


def process(tool, arguments, *, allow_save=False):
    """The CLI never opts into the independent, create-only MCP write operation."""
    try:
        _need(type(arguments) is dict)
        if tool == 'cad_standards':
            if 'schema_scope' in arguments:
                return _preset_schema(arguments)
            _need(arguments.keys() <= {'sheet','query'})
            if 'sheet' in arguments:
                _need(type(arguments['sheet']) is str)
            if 'query' in arguments:
                import cad_standards
                try:
                    return cad_standards.search(arguments['query'], arguments.get('sheet'))
                except ValueError:
                    raise RequestError('请用不超过 64 字的标准号或关键词，可指定受支持的图种。') from None
            return _catalog(arguments.get('sheet'))
        if tool == 'cad_style_assess':
            _need(set(arguments) == {'check_json', 'preset_json'} and
                  all(type(value) is str for value in arguments.values()),
                  '请只提供本页核对 JSON 和一份样式 JSON。')
            import cad_assess
            try:
                return cad_assess.assess(arguments['check_json'], arguments['preset_json'])
            except ValueError as exc:
                raise RequestError(str(exc)) from None
        if tool == 'cad_style_preview':
            return _preview(arguments)
        _need(tool == 'cad_style_save_as' and allow_save is True, '仅可查询制图参考、核对本图和预览样式。')
        _need(TICKET <= arguments.keys() and arguments['confirm'] is True,
              '请先展示本次预览，取得明确同意后再确认另存。')
        row = _preview({k: v for k, v in arguments.items() if k not in TICKET})
        _need(all(arguments[k] == row[k] for k in ('revision', 'preview_sha256')), STALE)
        _need(not row['name_conflict'], '本机已有同名样式。请改名后重新预览。')
        saved = _library(dict(op='save', scope=row['scope'], name=row['name'], data=row['data'],
                              revision=row['revision'], replace=False))
        return dict(ok=True, saved=True, sheet=row['sheet'], scope=row['scope'], name=row['name'],
                    revision=saved['revision'], preview_sha256=row['preview_sha256'], notice=NOTICE)
    except RequestError:
        raise
    except Exception:
        # Never propagate local paths, library records or parser details to the caller.
        raise RequestError('无法处理制图请求，请检查制图目录和本机样式库。') from None


def main():
    try:
        _need(len(sys.argv) == 1, '仅支持从标准输入接收 JSON。')
        raw = sys.stdin.buffer.read(1024 * 1024 + 1)
        _need(len(raw) <= 1024 * 1024)
        request = _decode(raw.decode('utf8'))
        _need(type(request) is dict and {'tool'} <= request.keys() <= {'tool', 'arguments'})
        reply = process(request['tool'], request.get('arguments', {}))
        status = 0
    except RequestError as exc:
        reply, status = dict(ok=False, error=str(exc)), 1
    except UnicodeError:
        reply, status = dict(ok=False, error='请使用 UTF-8 JSON。'), 1
    sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=False, allow_nan=False).encode('utf8') + b'\n')
    return status


if __name__ == '__main__':
    sys.exit(main())
