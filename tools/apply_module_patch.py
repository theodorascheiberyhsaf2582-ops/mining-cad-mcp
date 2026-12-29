"""Apply or undo the 2.9.16-r1 desktop module patch, entirely offline."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

HERE = Path(__file__).resolve().parent
VERSION = '2.9.16-r1'
SCRIPTS = ('desk.js', 'desk_api.py', 'desk_navigation.py', 'panel_host.py',
           'project_modules.py', 'project_shelf.css', 'project_shelf.js', 'project_shelf.py')
PATHS = tuple('skills/mining-cad/scripts/' + name for name in SCRIPTS) + (
    'skills/mining-cad/references/workbench.md', 'checksums.json')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local(path):
    for parent in (path, *path.parents):
        require(not parent.is_symlink() and not parent.is_junction(), '无法通过链接更新文件。')
    return path


def read(path):
    local(path)
    if not path.exists():
        return None
    require(path.is_file(), '文件位置存在同名目录。')
    return path.read_bytes()


def digest(raw):
    return sha256(raw).hexdigest() if raw is not None else None


def write(path, data):
    local(path)
    if data is None:
        path.unlink()
        return
    temp = path.with_name('.patch-' + uuid4().hex)
    try:
        with temp.open('xb') as output:
            output.write(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def apply(root, restore=False):
    root = local(root.absolute())
    require(root.is_dir() and (root / '矿山模型工作台.exe').is_file(), '请选择包含工作台 EXE 的 2.9.16 发行目录。')
    spec = json.loads(read(HERE / 'patch.json'))
    require(spec['version'] == VERSION and set(spec['before']) == set(spec['after']) == set(PATHS),
            '补丁文件清单不完整。')
    current = {name: read(root / name) for name in PATHS}
    state = {name: digest(data) for name, data in current.items()}
    before, after = spec['before'], spec['after']
    backup = local(root / ('module-backup-' + VERSION))
    source = HERE / 'payload'
    if restore:
        source = backup
        before, after = after, before
    if state == after:
        print('目标版本已存在，无需重复操作。')
        return
    for name in PATHS:
        require(state[name] == before[name], '基础版本不匹配或文件已被修改，未写入。请核对 ' + name)
    expected = json.loads(current['checksums.json'])
    require(expected['version'] == '2.9.16' and expected['id'] == '3dmine-control', '仅适用 2.9.16。')
    for name in ('矿山模型工作台.exe', 'manage.py', 'skills/3dmine-control/runtime/python.exe'):
        require(digest(read(root / name)) == expected['files'][name], '基础包不完整，请核对 ' + name)
    payload = {name: read(source / name) for name in PATHS}
    require(all(digest(payload[name]) == after[name] for name in PATHS), '更新或还原文件缺失、已更改。')
    if not restore:
        if not backup.exists():
            with tempfile.TemporaryDirectory(dir=root) as directory:
                stage = Path(directory) / 'original'
                for name, data in current.items():
                    if data is not None:
                        (stage / name).parent.mkdir(parents=True, exist_ok=True)
                        (stage / name).write_bytes(data)
                stage.rename(backup)
        require(all(read(backup / name) == current[name] for name in PATHS), '备份与当前版本不一致，保留原文件。')
    done = []
    try:
        for name in PATHS:
            require(read(root / name) == current[name], '更新期间文件发生变化。')
            write(root / name, payload[name])
            done.append(name)
        require(all(read(root / name) == payload[name] for name in PATHS), '更新后复核未通过。')
    except BaseException:
        for name in reversed(done):
            write(root / name, current[name])
        raise
    print('已还原 2.9.16。' if restore else '已更新至 2.9.16-r1。请运行「检查插件.cmd」后重新打开工作台。')


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 3 and sys.argv[2] in ('apply', 'restore'), '请使用补丁内的 CMD 入口。')
        apply(Path(sys.argv[1]), sys.argv[2] == 'restore')
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print('未完成。', exc, file=sys.stderr)
        raise SystemExit(1)
