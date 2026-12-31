"""Build a reversible r13 -> r14 delta from plain sources and pinned inventory digests."""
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
R13_TOOL_SHA = "f6c70c18b235bb673434fa3c97835f3ff9b40eb8dc604dc85389bd742bb14296"


def _previous():
    # r13 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r13_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r13 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r13 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R13_TOOL_SHA:
        raise ValueError("r13 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r14"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R13 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Exact release paths. Never collect a whole scripts or skill directory as payload.
SKILL = "skills/mining-cad/SKILL.md"
NEW = set()
EDIT = {API, SKILL, *LESSON} | {UI + name for name in (
    "cad_ai.py", "cad_assess.py", "cad_check.js", "cad_standards.py", "cad_appearance.js",
    "cad_trial.py", "cad_trial.js", "cad_trial.css", "cad_style_transfer.py", "cad_style_transfer.js")}
MUST = EDIT | NEW
REVIEW_CLIENTS = {API}
REVIEW_SHA = previous.REVIEW_SHA
TARGETS = {
    "Portable": "d0c8c4b890a5185a74a4b26d8427c1382fff093b21aa3c0cdfe837ce3bcf9c6f",
    "Complete": "67f1698414339d823d06e665ba6c1738c529fce9bce63b24e4f6cf5cdc957a33",
}
FILES = {
    "examples/dual/README.md": "18a2da8be1462ebeb679c3e49fa815be5b856df931941ff3bb4b23d9e7e7bfdf",
    "examples/dual/start.py": "767f6e956ccba1bfd3adcec3aee729abd01e2162c6d2c5ca02e5f8ccf53b3655",
    "skills/mining-cad/SKILL.md": "cddaf15e6000a221b20841269c14592f429d5aae4925d4b79ca006c97056b11f",
    "skills/mining-cad/scripts/cad_ai.py": "0ba8c31ab00751c5cb4191ded872e23af5d8968adf88020415f693ead345c993",
    "skills/mining-cad/scripts/cad_appearance.js": "f3ae6d5d1b0e99aac2da90fb9be3bb4d228b0c36251f8de37884ee91c82eacd5",
    "skills/mining-cad/scripts/cad_assess.py": "9f5e07fb4ba97506ea0076613cadb225f32ac9d4648717710d838841ad9602fa",
    "skills/mining-cad/scripts/cad_check.js": "15849a6fae0341a6bb4909fa78571d5e8258d6e43df09800023534744e1d0ac4",
    "skills/mining-cad/scripts/cad_standards.py": "fd405bdd3ef043de1129e50b57a35a7ba83ae93fad207829eb7f165665422801",
    "skills/mining-cad/scripts/cad_style_transfer.js": "e56d7bb77cfa3bb5087e398a6d90bef78008169ea8f9c1d81fd6d273ec5698ed",
    "skills/mining-cad/scripts/cad_style_transfer.py": "12dc4fd775dd0d5ffbc1998d8241019c70193816a70d78c2531dec63dedab2e0",
    "skills/mining-cad/scripts/cad_trial.css": "65536a0b4d0bfd0218f9c9f65eba3b9a5775fe1f166b83e76c255ae473153382",
    "skills/mining-cad/scripts/cad_trial.js": "21a201674f4eeb9200c173d39175eed82ef92510755c0016e3068e1652d83e68",
    "skills/mining-cad/scripts/cad_trial.py": "df4b36920b1ee19a02f1abdf2863fd5adc51f50272be191b4a466291cd09f623",
    "skills/mining-cad/scripts/desk_api.py": "903a77371217a15f8b52bf936260158e5bc022e3751bbd974b31a8cd5f5d7d00",
    "启动双案例.cmd": "a73c5cd58e962a4a27819a3041a80332934c9d44ee4d528fa9db16e5cd145096",
}


def builder(revision):
    """Find the pinned builder by release number, rejecting a gap in the chain."""
    require(5 <= revision <= 13, "需要 r5 至 r13 的构建工具。")
    link = previous
    for number in range(13, revision - 1, -1):
        require(link.VERSION == f"2.9.16-r{number}", "更新构建工具版本链不符。")
        if number == revision:
            return link
        link = link.previous


def public_base(root):
    """Derive r13 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R13["Portable"], "无法重建正式 r13 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R13.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r13 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            doc["files"].get(REVIEW) == previous.REVIEW_SHA and EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r13 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12、r13、r14 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12、r13 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R13) and len(set(TARGETS.values())) == 2 and
            set(FILES) == MUST == EDIT | NEW and REVIEW not in MUST and
            REVIEW_SHA == previous.REVIEW_SHA and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r14 两版目标或变更文件未经核定。")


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


def project(r13_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r13_source, root)
    old, changes = doc["files"], {}
    for key in sorted(EDIT | NEW):
        data = read(root / key)
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        text = data.decode("utf8")
        if key in LESSON:
            check_lesson(key, old[key], data)
        if key in REVIEW_CLIENTS:
            field = r"(?m)^\s*_INSPECTOR_SHA\s*=\s*"
            references = re.findall(field + r"""["']([0-9a-f]{64})["']""", text)
            require(references == [REVIEW_SHA] and text.count(REVIEW_SHA) == 1 and old[REVIEW] == REVIEW_SHA,
                    "复核工具引用的摘要未同步。" + key)
        if key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r14'") == 1, "工作台版本标识不符。")
        if digest(data) == old.get(key):
            continue
        r3.scan(key, data)
        if key.endswith(".py"):
            compile(text, key, "exec")
        changes[key] = data
    require(MUST <= changes.keys(), "缺少必要的 r14 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r14 源文件或目标清单校验失败。")
    # Candidate pins must not hide unlisted edits or changes to the teaching tree.
    _check_source(root, old | hashes)
    r3.check_dual(root)
    return result, changes


def project_manifest(r13=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r13, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r13 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r12 release.", "Requires the exact r13 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R12), bases(R13))
    # Each release between r3 and r12 already has a pinned base and target in its successor.
    pins = {2: r3.R2, 3: r4.R3, 4: builder(5).R4, 5: builder(6).R5,
            6: builder(7).R6, 7: builder(8).R7, 8: builder(9).R8, 9: builder(10).R9, 10: builder(11).R10,
            11: builder(12).R11, 12: previous.R12}
    history = {}
    for edition in sorted(R13):
        history[edition] = {
            f"2.9.16-r{n}": dict(version=f"2.9.16-r{n}", base=pins[n-1][edition], target=pins[n][edition],
                                  state="installed")
            for n in range(3, 13)
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R12[edition],
                                                  target=R13[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r14_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r13=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r13, (str, Path)) and ordinary(r13).is_dir():
        verify_kit(ordinary(r13), root)
    _, changes = project(r13, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = builder(5)
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r13")
    members = {"patch.json": config, "apply_r14_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r14_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r13=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r13, (str, Path)):
        base = ordinary(r13)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r13, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r14-") as tmp:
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
    ap.add_argument("--r13", type=Path, help="可选，正式 r13 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r14", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r13))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
