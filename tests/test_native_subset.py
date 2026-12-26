"""Self-contained regular-grid selection checks for Python 3.14."""
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for base in (ROOT, ROOT / "src"):
    scripts = base / "skills/3dmine-control/scripts"
    if (scripts / "native_subset.py").is_file():
        sys.path.insert(0, str(scripts))
        break
import native_subset as sub


HEADER = ("3DMine块体模型,旋转角度0.0000\n"
          " X,Y,Z,X长度,Y长度,Z长度,SLOT,MAT,CAT,DENS,ZN_1,\n")
# Sparse, unsorted, signed values. The outermost cell alone must keep depth 4.
ROWS = [
    "-0.25,-95.125,-11.875,1.25,2.5,0.125,91,2,6,2.5,0.0452,",
    "-10.25,-100.125,-12.125,1.25,2.5,0.125,3,1,4,2.749,48.3278123456789,",
    "-9,-97.625,-12,1.25,2.5,0.125,14,3,6,2.749,7.9956,",
    "-5.25,-97.625,-12,1.25,2.5,0.125,42,2,4,2.749,0.0452,",
    "-1.5,-100.125,-11.875,1.25,2.5,0.125,173,3,8,2.749,-1,",
    "-6.5,-95.125,-12.125,1.25,2.5,0.125,99,2,8,2.749,-0,",
]


def records(data):
    # Fixed descriptor offsets for the independent ZN_1 fixture.
    return list(struct.iter_unpack("<Qiiidd", data[163:-8]))


class NativeSubsetTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "原始质心.txt"
        self.saved = self.folder / "另存.BLK"
        self.save()

    def save(self, rows=ROWS, header=HEADER):
        self.source.write_text(header + "\n".join(rows) + "\n", encoding="gb18030")

    def test_catalog_frequencies_ranges_and_limits(self):
        result = sub.catalog(self.source)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual((result["count"], result["grade"]), (6, "ZN_1"))
        self.assertEqual(result["source_sha256"], sha256(self.source.read_bytes()).hexdigest())
        a = result["attributes"]
        self.assertEqual(a["CAT"]["distinct"], 3)
        self.assertEqual(a["MAT"]["top"], [{"value": 2, "count": 3}, {"value": 3, "count": 2},
                                           {"value": 1, "count": 1}])
        self.assertEqual((a["Z"]["min"], a["Z"]["max"]), (-12.125, -11.875))
        self.assertEqual((a["ZN_1"]["min"], a["ZN_1"]["max"]), (-1, 48.3278123456789))
        self.assertFalse(a["ZN_1"]["truncated"])
        rows = [f"1,2,{i},1,1,1,{i},{i},{i},2.75,{i}," for i in range(1000, 0, -1)]
        self.save(rows, HEADER.replace("ZN_1", "AU"))
        a = sub.catalog(self.source)["attributes"]
        self.assertEqual(set(a), {"Z", "MAT", "CAT", "AU"})
        for group in a.values():
            self.assertEqual((group["distinct"], group["min"], group["max"]), (1000, 1, 1000))
            self.assertTrue(group["truncated"])
            self.assertEqual([item["value"] for item in group["top"]], list(range(1, 13)))
        self.assertEqual(set(self.folder.iterdir()), {self.source})

    def test_outer_cell_keeps_original_header_indexes_and_attributes(self):
        src = self.source.read_bytes()
        params = dict(material=2, category=[6], min_grade=0.0452, max_grade=0.0452,
                      min_z=-11.875, max_z=-11.875)
        data, r = sub.select(self.source, **params)
        self.assertEqual(set(self.folder.iterdir()), {self.source})
        self.assertEqual((r["source_count"], r["count"], r["matched"]), (6, 1, 1))
        self.assertEqual(r["shape"], [9, 3, 3])
        self.assertEqual(r["origin"], [-10.875, -101.375, -12.1875])
        self.assertEqual(r["cell"], [1.25, 2.5, 0.125])
        self.assertEqual(r["sha256"], sha256(data).hexdigest())
        self.assertEqual(r["source_sha256"], sha256(src).hexdigest())
        self.assertFalse(r["native_tested"] or r["provenance_verified"])
        self.assertEqual(r, json.loads(json.dumps(r, allow_nan=False)))
        self.assertEqual(struct.unpack_from("<ii9d", data, 23),
                         (4, 4, -10.875, -101.375, -12.1875, 20, 40, 2, 20, 40, 2))
        self.assertEqual(struct.unpack_from("<I", data, 159), (1,))
        self.assertEqual(records(data), [((8 << 43) | (2 << 24) | (2 << 5) | 4, 91, 2, 6, 2.5, 0.0452)])
        self.saved.write_bytes(data)
        with patch.object(sub.blk, "_write", side_effect=AssertionError("unexpected rewrite")):
            self.assertEqual(sub.verify_selected(self.source, self.saved, **params), r)
        self.assertEqual(self.source.read_bytes(), src)
        self.assertEqual(self.saved.read_bytes(), data)

    def test_list_union_intersection_and_order(self):
        params = dict(material=(3, 2), category=[6, 4], min_z=-12, max_grade=7.9956)
        data, r = sub.select(self.source, **params)
        self.assertEqual([row[1] for row in records(data)], [14, 42, 91])
        self.assertEqual(r["filters"], dict(material=[2, 3], category=[4, 6], min_z=-12, max_grade=7.9956))
        self.assertEqual(r["attributes"]["CAT"]["top"][0], dict(value=6, count=2))
        self.save(ROWS[::-1])
        self.assertEqual(sub.select(self.source, **r["filters"])[0], data)
        # Returning all cells with an explicit filter matches the regular BLK.
        sub.blk.build(self.source, self.saved)
        self.assertEqual(sub.select(self.source, material=[1, 2, 3])[0], self.saved.read_bytes())

    def test_grade_precision_negatives_and_signed_zero(self):
        x = 48.3278123456789
        self.assertEqual(records(sub.select(self.source, min_grade=x, max_grade=x)[0])[0][-1], x)
        with self.assertRaises(ValueError):
            sub.select(self.source, min_grade=math.nextafter(x, math.inf))
        data, _ = sub.select(self.source, max_grade=0)
        self.assertEqual([row[1] for row in records(data)], [99, 173])
        self.assertEqual(math.copysign(1, records(data)[0][-1]), -1)
        data, _ = sub.select(self.source, min_grade=0, max_grade=0)
        self.assertEqual([row[1] for row in records(data)], [99])
        self.saved.write_bytes(data[:-16] + bytes(16))
        with self.assertRaisesRegex(ValueError, "ZN_1"):
            sub.verify_selected(self.source, self.saved, min_grade=0, max_grade=0)

    def test_reject_invalid_missing_unknown_and_empty_conditions(self):
        bad = [{}, dict(material=None), dict(min_grade=2, max_grade=1), dict(min_z=-5, max_z=-8),
               dict(min_grade=50), dict(min_z=0), dict(material=1, category=8)]
        for k in ("material", "category"):
            bad.extend({k: value} for value in (0, -1, 2**31, 1.0, True, "", "1", [], (),
                                                {}, [1, 1], [True], [None], [2, 6, 200],
                                                list(range(1, sub.MAX_CODES + 2))))
        for k in ("min_grade", "max_grade", "min_z", "max_z"):
            bad.extend({k: value} for value in (True, "", "0", [], {}, math.nan, math.inf, -math.inf,
                                                1e61, 10**400))
        self.saved.write_bytes(sub.select(self.source, min_grade=-1)[0])
        for filters in bad:
            with self.subTest(filters=filters):
                with self.assertRaises(ValueError):
                    sub.select(self.source, **filters)
                with self.assertRaises(ValueError):
                    sub.verify_selected(self.source, self.saved, **filters)
        for k, value in (("material", [1, 123]), ("category", [8, 123])):
            with self.assertRaisesRegex(ValueError, "123"):
                sub.select(self.source, **{k: value})

    def test_invalid_unselected_source_rows_still_rejected(self):
        for old, new in (("91,", "99,"), ("2.5,0.0452", "2.5,"), ("2.5,0.0452", "2.5,nan"),
                         ("91,2,6", "91,,6"), ("91,2,6", "91,2,06"), ("-0.25", "-0.251"),
                         ("-0.25", "625000.0")):
            with self.subTest(new=new):
                self.save([ROWS[0].replace(old, new), *ROWS[1:]])
                with self.assertRaises(ValueError):
                    sub.catalog(self.source)
                with self.assertRaises(ValueError):
                    sub.select(self.source, material=1)
        self.save([])
        with self.assertRaises(ValueError):
            sub.catalog(self.source)

    def test_verify_rejects_different_cells_and_modified_bytes(self):
        data, r = sub.select(self.source, category=6)
        self.saved.write_bytes(data)
        with self.assertRaises(ValueError):
            sub.verify_selected(self.source, self.saved, category=8)
        with self.assertRaises(ValueError):
            sub.verify_selected(self.source, self.saved, material=2)
        for i in range(len(data)):
            with self.subTest(offset=i):
                damaged = bytearray(data)
                damaged[i] ^= 1
                self.saved.write_bytes(damaged)
                with self.assertRaises(ValueError):
                    sub.verify_selected(self.source, self.saved, **r["filters"])
        for damaged in (data[:-1], data + b"\0", b""):
            self.saved.write_bytes(damaged)
            with self.assertRaises(ValueError):
                sub.verify_selected(self.source, self.saved, category=6)

    def test_rejects_invalid_paths_and_mid_check_changes(self):
        for path in (None, "", self.folder, self.folder / "missing", self.folder / ".." / "fake"):
            with self.assertRaises(ValueError):
                sub.catalog(path)
            with self.assertRaises(ValueError):
                sub.verify_selected(self.source, path, material=2)
        data, _ = sub.select(self.source, material=2)
        self.saved.write_bytes(data)
        wrong = self.folder / "other.txt"
        wrong.write_bytes(data)
        with self.assertRaises(ValueError):
            sub.verify_selected(self.source, wrong, material=2)

        plain = sub.blk._plain
        seen = 0

        def changed_saved(path):
            nonlocal seen
            if path == self.saved:
                seen += 1
                if seen == 2:
                    path.write_bytes(data + b"!")
            plain(path)

        with patch.object(sub.blk, "_plain", changed_saved), self.assertRaisesRegex(ValueError, "已改变"):
            sub.verify_selected(self.source, self.saved, material=2)
        load = sub.blk._load

        def changed_source(path):
            grid = load(path)
            self.save(ROWS[1:])
            return grid

        with patch.object(sub.blk, "_load", changed_source), self.assertRaisesRegex(ValueError, "已改变"):
            sub.select(self.source, material=2)
        with patch.object(sub.blk, "_write", return_value=None), self.assertRaises(ValueError):
            sub.select(self.source, material=2)


if __name__ == "__main__":
    unittest.main()
