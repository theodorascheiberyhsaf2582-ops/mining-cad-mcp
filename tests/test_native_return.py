"""Synthetic flat H-like CABs. No application, template or external extractor."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = next((d for d in (ROOT/"skills/3dmine-control/scripts", ROOT/"src/skills/3dmine-control/scripts")
                if (d/"native_return.py").is_file()), None)
if SCRIPTS is not None:
    sys.path.insert(0, str(SCRIPTS))

import native_cab as cab
import native_geometry as geom
from native_return import compare_project


def block(raw, previous, declared=None):
    compressor = zlib.compressobj(6, wbits=-15, zdict=previous)
    body = b"CK"+compressor.compress(raw)+compressor.flush()
    values = struct.pack("<HH", len(body), declared if declared is not None else len(raw)) + body
    checksum = 0
    for i in range(0, len(values), 4):
        chunk = values[i:i+4]
        checksum ^= int.from_bytes(chunk, "little" if len(chunk) == 4 else "big")
    return struct.pack("<I", checksum)+values


def archive(folders):
    """Independent fixture with H-style timestamps, flags, checksums, dictionaries."""
    records = bytearray()
    streams = []
    count = 0
    for folder_id, entries in enumerate(folders):
        stream = bytearray()
        for name, data, codec in entries:
            attr = 0x1a0 if codec == "utf8" else 0x120
            records += struct.pack("<IIHHHH", len(data), len(stream), folder_id, 19000, 60, attr)
            records += name.encode(codec)+b"\0"
            stream.extend(data)
            count += 1
        streams.append(bytes(stream))
    at = 36+8*len(folders)
    directory, blocks = bytearray(), bytearray()
    for stream in streams:
        directory += struct.pack("<IHH", at+len(records)+len(blocks), (len(stream)+32767)//32768, 1)
        for i in range(0, len(stream), 32768):
            blocks += block(stream[i:i+32768], stream[max(0, i-32768):i])
    size = at+len(records)+len(blocks)
    return struct.pack("<4sIIIIIBBHHHHH", b"MSCF", 0, size, 0, at, 0, 3, 1,
                       len(folders), count, 0, 0, 0)+directory+records+blocks


class ProjectReturn(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder/"case.dxf"
        self.project = self.folder/"return.3dp"
        self.source.write_text("0\nSECTION\n2\nENTITIES\n" +
                               "".join(f"0\nPOINT\n8\n点\n10\n{i}\n20\n0\n30\n13.123452\n" for i in range(800))
                               + "0\n3DFACE\n8\n面\n10\n0\n20\n0\n11\n2\n21\n0\n12\n1\n22\n1\n"
                                 "0\nENDSEC\n0\nEOF\n", encoding="utf8", newline="\n")
        self.raw = geom._render(geom._source(self.source)[1])[cab.PROJECT]
        members = cab.unpack(self.raw)
        self.cfg = (cab.CONFIG, members[cab.CONFIG], "gbk")
        self.lines = ("点线.3ds", members[cab.STRINGS].replace(b"13.123452", b"13.12345"), "utf8")
        self.mesh = ("三角网.3dm", members[cab.MESHES], "gbk")
        self.folders = [[self.cfg, self.lines], [self.mesh]]

    def test_multifolder_dictionary_and_read_only(self):
        raw = archive(self.folders)
        first = struct.unpack_from("<I", raw, 36)[0]
        second = first+8+struct.unpack_from("<H", raw, first+4)[0]
        size = struct.unpack_from("<H", raw, second+4)[0]
        with self.assertRaises(zlib.error):
            zlib.decompress(raw[second+10:second+8+size], -15)  # requires dictionary
        self.project.write_bytes(raw)
        before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.folder.iterdir()}
        result = compare_project(self.source, self.project)
        self.assertTrue(result["ok"])
        self.assertFalse(result["writer_match"])
        self.assertFalse(result["provenance_verified"])
        self.assertEqual((result["folders"], result["members"], result["points"], result["faces"]),
                         (2, 3, 800, 1))
        self.assertAlmostEqual(result["max_coordinate_delta"], .000002)
        self.assertEqual(before, {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.folder.iterdir()})

    def test_writer_is_not_proof(self):
        self.project.write_bytes(self.raw)
        result = compare_project(self.source, self.project)
        self.assertTrue(result["ok"])
        self.assertTrue(result["writer_match"])
        self.assertFalse(result["provenance_verified"])

    def rejected(self, raw):
        self.project.write_bytes(raw)
        with self.assertRaises(ValueError):
            compare_project(self.source, self.project)

    def test_reject_unknown_and_nonflat_members(self):
        for name in ("../a.3ds", "dir\\a.3ds", "C:a.3ds", "dir/a.3ds", "aux.3ds", "notes.txt",
                     "file.3ds:fork.3ds", "other.blk", "file.3ds ", "file.3ds.exe"):
            with self.subTest(name=name):
                self.rejected(archive([[self.cfg, (name, self.lines[1], "utf8"), self.mesh]]))
        self.rejected(archive([[self.cfg, self.lines, self.mesh, ("3DMine_Config.dat", self.cfg[1], "gbk")]]))

    def test_malformed_layout_and_limit(self):
        raw = archive(self.folders)
        first = struct.unpack_from("<I", raw, 36)[0]
        for off, data in ((30, b"\x01"), (36, b"\0"*4), (42, b"\x02"),
                          (52, struct.pack("<I", 64*1024**2+1)), (56, b"\x01"),
                          (first, b"\x46\x49\x4c\x45"), (first+6, b"\x01\0")):
            with self.subTest(offset=off):
                self.rejected(raw[:off]+data+raw[off+len(data):])
        self.rejected(raw[:-1])
        self.rejected(raw+b"junk")
        self.rejected(archive([[self.lines, self.mesh]]))
        self.rejected(archive([[self.cfg, self.lines]]))
        self.rejected(archive([[self.cfg, self.mesh]]))

    def test_invalid_view_and_geometry_in_valid_cab(self):
        for cfg in (self.cfg[1][:-1], b"\0"*93, struct.pack("<f", float("nan")) + self.cfg[1][4:]):
            self.rejected(archive([[(cab.CONFIG, cfg, "gbk"), self.lines, self.mesh]]))
        changed = self.lines[1].replace(b"13.12345", b"13.12344", 1)
        self.rejected(archive([[self.cfg, ("s.3ds", changed, "gbk"), self.mesh]]))
        bad_mesh = self.mesh[1][:-8]+struct.pack("<I", 7)+self.mesh[1][-4:]
        self.rejected(archive([[self.cfg, self.lines, ("t.3dm", bad_mesh, "gbk")]]))

    def test_oversized_deflated_data(self):
        # One forged block reports its expected short size, with extra compressed data.
        short = archive([[self.cfg, self.mesh]])
        off = struct.unpack_from("<I", short, 36)[0]
        payload = self.cfg[1]+self.mesh[1]
        altered = bytearray(short[:off]+block(payload+b"x"*100_000, b"", len(payload)))
        struct.pack_into("<I", altered, 8, len(altered))
        self.project.write_bytes(altered)
        with self.assertRaisesRegex(ValueError, '解压边界'):
            compare_project(self.source, self.project)


if __name__ == "__main__":
    unittest.main()
