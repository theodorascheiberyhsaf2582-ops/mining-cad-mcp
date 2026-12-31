"""Exercise the r5 and r6 installers together on disposable, synthetic Windows kits."""
import importlib.util
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
legacy = load(HERE / "test_r5_update.py")
put, snapshot, hashes = legacy.put, legacy.snapshot, legacy.hashes
prepare = load(HERE.parent / "tools/prepare_r6.py")
b = prepare.build


@unittest.skipUnless(os.name == "nt", "Windows file and directory transactions")
class Upgrade(unittest.TestCase):
    def setUp(self):
        # Build and install the synthetic r5 package so its actual journal,
        # backup and old review page are available to the next updater.
        self.prior = prior = legacy.Upgrade()
        self.addCleanup(prior.doCleanups)
        prior.setUp()
        self.source, self.root = prior.source, prior.root
        self.enterContext(patch.object(b.previous, "R4", hashes(prior.old)))
        self.enterContext(patch.object(b.previous, "FILES", hashes(prior.delta)))
        self.enterContext(patch.object(b, "R5", hashes(prior.new)))
        self.changes = {key: b"# current\n" for key in b.MUST}
        self.changes[b.API] = b"data['desk_patch']=VERSION+'-r6'\n"
        self.changes[b.REVIEW] = b"<!doctype html><title>ZIP review</title>"
        for key in b.LESSON:
            self.changes[key] = prior.delta[key].replace(b"-r5", b"-r6").replace(
                "依次完成 r3、r4、r5 更新。".encode(), "依次完成 r3、r4、r5、r6 更新。".encode())
        self.new = {}
        for edition, root in prior.roots.items():
            prior.p.apply(root)
            put(root, {"个人工程/空白标记.txt": b""})
            old = json.loads(prior.new[edition])
            self.new[edition] = b.encode(dict(old, patch=b.VERSION, files=old["files"] | hashes(self.changes)))
        self.enterContext(patch.object(b, "REVIEW_SHA", b.digest(self.changes[b.REVIEW])))
        self.enterContext(patch.object(b, "FILES", hashes(self.changes)))
        self.enterContext(patch.object(b, "TARGETS", hashes(self.new)))
        put(self.source, {b.INSPECTOR if k == b.REVIEW else k: v for k, v in self.changes.items()})
        put(self.source, {"docs/r6.md": b"current"})
        self.content = b.package(self.root, root=self.source)
        with zipfile.ZipFile(io.BytesIO(self.content)) as z:
            z.extractall(prior.temp / "local")
        self.folder = prior.temp / "local" / b.FOLDER
        self.p = load(self.folder / "apply_r6_update.py")

    def test_replay_and_restore_both_editions(self):
        p = self.p
        for edition, root in self.prior.roots.items():
            before = snapshot(root)
            for source in (root, root / b.MANIFEST, self.prior.new[edition]):
                self.assertEqual(b.project_manifest(source, root=self.source), self.new[edition])
            self.assertEqual(b.package(root, root=self.source), self.content)
            p.apply(root, dry_run=True)
            self.assertEqual(snapshot(root), before)
            p.apply(root)
            after = snapshot(root)
            self.assertEqual(after[b.MANIFEST], self.new[edition])
            self.assertEqual(after[b.REVIEW], self.changes[b.REVIEW])
            self.assertEqual(after[p.BACKUP + "/" + b.REVIEW], before[b.REVIEW])
            for key in b.NEW:
                self.assertEqual(after[key], self.changes[key])
                self.assertNotIn(p.BACKUP + "/" + key, after)
            p.apply(root)
            p.apply(root, restore=True, dry_run=True)
            self.assertEqual(snapshot(root), after)
            p.apply(root, restore=True)
            self.assertEqual({k: v for k, v in snapshot(root).items() if not k.startswith(p.BACKUP + "/")}, before)
            self.prior.p.apply(root, restore=True)
            self.assertEqual((root / b.MANIFEST).read_bytes(), self.prior.old[edition])

    def test_delta_and_output_scope(self):
        self.assertEqual(snapshot(self.folder / "payload"), self.changes)
        self.assertEqual(set(snapshot(self.folder)), {"Check.cmd", "Update.cmd", "Restore.cmd",
                         "Check-Restore.cmd", "使用说明.txt", "patch.json", "apply_r6_update.py"} |
                         {"payload/" + k for k in self.changes})
        self.assertEqual(json.loads((self.folder / "patch.json").read_bytes()),
                         dict(version=b.VERSION, files=hashes(self.changes), targets=hashes(self.new)))
        out = self.prior.temp / "release"
        before = snapshot(self.source)
        self.assertEqual(b.publish(out, self.root, root=self.source).read_bytes(), self.content)
        for path in (out, self.root / "unexpected", self.source / "unexpected"):
            with self.assertRaises(ValueError):
                b.publish(path, self.root, root=self.source)
        self.assertEqual(snapshot(self.source), before)

    def test_missing_or_changed_pins_and_source_rejected(self):
        for field, value in (("REVIEW_SHA", ""), ("TARGETS", {}), ("FILES", {}),
                             ("TARGETS", b.TARGETS | {"Complete": ""})):
            with patch.object(b, field, value), self.assertRaises(ValueError):
                b.package(self.root, root=self.source)
        for source in (self.prior.old["Portable"], self.prior.new["Portable"] + b" "):
            with self.assertRaises(ValueError):
                b.project_manifest(source, root=self.source)
        for path in [self.root / b.REVIEW, self.source / b.REVIEW,
                     self.source / (b.UI + "unregistered.py"), self.source / (b.UI + "unchanged.css"),
                     *(self.source / k for k in (b.INSPECTOR, b.API, *b.NEW, *b.LESSON))]:
            old = path.read_bytes() if path.is_file() else None
            path.write_bytes((old or b"") + b" ")
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                b.package(self.root, root=self.source)
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)

    def test_linked_source_is_not_used(self):
        original = Path.lstat

        def linked(path):
            info = original(path)
            if path != self.source / b.INSPECTOR:
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_size=info.st_size,
                                   st_file_attributes=info.st_file_attributes, st_nlink=2)

        with patch.object(Path, "lstat", linked), self.assertRaises(ValueError):
            b.package(self.root, root=self.source)

    def test_cross_version_history_and_locks(self):
        p, root = self.p, self.root
        versions = (b.r3.VERSION, b.r4.VERSION, b.previous.VERSION, b.VERSION)
        for version in versions[:-1]:
            path = root / ("module-state-" + version + ".json")
            raw = path.read_bytes()
            path.write_bytes(b.encode(dict(json.loads(raw), state="apply")))
            before = snapshot(root)
            with self.assertRaises(ValueError):
                p.apply(root)
            self.assertEqual(snapshot(root), before)
            path.write_bytes(raw)
        for version in versions:
            with p.exclusive(root, version):
                for dry in (True, False):
                    with self.assertRaises(ValueError):
                        p.apply(root, dry_run=dry)
        transaction = p.transaction

        def locked(*args):
            for version in versions:
                with self.assertRaises(ValueError), p.exclusive(root, version):
                    self.fail("acquired a second lock")
            transaction(*args)

        with patch.object(p, "transaction", side_effect=locked) as check:
            p.apply(root)
            p.apply(root, restore=True)
        self.assertEqual(check.call_count, 2)

    def test_payload_conflicts_and_backup_corruption(self):
        p, root = self.p, self.root
        for restore in (False, True):
            for path in ([root / k for k in b.NEW] +
                         ([root / p.BACKUP / b.REVIEW] if restore else
                          [self.folder / "payload" / b.REVIEW, self.folder / "payload/extra.txt"])):
                old = path.read_bytes() if path.is_file() else None
                path.write_bytes(b"personal edit")
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root, restore=restore)
                self.assertEqual(snapshot(root), before)
                if old is None:
                    path.unlink()
                else:
                    path.write_bytes(old)
            p.apply(root, restore=restore)

    def test_failed_transaction_restores_both_new_scripts_and_review(self):
        p, root = self.p, self.root
        write = p.write

        def fail(path, *args):
            if path == root / b.MANIFEST:
                raise OSError("simulated interrupted write")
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

    def test_pending_operations_can_resume_or_reverse(self):
        p, root = self.p, self.root
        old, new = self.prior.new["Portable"], self.new["Portable"]
        p.apply(root)
        for state, restore in (("apply", False), ("restore", True), ("apply", True)):
            if state == "apply":
                (root / b.MANIFEST).write_bytes(old)
                (root / b.REVIEW).write_bytes(self.changes[b.REVIEW])
            else:
                (root / sorted(b.NEW)[0]).unlink()
            (root / p.JOURNAL).write_bytes(p.journal(old, new, state))
            p.apply(root, restore=restore)
            self.assertEqual((root / b.MANIFEST).read_bytes(), old if restore else new)
            for key in b.NEW:
                self.assertEqual((root / key).exists(), not restore)

    def development_fixture(self):
        release, out = self.prior.development_fixture()
        _, third, fourth = legacy.b.public_base(self.source)
        self.enterContext(patch.object(b.previous, "public_base",
                                       return_value=(self.prior.old["Portable"], third, fourth)))
        self.enterContext(patch.object(b.previous.previous, "SUMS_SHA", b.digest((self.source / "SHA256SUMS.txt").read_bytes())))
        names = sorted([*self.prior.support, "docs/r6.md"])
        self.enterContext(patch.object(prepare, "EXTRA_NAMES_SHA", b.digest(b.encode(names))))
        return release, out, names

    def test_public_replay_and_developer_kit(self):
        release, out, names = self.development_fixture()
        self.assertEqual(b.public_base(self.source)[0], self.prior.new["Portable"])
        self.assertEqual(b.package(root=self.source), self.content)
        before = snapshot(self.source)
        self.assertEqual(prepare.prepare(release, out, root=self.source), out)
        result = snapshot(out)
        self.assertEqual(result[b.MANIFEST], self.new["Portable"])
        self.assertEqual(result[b.r3.EXE], b"r3 desktop")
        self.assertEqual(result[b.REVIEW], self.changes[b.REVIEW])
        self.assertEqual(set(result), set(json.loads(self.new["Portable"])["files"]) |
                         set(names) | {b.r3.FILE, b.r4.FILE, "SHA256SUMS.txt", b.MANIFEST})
        self.assertEqual({k: v for k, v in snapshot(self.source).items() if not k.startswith("dist/")}, before)
        with self.assertRaises(ValueError):
            prepare.prepare(release, out, root=self.source)

    def test_corrupt_history_and_failed_prepare_leave_no_directory(self):
        release, out, _ = self.development_fixture()
        with patch.dict(b.previous.FILES, {b.REVIEW: "0" * 64}), self.assertRaises(ValueError):
            b.public_base(self.source)
        for path in (self.source / "docs/r6.md", release):
            old = path.read_bytes()
            if path == release:
                path.write_bytes(b"broken release")
            else:
                path.unlink()
            with self.assertRaises(ValueError):
                prepare.prepare(release, out, root=self.source)
            self.assertEqual(list(out.parent.iterdir()), [])
            path.write_bytes(old)


if __name__ == "__main__":
    unittest.main()
