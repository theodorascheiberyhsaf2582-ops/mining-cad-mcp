"""Upgrade isolated synthetic r13 installations. No installation, GUI or real project is needed."""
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
r13 = load(HERE / "test_r13_update.py")
put, snapshot, hashes, changed = r13.put, r13.snapshot, r13.hashes, r13.changed
prepare = load(HERE.parent / "tools/prepare_r14.py")
b = prepare.build
UI = "skills/mining-cad/scripts/"
LESSON = {"examples/dual/README.md", "examples/dual/start.py", "启动双案例.cmd"}
EXPECTED = LESSON | {"skills/mining-cad/SKILL.md"} | {UI + name for name in (
    "desk_api.py", "cad_ai.py", "cad_standards.py", "cad_assess.py", "cad_check.js", "cad_trial.py",
    "cad_trial.js", "cad_trial.css", "cad_style_transfer.py", "cad_style_transfer.js", "cad_appearance.js")}
READER = UI + "cad_review.html"
SHEET = UI + "cad_sheet.js"
STANDARDS = UI + "cad_standards.json"
VENT = "skills/ventsim-control/scripts/vent_controls.py"
UNCHANGED = {READER, SHEET, STANDARDS, VENT, "skills/3dmine-control/scripts/sync_controls.py"}
VERSIONS = tuple("2.9.16-r" + str(i) for i in range(3, 15))


