"""Build a reversible r10 -> r11 delta from plain sources and pinned inventory digests."""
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
R10_TOOL_SHA = "2c29ac86b206d586311cf3421093200e21030292147907592dc5e73ee3120d65"


def _previous():
    # r10 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r10_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r10 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r10 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R10_TOOL_SHA:
        raise ValueError("r10 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r11"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R10 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Exact release paths. Never collect a whole scripts or skill directory as payload.
STANDARDS = UI + "cad_standards.json"
SKILL = "skills/mining-cad/SKILL.md"
MCP = {"skills/3dmine-control/scripts/sync_mcp.py", "skills/3dmine-control/scripts/mcp_setup.py"}
NEW = {UI + name for name in ("cad_assess.py", "cad_trial.py", "cad_trial.js", "cad_trial.css")}
REQUIRED_EDITS = {API, SKILL, *MCP, *LESSON, STANDARDS} | {UI + name for name in (
    "cad_sheet.js", "cad_sheet.py", "cad_ai.py", "cad_check.js", "cad_appearance.js",
    "cad_standards.py", "desk.html")}
EDIT = REQUIRED_EDITS | {UI + "desk.js"}
MUST = REQUIRED_EDITS | NEW
REVIEW_CLIENTS = {API, UI + "cad_sheet.js"}
# Keep the installed r10 reader byte for byte. Ship neither a copy nor a replacement.
REVIEW_SHA = previous.REVIEW_SHA
TARGETS = {
    "Portable": "80baf10cd22dda112acab508a5b9e1e3a2e7f0b66905a592ed1fc45f90d7628d",
    "Complete": "76d26af52c2a2ef45746aedfeb7f79cdb4dda9a7f10f1ecff4062048fb00f72b"
}
FILES = {
    "examples/dual/README.md": "c015d12bb199b128da908d56d7ad0560094a61f467e2f4ab66adfd8d36045e10",
    "examples/dual/start.py": "0c71c86b56bcee79d3e11e8188a326f12813537d8392e6d3818b0448a057a7bd",
    "skills/3dmine-control/scripts/mcp_setup.py": "04cbbf33352b814a392d29e35ec044598c73f8ce3e4dea73f81ea3180d8f02fb",
    "skills/3dmine-control/scripts/sync_mcp.py": "e92e5fa86da3e7cac3f77e87f2d1f71e90f0eddab22de7e21a7ea9887282e3e9",
    "skills/mining-cad/SKILL.md": "45046506567a44eb251c4759b91cbf9a082e550d1552b8d8ae6b4bf51e5cbab1",
    "skills/mining-cad/scripts/cad_ai.py": "0f6e5b44ecdc5414fddefa33820ccb027d6d6f6145cd9248c39e39eeeffee0f9",
    "skills/mining-cad/scripts/cad_appearance.js": "900982392c0c03c2fac2dbcd0c0165e4c3614932c5261594f33342330e61299a",
    "skills/mining-cad/scripts/cad_assess.py": "281f50de91170491012a11bf2f61e11ec5795f70fe5c592eeb7806ff99b72ee2",
    "skills/mining-cad/scripts/cad_check.js": "322db42746aa64769b1e83e42c41ae2b2470b7aa581502c95353423b2cd37c45",
    "skills/mining-cad/scripts/cad_sheet.js": "7d9acf0260b310efcfaf563be8471e3269c241d53ccb2c84404a09bd7a7b0a2f",
    "skills/mining-cad/scripts/cad_sheet.py": "8b8f6f23e289cbc4a4de783bf76ddb16fa88db6d58444c955043090a2c12f10f",
    "skills/mining-cad/scripts/cad_standards.json": "481ea13b51313de3c44bb28110d46cc16b9448ccde38e3ccb415fb632a333559",
    "skills/mining-cad/scripts/cad_standards.py": "ccaac49a1aea0e43bd11d23557fa4e8cd995728785f108ecf8943ae57d5b031d",
    "skills/mining-cad/scripts/cad_trial.css": "7e80b0e1cbed217ea6ca61c4a660de8225866bab99a092e75c9b534126961506",
    "skills/mining-cad/scripts/cad_trial.js": "7287951faeb93db5008086f79a8e66623879aceabeb20b03f74c655024acc469",
    "skills/mining-cad/scripts/cad_trial.py": "c66a710a18235fd7b88749fe1927ae3bf27c25913b5ef9b1c662194d928f1167",
    "skills/mining-cad/scripts/desk.html": "2cfead361d3dc39b7547fc535be07de092e29884517246aad78e187718cab187",
    "skills/mining-cad/scripts/desk_api.py": "be0d507a25ea6b2d1a62e3ca6bdc6b959ca615b736424c11ac2e0ff4f8d8fc65",
    "启动双案例.cmd": "1ff25a5efc1b4c5ff539ca6078a01178133c1788f8b66af16989283a21b51b04"
}


def builder(revision):
    """Find the pinned builder by release number, rejecting a gap in the chain."""
    require(5 <= revision <= 10, "需要 r5 至 r10 的构建工具。")
    link = previous
    for number in range(10, revision - 1, -1):
        require(link.VERSION == f"2.9.16-r{number}", "更新构建工具版本链不符。")
        if number == revision:
            return link
        link = link.previous


def public_base(root):
    """Derive r10 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R10["Portable"], "无法重建正式 r10 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R10.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r10 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            doc["files"].get(REVIEW) == REVIEW_SHA == previous.REVIEW_SHA and EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r10 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7、r8、r9、r10 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R10) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and REVIEW not in FILES and
            REVIEW_SHA == previous.REVIEW_SHA and REVIEW not in EDIT | NEW and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r11 两版目标或变更文件未经核定。")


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


def project(r10_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r10_source, root)
    old, changes = doc["files"], {}
    require(digest(read(root / INSPECTOR)) == REVIEW_SHA == old[REVIEW], "离线复核工具与 r10 不一致。")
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
            require(data.count(b"data['desk_patch']=VERSION+'-r11'") == 1, "工作台版本标识不符。")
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
    require(MUST <= changes.keys(), "缺少必要的 r11 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r11 源文件或目标清单校验失败。")
    # Candidate pins must not hide unlisted edits or changes to the teaching tree.
    _check_source(root, old | hashes)
    r3.check_dual(root)
    return result, changes


def project_manifest(r10=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r10, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r10 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r9 release.", "Requires the exact r10 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R9), bases(R10))
    # Each release between r3 and r9 already has a pinned base and target in its successor.
    pins = {2: r3.R2, 3: r4.R3, 4: builder(5).R4, 5: builder(6).R5,
            6: builder(7).R6, 7: builder(8).R7, 8: builder(9).R8, 9: previous.R9}
    history = {}
    for edition in sorted(R10):
        history[edition] = {
            f"2.9.16-r{n}": dict(version=f"2.9.16-r{n}", base=pins[n-1][edition], target=pins[n][edition],
                                  state="installed")
            for n in range(3, 10)
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R9[edition],
                                                  target=R10[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r11_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r10=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r10, (str, Path)) and ordinary(r10).is_dir():
        verify_kit(ordinary(r10), root)
    _, changes = project(r10, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = builder(5)
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r10")
    members = {"patch.json": config, "apply_r11_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r11_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r10=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r10, (str, Path)):
        base = ordinary(r10)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r10, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r11-") as tmp:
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
    ap.add_argument("--r10", type=Path, help="可选，正式 r10 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r11", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r10))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
