"""Verify the three native observations without launching the commercial application."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT/'examples/yunxiu'
SKILLS = ROOT/'skills'
sys.path.insert(0, str(EXAMPLE))
try:
    import air_study as lab
finally:
    sys.path.pop(0)


class ThreeCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = lab.records(SKILLS)
        cls.model = json.loads((SKILLS/'3dmine-control/assets/yunxiu_air.json').read_bytes())['spec']
        cls.rows = {r['id']: r for r in cls.data['rows']}

    def test_file_identities_and_orientation(self):
        d = self.data
        self.assertEqual((d['flow_axis'], d['teaching'], d['approval']), ('source', True, False))
        self.assertEqual([c['code'] for c in d['cases']], ['base', 'shift', 'wide'])
        self.assertEqual(len({c['proof'][k] for c in d['cases'] for k in ('input_sha', 'saved_sha')}), 6)
        self.assertEqual(len(self.rows), 199)
        self.assertEqual([i for i, r in self.rows.items() if r['boundary']], [239, 240, 241])
        reverse = [i for i, r in self.rows.items() if r['reversed_file']]
        self.assertEqual(reverse, [88, 117, 146, 175])
        for n, c in enumerate(d['cases']):
            self.assertEqual([i for i, r in self.rows.items() if r['cases'][n]['saved'] < 0], reverse)
            net = {}
            for row in self.rows.values():
                e = row['cases'][n]
                self.assertLess(abs(e['saved'] - e['calculated']), 7e-6)
                for k, sign in (('start', -1), ('end', 1)):
                    key = row[k]
                    net[key] = net.get(key, 0) + sign * e['saved']
            self.assertEqual(len(net), 170)
            self.assertLess(max(map(abs, net.values())), 1e-8)
            self.assertEqual(self.rows[239]['cases'][n]['saved'], 94)
            self.assertGreater(c['proof']['reopened'], 0)

    def test_geometric_and_hydraulic_deltas(self):
        def diff(i, j, keys):
            return [idx for idx, row in self.rows.items()
                    if any(row['cases'][i][k] != row['cases'][j][k] for k in keys)]
        self.assertEqual(diff(0, 1, ('a', 'b')), [84, 85, 88])
        self.assertEqual(diff(0, 1, ('width', 'height')), [])
        self.assertEqual(diff(1, 2, ('a', 'b', 'height')), [])
        self.assertEqual(diff(1, 2, ('width',)), [88])
        self.assertEqual(sum(abs(r['cases'][2]['saved']-r['cases'][1]['saved']) > 1e-8
                             for r in self.rows.values()), 197)
        row = self.rows[88]
        self.assertEqual((row['start'], row['end']), ('T21', 'J2'))
        a, b, c = row['cases']
        self.assertEqual([v['length'] for v in (a,b,c)], [48,44,44])
        self.assertEqual([v['width'] for v in (a,b,c)], [5.4,5.4,5.6])
        self.assertGreater(abs(c['saved']), abs(b['saved']))
        def speed(r):
            return abs(r['saved'])/(r['width']*r['height'])
        self.assertAlmostEqual(speed(c)-speed(b), -.002666392774, places=11)

    def test_embedded_scene_uses_all_physical_airways(self):
        info = json.loads((SKILLS/'mining-cad/scripts/yunxiu/scene.json').read_bytes())['info']
        overlays = info['experiments']
        self.assertEqual(set(overlays), {'wide', 'shift'})
        model = deepcopy(self.model)
        generated = lab.experiments(SKILLS, model)
        self.assertEqual(model, self.model)
        for key in overlays:
            saved, actual = overlays[key], generated[key]
            self.assertEqual(set(saved['geometry']), {'84', '85', '88'})
            self.assertEqual(len(saved['flow']), 196)
            self.assertEqual(set(saved['flow']), {str(i) for i in self.rows if i <= 238})
            self.assertEqual(saved['geometry'], actual['geometry'])
            self.assertEqual(saved['proof']['saved_sha'], actual['proof']['saved_sha'])
            for i, (q, trial) in saved['flow'].items():
                self.assertEqual(q, actual['flow'][i][0])
                self.assertAlmostEqual(trial, actual['flow'][i][1], places=9)

    def test_refuse_mixed_reference_or_unrelated_model(self):
        model = deepcopy(self.model)
        model['nodes'][3]['z'] += 1
        with self.assertRaisesRegex(ValueError, '工况与原生实算记录不符'):
            lab.variants(SKILLS, model)
        real = lab.reference
        def duplicate(name):
            record = real(name)
            if name == 'wide_reference.json':
                record['return_sha'] = real('t21_reference.json')['initial_sha']
            return record
        with patch.object(lab, 'reference', duplicate), self.assertRaisesRegex(ValueError, '工况文件重复'):
            lab.variants(SKILLS)

    def test_offline_exports_repeat_and_preserve_signed_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp)/'中文 文件 1', Path(tmp)/'copy'
            lab.generate(first, SKILLS)
            lab.generate(second, SKILLS)
            for f in first.iterdir():
                self.assertEqual(f.read_bytes(), (second/f.name).read_bytes())
            with self.assertRaises(FileExistsError):
                lab.generate(first, SKILLS)
            raw = (first/'三工况.json').read_text('utf8').strip()
            self.assertEqual(json.loads(raw), self.data)
            page = (first/'index.html').read_text('utf8')
            self.assertEqual(page.count(raw), 1)
            self.assertIn("connect-src 'none'", page)
            self.assertNotIn('__THREE_STUDIES__', page)
            with (first/'逐段核对.csv').open(encoding='utf-8-sig', newline='') as fp:
                header, *rows = csv.reader(fp)
            self.assertEqual((len(header), len(rows)), (25, 199))
            for row in rows:
                self.assertEqual(len(row), len(header))
                data = self.rows[int(row[0][1:])]['cases']
                self.assertEqual(list(map(float, row[9:20:5])), [e['saved'] for e in data])
                self.assertEqual(float(row[22]), data[2]['saved']-data[1]['saved'])


if __name__ == '__main__':
    unittest.main()
