"""Build a reversible r7 -> r8 delta from plain sources and pinned inventory digests."""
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
R7_TOOL_SHA = "63d278897dae06a3363a6176b3290bf59770c00ac047bff56802486671e15929"


def _previous():
    # r7 in turn checks every earlier build tool and the desktop/runtime helper.
    path = ROOT / "tools/build_r7_update.py"
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("不允许通过链接加载 r7 构建工具。")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("需要普通的 r7 构建脚本。")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != R7_TOOL_SHA:
        raise ValueError("r7 构建工具摘要不匹配。")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


previous = _previous()
r3, r4, utility = previous.r3, previous.r4, previous.utility
require, read, ordinary = previous.require, previous.read, previous.ordinary
digest, encode, unique = previous.digest, previous.encode, previous.unique
MANIFEST, UI, API = previous.MANIFEST, previous.UI, previous.API
VERSION = "2.9.16-r8"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R7 = previous.TARGETS
INSPECTOR = "inspector/mining-cad-inspector-zip.html"
REVIEW, LESSON = previous.REVIEW, previous.LESSON
# Only these scripts can be introduced. Review HTML is mapped from INSPECTOR.
NEW = {UI + name for name in (
    "cad_keys.py", "cad_styles_store.py", "cad_vent.py", "cad_appearance.py",
    "cad_appearance.js", "cad_appearance.css", "mine_profile.js", "mine_profile.css",
    "road_quantities.js", "road_quantities.css", "surface_quantities.js", "surface_quantities.css",
    "workbench_nav.js", "workbench_nav.css", "wind_controls.js", "wind_controls.css")}
EDIT = {API, REVIEW, *LESSON} | {UI + name for name in (
    "cad_plot.py", "cad_sheet.py", "cad_sheet.js", "desk.html", "desk.js", "desk_view.js", "desk_navigation.py", "desk_controls.js",
    "desk_route.js", "desk_live_profile.js", "desk_realtime.js", "desk_sections.js", "route.css",
    "project_shelf.js", "project_shelf.css")}
