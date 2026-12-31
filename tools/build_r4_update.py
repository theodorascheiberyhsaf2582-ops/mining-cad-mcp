"""Build or verify the offline r3 -> r4 frontend delta. Full inventories stay in memory."""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def _r3_tools():
    path = Path(__file__).with_name("build_r3_update.py")
    spec = importlib.util.spec_from_file_location("build_r3_update", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r3 = _r3_tools()
require, read, local = r3.require, r3.read, r3.local
digest, encode, unique = r3.digest, r3.encode, r3.unique
UI, MANIFEST = r3.UI, r3.MANIFEST
VERSION = "2.9.16-r4"
FILE = "updates/mining-cad-mcp-" + VERSION + "-Win64-Update.zip"
FOLDER = "ModuleUpdate-" + VERSION
R3_ZIP_SHA = "fc0dc3b006812abaa9f373f88123bb3f053f7c6c13b91a9a4c96b5593642d0ad"
R3_SUMS_SHA = "0b85ea7805c9234e1142ec4d04f310765e4b9cb300613ced8f671f12b2afd4ad"
R3 = {
    "Complete": "abb440f7bd214ef6f65c9f0b8854e419060cb86a0395f0b73ede0bfc9c282c2a",
    "Portable": "23a88e5d9594bb426900f8ffd563ccdc1dfef3df44e82afe30ed7517210ba45d",
}
API = UI + "desk_api.py"
LESSON = {"examples/dual/start.py": 2, "examples/dual/README.md": 1, "启动双案例.cmd": 1}
MUST = {API, UI + "desk.js", UI + "project_shelf.js", UI + "cad_sheet.js", *LESSON}
EDIT = MUST | {UI + n for n in ("project_shelf.css", "desk.css", "desk.html", "cad_ui.css",
                                 "desk_view.js", "desk_realtime.js")}


def bases(root, complete):
    """Verify the public r2 source baseline, then reconstruct both exact r3 editions."""
    prior = r3.bases(complete)
    require(digest(read(root / MANIFEST)) == r3.R2["Portable"], "源码目录必须保留原 r2 便携版清单。")
    raw = read(root / r3.FILE)
    require(digest(raw) == R3_ZIP_SHA, "需要已发布的原始 r3 更新包。")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        spec = json.loads(z.read(r3.FOLDER + "/patch.json"), object_pairs_hook=unique)
    require(spec["version"] == r3.VERSION and spec["targets"] == R3, "r3 目标版本不符。")
    result = {}
    for edition, doc in prior.items():
        updated = dict(doc, patch=r3.VERSION, files=doc["files"] | spec["files"])
        require(digest(encode(updated)) == R3[edition], "不能还原正式 r3 清单。" + edition)
        result[edition] = updated
    return result


def difference(originals, staged):
    """Only replacements are allowed. Check the complete inventory before using any key."""
    files = staged["files"]
    require(type(files) is dict, "无效的文件清单。")
    edition = "Complete" if "打开教程.html" in files else "Portable"
    base = originals[edition]
    require(digest(encode(base)) == R3[edition], "需要已核对的 r3 基线。")
    old = base["files"]
    require(staged == dict(base, patch=VERSION, files=files) and files.keys() == old.keys(),
            "r4 不允许增删文件或修改基础版本字段。")
    changed = {n for n in old if old[n] != files[n]}
    require(MUST <= changed <= EDIT, "缺少必要的前端更改，或修改了范围外的文件。")
    return {k: files[k] for k in sorted(changed)}


def check_version(previous_sha256, desk_api_bytes):
    line = b"            data['desk_patch']=VERSION+'-r4'\n"
    old = line.replace(b"-r4", b"-r3")
    require(desk_api_bytes.count(line) == 1 and
            digest(desk_api_bytes.replace(line, old, 1)) == previous_sha256,
            "desk_api.py 仅允许将 desk_patch 从 r3 改为 r4。")


def check_lesson(key, previous_sha256, payload):
    """The two-case launcher is version-bound. Permit version and upgrade text only."""
    require(payload.count(b"2.9.16-r4") == LESSON[key], "双案例版本不符。" + key)
    old = payload.replace(b"2.9.16-r4", b"2.9.16-r3")
    if key == "examples/dual/README.md":
        current = "依次完成 r3、r4 更新。".encode()
        require(old.count(current) == 1, "双案例说明缺少更新顺序。")
        old = old.replace(current, "先完成 r3 更新。".encode())
    require(digest(old) == previous_sha256, "双案例仅可更改版本和升级说明。" + key)


def _replace_once(text, before, after):
    require(text.count(before) == 1, "原更新工具结构无法确认。")
    return text.replace(before, after, 1)


def engine(root, spec, config):
    # Use a fresh instance so old and new builders can run in the same process.
    generator = _r3_tools()
    generator.VERSION, generator.R2 = VERSION, R3
    text = generator.engine(root, spec, config).decode("utf8")
    text = _replace_once(text, "Requires the exact r2 release.", "Requires the exact r3 release.")
    text = _replace_once(text, "def exclusive(root):", "def exclusive(root, version=VERSION):")
    text = _replace_once(text, "'.'+VERSION+'.lock'", "'.'+version+'.lock'")
    # The old installer owns its own lock. Take both before the first write.
    text = _replace_once(text, "    with exclusive(root):",
                         "    with exclusive(root, '2.9.16-r3'), exclusive(root):\n"
                         "        require(read(root/OLD_JOURNAL) == previous, 'r3 更新记录已变化。')")
    # Allow a clean kit without a journal. A pending r3 operation must finish first.
    journals = {R3[k]: encode(dict(version=r3.VERSION, base=r3.R2[k], target=R3[k], state="installed"))
                for k in sorted(R3)}
    text = _replace_once(text, "def apply(root, restore=False, *, dry_run=False):",
                         "OLD_JOURNAL = 'module-state-2.9.16-r3.json'\n"
                         "R3_INSTALLED = " + repr(journals) + "\n\n"
                         "def apply(root, restore=False, *, dry_run=False):")
    text = _replace_once(text, "    after = old if restore else snapshot(HERE/'payload', target)",
                         "    previous = read(root/OLD_JOURNAL)\n"
                         "    require(previous is None or previous == R3_INSTALLED[digest(original)],\n"
                         "            '请先完成或核对 r3 的更新与还原记录。')\n"
                         "    after = old if restore else snapshot(HERE/'payload', target)")
    compile(text, "apply_r4_update.py", "exec")
    return text.encode("utf8")


INFO = """矿山模型工作台 2.9.16-r4 离线前端更新

适用版本为正式 2.9.16-r3 便携版或一体包。旧版本请先按顺序完成 r2、r3 更新。
请先保存工作，完全退出工作台并关闭相应服务。把本包解压到发行目录外的新文件夹。

1. 将含矿山模型工作台.exe 的 r3 文件夹拖到 Check.cmd，核对版本、更新包和原文件。
2. 再拖到 Update.cmd。完成后可运行发行目录里的“检查插件.cmd”。
3. 保留各版的 module-backup 和 module-state 文件。还原前将同一文件夹拖到
   Check-Restore.cmd，确认后拖到 Restore.cmd，恢复本次更新前的 r3。
4. 遇到中断，请保留原备份与记录，排除文件占用后重新运行同一命令。
   如需继续回退至 r2，应先恢复至 r3，再使用原 r3 包进行还原。

本包更新前端、版本标识和双案例启动版本检查。保留运行库、桌面程序、工程及个人设置。
单独安装的技能需另行更新。还原只恢复本包更改的程序文件。
"""


def _bundle(root, changes, outputs):
    spec = dict(version=VERSION, files={k: digest(v) for k, v in changes.items()},
                targets={k: digest(v) for k, v in outputs.items()})
    config = encode(spec)
    members = {"patch.json": config, "apply_r4_update.py": engine(root, spec, config),
               "使用说明.txt": INFO.replace("\n", "\r\n").encode("utf-8-sig")}
    cmd = _replace_once(r3.CMD, "apply_r3_update.py", "apply_r4_update.py")
    cmd = _replace_once(cmd, "2.9.16-r2", r3.VERSION)
    for key, mode in (("Check", "check"), ("Check-Restore", "check-restore"),
                      ("Update", "apply"), ("Restore", "restore")):
        members[key + ".cmd"] = cmd.replace("ACTION", mode).replace("\n", "\r\n").encode()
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
                all(z.read(FOLDER + "/" + k) == v for k, v in members.items()), "r4 更新包复核失败。")
    return buf.getvalue()


