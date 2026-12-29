"""Exercise segmented CAD style saves against isolated workspaces and preferences."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))

from desk_api import Desk
import desk_appearance
import desk_navigation as nav
import desk_style_parts as parts
from mine_link import LinkError


CHUNK = parts.CHUNK
HEAD = dict(kind='mine', scope='模拟矿山', stamp='')
ITEMS = {'巷道甲': {'color': '#aaB123', 'hidden': False}}


def compact(items):
    return json.dumps(items, ensure_ascii=False, separators=(',', ':')).encode()


def encoded(raw):
    return base64.b64encode(raw).decode('ascii')


class StyleParts(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        local = self.root / 'local'
        local.mkdir()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(local), APPDATA=str(local)))
        work = self.root / '工作区甲'
        work.mkdir()
        self.desk = self.enterContext(closing(Desk(work, desktop=True)))
        self.ws = nav.workspace_id(work)
        self.folder = nav.location(work).parent / 'Appearance'
        self.assertTrue(self.folder.is_relative_to(local))
        self.spec = dict(workspace_id=self.ws, kind=HEAD['kind'], scope=HEAD['scope'])
        self.raw = compact(ITEMS).ljust(CHUNK + 1)

    def first(self, raw, head=HEAD):
        return dict(workspace_id=self.ws, offset=0, head=head,
                    bytes=len(raw), base64=encoded(raw[:CHUNK]))

    def next_part(self, raw, reply):
        start = reply['offset']
        return dict(workspace_id=self.ws, **reply, base64=encoded(raw[start:start + CHUNK]))

    def send(self, part, desk=None):
        return (desk or self.desk).request('desk_nav', {'appearance_part': part})

    def read(self, desk=None):
        return (desk or self.desk).request('desk_nav', {'appearance': self.spec})

    def test_large_update_split_inside_utf8_then_reopened(self):
        items = {'矿' * 40 + str(i): {'color': '#a0B1c2', 'width': 4} for i in range(6000)}
        raw = b' ' * (CHUNK - 3) + compact(items)
        self.assertEqual(raw[CHUNK - 1:CHUNK + 2], '矿'.encode())
        self.assertGreater(len(raw), 900000)
        part = self.first(raw)
        with patch.object(nav, '_write', wraps=nav._write) as write:
            for start in range(0, len(raw), CHUNK):
                self.assertFalse(self.folder.exists())
                self.assertLess(len(compact({'appearance_part': part})), 65536)
                reply = self.send(part)
                if start + CHUNK < len(raw):
                    self.assertEqual(set(reply), {'key', 'offset'})
                    self.assertRegex(reply['key'], r'^[0-9a-f]{32}$')
                    self.assertEqual(reply['offset'], start + CHUNK)
                    part = self.next_part(raw, reply)
            write.assert_called_once()
        self.assertEqual(set(reply), {'stamp', 'items'})
        self.assertRegex(reply['stamp'], r'^[0-9a-f]{32}$')
        self.assertEqual(reply['items'], items)
        self.assertFalse(self.desk.style_parts)
        with closing(Desk(self.desk.work)) as reopened:
            self.assertEqual(self.read(reopened), reply)
        self.assertFalse(any(self.desk.work.iterdir()))
        self.assertFalse(list(self.folder.glob('*.tmp')))

    def test_last_chunk_exact_and_max_size(self):
        raw = compact(ITEMS).ljust(desk_appearance.MAX_BYTES)
        part = self.first(raw)
        for _ in range(len(raw) // CHUNK):
            reply = self.send(part)
            if 'key' in reply:
                part = self.next_part(raw, reply)
        self.assertEqual(reply['items'], ITEMS)
        self.assertEqual(reply, self.read())

    def test_invalid_initial_messages_do_not_reserve_slots(self):
        first = self.first(self.raw)
        for request in (None, [], {}, {'appearance_part': None},
                        {'appearance_part': first, 'view': {}}):
            with self.assertRaises(LinkError):
                parts.receive(self.desk, request)
        cases = [None, {}, dict(first, key='0'*32), dict(first, path='x'),
                 dict(first, workspace_id='f'*64), dict(first, offset=False),
                 dict(first, offset=-1), dict(first, offset=CHUNK)]
        for count in (None, CHUNK, CHUNK + 1.0, desk_appearance.MAX_BYTES + 1):
            cases.append(dict(first, bytes=count))
        for value in ('', None, '☃', 'AA==', first['base64'] + '\n',
                      encoded(b'a' * (CHUNK - 1)), encoded(b'a' * (CHUNK + 1))):
            cases.append(dict(first, base64=value))
        for head in (None, {}, dict(HEAD, extra=True), dict(HEAD, kind=[]),
                     dict(HEAD, kind='other'), dict(HEAD, scope=' '),
                     dict(HEAD, scope='x'*769), dict(HEAD, stamp='F'*32)):
            cases.append(dict(first, head=head))
        for i, part in enumerate(cases):
            with self.subTest(i=i), self.assertRaises(LinkError):
                self.send(part)
        self.assertFalse(self.desk.style_parts)
        self.assertFalse(self.folder.exists())

    def test_invalid_parts_can_be_retried_and_final_cannot_be_replayed(self):
        raw = self.raw.ljust(CHUNK * 2 + 1)
        first = self.first(raw, HEAD.copy())
        mid = self.next_part(raw, self.send(first))
        first['head']['scope'] = '修改原请求'
        for fields in (dict(offset=True), dict(offset=float(CHUNK)), dict(offset=CHUNK*2),
                       dict(bytes=len(raw)), dict(head=HEAD), dict(key=[]), dict(key='z'*32),
                       dict(key='a'*32), dict(workspace_id='x'), dict(base64='IA==')):
            with self.assertRaises(LinkError):
                self.send(dict(mid, **fields))
        last = self.next_part(raw, self.send(mid))
        self.assertEqual(last['key'], mid['key'])
        for bad in (mid, dict(last, base64='ICA='), dict(last, base64='IB=='),
                    dict(last, base64='IA==\n'), dict(last, base64='-w==')):
            with self.assertRaises(LinkError):
                self.send(bad)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.send(last), self.read())
        with self.assertRaises(LinkError):
            self.send(last)

    def test_foreign_desk_and_workspace_switch(self):
        part = self.next_part(self.raw, self.send(self.first(self.raw)))
        with closing(Desk(self.desk.work)) as other, self.assertRaises(LinkError):
            self.send(part, other)
        other_work = self.root / '工作区乙'
        other_work.mkdir()
        with patch.object(self.desk, 'work', other_work), self.assertRaises(LinkError):
            self.send(dict(part, workspace_id=nav.workspace_id(other_work)))
        self.desk.switch(other_work)
        self.assertFalse(self.desk.style_parts)
        with self.assertRaises(LinkError):
            self.send(part)
        self.assertFalse(self.folder.exists())

    def test_capacity_idle_expiry_and_close(self):
        raw = self.raw.ljust(CHUNK * 2 + 1)
        with patch.object(parts, 'monotonic', return_value=0) as clock:
            initial = [self.send(self.first(raw)) for _ in range(4)]
            self.assertEqual(len({r['key'] for r in initial}), 4)
            with self.assertRaises(LinkError):
                self.send(self.first(raw))
            clock.return_value = parts.TIMEOUT - 1
            active = self.send(self.next_part(raw, initial[0]))
            clock.return_value = parts.TIMEOUT
            fresh = self.send(self.first(raw))
            self.assertEqual(set(self.desk.style_parts), {active['key'], fresh['key']})
            with self.assertRaises(LinkError):
                self.send(self.next_part(raw, initial[1]))
            self.assertEqual(self.send(self.next_part(raw, active)), self.read())
        with closing(Desk(self.desk.work)) as other:
            self.send(self.first(raw), other)
            self.assertTrue(other.style_parts)
        self.assertFalse(other.style_parts)

    def test_bad_payloads_consume_only_their_own_token(self):
        good = self.next_part(self.raw, self.send(self.first(self.raw)))
        cases = [b'\xff', b'{', b'[]', b'{"a":{"wire":1}}', b'{"a":{"width":NaN}}',
                 b'{"a":{"width":1},"a":{"width":2}}', b'{"a":{"width":1,"width":2}}',
                 b'['*2000 + b']'*2000, '{}'.encode('utf-16')]
        for i, payload in enumerate(cases):
            raw = payload.ljust(CHUNK + 1)
            last = self.next_part(raw, self.send(self.first(raw)))
            with self.subTest(i=i), self.assertRaises(LinkError):
                self.send(last)
            self.assertEqual(set(self.desk.style_parts), {good['key']})
            self.assertFalse(self.folder.exists())
        self.assertEqual(self.send(good)['items'], ITEMS)

    def test_compare_and_swap_occurs_at_commit(self):
        stale = self.next_part(self.raw, self.send(self.first(self.raw)))
        with closing(Desk(self.desk.work)) as other:
            saved = other.request('desk_nav', {'appearance': dict(self.spec, stamp='', items=ITEMS)})
        with self.assertRaisesRegex(LinkError, '另一窗口'):
            self.send(stale)
        self.assertFalse(self.desk.style_parts)
        self.assertEqual(self.read(), saved)
        first = self.first(self.raw, dict(HEAD, stamp=saved['stamp']))
        self.assertEqual(self.send(self.next_part(self.raw, self.send(first))), saved)

    def test_failed_replace_preserves_previous_record_and_other_upload(self):
        saved = self.desk.request('desk_nav', {'appearance': dict(
            self.spec, stamp='', items={'巷道乙': {'wire': True}})})
        first = self.first(self.raw, dict(HEAD, stamp=saved['stamp']))
        pending = self.next_part(self.raw, self.send(first))
        other = self.next_part(self.raw, self.send(first))
        with patch.object(nav.os, 'replace', side_effect=OSError('模拟替换失败')):
            with self.assertRaisesRegex(OSError, '模拟替换失败'):
                self.send(pending)
        self.assertEqual(self.read(), saved)
        self.assertFalse(list(self.folder.glob('*.tmp')))
        self.assertEqual(set(self.desk.style_parts), {other['key']})
        self.assertEqual(self.send(other)['items'], ITEMS)

    def test_concurrent_final_part_commits_once(self):
        last = self.next_part(self.raw, self.send(self.first(self.raw)))
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(self.send, last) for _ in range(2)]
        winners = [job.result() for job in attempts if job.exception() is None]
        self.assertEqual(winners, [self.read()])
        self.assertEqual(winners[0]['items'], ITEMS)
        self.assertEqual(sum(isinstance(job.exception(), LinkError) for job in attempts), 1)


if __name__ == '__main__':
    unittest.main()
