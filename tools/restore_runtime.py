"""Restore missing runtime and desktop assets from the exact matching release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = "skills/3dmine-control/runtime/"
ID = "3dmine-control"


def need(condition, why):
    if not condition:
        raise ValueError(why)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description="从对应的发行包恢复 Python、工作台程序和桌面依赖。不覆盖已存在的文件。")
    parser.add_argument("release", type=Path, help="本地 Portable.zip 或 Complete.zip 文件")
    args = parser.parse_args()
    manifest = json.loads((ROOT/"checksums.json").read_bytes())
    need(manifest["id"] == ID, "技能不匹配。")
    accepted = {line.split()[0] for line in (ROOT/"SHA256SUMS.txt").read_text("ascii").splitlines() if line.strip()}
    need(sha(args.release) in accepted, "ZIP 摘要与当前源码版本不符。")
    target = ROOT/RUNTIME
    need(not target.is_symlink() and not target.is_junction(), "运行库目录不得为链接。")
    need(target.resolve() == target and target.parent.is_dir(), "请检查源目录和目录链接。")
    kit = "mining-cad-mcp-" + manifest["version"] + "-Win64/"
    entries = {key: value for key, value in manifest["files"].items() if key.startswith(RUNTIME)}
    need(RUNTIME+"python.exe" in entries, "清单缺失运行库。")
    with zipfile.ZipFile(args.release) as archive, tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp)/"runtime"
        fresh = not target.exists()
        for key, value in entries.items():
            if not fresh:
                current=ROOT/key
                need(current.is_file() and current.resolve()==current and sha(current)==value,
                     "已有运行库与本版不符，请用全新源代码目录。")
                continue
            dest = stage/key[len(RUNTIME):]
            need(dest.resolve().is_relative_to(stage) and dest.name, "路径无效。")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(kit+key) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            need(sha(dest)==value, "文件校验失败，" + key)
        desktop=["矿山模型工作台.exe","WebView2-LICENSE.txt","Microsoft.Web.WebView2.Core.dll",
                 "Microsoft.Web.WebView2.WinForms.dll","WebView2Loader.dll","工作台示例.html"]
        additions=[]
        for key in desktop:
            value=manifest["files"][key]
            original=ROOT/key
            if os.path.lexists(original):
                need(original.resolve()==original and original.is_file() and sha(original)==value,
                     "已有桌面组件与当前版本不同，不覆盖。")
                continue
            part=Path(tmp)/key
            with archive.open(kit+key) as src, part.open("xb") as dst:
                shutil.copyfileobj(src,dst)
            need(sha(part)==value,"桌面组件校验失败，"+key)
            additions.append((part,original))
        if fresh:stage.rename(target)
        for part,original in additions:part.rename(original)
    print("已核对",len(entries),"个运行库文件和",len(desktop),"个桌面文件。请运行检查插件.cmd。")


if __name__ == "__main__":
    main()
