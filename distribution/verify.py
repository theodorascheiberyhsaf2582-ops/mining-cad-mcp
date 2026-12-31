"""Validate a locally built teaching ZIP, without extracting or executing its contents."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import zipfile

# Release settings shared with build.py. Only the Portable application is shipped.
REVISION = "r10"
BASE = "2.9.16"
VERSION = BASE + "-" + REVISION
MANIFEST_SHA = "f4ddf6a480a2b99b4242cd007c8acf4e218b1e07a7f7edc06fdea165a3fc5dd1"
REVIEW_SHA = "67a139cc7fe2086316436667610753dec56cf91cdb2b5772bff1babfe99a8bf4"
USAGE_SHA = "8c9625b30fc285bbb0d3580af15afe0f91ed554edd08ca14e1e2f1cef0e63dbe"
REVIEW = "skills/mining-cad/scripts/cad_review.html"
PY = "skills/3dmine-control/runtime/python.exe"
APP, WORK, PREFIX = "程序", "程序/双案例工作区", "矿山工作台/"
ARCHIVE = "矿山工作台-" + VERSION + "-Win64-双案例便携版.zip"
MANIFEST, INDEX = "程序/checksums.json", "交付清单.json"
PIT, CLOUD, WEST = "青峰露天矿", "云岫铜矿", "西翼调坡加宽风网"
PHYSICAL, AIR = "云岫-实体井巷", "云岫-通风教学"
PHYSICAL_SHA = "51c03c85829a3a6d2eaa87bf74429e8df084fc537dcb1a2187c710f7c48076a6"
AIR_SHA = "0b844666f0f04b560de32d8b52e4311577b4f343583e40f5e7b82770a40d4198"
SESSIONS = {PHYSICAL: PHYSICAL_SHA, AIR: AIR_SHA, WEST: AIR_SHA}
BASIS = {
    PHYSICAL_SHA: "1f6eb52e6bf2ffac811880862b0e7265c5a98253c485d12ea6a9d31fe753161e",
    AIR_SHA: "d47bf5b5c858e809cd5c5051121acba8b3a9eb0422f9d142da364002e4145f00",
}
GROUP = "工作台导出/项目归属/项目分组.json"
MARKER = "双案例入口.json"
WANTED = dict(schema="desk-dual/1", projects=[PIT, CLOUD], fictional=True)
QUICK = dict(schema="desk-project-groups/1", projects=[],
             quick=dict(session=WEST, source_sha256=AIR_SHA, airway=88))
EMPTY = {WORK + "/教学设置", *(WORK + "/实时联用/" + n + "/交接记录" for n in SESSIONS)}
MIB = 1024 ** 2
MAX_ZIP, MAX_TOTAL, MAX_FILE = 192 * MIB, 768 * MIB, 96 * MIB
LAUNCHER = r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if not exist "%~dp0程序\启动双案例.cmd" goto missing
if not exist "%~dp0程序\双案例工作区\双案例入口.json" goto missing
"%~dp0程序\启动双案例.cmd"
:missing
echo 请先解压完整的便携包，保留程序和双案例工作区。
pause
exit /b 2
"""


def require(condition, why):
    if not condition:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(doc):
    return digest(json.dumps(doc, ensure_ascii=False, allow_nan=False,
                             sort_keys=True, separators=(",", ":")).encode())


def parse(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "清单字段重复。")
        return obj
    doc = json.loads(data.decode("utf8"), object_pairs_hook=unique)
    require(type(doc) is dict, "清单结构错误。")
    return doc


def valid(name):
    require(type(name) is str and 0 < len(name) <= 240, "文件名无效。")
    path = PureWindowsPath(name)
    require(path.parts and not path.anchor and path.as_posix() == name and
            all(p != ".." and not p.endswith((" ", ".")) and
                not re.search(r'[:*?"<>|\x00-\x1f]', p) and
                not re.fullmatch(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³]) *(?:\..*)?", p)
                for p in path.parts), "压缩包路径无效。")


