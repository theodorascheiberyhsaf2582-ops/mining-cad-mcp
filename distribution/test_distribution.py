"""Synthetic, local tests. No native applications, real package, or existing workspace."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

HERE = Path(__file__).absolute().parent
spec = importlib.util.spec_from_file_location("distribution_build", HERE / "build.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
v = b.v


def encoded(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()


def fake_lesson(work):
    """Mirror only the shape of the fictional example tree."""
    b.put(work / v.MARKER, encoded(v.WANTED))
    b.put(work / v.GROUP, encoded(v.QUICK))
    for directory in v.EMPTY:
        (work / directory.removeprefix(v.WORK + "/")).mkdir(parents=True)
    pit = work / "全矿项目" / v.PIT
    for key in ("项目入口.json", "教学示例.json", "读图练习.txt"):
        b.put(pit / key, b"{}")
    for layer in ("地质", "采场", "道路", "工业场地"):
        b.put(pit / layer / "模块.json", b"{}")
        b.put(pit / layer / ("青峰教学_" + layer + ".3dp"), b"example")
    for session, pin in v.SESSIONS.items():
        root = work / "实时联用" / session
        b.put(root / "lock.dat", b"1")
        b.put(root / "来源/basis.json", b"{}")
        for ext in ("3dp", "3ds"):
            b.put(root / "工作副本" / ("geometry." + ext), b"{}")
        assets = {"model.json", "shared/source.dxf", "shared/assembly/assembly-commands.json",
                  "shared/assembly/assembly.json", "shared/mine/geometry.3dp", "shared/mine/geometry.3dm",
                  "shared/mine/geometry.3ds", "shared/mine/manifest.json", "ventsim/model/network.json",
                  "ventsim/model/summary.json"}
        if session != v.PHYSICAL:
            assets.update({"ventsim/model/flows.csv", "ventsim/model/independent.json"})
        entry = dict(no=1, source="open", key="v000001-abcdef012345", fields={"edge:88:width": {"after": 5.6}})
        folder = root / "版本" / entry["key"]
        for key in assets:
            b.put(folder / key, b"{}")
        seed = v.canonical({"basis.json": v.digest(b"{}")})
        receipt = dict(parent=None, seed=seed, entry=entry, files={k: v.digest(b"{}") for k in assets})
        b.put(folder / "回执.json", encoded(receipt))
        head = dict(schema="mine-sync/1", session=session, teaching=True, kind="network",
                    source_sha256=pin, history=[dict(entry, sha256=v.canonical(receipt))], seed=seed)
        b.put(root / "会话.json", encoded(head))


class Distribution(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory(prefix=".case-", dir=HERE)))
        self.enterContext(patch.object(tempfile, "tempdir", str(self.directory)))
        self.release = self.directory / "base.zip"
        self.out = self.directory / "output"
        self.source = self.directory / "source"
        self.source.mkdir()
        b.put(self.release, b"fake")
        self.program = {k: k.encode() for k in (v.PY, "矿山模型工作台.exe", "启动双案例.cmd",
                                               "examples/dual/start.py", v.REVIEW)}
        files = {k: v.digest(value) for k, value in self.program.items()}
        self.raw = encoded(dict(id="3dmine-control", version=v.BASE, patch=v.VERSION, files=files))
        self.enterContext(patch.object(v, "MANIFEST_SHA", v.digest(self.raw)))
        self.enterContext(patch.object(v, "REVIEW_SHA", files[v.REVIEW]))
        self.enterContext(patch.object(v, "BASIS", {pin: v.canonical({}) for pin in v.SESSIONS.values()}))
        self.enterContext(patch.object(b, "ROOT", self.source))
        module = SimpleNamespace(build=SimpleNamespace(TARGETS={"Portable": v.MANIFEST_SHA}, REVIEW_SHA=v.REVIEW_SHA),
                                 prepare=self.prepare)
        self.enterContext(patch.object(b, "load", return_value=module))
        self.enterContext(patch.object(b, "worker", side_effect=self.worker))

    def prepare(self, release, kit):
        self.assertEqual(release.read_bytes(), b"fake")
        b.put(kit / "checksums.json", self.raw)
        for k, data in self.program.items():
            b.put(kit / k, data)
        # None of these untracked developer materials may enter a delivery.
        for extra in ("tools/other.py", "private.3dp", "updates/old.zip", "双案例工作区/old.txt"):
            b.put(kit / extra, b"never copy")
        return kit

    def worker(self, job, root, sandbox):
        self.assertTrue(root.is_relative_to(self.directory))
        self.assertFalse((root / v.APP / "private.3dp").exists())
        if job == "create":
            self.assertFalse((root / v.WORK).exists())
            fake_lesson(root / v.WORK)
        else:
            self.assertEqual(job, "check")
            self.assertTrue((root / v.INDEX).is_file())

    def test_synthetic_round_trip_and_no_untracked_files(self):
        if os.name != "nt":
            self.skipTest("Windows directory commit")
        path, stamp = b.build(self.release, self.out)
        self.assertEqual(v.verify(path, stamp), (stamp, len(self.program) + 65 + 4, 4))
        self.assertEqual(v.verify(path), v.verify(path, stamp))
        with zipfile.ZipFile(path) as z:
            self.assertFalse(any(b"never copy" in z.read(m) for m in z.namelist()))
        self.assertEqual(set(self.out.iterdir()), {path, self.out / (v.ARCHIVE + ".sha256.txt")})
        with self.assertRaises(ValueError):
            b.build(self.release, self.out)
        self.assertEqual(v.verify(path)[0], stamp)
        with self.assertRaises(ValueError):
            v.verify(path, "0" * 64)

    @unittest.skipUnless(os.name == "nt", "Windows directory commit")
    def test_custom_short_scratch_only_removes_generated_tree(self):
        scratch = self.directory / "短路径"
        scratch.mkdir()
        marker = scratch / "保留.txt"
        b.put(marker, b"keep")
        with patch.object(tempfile, "tempdir", str(self.source)):
            path, stamp = b.build(self.release, self.out, scratch)
        self.assertEqual(v.verify(path)[0], stamp)
        self.assertEqual(list(scratch.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertEqual(list(self.source.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Windows directory commit")
    def test_scratch_must_be_existing_directory_outside_source(self):
        for target in (self.source, self.release, self.directory / "absent"):
            with self.assertRaises(ValueError):
                b.build(self.release, self.out, target)
        self.assertFalse(self.out.exists())
        self.assertFalse((self.directory / "absent").exists())

    def test_windows_member_names(self):
        for bad in ("", "a/../b", "a//b", "/root", "a\\b", "CON.txt", "file:stream", "D:/a",
                    "a/./b", "x/prn", "end.", "end ", "bad\0path", "lpt1.json", "com¹.log"):
            with self.subTest(key=bad), self.assertRaises(ValueError):
                v.valid(bad)
        member = zipfile.ZipInfo(v.PREFIX + "link")
        member.external_attr = 0o120777 << 16
        with self.assertRaises(ValueError):
            v.check_member(member)
        member.external_attr = 0x20
        member.file_size = v.MAX_FILE + 1
        with self.assertRaises(ValueError):
            v.check_member(member)

    def test_unlisted_workspace_file_or_empty_folder(self):
        root = self.directory / "test"
        b.copy_program(self.prepare(self.release, self.directory / "kit"), root)
        fake_lesson(root / v.WORK)
        for key, data in v.guides().items():
            b.put(root / key, data)
        work = root / v.WORK
        for name in ("教学设置/个人设置.json", "全矿项目/" + v.PIT + "/other.3dp",
                     "实时联用/" + v.WEST + "/工作副本/unknown.txt"):
            b.put(work / name, b"secret")
            with self.assertRaises(ValueError):
                b.pack(root, self.out, ())
            (work / name).unlink()
        (work / "other").mkdir()
        with self.assertRaises(ValueError):
            b.pack(root, self.out, ())
        self.assertFalse(self.out.exists())

    def test_initial_state_and_receipts(self):
        root = self.directory / "test"
        fake_lesson(root / v.WORK)
        get = lambda k: v.read(root / k)
        self.assertEqual(len(v.lesson_files(get)), 65)
        for name in ("会话.json", "来源/basis.json", "lock.dat", "工作副本/geometry.3ds",
                     "版本/v000001-abcdef012345/model.json"):
            path = root / v.WORK / "实时联用" / v.WEST / name
            raw = path.read_bytes()
            if name == "会话.json":
                obj = json.loads(raw)
                obj["history"] *= 2
                path.write_bytes(encoded(obj))
            else:
                path.write_bytes(raw + b"!")
            with self.assertRaises(ValueError):
                v.lesson_files(get)
            path.write_bytes(raw)

    def test_reject_manifest_and_source_changes(self):
        kit = self.prepare(self.release, self.directory / "kit")
        for name in ("checksums.json", v.REVIEW):
            f = kit / name
            data = f.read_bytes()
            f.write_bytes(data + b" ")
            with self.assertRaises(ValueError):
                b.copy_program(kit, self.directory / ("new" + f.name))
            f.write_bytes(data)

    def test_bad_local_identifiers(self):
        with self.assertRaises(ValueError):
            b.screen("temporary_marker".encode("utf-16-le"), (b"t\0e\0m\0p\0",), False)
        with self.assertRaises(ValueError):
            b.screen(b"x:/example", (), True)

    @unittest.skipUnless(os.name == "nt", "Windows directory commit")
    def test_unsafe_or_existing_output(self):
        for target in (self.source / "other", self.source / "dist/nested/new", self.source, self.release):
            with self.assertRaises(ValueError):
                b.build(self.release, target)
        self.assertEqual(list(self.source.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Windows directory commit")
    def test_no_partial_delivery_after_worker_failure_or_modification(self):
        def modified(job, root, sandbox):
            self.worker(job, root, sandbox)
            if job == "check":
                b.put(root / "unexpected", b"change")
        for callback, problem in ((RuntimeError("simulated"), RuntimeError), (modified, ValueError)):
            with patch.object(b, "worker", side_effect=callback), self.assertRaises(problem):
                b.build(self.release, self.out)
            self.assertEqual(set(self.directory.iterdir()), {self.release, self.source})

    @unittest.skipUnless(os.name == "nt", "Windows directory commit")
    def test_rehashed_invalid_archives(self):
        path, _ = b.build(self.release, self.out)
        with zipfile.ZipFile(path) as z:
            entries = {name: z.read(name) for name in z.namelist()}
        for number, bad in enumerate(("UNKNOWN", "bad/../evil/", "程序/双案例工作区/教学设置/extra",
                                      "程序/CHECKSUMS.JSON", v.MANIFEST, "使用说明.txt")):
            changed = self.directory / (str(number) + ".zip")
            with zipfile.ZipFile(changed, "w") as z:
                for name, data in (entries | {v.PREFIX + bad: b"changed"}).items():
                    z.writestr(name, data)
            with self.assertRaises(ValueError):
                v.verify(changed, v.digest(changed.read_bytes()))


if __name__ == "__main__":
    unittest.main()
