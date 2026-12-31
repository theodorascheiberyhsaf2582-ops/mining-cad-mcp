"""Read signed DXF patterns and PDF painting operators from synthetic A3 pages."""
from copy import deepcopy
from importlib.util import find_spec
from io import BytesIO
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_road_pens import STANDARD, dxf_pens, dxf_records, signed_steps, strokes
from test_cad_standards import cad, ink, keys, pit_model, plan, plot, road, standards


def sample(*pens):
    ops = []
    for i, (width, dash) in enumerate(pens):
        y = 30+i*.25
        ops.append(dict(type='path', layer='ROAD_AXIS', color='#125a97', fill=None, width=width,
                        xy=[(20, y), (24, y), (24, y+10)], closed=False, dash=list(dash)))
    return dict(ops=ops, code='OP-01', title='Synthetic', ratio='1 : 500', unit='m',
                world=(1000., 2000., .5))


def revise(raw, kind, name, field, values):
    """Change only one record's repeated group values for a simulated CAD round trip."""
    lines = raw.decode('utf8').splitlines()
    starts = [i for i in range(0, len(lines), 2) if int(lines[i]) == 0]
    for start, end in zip(starts, starts[1:]):
        if lines[start+1] != kind:
            continue
        tags = [(int(lines[i]), i+1) for i in range(start, end, 2)]
        if not any(lines[i] == name for k, i in tags if k == (2 if kind == 'LTYPE' else 8)):
            continue
        for i, value in zip((i for k, i in tags if k == field), values, strict=True):
            lines[i] = str(value)
        return ('\r\n'.join(lines)+'\r\n').encode('utf8')
    raise AssertionError((kind, name, field))


def width_fact(report):
    row, = [f for f in report['facts'] if f['label'] == 'PDF → DXF 笔宽']
    return row


def line_colours(raw):
    records = dxf_records(raw)
    defaults = {r[2]: r[420] for r in records if r[0] == 'LAYER' and 420 in r}
    return ['#%06x' % int(r.get(420, defaults[r[8]])) for r in records
            if r[0] in ('LINE', 'LWPOLYLINE', 'CIRCLE') and r.get(8) in defaults]


def pdf_pens(sheet, mono):
    from pypdf import PdfReader
    page, = PdfReader(BytesIO(plot.pdf([sheet], mono))).pages
    ops = page.get_contents().operations
    widths = [float(v[0]) for v, op in ops if op == b'w']
    patterns = [tuple(map(float, v[0])) for v, op in ops if op == b'd']
    colours = ['#'+''.join(f'{round(float(c)*255):02x}' for c in v) for v, op in ops if op == b'RG']
    return list(zip(widths, patterns, colours, strict=True))


