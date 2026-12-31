"""Per-user CAD presets shared by the desktop and sidebar. No workspace or active selection."""
from contextlib import contextmanager
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
import unicodedata
import uuid


SCOPES = ('frame', 'legend', 'layers')
SCHEMA = 'mining-cad-styles/1'
PER_SCOPE = 24
MAX_REQUEST = 60 * 1024
MAX_DATA = 56 * 1024
MAX_BYTES = 106 * 1024
WAIT = 1.0
STALE = '另一窗口已修改样式库，请刷新后再操作。'
INVALID = '样式库请求无效，请核对类别、名称和版本。'
DAMAGED = '本机样式库损坏或格式不兼容，已保留原文件。'
UNSAFE = '样式库需要本机普通目录和独立文件，不能使用链接或重定向。'
TOO_BIG = '样式库总大小超过 106 KiB，请减少样式内容或删除不再需要的样式。'
RESERVED = ('__proto__', 'constructor', 'prototype')


def _need(condition, message=INVALID):
    if not condition:
        raise ValueError(message)


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(',', ':')).encode('utf8')


def _bounded(value, limit, message):
    # Reject non-JSON Python objects and bound traversal even for cyclic or shared input.
    remaining = limit
    def walk(obj, level):
        nonlocal remaining
        remaining -= 1
        _need(level <= 16 and remaining >= 0, message)
        if type(obj) is dict:
            for key, child in obj.items():
                _need(type(key) is str and key not in RESERVED, message)
                remaining -= len(key)
                walk(child, level+1)
        elif type(obj) is list:
            for child in obj:
                walk(child, level+1)
        elif type(obj) is str:
            remaining -= len(obj)
            _need(remaining >= 0, message)
        elif type(obj) is int:
            _need(abs(obj) < 2**53, message)
        else:
            _need(obj is None or type(obj) in (bool, float), message)
    walk(value, 0)
    try:
        raw = _encode(value)
    except (ValueError, OverflowError, RecursionError):
        raise ValueError(message) from None
    _need(len(raw) <= limit, message)
    return raw


def _unique(pairs):
    result = dict(pairs)
    _need(len(result) == len(pairs), DAMAGED)
    return result


def _name(value):
    message = '样式名称请用 1 至 40 个可见字符，不能含路径符号、首尾空格或首尾句点。'
    _need(type(value) is str, message)
    name = unicodedata.normalize('NFC', value)
    _need(1 <= len(name) <= 40 and name == name.strip() and name.isprintable()
          and not name.startswith('.') and not name.endswith('.')
          and not re.search(r'[<>:"/\\|?*]', name) and name.casefold() not in RESERVED, message)
    return name


def _normalize(scope, data, validate):
    message = '样式数据无效或超过 56 KiB，请检查样式内容。'
    _need(type(data) is dict, message)
    # Detach both sides of the callback. Neither caller nor validator owns the stored value.
    result = validate(scope, json.loads(_bounded(data, MAX_DATA, message)))
    _need(type(result) is dict, message)
    return json.loads(_bounded(result, MAX_DATA, message))


def _folder(create=False):
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local/share')
    _need(base.is_absolute() and base.parent != base and '..' not in base.parts and
          not str(base).startswith(('\\\\','//')), UNSAFE)
    if os.name == 'nt':
        import ctypes
        _need(re.fullmatch('[a-zA-Z]:', base.drive) and
              all(not part.endswith((' ','.')) and ':' not in part for part in base.parts[1:]) and
              ctypes.windll.kernel32.GetDriveTypeW(base.anchor) in (2, 3, 6), UNSAFE)
    folder = base/'MiningCAD'/'CadStyles'
    for path in (*reversed(folder.parents), folder):
        try:
            info = path.lstat()
        except FileNotFoundError:
            if not create:
                break
            path.mkdir(mode=0o700, exist_ok=True)
            info = path.lstat()
        _need(stat.S_ISDIR(info.st_mode) and
              not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, UNSAFE)
    return folder


def _regular(path, limit, writable=False):
    info = path.lstat()
    _need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
          not getattr(info, 'st_file_attributes', 0) & 0x406, UNSAFE)
    _need(info.st_size <= limit, DAMAGED)
    if writable:
        _need(info.st_mode & 0o222 and not getattr(info, 'st_file_attributes', 0) & 1,
              '样式库文件为只读，已保留原内容。')
    return info


def _same(info, handle):
    opened = os.fstat(handle.fileno())
    return os.path.samestat(info, opened) and opened.st_nlink == 1


@contextmanager
def _locked(folder):
    # This file is never replaced. A byte-range lock survives replacement of the JSON
    # and is released by the OS even if one host exits in the middle of a request.
    path = folder/'lock.dat'
    try:
        handle = path.open('x+b')
    except FileExistsError:
        _regular(path, 1, True)
        handle = path.open('r+b')
    with handle:
        _need(_same(_regular(path, 1, True), handle), UNSAFE)
        until = time.monotonic() + WAIT
        while True:
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= until:
                    raise ValueError('其他窗口正在保存样式，请稍后刷新。') from None
                time.sleep(.018)
        _need(_same(_regular(path, 1, True), handle), UNSAFE)
        yield


