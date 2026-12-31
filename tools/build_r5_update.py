"""Build the reversible r4 -> r5 Windows update locally from verified plain text."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import zipfile

ROOT = Path(__file__).absolute().parents[1]
TOOLS = {
    "apply_module_patch.py": "9e00ecf574d6e06ffc5f98bf1f2c276b8db087737b502b3c74aa24242d174c43",
    "build_r3_update.py": "e65ccc06927247ba814fd4ebca7095119f53837bb1370eeff3d5ee6ddf1b0161",
    "build_r4_update.py": "4ce51f029fc0b7db75e9cba21722fd9f611e35ebc1822b9cf02620938ead55bf",
    "prepare_r3.py": "a5d6e46e0a79f00f8ac80a5a297d68a95c0f92f29979eb2397e1e2fd33071669",
    "prepare_r4.py": "f462130d728c56ea184703d68dfdecdc59c6897984a98a7674072cc8b15d824e",
    "restore_runtime.py": "50cb373c6fc5f0db6811aadb5b47819257f1268867a0d6e33480da1821f007d6",
}


def _previous():
    # Verify historical tools before importing anything from an adjacent checkout.
    for name, pin in TOOLS.items():
        path = ROOT / "tools" / name
        for p in (*reversed(path.parents), path):
            info = p.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("不允许通过链接加载构建工具。" + name)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2 or
                hashlib.sha256(path.read_bytes()).hexdigest() != pin):
            raise ValueError("旧版构建工具不匹配。" + name)
    spec = importlib.util.spec_from_file_location("prepare_r4", ROOT / "tools/prepare_r4.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


previous = _previous()
r4 = previous.build
r3 = r4.r3
require, read, local = r4.require, r4.read, r4.local
digest, encode, unique = r4.digest, r4.encode, r4.unique
MANIFEST, UI, API = r4.MANIFEST, r4.UI, r4.API
VERSION = "2.9.16-r5"
FOLDER = "ModuleUpdate-" + VERSION
FILE = "mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
R4 = {
    "Portable": "5cb0f9fb2c19485a3ff22c84c4dff3c33247aaca53d46c06adafe9624445c252",
    "Complete": "f4aad93a02a3658504d894e0972307f1065b7aefdbe5e9c506fb74a9bca4d6a0",
}
INSPECTOR = "inspector/mining-cad-inspector.html"
REVIEW = UI + "cad_review.html"
REVIEW_SHA = "2d2682b128cb49d2b768ee5b9ccbdc5ea98132216c0e136bc8cb5b287af13772"
LESSON = r4.LESSON
MUST = {API, UI + "desk.js", UI + "cad_plot.py", UI + "cad_sheet.py", UI + "cad_sheet.js", *LESSON}
EDIT = MUST | {UI + name for name in ("project_shelf.css", "desk.css", "desk.html",
                                      "project_shelf.js", "cad_ui.css")}
# Only approved changes are distributed. Never publish the full inventories.
TARGETS = {
    "Portable": "1a170c09b61c9ea48ca40ada2576f8166db04e9ac707e59a1896a37b926a287e",
    "Complete": "8017f13f8f5484c75988b0dc1430fe26452fc4fe59a0d2d18485aa3839a91dbf"
}
FILES = {
    "examples/dual/README.md": "9abdf7c95454b43666a8b6c00b54e8574fa3404aefb32527ad124291d76f1663",
    "examples/dual/start.py": "20f5a00263e6488c33d7482ba9cdfb60bc2eea65800efb954be6ddf06e63d376",
    "skills/mining-cad/scripts/cad_plot.py": "11a963b65fa585ccec80ca69ca9c416302812ec2099d1a8ae49dd2c5596f2db5",
    "skills/mining-cad/scripts/cad_review.html": "2d2682b128cb49d2b768ee5b9ccbdc5ea98132216c0e136bc8cb5b287af13772",
    "skills/mining-cad/scripts/cad_sheet.js": "b10ac6b52ed9c12e4619ee2f3e8495a73d667a457377fbb1b928d9f26f470537",
    "skills/mining-cad/scripts/cad_sheet.py": "890fa2624bf33c9747c3bf932769baa9c655504f5fc3fc210be8fa3fe7474c71",
    "skills/mining-cad/scripts/desk.js": "2be750d7c92cc72e286e2e94d835b91a0234c2d38e2b26e768d8538f758dc31f",
    "skills/mining-cad/scripts/desk_api.py": "2f5a57c7381c27207136022151fae4c2672049d77afa79ef19b86ad502abeac8",
    "skills/mining-cad/scripts/project_shelf.css": "fd252e03d861683f6ca308c9cb3bbe946173410a0b39b0a9bd32e5add4b15833",
    "skills/mining-cad/scripts/project_shelf.js": "9a625398d89c67221880abc465e3c006306dd3048015bec9320ff88a92208a3a",
    "启动双案例.cmd": "f57a0301d102e7dbed1af227b6b550c82dae2351675bc44a27a24a847ddee24b"
}


def ordinary(path):
    path = Path(path)
    require(not path.drive.startswith("\\\\") and ".." not in path.parts, "请选择本机普通路径。")
    return local(path.absolute())


def public_base(root):
    """Replay the historical public releases. Do not trust arbitrary files in a local kit."""
    root = ordinary(root)
    third, fourth = read(root / r3.FILE), read(root / r4.FILE)
    _, raw = previous.portable(read(root / MANIFEST), third, fourth)
    require(digest(raw) == R4["Portable"], "无法重建 r4 便携版基线。")
    return raw, third, fourth


def _baseline(value, root):
    if value is None:
        raw = public_base(root)[0]
    elif isinstance(value, bytes):
        raw = value
    else:
        path = ordinary(value)
        raw = read(path / MANIFEST if path.is_dir() else path)
    edition = next((k for k, pin in R4.items() if pin == digest(raw)), None)
    require(edition, "需要正式 r4 便携版或一体包校验清单。")
    doc = json.loads(raw, object_pairs_hook=unique)
    require(doc["patch"] == r4.VERSION and doc["version"] == "2.9.16" and
            doc["id"] == "3dmine-control" and EDIT <= doc["files"].keys() and
            REVIEW not in doc["files"] and raw == encode(doc), "r4 版本或原始清单结构有误。")
    return edition, doc


def check_lesson(name, old, data):
    require(data.count(VERSION.encode()) == LESSON[name], "双案例版本数量不符。" + name)
    restored = data.replace(VERSION.encode(), r4.VERSION.encode())
    if name == "examples/dual/README.md":
        new = "依次完成 r3、r4、r5 更新。".encode()
        require(restored.count(new) == 1, "双案例升级顺序不符。")
        restored = restored.replace(new, "依次完成 r3、r4 更新。".encode())
    require(digest(restored) == old, "只允许更新双案例版本元数据。" + name)


def _check_source(root, files):
    """Compare the public checkout to its release. Skip unpublished runtime and course assets."""
    tools = previous.previous
    tools.helper("apply_module_patch").verify_skill_inventory(root, files, ())
    excluded = tools.helper("restore_runtime").assets(files)
    for key, stamp in files.items():
        if key in EDIT or key in excluded or key.startswith("教程/") or key == "打开教程.html":
            continue
        r4._verify_file(root / key, stamp)


def project(r4_source, root, *, verify=True):
    """Read an explicit set of source files. Nothing is taken from an existing workspace."""
    root = ordinary(root)
    edition, doc = _baseline(r4_source, root)
    old = doc["files"]
    changes = {}
    for key in sorted(EDIT | {REVIEW}):
        data = read(root / (INSPECTOR if key == REVIEW else key))
        if key == REVIEW:
            require(digest(data) == REVIEW_SHA, "CAD 审阅器与已核定版本不一致。")
        elif key in LESSON:
            check_lesson(key, old[key], data)
        elif key == API:
            require(data.count(b"data['desk_patch']=VERSION+'-r5'") == 1, "工作台版本标识不符。")
        if digest(data) == old.get(key):
            continue
        r3.scan(key, data)
        require(b"\0" not in data, "只接受 UTF-8 源码。" + key)
        if key.endswith(".py"):
            compile(data.decode("utf8"), key, "exec")
        changes[key] = data
    require(MUST | {REVIEW} <= changes.keys(), "r5 缺少必要的程序或双案例更新。")
    hashes = {k: digest(v) for k, v in changes.items()}
    result = encode(dict(doc, patch=VERSION, files=old | hashes))
    if verify:
        _check_source(root, old)
        require(hashes == FILES, "源码与 r5 已核准的文件清单不符。")
        require(set(TARGETS) == set(R4) and all(len(v) == 64 for v in TARGETS.values())
                and digest(result) == TARGETS[edition], "r5 目标清单未确认或校验失败。")
    return result, changes


def project_manifest(r4=None, *, root=ROOT):
    """Maintainer review only. Calculate candidate inventory bytes without installing or packaging."""
    return project(r4, root, verify=False)[0]


# Insert these auditable guards into the verified historical transaction engine.
HISTORY = '''
def history(root, edition):
    values = {}
    for version, expected in PREVIOUS[edition].items():
        data = read(root/("module-state-" + version + ".json"))
        require(data is None or data == encode(expected),
                "旧版操作未完成或记录不符，请先核对 " + version)
        values[version] = data
    return values


def check_payload():
    folder = local(HERE/"payload")
    remaining = set(PATHS)
    def fail(error):
        raise error
    for base, dirs, names in os.walk(folder, onerror=fail):
        for sub in dirs:
            path = local(Path(base)/sub)
            prefix = path.relative_to(folder).as_posix() + "/"
            require(any(n.startswith(prefix) for n in PATHS), "更新包中含未登记目录。")
        for name in names:
            key = local(Path(base)/name).relative_to(folder).as_posix()
            require(key in remaining, "更新包中含未登记文件。")
            remaining.remove(key)
    require(not remaining, "更新包不完整。")
'''


def engine(root, spec, config):
    """Reuse backup, recovery and commit logic. Serialise with both older installers."""
    generator = r4._r3_tools()
    generator.VERSION, generator.R2 = VERSION, R4
    text = generator.engine(root, spec, config).decode("utf8")
    replace = r4._replace_once
    text = replace(text, "Requires the exact r2 release.", "Requires the exact r4 release.")
    text = replace(text, "def exclusive(root):", "def exclusive(root, version=VERSION):")
    text = replace(text, "'.'+VERSION+'.lock'", "'.'+version+'.lock'")
    text = replace(text, "require(path.is_file(), '发行文件缺失。'",
                   "require(path.is_file() and path.stat().st_nlink == 1, '发行文件缺失或有硬链接。'")
    prior = {}
    for k in sorted(R4):
        prior[k] = {v: dict(version=v, base=old[k], target=new[k], state="installed")
                    for v, old, new in ((r3.VERSION, r3.R2, r4.R3), (r4.VERSION, r4.R3, R4))}
    anchor = "def apply(root, restore=False, *, dry_run=False):"
    text = replace(text, anchor, "PREVIOUS = " + repr(prior) + "\n" + HISTORY + "\n\n" + anchor)
    text = replace(text, "    backup = local(root/BACKUP)", '''    edition = BASES.get(tag) or next(k for k, v in spec["targets"].items() if v == tag)
    previous = history(root, edition)
    if dry_run:
        for version in (*previous, VERSION):
            require(not os.path.lexists(root/("." + version + ".lock")), "该发行目录正在更新或还原。")
    backup = local(root/BACKUP)''')
    text = replace(text, "    after = old if restore else snapshot(HERE/'payload', target)",
                   "    if not restore:check_payload()\n"
                   "    after = old if restore else snapshot(HERE/'payload', target)")
    text = replace(text, "    with exclusive(root):",
                   "    with exclusive(root, '2.9.16-r3'), exclusive(root, '2.9.16-r4'), exclusive(root):\n"
                   "        require(history(root, edition) == previous, '更新期间旧版记录发生变化。')")
    compile(text, "apply_r5_update.py", "exec")
    return text.encode("utf8")


INFO = """矿山模型工作台 2.9.16-r5 离线更新

