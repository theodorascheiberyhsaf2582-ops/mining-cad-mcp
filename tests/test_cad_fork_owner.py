"""Project ownership of ordinary network forks, using only local Xinglan demo data."""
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
import mine_link as L
import sync_store as S


def ref(state):
    return dict(session=state['session'], revision=state['revision'])


class CadForkOwner(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.work = root / '工作区'
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(root / 'local'),
                                     APPDATA=str(root / 'roaming')))
        vent = L.mod('vent_bridge')
        self.enterContext(patch.object(vent, 'template', side_effect=vent.VError('offline')))
        self.enterContext(patch.object(L.mod('drift_solid'), '_engine', return_value=(None, 'offline')))
        self.desk = Desk(self.work, desktop=True)
        self.addCleanup(lambda: self.desk.close())
        self.call = self.desk.request
        self.parent = self.call('new', dict(session='基准', demo=True))
        self.child = self.call('fork', dict(ref(self.parent), new_session='甲方案'))

    def edit_parent(self):
        args = dict(ref(self.parent), changes=[dict(airway_id=11, field='length_m', value=30)])
        plan = self.call('plan', args)
        edited = self.call('apply', dict(args, mode='edit', preview_sha256=plan['preview_sha256']))
        self.assertEqual(edited['no'], 2)
        self.assertNotEqual(edited['revision'], self.parent['revision'])

    def assert_owners(self, home, expected):
        actual = [(name, p['name']) for p in home['projects'] for name in p['sessions']]
        self.assertCountEqual(actual, expected.items())
        self.assertCountEqual([s['session'] for s in home['sessions']], expected.keys())
        # A moved session must not leave an empty standalone project tab.
        self.assertFalse((set(expected) - set(expected.values())) &
                         {p['name'] for p in home['projects']})

    def test_forks_follow_verified_project_across_edits_and_reopen(self):
        other = self.call('new', dict(session='基准-独立', demo=True))
        for key in ('name', 'source', 'source_sha256'):
            self.assertEqual(other[key], self.parent[key])
        expected = {'基准': '基准', '甲方案': '基准', '基准-独立': '基准-独立'}
        self.assert_owners(self.desk.home(), expected)
        self.edit_parent()
        self.assert_owners(self.call('home', {}), expected)
        self.call('fork', dict(ref(self.child), new_session='乙方案'))
        expected['乙方案'] = '基准'
        self.assert_owners(self.desk.home(), expected)

        # Group only the root. Neither descendant has its own assignment.
        registry = self.work / '工作台导出' / '项目归属' / '项目分组.json'
        registry.parent.mkdir(parents=True, exist_ok=True)
        pin = dict(session='基准', source_sha256=self.parent['source_sha256'])
        group = dict(name='教学矿', sessions=[pin], reports=[])
        S.save(registry, dict(schema='desk-project-groups/1', projects=[group]))
        expected.update({'基准': '教学矿', '甲方案': '教学矿', '乙方案': '教学矿'})
        self.assert_owners(self.call('home', {}), expected)
        self.desk.close()
        self.desk = Desk(self.work, desktop=True)
        self.assert_owners(self.desk.home(), expected)

    def test_missing_or_changed_historical_receipt_breaks_ownership(self):
        self.edit_parent()
        receipt = Path(self.parent['folder']) / '回执.json'
        backup = receipt.with_suffix('.bak')
        original = receipt.read_bytes()
        receipt.rename(backup)
        separate = {'基准': '基准', '甲方案': '甲方案'}
        self.assert_owners(self.desk.home(), separate)
        backup.rename(receipt)
        changed = json.dumps(dict(json.loads(original), seed='0' * 64))
        for damaged in ('{', changed):
            with self.subTest(receipt=damaged[:10]):
                receipt.write_text(damaged, encoding='utf8')
                self.assert_owners(self.desk.home(), separate)
        receipt.write_bytes(original)
        self.assert_owners(self.desk.home(), {'基准': '基准', '甲方案': '基准'})

    def test_replaced_parent_source_breaks_ownership(self):
        record = self.work / S.ROOT / '基准' / S.RECORD
        head = json.loads(record.read_bytes())
        for field, value in (('source_sha256', '1' * 64), ('source', '其他批次')):
            with self.subTest(field=field):
                record.write_text(json.dumps({**head, field: value}), encoding='utf8')
                self.assert_owners(self.desk.home(), {'基准': '基准', '甲方案': '甲方案'})


if __name__ == '__main__':
    unittest.main()
