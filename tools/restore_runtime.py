"""Restore missing runtime and desktop assets from the exact matching release."""
import argparse
import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import shutil
import stat
import tempfile
import zipfile

ROOT = Path(__file__).absolute().parents[1]
RUNTIME = "skills/3dmine-control/runtime/"
ID = "3dmine-control"
DESKTOP = ("矿山模型工作台.exe", "WebView2-LICENSE.txt", "Microsoft.Web.WebView2.Core.dll",
           "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll", "工作台示例.html")


def need(condition, why):
    if not condition:
        raise ValueError(why)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def release_hashes(version):
    """Only a full bundle can supply the embedded runtime and desktop files."""
    releases = {f'mining-cad-mcp-{version}-Win64-{edition}.zip' for edition in ('Portable', 'Complete')}
    records = (ROOT/'SHA256SUMS.txt').read_text('ascii').splitlines()
    return {row[0] for line in records if len(row := line.split()) == 2 and row[1] in releases}


def checked(path, *, directory=False):
    """Return False only for missing paths. Never follow a reparse point."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    need(not (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
         and (stat.S_ISDIR(info.st_mode) if directory else
              stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
         "路径类型不符或含链接，已保留原内容。" + str(path))
    return True


def check_parents(path, *, create=False):
    for folder in reversed(path.absolute().parents):
        if not checked(folder, directory=True):
            if not create:
                return False
            folder.mkdir(exist_ok=True)
            need(checked(folder, directory=True), "目录已发生变化。" + str(folder))
    return True


def assets(files):
    entries = {key: value for key, value in files.items() if key.startswith(RUNTIME)}
    need(RUNTIME + "python.exe" in entries and all(key in files for key in DESKTOP),
         "清单缺失运行库或桌面组件。")
    entries.update((key, files[key]) for key in DESKTOP)
    names = {key.casefold() for key in entries}
    need(len(names) == len(entries), "清单文件名重复。")
    for key in entries:
        parts = key.split('/')
        for i, part in enumerate(parts):
            need(part and not part.endswith(('.', ' ')) and not any(
                c in '<>:"\\|?*' or ord(c) < 32 for c in part), "清单路径无效。" + key)
            reserved = (ntpath.isreserved(part) if hasattr(ntpath, 'isreserved')
                        else PureWindowsPath(part).is_reserved())
            need(not reserved and '/'.join(parts[:i]).casefold() not in names,
                 "清单路径冲突或含保留名称。" + key)
    return entries


def missing(entries):
    result = []
    for key, expected in entries.items():
        path = ROOT / key
        if check_parents(path) and checked(path):
            need(sha(path) == expected, "已有文件与本版不符，不覆盖。" + key)
        else:
            result.append(key)
    return result


def extract(stream, kit, pending, tmp):
    # Flat temporary names keep extraction independent of ZIP paths.
    staged = {key: Path(tmp) / str(i) for i, key in enumerate(pending)}
    with zipfile.ZipFile(stream) as archive:
        for key, part in staged.items():
            member = archive.getinfo(kit + key)
            need(stat.S_IFMT(member.external_attr >> 16) in (0, stat.S_IFREG)
                 and not member.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                 "压缩包成员不是普通文件。" + key)
            with archive.open(member) as src, part.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    return staged


def publish(part, path):
    # Both operations fail if another process has claimed this name.
    check_parents(path, create=True)
    if os.name == 'nt':
        part.rename(path)
    else:
        os.link(part, path)
        part.unlink()


def restore(release):
    source = ROOT / "checksums.json"
    need(check_parents(source) and checked(source) and checked(ROOT / "SHA256SUMS.txt"),
         "缺少发行校验清单。")
    manifest = json.loads(source.read_bytes())
    need(manifest["id"] == ID, "技能不匹配。")
    version = manifest["version"]
    accepted = release_hashes(version)
    entries = assets(manifest["files"])
    need(check_parents(ROOT / RUNTIME), "请检查源目录。")
    need(check_parents(release) and checked(release), "缺少发行包。")
    with release.open('rb') as stream:
        need(hashlib.file_digest(stream, 'sha256').hexdigest() in accepted,
             "ZIP 摘要与当前源码版本不符。")
        stream.seek(0)
        pending = missing(entries)
        if pending:
            kit = f"mining-cad-mcp-{version}-Win64/"
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                staged = extract(stream, kit, pending, tmp)
                for key, part in staged.items():
                    need(checked(part) and sha(part) == entries[key], "文件校验失败。" + key)
                need(missing(entries) == pending, "恢复期间文件已发生变化，请重新核对。")
                for key, part in staged.items():
                    publish(part, ROOT / key)
                need(not missing(entries), "恢复后仍有文件缺失，请重新运行恢复工具。")
    print("已核对", len(entries) - len(DESKTOP), "个运行库文件和", len(DESKTOP),
          "个桌面文件，补齐", len(pending), "个文件。请运行检查插件.cmd。")


def main():
    parser = argparse.ArgumentParser(description="从对应的发行包恢复 Python、工作台程序和桌面依赖。不覆盖已存在的文件。")
    parser.add_argument("release", type=Path, help="本地 Portable.zip 或 Complete.zip 文件")
    try:
        restore(parser.parse_args().release)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
