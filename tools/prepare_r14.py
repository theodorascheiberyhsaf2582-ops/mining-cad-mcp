"""Restore an isolated Windows r14 developer kit from an original, verified release."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).absolute().parents[1]
spec = importlib.util.spec_from_file_location("build_r14_update", ROOT / "tools/build_r14_update.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
utility = build.utility
# Sorted developer-only paths, pinned independently from the release payload.
EXTRA_NAMES_SHA = "a74bf5638248bde450d4b54a120b4e7b49cbb0890d801d5f7eef8252532e3317"


def support_names(root, files):
    names = set(build.builder(5).previous.support_names(root, files))
    for key in ("README.md", "docs/drawing-review.md", *(f"docs/r{revision}.md" for revision in range(5, 15))):
        if build.ordinary(root / key).is_file():
            names.add(key)
    return sorted(names)


def prepare(release, output, *, root=ROOT):
    b = build
    b.require(os.name == "nt", "须在 Windows 上创建独立开发目录。")
    b.check_pins()
    root, release = b.ordinary(root), b.ordinary(release)
    dest = utility.destination(root, b.ordinary(output))
    base, patch3, patch4 = b.public_base(root)
    manifest, changes = b.project(base, root)
    files = json.loads(manifest, object_pairs_hook=b.unique)["files"]
    sums = b.read(root / "SHA256SUMS.txt")
    b.require(b.digest(sums) == b.builder(5).previous.SUMS_SHA, "原版发行包摘要列表不匹配。")
    restore = utility.helper("restore_runtime")
    excluded = restore.assets(files)
    support = support_names(root, files)
    b.require(b.digest(b.encode(support)) == EXTRA_NAMES_SHA, "开发支持文件缺失或有未登记的文件。")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".prepare-r14-") as tmp:
        stage = Path(tmp) / "kit"
        for key, expected in files.items():
            if key not in excluded:
                source = b.INSPECTOR if key == b.REVIEW else key
                data = changes[key] if key in changes else b.read(root / source)
                b.require(b.digest(data) == expected, "源码与目标清单不一致。" + key)
                utility.put(stage, key, data)
        extra = {}
        for key in support:
            data = b.read(root / key)
            utility.put(stage, key, data)
            extra[key] = b.digest(data)
        for key, data in ((b.r3.FILE, patch3), (b.r4.FILE, patch4), (b.MANIFEST, manifest),
                          ("SHA256SUMS.txt", sums)):
            utility.put(stage, key, data)
            extra[key] = b.digest(data)
        # Stage the verified r3 desktop from the original public update
        # before restoring the remaining assets from the original distribution.
        restore.ROOT = stage
        exe = restore.DESKTOP[0]
        temporary = Path(tmp) / "desktop"
        restore.extract_r3_desktop({exe: temporary})
        desktop = b.read(temporary)
        b.require(b.digest(desktop) == files[exe], "桌面程序与 r14 清单不一致。")
        utility.put(stage, exe, desktop)
        restore.restore(release)
        b.require(not restore.missing(files | extra), "开发目录写入校验失败。")
        b.require(restore.check_parents(dest) and not os.path.lexists(dest), "输出目录已被占用。")
        stage.rename(dest)
    return dest


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("release", type=Path, help="原始 Windows x64 Portable 或 Complete ZIP")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "workbench-r14", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已准备独立 r14 开发目录", prepare(args.release, args.output))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