def local(path):
    """Reject links and network paths, including missing targets under redirected parents."""
    path = Path(path)
    require(".." not in path.parts and not path.drive.startswith("\\\\"), "请使用本机普通路径。")
    path = path.absolute()
    if os.name == "nt":
        import ctypes
        require(len(path.drive) == 2 and ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in (2, 3, 6),
                "仅支持本机普通磁盘。")
        for part in path.parts[1:]:
            valid(part)
    for p in (*reversed(path.parents), path):
        try:
            info = p.lstat()
        except FileNotFoundError:
            break
        require(not stat.S_ISLNK(info.st_mode) and
                not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT and
                (stat.S_ISDIR(info.st_mode) or (p == path and stat.S_ISREG(info.st_mode) and info.st_nlink == 1)),
                "不允许链接、重解析点或特殊文件。")
    return path


def read(path, limit=MAX_FILE):
    p = local(path)
    require(p.is_file() and p.stat().st_size <= limit, "文件缺失或过大。" + p.name)
    return p.read_bytes()


def guides():
    text = read(Path(__file__).with_name("usage.txt"), MIB).decode().replace("\r\n", "\n")
    require(digest(text.encode()) == USAGE_SHA, "便携包使用说明与核定版本不符。")
    return {"启动矿山工作台.cmd": LAUNCHER.replace("\n", "\r\n").encode(),
            "使用说明.txt": text.format(version=VERSION).replace("\n", "\r\n").encode()}


def manifest(raw):
    require(digest(raw) == MANIFEST_SHA, "程序清单不属于本版 Portable。")
    doc = parse(raw)
    files = doc["files"]
    require(doc["patch"] == VERSION and doc["version"] == BASE and doc["id"] == "3dmine-control" and
            files[REVIEW] == REVIEW_SHA and {PY, "矿山模型工作台.exe", "启动双案例.cmd", "examples/dual/start.py"} <= files.keys(),
            "程序版本或复核页不符。")
    return files


def lesson_files(get):
    """An exact inventory, including generated revision names. No arbitrary files under a lesson."""
    def doc(name):
        return parse(get(WORK + "/" + name))

    require(doc(MARKER) == WANTED and doc(GROUP) == QUICK, "教学入口不符。")
    pit = "全矿项目/" + PIT + "/"
    names = {MARKER, GROUP, pit + "项目入口.json", pit + "教学示例.json", pit + "读图练习.txt"}
    for layer in ("地质", "采场", "道路", "工业场地"):
        names.update((pit + layer + "/模块.json", pit + layer + "/青峰教学_" + layer + ".3dp"))
    for session, pin in SESSIONS.items():
        root = "实时联用/" + session + "/"
        head = doc(root + "会话.json")
        seed = get(WORK + "/" + root + "来源/basis.json")
        require(canonical(parse(seed)) == BASIS[pin] and head["seed"] == canonical({"basis.json": digest(seed)})
                and get(WORK + "/" + root + "lock.dat") == b"1", "教学来源不符。" + session)
        require(head["schema"] == "mine-sync/1" and head["session"] == session and head["teaching"] is True and
                head["kind"] == "network" and head["source_sha256"] == pin and len(head["history"]) == 1,
                "仅接受初始教学会话。" + session)
        entry = head["history"][0]
        require(entry["no"] == 1 and entry["source"] == "open" and
                re.fullmatch(r"v000001-[a-f0-9]{12}", entry["key"]), "初始教学版本不符。")
        if session == WEST:
            require(entry["fields"]["edge:88:width"]["after"] == 5.6, "西翼 V088 宽度不符。")
        names.update(root + k for k in ("会话.json", "lock.dat", "来源/basis.json",
                                         "工作副本/geometry.3dp", "工作副本/geometry.3ds"))
        version = root + "版本/" + entry["key"] + "/"
        assets = {"model.json", "shared/source.dxf", "shared/assembly/assembly-commands.json",
                  "shared/assembly/assembly.json", "shared/mine/geometry.3dm", "shared/mine/geometry.3dp",
                  "shared/mine/geometry.3ds", "shared/mine/manifest.json", "ventsim/model/network.json",
                  "ventsim/model/summary.json"}
        if session != PHYSICAL:
            assets.update({"ventsim/model/flows.csv", "ventsim/model/independent.json"})
        receipt = doc(version + "回执.json")
        require(receipt["parent"] is None and receipt["seed"] == head["seed"] and
                receipt["entry"] == {k: v for k, v in entry.items() if k != "sha256"} and
                canonical(receipt) == entry["sha256"] and set(receipt["files"]) == assets,
                "初始教学回执不符。")
        for key in assets:
            require(digest(get(WORK + "/" + version + key)) == receipt["files"][key], "教学版本文件异常。")
        for ext in ("3dp", "3ds"):
            key = "geometry." + ext
            require(digest(get(WORK + "/" + root + "工作副本/" + key)) ==
                    receipt["files"]["shared/mine/" + key], "工作副本与教学版本不符。")
        names.update(version + k for k in assets | {"回执.json"})
    return {WORK + "/" + k for k in names}


