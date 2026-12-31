"""Disposable Windows r5 updates. Never execute a desktop or inspect a user project."""
import importlib.util
import io
import json
import os
import stat
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prepare = load(TOOLS / "prepare_r5.py")
b = prepare.build
r3, r4 = b.r3, b.r4


def put(root, files):
    for key, data in files.items():
        path = root / key
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)


def archive(prefix, files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for key, data in files.items():
            z.writestr(prefix + "/" + key, data)
    return stream.getvalue()


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def hashes(files):
    return {n: b.digest(v) for n, v in files.items()}


@unittest.skipUnless(os.name == "nt", "Windows non-replacing directory rename")
class Upgrade(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.temp / "源码"
        self.enterContext(patch("builtins.print"))
        self.restore = prepare.utility.helper("restore_runtime")
        self.assets = {n: b"original " + n.encode() for n in self.restore.DESKTOP}
        self.assets[self.restore.RUNTIME+"python.exe"] = b"runtime"
        old = self.assets | {k: b"old" for k in b.EDIT | r3.DUAL}
        old.update({"manage.py": b"manager", "skills/3dmine-control/SKILL.md": b"skill",
                    b.UI+"desk_view.js": b"// view", b.UI+"desk_navigation.py": b"# navigation",
                    r3.EXE: b"r3 desktop", b.UI+"unchanged.css": b"style"})
        for key, count in b.LESSON.items():
            old[key] = b"# " + b"2.9.16-r4 " * count
        old["examples/dual/README.md"] += "依次完成 r3、r4 更新。".encode()
        self.delta = {key: b"# r5" for key in b.MUST}
        self.delta[b.API] = b"data['desk_patch']=VERSION+'-r5'\n"
        for key in b.LESSON:
            self.delta[key] = old[key].replace(b"-r4", b"-r5").replace(
                "依次完成 r3、r4 更新。".encode(), "依次完成 r3、r4、r5 更新。".encode())
        self.delta[b.UI+"project_shelf.css"] = b"/* layout */"
        self.delta[b.REVIEW] = b"<!doctype html><title>review</title>"
        self.enterContext(patch.object(b, "REVIEW_SHA", b.digest(self.delta[b.REVIEW])))
        self.enterContext(patch.object(b, "FILES", hashes(self.delta)))
        self.old, self.new, self.roots = {}, {}, {}
        for name in ("Portable", "Complete"):
            files = dict(old)
            if name == "Complete":
                files.update({"打开教程.html": b"tutorial", "教程/01.txt": b"lesson"})
            base = dict(id="3dmine-control", version="2.9.16", patch=r4.VERSION, files=hashes(files))
            self.old[name] = b.encode(base)
            self.new[name] = b.encode(dict(base, patch=b.VERSION, files=hashes(files | self.delta)))
            root = self.roots[name] = self.temp / name
            put(root, files | {b.MANIFEST: self.old[name], "个人工程/保留.3dp": b"personal"})
        self.enterContext(patch.object(b, "R4", hashes(self.old)))
        self.enterContext(patch.object(b, "TARGETS", hashes(self.new)))
        for name, root in self.roots.items():
            for version, before, after in ((r3.VERSION, r3.R2, r4.R3), (r4.VERSION, r4.R3, b.R4)):
                stamp = dict(version=version, base=before[name], target=after[name], state="installed")
                put(root, {"module-state-"+version+".json": b.encode(stamp),
                           "module-backup-"+version+"/保留.txt": b"unchanged"})
        self.support = {"README.md": b"guide", "docs/r5.md": b"notes",
                        "tools/apply_module_patch.py": (TOOLS/"apply_module_patch.py").read_bytes(),
                        "tests/test_sample.py": b"test"}
        put(self.source, {n: v for n, v in (old | self.delta).items()
                          if n not in self.assets and n != b.REVIEW})
        put(self.source, self.support | {b.INSPECTOR: self.delta[b.REVIEW], "work/private.py": b"ignore"})
        self.root = self.roots["Portable"]
        self.content = b.package(self.root, root=self.source)
        with zipfile.ZipFile(io.BytesIO(self.content)) as z:
            z.extractall(self.temp / "local")
        self.folder = self.temp / "local" / b.FOLDER
        self.p = load(self.folder / "apply_r5_update.py")

    def test_both_editions_install_replay_and_restore(self):
        p = self.p
        for name, root in self.roots.items():
            before = snapshot(root)
            for ref in (root, root / b.MANIFEST, self.old[name]):
                self.assertEqual(b.project_manifest(ref, root=self.source), self.new[name])
            self.assertEqual(b.package(root, root=self.source), self.content)
            p.apply(root, dry_run=True)
            self.assertEqual(before, snapshot(root))
            p.apply(root)
            self.assertEqual((root / b.MANIFEST).read_bytes(), self.new[name])
            self.assertEqual((root / b.REVIEW).read_bytes(), self.delta[b.REVIEW])
            installed = snapshot(root)
            p.apply(root)
            p.apply(root, restore=True, dry_run=True)
            self.assertEqual(snapshot(root), installed)
            p.apply(root, restore=True)
            self.assertEqual({k: v for k, v in snapshot(root).items() if not k.startswith(p.BACKUP+"/")}, before)
            p.apply(root)
            self.assertEqual(snapshot(root), installed)

    def test_local_bundle_contains_only_approved_sources_and_commands(self):
        self.assertEqual(snapshot(self.folder / "payload"), self.delta)
        self.assertFalse((self.source / b.REVIEW).exists())
        other = {"patch.json", "apply_r5_update.py", "使用说明.txt", "Check.cmd", "Update.cmd",
                 "Check-Restore.cmd", "Restore.cmd"}
        self.assertEqual(set(snapshot(self.folder)), other | {"payload/"+n for n in self.delta})
        self.assertEqual(json.loads((self.folder/"patch.json").read_bytes()),
                         dict(version=b.VERSION, files=hashes(self.delta), targets=hashes(self.new)))
        out = self.temp / "new"
        before = snapshot(self.source)
        self.assertEqual(b.publish(out, self.root, root=self.source).read_bytes(), self.content)
        self.assertEqual(set(snapshot(out)), {b.FILE, "SHA256SUMS.txt"})
        for path in (out, self.root/"unexpected", self.source/"unexpected"):
            with self.assertRaises(ValueError):
                b.publish(path, self.root, root=self.source)
        self.assertEqual(before, snapshot(self.source))

    def test_strict_baseline_metadata_and_payload(self):
        for key in (b.API, b.INSPECTOR, b.UI+"desk.css", b.UI+"unchanged.css", *b.LESSON):
            path = self.source / key
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.subTest(key=key), self.assertRaises(ValueError):
                b.package(self.root, root=self.source)
            path.write_bytes(raw)
        with self.assertRaises(ValueError):
            b.package(self.old["Portable"] + b"\n", root=self.source)
        with patch.dict(b.TARGETS, Portable="0"*64), self.assertRaises(ValueError):
            b.package(self.root, root=self.source)
        for path in (self.root / b.REVIEW, self.root / (b.UI+"extra.txt"),
                     self.root / (b.UI+"unchanged.css"), self.folder / "patch.json",
                     self.folder / "payload" / b.REVIEW, self.folder / "payload" / "unknown.txt"):
            prior = path.read_bytes() if path.exists() else None
            path.write_bytes(b"conflicting")
            before = snapshot(self.root)
            with self.subTest(file=path.name), self.assertRaises(ValueError):
                self.p.apply(self.root)
            self.assertEqual(snapshot(self.root), before)
            if prior is None:
                path.unlink()
            else:
                path.write_bytes(prior)

    def test_provided_kit_rejects_unknown_or_modified_skill_files(self):
        root = self.root
        for key in (b.UI+"other.js", b.UI+"unchanged.css"):
            path = root / key
            old = path.read_bytes() if path.exists() else None
            path.write_bytes(b"unregistered")
            with self.assertRaises(ValueError):
                b.package(root, root=self.source)
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)

    def test_linked_source_and_redirected_target_metadata_are_rejected(self):
        # Hosts may deny creating actual links. Model the two relevant Windows stat fields.
        root = self.root
        original = Path.stat
        before = snapshot(root)

        def linked(path, *args, **kwargs):
            info = original(path, *args, **kwargs)
            if path != self.source/b.INSPECTOR and path != root/b.API:
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_size=info.st_size,
                                   st_nlink=2, st_file_attributes=info.st_file_attributes)

        with patch.object(Path, "stat", linked), patch.object(Path, "lstat", linked):
            with self.assertRaises(ValueError):
                b.project_manifest(self.old["Portable"], root=self.source)
            with self.assertRaises(ValueError):
                self.p.apply(root)

        lstat = Path.lstat

        def junction(path):
            info = lstat(path)
            if path != root / b.UI:
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)

        with patch.object(Path, "lstat", junction), self.assertRaises(ValueError):
            self.p.apply(root)
        self.assertEqual(snapshot(root), before)

    def test_pending_history_and_cross_version_locks(self):
        p, root = self.p, self.root
        for version in (r3.VERSION, r4.VERSION):
            path = root / ("module-state-" + version + ".json")
            old = path.read_bytes()
            path.write_bytes(b.encode(dict(json.loads(old), state="restore")))
            before = snapshot(root)
            with self.assertRaises(ValueError):
                p.apply(root)
            self.assertEqual(snapshot(root), before)
            path.write_bytes(old)
        for version in (r3.VERSION, r4.VERSION, b.VERSION):
            before = snapshot(root)
            with p.exclusive(root, version), self.assertRaises(ValueError):
                p.apply(root)
            self.assertEqual(snapshot(root), before)
        transaction = p.transaction

        def locked(*args):
            for v in (r3.VERSION, r4.VERSION, b.VERSION):
                with self.assertRaises(ValueError), p.exclusive(root, v):
                    self.fail("acquired a second lock")
            transaction(*args)

        with patch.object(p, "transaction", side_effect=locked) as check:
            p.apply(root)
            p.apply(root, restore=True)
        self.assertEqual(check.call_count, 2)

    def test_restore_preserves_local_edits_and_rejects_damaged_backup(self):
        self.p.apply(self.root)
        for path in (self.root/b.REVIEW, self.root/self.p.BACKUP/b.API):
            old = path.read_bytes()
            path.write_bytes(old+b"changed")
            before = snapshot(self.root)
            with self.assertRaises(ValueError):
                self.p.apply(self.root, restore=True)
            self.assertEqual(before, snapshot(self.root))
            path.write_bytes(old)

    def test_manifest_failure_rolls_back_new_and_replaced_files(self):
        p, root = self.p, self.root
        original = p.write

        def fail(path, *args):
            if path == root / b.MANIFEST:
                raise OSError("simulated failure")
            original(path, *args)

        for restore in (False, True):
            before = snapshot(root)
            with patch.object(p, "write", side_effect=fail), self.assertRaises(OSError):
                p.apply(root, restore=restore)
            after = snapshot(root)
            if not restore:
                after = {k: v for k, v in after.items() if not k.startswith(p.BACKUP + "/")}
            self.assertEqual(after, before)
            p.apply(root, restore=restore)

    def test_interruption_can_continue_in_either_direction(self):
        p, root = self.p, self.root
        old, new = self.old["Portable"], self.new["Portable"]
        p.apply(root)
        for state, restore in (("apply", False), ("restore", True), ("apply", True)):
            if state == "apply":
                (root/b.MANIFEST).write_bytes(old)
                (root/b.REVIEW).write_bytes(self.delta[b.REVIEW])
            else:
                (root/b.REVIEW).unlink()
            (root / p.JOURNAL).write_bytes(p.journal(old, new, state))
            p.apply(root, restore=restore)
            self.assertEqual((root / b.MANIFEST).read_bytes(), old if restore else new)
            self.assertEqual((root / b.REVIEW).exists(), not restore)

    def development_fixture(self):
        release = self.temp / "original.zip"
        raw = archive(r3.KIT, self.assets | {"不要复制/个人项目.3dp": b"private"})
        release.write_bytes(raw)
        third = archive(r3.FOLDER, {"payload/"+r3.EXE: b"r3 desktop"})
        fourth = b"r4 placeholder"
        sums = (f"{b.digest(raw)}  {r3.KIT}-Portable.zip\n"
                f"{b.digest(third)}  {r3.FILE}\n"
                f"{b.digest(fourth)}  {r4.FILE}\n").encode("ascii")
        put(self.source, {"SHA256SUMS.txt": sums, b.MANIFEST: b"preserve r2"})
        self.enterContext(patch.object(b, "public_base", return_value=(self.old["Portable"], third, fourth)))
        self.enterContext(patch.object(b.previous, "SUMS_SHA", b.digest(sums)))
        self.enterContext(patch.object(prepare, "EXTRA_NAMES_SHA", b.digest(b.encode(sorted(self.support)))))
        out = self.source / "dist" / "developer"
        out.parent.mkdir()
        return release, out

    def test_development_kit_restores_historical_exe_and_single_review_page(self):
        release, dest = self.development_fixture()
        before = snapshot(self.source)
        self.assertEqual(prepare.prepare(release, dest, root=self.source), dest)
        result = snapshot(dest)
        self.assertEqual(result[b.MANIFEST], self.new["Portable"])
        self.assertEqual(result[b.REVIEW], self.delta[b.REVIEW])
        self.assertEqual(result[r3.EXE], b"r3 desktop")
        self.assertNotIn(b.INSPECTOR, result)
        self.assertEqual(set(result), set(json.loads(self.new["Portable"])["files"]) |
                         set(self.support) | {r3.FILE, r4.FILE, "SHA256SUMS.txt", b.MANIFEST})
        self.assertEqual({k: v for k, v in snapshot(self.source).items() if not k.startswith("dist/")}, before)
        with self.assertRaises(ValueError):
            prepare.prepare(release, dest, root=self.source)
        self.assertEqual(result, snapshot(dest))

    def test_development_failure_leaves_no_partial_kit(self):
        release, dest = self.development_fixture()
        for key in ("tests/test_extra.py", b.UI+"unchanged.css"):
            file = self.source / key
            saved = file.read_bytes() if file.is_file() else None
            file.write_bytes(b"bad")
            before = snapshot(self.source)
            with self.assertRaises(ValueError):
                prepare.prepare(release, dest, root=self.source)
            self.assertEqual(snapshot(self.source), before)
            if saved is None:
                file.unlink()
            else:
                file.write_bytes(saved)
        release.write_bytes(b"bad archive")
        with self.assertRaises(ValueError):
            prepare.prepare(release, dest, root=self.source)
        self.assertEqual(list(dest.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