REVIEW_CLIENTS = {API, UI + "cad_sheet.js"}
MUST = {REVIEW, *REVIEW_CLIENTS, *LESSON} | NEW
REVIEW_SHA = "9ccac3abb05665b738f70f4a8df9ebbfaa2136904c347b71c79d863aa6863f2f"
# Fill both tables after reviewing project(..., verify=False) against both r7 editions.
TARGETS = {
    "Complete": "fbafca75321e420a65dda2438be9a88ea3782787f13450426b73d80a852b8c4c",
    "Portable": "416d3027b3d62dd164c6a1f350e850c69ae80a7dd1a1a3dcfe2d968698e89f44",
}
FILES = {
    "examples/dual/README.md": "f3684cb61666d7585c16dd4817535c764b43a1a2487a170196f3f17c1e2f4345",
    "examples/dual/start.py": "02a5df9e2c205833eafa36edafb7381b1bcb4ea6282074135fd862a1d8fe888a",
    "skills/mining-cad/scripts/cad_appearance.css": "b8e1e2b0a1bf2b88fcbf30ae432390324e8fddc97cb44d817446c32b90405cfa",
    "skills/mining-cad/scripts/cad_appearance.js": "bd3f5044087930b769bc3036073a8415a9006cdd080d637a983205b6a4fd5729",
    "skills/mining-cad/scripts/cad_appearance.py": "93b1a5ed24cf912fa00e1cf9384cbe6159c285bf9001427aba0bad0358481462",
    "skills/mining-cad/scripts/cad_keys.py": "bdf80db4c95f0b5325d97bb7c7a0888b6014ec54628c7eb6ce88866c1ed7cc50",
    "skills/mining-cad/scripts/cad_plot.py": "81ffb9b96100f6c3cb6a88b00d7a42fc61f78077029b1d6c34d6a09b57ad291a",
    "skills/mining-cad/scripts/cad_review.html": "9ccac3abb05665b738f70f4a8df9ebbfaa2136904c347b71c79d863aa6863f2f",
    "skills/mining-cad/scripts/cad_sheet.js": "3462a5729a539f5d1b78c6af67f9ef8c7128efa32ff05f7e18fefcc0ea2abaa1",
    "skills/mining-cad/scripts/cad_sheet.py": "de3220811d1dc90ed523f07d74ed5af93b2c3881f7aa98d40132b1f308d97283",
    "skills/mining-cad/scripts/cad_styles_store.py": "7acd339888b141c80049c057a99268bcd0511d9d015236be287c55a683e7d5e0",
    "skills/mining-cad/scripts/cad_vent.py": "c758475d6428f29072722a110edf5315e69dde52e098ba611fe1947eda4ccf90",
    "skills/mining-cad/scripts/desk.html": "1e3f91dbfdfea624a10f2f346457478283201e4bdba07292f3184155efcbb61d",
    "skills/mining-cad/scripts/desk.js": "3549ea99c98c3cf3f3238c1bb219a8ff14195b2e2c09f9ae63d451dceafb3b2a",
    "skills/mining-cad/scripts/desk_api.py": "0f4aee655eaf9f3903ebf8cba1539489eb13fa068dbd571e395491787925935a",
    "skills/mining-cad/scripts/desk_controls.js": "a0e861416399535f5415ecfc6b68cecb9982c4228a5500b4f93db0ab06786361",
    "skills/mining-cad/scripts/desk_live_profile.js": "a538b76e1e0e34388e3d483e6a43457e0a648b768ecfa9648cedc20164d46838",
    "skills/mining-cad/scripts/desk_navigation.py": "33aa95fc8bb240660e0dc5ea3dc0e46bb01b950e3e6f41f271ca85e990fab0d8",
    "skills/mining-cad/scripts/desk_realtime.js": "28efba009547b51bc045758dff6fce0fe40c7105702bb9c4e9a0dabcc9a57a56",
    "skills/mining-cad/scripts/desk_route.js": "7bf802f184aef7914539cfd36c22872a2827b0c31b5a9512cd91a0d58cdba2c5",
    "skills/mining-cad/scripts/desk_sections.js": "7d7b10d73b20a5bde85a79eca32eba92f26f6df2025577551709fba8b28d9bd0",
    "skills/mining-cad/scripts/desk_view.js": "ae4e9a151b4b85786ccbd6f4f34eba2a570cec9a878b5c7ed35d5662e2552d23",
    "skills/mining-cad/scripts/mine_profile.css": "eedcae55540cea29f13728341b7212dd95f055ef70836f3029f217e85f02941e",
    "skills/mining-cad/scripts/mine_profile.js": "48712757160e95435517366c2e2292b008ee60873f78e6b1505af9eb1fefdc16",
    "skills/mining-cad/scripts/project_shelf.css": "57bcb6deb39ff6a045bd7f03267eba7f9a1ed931dccf4f2b9c0bc36e6072ac42",
    "skills/mining-cad/scripts/project_shelf.js": "e38880e1d556ab9488c5413e8e422a57515efe59f93e7dda3415622fecf9ff01",
    "skills/mining-cad/scripts/road_quantities.css": "b709968e55bd0a50e4a3dc2c5769041308dab143da40d6bb0541ade2de74147e",
    "skills/mining-cad/scripts/road_quantities.js": "dc6bbe07d73b34664258e24f47e584139768788a659aca91e1fbaa049f326f06",
    "skills/mining-cad/scripts/route.css": "a45f42fdb10aee49aae1a17808d9ffafbd046ed58f12571280a0ac9e18ce0883",
    "skills/mining-cad/scripts/surface_quantities.css": "582b5cc653999759dfb92e9fb1f41dfc182083943735bfadf907b9eede3ce904",
    "skills/mining-cad/scripts/surface_quantities.js": "70235e26c96512ec442d420af4c1b49728f6a8816bbb051b1e313bc3b5943709",
    "skills/mining-cad/scripts/wind_controls.css": "b496dfea1b1b9dd2304e9d406024cd66cd62ef337300b165755a2fef826c7074",
    "skills/mining-cad/scripts/wind_controls.js": "7a2666e207a7d287392bd3b16e7b941316fdc8b41a8fa57801ba78f4afdff19f",
    "skills/mining-cad/scripts/workbench_nav.css": "87d09fd278859ed5ffac007793518e4fdf1deb10d3ad03e2df1e817eb0461ab5",
    "skills/mining-cad/scripts/workbench_nav.js": "ae0f79393bbb0d7a76c55e1aecbfe2bf1d9bef6d9db2c7923a5ef8e03a8bc0e5",
    "启动双案例.cmd": "755eff2cbc3b077a64e00ad68e39c106feb022ae2f1d55fd8944f957e6aad616",
}


