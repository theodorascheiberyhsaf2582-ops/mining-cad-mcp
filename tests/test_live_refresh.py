"""Only periodic read contention is recoverable at the desktop RPC boundary."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/mining-cad/scripts'))
import desk_api as desk


class LiveRefresh(unittest.TestCase):
    def setUp(self):
        self.host=object.__new__(desk.Desk)
        self.host.live=Mock()
        self.read=self.host.live.request
        self.params=dict(session="测试",revision='c'*64,since='a'*64,include=True)

    def test_snapshot_succeeds_after_brief_contention(self):
        result={'same':False,'live_revision':'b'*64}
        self.read.side_effect=[desk.S.SessionBusy('busy'),result]
        self.assertIs(self.host.request('live_state',self.params),result)
        self.assertEqual(self.read.call_args_list,[call('live_state',self.params)]*2)

    def test_persistent_contention_remains_visible(self):
        self.read.side_effect=desk.S.SessionBusy('busy')
        with self.assertRaises(desk.S.SessionBusy):
            self.host.request('live_state',self.params)
        self.assertEqual(self.read.call_count,2)

    def test_new_session_and_writes_never_replay(self):
        for action in ['live_state','live_publish','live_undo','live_edit','live_controls','live_files']:
            self.read.reset_mock()
            self.read.side_effect=desk.S.SessionBusy('busy')
            args={k:v for k,v in self.params.items() if k!='since' or action!='live_state'}
            with self.subTest(action=action),self.assertRaises(desk.S.SessionBusy):
                self.host.request(action,args)
            self.read.assert_called_once_with(action,args)

    def test_stale_and_io_errors_are_not_contention(self):
        for error in [desk.L.LinkError('stale'),ValueError('bad data'),PermissionError('occupied')]:
            self.read.reset_mock()
            self.read.side_effect=error
            with self.subTest(error=error),self.assertRaises(type(error)):
                self.host.request('live_state',self.params)
            self.read.assert_called_once_with('live_state',self.params)


if __name__=='__main__':
    unittest.main()
