"""Two synthetic saved-flow datasets, independent local solution and display directions."""
import csv
from copy import deepcopy
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
import json
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir():
    ROOT = ROOT/'src'
code = spec_from_file_location('t21_lab',ROOT/'examples/yunxiu/t21_lab.py')
lab = module_from_spec(code)
code.loader.exec_module(lab)


class T21(unittest.TestCase):
    def test_baseline_and_changed_geometry(self):
        a = lab.build_data(ROOT/'skills')
        self.assertEqual(len(a['rows']), 199)
        self.assertEqual([x['id'] for x in a['rows'] if x['moved']], [84,85,88])
        self.assertEqual([x['id'] for x in a['rows'] if x['boundary']], [239,240,241])
        self.assertEqual(max(a['rows'],key=lambda x:abs(x['dq']))['id'], 84)
        self.assertEqual([x['id'] for x in a['rows'] if x['after']['reversed_file']], [88,117,146,175])
        west = next(x for x in a['rows'] if x['id']==88)
        self.assertEqual((west['before']['length'],west['after']['length']), (48,44))
        self.assertLess(west['after']['saved'],west['before']['saved'])
        self.assertAlmostEqual(west['after']['saved'],-1.94316691486718,places=10)
        self.assertLess(a['after']['residual'], 1e-8)
        self.assertLess(a['after']['max_diff'], 1e-5)
        self.assertNotEqual(a['before']['saved_sha'],a['after']['saved_sha'])

    def test_mismatched_input_or_sign_fails_closed(self):
        base=json.loads((ROOT/'skills/3dmine-control/assets/yunxiu_air.json').read_bytes())['spec']
        with self.assertRaisesRegex(ValueError,'工况'):
            lab.sample(base,lab.reference('t21_reference.json'),None)
        point=next(n for n in base['nodes'] if n['id']=='T21')
        point['x']+=4
        edited=deepcopy(lab.reference('t21_reference.json'))
        edited['stored_flow']['88'] *= -1
        rows=[dict(id=int(k),flow_m3s=v) for k,v in edited['stored_flow'].items()]
        with self.assertRaisesRegex(ValueError,'原轴'):
            lab.sample(base,edited,lambda _:dict(airways=rows))

    def test_offline_csv_and_html_are_consistent(self):
        with tempfile.TemporaryDirectory() as p:
            out=Path(p)/'两次复算'
            data=lab.generate(out,ROOT/'skills')
            raw=(out/'对照数据.json').read_text('utf-8').strip()
            self.assertEqual(json.loads(raw),data)
            self.assertIn(raw,(out/'index.html').read_text('utf-8'))
            with (out/'风路对照.csv').open(encoding='utf-8-sig',newline='') as f:
                rows=list(csv.reader(f))
            self.assertEqual(len(rows),200)
            self.assertEqual(rows[88][0],'V088')
            self.assertEqual(rows[88][-1],'是')
            self.assertAlmostEqual(float(rows[88][9]), data['rows'][87]['after']['saved'])
            with self.assertRaises(FileExistsError):
                lab.generate(out,ROOT/'skills')