def public_base(root):
    """Derive r7 from pinned public metadata, without the old release archive."""
    raw, third, fourth = previous.public_base(root)
    edition, base = previous._baseline(raw, root)
    doc = dict(base, patch=previous.VERSION, files=base["files"] | previous.FILES)
    data = encode(doc)
    require(edition == "Portable" and digest(data) == R7["Portable"], "无法重建正式 r7 便携版清单。")
    return data, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((key for key, pin in R7.items() if pin == digest(raw)), None)
    require(edition, "仅接受正式 r7 便携版或一体包清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == previous.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and raw == encode(doc) and
            EDIT <= doc["files"].keys() and NEW.isdisjoint(doc["files"]), "r7 版本或文件清单有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    prior = data.replace(VERSION.encode(), previous.VERSION.encode())
    if name == "examples/dual/README.md":
        sequence = "依次完成 r3、r4、r5、r6、r7、r8 更新。".encode()
        require(prior.count(sequence) == 1, "双案例升级顺序不符。")
        prior = prior.replace(sequence, "依次完成 r3、r4、r5、r6、r7 更新。".encode())
    require(digest(prior) == old, "只允许更新双案例版本元数据。" + name)


def check_pins():
    require(set(TARGETS) == set(R7) and len(set(TARGETS.values())) == 2 and
            MUST <= FILES.keys() <= EDIT | NEW and FILES.get(REVIEW) == REVIEW_SHA and
            not (NEW & EDIT) and
            all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (*FILES.values(), *TARGETS.values())),
            "r8 两版目标或变更文件未经核定。")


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


def project(r7_source, root, *, verify=True):
    """Read only listed, local UTF-8 sources and the approved baseline."""
    if verify:
        check_pins()
    root = ordinary(root)
    edition, doc = _baseline(r7_source, root)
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
            require(data.count(b"data['desk_patch']=VERSION+'-r8'") == 1, "工作台版本标识不符。")
        if digest(data) == old.get(key):
            continue
        r3.scan(key, data)
        if key.endswith(".py"):
            compile(text, key, "exec")
        changes[key] = data
    require(MUST <= changes.keys(), "缺少必要的 r8 文件或版本变更。")
    hashes = {key: digest(data) for key, data in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        require(hashes == FILES and digest(result) == TARGETS[edition], "r8 源文件或目标清单校验失败。")
        _check_source(root, old | hashes)
        r3.check_dual(root)
    return result, changes


def project_manifest(r7=None, *, root=ROOT):
    """Calculate candidate inventory bytes in memory for release review."""
    return project(r7, root, verify=False)[0]


def engine(root, spec, config):
    """Keep earlier backup and journal checks, including the previous r7 installation."""
    text = previous.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r6 release.", "Requires the exact r7 release.")
    text = replace(text, "VERSION = " + repr(previous.VERSION), "VERSION = " + repr(VERSION))

    def bases(pins):
        return "BASES = " + repr({v: k for k, v in pins.items()})

    text = replace(text, bases(previous.R6), bases(R7))
    r6, r5 = previous.previous, previous.previous.previous
    releases = ((r3.VERSION, r3.R2, r4.R3), (r4.VERSION, r4.R3, r5.R4),
                (r5.VERSION, r5.R4, r6.R5), (r6.VERSION, r6.R5, previous.R6))
    history = {}
    for edition in sorted(R7):
        history[edition] = {
            version: dict(version=version, base=old[edition], target=new[edition], state="installed")
            for version, old, new in releases
        }
    earlier = "PREVIOUS = " + repr(history)
    for edition in history:
        history[edition][previous.VERSION] = dict(version=previous.VERSION, base=previous.R6[edition],
                                                  target=R7[edition], state="installed")
    text = replace(text, earlier, "PREVIOUS = " + repr(history))
    text = replace(text, ", exclusive(root):", ", exclusive(root, " + repr(previous.VERSION) + "), exclusive(root):")
    compile(text, "apply_r8_update.py", "exec")
    return text.encode("utf8")


def verify_kit(folder, root):
    _, doc = _baseline(folder, root)
    utility.helper("apply_module_patch").verify_skill_inventory(folder, doc["files"], ())
    for key, expected in doc["files"].items():
        r4._verify_file(folder / key, expected)


def package(r7=None, *, root=ROOT):
    """Write only the reviewed delta to the in-memory, deterministic Windows ZIP."""
    check_pins()
    root = ordinary(root)
    if isinstance(r7, (str, Path)) and ordinary(r7).is_dir():
        verify_kit(ordinary(r7), root)
    _, changes = project(r7, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    r5 = previous.previous.previous
    info = r5.INFO.replace(r5.VERSION, VERSION).replace("r4", "r7")
    members = {"patch.json": config, "apply_r8_update.py": engine(root, spec, config),
               "使用说明.txt": info.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r8_update.py").replace("2.9.16-r2", previous.VERSION)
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


def publish(output, r7=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = utility.destination(root, ordinary(output))
    if isinstance(r7, (str, Path)):
        base = ordinary(r7)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent), "请选择发行目录以外的新目录。")
    content = package(r7, root=root)
    restore = utility.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r8-") as tmp:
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
    ap.add_argument("--r7", type=Path, help="可选，正式 r7 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r8", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r7))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
