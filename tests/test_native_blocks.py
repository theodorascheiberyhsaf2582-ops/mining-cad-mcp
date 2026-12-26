"""Synthetic BLK checks. Run with the portable runtime and -I -B -X utf8."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
for base in (ROOT, ROOT / "src"):
    scripts = base / "skills/3dmine-control/scripts"
    if (scripts / "native_blocks.py").is_file():
        sys.path.insert(0, str(scripts))
        break
import native_blocks as blk

HEADER = ("3DMine块体模型,旋转角度0.0000\n"
          " X,Y,Z,X长度,Y长度,Z长度,SLOT,MAT,CAT,DENS,ZN_2,\n")
# Unsorted, non-contiguous cells with fractional coordinates and variable grades.
ROWS = [
    "-0.25,-100.125,-12,1.25,2.5,0.125,15,2,6,2.749,0.0452,",
    "-10.25,-97.625,-12,1.25,2.5,0.125,3,1,4,2.749,48.3278123456789,",
    "-9,-95.125,-11.875,1.25,2.5,0.125,14,1,7,2.749,7.9956,",
    "-5.25,-97.625,-12.125,1.25,2.5,0.125,12,2,6,2.749,0.0001,",
]


class NativeBlocksTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "教学质心.txt"
        self.out = self.folder / "model.blk"
        self.save()

    def save(self, rows=ROWS, header=HEADER):
        self.source.write_text(header + "\n".join(rows) + "\n", encoding="gb18030")

    def test_geometry_and_physical_layout(self):
        rep = blk.build(self.source, self.out)
        self.assertEqual(rep, blk.verify(self.source, self.out))
        self.assertEqual(rep, json.loads(json.dumps(rep, allow_nan=False)))
        self.assertTrue(rep["ok"])
        self.assertFalse(rep["native_tested"])
        self.assertEqual((rep["count"], rep["matched"], rep["capacity"]), (4, 4, 81))
        self.assertEqual((rep["mode"], rep["path"]), ("subset", "model.blk"))
        self.assertEqual(rep["origin"], [-10.875, -101.375, -12.1875])
        self.assertEqual(rep["end"], [0.375, -93.875, -11.8125])
        self.assertEqual(rep["cell"], [1.25, 2.5, 0.125])
        self.assertEqual(rep["shape"], [9, 3, 3])
        self.assertEqual(rep["fields"], ["SLOT", "MAT", "CAT", "DENS", "ZN_2"])
        self.assertEqual(set(self.folder.iterdir()), {self.source, self.out})
        data = self.out.read_bytes()
        self.assertEqual((len(data), rep["bytes"]), (315, 315))
        self.assertEqual(rep["sha256"], sha256(data).hexdigest())
        self.assertEqual(rep["source_sha256"], sha256(self.source.read_bytes()).hexdigest())
        # Check actual byte offsets independently from the module's reader.
        self.assertEqual(data[:23], b"\x163DMine_Block_Model_2.0")
        self.assertEqual(struct.unpack_from("<ii", data, 23), (4, 4))
        self.assertEqual(struct.unpack_from("<9d", data, 31),
                         (-10.875, -101.375, -12.1875, 20, 40, 2, 20, 40, 2))
        self.assertEqual(data[103:112], bytes(9))
        self.assertEqual(struct.unpack_from("<I", data, 112), (5,))
        self.assertEqual(struct.unpack_from("<5pI4pI4pI5pI5pII", data, 116),
                         (b"SLOT", 1, b"MAT", 1, b"CAT", 1, b"DENS", 3, b"ZN_2", 3, 4))
        cells = list(struct.iter_unpack("<Qiiidd", data[163:-8]))
        self.assertEqual([r[0] for r in cells],
                         [0x1000024, 0x80002000044, 0x200001000004, 0x400000000024])
        self.assertEqual([r[1] for r in cells], [3, 14, 12, 15])
        self.assertEqual(cells[0][2:], (1, 4, 2.749, 48.3278123456789))
        self.assertEqual(data[-8:], bytes(8))

    def test_reorder_preserves_bytes_and_changed_source_fails(self):
        blk.build(self.source, self.out)
        self.save(ROWS[::-1])
        second = self.folder / "other.BLK"
        blk.build(self.source, second)
        self.assertEqual(second.read_bytes(), self.out.read_bytes())
        self.assertEqual(blk.verify(self.source, self.out)["matched"], 4)
        self.save([r.replace("48.3278123456789", "48.3278") for r in ROWS])
        with self.assertRaisesRegex(ValueError, "ZN_2"):
            blk.verify(self.source, self.out)

    def test_dimensions_and_other_grade_names(self):
        for n, grade in ((1, "U"), (2, "AL2O3"), (4, "GRADE_01"), (19, "AG"), (32, "V")):
            with self.subTest(n=n):
                rows = [f"{12345000 + i * 3}.12345,-8.25,0,3,0.005,5.125,{i+1},2,3,2.3,-1,"
                        for i in range(n)]
                self.save(rows, HEADER.replace("ZN_2", grade))
                path = self.folder / f"{n}.blk"
                rep = blk.build(self.source, path)
                self.assertEqual(rep, blk.verify(self.source, path))
                self.assertEqual(rep["shape"], [n, 1, 1])
                self.assertEqual((rep["mode"], rep["grade"], rep["matched"]), ("full", grade, n))
                self.assertEqual(struct.unpack_from("<i", path.read_bytes(), 23), (n.bit_length(),))
                self.assertEqual(struct.unpack_from("<d", path.read_bytes(), rep["bytes"]-16), (-1.0,))

    def test_reject_corruption_header_record_attributes_and_trailer(self):
        blk.build(self.source, self.out)
        original = self.out.read_bytes()
        samples = [original[:-1], original + b"\0", b"", original[:164]]
        for i in range(len(original)):
            damaged = bytearray(original)
            damaged[i] ^= 1
            samples.append(damaged)
        for i, data in enumerate(samples):
            with self.subTest(i=i):
                self.out.write_bytes(data)
                with self.assertRaises(ValueError):
                    blk.verify(self.source, self.out)

    def test_reject_unsupported_input_without_creating_output(self):
        for old, new in [
            ("角度0", "角度1"), ("ZN_2", "DENS"), ("ZN_2", "SLOT"), ("ZN_2", "X"),
            ("ZN_2", "ZN_2,MO"), ("ZN_2", "123"), ("ZN_2", "GRADE_012"),
            ("SLOT,MAT", "MAT,SLOT"), ("0.0452,", "0.0452"), ("0.0452", "nan"),
            ("0.0452", "4.0000000000000001"), ("0.0452", "1e500"),
            ("2.749", "0"), ("-0.25", "0.25"), ("-0.25", "700000"),
            ("-0.25", "-0.250001"), ("1.25", "1.2501"), ("1.25", "0"),
            ("1.25", "-1"), (",15,", ",14,"), (",15,", ",2147483648,"),
            (",15,", ",015,"), (",15,", ",15.0,"), (",15,", ",0,"),
        ]:
            with self.subTest(old=old, new=new):
                source = HEADER + "\n".join(ROWS)
                self.source.write_text(source.replace(old, new, 1), encoding="gb18030")
                with self.assertRaises(ValueError):
                    blk.build(self.source, self.out)
                self.assertFalse(self.out.exists())
        duplicate = ROWS[0].replace(",15,", ",800,")
        for rows in ([], [*ROWS, duplicate], [ROWS[0], ROWS[1].replace("1.25", "2.25")]):
            self.save(rows)
            with self.assertRaises(ValueError):
                blk.build(self.source, self.out)

    def test_no_overwrite_or_partial_file(self):
        with self.assertRaises(ValueError):
            blk.build(self.source, self.folder / "model.txt")
        with patch.object(blk, "_check", side_effect=ValueError("simulated readback failure")):
            with self.assertRaises(ValueError):
                blk.build(self.source, self.out)
        self.assertEqual(set(self.folder.iterdir()), {self.source})
        original = b"preserve"
        self.out.write_bytes(original)
        with self.assertRaises(FileExistsError):
            blk.build(self.source, self.out)
        self.assertEqual(self.out.read_bytes(), original)

    def test_changing_input_or_new_output_during_build(self):
        check = blk._check

        def replace_input(*args):
            report = check(*args)
            self.save(ROWS[1:])
            return report

        def claim_output(*args):
            report = check(*args)
            self.out.write_bytes(b"reserved")
            return report

        with patch.object(blk, "_check", side_effect=replace_input):
            with self.assertRaisesRegex(ValueError, "已改变"):
                blk.build(self.source, self.out)
        self.assertEqual(set(self.folder.iterdir()), {self.source})
        with patch.object(blk, "_check", side_effect=claim_output):
            with self.assertRaises(FileExistsError):
                blk.build(self.source, self.out)
        self.assertEqual(self.out.read_bytes(), b"reserved")
        self.assertEqual(set(self.folder.iterdir()), {self.source, self.out})

    def test_reject_link_metadata(self):
        # Simulate both Windows states even without permission to create links.
        lstat = Path.lstat
        for count, flags in ((2, 0), (1, 0x400)):
            def metadata(path):
                info = lstat(path)
                if path == self.source:
                    return Mock(st_mode=info.st_mode, st_nlink=count, st_file_attributes=flags)
                return info

            with patch.object(Path, "lstat", metadata), self.assertRaises(ValueError):
                blk.build(self.source, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
