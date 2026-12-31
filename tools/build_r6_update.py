"""Build a reversible r5 -> r6 delta from plain sources and pinned inventory digests."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import zipfile

ROOT = Path(__file__).absolute().parents[1]
R5_TOOL_SHA = "4a5a11577f4e4654d4d1d0251d926b182aa24a2572e63537f59245833848f07d"


def _previous():
    # r5 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r5_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r5 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r5 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R5_TOOL_SHA:
        raise ValueError("r5 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.previous.previous
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r6"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R5 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
NEW = {UI + "cad_pit_section.py", UI + "cad_longitudinal.py"}
EDIT = previous.EDIT | {REVIEW}
MUST = previous.MUST | {REVIEW} | NEW
# Release review pins. Empty values disable packaging and developer-kit creation.
REVIEW_SHA = "c9b90ebe59a8a1c33a39c5846d868b1789144d4df9a9db484844818a33e0a658"
TARGETS = {
    "Portable": "7532cc8afa8b5d046bd491de5196ac5fbcd2144e7c59e0ba702669822c052d25",
    "Complete": "4cee1f92ededb34e9152e36a4722d38cb0da14928a7d6532872c985a3e40f3ec"
}
FILES = {
    "examples/dual/README.md": "80b61f99f9f2e05876a3ba471d73b53d9bd9c474109410bd6f0514008fa8922c",
    "examples/dual/start.py": "2e300a210620a51aecb7a525664306c5e9b4096b9be645d193754bd4c6145851",
    "skills/mining-cad/scripts/cad_longitudinal.py": "6a94c0d9544728d596c0cf95016acb7f58d7a891e6f004434de45256bd79913d",
    "skills/mining-cad/scripts/cad_pit_section.py": "580dc9f0eedb70c64e6006a703f7a7bb80a8e1f3a6be96d9ac7edab97407895e",
    "skills/mining-cad/scripts/cad_plot.py": "91e697a5e7127aac297c3ea50df1b4f4aa3cdcd68379d3e8c60be0793e0762a8",
    "skills/mining-cad/scripts/cad_review.html": "c9b90ebe59a8a1c33a39c5846d868b1789144d4df9a9db484844818a33e0a658",
    "skills/mining-cad/scripts/cad_sheet.js": "c48458439895cf0d29e39280bfa662ec0a8a9dbcdf1550fed8f93441f538a240",
    "skills/mining-cad/scripts/cad_sheet.py": "27cd8803ab7b97b9bdae93a9133a6fb23d05d1d3bd155999f95e8c621fe76ae8",
    "skills/mining-cad/scripts/desk.js": "b212b24ef4299b933e42d296e17b4e2e698a03db56b1c0250151a8720f9d0902",
    "skills/mining-cad/scripts/desk_api.py": "b6e05bd1fe8a90c463c538131587f3aba0c9a17c288b7e6d004969740a2a02ff",
    "skills/mining-cad/scripts/project_shelf.css": "a0f53196ad2f1b2aa94787388c36533b4d099792bfa44398cfd17be6b83032c2",
    "skills/mining-cad/scripts/project_shelf.js": "1939415c85f80c9bcd031cefa9af9b71ca5e9037de8b8691539f7e130c0d2fd4",
    "启动双案例.cmd": "0f24d05ced0d717aa595c2bd1662a2d5fb1cc95c192884c8268f081b51127976"
}


def public_base(root):
    """Derive r5 from public r4 metadata. No r5 archive or historical source tree needed."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R5["Portable"], "无法重建正式 r5 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R5.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r5 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r5 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    restored = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        new = "依次完成 r3、r4、r5、r6 更新。".encode()
        require(restored.count(new) == 1, "双案例升级顺序不符。")
        restored = restored.replace(new, "依次完成 r3、r4、r5 更新。".encode())
    require(digest(restored) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R5) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and FILES.get(REVIEW) == REVIEW_SHA and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r6 两版清单或文件摘要尚未核定，不能打包。")


def project(r5_source, root, *, verify=True):
    """Build in memory. Only maintainers reviewing new hashes may omit release validation."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r5_source, root)
    old = doc["files"]
    changes = {}
    for key in sorted(EDIT | NEW):
        data = read(root / (INSPECTOR if key == REVIEW else key))
        if key == REVIEW and (verify or REVIEW_SHA):
            require(digest(data) == REVIEW_SHA, "CAD 审阅器与核定源码不一致。")
        elif key in LESSON:
            check_lesson(key, old[key], data)
        elif key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r6'") == 1, "工作台版本标识不符。")
        if digest(data) == old.get(key):
            continue
        r3.scan(key, data)
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        if key.endswith(".py"):
            compile(data.decode("utf8"), key, "exec")
        changes[key] = data
    require(MUST <= changes.keys(), "r6 缺少必需的出图、审阅或双案例更新。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r6 源文件或目标清单校验失败。")
        # The inspector is mapped from its single public source, never from skills/.
        checkout = {k: v for k, v in old.items() if k != REVIEW}
        previous._check_source(root, checkout | {k: hashes[k] for k in NEW})
        r3.check_dual(root)
    return result, changes


def project_manifest(r5=None, *, root=ROOT):
    """Calculate candidate inventory bytes, without writing files or producing a package."""
    return project(r5, root, verify=False)[0]


def engine(root, spec, config):
    """Extend the pinned r5 transaction engine with one more journal and lock."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r4 release.", "Requires the exact r5 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R4), bases(R5))
    history = {}
    for edition in sorted(R5):
        history[edition] = {
            version: dict(version=version, base=old[edition], target=new[edition], state="installed")
            for version, old, new in ((r3.VERSION, r3.R2, r4.R3), (r4.VERSION, r4.R3, previous.R4))
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R4[edition],
                                                  target=R5[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r6_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r5=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r5, (str, Path)) and ordinary(r5).is_dir():
        verify_kit(ordinary(r5), root)
    _, changes = project(r5, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    info = previous.INFO.replace(previous.VERSION, VERSION).replace("r4", "r5")
    members = {"patch.json": config, "apply_r6_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r6_update.py").replace("2.9.16-r2", previous.VERSION)
    for name, mode in (("Check", "check"), ("Update", "apply"), ("Check-Restore", "check-restore"),
                       ("Restore", "restore")):
        members[name + ".cmd"] = cmd.replace("ACTION", mode).replace("\n", "\r\n").encode()
    members.update({"payload/" + k: v for k, v in changes.items()})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(members.items()):
            entry = zipfile.ZipInfo(FOLDER + "/" + name, (2026, 12, 31, 0, 0, 0))
            entry.create_system = 0
            entry.external_attr = 0x20
            z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(buf) as z:
        require(len(z.infolist()) == len(members) and
                all(z.read(FOLDER + "/" + k) == v for k, v in members.items()), "更新包回读未通过。")
    return buf.getvalue()


def publish(output, r5=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r5, (str, Path)):
        base = ordinary(r5)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r5, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r6-") as tmp:
        stage = Path(tmp) / "ready"
        expected = {FILE: content, "SHA256SUMS.txt": (digest(content) + "  " + FILE + "\n").encode("ascii")}
        for key, data in expected.items():
            utility.put(stage, key, data)
        require(all(read(stage / k) == v for k, v in expected.items()), "更新包写入校验失败。")
        require(restore.check_parents(dest) and not os.path.lexists(dest), "输出目录已被占用。")
        stage.rename(dest)
    return dest / FILE


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--r5", type=Path, help="可选，正式 r5 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r6", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r5))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