class PatternTable(unittest.TestCase):
    def read_table(self, raw, extra):
        records = dxf_records(raw)
        header, = [r for r in records if r[0] == 'TABLE' and r[2] == 'LTYPE']
        rows = [r for r in records if r[0] == 'LTYPE']
        self.assertEqual(int(header[70]), 6+extra)
        self.assertEqual(len(rows), int(header[70]))
        table = {r[2].upper(): tuple(r.get(49, ())) for r in rows}
        self.assertEqual(len(table), len(rows))
        self.assertEqual(len({r[5] for r in rows}), len(rows))
        for r in rows:
            steps = table[r[2].upper()]
            self.assertEqual(int(r[73]), len(steps))
            self.assertEqual(r.get(74, []), [0]*len(steps))
            self.assertAlmostEqual(float(r[40]), math.fsum(map(abs, steps)), places=8)
            self.assertEqual(steps, signed_steps(tuple(map(abs, steps))))
        for dash, name in STANDARD.items():
            self.assertEqual(table[name], signed_steps(dash))
        self.assertEqual(sum(name.startswith('MIN-P-') for name in table), extra)
        return table

    def test_stock_tables_keep_original_names_and_no_dynamic_rows(self):
        sheet = sample(*[(.35, d) for d in STANDARD])
        for mono in (False, True):
            raw = plot.dxf(sheet, mono)
            self.read_table(raw, 0)
            self.assertEqual(list(dxf_pens(raw)),
                             [('ROAD_AXIS', 35, name, signed_steps(d)) for d, name in STANDARD.items()])
            self.assertEqual(plot.compare(raw, raw)['max_delta'], 0)

    def test_custom_names_are_stable_across_order_reuse_and_odd_pattern_expansion(self):
        cycle = (1, 2, 3)
        pens = [(.43, cycle), (.45, cycle*2), (.5, (2, 1)), (.35, (1, 2)), (.70, (2, 1))]
        raw = plot.dxf(sample(*pens))
        table = self.read_table(raw, 3)
        self.assertEqual(table, self.read_table(plot.dxf(sample(*reversed(pens)), True), 3))
        lines = list(dxf_pens(raw))
        self.assertEqual([v[1] for v in lines], [40, 40, 50, 35, 70])
        self.assertEqual([v[3] for v in lines], [signed_steps(dash) for w, dash in pens])
        self.assertEqual(lines[0][3], (1, -2, 3, -1, 2, -3))
        self.assertEqual(lines[0][2], lines[1][2])
        self.assertEqual(lines[2][2], lines[4][2])
        self.assertNotEqual(lines[2][2], lines[3][2])
        self.assertEqual(plot.compare(raw, raw)['max_delta'], 0)

    def test_equal_period_different_strokes_fail_comparison_even_if_each_file_is_valid(self):
        for dash, newer in [((6, 1, 1, 1), (5, -2, 1, -1)), ((3, 1.5), (2.5, -2))]:
            with self.subTest(dash=dash):
                raw = plot.dxf(sample((.43, dash)))
                name = next(dxf_pens(raw))[2]
                modified = revise(raw, 'LTYPE', name, 49, newer)
                self.assertEqual(sum(dash), sum(map(abs, newer)))
                self.assertEqual(next(dxf_pens(modified))[3], newer)
                self.assertEqual(plot.compare(raw), plot.compare(modified))
                with self.assertRaisesRegex(ValueError, '线型'):
                    plot.compare(raw, modified)

    def test_invalid_count_cycle_sum_or_sign_is_rejected(self):
        raw = plot.dxf(sample((.35, (2, 1))))
        name = next(dxf_pens(raw))[2]
        for tag, values in [(73, [1]), (40, [3.1]), (49, [-2, 1]), (74, [0, 1])]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                plot.compare(raw, revise(raw, 'LTYPE', name, tag, values))

    def test_polyline_dash_cannot_restart_at_bends(self):
        raw = plot.dxf(sample((.35, (6, 1, 1, 1))))
        rewritten = revise(raw, 'LWPOLYLINE', 'ROAD_AXIS', 70, [0])
        self.assertNotEqual(raw, rewritten)
        with self.assertRaises(ValueError):
            plot.compare(raw, rewritten)
        # Restarting a solid stroke has no visual effect.
        solid = plot.dxf(sample((.35, ())))
        self.assertEqual(plot.compare(solid, revise(solid, 'LWPOLYLINE', 'ROAD_AXIS', 70, [0]))['max_delta'], 0)

    def test_locked_paper_spacing_rejects_changed_model_viewport_or_entity_scale(self):
        raw = plot.dxf(sample((.35, (2, 1))))
        entity = b'  8\r\nROAD_AXIS\r\n100\r\nAcDbPolyline'
        for original, changed in [
                (b'$LTSCALE\r\n 40\r\n0.5\r\n', b'$LTSCALE\r\n 40\r\n1\r\n'),
                (b'$PSLTSCALE\r\n 70\r\n0\r\n', b'$PSLTSCALE\r\n 70\r\n1\r\n'),
                (entity, entity.replace(b'100\r\n', b' 48\r\n2\r\n100\r\n'))]:
            with self.subTest(source=original):
                self.assertEqual(raw.count(original), 1)
                rewritten = raw.replace(original, changed)
                self.assertEqual(list(dxf_pens(raw)), list(dxf_pens(rewritten)))
                with self.assertRaises(ValueError):
                    plot.compare(raw, rewritten)

    def test_pattern_budget_counts_distinct_drawn_cycles_only(self):
        pens = [(.35, (1+i/100, 2)) for i in range(513)]
        raw = plot.dxf(sample(*pens[:512], pens[0], (.35, (3, 1.5))))
        self.read_table(raw, 512)
        with self.assertRaises(ValueError):
            plot.dxf(sample(*pens))


