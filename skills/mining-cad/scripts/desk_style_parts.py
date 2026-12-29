"""Receive large appearance updates in memory, committing only complete records."""
import base64
from dataclasses import dataclass
import json
import re
import secrets
from threading import Lock
from time import monotonic

import desk_appearance
from desk_navigation import workspace_id
from mine_link import LinkError, api, need


CHUNK = 32768
TIMEOUT = 120
MAX_UPLOADS = 4
_LOCK = Lock()
_COMMON = {'workspace_id', 'offset', 'base64'}


@dataclass
class _Upload:
    workspace: str
    head: dict
    total: int
    data: bytearray
    updated: float


def _chunk(encoded):
    need(type(encoded) is str and 0 < len(encoded) <= 4 * ((CHUNK + 2) // 3),
         '外观分片大小无效。')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError as exc:
        raise LinkError('外观分片编码无效。') from exc
    # validate=True alone accepts non-zero padding bits on some runtimes.
    need(base64.b64encode(raw).decode('ascii') == encoded, '外观分片编码无效。')
    return raw


def receive(engine, args):
    need(type(args) is dict and set(args) == {'appearance_part'} and
         type(args['appearance_part']) is dict, '外观分片请求无效。')
    part = args['appearance_part']
    offset = part.get('offset')
    need(type(offset) is int and offset >= 0 and
         set(part) == _COMMON | ({'head', 'bytes'} if offset == 0 else {'key'}),
         '外观分片请求无效。')
    workspace = workspace_id(engine.work)
    need(part['workspace_id'] == workspace, '工作区已切换，请返回原工作区处理外观草稿。')
    raw = _chunk(part['base64'])
    cache = engine.style_parts
    with _LOCK:
        now = monotonic()
        for token, upload in list(cache.items()):
            if now - upload.updated >= TIMEOUT:
                cache.pop(token, None)
        if offset == 0:
            total, head = part['bytes'], part['head']
            need(type(total) is int and CHUNK < total <= desk_appearance.MAX_BYTES and
                 len(raw) == CHUNK, '外观分片大小无效。')
            need(type(head) is dict and set(head) == {'kind', 'scope', 'stamp'} and
                 type(head['kind']) is str and head['kind'] in desk_appearance.KINDS and
                 desk_appearance.text(head['scope'], 768) and type(head['stamp']) is str and
                 (not head['stamp'] or re.fullmatch('[0-9a-f]{32}', head['stamp'])),
                 '外观分片头无效。')
            need(len(cache) < MAX_UPLOADS, '外观上传任务已满，请稍后重试。')
            key = secrets.token_hex(16)
            need(key not in cache, '请重新上传外观设置。')
            cache[key] = _Upload(workspace, head.copy(), total, bytearray(raw), now)
            return {'key': key, 'offset': CHUNK}

        key = part['key']
        need(type(key) is str and re.fullmatch('[0-9a-f]{32}', key), '外观分片标识无效。')
        upload = cache.get(key)
        need(upload and upload.workspace == workspace, '外观上传已失效，请重新上传。')
        need(offset == len(upload.data) and len(raw) == min(CHUNK, upload.total - offset),
             '外观分片顺序或大小无效。')
        upload.data.extend(raw)
        if len(upload.data) < upload.total:
            upload.updated = now
            return {'key': key, 'offset': len(upload.data)}
        # Consume the token once, even if parsing or the stamp check fails.
        del cache[key]

    codec = api()
    try:
        items = json.loads(upload.data.decode('utf-8'), object_pairs_hook=codec.unique,
                           parse_constant=codec.invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise LinkError('外观分片内容无效。') from exc
    spec = dict(upload.head, workspace_id=upload.workspace, items=items)
    return desk_appearance.appearance(engine, {'appearance': spec})
