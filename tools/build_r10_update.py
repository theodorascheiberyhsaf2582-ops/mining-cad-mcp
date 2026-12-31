"""Build a reversible r9 -> r10 delta from plain sources and pinned inventory digests."""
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
R9_TOOL_SHA = "1ba97470d72b115909650369601a9baf4b8072898f87438fc80188f67cecbfa5"


def _previous():
    # r9 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r9_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r9 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r9 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R9_TOOL_SHA:
        raise ValueError("r9 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r10"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R9 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Exact release paths. Never collect a whole scripts or skill directory as payload.
STANDARDS = UI + "cad_standards.json"
SKILL = "skills/mining-cad/SKILL.md"
MCP = {"skills/3dmine-control/scripts/sync_mcp.py", "skills/3dmine-control/scripts/mcp_setup.py"}
NEW = {STANDARDS, UI + "cad_pick.js", UI + "cad_check.js", UI + "cad_standards.py", UI + "cad_ai.py"}
EDIT = {API, SKILL, *MCP, *LESSON, REVIEW} | {UI + name for name in (
    "cad_sheet.js", "cad_sheet.py", "cad_plot.py", "cad_appearance.py", "cad_appearance.js",
    "cad_appearance.css", "cad_longitudinal.py", "cad_vent.py", "desk.html", "desk.js",
    "project_shelf.js", "project_shelf.py", "project_shelf.css")}
REVIEW_CLIENTS = {API, UI + "cad_sheet.js"}
MUST = {SKILL, *MCP, *LESSON, REVIEW, *REVIEW_CLIENTS} | NEW
# The reader is kept once in the public source and mapped into the installed skill.
REVIEW_SHA = "67a139cc7fe2086316436667610753dec56cf91cdb2b5772bff1babfe99a8bf4"
TARGETS = {
    "Complete": "c28f6513e563a7d52b6cd5045684e394d7fef99339f356fef6dedc5329571122",
    "Portable": "f4ddf6a480a2b99b4242cd007c8acf4e218b1e07a7f7edc06fdea165a3fc5dd1"
}
FILES = {
    "examples/dual/README.md": "36c352540ead10df97dc2f4a835f06fc852ed9daf375c65d35a382f907222aeb",
    "examples/dual/start.py": "11ed14e38d152f584d469d398bce6d0db9c5e3a4816933cd7690cc654b830531",
    "skills/3dmine-control/scripts/mcp_setup.py": "22ff65a772f5426fbaaac1affec80aead33198d21a0f78e1a1f50278dc1aab0c",
    "skills/3dmine-control/scripts/sync_mcp.py": "db81f8b73035f6832482e994f667cfd414cb5ba7ca08382f63accb897c507bf9",
    "skills/mining-cad/SKILL.md": "3472be8cf4edde88851565c7b6d9900d974a3fb08cab0dabe8f378d0ee712078",
    "skills/mining-cad/scripts/cad_ai.py": "cbcbf60ec2b12fea69b9a5208fe05c2ac3b658f21d80209fa3fdbee413a4f9af",
    "skills/mining-cad/scripts/cad_appearance.css": "17f1d174125fff92403b6070611bd3be567c921818cdfa673889cc9eacd748b3",
    "skills/mining-cad/scripts/cad_appearance.js": "de73f2b3b635836ba242598a93889303c13b0f1fa4c724aa356e2770165f4997",
    "skills/mining-cad/scripts/cad_appearance.py": "83b74fd4fe7c2f221d988996f5e17aecc4b9984b7228d6d5b7426e71fcefda0c",
    "skills/mining-cad/scripts/cad_check.js": "161fd49414e98ec8c83758c3f65236132470e463bbd9743b85249175bdeedc55",
    "skills/mining-cad/scripts/cad_longitudinal.py": "062f38d6eb41ab3f7d365ccd16046da0fcbc5f18e1a355b09bc14eb0d1e314aa",
    "skills/mining-cad/scripts/cad_pick.js": "7f84e7e498e8b4e390f4af8f751d2d28b078371a76f881ea32708e9e3cf0c86f",
    "skills/mining-cad/scripts/cad_plot.py": "0cdb58b9519a00621000822fe052dd1eb9b0bfdd8a07543f1f52e4c036a02f1d",
    "skills/mining-cad/scripts/cad_review.html": "67a139cc7fe2086316436667610753dec56cf91cdb2b5772bff1babfe99a8bf4",
    "skills/mining-cad/scripts/cad_sheet.js": "b6655f030778fbf681849b73732123294192794a6423fc9cb7426e1f7145187f",
    "skills/mining-cad/scripts/cad_sheet.py": "e2d2514f140d49391318ec6c1be29387934d903ddac83afd1ddaa42f4225ac1d",
    "skills/mining-cad/scripts/cad_standards.json": "e17203730a95f8d02df0d1632e291206e0f2bcef087643fc750d05bd07fb146e",
    "skills/mining-cad/scripts/cad_standards.py": "da8edfc7cb12d589674a0cb5679671fee8290dea8099c31124f74e1471a8a59d",
    "skills/mining-cad/scripts/cad_vent.py": "e7152eae97adef0b99d6ed0105c776f7caae86535b39f93e32d6d204ac9708d2",
    "skills/mining-cad/scripts/desk.html": "751f5e01bcd5c02717647c61432ddc4f1c24e780a39d711b5b8860ee797d4753",
    "skills/mining-cad/scripts/desk.js": "bb4ea3fa834ced2c873aa1f1be1f8780773ffaf2b24ede5bc09c3a94a2391066",
    "skills/mining-cad/scripts/desk_api.py": "f3165ef974415a306be8b0a7610984477b5715ec597538db7d1fd1d9ffb80b88",
    "skills/mining-cad/scripts/project_shelf.js": "725fa8865eee6a1a9a0eb9b378439d9faedc9cc2a64db3951e8e507fa3192b86",
    "skills/mining-cad/scripts/project_shelf.py": "063f0709274ea6b098a95f256c66022230dd7473e0eb1455fdfde255013b37d5",
    "启动双案例.cmd": "e3faf0b8b1313b50dd1ea6de41fdb03c9f9471bcba7fe37f9b8c4dffd4ecc57d"
}


def builder(revision):
    """Find the pinned builder by release number, rejecting a gap in the chain."""
    require(5 <= revision <= 9, "需要 r5 至 r9 的构建工具。")
    link = previous
    for number in range(9, revision - 1, -1):
        require(link.VERSION == f"2.9.16-r{number}", "更新构建工具版本链不符。")
        if number == revision:
            return link
        link = link.previous


def public_base(root):
    """Derive r9 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R9["Portable"], "无法重建正式 r9 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R9.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r9 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            doc["files"].get(REVIEW) == previous.REVIEW_SHA and EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r9 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8、r9、r10 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7、r8、r9 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R9) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and FILES.get(REVIEW) == REVIEW_SHA and
            REVIEW_SHA != previous.REVIEW_SHA and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r10 两版目标或变更文件未经核定。")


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


def project(r9_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r9_source, root)
    old, changes = doc["files"], {}
    for key in sorted(EDIT | NEW):
        data = read(root / (INSPECTOR if key == REVIEW else key))
        if key == REVIEW:
            require(digest(data) == REVIEW_SHA != old[REVIEW], "r10 离线复核工具摘要未同步。")
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        text = data.decode("utf8")
        if key in LESSON:
            check_lesson(key, old[key], data)
        if key in REVIEW_CLIENTS:
            require(text.count(REVIEW_SHA) == 1 and old[REVIEW] not in text, "复核工具引用的摘要未同步。" + key)
        if key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r10'") == 1, "工作台版本标识不符。")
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
    require(MUST <= changes.keys(), "缺少必要的 r10 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r10 源文件或目标清单校验失败。")
        _check_source(root, old | hashes)
        r3.check_dual(root)
    return result, changes


def project_manifest(r9=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r9, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r9 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r8 release.", "Requires the exact r9 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R8), bases(R9))
    # Each release between r3 and r8 already has a pinned base and target in its successor.
    pins = {2: r3.R2, 3: r4.R3, 4: builder(5).R4, 5: builder(6).R5,
            6: builder(7).R6, 7: builder(8).R7, 8: previous.R8}
    history = {}
    for edition in sorted(R9):
        history[edition] = {
            f"2.9.16-r{n}": dict(version=f"2.9.16-r{n}", base=pins[n-1][edition], target=pins[n][edition],
                                  state="installed")
            for n in range(3, 9)
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R8[edition],
                                                  target=R9[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r10_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r9=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r9, (str, Path)) and ordinary(r9).is_dir():
        verify_kit(ordinary(r9), root)
    _, changes = project(r9, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = builder(5)
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r9")
    members = {"patch.json": config, "apply_r10_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r10_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r9=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r9, (str, Path)):
        base = ordinary(r9)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r9, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r10-") as tmp:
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
    ap.add_argument("--r9", type=Path, help="可选，正式 r9 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r10", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r9))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
