"""Assemble a Windows r3 developer tree offline without editing the source checkout."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).absolute().parents[1]
PATCH_SHA = 'fc0dc3b006812abaa9f373f88123bb3f053f7c6c13b91a9a4c96b5593642d0ad'
SUMS_SHA = '0b85ea7805c9234e1142ec4d04f310765e4b9cb300613ced8f671f12b2afd4ad'
EXTRA_NAMES_SHA = 'c3f2be8eb8078b01e7cf0053cbe5e58fad7220ed6426eca8b64f085dec99ff50'


def helper(name):
    # An independent module instance keeps restore_runtime's root local to each build.
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = helper('build_r3_update')


def portable(base, patch):
    """Derive the target locally. Only the published baseline and exact update are accepted."""
    b = build
    b.require(b.digest(base) == b.R2['Portable'], '需要原始 r2 便携版基线。')
    b.require(b.digest(patch) == PATCH_SHA, '更新包与本版不匹配。')
    old = json.loads(base, object_pairs_hook=b.unique)
    with zipfile.ZipFile(io.BytesIO(patch)) as archive:
        raw = archive.read(b.FOLDER + '/patch.json')
    spec = json.loads(raw, object_pairs_hook=b.unique)
    b.require(spec['version'] == b.VERSION, '更新包版本错误。')
    doc = dict(old, patch=b.VERSION, files=old['files'] | spec['files'])
    b.require(b.difference({'Portable': old}, doc) == spec['files'], '更新包差异不符。')
    data = b.encode(doc)
    b.require(b.digest(data) == spec['targets']['Portable'], '未能重建本版清单。')
    return doc['files'], data


def destination(root, out):
    b = build
    for path in (root, out):
        b.require(not path.drive.startswith('\\\\') and '..' not in path.parts, '请使用本机普通目录。')
        b.local(path)
    dest = out.absolute()
    b.require(dest.name and not os.path.lexists(dest), '输出目录已存在，请另选新目录。')
    b.require(not dest.is_relative_to(root) or dest.parent == root / 'dist',
              '请在源码目录外或 dist 下直接新建开发目录。')
    return dest


def extras(root):
    """Flat, source-only support files for the tests. Never recurse into a workspace."""
    for directory, patterns in (
            ('tools', ('*.py',)), ('tests', ('test_*.py', 'test_*.mjs', 'test_*.js')),
            ('desktop', ('MiningDesk.cs', 'MiningDesk.manifest'))):
        folder = build.local(root / directory)
        for pattern in patterns:
            for path in sorted(folder.glob(pattern)):
                yield path.relative_to(root).as_posix()
    for name in ('linxi', 'quantities', 'reconnect', 'ventilation', 'yunxiu'):
        folder = build.local(root / 'examples' / name)
        for path in sorted(folder.glob('*')):
            if path.suffix in {'.py', '.html', '.js', '.css', '.md', '.txt', '.json'}:
                yield path.relative_to(root).as_posix()


def put(root, key, data):
    path = root / key
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open('xb') as stream:
        stream.write(data)


def prepare(release, output, *, root=ROOT):
    b = build
    b.require(os.name == 'nt', '仅支持 Windows，使用不覆盖同名目录的重命名操作。')
    dest = destination(root, output)
    b.local(release)
    patch = b.read(root / b.FILE)
    files, manifest = portable(b.read(root / b.MANIFEST), patch)
    sums = b.read(root / 'SHA256SUMS.txt')
    b.require(b.digest(sums) == SUMS_SHA, '发行包摘要文件不匹配。')
    b.check_dual(root)
    restore = helper('restore_runtime')
    excluded = restore.assets(files)
    support = sorted(set(extras(root)) - set(files))
    b.require(b.digest(b.encode(support)) == EXTRA_NAMES_SHA,
              '开发支持文件不完整或含未登记文件。请使用干净的源码目录。')
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.prepare-') as tmp:
        stage = Path(tmp) / 'kit'
        for key, expected in files.items():
            if key in excluded:
                continue
            data = b.read(root / key)
            b.require(b.digest(data) == expected, '源码与发行版不符。' + key)
            put(stage, key, data)
        for key in support:
            put(stage, key, b.read(root / key))
        put(stage, b.FILE, patch)
        put(stage, b.MANIFEST, manifest)
        put(stage, 'SHA256SUMS.txt', sums)
        restore.ROOT = stage
        restore.restore(release)
        b.require(not restore.missing(files) and b.read(stage / b.MANIFEST) == manifest,
                  '开发目录未通过完整校验。')
        b.require(restore.check_parents(dest) and not os.path.lexists(dest), '输出目录已被占用。')
        stage.rename(dest)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path, help='原始 Windows x64 Portable 或 Complete ZIP')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist' / 'workbench-r3',
                        help='尚不存在的开发目录，默认 dist/workbench-r3')
    args = parser.parse_args()
    try:
        print('已准备 r3 开发目录', prepare(args.release, args.output))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
