"""Tests for the pure teaching-model generator. No project files required."""
import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / 'skills/3dmine-control/scripts'))
import native_cab as cab
import native_geometry as ng

spec = importlib.util.spec_from_file_location('dual_terrain', ROOT / 'examples/dual/terrain.py')
terrain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(terrain)


class TeachingGeometry(unittest.TestCase):
    def test_formula_is_repeatable_and_in_memory(self):
        before = dict(os.environ), os.getcwd(), sys.path.copy()
        with patch('builtins.open', side_effect=AssertionError('unexpected file access')), \
             patch('io.open', side_effect=AssertionError('unexpected file access')):
            first = terrain.generate()
            second = terrain.generate()
        self.assertEqual(first, second)
        self.assertIsNot(first, second)
        self.assertEqual(before, (dict(os.environ), os.getcwd(), sys.path))
        # Compare exact bytes within one runtime. Different zlib implementations
        # may encode identical uncompressed geometry with different bitstreams.
        expected = {
            '地质': (9, 11, 3972, 10),
            '采场': (11, 8, 19296, 13),
            '道路': (4, 2, 1772, 6),
            '工业场地': (6, 0, 438, 6),
        }
        self.assertEqual(set(first), {f'{k}/青峰教学_{k}.3dp' for k in expected})
        for key, counts in expected.items():
            with self.subTest(module=key):
                data = first[f'{key}/青峰教学_{key}.3dp']
                self.assertIsInstance(data, bytes)
                items = cab.unpack(data)
                meshes = list(ng._read_meshes(items[cab.MESHES]))
                lines = list(ng._read_strings(items[cab.STRINGS])) if cab.STRINGS in items else []
                layers = {k for k, _, _ in meshes} | {k for k, _ in lines}
                self.assertTrue(all(k.startswith('教学_') for k in layers))
                self.assertEqual((len(meshes), len(lines), sum(len(t) for _, _, t in meshes), len(layers)), counts)
                for layer, points, triangles in meshes:
                    ng._mesh(layer, points, triangles)


if __name__ == '__main__':
    unittest.main()
