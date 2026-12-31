"""Build a reversible r11 -> r12 delta from plain sources and pinned inventory digests."""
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
R11_TOOL_SHA = "fb0a5d346bb096c7f30a6798ccb2a25b0a0bac0f7c1719084f6a4384eb4de925"


def _previous():
    # r11 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r11_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r11 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r11 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R11_TOOL_SHA:
        raise ValueError("r11 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r12"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R11 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Exact release paths. Never collect a whole scripts or skill directory as payload.
STANDARDS = UI + "cad_standards.json"
SKILL = "skills/mining-cad/SKILL.md"
NEW = {UI + "cad_clearance.py"}
REQUIRED_EDITS = {API, SKILL, *LESSON, STANDARDS} | {UI + name for name in (
    "cad_sheet.js", "cad_ai.py", "cad_check.js", "cad_appearance.js", "cad_appearance.css",
    "cad_standards.py", "cad_plot.py", "cad_assess.py", "cad_trial.py", "cad_trial.js", "cad_trial.css")}
EDIT = REQUIRED_EDITS.copy()
MUST = REQUIRED_EDITS | NEW
REVIEW_CLIENTS = {API, UI + "cad_sheet.js"}
# Keep the installed r11 reader byte for byte. Ship neither a copy nor a replacement.
REVIEW_SHA = previous.REVIEW_SHA
TARGETS = {
    "Portable": "7edab2c2b08cc852f3889c725aae34f4be943dbd9f0a40e652a83c9cb7d85a83",
    "Complete": "62cb7f94c29e573edf46966502f5018576d4076185162e6e9e8d9cc1ad7507f2"
}
FILES = {
    "examples/dual/README.md": "4863d864a69c36f66c99406fc3d04675d66bd7cfd962895ed18bda9b52c2adcc",
    "examples/dual/start.py": "e487883a9a4af1b81a76f6c55e234ac398be7d8b5ef74eb952965de70889373c",
    "skills/mining-cad/SKILL.md": "53dcfa477e42c4f5a262221386db1c5aefe8e6606c7374c3eace01ea6fed56fb",
    "skills/mining-cad/scripts/cad_ai.py": "9e96459fc80ea948139ecaabd1eb8ad64256852b78e6624b0a21d99659c3bea1",
    "skills/mining-cad/scripts/cad_appearance.css": "d7a3e0ac61e4252bc6b7364158f114442df6d6710c0b17936347288cfc489e53",
    "skills/mining-cad/scripts/cad_appearance.js": "d4b0c0a526f7bf62ce9f8accf9e380fb1a7a16c057f9ec5738036a45702e0e67",
    "skills/mining-cad/scripts/cad_assess.py": "59905381c4596e8141729e2f0b027f696b63e63d2f471deb0bf48d1a3464faea",
    "skills/mining-cad/scripts/cad_check.js": "0b4f05cc78726ca047d7936ce639b9ac791b452b306f771683700fda60b12dd2",
    "skills/mining-cad/scripts/cad_clearance.py": "d69bdb674c2fb77d420d1c61e8061f54a5d8d31d025fd7d59232a21e874339ad",
    "skills/mining-cad/scripts/cad_plot.py": "91a9148fd1b54be57094832e5333fe5c6ba1cfe482ab759d37fef92596c3713b",
    "skills/mining-cad/scripts/cad_sheet.js": "5d7589102a825c2b09b4bcf8e4632a8cceda59fb013b933259fed8750d11e7e1",
    "skills/mining-cad/scripts/cad_standards.json": "48610c4f1820bccc07759937321a65295135b02df74ba4c5ea523aaeefcfa012",
    "skills/mining-cad/scripts/cad_standards.py": "d2e9a301972ecf67fcaed6273e3434559c6ed8a689a519b68bf388ad8429f59a",
    "skills/mining-cad/scripts/cad_trial.css": "843050d140b2521988136cb958f402af5d57e8248db64dc878eb76a72bf84220",
    "skills/mining-cad/scripts/cad_trial.js": "475be4d1e13d8244356982d45c68657e1e312d53562f6640e6e00555b966260e",
    "skills/mining-cad/scripts/cad_trial.py": "33bc871ac9af0d02cc70fda50815ea629019246d2c3189ffbfac7633e9dd0efb",
    "skills/mining-cad/scripts/desk_api.py": "32e0dba94ff28298d9995bfb846f770da8faed44f433099755a90f0a58b3837f",
    "启动双案例.cmd": "e05fe038d01ee0e0dfae341dab25b077c7a0c9e4aadaeb4be1f1cd55517909ca"
}


def builder(revision):
    """Find the pinned builder by release number, rejecting a gap in the chain."""
    require(5 <= revision <= 11, "需要 r5 至 r11 的构建工具。")
    link = previous
    for number in range(11, revision - 1, -1):
        require(link.VERSION == f"2.9.16-r{number}", "更新构建工具版本链不符。")
        if number == revision:
            return link
        link = link.previous


def public_base(root):
    """Derive r11 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R11["Portable"], "无法重建正式 r11 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R11.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r11 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            doc["files"].get(REVIEW) == REVIEW_SHA == previous.REVIEW_SHA and EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r11 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R11) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and REVIEW not in FILES and
            REVIEW_SHA == previous.REVIEW_SHA and REVIEW not in EDIT | NEW and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r12 两版目标或变更文件未经核定。")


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


def _reject_number(value):
    raise ValueError("标准索引包含无效数值。" + value)


def project(r11_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r11_source, root)
    old, changes = doc["files"], {}
    require(digest(read(root / INSPECTOR)) == REVIEW_SHA == old[REVIEW], "离线复核工具与 r11 不一致。")
    for key in sorted(EDIT | NEW):
        data = read(root / key)
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        text = data.decode("utf8")
        if key in LESSON:
            check_lesson(key, old[key], data)
        if key in REVIEW_CLIENTS:
            field = r"(?m)^\s*_INSPECTOR_SHA\s*=\s*" if key == API else r"link\?\.sha256\s*===\s*"
            references = re.findall(field + r"""["']([0-9a-f]{64})["']""", text)
            require(references == [REVIEW_SHA] and text.count(REVIEW_SHA) == 1,
                    "复核工具引用的摘要未同步。" + key)
        if key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r12'") == 1, "工作台版本标识不符。")
        if digest(data) == old.get(key):
            continue
        r3.scan(key, data)
        if key.endswith(".py"):
            compile(text, key, "exec")
        if key == STANDARDS:
            standards = json.loads(text, object_pairs_hook=unique, parse_constant=_reject_number)
            require(isinstance(standards, dict) and standards.get("schema") == "mining-cad-standards/1",
                    "制图标准索引格式不符。")
        changes[key] = data
    require(MUST <= changes.keys(), "缺少必要的 r12 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r12 源文件或目标清单校验失败。")
    # Candidate pins must not hide unlisted edits or changes to the teaching tree.
    _check_source(root, old | hashes)
    r3.check_dual(root)
    return result, changes


def project_manifest(r11=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r11, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r11 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r10 release.", "Requires the exact r11 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R10), bases(R11))
    # Each release between r3 and r10 already has a pinned base and target in its successor.
    pins = {2: r3.R2, 3: r4.R3, 4: builder(5).R4, 5: builder(6).R5,
            6: builder(7).R6, 7: builder(8).R7, 8: builder(9).R8, 9: builder(10).R9, 10: previous.R10}
    history = {}
    for edition in sorted(R11):
        history[edition] = {
            f"2.9.16-r{n}": dict(version=f"2.9.16-r{n}", base=pins[n-1][edition], target=pins[n][edition],
                                  state="installed")
            for n in range(3, 11)
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R10[edition],
                                                  target=R11[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r12_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r11=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r11, (str, Path)) and ordinary(r11).is_dir():
        verify_kit(ordinary(r11), root)
    _, changes = project(r11, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = builder(5)
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r11")
    members = {"patch.json": config, "apply_r12_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r12_update.py").replace("2.9.16-r2", previous.VERSION)
    for name, mode in (("Check", "check"), ("Update", "apply"), ("Check-Restore", "check-restore"),
                       ("Restore", "restore")):
        members[name + ".cmd"] = cmd.replace("ACTION", mode).replace("\n", "\r\n").encode()
    members.update({"payload/" + k: v for k, v in changes.items()})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(members.items()):
            entry = zipfile.ZipInfo(FOLDER + "/" + name, (2027, 1, 1, 0, 0, 0))
            entry.create_system = 0
            entry.external_attr = 0x20
            z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(buf) as z:
        require(len(z.infolist()) == len(members) and
                all(z.read(FOLDER + "/" + k) == v for k, v in members.items()), "更新包回读未通过。")
    return buf.getvalue()


def publish(output, r11=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r11, (str, Path)):
        base = ordinary(r11)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r11, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r12-") as tmp:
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
    ap.add_argument("--r11", type=Path, help="可选，正式 r11 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r12", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r11))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
