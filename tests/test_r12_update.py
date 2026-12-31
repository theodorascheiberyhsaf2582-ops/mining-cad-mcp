"""Upgrade isolated synthetic r11 installations. No installation, GUI or real project is needed."""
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
r11 = load(HERE / "test_r11_update.py")
put, snapshot, hashes, changed = r11.put, r11.snapshot, r11.hashes, r11.changed
prepare = load(HERE.parent / "tools/prepare_r12.py")
b = prepare.build
VERSIONS = tuple("2.9.16-r" + str(i) for i in range(3, 13))


@unittest.skipUnless(os.name == "nt", "Windows non-replacing file and directory operations")
class Upgrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Keep the actual synthetic r11 backups and journal hierarchy for rollback.
        cls.addClassCleanup(r11.Upgrade.doClassCleanups)
        r11.Upgrade.setUpClass()
        cls.prior = prior = r11.Upgrade()
        cls.addClassCleanup(prior.doCleanups)
        prior.setUp()
        cls.images, cls.old, cls.new = {}, prior.new, {}
        cls.delta = delta = {k: b"# r12\n" if k.endswith(".py") else b"/* r12 */" for k in b.EDIT | b.NEW}
        review = b.digest(prior.images["Portable"][b.REVIEW]).encode()
        delta[b.API] = b"data['desk_patch']=VERSION+'-r12'\n_INSPECTOR_SHA = '" + review + b"'\n"
        delta[b.UI + "cad_sheet.js"] = b"const offered12 = link?.sha256==='" + review + b"';"
        delta[b.STANDARDS] = b.encode({"schema": "mining-cad-standards/1", "sources": {"output": {}}})
        for name in b.LESSON:
            delta[name] = prior.delta[name].replace(b"-r11", b"-r12").replace(
                "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11 更新。".encode(), "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12 更新。".encode())
        for edition, before in prior.images.items():
            root = prior.tmp / edition
            if root != prior.root:
                put(root, before)
            prior.p.apply(root)
            cls.images[edition] = snapshot(root)
            old = json.loads(cls.old[edition])
            cls.new[edition] = b.encode(dict(old, patch=b.VERSION, files=old["files"] | hashes(delta)))
        cls.release_bytes = prior.release_bytes
        docs = {"docs/r12.md": b"new notes"}
        cls.support = sorted([*prior.support, *docs])
        put(prior.source, delta | docs)
        cls.source_files = snapshot(prior.source)
        for module, key, value in (
                (b, "previous", r11.b), (b, "R11", hashes(cls.old)), (b, "REVIEW_SHA", b.digest(prior.images["Portable"][b.REVIEW])),
                (b, "FILES", hashes(delta)), (b, "TARGETS", hashes(cls.new)),
                (prepare, "EXTRA_NAMES_SHA", b.digest(b.encode(cls.support)))):
            cls.enterClassContext(patch.object(module, key, value))
        cls.content = b.package(root=prior.source)

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.prior.tmp.parent)))
        self.source, self.root = self.tmp / "source", self.tmp / "Portable"
        put(self.source, self.source_files)
        put(self.root, self.images["Portable"])
        with zipfile.ZipFile(io.BytesIO(self.content)) as z:
            z.extractall(self.tmp)
        self.folder = self.tmp / b.FOLDER
        self.p = load(self.folder / "apply_r12_update.py")

    def test_both_editions_replay_and_restore_through_r10(self):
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
            self.assertEqual(snapshot(root / p.BACKUP), {k: before[k] for k in b.EDIT | {b.MANIFEST}})
            self.assertEqual(installed[b.REVIEW], self.prior.images["Portable"][b.REVIEW])
            self.assertEqual({k: installed[k] for k in self.delta}, self.delta)
            self.assertTrue(all(installed[k] == v for k, v in before.items() if k not in set(self.delta) | {b.MANIFEST}))
            p.apply(root)
            p.apply(root, restore=True, dry_run=True)
            self.assertEqual(snapshot(root), installed)
            p.apply(root, restore=True)
            self.assertEqual({k: v for k, v in snapshot(root).items() if not k.startswith(p.BACKUP + "/")}, before)
            self.prior.p.apply(root, restore=True)
            self.assertEqual((root / b.MANIFEST).read_bytes(), self.prior.old[edition])

    def test_only_approved_files_and_commands_are_distributed(self):
        self.assertTrue(b.NEW.isdisjoint(b.EDIT))
        self.assertEqual(set(b.FILES), b.EDIT | b.NEW)
        self.assertEqual(snapshot(self.folder / "payload"), self.delta)
        for edition in self.images:
            self.assertEqual(json.loads(self.old[edition])["files"].keys() | b.NEW,
                             json.loads(self.new[edition])["files"].keys())
        files = snapshot(self.folder)
        self.assertEqual(set(files), {"payload/" + k for k in self.delta} |
                         {"使用说明.txt", "patch.json", "apply_r12_update.py", "Check.cmd",
                          "Update.cmd", "Check-Restore.cmd", "Restore.cmd"})
        for key in ("Check.cmd", "Update.cmd", "Check-Restore.cmd", "Restore.cmd"):
            self.assertIn(b"apply_r12_update.py", files[key])
        out = self.tmp / "bundle"
        self.assertEqual(b.publish(out, self.root, root=self.source).read_bytes(), self.content)
        for dest in (out, self.source / "other", self.root / "other"):
            with self.assertRaises(ValueError):
                b.publish(dest, self.root, root=self.source)
        self.assertEqual(snapshot(self.source), self.source_files)

    def test_missing_pins_corrupt_baselines_and_public_replay(self):
        self.assertEqual(b.public_base(self.source)[0], self.old["Portable"])
        for key, value in (("FILES", {}), ("TARGETS", {}), ("TARGETS", b.TARGETS | {"Portable": "0" * 64}),
                           ("FILES", b.FILES | {b.REVIEW: "0" * 64})):
            with patch.object(b, key, value), self.assertRaises(ValueError):
                b.package(root=self.source)
        for ref in (self.prior.old["Portable"], self.old["Portable"] + b" ", self.new["Portable"]):
            with self.assertRaises(ValueError):
                b.project_manifest(ref, root=self.source)
        for builder in (b.previous, b.previous.previous):
            with patch.dict(builder.FILES, {b.REVIEW: "0" * 64}), self.assertRaises(ValueError):
                b.public_base(self.source)

    def test_source_and_lesson_scope(self):
        old = self.images["Portable"]
        for key in sorted(b.REQUIRED_EDITS):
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

    def test_review_pins_and_optional_edits_before_freezing_release(self):
        old = self.images["Portable"]
        for key in b.REVIEW_CLIENTS:
            stale = self.delta[key].replace(b.REVIEW_SHA.encode(), b"0" * 64)
            with changed(self.source / key, stale), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        key = b.UI + "cad_sheet.py"
        with changed(self.source / key, old[key]):
            raw, edits = b.project(None, self.source, verify=False)
            self.assertNotIn(key, edits)
            self.assertEqual(json.loads(raw)["files"][key], b.digest(old[key]))

    def test_reader_must_match_actual_clients_even_if_hash_appears_elsewhere(self):
        for key in b.REVIEW_CLIENTS:
            bogus = self.delta[key].replace(b.REVIEW_SHA.encode(), b"1" * 64)
            bogus += (b"\n# " if key == b.API else b"\n// ") + b.REVIEW_SHA.encode()
            with self.subTest(key=key), changed(self.source / key, bogus), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        with changed(self.source / b.INSPECTOR, b"replaced"), self.assertRaises(ValueError):
            b.project_manifest(root=self.source)
        with changed(self.source / (b.UI + "cad_sheet.py"), b"edited"), self.assertRaises(ValueError):
            b.project_manifest(root=self.source)

    def test_new_files_are_exact_and_old_reader_is_outside_transaction(self):
        self.assertEqual(b.NEW, {b.UI + "cad_clearance.py"})
        self.assertEqual(b.EDIT, b.REQUIRED_EDITS)
        path = self.root / b.REVIEW
        stat = path.stat()
        for restore in (False, True, False):
            self.p.apply(self.root, restore=restore)
            self.assertEqual((path.stat().st_ino, path.stat().st_mtime_ns), (stat.st_ino, stat.st_mtime_ns))
            self.assertEqual(path.read_bytes(), self.prior.images["Portable"][b.REVIEW])
            self.assertFalse((self.root / self.p.BACKUP / b.REVIEW).exists())

    def test_exact_cross_skill_paths_and_verified_json(self):
        self.assertEqual(set(self.p.PATHS), set(self.delta))
        self.assertNotIn(b.REVIEW, self.p.PATHS)
        self.assertNotIn(b.REVIEW, self.p.read_spec()["files"])
        self.assertNotIn(b.REVIEW, b.FILES)
        self.assertEqual(b.REVIEW_SHA, b.previous.REVIEW_SHA)
        self.assertFalse(any(k.startswith("skills/3dmine-control/") for k in self.p.PATHS))
        self.assertEqual({k for k in self.p.PATHS if k.endswith(".json")}, {b.STANDARDS})
        self.assertIn("skills/mining-cad/SKILL.md", self.p.PATHS)
        for key in ("skills/3dmine-control/scripts/other.py", b.UI + "other.json", b.REVIEW):
            with self.subTest(key=key), patch.dict(b.FILES, {key: "a" * 64}), self.assertRaises(ValueError):
                b.check_pins()
        for key in (b.SKILL, b.STANDARDS, b.REVIEW, b.UI + "other.json",
                    "skills/3dmine-control/scripts/sync_mcp.py", "skills/3dmine-control/scripts/other.py"):
            file = self.folder / "payload" / key
            file.parent.mkdir(exist_ok=True, parents=True)
            with self.subTest(key=key), changed(file, b"changed"):
                before = snapshot(self.root)
                with self.assertRaises(ValueError):
                    self.p.apply(self.root)
                self.assertEqual(snapshot(self.root), before)

    def test_installer_template_and_previous_builder_must_be_pinned(self):
        # Never touch the checkout. The fixture contains a disposable copy of the template.
        template = self.source / "tools/apply_module_patch.py"
        with changed(template, template.read_bytes() + b"\n"), self.assertRaises(ValueError):
            b.package(root=self.source)
        untrusted = self.source / "tools/build_r11_update.py"
        with changed(untrusted, b"raise AssertionError('unexpected import')\n"), patch.object(b, "ROOT", self.source):
            with self.assertRaises(ValueError):
                b._previous()
        with patch.object(b.previous, "VERSION", "2.9.16-r8"), self.assertRaises(ValueError):
            b.builder(5)

    def test_restore_never_overwrites_changed_plot_or_skill_files(self):
        p, root = self.p, self.root
        keys = {b.SKILL, b.STANDARDS, b.UI + "cad_plot.py"}
        old = {key: (root / key).read_bytes() for key in keys}
        p.apply(root)
        backup = root / p.BACKUP
        for key in sorted(keys):
            self.assertEqual((backup / key).read_bytes(), old[key])
            self.assertEqual((root / key).read_bytes(), self.delta[key])
            for folder in (root, backup):
                with self.subTest(key=key, folder=folder.name), changed(folder / key, b"local edit"):
                    before = snapshot(root)
                    with self.assertRaises(ValueError):
                        p.apply(root, restore=True)
                    self.assertEqual(snapshot(root), before)
        p.apply(root, restore=True)
        for key in keys:
            self.assertEqual((root / key).read_bytes(), old[key])
            self.assertEqual((backup / key).read_bytes(), old[key])
        self.assertFalse(any((root / key).exists() for key in b.NEW))
        self.assertEqual((root / b.MANIFEST).read_bytes(), self.old["Portable"])
        p.apply(root)
        self.assertTrue(all((root / key).read_bytes() == self.delta[key] for key in keys))

    def test_bad_standards_cannot_be_pinned(self):
        for data in (b"[]", b"not json", b'{"schema":"other"}',
                     b'{"schema":"mining-cad-standards/1","v":NaN}',
                     b'{"schema":"mining-cad-standards/1","s":{"a":2,"a":3}}'):
            with self.subTest(data=data), changed(self.source / b.STANDARDS, data), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)

    def test_conflicts_before_and_after_installation(self):
        p, root = self.p, self.root
        paths = (self.folder / "patch.json", self.folder / "payload" / b.API,
                 self.folder / "payload/extra.py", root / b.API, root / b.MANIFEST, root / b.REVIEW,
                 root / sorted(b.NEW)[0])
        for path in paths:
            with changed(path, b"bad"):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root)
                self.assertEqual(snapshot(root), before)
        p.apply(root)
        for path in (root / p.BACKUP / b.MANIFEST, root / p.BACKUP / b.API, root / b.API,
                     root / sorted(b.NEW)[0], root / p.JOURNAL):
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
            for i, key in enumerate(sorted(self.delta)):
                if key in b.NEW and i % 2 == 0:
                    (root / key).unlink(missing_ok=True)
                    continue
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
        self.assertEqual(result[b.REVIEW], self.prior.images["Portable"][b.REVIEW])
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
            self.assertFalse(list(self.tmp.glob(".prepare-r12-*")))


if __name__ == "__main__":
    unittest.main()