@unittest.skipUnless(os.name == "nt", "Windows non-replacing file and directory operations")
class Upgrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Apply the synthetic r13 release to both real test histories. No
        # manufactured r13 journal, reader or older backup is substituted.
        cls.addClassCleanup(r13.Upgrade.doClassCleanups)
        r13.Upgrade.setUpClass()
        cls.prior = prior = r13.Upgrade()
        cls.addClassCleanup(prior.doCleanups)
        prior.setUp()
        cls.images, cls.old, cls.new = {}, prior.new, {}
        cls.delta = delta = {k: b"# r14\n" if k.endswith(".py") else b"/* r14 */" for k in EXPECTED}
        review = r13.b.REVIEW_SHA.encode()
        delta[b.API] = b"data['desk_patch']=VERSION+'-r14'\n_INSPECTOR_SHA = '" + review + b"'\n"
        for name in LESSON:
            delta[name] = prior.delta[name].replace(b"-r13", b"-r14").replace(
                "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12、r13 更新。".encode(),
                "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12、r13、r14 更新。".encode())
        for edition, before in prior.images.items():
            root = prior.tmp / edition
            if root != prior.root:
                put(root, before)
            prior.p.apply(root)
            cls.images[edition] = snapshot(root)
            old = json.loads(cls.old[edition])
            cls.new[edition] = b.encode(dict(old, patch=b.VERSION, files=old["files"] | hashes(delta)))
        cls.release_bytes = prior.release_bytes
        docs = {"docs/r14.md": b"new notes"}
        cls.support = sorted([*prior.support, *docs])
        put(prior.source, delta | docs)
        cls.source_files = snapshot(prior.source)
        for module, key, value in (
                (b, "previous", r13.b), (b, "R13", hashes(cls.old)), (b, "REVIEW_SHA", r13.b.REVIEW_SHA),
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
        self.p = load(self.folder / "apply_r14_update.py")

    def test_both_editions_replay_and_restore_through_r12(self):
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
            for key in UNCHANGED:
                self.assertEqual(installed[key], before[key])
                self.assertFalse((root / p.BACKUP / key).exists())
            self.assertEqual({k: installed[k] for k in self.delta}, self.delta)
            self.assertTrue(all(installed[k] == v for k, v in before.items() if k not in set(self.delta) | {b.MANIFEST}))
            p.apply(root)
            p.apply(root, restore=True, dry_run=True)
            self.assertEqual(snapshot(root), installed)
            p.apply(root, restore=True)
            self.assertEqual({k: v for k, v in snapshot(root).items() if not k.startswith(p.BACKUP + "/")}, before)
            self.assertEqual((root / b.REVIEW).read_bytes(), before[b.REVIEW])
            p.apply(root)
            self.assertEqual(snapshot(root), installed)
            p.apply(root, restore=True)
            self.prior.p.apply(root, restore=True)
            self.assertEqual((root / b.MANIFEST).read_bytes(), self.prior.old[edition])
            with self.assertRaises(ValueError):
                p.apply(root)
            self.prior.p.apply(root)
            p.apply(root)
            self.assertEqual(snapshot(root), installed)

    def test_only_approved_files_and_commands_are_distributed(self):
        self.assertEqual(b.NEW, set())
        self.assertEqual(set(b.FILES), b.EDIT | b.NEW)
        self.assertEqual(snapshot(self.folder / "payload"), self.delta)
        for edition in self.images:
            self.assertEqual(json.loads(self.old[edition])["files"].keys() | b.NEW,
                             json.loads(self.new[edition])["files"].keys())
        files = snapshot(self.folder)
        self.assertEqual(set(files), {"payload/" + k for k in self.delta} |
                         {"使用说明.txt", "patch.json", "apply_r14_update.py", "Check.cmd",
                          "Update.cmd", "Check-Restore.cmd", "Restore.cmd"})
        for key in ("Check.cmd", "Update.cmd", "Check-Restore.cmd", "Restore.cmd"):
            self.assertIn(b"apply_r14_update.py", files[key])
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
        for revision in range(5, 14):
            old = b.builder(revision)
            self.assertEqual(old.VERSION, f"2.9.16-r{revision}")
            with self.subTest(revision=revision), patch.dict(old.FILES, {b.API: "0" * 64}), self.assertRaises(ValueError):
                b.public_base(self.source)
            with patch.object(old, "VERSION", "2.9.16-r0"), self.assertRaises(ValueError):
                b.builder(5)
        for revision in (4, 14):
            with self.assertRaises(ValueError):
                b.builder(revision)

    def test_source_and_lesson_scope(self):
        old = self.images["Portable"]
        for key in sorted(b.EDIT):
            path = self.source / key
            with self.subTest(key=key), changed(path, old[key]), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        for key in b.LESSON:
            with changed(self.source / key, self.delta[key] + b" "), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        for key in (b.INSPECTOR, READER, SHEET, STANDARDS, VENT, UI + "cad_pit_section.py", UI + "desk_view.js",
                    b.UI + "unexpected.js", "examples/dual/extra.txt"):
            with self.subTest(key=key), changed(self.source / key, b"/* edited */"), self.assertRaises(ValueError):
                b.package(root=self.source)
        with changed(self.root / b.REVIEW, b"edited"), self.assertRaises(ValueError):
            b.package(self.root, root=self.source)

    def test_r13_reader_must_survive_without_hash_rotation_or_a_new_client(self):
        self.assertEqual(b.REVIEW, READER)
        self.assertEqual(b.REVIEW_CLIENTS, {b.API})
        self.assertEqual(b.REVIEW_SHA, b.previous.REVIEW_SHA)
        self.assertEqual(b.digest((self.source / b.INSPECTOR).read_bytes()), b.REVIEW_SHA)
        self.assertFalse((self.source / READER).exists())
        for edition, before in self.images.items():
            self.assertEqual(b.digest(before[READER]), b.REVIEW_SHA)
            self.assertEqual(json.loads(self.new[edition])["files"][READER], b.REVIEW_SHA)
            self.assertEqual(before[SHEET], self.source_files[SHEET])
            self.assertIn(b.REVIEW_SHA.encode(), before[SHEET])
        for builder in (b, b.previous):
            with patch.object(builder, "REVIEW_SHA", "0" * 64):
                with self.assertRaises(ValueError):
                    b.check_pins()
                with self.assertRaises(ValueError):
                    b.project_manifest(root=self.source)

    def test_api_hash_must_be_an_actual_assignment_even_before_freezing_release(self):
        good, pin = self.delta[b.API], b.REVIEW_SHA.encode()
        wrong = good.replace(pin, b"1" * 64)
        for value in (wrong, wrong + b"# " + pin + b"\n", good + b"# " + pin + b"\n",
                      good.replace(b"_INSPECTOR_SHA", b"_UNUSED_SHA"),
                      good.replace(b"-r14", b"-r13"), good + b"data['desk_patch']=VERSION+'-r14'\n"):
            with changed(self.source / b.API, value), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)

    def test_exact_paths_reject_cross_skill_files_and_repackaged_reader(self):
        self.assertEqual(b.VERSION, "2.9.16-r14")
        self.assertEqual(b.EDIT, EXPECTED)
        self.assertEqual(b.MUST, EXPECTED)
        self.assertEqual(set(b.LESSON), LESSON)
        self.assertEqual(set(self.p.PATHS), EXPECTED)
        self.assertEqual(self.p.read_spec()["files"], hashes(self.delta))
        for key in sorted(UNCHANGED | {b.INSPECTOR, UI + "other.json", r13.GUIDE}):
            with self.subTest(key=key), patch.dict(b.FILES, {key: "a" * 64}), self.assertRaises(ValueError):
                b.check_pins()
            file = self.folder / "payload" / key
            file.parent.mkdir(exist_ok=True, parents=True)
            with self.subTest(payload=key), changed(file, b"changed"):
                before = snapshot(self.root)
                with self.assertRaises(ValueError):
                    self.p.apply(self.root)
                self.assertEqual(snapshot(self.root), before)
        for key in sorted(EXPECTED):
            with patch.object(b, "FILES", {k: v for k, v in b.FILES.items() if k != key}), self.assertRaises(ValueError):
                b.check_pins()

    def test_installer_template_and_previous_builder_must_be_pinned(self):
        # Never touch the checkout. The fixture contains a disposable copy of the template.
        template = self.source / "tools/apply_module_patch.py"
        with changed(template, template.read_bytes() + b"\n"), self.assertRaises(ValueError):
            b.package(root=self.source)
        untrusted = self.source / "tools/build_r13_update.py"
        with changed(untrusted, b"raise AssertionError('unexpected import')\n"), patch.object(b, "ROOT", self.source):
            with self.assertRaises(ValueError):
                b._previous()
        with patch.object(b.previous, "VERSION", "2.9.16-r8"), self.assertRaises(ValueError):
            b.builder(5)

    def test_restore_does_not_overwrite_local_edits_or_changed_backups(self):
        p, root = self.p, self.root
        backup = root / p.BACKUP
        old = self.images["Portable"]
        p.apply(root)
        self.assertEqual(snapshot(backup), {k: old[k] for k in EXPECTED | {b.MANIFEST}})
        for key in sorted({b.SKILL, UI + "cad_check.js", UI + "cad_style_transfer.py", "examples/dual/start.py"}):
            self.assertEqual((root / key).read_bytes(), self.delta[key])
            for folder in (root, backup):
                with self.subTest(key=key, folder=folder.name), changed(folder / key, b"local edit"):
                    before = snapshot(root)
                    with self.assertRaises(ValueError):
                        p.apply(root, restore=True)
                    self.assertEqual(snapshot(root), before)
        p.apply(root, restore=True)
        self.assertEqual({k: (root / k).read_bytes() for k in EXPECTED}, {k: old[k] for k in EXPECTED})

    def test_unchanged_reader_clients_and_standards_still_require_full_inventory(self):
        p, root = self.p, self.root
        for restore in (False, True):
            for key in sorted(UNCHANGED):
                with self.subTest(key=key, restore=restore), changed(root / key, b"local change"):
                    before = snapshot(root)
                    for dry in (True, False):
                        with self.assertRaises(ValueError):
                            p.apply(root, restore=restore, dry_run=dry)
                    self.assertEqual(snapshot(root), before)
            p.apply(root, restore=restore)
        for key in sorted(UNCHANGED - {READER}):
            with changed(self.source / key, self.source_files[key] + b" "), self.assertRaises(ValueError):
                b.project_manifest(root=self.source)
        with changed(self.source / b.INSPECTOR, b"replacement"), self.assertRaises(ValueError):
            b.project_manifest(root=self.source)

    def test_conflicts_before_and_after_installation(self):
        p, root = self.p, self.root
        paths = (self.folder / "patch.json", self.folder / "payload" / b.API,
                 self.folder / "payload/extra.py", root / b.API, root / b.MANIFEST, root / b.REVIEW,
                 root / VENT)
        for path in paths:
            with changed(path, b"bad"):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root)
                self.assertEqual(snapshot(root), before)
        p.apply(root)
        for path in (root / p.BACKUP / b.MANIFEST, root / p.BACKUP / b.API, root / b.API,
                     root / VENT, root / p.JOURNAL):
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
                (root / key).write_bytes(self.delta[key] if i % 2 else self.images["Portable"][key])
            with changed(root / b.API, b"unexpected"):
                before = snapshot(root)
                with self.assertRaises(ValueError):
                    p.apply(root, restore=restore)
                self.assertEqual(snapshot(root), before)
            p.apply(root, restore=restore)
            self.assertEqual((root / b.MANIFEST).read_bytes(), old if restore else new)
            self.assertEqual((root / p.JOURNAL).exists(), not restore)
            expected = self.images["Portable"] if restore else self.delta
            self.assertTrue(all((root / k).read_bytes() == expected[k] for k in self.delta))

    def test_retry_after_commit_when_final_journal_write_fails(self):
        p, root = self.p, self.root
        write = p.write
        old, new = self.old["Portable"], self.new["Portable"]
        for restore in (False, True):
            intent = "restore" if restore else "apply"
            pending = p.journal(old, new, intent)

            def fail_final(path, data, expected):
                if path == root / p.JOURNAL and expected == pending:
                    raise OSError("simulated final journal failure")
                write(path, data, expected)

            with patch.object(p, "write", side_effect=fail_final), self.assertRaises(ValueError):
                p.apply(root, restore=restore)
            self.assertEqual((root / p.JOURNAL).read_bytes(), pending)
            self.assertEqual((root / b.MANIFEST).read_bytes(), old if restore else new)
            p.apply(root, restore=restore)
            self.assertEqual((root / p.JOURNAL).exists(), not restore)
            expected = self.images["Portable"] if restore else self.delta
            self.assertTrue(all((root / k).read_bytes() == expected[k] for k in self.delta))

    def test_both_runtime_sources_produce_identical_portable_development_kits(self):
        complete = io.BytesIO(self.release_bytes)
        with zipfile.ZipFile(complete, "a") as archive:
            archive.writestr(b.r3.KIT + "/教程/01.txt", b"unmanaged lesson")
        packages = {"Portable": self.release_bytes, "Complete": complete.getvalue()}
        sums = self.source / "SHA256SUMS.txt"
        original = sums.read_bytes()
        both = original + (f"{b.digest(packages['Complete'])}  {b.r3.KIT}-Complete.zip\n").encode("ascii")
        kits = []
        with changed(sums, both), patch.object(b.builder(5).previous, "SUMS_SHA", b.digest(both)):
            for name, raw in packages.items():
                release = self.tmp / (name + ".zip")
                release.write_bytes(raw)
                out = self.source / "dist" / name
                self.assertEqual(prepare.prepare(release, out, root=self.source), out)
                result = snapshot(out)
                self.assertEqual(result[b.MANIFEST], self.new["Portable"])
                for key in UNCHANGED:
                    self.assertEqual(result[key], self.images["Portable"][key])
                self.assertNotIn(b.INSPECTOR, result)
                self.assertEqual(result[b.r3.EXE], b"r3 desktop")
                records = json.loads(result[b.MANIFEST])["files"]
                self.assertEqual(set(result), set(records) | set(self.support) |
                                 {b.MANIFEST, "SHA256SUMS.txt", b.r3.FILE, b.r4.FILE})
                self.assertEqual(hashes({key: result[key] for key in records}), records)
                with self.assertRaises(ValueError):
                    prepare.prepare(release, out, root=self.source)
                self.assertEqual(snapshot(out), result)
                self.assertEqual(release.read_bytes(), raw)
                kits.append(result)
        self.assertEqual(kits[0], kits[1])
        self.assertEqual({k: v for k, v in snapshot(self.source).items() if not k.startswith("dist/")},
                         self.source_files)

    def test_prepare_failure_does_not_publish_partial_tree(self):
        release, out = self.tmp / "original.zip", self.tmp / "kit"
        release.write_bytes(self.release_bytes)
        for path in (release, self.source / b.INSPECTOR, self.source / SHEET, self.source / STANDARDS,
                     self.source / "tests/test_unknown.py",
                     self.source / "SHA256SUMS.txt"):
            with changed(path, b"bad"), self.assertRaises(ValueError):
                prepare.prepare(release, out, root=self.source)
            self.assertFalse(out.exists())
            self.assertFalse(list(self.tmp.glob(".prepare-r14-*")))


if __name__ == "__main__":
    unittest.main()
