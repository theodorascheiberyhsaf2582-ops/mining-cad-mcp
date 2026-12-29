"""Rebuild and compare floor-centred and axis-centred rectangular teaching drafts."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for name in ('3dmine-control','mining-cad','ventsim-control','solidcraft-control','hintcad-control'):
    sys.path.insert(0, str(ROOT/'skills'/name/'scripts'))

import mine_link as L
import sync_live_api as api
import sync_store as S
import sync_model as M


def example(axis):
    base = M.example()
    base['placement']['axis_position'] = axis
    base['pin'] = M.digest([base['spec'], base['placement']])
    return base


class LiveAnchor(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.hub = self.enterContext(closing(api.Hub(self.root)))
        vent = L.mod("vent_bridge")
        self.enterContext(patch.object(vent, "template", side_effect=vent.VError("offline")))
        self.enterContext(patch.object(L.mod("drift_solid"), "_engine", return_value=(None,"offline")))

    def run_case(self, axis, bottom):
        base = example(axis)
        start = S.new_session(self.root, axis, lambda seed: (base, base['spec'], 'open', '教学矩形对照', {}))
        ref = dict(session=axis, revision=start["revision"])
        def call(action, **kw):
            return self.hub.request('live_'+action, dict(ref,**kw), tool=True)
        first = call('state', airway_id=3)
        room = self.hub.room
        draft = call("edit", live_revision=first["live_revision"], changes=[
            dict(airway_id=3, field="height_m", value=4.25),
            dict(airway_id=3, field="width_m", value=5.5)])
        model = room.project(*room.snapshot())
        rows = {r['airway_id']: r for r in model['segments']}
        low, high = bottom, bottom+4250
        self.assertEqual(rows[3]['section_xy_mm'], [[-2750,low],[2750,low],[2750,high],[-2750,high]])
        self.assertEqual(rows[1]['section_xy_mm'], start['model']['segments'][0]['section_xy_mm'])
        call("publish",live_revision=draft["live_revision"],new_session=axis+"-发布")
        saved = S.status(self.root,axis+"-发布",verify=True)
        for row in saved['model']['segments']:
            shown = rows[row['airway_id']]
            for key in ('u_axis','v_axis','start_m','end_m','section_xy_mm'):
                self.assertEqual(row[key], shown[key], (row['airway_id'], key))
        restored = call('undo',live_revision=draft['live_revision'])
        self.assertFalse(restored['dirty'])
        self.assertEqual(room.project(*room.snapshot())['segments'][2]['section_xy_mm'],
                         first['segment']['section_xy_mm'])
        self.assertEqual(S.status(self.root,axis,verify=True)['model'],start['model'])

    def test_floor_at_axis(self):
        self.run_case("floor_centre",0)

    def test_centre_at_axis(self):
        self.run_case("centre",-2125)


if __name__ == '__main__':
    unittest.main()
