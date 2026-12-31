"""Build a reversible r8 -> r9 delta from plain sources and pinned inventory digests."""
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
R8_TOOL_SHA = "e343f1199b103051d8d811eac54397b71d30f9ce7fa40cd8d5f01afa60f0d036"


def _previous():
    # r8 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r8_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r8 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r8 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R8_TOOL_SHA:
        raise ValueError("r8 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r9"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R8 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Only these scripts can be introduced. Review HTML is mapped from INSPECTOR.
NEW = {UI + "cad_style_transfer." + ext for ext in ("py", "js", "css")}
EDIT = {API, REVIEW, *LESSON} | {UI + name for name in (
    "cad_appearance.py", "cad_appearance.js", "cad_appearance.css", "cad_keys.py", "cad_plot.py",
    "cad_sheet.js", "desk.html", "desk.js", "desk_realtime.js", "mine_profile.js", "mine_profile.css",
    "project_shelf.css")}
REVIEW_CLIENTS = {API, UI + "cad_sheet.js"}
MUST = {REVIEW, *REVIEW_CLIENTS, *LESSON} | NEW
REVIEW_SHA = "47493ab8707a6deadb33dbdc607c0ce7d27e6eb1e696c493cb16142173070730"
# Pin both editions and only the approved per-file changes. Full inventories stay local.
TARGETS = {
    "Complete": "5853b8693c4d766e531847ba7cd7858929cc2d28f9299808ff187b053acc7ad4",
    "Portable": "b29491a08af7ed6d5c3b708da7f3a5315d871685501ea7df81869dfed1681eac"
}
FILES = {
    "examples/dual/README.md": "63cd6fd31faef21677ae8fbfab630e237bbc1d3fed484bc8ed8375aad40114a5",
    "examples/dual/start.py": "422a7dd3d7fa9d1671566ba914797cb07b6c9d1320a5eb80c39fd53bb208810e",
    "skills/mining-cad/scripts/cad_appearance.css": "54ad3a9e90c707ed163d6ac2e857bc4c16af0b2fa72b283a7c7ceb259f60e9bc",
    "skills/mining-cad/scripts/cad_appearance.js": "a42ce9eca2f49a642a7279ea4ea5d99de52054d3aaf1fae275b880cf02f2dfd3",
    "skills/mining-cad/scripts/cad_appearance.py": "c3c5e6f51e773252415de34b21d4d7fd8d3d25dbe0eeceae3267a816d66fc06b",
    "skills/mining-cad/scripts/cad_keys.py": "9482a820c21d346dc76f8e38f7a11ab0b81c4e513cacaa8066b9fe9b1bf94348",
    "skills/mining-cad/scripts/cad_plot.py": "97a7a496ccf2489e6929e0f449a982a380e0259731ed2b6aee0befbfeef6954f",
    "skills/mining-cad/scripts/cad_review.html": "47493ab8707a6deadb33dbdc607c0ce7d27e6eb1e696c493cb16142173070730",
    "skills/mining-cad/scripts/cad_sheet.js": "5cc50dfdb50e8dd4b6a661e4f331d1264d6ee117d491049004a084a09c30db44",
    "skills/mining-cad/scripts/cad_style_transfer.css": "bb41f1fd7f834f2a231e7a775ff28fc4b47e60ca12033d9128dba9fd0f004308",
    "skills/mining-cad/scripts/cad_style_transfer.js": "86cc50227f4c56abed4304b00d46cba2295d3bcff8bdc7e08dc5d36f9bd7ee31",
    "skills/mining-cad/scripts/cad_style_transfer.py": "aaca02404e16b8a3a4752e5df77e010beabf4d0fe55463f6c0872670071a84ea",
    "skills/mining-cad/scripts/desk.html": "1723194b3398baba0c2e5f80de0887530f68192a5868a866a64b472c81279ebd",
    "skills/mining-cad/scripts/desk.js": "2ec41adeddb1f4552b4a2989656cc176d92bce00e1a548a4d20568dcd948b4bc",
    "skills/mining-cad/scripts/desk_api.py": "58896c789801933f9e1ae81dd28c1d47c05f7ec46b577de437b49b99f21353bd",
    "skills/mining-cad/scripts/desk_realtime.js": "b928642b8228460dea530ff0fb17a1e0e516dc0c87cdaa293966c09546d3f1ac",
    "skills/mining-cad/scripts/mine_profile.css": "10f485aed4247653793b481dedcc90005c93ff72705b18da4116c9fab38167f5",
    "skills/mining-cad/scripts/mine_profile.js": "3d95185819127252da9a782db731ede757d274c187e9175c08980cb2b3d2bdaa",
    "skills/mining-cad/scripts/project_shelf.css": "fed7e0d0067fe5ba74a9e4b0d7278e8dcc374ba42ca4802048569acb7c921b70",
    "启动双案例.cmd": "8cbb43c07e641e017e5b55bfd86850eb1d9fb9e993910a92225da07a47063a2f"
}


def builder(revision):
    """Find the pinned builder by release number, rejecting a gap in the chain."""
    require(5 <= revision <= 8, "需要 r5 至 r8 的构建工具。")
    link = previous
    for number in range(8, revision - 1, -1):
        require(link.VERSION == f"2.9.16-r{number}", "更新构建工具版本链不符。")
        if number == revision:
            return link
        link = link.previous


def public_base(root):
    """Derive r8 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R8["Portable"], "无法重建正式 r8 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R8.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r8 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r8 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8、r9 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7、r8 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R8) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and FILES.get(REVIEW) == REVIEW_SHA and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r9 两版目标或变更文件未经核定。")


def _check_source(root, files):
    """Keep the offline inspector's single public source. Verify unchanged managed code too."""
    checkout = {key: stamp for key, stamp in files.items() if key != REVIEW}
    utility.helper("apply_module_patch").verify_skill_inventory(root, checkout, ())
    excluded = utility.helper("restore_runtime").assets(files)
    require(files.get(REVIEW) == REVIEW_SHA == digest(read(root / INSPECTOR)),
            "离线图册复核工具摘要不匹配。")
    for key, stamp in checkout.items():
        if key in excluded or key.startswith("教程/") or key == "打开教程.html":
            continue
        r4._verify_file(root / key, stamp)


def project(r8_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r8_source, root)
    old, changes = doc["files"], {}
    for key in sorted(EDIT | NEW):
        data = read(root / (INSPECTOR if key == REVIEW else key))
        if key == REVIEW:
            require(digest(data) == REVIEW_SHA, "CAD 复核工具与核定版本不一致。")
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        text = data.decode("utf8")
        if key in LESSON:
            check_lesson(key, old[key], data)
        if key in REVIEW_CLIENTS:
            require(REVIEW_SHA in text and old[REVIEW] not in text, "复核工具引用的摘要未同步。" + key)
        if key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r9'") == 1, "工作台版本标识不符。")
        if digest(data) == old.get(key):
            continue
        r3.scan(key, data)
        if key.endswith(".py"):
            compile(text, key, "exec")
        changes[key] = data
    require(MUST <= changes.keys(), "缺少必要的 r9 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r9 源文件或目标清单校验失败。")
        _check_source(root, old | hashes)
        r3.check_dual(root)
    return result, changes


def project_manifest(r8=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r8, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r8 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r7 release.", "Requires the exact r8 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R7), bases(R8))
    # Each release between r3 and r7 already has a pinned base and target in its successor.
    pins = {2: r3.R2, 3: r4.R3, 4: builder(5).R4, 5: builder(6).R5,
            6: builder(7).R6, 7: previous.R7}
    history = {}
    for edition in sorted(R8):
        history[edition] = {
            f"2.9.16-r{n}": dict(version=f"2.9.16-r{n}", base=pins[n-1][edition], target=pins[n][edition],
                                  state="installed")
            for n in range(3, 8)
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R7[edition],
                                                  target=R8[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r9_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r8=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r8, (str, Path)) and ordinary(r8).is_dir():
        verify_kit(ordinary(r8), root)
    _, changes = project(r8, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = builder(5)
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r8")
    members = {"patch.json": config, "apply_r9_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r9_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r8=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r8, (str, Path)):
        base = ordinary(r8)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r8, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r9-") as tmp:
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
    ap.add_argument("--r8", type=Path, help="可选，正式 r8 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r9", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r8))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