class PenSummary(unittest.TestCase):
    def test_mixed_widths_are_rounded_individually_with_thinner_ties(self):
        pens = [(.43, (2, 1)), (.45, (2, 1)), (.19, (2, 1)), (.5, (2, 1)), (.35, (2, 1))]
        raw = plot.dxf(sample(*pens))
        self.assertEqual([w for _, w, _, _ in dxf_pens(raw)], [40, 40, 18, 50, 35])
        report = standards.review(sample(*pens))
        row = report['editable']['layers']['ROAD_AXIS']
        self.assertIsNone(row['paper']['width_mm'])
        self.assertIsNone(row['dxf']['width_mm'])
        self.assertEqual(row['mixed']['width_mm'], [.19, .35, .43])
        self.assertEqual(row['dxf_mixed']['width_mm'], [.18, .35, .40])
        self.assertEqual(row['dxf_delta'], ['width'])
        self.assertEqual(row['dxf']['dash_mm'], [2, 1])
        reverse = standards.review(sample(*reversed(pens)))['editable']['layers']['ROAD_AXIS']
        self.assertEqual(reverse, row)
        fact = width_fact(report)
        self.assertEqual(fact['state'], 'difference')
        for diff in ('0.19 → 0.18', '0.43 → 0.40', '0.45 → 0.40'):
            self.assertIn(diff, fact['value'])

    def test_mixed_paper_widths_can_have_a_single_dxf_width(self):
        page = sample((.4, (1, 2, 3)), (.43, (1, 2, 3)), (.45, (1, 2, 3)))
        row = standards.review(page)['editable']['layers']['ROAD_AXIS']
        self.assertEqual(row['mixed']['width_mm'], [.4, .43, .45])
        self.assertEqual(row['paper']['dash_mm'], [1, 2, 3])
        self.assertEqual(row['dxf'], dict(width_mm=.4, dash_mm=[1, 2, 3, 1, 2, 3]))
        self.assertNotIn('dxf_mixed', row)
        self.assertEqual(row['dxf_delta'], ['width'])


