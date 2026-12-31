"""Build a reversible r12 -> r13 delta from plain sources and pinned inventory digests."""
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
R12_TOOL_SHA = "f7b7930fd3177fccb8c3b9075be67bc9d6bd4f6a85f577d350bc180173b3ea30"


def _previous():
    # r12 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r12_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r12 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r12 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R12_TOOL_SHA:
        raise ValueError("r12 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r13"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R12 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Exact release paths. Never collect a whole scripts or skill directory as payload.
STANDARDS = UI + "cad_standards.json"
SKILL = "skills/mining-cad/SKILL.md"
NEW = set()
SYNC = {"skills/3dmine-control/scripts/sync_" + k + ".py" for k in
        ("live", "sites", "store", "controls", "flow_map", "flow_report", "live_flows")}
VENT = "skills/ventsim-control/scripts/vent_controls.py"
VENT_GUIDE = "skills/mining-cad/references/ventilation-controls.md"
EDIT = {API, SKILL, *LESSON, REVIEW, STANDARDS, *SYNC, VENT, VENT_GUIDE} | {UI + name for name in (
    "cad_ai.py", "cad_check.js", "cad_sheet.js", "cad_vent.py", "cad_standards.py", "cad_assess.py",
    "desk.js", "desk_controls.js", "desk_facility_map.js", "desk_live.js", "desk_realtime.js",
    "desk_saved_flows.js", "desk_station.js", "desk_view.js", "wind_controls.js")}
MUST = EDIT | NEW
REVIEW_CLIENTS = {API, UI + "cad_sheet.js"}
REVIEW_SHA = "58e12c6ad8686f159a605d00edc259f556b7baef2f100f6fc1a266a513b99324"
TARGETS = {
    "Portable": "e5c1c785cdd5fba9c0c90c1a5eed9cb8c35b0bf7f0a5dde9d716387dcb7b4db0",
    "Complete": "290a9f08517f3bfed24277f6c0654f9dcb1e2732ca63b1d11585f74b733a4a04"
}
FILES = {
    "examples/dual/README.md": "0f2c2df0fd7edd77cb26746cd40f673c3bf9c0facf3c3061a8966f25ff8452d7",
    "examples/dual/start.py": "889aa983390d90510316ea1339a0ef032a7683def8484ce494d25d5ab71f0c30",
    "skills/3dmine-control/scripts/sync_controls.py": "f6de882643288dc34c194cb06f41c581e022a337f35ee9b9f8115e919f117266",
    "skills/3dmine-control/scripts/sync_flow_map.py": "a4daa67104b58becd5d4b73b52a579fd4d2d6d74cbf8c012a5720c681e7c6815",
    "skills/3dmine-control/scripts/sync_flow_report.py": "4d25b6c03bb500b83b423cf152b9ef7ad90fb9984743820096d5819c7c73cadf",
    "skills/3dmine-control/scripts/sync_live.py": "382cddd52b3faebfcf12f09869564526d78e4372250eae078d9b6a1b6fca99ca",
    "skills/3dmine-control/scripts/sync_live_flows.py": "d98d0e50a0eb582fcf7856624cc3d196ae1def4595ec63eec2ed33d9f94c1536",
    "skills/3dmine-control/scripts/sync_sites.py": "e0a02f9948bb342b7e816c27c4dbc75456da5c3fae1bb6b3a31dff1436a3d658",
    "skills/3dmine-control/scripts/sync_store.py": "c9f556c8f5ee5b330655b795ad1e122644491c9e218e62da2055263c9056bec8",
    "skills/mining-cad/SKILL.md": "88601288568bd6b828a11d191292bae0c560331f023b69e3a2e0b6b268011708",
    "skills/mining-cad/references/ventilation-controls.md": "0aae3d72a5b6e85407d431b3de760b62d7156fc17ea5cfb8b0f4259dd1a578d9",
    "skills/mining-cad/scripts/cad_ai.py": "8128cf533d8e276daa7d2e740347ec9e4adcf8b4345d7082a0995b054c05e355",
    "skills/mining-cad/scripts/cad_assess.py": "78375d5beda56095b8c9f6b9e10eb77575ccd7cc579fe483f44e2ab45091f9ad",
    "skills/mining-cad/scripts/cad_check.js": "5db5bc6cde976d6a3b061b77f21c8453cb07709061d60853af8a79197b14cc4d",
    "skills/mining-cad/scripts/cad_review.html": "58e12c6ad8686f159a605d00edc259f556b7baef2f100f6fc1a266a513b99324",
    "skills/mining-cad/scripts/cad_sheet.js": "e448cb35fce57b6f0c3bb5b0a12abde3b719bd038ff396c8a3f268cf77263ef0",
    "skills/mining-cad/scripts/cad_standards.json": "355f942106ab49aa6e1c477d9d67b1d23f060047d7ae669a331cae6839d0b3e1",
    "skills/mining-cad/scripts/cad_standards.py": "1c9b1f33bc55d251db2bb843e0064198f1a85755ceae2a28c761a46d6cf50205",
    "skills/mining-cad/scripts/cad_vent.py": "c62b4a63ead70703b9ec7c41efa78713d23b886674fca5331fb4c041944c8fc9",
    "skills/mining-cad/scripts/desk.js": "cd8d0fd988ea5fde568744bc46d80853a10b7fb1e58a89ba32db18459d7c6f99",
    "skills/mining-cad/scripts/desk_api.py": "9161defa994544aa617fa6052f5daf16156aba0c1cc8b2270f7d2cf7faaffae0",
    "skills/mining-cad/scripts/desk_controls.js": "2cdc6a3e7978ac96bac6e6836ff481e970bfd37cb65e3b2e0010960c2edeafe1",
    "skills/mining-cad/scripts/desk_facility_map.js": "2050f1f15a077705dd1bceadac734d1b58567d2ffffc6e0348d9aa6230343be0",
    "skills/mining-cad/scripts/desk_live.js": "677b19e4cb98e90151c399bbe67d2ee0e6e3a937e70b2490b60c22ec57506d23",
    "skills/mining-cad/scripts/desk_realtime.js": "89f16deb2bbbdd0d896a570519e053fce844624bf48da881b8e2172e5fca6604",
    "skills/mining-cad/scripts/desk_saved_flows.js": "938e3bbb59161d588e47f903c804ad8288e5bf228e4690a58be2f0a14b45d673",
    "skills/mining-cad/scripts/desk_station.js": "9246ac1af36b71f908aa1c69b38e00b5d62d30737c3cee7a43b9b788a43e400e",
    "skills/mining-cad/scripts/desk_view.js": "d29b030d5fd8b24407a08053be6da2cd04b764250ff8c0a8088aeba977780ae4",
    "skills/mining-cad/scripts/wind_controls.js": "fede09ae43a7eafa2884d8ed1fa2ac012c6906d5d7f15fe141d085be326ca67b",
    "skills/ventsim-control/scripts/vent_controls.py": "0d5a22e653a41f0153b73891fafb3e82966a9683656b59db0107379a5cbb7e93",
    "启动双案例.cmd": "0dd11c23259a7e0caa70c36954c0e56b53e632f96ad68689e1b4919d8a33a31e"
}


def builder(revision):
    """Find the pinned builder by release number, rejecting a gap in the chain."""
    require(5 <= revision <= 12, "需要 r5 至 r12 的构建工具。")
    link = previous
    for number in range(12, revision - 1, -1):
        require(link.VERSION == f"2.9.16-r{number}", "更新构建工具版本链不符。")
        if number == revision:
            return link
        link = link.previous


def public_base(root):
    """Derive r12 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R12["Portable"], "无法重建正式 r12 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R12.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r12 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            doc["files"].get(REVIEW) == previous.REVIEW_SHA and EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r12 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12、r13 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R12) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and FILES.get(REVIEW) == REVIEW_SHA and
            REVIEW_SHA != previous.REVIEW_SHA and REVIEW in EDIT and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r13 两版目标或变更文件未经核定。")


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


def project(r12_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r12_source, root)
    old, changes = doc["files"], {}
    for key in sorted(EDIT | NEW):
        data = read(root / (INSPECTOR if key == REVIEW else key))
        if key == REVIEW:
            require(digest(data) == REVIEW_SHA != old[REVIEW], "r13 离线复核工具摘要未同步。")
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        text = data.decode("utf8")
        if key in LESSON:
            check_lesson(key, old[key], data)
        if key in REVIEW_CLIENTS:
            field = r"(?m)^\s*_INSPECTOR_SHA\s*=\s*" if key == API else r"link\?\.sha256\s*===\s*"
            references = re.findall(field + r"""["']([0-9a-f]{64})["']""", text)
            require(references == [REVIEW_SHA] and text.count(REVIEW_SHA) == 1 and old[REVIEW] not in text,
                    "复核工具引用的摘要未同步。" + key)
        if key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r13'") == 1, "工作台版本标识不符。")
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
    require(MUST <= changes.keys(), "缺少必要的 r13 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r13 源文件或目标清单校验失败。")
    # Candidate pins must not hide unlisted edits or changes to the teaching tree.
    _check_source(root, old | hashes)
    r3.check_dual(root)
    return result, changes


def project_manifest(r12=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r12, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r12 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r11 release.", "Requires the exact r12 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R11), bases(R12))
    # Each release between r3 and r11 already has a pinned base and target in its successor.
    pins = {2: r3.R2, 3: r4.R3, 4: builder(5).R4, 5: builder(6).R5,
            6: builder(7).R6, 7: builder(8).R7, 8: builder(9).R8, 9: builder(10).R9, 10: builder(11).R10, 11: previous.R11}
    history = {}
    for edition in sorted(R12):
        history[edition] = {
            f"2.9.16-r{n}": dict(version=f"2.9.16-r{n}", base=pins[n-1][edition], target=pins[n][edition],
                                  state="installed")
            for n in range(3, 12)
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R11[edition],
                                                  target=R12[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r13_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r12=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r12, (str, Path)) and ordinary(r12).is_dir():
        verify_kit(ordinary(r12), root)
    _, changes = project(r12, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = builder(5)
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r12")
    members = {"patch.json": config, "apply_r13_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r13_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r12=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r12, (str, Path)):
        base = ordinary(r12)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r12, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r13-") as tmp:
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
    ap.add_argument("--r12", type=Path, help="可选，正式 r12 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r13", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r12))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
