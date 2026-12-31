"""Offline synthetic tests for the paper-space parallel clearance screen."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_road_pens import cad, ink, plot, route
import cad_clearance as screen


def path(layer, xy, width=.18, **options):
    return dict(type='path', layer=layer, color='#102030', xy=xy, width=width,
                closed=False, dash=[], fill=None) | options


def horizontal(y, layer='EXISTING_GROUND', width=.18, **kwargs):
    return path(layer, [(1, y), (101, y)], width, **kwargs)


class ParallelTest(unittest.TestCase):
    def setUp(self):
        self.design = horizontal(10, 'DESIGN_LINE', .70)

    def check_empty(self, ops, family='RD-02'):
        self.assertEqual(screen.scan(ops, family, .7),
                         dict(status='insufficient', pairs=0, near=0, minimum_mm=None, examples=[]))

    def test_threshold_both_half_widths_and_touching_ink(self):
        for y, expected, count in [(11.14, .70, 0), (11.13999, .69999, 1),
                                   (10.44, 0., 1), (10.1, 0., 1), (9., .56, 1)]:
            with self.subTest(y=y):
                ops = [self.design, horizontal(y)]
                r = screen.scan(ops, 'RD-02-0009', .70)
                self.assertEqual((r['status'], r['pairs'], r['near'], r['minimum_mm']),
                                 ('sampled', 1, count, expected))
                self.assertEqual(len(r['examples']), count)
                self.assertEqual(screen.scan(ops, 'RD-02', expected or .9)['near'], int(not expected))
        self.check_empty([self.design, horizontal(10)])

    def test_diagonal_antiparallel_vertical_and_projected_overlap(self):
        a = path('PROFILE_TRACE', [(5, 5), (11, 13)], .7)
        # 6,8 direction; reversed trace translated by the unit normal (-.8,.6).
        b = path('PROFILE_GROUND', [(10.2, 13.6), (4.2, 5.6)])
        for ops in ([a, b], [b, a]):
            self.assertEqual(screen.scan(ops, 'RD-03', .7)['minimum_mm'], .56)
        # Disjoint X boxes, but a full diagonal overlap along the tangent.
        c = path('PROFILE_TRACE', [(10, 10), (11, 11)], .70)
        d = path('PROFILE_GROUND', [(8, 14), (7, 13)])
        self.assertAlmostEqual(screen.scan([c, d], 'RD-03', .7)['minimum_mm'], 18**.5-.44)
        x = path('CENTER_LINE', [(10, 60), (10, 15)])
        y = path('DESIGN_LINE', [(10.6, 59), (10.6, 80)], .7)
        self.assertEqual(screen.scan([x, y], 'RD-02', .7)['minimum_mm'], .16)
        y['xy'][0] = (10.6, 59.01)
        self.check_empty([x, y])
        y['xy'][0] = (10.6, 60)
        self.check_empty([x, y])

    def test_no_synthetic_gap_or_endpoint_measurement(self):
        for points in ([(1, 10), (20, 10)], [(1, 9), (101, 11)], [(20, 10), (20, 10)],
                       [(99, 10), (101, 10.01)], [(101, 10.2), (120, 10.2)],
                       [(5, 10), (1, 10)], [(3, 11), (3.5, 11)], [(5, 10), (5, 11)]):
            self.check_empty([self.design, path('EXISTING_GROUND', points)])
        self.check_empty([path('DESIGN_LINE', [(1, 0), (15, 4), (15, 4), (22, 6)])])
        self.check_empty([path('PROFILE_GROUND', [(10, 11), (11, 11)]),
                          path('PROFILE_GROUND', [(15, 11), (16, 11)]),
                          path('PROFILE_TRACE', [(12, 10), (14, 10)]),
                          dict(type='circle', layer='PROFILE_GROUND')], 'RD-03')

    def test_closed_pavement_and_dense_straight_runs(self):
        outline = path('PAVEMENT_EDGE', [(1, 1), (1, 1.8), (11, 1.8), (11, 1)], closed=True)
        r = screen.scan([outline], 'RD-01', .70)
        self.assertEqual(r, dict(status='sampled', pairs=1, near=1, minimum_mm=.62,
                                 examples=[dict(a='PAVEMENT_EDGE', b='PAVEMENT_EDGE', gap_mm=.62)]))
        pts = [(i/10, 10) for i in range(1000)]
        a = path('ALIGNMENT', pts[:200]+[pts[199]]+pts[200:])
        b = horizontal(11, 'PAVEMENT_EDGE')
        r = screen.scan([a, b], 'RD-01', .70)
        self.assertEqual((r['pairs'], r['minimum_mm'], r['status']), (1, .82, 'sampled'))

    def test_scope_visibility_and_output_privacy(self):
        ignored = [horizontal(10.5, layer) for layer in
                   ('LEGEND', 'FRAME', 'TABLE', 'GRID', 'GAP_LINE', 'PROFILE_TRACE', 'PRIVATE')]
        ignored += [horizontal(10.7, **option) for option in
                    (dict(fill='#123456'), dict(color='#FFFFFF'), dict(color=None),
                     dict(dash=[.2, .4]), dict(dash=[5, 1.5, 1, 1.5]), dict(type='text'))]
        self.check_empty([self.design, *ignored])
        self.check_empty([self.design, horizontal(11)], 'UG-03')
        ops = [self.design, *ignored] + [horizontal(10.1+n/10) for n in range(6)]
        ops[-1]['project'] = 'PRIVATE'
        original = deepcopy(ops)
        result = screen.scan(ops, 'RD-02', .70)
        self.assertEqual(result['pairs'], 21)
        self.assertEqual(result['near'], 21)
        self.assertEqual(len(result['examples']), 3)
        for item in result['examples']:
            self.assertEqual(set(item), {'a','b','gap_mm'})
            for key in ('a', 'b'):
                self.assertIn(item[key], {'DESIGN_LINE','EXISTING_GROUND'})
        self.assertNotIn('PRIVATE', json.dumps(result, allow_nan=False))
        self.assertEqual(result, screen.scan(ops, 'RD-02', .70))
        self.assertEqual(ops, original)

    def test_invalid_input_never_bridges_a_missing_vertex(self):
        for v in (None, [None, 1], [10, float('nan')], [True, False], [10**500, 0]):
            bad = path('EXISTING_GROUND', [(3, 11), v, (9, 11)])
            r = screen.scan([self.design, bad], 'RD-02', .7)
            self.assertEqual((r['status'], r['pairs'], r['minimum_mm']), ('partial', 0, None))
            json.dumps(r, allow_nan=False)
        for width in (True, 0, -1, float('inf'), '0.7'):
            self.assertEqual(screen.scan([self.design, horizontal(11, width=width)],
                                         'RD-02', .7)['status'], 'partial')
            self.assertEqual(screen.scan([self.design, horizontal(11)], 'RD-02', width)['status'],
                             'insufficient')
        self.check_empty(None)
        self.check_empty([], {})

    def test_bounded_work_and_partial_precedence(self):
        # Missing readings cannot trigger an unbounded scan even when no pair is found.
        bad = path('EXISTING_GROUND', [(0, 0)]*300000)
        r = screen.scan([bad, self.design], 'RD-02', .7)
        self.assertEqual((r['status'], r['pairs'], r['minimum_mm']), ('partial', 0, None))
        # Every interval overlaps. Count candidate checks as well as measured pairs.
        ops = [horizontal(i/100) for i in range(300)]
        with patch.object(screen, '_gap', wraps=screen._gap) as gap:
            r = screen.scan(ops, 'RD-02', .7)
            self.assertEqual(gap.call_count, screen._MAX_CHECKS)
        self.assertEqual((r['status'], r['pairs']), ('partial', screen._MAX_CHECKS))
        self.assertLessEqual(r['near'], r['pairs'])
        self.assertEqual(screen.scan(ops*40, 'RD-02', .7)['status'], 'partial')

    def test_very_dense_straight_paths_have_a_common_sample(self):
        # Generate only the points visited. Two full paths would be 600k points.
        class Dense(list):
            def __init__(self, y):
                self.y = y
                self.reads = 0

            def __len__(self):
                return 300000

            def __getitem__(self, index):
                self.reads += 1
                return index/1000, self.y

        a, b = Dense(40), Dense(41)
        r = screen.scan([path('PROFILE_GROUND', a), path('PROFILE_TRACE', b, .7)], 'RD-03', .7)
        self.assertEqual((r['status'], r['pairs'], r['near'], r['minimum_mm']),
                         ('partial', 1, 1, .56))
        self.assertLessEqual(a.reads+b.reads, screen._MAX_EDGES+2)

    def test_windows_are_separate_straight_runs_not_chords(self):
        # Every sampled segment stays on one of two sides of the design.
        with patch.object(screen, '_MAX_EDGES', 65):
            xy = [(i, 11) for i in range(100)]
            design = path('DESIGN_LINE', [(40, 10), (60, 10)])
            r = screen.scan([path('EXISTING_GROUND', xy), design], 'RD-02', .7)
            self.assertEqual((r['status'], r['pairs'], r['minimum_mm']), ('partial', 0, None))

    def test_actual_sheet_ops_and_final_pen_overrides(self):
        data, summary = route()
        with patch.object(plot, 'text_width', lambda s, size, bold=False: len(s)*size*.75):
            plan, section, profile = cad._road_drawings(data, summary, dict(name='合成', index=0), 'c'*64)
            batch = cad._road_drawings(data, summary, dict(name='合成', batch=0), 'c'*64)
            original = deepcopy(plan)
            solid = ink.apply(plan, dict(layers={'ALIGNMENT': dict(dash='solid', width=50)}))
            dashed = ink.apply(profile, dict(legend=dict(items={'PROFILE_TRACE':dict(sync=True, dash='dot')})))
        self.assertEqual(screen.scan(plan['ops'], 'RD-01', .7)['minimum_mm'], 19.82)
        self.assertEqual(plan, original)
        self.assertEqual(screen.scan(solid['ops'], 'RD-01', .7)['minimum_mm'], 9.66)
        for row in [section, *batch]:
            self.check_empty(row['ops'], row['code'])
        self.assertEqual(screen.scan(profile['ops'], 'RD-03', .7)['pairs'], 1)
        self.check_empty(dashed['ops'], 'RD-03')


if __name__ == '__main__':
    unittest.main()
