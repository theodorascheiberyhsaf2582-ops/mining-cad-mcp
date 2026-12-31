"""Exchange one named appearance. Neither file path nor project data comes from the UI."""
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import uuid

import cad_appearance as ink
import cad_styles_store as store
from desk_navigation import workspace_id
import sync_store as S

SCHEMA = 'mining-cad-preset/1'
NAMES = {'frame': '图框', 'layers': '图层', 'legend': '图例'}
LIMIT = 58 * 1024
FORMAT = '请选矿山工作台导出的单份样式 JSON 文件。'
TEXT_ONLY = '去除文字后没有可导出的外观。请勾选保留文字，或给样式增加颜色、线型等设置。'


def _check(ok, message=FORMAT):
    if not ok:
        raise ValueError(message)


def _pairs(pairs):
    record = dict(pairs)
    _check(len(record) == len(pairs), '文件中存在重名字段，请重新导出样式。')
    return record


def _decode(text):
    _check(type(text) is str and 0 < len(text) <= LIMIT)
    try:
        _check(len(text.encode('utf8')) <= LIMIT, '样式文件超过 58 KiB。')
        return json.loads(text.removeprefix('\ufeff'), object_pairs_hook=_pairs)
    except (json.JSONDecodeError, RecursionError, UnicodeError):
        raise ValueError(FORMAT) from None


def inspect(scope, text):
    """Check structure and lettering without opening a project or changing the library."""
    doc = _decode(text)
    _check(type(doc) is dict and set(doc) == {'schema', 'scope', 'name', 'data'} and
           doc['schema'] == SCHEMA and doc['scope'] in store.SCOPES)
    _check(doc['scope'] == scope, '这是一份' + NAMES[doc['scope']] + '样式，请切换到对应的样式库再导入。')
    name = store._name(doc['name'])
    data = store._normalize(scope, doc['data'], ink.validate)
    _check(data and store._encode(data) == store._encode(doc['data']), '样式为空或含未规范的条目，请重新导出。')
    ink.check_lettering(scope, data)
    return dict(ok=True, scope=scope, name=name, data=data)


def _geometry(scope, data):
    # Drop user-visible lettering and empty rules. Retain engineering layer IDs.
    if scope == 'layers':
        return data
    if scope == 'frame':
        return {k: v for k, v in data.items() if k not in ('banner', 'reference')}
    result = {k: v for k, v in data.items() if k not in ('heading', 'items')}
    for key, item in data.get('items', {}).items():
        rule = {k: v for k, v in item.items() if k != 'label'}
        # An explicit off releases the destination's existing pen, even on
        # its own. Never enable a destination pen omitted from this preset.
        if rule.get('sync') is True and not ink.PEN.intersection(rule):
            del rule['sync']
        if rule:
            result.setdefault('items', {})[key] = rule
    return result


def _document(args):
    _check(type(args['include_text']) is bool and type(args['name']) is str)
    live = store.service({'op': 'list'}, ink.validate)
    _check(live['revision'] == args['revision'], store.STALE)
    scope = args['scope']
    row = next((row for row in live['items'] if row['name'] == args['name'] and row['scope'] == scope), None)
    _check(row, '找不到所选样式，请先刷新样式库。')
    if args['include_text']:
        name = row['name']
        data = row['data']
    else:
        name = NAMES[scope] + '样式'
        data = _geometry(scope, row['data'])
    _check(data, TEXT_ONLY)
    raw = store._encode(dict(schema=SCHEMA, scope=scope, name=name, data=data)) + b'\n'
    _check(len(raw) <= LIMIT, '样式超过 58 KiB，请分开保存。')
    inspect(scope, raw.decode('utf8'))
    return raw


def transfer(work, args, *, desktop=False):
    _check(type(args) is dict and args.get('scope') in store.SCOPES)
    _check(args.get('workspace_id') == workspace_id(work), '工作区已切换，请重新打开样式库。')
    fields = {'op', 'scope', 'workspace_id'}
    if args.get('op') == 'file_read':
        _check(set(args) == fields | {'text'})
        return inspect(args['scope'], args['text'])
    _check(args.get('op') == 'file_save' and
           set(args) == fields | {'revision', 'name', 'include_text'})
    raw = _document(args)
    folder = S.local(Path(work) / '工作台导出')
    folder.mkdir(exist_ok=True)
    _check(S.local(folder) == folder and folder.is_dir(), '工作台导出目录无效。')
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    filename = '{}样式-{}-{}.json'.format(NAMES[args['scope']], stamp, uuid.uuid4().hex[:10])
    p = S.local(folder / filename)
    _check(p.parent == folder)
    with p.open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    _check(S.file(p, LIMIT).read_bytes() == raw, '样式文件回读不一致，请重新导出。')
    return dict(ok=True, desktop=bool(desktop), file=str(p), sha256=sha256(raw).hexdigest(),
                size=len(raw), include_text=args['include_text'])