def check_files(get, files, folders):
    program = manifest(get(MANIFEST))
    require(set(folders) == EMPTY and len(folders) == len(EMPTY), "空目录不符。")
    expected = {APP + "/" + k: v for k, v in program.items()}
    expected[MANIFEST] = MANIFEST_SHA
    expected.update({k: digest(v) for k, v in guides().items()})
    require(type(files) is dict and set(files) == expected.keys() | lesson_files(get) and
            all(files[k] == v for k, v in expected.items()), "含未登记内容或缺少交付文件。")


def check_member(info):
    name = info.filename
    require(name == info.orig_filename and name.startswith(PREFIX), "归档根目录或文件名异常。")
    valid(name[:-1] if info.is_dir() else name)
    mode = stat.S_IFDIR if info.is_dir() else stat.S_IFREG
    require(stat.S_IFMT(info.external_attr >> 16) in (0, mode) and
            not info.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT and not info.flag_bits & 1 and
            info.compress_type in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED) and
            info.file_size <= (0 if info.is_dir() else MAX_FILE), "条目类型或大小不符。")


def verify(path, expected=None):
    path = local(path)
    require(path.is_file() and 0 < path.stat().st_size <= MAX_ZIP, "ZIP 不存在或超过体积限制。")
    if expected is None:
        sidecar = read(path.with_name(path.name + ".sha256.txt"), 1024).decode("utf8")
        expected, name = sidecar.rstrip("\r\n").split("  ", 1)
        require(name == path.name, "摘要文件名不匹配。")
    with path.open("rb") as src:
        stamp = hashlib.file_digest(src, "sha256").hexdigest()
        require(stamp == expected.lower(), "ZIP 摘要不匹配。")
        src.seek(0)
        with zipfile.ZipFile(src) as z:
            members = z.infolist()
            require(len(members) <= 2048 and sum(i.file_size for i in members) <= MAX_TOTAL and
                    len({i.filename.rstrip("/").casefold() for i in members}) == len(members),
                    "归档过大或条目重名。")
            for item in members:
                check_member(item)

            def get(key):
                info = z.getinfo(PREFIX + key)
                if key.endswith(".json"):
                    require(info.file_size <= 16 * MIB, "JSON 文件过大。")
                return z.read(info)

            index = parse(get(INDEX))
            files, folders = index["files"], index["empty_dirs"]
            require(set(index) == {"version", "files", "empty_dirs"} and index["version"] == VERSION,
                    "交付清单版本不符。")
            check_files(get, files, folders)
            names = set(files) | {INDEX} | {k + "/" for k in folders}
            require({i.filename for i in members} == {PREFIX + k for k in names}, "归档与交付清单不一致。")
            for key, value in files.items():
                with z.open(PREFIX + key) as stream:
                    require(hashlib.file_digest(stream, "sha256").hexdigest() == value, "文件校验失败。" + key)
            for name in folders:
                require(get(name + "/") == b"", "空目录异常。")
            return stamp, len(files) + 1, len(folders)


def main():
    parser = argparse.ArgumentParser(description="离线核对双案例便携包，不解压、不执行包中程序。")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", help="独立保存的完整 ZIP 摘要，缺省读取同名 .sha256.txt")
    args = parser.parse_args()
    try:
        stamp, count, folders = verify(args.archive, args.sha256)
        print(VERSION, "校验通过", count, "个文件", folders, "个空目录", stamp)
    except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
