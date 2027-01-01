"""In-memory comparison against the reference fixtures and the workbench SVG."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET


HERE = Path(__file__).resolve().parent


def _module(name):
    spec = spec_from_file_location(name, HERE / (name + '.py'))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


models = _module('share_models')


class ShareModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Capture the actual fixture builder's inputs before its Node exchange.
        # Neither a workstation service nor an external renderer is needed.
        with models._kit() as kit:
            from test_cad_pick import render, picked
            import cad_keys
            cls.plot = kit.plot
            cls.keys = cad_keys
            cls.pages = {}
            cls.views = {}
            cls.index = json.loads((HERE / 'ai/index.json').read_text(encoding='utf-8'))
            cls.checks = {s: json.loads((HERE / 'ai/checks' / (s+'.json')).read_text(encoding='utf-8'))
                          for s in cls.index['sheets']}
            builder = _module('build')
            original_review = kit.review

            def capture(page):
                check = original_review(page)
                cls.pages[check['sheet']] = page
                return check

            with (patch.object(subprocess, 'Popen', side_effect=AssertionError('external program')),
                  patch.object(kit.store, 'service', side_effect=AssertionError('library service')),
                  patch.object(kit.store, '_folder', side_effect=AssertionError('user library'))):
                with (patch.object(kit, 'review', side_effect=capture),
                      patch.object(builder, 'exchange', side_effect=lambda scripts, node, docs: docs)):
                    cls.live = builder.fixture_checks(None, None)
                cls.data = models.build()
                for code, page in cls.pages.items():
                    for mono in (False, True):
                        view = render(page, mono=mono)
                        cls.views[code, mono] = ET.fromstring(view['svg']), picked(view)

    def test_index_edits_and_legend_bindings(self):
        self.assertEqual(len(self.data), 10)
        self.assertEqual(list(self.data), list(self.index['sheets']))
        self.assertEqual(set(self.data), self.pages.keys())
        for code, items in self.data.items():
            with self.subTest(code=code):
                page = self.pages[code]
                edit = self.checks[code]['editable']
                self.assertEqual(edit, self.live[code]['editable'])
                targets = {'', 'frame'} | {'layers/'+key for key in edit['layers']}
                targets.update('legend/'+key for key in edit['legend']['items'])
                if 'heading' in edit['legend']['fields']:
                    targets.add('legend')
                self.assertEqual({o['target'] for o in items}, targets)
                # The first P01 fill is reordered, so never use paint position
                # as the source index when checking a legend or a split item.
                by_slot = {}
                for (i, _), item in zip(self.plot._indexed_primitives(page, False), items, strict=True):
                    by_slot.setdefault(i, set()).add(item['target'])
                for e in self.keys.entries(page):
                    for i in (*e['mark'], e['text']):
                        self.assertEqual(by_slot[i], {'legend/'+e['key']})
        self.assertEqual(self.pages['RD-02']['code'], 'RD-02-0002')
        self.assertEqual(self.pages['REPORT']['code'], 'P01')
        self.assertNotIn('color', self.data['REPORT'][0])
        self.assertEqual(self.data['REPORT'][0]['target'], 'layers/STOPE')

    def assert_point(self, point, x, y):
        for v, expected, limit in zip(point, (x, y), (420, 297), strict=True):
            self.assertEqual(v, round(v, 3))
            self.assertTrue(0 <= v <= limit)
            self.assertAlmostEqual(v, float(expected), delta=.000500001)

    def assert_geometry(self, item, node):
        kind = item['type']
        self.assertEqual(kind, node.tag.split('}')[-1])
        if kind == 'text':
            self.assert_point([item['x'], item['y']], node.get('x'), node.get('y'))
            self.assertEqual(item['align'], node.get('text-anchor'))
            self.assertEqual(item['bold'], node.get('font-weight') == '700')
            self.assertAlmostEqual(item['size'], float(node.get('font-size')))
            if item['value'] != node.text:
                if re.fullmatch('[ac]{11}', node.text):
                    self.assertEqual(item['value'], '教学样例')
                else:
                    self.assertIn('coordinates.csv', node.text)
                    self.assertIn('虚构教学', item['value'])
                advance = self.plot.text_width(item['value'], item['size'], item['bold'])
            else:
                advance = float(node.get('textLength'))
            self.assertAlmostEqual(item['textLength'], advance, delta=.000500001)
        elif kind == 'circle':
            self.assert_point([item['x'], item['y']], node.get('cx'), node.get('cy'))
            self.assertAlmostEqual(item['radius'], float(node.get('r')))
        elif kind == 'path':
            d = node.get('d')
            self.assertEqual(item['closed'], d.endswith('Z'))
            coords = d.removeprefix('M').removesuffix('Z').split()
            for point, pair in zip(item['xy'], coords, strict=True):
                self.assert_point(point, *pair.split(','))
            dash = node.get('stroke-dasharray', '').split()
            for got, expected in zip(item.get('dash', []), dash, strict=True):
                self.assertAlmostEqual(got, float(expected))
        else:
            self.fail(kind)
        if node.get('stroke'):
            self.assertAlmostEqual(item['width'], float(node.get('stroke-width')))
        else:
            self.assertNotIn('width', item)

    def test_both_renderings_and_every_pick_target(self):
        for code, items in self.data.items():
            for mono in (False, True):
                svg, bindings = self.views[code, mono]
                self.assertEqual(svg.get('viewBox'), '0 0 420 297')
                self.assertEqual((svg.get('width'), svg.get('height')), ('420mm', '297mm'))
                self.assertEqual(svg[0].get('fill'), '#ffffff')
                for i, (item, node, binding) in enumerate(zip(items, svg[1:], bindings, strict=True)):
                    with self.subTest(code=code, mono=mono, number=i):
                        self.assert_geometry(item, node)
                        self.assertEqual(item['target'], '/'.join(filter(None, binding[:2])) if binding else '')
                        color = item.get('gray', item.get('color')) if mono else item.get('color')
                        fill = item.get('grayFill', item.get('fill')) if mono else item.get('fill')
                        if item['type'] == 'text':
                            self.assertEqual(node.get('fill'), color)
                        else:
                            self.assertEqual(node.get('stroke'), color)
                            self.assertEqual(node.get('fill'), fill or 'none')
                        for alias, original in (('gray', 'color'), ('grayFill', 'fill')):
                            if alias in item:
                                self.assertNotEqual(item[alias], item[original])

    def test_paint_fields_only_and_rebuild(self):
        data = json.dumps(self.data, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        self.assertEqual(json.loads(data), self.data)
        fields = {
            'text': {'x', 'y', 'value', 'align', 'bold', 'size', 'textLength'},
            'path': {'xy', 'closed', 'width', 'dash', 'fill', 'grayFill'},
            'circle': {'x', 'y', 'radius', 'symbol', 'width', 'fill', 'grayFill'},
        }
        for items in self.data.values():
            for item in items:
                self.assertLessEqual(set(item), fields[item['type']] | {'type', 'target', 'color', 'gray'})
                self.assertNotRegex(item.get('value', ''), r'(?i)[a-f0-9]{11,}|[:\\／]/|\\|\.(?:csv|json|dwg|pdf)')
        before = sys.path[:]
        self.assertEqual(models.build(), self.data)
        self.assertEqual(sys.path, before)

    def test_unknown_target_and_path_fail_closed(self):
        edit = self.checks['RD-02']['editable']
        for binding in [('layers', 'UNAVAILABLE', 'color'), ('legend', 'DESIGN_LINE', 'unknown'),
                        ('frame', 'TITLE', 'color')]:
            with self.assertRaises(ValueError):
                models._target(binding, edit)
        for value in [r'..\example\test.dwg', r'\\example.invalid\share\test.dwg', '/sample/page', 'https://example.invalid', 'b'*64]:
            with self.assertRaises(ValueError):
                models._caption(dict(layer='NOTES', value=value))


if __name__ == '__main__':
    unittest.main()