def _sums(root, content):
    rows = read(root / "SHA256SUMS.txt").decode("ascii").splitlines()
    if rows and rows[-1].endswith("  " + FILE):
        rows.pop()
    original = ("\n".join(rows) + "\n").encode("ascii")
    require(digest(original) == R3_SUMS_SHA, "原始发行包摘要列表有变化。")
    return original + (digest(content) + "  " + FILE + "\n").encode("ascii")


def _verify_file(path, expected):
    info = local(path).lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "需要普通文件。" + str(path))
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == expected,
                "暂存文件与清单不符。" + str(path))


def package(root, complete, staged):
    originals = bases(root, complete)
    raw = read(staged / MANIFEST)
    doc = json.loads(raw, object_pairs_hook=unique)
    hashes = difference(originals, doc)
    outputs = {k: encode(dict(v, patch=VERSION, files=v["files"] | hashes)) for k, v in originals.items()}
    require(raw in outputs.values(), "目标清单必须使用原版序列化格式。")
    # Check only names proven by the previous edition. Never collect files by walking the kit.
    for name, expected in doc["files"].items():
        _verify_file(staged / name, expected)
    for name in sorted(EDIT):
        require(digest(read(root / name)) == doc["files"][name], "源码与目标清单不一致。" + name)
    payload = {}
    for name, expected in hashes.items():
        data = read(staged / name)
        require(digest(data) == expected, "打包期间暂存内容有变化。" + name)
        r3.scan(name, data)
        if name == API:
            check_version(originals["Portable"]["files"][API], data)
        if name in LESSON:
            check_lesson(name, originals["Portable"]["files"][name], data)
        payload[name] = data
    content = _bundle(root, payload, outputs)
    return {FILE: content, "SHA256SUMS.txt": _sums(root, content)}, outputs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=ROOT, help="源码根目录")
    ap.add_argument("--complete", type=Path, required=True, help="r2 一体包校验清单、目录或 ZIP")
    ap.add_argument("--staged", type=Path, required=True, help="待核对的完整 r4 发行目录")
    ap.add_argument("--output", type=Path, help="仅输出更新包和摘要到新目录，缺省核对仓库")
    args = ap.parse_args()
    try:
        artifacts, manifests = package(args.root, args.complete, args.staged)
        if args.output:
            local(args.output).mkdir(exist_ok=False)
        for key, data in artifacts.items():
            if args.output:
                path = args.output / key
                path.parent.mkdir(exist_ok=True, parents=True)
                with path.open("xb") as stream:
                    stream.write(data)
            else:
                require(read(args.root / key) == data, "请重新生成 " + key)
            print(digest(data), key)
        for name, data in manifests.items():
            print(digest(data), name + "/" + MANIFEST)
    except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