@unittest.skipUnless(find_spec('reportlab') and find_spec('pypdf'), 'PDF writer and reader')
class OutputPens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            plot._fonts()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from None
        cls.source = cad.pit_sheet(pit_model(), '合成露天', 'a'*64)

    def outputs(self, sheet, mono):
        raw = plot.dxf(sheet, mono)
        pdf = pdf_pens(sheet, mono)
        dxf = list(dxf_pens(raw))
        self.assertEqual([s[0] for s in dxf], [o['layer'] for o in strokes(sheet)])
        self.assertEqual([p[2] for p in pdf], line_colours(raw))
        self.assertEqual([signed_steps(p[1]) for p in pdf], [s[3] for s in dxf])
        self.assertEqual(plot.compare(raw, raw)['max_delta'], 0)
        return pdf, dxf

    def verify_axis(self, config, mono, main, sample_pen):
        page = ink.apply(self.source, config)
        report = standards.review(page, original=self.source, config=config, mono=mono)
        edit = report['editable']
        pdf, dxf = self.outputs(page, mono)
        entry, = [e for e in keys.entries(self.source) if e['key'] == 'ROAD_AXIS']
        mark, = entry['mark']
        for i, op in enumerate(page['ops']):
            if i != mark and op['layer'] != 'ROAD_AXIS':
                continue
            # Labels may be renamed and different legend samples share a DXF
            # layer. Resolve this particular stroke by its source position.
            j = sum(bool(o.get('color')) and o['type'] in ('path', 'circle') for o in page['ops'][:i])
            row = (edit['legend']['items'] if i == mark else edit['layers'])['ROAD_AXIS']
            width, weight, dash, colour = sample_pen if i == mark else main
            self.assertEqual(pdf[j], (width, dash, colour))
            self.assertEqual(dxf[j][:2], (op['layer'], weight))
            self.assertEqual(dxf[j][3], signed_steps(dash))
            if dash in STANDARD:
                self.assertEqual(dxf[j][2], STANDARD[dash])
            else:
                self.assertTrue(dxf[j][2].startswith('MIN-P-'))
            self.assertEqual(row['paper']['width_mm'], width)
            self.assertEqual(row['paper']['dash_mm'], list(dash))
            self.assertEqual(row['paper']['color'], colour)
            self.assertEqual(row['dxf'], dict(width_mm=weight/100, dash_mm=list(dash)))
            self.assertEqual(row.get('dxf_delta', []), ['width'] if weight/100 != width else [])
            self.assertEqual(row['original'], dict(width_mm=.43, dash_mm=[6, 1, 1, 1]))
            self.assertEqual(set(row['approximate']), {'width', 'dash'})
        return report

    def test_op01_original_road_ink_and_legend_keep_nonstandard_spacing(self):
        self.assertTrue(any(o['layer'] == 'ROAD_AXIS' for o in self.source['ops']))
        for mono in (False, True):
            expected = (.43, 40, (6, 1, 1, 1), '#161616' if mono else '#125a97')
            report = self.verify_axis({}, mono, expected, expected)
            self.assertEqual(width_fact(report)['state'], 'difference')
            self.assertEqual(report['editable']['layers']['ROAD_AXIS']['style'], {})
        records = dxf_records(plot.dxf(self.source))
        self.assertEqual(sum(r[0] == 'LTYPE' for r in records), 8)
        table, = [r for r in records if r[0] == 'TABLE' and r[2] == 'LTYPE']
        self.assertEqual(int(table[70]), 8)

    def test_layer_legend_and_linked_styles_use_the_final_pens_in_colour_and_grey(self):
        saved = deepcopy(self.source)
        layer = dict(color='#11508c', width=50, dash='dot')
        item = dict(color='#eecc99', width=70, dash='dash', label='环线')
        for mono in (False, True):
            primary = (.50, 50, (.5, 1.2), '#161616' if mono else layer['color'])
            swatch = (.70, 70, (3, 1.5), '#ababab' if mono else item['color'])
            self.verify_axis(dict(layers=dict(ROAD_AXIS=layer)), mono, primary, primary)
            for sync in (False, True):
                config = dict(layers=dict(ROAD_AXIS=layer), legend=dict(items=dict(ROAD_AXIS=dict(item, sync=sync))))
                report = self.verify_axis(config, mono, swatch if sync else primary, swatch)
                row = report['editable']['layers']['ROAD_AXIS']
                self.assertEqual(row['style'], layer)
                self.assertEqual(set(row.get('overrides', {})), set(layer) if sync else set())
        self.assertEqual(saved, self.source)

    def test_odd_pdf_pattern_round_trip_and_standard_road_summary(self):
        page = sample((.45, (1, 2, 3)))
        pdf, dxf = self.outputs(page, False)
        self.assertEqual(pdf, [(.45, (1, 2, 3), '#125a97')])
        self.assertEqual(dxf[0][1], 40)
        self.assertEqual(dxf[0][3], (1, -2, 3, -1, 2, -3))
        original = plan(road())
        row = width_fact(standards.review(original))
        self.assertEqual(row['state'], 'observed')
        self.assertIn('线宽相同', row['value'])
        self.assertNotIn('dxf_delta', standards.review(original)['editable']['layers']['ALIGNMENT'])


if __name__ == '__main__':
    unittest.main()
