"""Build a reversible r6 -> r7 delta from plain sources and pinned inventory digests."""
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
R6_TOOL_SHA = "7206561a4d9c390773fb920fcc6c67ea6b2d8c1d4d483743e3e49c8e41e14147"


def _previous():
    # r6 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r6_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r6 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r6 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R6_TOOL_SHA:
        raise ValueError("r6 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r7"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R6 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
NEW = set()
EDIT = {API, *LESSON} | {UI + n for n in (
    "desk.js", "desk.css", "desk.html", "desk_view.js", "desk_navigation.py",
    "project_shelf.js", "project_shelf.css", "cad_sheet.js", "cad_sheet.py")}
MUST = EDIT
REVIEW_SHA = previous.REVIEW_SHA
TARGETS = {
    "Portable": "963628af85529a7eab250b319fe7cba807d23aebc5ea7711ccb0431f05279c8a",
    "Complete": "055306abcf61d4c347597f044a4a46f9b20bdd35e063369b407facc2ce7579e6"
}
FILES = {
    "examples/dual/README.md": "d586d9799016482c0d60cea0b4d921533e2b4b7758b8623fff82db4993d678f3",
    "examples/dual/start.py": "bf0469d4d6433393f0081d2b44bd1fea24eddbb7f21ef1e2061455d0eac16e1c",
    "skills/mining-cad/scripts/cad_sheet.js": "97c5a6fc2d6d2ab4877f3cb8f394e0596741f8761ab85993d805a5e4672cd4c4",
    "skills/mining-cad/scripts/cad_sheet.py": "aaa94a23ecb56d517ee356028e1f217c791d8e69b2caa333de1b8cc2e44a3c30",
    "skills/mining-cad/scripts/desk.css": "060f21077da4c70200be3999a40622db6f066761aa8b4a566b2f071a4bdf17c6",
    "skills/mining-cad/scripts/desk.html": "f502d419473d79359709f5f9078129518799e62d110f83a8b91336bfd50c9239",
    "skills/mining-cad/scripts/desk.js": "e5ff3cfc709ef10f9b48d093084938e5350d76697db4f8d7112623c90f74d09a",
    "skills/mining-cad/scripts/desk_api.py": "bc22f19b3c35b4d0de4e605f18cab7334a29a87e109a076526d9bb1beb2626f1",
    "skills/mining-cad/scripts/desk_navigation.py": "5f317682f44733c4a2e432ac4c463177790e3264e5b0f9a1153023db0c677414",
    "skills/mining-cad/scripts/desk_view.js": "67535abbccdfe1c9b9c1deb37c8f8a288cc8015ff8a66e9630a702fab40b651d",
    "skills/mining-cad/scripts/project_shelf.css": "6c036fa486f5f23647a5030c4a62472e219730bd1d0681ac5a04bd2557cbbfb7",
    "skills/mining-cad/scripts/project_shelf.js": "0799ad825d342d270d0b18387307287a5306b9170a2d5942bd95ef8ec750bec1",
    "启动双案例.cmd": "0922ec47cde8ecdc471d22adacc2f8fdb7b341cfdf564496e4874a241084e21d"
}


def public_base(root):
    """Derive r6 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R6["Portable"], "无法重建正式 r6 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R6.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r6 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r6 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R6) and len(set(TARGETS.values())) == 2 and
            FILES.keys() == MUST and not NEW and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r7 两版目标或变更文件未经核定。")


def _check_source(root, files):
    """Keep the offline inspector's single public source. Verify unchanged managed code too."""
    checkout = {key: stamp for key, stamp in files.items() if key != REVIEW}
    utility.helper("apply_module_patch").verify_skill_inventory(root, checkout, ())
    excluded = utility.helper("restore_runtime").assets(files)
    require(files.get(REVIEW) == REVIEW_SHA == digest(read(root / INSPECTOR)),
            "离线图册复核工具摘要不匹配。")
    for key, stamp in checkout.items():
        if key in EDIT or key in excluded or key.startswith("教程/") or key == "打开教程.html":
            continue
        r4._verify_file(root / key, stamp)


def project(r6_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r6_source, root)
    old, changes = doc["files"], {}
    for key in sorted(EDIT):
        data = read(root / key)
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        text = data.decode("utf8")
        if key in LESSON:
            check_lesson(key, old[key], data)
        if key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r7'") == 1, "工作台版本标识不符。")
        require(digest(data) != old[key], "缺少本次变更。" + key)
        r3.scan(key, data)
        if key.endswith(".py"):
            compile(text, key, "exec")
        changes[key] = data
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r7 源文件或目标清单校验失败。")
        _check_source(root, old | hashes)
        r3.check_dual(root)
    return result, changes


def project_manifest(r6=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r6, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r6 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r5 release.", "Requires the exact r6 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R5), bases(R6))
    history = {}
    for edition in sorted(R6):
        history[edition] = {
            version: dict(version=version, base=old[edition], target=new[edition], state="installed")
            for version, old, new in ((r3.VERSION, r3.R2, r4.R3),
                                      (r4.VERSION, r4.R3, previous.previous.R4),
                                      (previous.previous.VERSION, previous.previous.R4, previous.R5))
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R5[edition],
                                                  target=R6[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r7_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r6=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r6, (str, Path)) and ordinary(r6).is_dir():
        verify_kit(ordinary(r6), root)
    _, changes = project(r6, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    info = previous.previous.INFO.replace(previous.previous.VERSION, VERSION).replace("r4", "r6")
    members = {"patch.json": config, "apply_r7_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r7_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r6=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r6, (str, Path)):
        base = ordinary(r6)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r6, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r7-") as tmp:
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
    ap.add_argument("--r6", type=Path, help="可选，正式 r6 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r7", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r6))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
