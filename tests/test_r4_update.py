"""Offline r3/r4 installation and rollback on miniature local distributions."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b = load(TOOLS / "build_r4_update.py")
r3 = b.r3


def put(root, items):
    for key, value in items.items():
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)


def hashes(items):
    return {k: b.digest(v) for k, v in items.items()}


def tree(root):
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def archive(prefix, items):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for name, body in items.items():
            z.writestr(prefix + "/" + name, body)
    return stream.getvalue()


class R4(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.temp / "源码"
        self.stage = self.temp / "暂存"
        self.complete = self.temp / "r2.json"
        self.enterContext(patch("builtins.print"))
        put(self.root, {"tools/apply_module_patch.py": (TOOLS / "apply_module_patch.py").read_bytes()})
        common = {k: b"base " + k.encode() for k in b.EDIT}
        common.update({"manage.py": b"manager", r3.EXE: b"old exe",
                       "skills/3dmine-control/runtime/python.exe": b"interpreter",
                       b.UI+"cad_report.py": b"untouched", "examples/dual/start.py": b"lesson"})
        del common[b.UI + "cad_sheet.js"]
        self.old, self.roots = {}, {}
        for edition in ("Portable", "Complete"):
            files = dict(common)
            if edition == "Complete":
                files.update({"打开教程.html": b"tutorial", "教程/sample.txt": b"guide"})
            doc = dict(id="3dmine-control", version="2.9.16", patch="2.9.16-r2", files=hashes(files))
            self.old[edition] = b.encode(doc)
            dest = self.roots[edition] = self.temp / edition
            put(dest, files | {b.MANIFEST: self.old[edition], "module-state-2.9.16-r2.json": b"old",
                               "工程/keep.3dp": b"personal"})
        self.complete.write_bytes(self.old["Complete"])
        self.enterContext(patch.dict(r3.R2, hashes(self.old)))
        delta = {b.API: b"def home():\n            data['desk_patch']=VERSION+'-r3'\n",
                 r3.EXE: b"same exe through r4", b.UI + "cad_sheet.js": b"r3 UI"}
        for k, n in b.LESSON.items():
            delta[k] = b"# " + b"2.9.16-r3 " * n
        delta["examples/dual/README.md"] += "先完成 r3 更新。".encode()
        self.r3 = {}
        for name, raw in self.old.items():
            doc = json.loads(raw)
            self.r3[name] = b.encode(dict(doc, patch=r3.VERSION, files=doc["files"] | hashes(delta)))
        self.enterContext(patch.dict(b.R3, hashes(self.r3)))
        spec = dict(version=r3.VERSION, files=hashes(delta), targets=hashes(self.r3))
        config = b.encode(spec)
        members = {"patch.json": config, "apply_r3_update.py": r3.engine(self.root, spec, config)}
        members.update({"payload/"+k: v for k, v in delta.items()})
        raw = archive(r3.FOLDER, members)
        self.enterContext(patch.object(b, "R3_ZIP_SHA", b.digest(raw)))
        sums = (b.digest(raw) + "  " + r3.FILE + "\n").encode("ascii")
        self.enterContext(patch.object(b, "R3_SUMS_SHA", b.digest(sums)))
        put(self.root, {r3.FILE: raw, "SHA256SUMS.txt": sums, b.MANIFEST: self.old["Portable"]})
        put(self.temp / "previous", members)
        self.previous = load(self.temp / "previous/apply_r3_update.py")
        self.changes = {k: b"r4 " + k.encode() for k in b.MUST}
        self.changes[b.API] = delta[b.API].replace(b"-r3", b"-r4")
        for k in b.LESSON:
            self.changes[k] = delta[k].replace(b"2.9.16-r3", b"2.9.16-r4").replace(
                "先完成 r3 更新。".encode(), "依次完成 r3、r4 更新。".encode())
        self.source = common | delta | self.changes
        put(self.root, {n: self.source[n] for n in b.EDIT})
        put(self.stage, self.source | {"workspace/personal.3dp": b"private"})
        self.update_target(self.changes)
        self.artifacts, self.outputs = self.build()
        with zipfile.ZipFile(io.BytesIO(self.artifacts[b.FILE])) as z:
            z.extractall(self.temp / "update")
        self.folder = self.temp / "update" / b.FOLDER
        self.patch = load(self.folder / "apply_r4_update.py")

    def update_target(self, delta, edition="Portable"):
        doc = json.loads(self.r3[edition])
        doc.update(patch=b.VERSION, files=doc["files"] | hashes(delta))
        put(self.stage, {b.MANIFEST: b.encode(doc)})

    def build(self):
        return b.package(self.root, self.complete, self.stage)

    def install_previous(self, edition="Portable"):
        target = self.roots[edition]
        self.previous.apply(target)
        self.assertEqual((target / b.MANIFEST).read_bytes(), self.r3[edition])
        return target

    def test_both_editions_exact_upgrade_and_reverse_order_restore(self):
        p = self.patch
        for name, root in self.roots.items():
            initial = tree(root)
            self.install_previous(name)
            before = tree(root)
            p.apply(root, dry_run=True)
            self.assertEqual(tree(root), before)
            p.apply(root)
            self.assertEqual((root / b.MANIFEST).read_bytes(), self.outputs[name])
            for key, data in self.changes.items():
                self.assertEqual((root / key).read_bytes(), data)
            installed = tree(root)
            p.apply(root)
            with self.assertRaises(ValueError):
                self.previous.apply(root, restore=True)
            p.apply(root, restore=True, dry_run=True)
            self.assertEqual(tree(root), installed)
            p.apply(root, restore=True)
            after = {k: v for k, v in tree(root).items() if not k.startswith(p.BACKUP + "/")}
            self.assertEqual(before, after)
            self.previous.apply(root, restore=True)
            self.assertEqual({k: v for k, v in tree(root).items()
                              if not k.startswith("module-backup-")}, initial)

    def test_lesson_gate_accepts_only_release_and_instruction_changes(self):
        for k in b.LESSON:
            good = self.changes[k]
            old = json.loads(self.r3["Portable"])["files"][k]
            b.check_lesson(k, old, good)
            for bad in (good+b"# extra", good.replace(b"-r4", b"-r5"), good+b"2.9.16-r4"):
                with self.subTest(k=k), self.assertRaises(ValueError):
                    b.check_lesson(k, old, bad)

    def test_public_output_is_deterministic_minimal_and_contains_no_inventory(self):
        self.assertEqual(self.build(), (self.artifacts, self.outputs))
        self.assertEqual(set(self.artifacts), {b.FILE, "SHA256SUMS.txt"})
        self.assertEqual(tree(self.folder / "payload"), self.changes)
        expected = {"Check.cmd", "Update.cmd", "Restore.cmd", "Check-Restore.cmd",
                    "patch.json", "apply_r4_update.py", "使用说明.txt"}
        self.assertEqual(set(tree(self.folder)), expected | {"payload/" + k for k in self.changes})
        meta = json.loads((self.folder / "patch.json").read_bytes())
        self.assertEqual(meta, dict(version=b.VERSION, files=hashes(self.changes), targets=hashes(self.outputs)))
        for file in self.folder.glob("*.cmd"):
            self.assertIn("apply_r4_update.py", file.read_text("utf8"))
        with patch.object(sys, "argv", ["build_r4_update.py", "--root", str(self.root),
                                        "--complete", str(self.complete), "--staged", str(self.stage),
                                        "--output", str(self.temp / "out")]):
            b.main()
            self.assertEqual(tree(self.temp / "out"), self.artifacts)
        put(self.root, self.artifacts)
        self.assertEqual(self.build(), (self.artifacts, self.outputs))

    def test_complete_zip_and_optional_frontend_change(self):
        self.complete = self.temp / "full.zip"
        self.complete.write_bytes(archive(r3.KIT, {b.MANIFEST: self.old["Complete"]}))
        key = b.UI + "desk.css"
        extra = {key: b"/* new styles */"}
        put(self.root, extra)
        with self.assertRaises(ValueError):
            self.build()
        put(self.stage, extra | {"打开教程.html": b"tutorial", "教程/sample.txt": b"guide"})
        self.update_target(self.changes | extra, "Complete")
        artifacts, outputs = self.build()
        with zipfile.ZipFile(io.BytesIO(artifacts[b.FILE])) as z:
            self.assertEqual(z.read(b.FOLDER + "/payload/" + key), extra[key])
        self.assertEqual(outputs["Complete"], (self.stage / b.MANIFEST).read_bytes())

    def test_invalid_baselines_and_unlisted_changes_fail_closed(self):
        for f in (self.complete, self.root / b.MANIFEST, self.root / r3.FILE,
                  self.root / "SHA256SUMS.txt", self.stage / r3.EXE, self.stage / b.API):
            before = f.read_bytes()
            f.write_bytes(before + b"\n")
            with self.subTest(path=f.name), self.assertRaises(ValueError):
                self.build()
            f.write_bytes(before)
        for key in ("work/project.3dp", "../outside.js", "manage.py", r3.EXE, b.UI + "cad_report.py"):
            self.update_target(self.changes | {key: b"modified"})
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.build()
        for key in b.MUST:
            self.update_target({n: v for n, v in self.changes.items() if n != key})
            with self.subTest(missing=key), self.assertRaises(ValueError):
                self.build()

    def test_backend_cannot_change_even_if_source_and_staging_match(self):
        bad = {b.API: self.changes[b.API] + b"# additional change\n"}
        put(self.root, bad)
        put(self.stage, bad)
        self.update_target(self.changes | bad)
        with self.assertRaisesRegex(ValueError, "desk_patch"):
            self.build()

    def test_old_pending_or_unrecognized_installations_never_overwritten(self):
        root = self.roots["Portable"]
        original = tree(root)
        with self.assertRaises(ValueError):
            self.patch.apply(root)
        self.assertEqual(tree(root), original)
        self.install_previous()
        previous = root / self.previous.JOURNAL
        previous.write_bytes(self.previous.journal(self.old["Portable"], self.r3["Portable"], "apply"))
        before = tree(root)
        with self.assertRaises(ValueError):
            self.patch.apply(root)
        self.assertEqual(tree(root), before)

    def test_both_updaters_are_locked_for_the_whole_transaction(self):
        root = self.install_previous()
        p = self.patch
        for other in (self.previous, p):
            before = tree(root)
            with other.exclusive(root), self.assertRaises(ValueError):
                p.apply(root)
            self.assertEqual(tree(root), before)
        original = p.transaction

        def inspect_locks(*args):
            for other in (self.previous, p):
                with self.assertRaises(ValueError), other.exclusive(root):
                    self.fail("acquired a second lock")
            return original(*args)

        with patch.object(p, "transaction", side_effect=inspect_locks) as tx:
            p.apply(root)
            p.apply(root, restore=True)
        self.assertEqual(tx.call_count, 2)

    def test_tampered_input_patch_or_backup_does_not_write(self):
        p, root = self.patch, self.install_previous()
        key = b.UI + "desk.js"

        def reject(path, restore=False):
            body = path.read_bytes()
            path.write_bytes(body + b"changed")
            before = tree(root)
            with self.assertRaises(ValueError):
                p.apply(root, restore=restore)
            self.assertEqual(tree(root), before)
            path.write_bytes(body)

        reject(root / key)
        reject(self.folder / "patch.json")
        reject(self.folder / "payload" / key)
        p.apply(root)
        reject(root / p.BACKUP / key, restore=True)
        reject(root / key, restore=True)

    def test_interrupted_install_and_restore_can_resume_or_change_direction(self):
        p, root = self.patch, self.install_previous()
        before = tree(root)
        old, target = self.r3["Portable"], self.outputs["Portable"]
        p.apply(root)
        key = b.UI + "desk.js"
        for state, restore in (("apply", False), ("restore", True), ("apply", True)):
            if state == "apply":
                (root / b.MANIFEST).write_bytes(old)
                (root / key).write_bytes(self.changes[key])
            else:
                (root / key).write_bytes(before[key])
            (root / p.JOURNAL).write_bytes(p.journal(old, target, state))
            p.apply(root, restore=restore)
            self.assertEqual((root / b.MANIFEST).read_bytes(), old if restore else target)
            self.assertEqual((root / key).read_bytes(), before[key] if restore else self.changes[key])

    def test_failed_manifest_commit_restores_original_bytes(self):
        p, root = self.patch, self.install_previous()
        before = tree(root)
        write = p.write

        def fail(path, data, expected):
            if path == root / b.MANIFEST:
                raise OSError("simulated write failure")
            return write(path, data, expected)

        with patch.object(p, "write", side_effect=fail), self.assertRaises(OSError):
            p.apply(root)
        self.assertEqual({k: v for k, v in tree(root).items() if not k.startswith(p.BACKUP + "/")}, before)
        p.apply(root)
        self.assertEqual((root / b.MANIFEST).read_bytes(), self.outputs["Portable"])


if __name__ == "__main__":
    unittest.main()
