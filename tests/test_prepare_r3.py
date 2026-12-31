"""Exercise the offline developer-tree builder with miniature, disposable Windows kits."""
import importlib.util
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import zipfile

TOOL = Path(__file__).resolve().parents[1] / "tools" / "prepare_r3.py"
spec = importlib.util.spec_from_file_location("prepare_r3", TOOL)
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
b = prepare.build


def archive(prefix, files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for key, data in files.items():
            z.writestr(prefix + "/" + key, data)
    return stream.getvalue()


def hashes(files):
    return {key: b.digest(data) for key, data in files.items()}


def write_fixture(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")}


@unittest.skipUnless(os.name == "nt", "Windows non-replacing directory rename")
class DeveloperTree(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.temp / "源码"
        self.dest = self.root / "dist" / "开发测试"
        self.dest.parent.mkdir(parents=True)
        self.release = self.temp / "original.zip"
        self.restore = prepare.helper("restore_runtime")
        self.enterContext(patch.object(prepare, "helper", return_value=self.restore))
        self.enterContext(patch.object(self.restore, "print", create=True))
        self.runtime = self.restore.RUNTIME + "python.exe"
        self.assets = {name: b"base " + name.encode() for name in self.restore.DESKTOP}
        self.assets[self.runtime] = b"base interpreter"
        original = self.assets | {"manage.py": b"manager", b.UI+"desk_api.py": b"old",
                                  "skills/3dmine-control/SKILL.md": b"skill",
                                  "examples/yunxiu/west_check.py": b"verified release file"}
        changes = {name: b"new " + name.encode() for name in b.MUST}
        old = dict(id="3dmine-control", version="2.9.16", patch="2.9.16-r2", files=hashes(original))
        self.base = b.encode(old)
        self.files = original | changes
        self.manifest = b.encode(dict(old, patch=b.VERSION, files=hashes(self.files)))
        self.config = dict(version=b.VERSION, files=hashes(changes),
                           targets=dict(Portable=b.digest(self.manifest)))
        self.patch = archive(b.FOLDER, {"patch.json": b.encode(self.config)} |
                             {"payload/"+k: v for k, v in changes.items()})
        self.enterContext(patch.dict(b.R2, Portable=b.digest(self.base)))
        self.enterContext(patch.object(b, "TEMPLATE", b.digest(changes[b.UI+"cad_template.dxf"])))
        self.enterContext(patch.object(prepare, "PATCH_SHA", b.digest(self.patch)))
        self.enterContext(patch.object(prepare, "SUMS_SHA", ""))
        self.support = {"tools/test_nonroad.py": b"runner", "tests/test_example.py": b"tests",
                        "tests/test_example.mjs": b"js", "desktop/MiningDesk.cs": b"desktop",
                        "examples/yunxiu/verify.py": b"lesson"}
        names = b.digest(b.encode(sorted(self.support)))
        self.enterContext(patch.object(prepare, "EXTRA_NAMES_SHA", names))
        for key, data in (self.files | self.support).items():
            if key not in self.assets:
                write_fixture(self.root, key, data)
        write_fixture(self.root, b.MANIFEST, self.base)
        write_fixture(self.root, b.FILE, self.patch)
        self.bundle(self.assets)

    def bundle(self, assets, edition="Portable"):
        raw = archive(b.KIT, assets | {"个人项目/private.3dp": b"not part of the kit"})
        self.release.write_bytes(raw)
        self.sums = (f"{b.digest(raw)}  {b.KIT}-{edition}.zip\n"
                     f"{b.digest(self.patch)}  {b.FILE}\n").encode("ascii")
        prepare.SUMS_SHA = b.digest(self.sums)
        (self.root / "SHA256SUMS.txt").write_bytes(self.sums)

    def run_build(self, dest):
        return prepare.prepare(self.release, dest, root=self.root)

    def reject(self, dest):
        before = snapshot(self.temp)
        with self.assertRaises((ValueError, OSError, KeyError, zipfile.BadZipFile)):
            self.run_build(dest)
        self.assertEqual(snapshot(self.temp), before)

    def test_clean_dist_and_external_output_use_pinned_sources_only(self):
        for name in ("双案例工作区/mine.3dp", "work/personal.dxf", "dist/other/personal.py",
                     "examples/yunxiu/notes/private.json", "examples/yunxiu/model.3dp",
                     "tests/隔离-abc/test_private.py", "tests/local.json", "tools/cache/debug.py",
                     self.runtime, b.EXE):
            write_fixture(self.root, name, b"keep private")
        for edition, dest in (("Portable", self.dest), ("Complete", self.temp / "外部")):
            with self.subTest(edition=edition):
                self.bundle(self.assets, edition)
                before = snapshot(self.root)
                self.assertEqual(self.run_build(dest), dest)
                actual = {k: v for k, v in snapshot(dest).items() if v is not None}
                expected = self.files | self.support | {
                    b.FILE: self.patch, b.MANIFEST: self.manifest, "SHA256SUMS.txt": self.sums}
                self.assertEqual(actual, expected)
                remaining = {k: v for k, v in snapshot(self.root).items()
                             if not (self.root / k).is_relative_to(dest)}
                self.assertEqual(remaining, before)

    def test_existing_targets_and_checkout_paths_are_untouched(self):
        write_fixture(self.root, "dist/occupied", b"keep")
        write_fixture(self.root, "dist/used/notes.txt", b"keep")
        (self.root / "dist/empty").mkdir()
        for name in ("tests/new", "new", "dist/deeper/new", "dist/../escaped",
                     "dist/occupied", "dist/used", "dist/empty"):
            with self.subTest(name=name):
                self.reject(self.root / name)

    def test_reject_changed_baseline_update_sums_release_and_source(self):
        for path in (self.root / b.MANIFEST, self.root / b.FILE, self.root / "SHA256SUMS.txt",
                     self.release, self.root / "manage.py", self.root / b.TERRAIN):
            with self.subTest(file=path.name):
                data = path.read_bytes()
                path.write_bytes(data + b"\n")
                try:
                    self.reject(self.dest)
                finally:
                    path.write_bytes(data)

    def test_reject_wrong_target_or_unapproved_inventory_even_with_matching_outer_digest(self):
        extra = {"work/model.3dp": b.digest(b"mine")}
        altered = json.loads(self.manifest)
        altered["files"].update(extra)
        for config in (dict(self.config, targets=dict(Portable=b.digest(self.base))),
                       dict(self.config, files=self.config["files"] | extra,
                            targets=dict(Portable=b.digest(b.encode(altered))))):
            raw = archive(b.FOLDER, {"patch.json": b.encode(config)})
            with patch.object(prepare, "PATCH_SHA", b.digest(raw)), self.assertRaises(ValueError):
                prepare.portable(self.base, raw)

    def test_reject_missing_components_and_extra_lesson_models(self):
        self.bundle({k: v for k, v in self.assets.items() if k != self.runtime})
        self.reject(self.dest)
        self.bundle(self.assets)
        lesson = self.root / b.TERRAIN
        lesson.unlink()
        self.reject(self.dest)
        lesson.write_bytes(self.files[b.TERRAIN])
        write_fixture(self.root, b.PIT+"采场/private.3dp", b"local model")
        self.reject(self.dest)

    def test_missing_or_additional_support_files_stop_the_build(self):
        name = "examples/yunxiu/verify.py"
        (self.root / name).unlink()
        self.reject(self.dest)
        write_fixture(self.root, name, self.support[name])
        write_fixture(self.root, "examples/yunxiu/private.json", b"personal")
        self.reject(self.dest)

    def test_source_hardlink_is_rejected_even_with_matching_bytes(self):
        # Simulate the metadata on hosts without permission to create a hard link.
        path = self.root / "manage.py"
        lstat = Path.lstat

        def linked(p):
            info = lstat(p)
            if p != path:
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_size=info.st_size, st_nlink=2,
                                   st_file_attributes=info.st_file_attributes)

        with patch.object(Path, "lstat", linked):
            self.reject(self.dest)

    def test_interrupted_extraction_discards_partial_build(self):
        publish = self.restore.publish

        def stop(part, path):
            publish(part, path)
            raise InterruptedError("synthetic cancellation")

        before = snapshot(self.temp)
        with patch.object(self.restore, "publish", side_effect=stop), self.assertRaises(InterruptedError):
            self.run_build(self.dest)
        self.assertEqual(snapshot(self.temp), before)

    def test_final_validation_rejects_corruption_before_publish(self):
        restore = self.restore.restore

        def damage(path):
            restore(path)
            (self.restore.ROOT / "manage.py").write_bytes(b"changed after extraction")

        with patch.object(self.restore, "restore", side_effect=damage):
            self.reject(self.dest)

    def test_existing_directory_claimed_during_build_wins(self):
        restore = self.restore.restore

        def claim(path):
            restore(path)
            write_fixture(self.dest, "notes.txt", b"other owner")

        with patch.object(self.restore, "restore", side_effect=claim), self.assertRaises(ValueError):
            self.run_build(self.dest)
        self.assertEqual(snapshot(self.dest), {"notes.txt": b"other owner"})
        self.assertEqual(list(self.dest.parent.iterdir()), [self.dest])


if __name__ == "__main__":
    unittest.main()
