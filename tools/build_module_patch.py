"""Rebuild the offline module update without bundling a runtime or project data.

Run under Python 3.14 with the original Complete ZIP. By default, check that
the tracked artifacts match the current sources. --output writes only into a
new folder so reviewed public files are never replaced by a routine check.
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import apply_module_patch as patch


RELEASE = 'mining-cad-mcp-2.9.16-Win64'
FILE = 'updates/mining-cad-mcp-'+patch.VERSION+'-Win64-Update.zip'
FOLDER = 'ModuleUpdate-'+patch.VERSION
SCRIPT = 'tools/apply_module_patch.py'
CMD = r'''@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if "%~1"=="" goto missing
set "P=%~f1\skills\3dmine-control\runtime\python.exe"
if not exist "%P%" goto missing
if not exist "%~f1\manage.py" goto missing
"%P%" -I -B -X utf8 "%~dp0apply_module_patch.py" "%~f1\." ACTION
set "status=%errorlevel%"
if /i not "%~2"=="--quiet" pause
exit /b %status%
:missing
echo 请把包含矿山模型工作台 EXE 的发行文件夹拖到这个 CMD 文件上。
if /i not "%~2"=="--quiet" pause
exit /b 2
'''
INFO = """矿山模型工作台 2.9.16-r2 累积更新

适用范围
原版 2.9.16、2.9.16-r1 及项目标签预览版。支持 Win64 便携版与一体包。
沿用原有工作台、Python、教程和项目文件。更新工具只修改发行目录中的指定程序文件和校验清单。

使用
1. 保存编辑并退出工作台，完整解压更新包到单独目录。
2. 找到含「矿山模型工作台.exe」和 manage.py 的文件夹，把整个文件夹拖到 Check.cmd 可只做核对。
3. 拖到 Update.cmd 完成更新，再运行原目录中的「检查插件.cmd」并重开工作台。
4. Codex 已独立安装的技能需从更新后的发行目录重新安装并重连。

还原
保留原目录下的 module-backup-2.9.16-r2 和 module-state-2.9.16-r2.json。
把同一发行文件夹拖到 Restore.cmd 即可恢复更新前版本。若突然中断，重新运行 Update.cmd 继续更新，或运行 Restore.cmd 回到原版。
自定义文件与校验清单不匹配时会停止，先另存自定义内容，使用单独解压的原版再更新。
还原只处理程序文件。用新版建立的独立设计方案请保留在新版中打开。
"""


def check_skill_sources(root, files):
    """Check managed skill trees even in a source ZIP without a Git index."""
    # Mirror the local-only exclusions in .gitignore. Never collect files from
    # the checkout into the payload automatically, even if they look like code.
    excluded_dirs = {'__pycache__', '.venv', 'dist', 'work', '3DMine项目', '3DMine练习', '个人项目'}
    excluded_files = {'移交基线.json', '本轮资料.json', '状态.json'}

    def failed(exc):
        raise exc

    skills = {name.split('/')[1] for name in files if name.startswith('skills/')}
    for skill in sorted(skills):
        base = patch.local(root/'skills'/skill)
        for folder, dirs, names in os.walk(base, onerror=failed):
            here = Path(folder)
            dirs[:] = [d for d in dirs if d not in excluded_dirs
                       and here/d != root/'skills/3dmine-control/runtime']
            for directory in dirs:
                patch.local(here/directory)
            for name in names:
                if (name in excluded_files or name.startswith('~$') or
                        name.endswith(('.pyc', '.pyo', '.pyd', '.log', '.tmp', '.lnk')) or
                        name.startswith('.env') and not name.endswith('.example')):
                    continue
                relative = (here/name).relative_to(root).as_posix()
                patch.require(relative in files, '技能文件未列入更新后的清单。'+relative)


def package(root, release):
    sums = (root/'SHA256SUMS.txt').read_text('ascii').splitlines()
    with release.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    patch.require(any(row.split() == [digest, RELEASE+'-Complete.zip'] for row in sums),
                  '需要原版 2.9.16 Complete ZIP。')
    with zipfile.ZipFile(release) as z:
        complete = z.read(RELEASE+'/checksums.json')
    patch.require(patch.BASES.get(patch.digest(complete)) == 'Complete', '原版清单不匹配。')
    payload = {name: patch.local(root/name).read_bytes() for name in patch.PATHS}
    hashes = {name: patch.digest(b) for name, b in payload.items()}
    spec = dict(version=patch.VERSION, files=hashes, targets={})
    manifests = {}
    for kind in ('Portable', 'Complete'):
        m = patch.manifest(complete)
        if kind == 'Portable':
            m['files'] = {k: v for k, v in m['files'].items()
                          if not k.startswith('教程/') and k != '打开教程.html'}
        original = patch.encode(m)
        patch.require(patch.BASES.get(patch.digest(original)) == kind, '无法还原基础校验清单。')
        m['files'].update(hashes)
        m['patch'] = patch.VERSION
        spec['targets'][kind] = patch.digest(patch.encode(m))
        manifests[kind] = patch.updated(original, spec)
    # New and changed sources must be included explicitly in the update list.
    target_files = patch.manifest(manifests['Portable'])['files']
    check_skill_sources(root, target_files)
    for name, expected in target_files.items():
        if not (name.startswith('skills/') or name in ('manage.py', 'start.pyw')):
            continue
        if name.startswith('skills/3dmine-control/runtime/'):
            continue
        patch.require(patch.digest(patch.local(root/name).read_bytes()) == expected,
                      '未列入更新范围的程序文件有改动。'+name)
    config = patch.encode(spec)
    code = (root/SCRIPT).read_text('utf8')
    code, n = re.subn(r"(?m)^PATCH_SHA256 = '[a-z0-9]+'$",
                      "PATCH_SHA256 = '"+patch.digest(config)+"'", code)
    patch.require(n == 1, '找不到更新工具的摘要字段。')
    files = {'patch.json': config, 'apply_module_patch.py': code.encode('utf8'),
             '使用说明.txt': INFO.replace('\n', '\r\n').encode('utf-8-sig')}
    for filename, mode in [('Update', 'apply'), ('Restore', 'restore'), ('Check', 'check')]:
        files[filename+'.cmd'] = CMD.replace('ACTION', mode).replace('\n', '\r\n').encode('utf8')
    files.update({'payload/'+name: b for name, b in payload.items()})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as z:
        for name, b in sorted(files.items()):
            info = zipfile.ZipInfo(FOLDER+'/'+name, (2026, 12, 30, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0x20
            z.writestr(info, b, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    content = buffer.getvalue()
    sums = [row for row in sums if row.strip() and row.split()[-1] != FILE]
    sums.append(patch.digest(content)+'  '+FILE)
    return {FILE: content, SCRIPT: files['apply_module_patch.py'],
            'SHA256SUMS.txt': ('\n'.join(sums)+'\n').encode('ascii'),
            'checksums.json': manifests['Portable']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('complete', type=Path)
    parser.add_argument('--output', type=Path, help='输出至新目录，省略时检查仓库中的文件')
    args = parser.parse_args()
    artifacts = package(ROOT, args.complete)
    if args.output:
        args.output.mkdir(exist_ok=False)
    for name, data in artifacts.items():
        if args.output:
            out = args.output/name
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open('xb') as f:
                f.write(data)
        else:
            patch.require((ROOT/name).read_bytes() == data, '需要重新生成 '+name)
        print(patch.digest(data), name)


if __name__ == '__main__':
    main()
