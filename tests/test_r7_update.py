"""Upgrade isolated synthetic r6 installations. No installation, GUI or real project is needed."""
from contextlib import contextmanager
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
r6 = load(HERE / "test_r6_update.py")
put, snapshot, hashes = r6.put, r6.snapshot, r6.hashes
prepare = load(HERE.parent / "tools/prepare_r7.py")
b = prepare.build
VERSIONS = (b.r3.VERSION, b.r4.VERSION, b.previous.previous.VERSION, b.previous.VERSION, b.VERSION)
EDIT = {"examples/dual/start.py", "examples/dual/README.md", "启动双案例.cmd"} | {
    "skills/mining-cad/scripts/" + name for name in (
        "desk.js", "desk_api.py", "desk.css", "desk.html", "desk_view.js", "desk_navigation.py",
        "project_shelf.js", "project_shelf.css", "cad_sheet.js", "cad_sheet.py")
}


@contextmanager
def changed(path, data):
    old = path.read_bytes() if path.is_file() else None
    path.write_bytes(data)
    try:
        yield
    finally:
        if old is None:
            path.unlink()
        else:
            path.write_bytes(old)


@unittest.skipUnless(os.name == "nt", "Windows non-replacing file and directory operations")
class Upgrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One real pair of synthetic r5 -> r6 transactions; each case gets fresh copies.
        cls.prior = prior = r6.Upgrade()
        cls.addClassCleanup(prior.doCleanups)
        prior.setUp()
        cls.images, cls.old, cls.new = {}, prior.new, {}
        cls.delta = delta = {k: b"# r7\n" if k.endswith(".py") else b"/* r7 */" for k in EDIT}
        delta[b.API] = b"data['desk_patch']=VERSION+'-r7'\n"
        for name in b.LESSON:
            delta[name] = prior.changes[name].replace(b"-r6", b"-r7").replace(
                "依次完成 r3、r4、r5、r6 更新。".encode(), "依次完成 r3、r4、r5、r6、r7 更新。".encode())
        for edition, root in prior.prior.roots.items():
            prior.p.apply(root)
            cls.images[edition] = snapshot(root)
            old = json.loads(cls.old[edition])
            cls.new[edition] = b.encode(dict(old, patch=b.VERSION, files=old["files"] | hashes(delta)))
        release, _, names = prior.development_fixture()
        cls.release_bytes = release.read_bytes()
        cls.support = sorted([*names, "docs/r7.md"])
        cls.source_files = snapshot(prior.source) | delta | {"docs/r7.md": b"new notes"}
        # This module imports its own copies of earlier builders. Use the synthetic
        # r4 metadata and patch inputs, retaining both r5 and r6 replay functions.
        r5 = b.previous.previous
        cls.enterClassContext(patch.object(r5, "public_base", return_value=r6.b.previous.public_base(prior.source)))
        for module, key, value in (
                (r5, "R4", hashes(prior.prior.old)), (r5, "FILES", hashes(prior.prior.delta)),
                (b.previous, "R5", hashes(prior.prior.new)), (b.previous, "FILES", hashes(prior.changes)),
                (b, "R6", hashes(cls.old)), (b, "REVIEW_SHA", b.digest(prior.changes[b.REVIEW])),
                (b, "FILES", hashes(delta)), (b, "TARGETS", hashes(cls.new)),
                (r5.previous, "SUMS_SHA", b.digest(cls.source_files["SHA256SUMS.txt"])),
                (prepare, "EXTRA_NAMES_SHA", b.digest(b.encode(cls.support)))):
            cls.enterClassContext(patch.object(module, key, value))
        put(prior.source, delta | {"docs/r7.md": b"new notes"})
        cls.content = b.package(root=prior.source)

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.prior.prior.temp)))
        self.source, self.root = self.tmp / "source", self.tmp / "Portable"
        put(self.source, self.source_files)
        put(self.root, self.images["Portable"])
        with zipfile.ZipFile(io.BytesIO(self.content)) as z:
            z.extractall(self.tmp)
        self.folder = self.tmp / b.FOLDER
        self.p = load(self.folder / "apply_r7_update.py")

    def test_both_editions_replay_and_restore_through_r5(self):
        p = self.p
        for edition, before in self.images.items():
            root = self.tmp / edition
            if root != self.root:
                put(root, before)
            for ref in (root, root / b.MANIFEST, self.old[edition]):
                self.assertEqual(b.project_manifest(ref, root=self.source), self.new[edition])
            self.assertEqual(b.package(root, root=self.source), self.content)
            p.apply(root, dry_run=True)
            self.assertEqual(snapshot(root), before)
            p.apply(root)
            installed = snapshot(root)
            self.assertEqual(installed[b.MANIFEST], self.new[edition])
            self.assertEqual(snapshot(root / p.BACKUP), {k: before[k] for k in EDIT | {b.MANIFEST}})
            self.assertEqual(installed[b.REVIEW], before[b.REVIEW])
            self.assertEqual({k: installed[k] for k in EDIT}, self.delta)
            self.assertTrue(all(installed[k] == v for k, v in before.items() if k not in EDIT | {b.MANIFEST}))
            p.apply(root)
            p.apply(root, restore=True, dry_run=True)
            self.assertEqual(snapshot(root), installed)
            p.apply(root, restore=True)
            self.assertEqual({k: v for k, v in snapshot(root).items() if not k.startswith(p.BACKUP + "/")}, before)
            self.prior.p.apply(root, restore=True)
            self.assertEqual((root / b.MANIFEST).read_bytes(), self.prior.prior.new[edition])

    def test_only_existing_files_and_commands_are_distributed(self):
        self.assertEqual(b.NEW, set())
        self.assertEqual(set(b.FILES), EDIT)
        self.assertEqual(snapshot(self.folder / "payload"), self.delta)
        for edition in self.images:
            self.assertEqual(json.loads(self.old[edition])["files"].keys(), json.loads(self.new[edition])["files"].keys())
        files = snapshot(self.folder)
        self.assertEqual(set(files), {"payload/" + k for k in EDIT} |
                         {"使用说明.txt", "patch.json", "apply_r7_update.py", "Check.cmd",
                          "Update.cmd", "Check-Restore.cmd", "Restore.cmd"})
        for key in ("Check.cmd", "Update.cmd", "Check-Restore.cmd", "Restore.cmd"):
            self.assertIn(b"apply_r7_update.py", files[key])
        out = self.tmp / "bundle"
        self.assertEqual(b.publish(out, self.root, root=self.source).read_bytes(), self.content)
        for dest in (out, self.source / "other", self.root / "other"):
            with self.assertRaises(ValueError):
                b.publish(dest, self.root, root=self.source)
        self.assertEqual(snapshot(self.source), self.source_files)

    def test_missing_pins_corrupt_baselines_and_public_replay(self):
        self.assertEqual(b.public_base(self.source)[0], self.old["Portable"])
        for key, value in (("FILES", {}), ("TARGETS", {}), ("TARGETS", b.TARGETS | {"Portable": "0" * 64}),
                           ("FILES", b.FILES | {b.REVIEW: b.REVIEW_SHA})):
            with patch.object(b, key, value), self.assertRaises(ValueError):
                b.package(root=self.source)
        for ref in (self.prior.prior.new["Portable"], self.old["Portable"] + b" ", self.new["Portable"]):
            with self.assertRaises(ValueError):
                b.project_manifest(ref, root=self.source)
        for builder in (b.previous, b.previous.previous):
            with patch.dict(builder.FILES, {b.REVIEW: "0" * 64}), self.assertRaises(ValueError):
                b.public_base(self.source)

    def test_source_and_lesson_scope(self):
        old = self.images["Portable"]
        for key in (*b.LESSON, b.API, b.UI + "desk_view.js", b.UI + "desk_navigation.py"):
            with changed(self.source / key, old[key]), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        for key in b.LESSON:
            with changed(self.source / key, self.delta[key] + b" "), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        for key in (b.INSPECTOR, b.REVIEW, b.UI + "cad_pit_section.py", b.UI + "desk_view.js",
                    b.UI + "unexpected.js", "examples/dual/extra.txt"):
            with self.subTest(key=key), changed(self.source / key, b"/* edited */"), self.assertRaises(ValueError):
                b.package(root=self.source)
        with changed(self.root / b.REVIEW, b"edited"), self.assertRaises(ValueError):
            b.package(self.root, root=self.source)

    def test_conflicts_before_and_after_installation(self):
        p, root = self.p, self.root
        paths = (self.folder / "patch.json", self.folder / "payload" / b.API,
                 self.folder / "payload/extra.py", root / b.API, root / b.MANIFEST, root / b.REVIEW)
        for path in paths:
            with changed(path, b"bad"):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root)
                self.assertEqual(snapshot(root), before)
        p.apply(root)
        for path in (root / p.BACKUP / b.MANIFEST, root / p.BACKUP / b.API, root / b.API, root / p.JOURNAL):
            with changed(path, b"edited"):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root, restore=True)
                self.assertEqual(snapshot(root), before)
        p.apply(root, restore=True)
        with changed(root / p.BACKUP / b.API, b"conflict"):
            before = snapshot(root)
            with self.assertRaises(ValueError):
                p.apply(root)
            self.assertEqual(snapshot(root), before)

    def test_history_and_cross_version_locks(self):
        p, root = self.p, self.root
        for version in VERSIONS[:-1]:
            path = root / ("module-state-" + version + ".json")
            pending = b.encode(dict(json.loads(path.read_bytes()), state="restore"))
            with changed(path, pending):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root)
                self.assertEqual(snapshot(root), before)
        for version in VERSIONS:
            with p.exclusive(root, version):
                for dry in (True, False):
                    with self.assertRaises(ValueError):
                        p.apply(root, dry_run=dry)
        transaction = p.transaction

        def check(*args):
            for version in VERSIONS:
                with self.assertRaises(ValueError), p.exclusive(root, version):
                    self.fail("acquired a second lock")
            transaction(*args)

        with patch.object(p, "transaction", side_effect=check) as guarded:
            p.apply(root)
            p.apply(root, restore=True)
        self.assertEqual(guarded.call_count, 2)
        self.assertEqual(snapshot(root / p.BACKUP)[b.MANIFEST], self.old["Portable"])

    def test_manifest_write_failure_reverts_both_directions(self):
        p, root = self.p, self.root
        write = p.write

        def fail(path, *args):
            if path == root / b.MANIFEST:
                raise OSError("simulated write failure")
            write(path, *args)

        for restore in (False, True):
            before = snapshot(root)
            with patch.object(p, "write", side_effect=fail), self.assertRaises(OSError):
                p.apply(root, restore=restore)
            after = snapshot(root)
            if not restore:
                after = {k: v for k, v in after.items() if not k.startswith(p.BACKUP + "/")}
            self.assertEqual(after, before)
            p.apply(root, restore=restore)

    def test_interrupted_mixed_versions_resume_or_reverse(self):
        p, root = self.p, self.root
        old, new = self.old["Portable"], self.new["Portable"]
        p.apply(root)
        for intent, restore in (("apply", False), ("restore", True), ("apply", True), ("restore", False)):
            (root / b.MANIFEST).write_bytes(old if intent == "apply" else new)
            (root / p.JOURNAL).write_bytes(p.journal(old, new, intent))
            for i, key in enumerate(sorted(EDIT)):
                (root / key).write_bytes(self.delta[key] if i % 2 else self.images["Portable"][key])
            with changed(root / b.API, b"unexpected"):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root, restore=restore)
                self.assertEqual(snapshot(root), before)
            p.apply(root, restore=restore)
            self.assertEqual((root / b.MANIFEST).read_bytes(), old if restore else new)
            self.assertEqual((root / p.JOURNAL).exists(), not restore)

    def test_prepare_preserves_clean_source_and_maps_unchanged_review(self):
        release = self.tmp / "original.zip"
        release.write_bytes(self.release_bytes)
        out = self.source / "dist" / "kit"
        self.assertEqual(prepare.prepare(release, out, root=self.source), out)
        result = snapshot(out)
        self.assertEqual(result[b.MANIFEST], self.new["Portable"])
        self.assertEqual(result[b.REVIEW], self.prior.changes[b.REVIEW])
        self.assertEqual(result[b.r3.EXE], b"r3 desktop")
        self.assertEqual(set(result), set(json.loads(self.new["Portable"])["files"]) | set(self.support) |
                         {b.MANIFEST, "SHA256SUMS.txt", b.r3.FILE, b.r4.FILE})
        self.assertEqual({k: v for k, v in snapshot(self.source).items() if not k.startswith("dist/")},
                         self.source_files)
        with self.assertRaises(ValueError):
            prepare.prepare(release, out, root=self.source)
        self.assertEqual(snapshot(out), result)

    def test_prepare_failure_does_not_publish_partial_tree(self):
        release, out = self.tmp / "original.zip", self.tmp / "kit"
        release.write_bytes(self.release_bytes)
        for path in (release, self.source / b.INSPECTOR, self.source / "tests/test_unknown.py",
                     self.source / "SHA256SUMS.txt"):
            with changed(path, b"bad"), self.assertRaises(ValueError):
                prepare.prepare(release, out, root=self.source)
            self.assertFalse(out.exists())
            self.assertFalse(list(self.tmp.glob(".prepare-r7-*")))


if __name__ == "__main__":
    unittest.main()
