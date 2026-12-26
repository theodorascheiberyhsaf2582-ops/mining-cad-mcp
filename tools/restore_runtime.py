"""Restore just this tag's verified Windows runtime from a local release ZIP."""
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
    parser = argparse.ArgumentParser(description="从同版本发行包恢复源代码所用的 Python 环境。只恢复缺失的整个 runtime 目录。")
    parser.add_argument("release", type=Path, help="本地 Portable.zip 或 Complete.zip 文件")
    args = parser.parse_args()
    manifest = json.loads((ROOT/"checksums.json").read_bytes())
    need(manifest["id"] == ID, "技能不匹配。")
    accepted = {line.split()[0] for line in (ROOT/"SHA256SUMS.txt").read_text("ascii").splitlines() if line.strip()}
    need(sha(args.release) in accepted, "ZIP 摘要与当前源码版本不符。")
    target = ROOT/RUNTIME
    need(not target.exists() and not target.is_symlink(), "运行库目录已存在，不会覆盖。")
    need(target.resolve() == target and target.parent.is_dir(), "请检查源目录和目录链接。")
    kit = "mining-cad-mcp-" + manifest["version"] + "-Win64/"
    entries = {key: value for key, value in manifest["files"].items() if key.startswith(RUNTIME)}
    need(RUNTIME+"python.exe" in entries, "清单缺失运行库。")
    with zipfile.ZipFile(args.release) as archive, tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp)/"runtime"
        for key, value in entries.items():
            dest = stage/key[len(RUNTIME):]
            need(dest.resolve().is_relative_to(stage) and dest.name, "路径无效。")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(kit+key) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            need(sha(dest)==value, "文件校验失败，" + key)
        stage.rename(target)
    print("已恢复", len(entries), "个运行库文件。请运行检查插件.cmd。")


if __name__ == "__main__":
    main()