适用于正式 r4 便携版与一体包。请保存工作，完全退出工作台和相关服务。
将更新包解压至发行目录之外的独立新目录。请保留各版本的备份与更新记录。

1. 把含矿山模型工作台.exe 的 r4 目录拖到 Check.cmd，检查文件与版本。
2. 检查通过后，把同一目录拖到 Update.cmd。可在完成后运行“检查插件.cmd”。
3. 还原前把同一目录拖到 Check-Restore.cmd。确认后拖到 Restore.cmd 恢复 r4。
4. 若操作中断，请保留原目录、备份和更新记录。排除文件占用后重新运行同一命令。
5. 如需继续退回旧版，请先恢复到 r4，再按顺序使用对应旧版的还原命令。

本次更新保留既有程序、运行库和个人工程。单独安装的技能需另行同步。
"""


def verify_kit(folder, root):
    """Optional --r4 directory input must still be an intact released installation."""
    _, doc = _baseline(folder, root)
    files = doc["files"]
    previous.previous.helper("apply_module_patch").verify_skill_inventory(folder, files, ())
    for key, expected in files.items():
        r4._verify_file(folder / key, expected)


def package(r4=None, *, root=ROOT):
    """Make a local, deterministic ZIP. Include only the pinned delta and its commands."""
    root = ordinary(root)
    if isinstance(r4, (str, Path)) and ordinary(r4).is_dir():
        verify_kit(ordinary(r4), root)
    _, changes = project(r4, root)
    spec = dict(version=VERSION, files=FILES, targets=TARGETS)
    config = encode(spec)
    members = {"patch.json": config, "apply_r5_update.py": engine(root, spec, config),
               "使用说明.txt": INFO.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = r3.CMD.replace("apply_r3_update.py", "apply_r5_update.py").replace("2.9.16-r2", "2.9.16-r4")
    for name, mode in (("Check", "check"), ("Update", "apply"), ("Check-Restore", "check-restore"),
                       ("Restore", "restore")):
        members[name + ".cmd"] = cmd.replace("ACTION", mode).replace("\n", "\r\n").encode()
    members.update({"payload/" + k: v for k, v in changes.items()})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(FOLDER + "/" + name, (2026, 12, 31, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0x20
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(buf) as z:
        require(len(z.infolist()) == len(members) and
                all(z.read(FOLDER + "/" + k) == v for k, v in members.items()), "更新包回读未通过。")
    return buf.getvalue()


def publish(output, r4=None, *, root=ROOT):
    require(os.name == "nt", "须在 Windows 上创建独立更新目录。")
    root = ordinary(root)
    dest = previous.previous.destination(root, ordinary(output))
    if isinstance(r4, (str, Path)):
        base = ordinary(r4)
        if base.is_dir() or (base.parent / "manage.py").is_file():
            require(not dest.is_relative_to(base if base.is_dir() else base.parent),
                    "请选择发行目录之外的新目录。")
    content = package(r4, root=root)
    restore = previous.previous.helper("restore_runtime")
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".build-r5-") as tmp:
        stage = Path(tmp) / "ready"
        expected = {FILE: content, "SHA256SUMS.txt": (digest(content) + "  " + FILE + "\n").encode("ascii")}
        for key, data in expected.items():
            previous.previous.put(stage, key, data)
        require(all(read(stage / k) == v for k, v in expected.items()), "更新包写入校验失败。")
        require(restore.check_parents(dest) and not os.path.lexists(dest), "输出目录已被占用。")
        stage.rename(dest)
    return dest / FILE


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--r4", type=Path, help="可选，正式 r4 根目录或其 checksums.json。缺省重建便携版基线。")
    ap.add_argument("--output", type=Path, default=ROOT / "dist" / "update-r5", help="尚不存在的新目录")
    args = ap.parse_args()
    try:
        print("已生成本机离线更新包", publish(args.output, args.r4))
    except (OSError, TypeError, ValueError, KeyError, zipfile.BadZipFile) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
