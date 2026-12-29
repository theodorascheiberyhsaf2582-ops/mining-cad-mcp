"""Small local style deltas; the work area and sealed model are never edited."""
import hashlib
import json
import os
import re
import uuid

from mine_link import api, need
import sync_store as S


MAX_BYTES = 1024 * 1024
KINDS = frozenset(('mine', 'road', 'bundle', 'report', 'overlay', 'case'))
FIELDS = frozenset(('color', 'opacity', 'wire', 'hidden', 'locked', 'width'))


def text(value, limit):
    return (isinstance(value, str) and 0 < len(value) <= limit and
            value.isprintable() and bool(value.strip()) and
            value not in ('__proto__', 'constructor', 'prototype'))


def valid_styles(items):
    if type(items) is not dict or len(items) > 6000:
        return False
    for key, data in items.items():
        if (not text(key, 520) or type(data) is not dict or not data or
                not set(data).issubset(FIELDS)):
            return False
        for name, value in data.items():
            if name == 'color':
                if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
                    return False
            elif name == 'opacity':
                if type(value) is not int or not 5 <= value <= 100:
                    return False
            elif name == 'width':
                if type(value) is not int or not 1 <= value <= 6:
                    return False
            elif type(value) is not bool:
                return False
    return True


def _read(path):
    if not path.exists():
        return {'stamp': '', 'items': {}}
    codec = api()
    try:
        obj = json.loads(S.file(path, MAX_BYTES).read_bytes(),
                         object_pairs_hook=codec.unique, parse_constant=codec.invalid_constant)
    except (ValueError, RecursionError) as error:
        raise ValueError('外观设置已损坏，请检查本机设置。') from error
    need(type(obj) is dict and set(obj) == {'stamp', 'items'} and
         isinstance(obj['stamp'], str) and re.fullmatch('[0-9a-f]{32}', obj['stamp']) and
         valid_styles(obj['items']), '外观设置已损坏，请检查本机设置。')
    return obj


def _init_lock(folder):
    # The process that created an empty file may not have written byte 0
    # yet. Repair that same regular file without ever replacing a held lock.
    path = S.local(folder / 'lock.dat')
    try:
        try:
            handle = path.open('xb', buffering=0)
        except FileExistsError:
            info = S.editable(path).stat()
            if info.st_size:
                return
            handle = path.open('r+b', buffering=0)
        else:
            info = os.fstat(handle.fileno())
        with handle:
            opened = os.fstat(handle.fileno())
            need(os.path.samestat(info, opened) and opened.st_nlink == 1,
                 '外观设置锁已更换，请重试。')
            if not opened.st_size:
                handle.write(b'1')
    except PermissionError:
        # A second Windows process can fill byte 0 and acquire it while
        # the original creator is paused. Verify its file and wait below.
        S.file(path)


def appearance(engine, args):
    from desk_navigation import location, _write
    need(set(args) == {'appearance'} and type(args['appearance']) is dict, '外观请求无效。')
    spec = args['appearance']
    base = location(engine.work)
    need(spec.get('workspace_id') == base.stem, '工作区已切换，请返回原工作区处理外观草稿。')
    need(set(spec) in ({'workspace_id', 'kind', 'scope'},
                       {'workspace_id', 'kind', 'scope', 'stamp', 'items'}) and
         isinstance(spec['kind'], str) and spec['kind'] in KINDS and text(spec['scope'], 768),
         '未知模型或范围。')
    # The client cannot choose a filename or a folder.
    key = hashlib.sha256(json.dumps([base.stem, spec['kind'], spec['scope']],
                                    ensure_ascii=False).encode()).hexdigest()
    folder = S.local(base.parent / 'Appearance')
    path = S.local(folder / (key + '.json'))
    if 'stamp' not in spec:
        return _read(path)
    need(isinstance(spec['stamp'], str) and
         (not spec['stamp'] or re.fullmatch('[0-9a-f]{32}', spec['stamp'])) and
         valid_styles(spec['items']), '无效的外观设置。')
    record = {'stamp': uuid.uuid4().hex, 'items': spec['items']}
    need(len(json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode()) <= MAX_BYTES,
         '外观设置过大，请减少单独设置的对象数。')
    folder.mkdir(parents=True, exist_ok=True)
    _init_lock(folder)
    with S.locked(folder, wait=.65):
        previous = _read(path)
        need(spec['stamp'] == previous['stamp'], '另一窗口已修改外观，请重新读取后再保存。')
        if spec['items'] == previous['items']:
            return previous
        return _write(path, record, limit=MAX_BYTES)