def _raw(path, writable=False):
    # Readers need no lock or write access. A concurrent replace can change the inode
    # between lstat and open. Reopen that snapshot instead of reading the wrong file.
    for _ in range(4):
        try:
            info = _regular(path, MAX_BYTES, writable)
        except FileNotFoundError:
            return None
        with path.open('rb') as handle:
            if _same(info, handle):
                raw = handle.read(MAX_BYTES+1)
                _need(0 < len(raw) <= MAX_BYTES, DAMAGED)
                return raw
    raise ValueError(STALE)


def _items(raw, validate):
    if raw is None:
        return []
    try:
        doc = json.loads(raw.decode('utf8'), object_pairs_hook=_unique)
        _need(type(doc) is dict and set(doc) == {'schema','stamp','items'} and
              doc['schema'] == SCHEMA and re.fullmatch('[0-9a-f]{32}', doc['stamp']) and
              type(doc['items']) is list and len(doc['items']) <= PER_SCOPE*len(SCOPES))
        seen = {scope:set() for scope in SCOPES}
        for row in doc['items']:
            _need(type(row) is dict and set(row) == {'scope','name','data'})
            scope, name, data = row['scope'], row['name'], row['data']
            _need(scope in SCOPES and name == _name(name))
            names = seen[scope]
            _need(name.casefold() not in names and len(names) < PER_SCOPE)
            names.add(name.casefold())
            _need(_encode(_normalize(scope, data, validate)) == _encode(data))
        return doc['items']
    except Exception:
        # Neither an invalid file nor an older schema may be silently reset.
        raise ValueError(DAMAGED) from None


def _result(raw, items):
    reply = dict(ok=True, revision=hashlib.sha256(raw or b'').hexdigest(), items=items)
    _need(len(_encode(reply)) <= MAX_BYTES, TOO_BIG)
    return reply


def _commit(path, before, raw):
    temp = path.with_name('style-'+uuid.uuid4().hex+'.tmp')
    created = False
    try:
        with open(temp, 'xb', opener=lambda name, flags: os.open(name, flags, 0o600)) as handle:
            created = True
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        for retry in range(5):
            _need(_folder() == path.parent, UNSAFE)
            _need(_raw(path, writable=True) == before, STALE)
            _need(_raw(temp) == raw, UNSAFE)
            try:
                if os.name == 'nt' and before is None:
                    # A non-cooperating program may have claimed this empty name.
                    os.rename(temp, path)
                else:
                    os.replace(temp, path)
                created = False
                return
            except FileExistsError:
                raise ValueError(STALE) from None
            except PermissionError:
                if retry == 4:
                    raise
                time.sleep(.015)
    finally:
        if created:
            temp.unlink(missing_ok=True)


def service(args, validate, *, check_lettering=None):
    """Validate one request and always return one complete, versioned library."""
    _need(type(args) is dict)
    spec = json.loads(_bounded(args, MAX_REQUEST, '样式请求无效或超过 60 KiB。'))
    op = spec.get('op')
    if op == 'list':
        _need(set(spec) == {'op'})
        raw = _raw(_folder()/'library.json')
        return _result(raw, _items(raw, validate))
    replace = spec.pop('replace', True) if op == 'save' else False
    _need(type(replace) is bool)
    _need(op in ('save','remove') and set(spec) ==
          ({'op','scope','name','revision'} | ({'data'} if op=='save' else set())))
    scope, name, rev = spec['scope'], _name(spec['name']), spec['revision']
    _need(scope in SCOPES and type(rev) is str and re.fullmatch('[0-9a-f]{64}', rev))
    if op == 'save':
        data = _normalize(scope, spec['data'], validate)
        if check_lettering is not None:
            check_lettering(scope, data)
        # A validator that cannot read its own normalized output must not poison the library.
        _need(_encode(_normalize(scope, data, validate)) == _encode(data),
              '规范化后的样式无法再次校验，未保存。')
    folder = _folder(create=True)
    path = folder/'library.json'
    with _locked(folder):
        before = _raw(path, writable=True)
        items = _items(before, validate)
        current = _result(before, items)
        _need(rev == current['revision'], STALE)
        index = next((i for i,row in enumerate(items)
                      if row['scope']==scope and row['name'].casefold()==name.casefold()), None)
        if op == 'remove':
            _need(index is not None, '找不到要删除的样式，请刷新样式库。')
            items.pop(index)
        else:
            row = dict(scope=scope, name=name, data=data)
            if index is None:
                _need(sum(item['scope']==scope for item in items) < PER_SCOPE, '每类最多保存 24 个样式。')
                items.append(row)
            elif not replace:
                _need(False, '本机已有同名样式。请刷新后选择原名称确认覆盖，或另存为新名称。')
            elif _encode(items[index]) == _encode(row):
                return current
            else:
                items[index] = row
        # Keep a generation after removing the last entry, even if content later repeats.
        raw = _encode(dict(schema=SCHEMA, stamp=uuid.uuid4().hex, items=items))
        _need(len(raw) <= MAX_BYTES, TOO_BIG)
        reply = _result(raw, items)
        _commit(path, before, raw)
        return reply
