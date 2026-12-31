"""Build a separate Windows r4 development tree offline from r2, r3 and r4."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import zipfile

ROOT = Path(__file__).absolute().parents[1]
# Release pins, set after reviewing the final ZIP, checksum list and support paths.
PATCH_SHA = 'ec2c75de41707c33e7c5d8df4340f5da3919db7263854e14cdb2a4c07710385a'
SUMS_SHA = '967c0c4c6fac9823f1bce379b8291bb1eda8d3eab889481bba49a522ce6ea18a'
EXTRA_NAMES_SHA = 'ef4de33bbe4df8fa9115fb0b5b466afb0e00fe38d46a83b5499f87107eaac2c4'


def load_previous():
    spec = importlib.util.spec_from_file_location('prepare_r3', Path(__file__).with_name('prepare_r3.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


previous = load_previous()
build = previous.helper('build_r4_update')


def member(archive, name):
    info = archive.getinfo(name)
    build.require(0 < info.file_size <= 16*1024**2 and
                  stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG) and
                  not info.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                  '更新包成员无效。' + name)
    return archive.read(info)


def portable(base, patch3, patch4):
    """Replay the exact r3 manifest before allowing the reviewed frontend changes."""
    b = build
    old, raw = previous.portable(base, patch3)
    b.require(b.digest(raw) == b.R3['Portable'] and b.digest(patch3) == b.R3_ZIP_SHA,
              'r3 更新包或便携版清单不符。')
    b.require(b.digest(patch4) == PATCH_SHA, 'r4 更新包与本版不匹配。')
    baseline = json.loads(raw, object_pairs_hook=b.unique)
    folder = b.FOLDER + '/'
    prefix = folder + 'payload/'
    with zipfile.ZipFile(io.BytesIO(patch4)) as archive:
        names = archive.namelist()
        b.require(len(names) == len({name.casefold() for name in names}), '更新包成员重名。')
        spec = json.loads(member(archive, folder+'patch.json'), object_pairs_hook=b.unique)
        b.require(spec['version'] == b.VERSION and isinstance(spec['files'], dict), 'r4 更新版本不符。')
        changed = spec['files']
        b.require(set(changed) <= set(old) and b.r3.EXE not in changed, 'r4 不得新增文件或替换桌面程序。')
        doc = dict(baseline, patch=b.VERSION, files=old | changed)
        b.require(b.difference({'Portable': baseline}, doc) == changed, 'r4 差异不符。')
        data = b.encode(doc)
        b.require(b.digest(data) == spec['targets']['Portable'], '未能重建 r4 便携版清单。')
        b.require({n for n in names if n.startswith(prefix)} == {prefix+k for k in changed},
                  'r4 更新内容与清单不一致。')
        for key, expected in changed.items():
            payload = member(archive, prefix+key)
            b.require(b.digest(payload) == expected, 'r4 更新文件摘要不符。' + key)
            if key == b.UI+'desk_api.py':
                b.check_version(old[key], payload)
            if key in b.LESSON:
                b.check_lesson(key, old[key], payload)
    return doc['files'], data


def support_names(root, files):
    """Flat source code only. No recursive scan of user projects, QA data or exports."""
    names = set(previous.extras(root))
    for directory in ('tools', 'tests'):
        folder = build.local(root / directory)
        for pattern in ('*.py', '*.mjs', '*.js', '*.cjs'):
            names.update(path.relative_to(root).as_posix() for path in folder.glob(pattern))
    return sorted(names-set(files))


def prepare(release, output, *, root=ROOT):
    b = build
    b.require(os.name == 'nt', '仅支持 Windows，使用不覆盖同名目录的重命名操作。')
    dest = previous.destination(root, output)
    b.require(not release.drive.startswith('\\\\') and '..' not in release.parts, '请选择本机发行包。')
    b.local(release)
    patch3, patch4 = b.read(root / b.r3.FILE), b.read(root / b.FILE)
    files, manifest = portable(b.read(root / b.MANIFEST), patch3, patch4)
    sums = b.read(root / 'SHA256SUMS.txt')
    b.require(b.digest(sums) == SUMS_SHA, '发行包摘要文件不匹配。')
    records = [line.split() for line in sums.decode('ascii').splitlines()]
    for name, stamp in ((b.r3.FILE,b.R3_ZIP_SHA), (b.FILE,PATCH_SHA)):
        b.require([row[0] for row in records if len(row)==2 and row[1]==name] == [stamp],
                  '更新包需要唯一的匹配摘要。' + name)
    b.r3.check_dual(root)
    restore = previous.helper('restore_runtime')
    excluded = restore.assets(files)
    support = support_names(root,files)
    b.require(b.digest(b.encode(support)) == EXTRA_NAMES_SHA,
              '开发支持文件不完整或含未登记文件。请使用干净的源码目录。')
    restore.check_parents(dest, create=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.prepare-') as tmp:
        stage = Path(tmp) / 'kit'
        for key, expected in files.items():
            if key not in excluded:
                data = b.read(root / key)
                b.require(b.digest(data) == expected, '源码与发行版不符。' + key)
                previous.put(stage, key, data)
        extra_hashes = {}
        for key in support:
            data = b.read(root / key)
            extra_hashes[key] = b.digest(data)
            previous.put(stage,key,data)
        for key, data in ((b.r3.FILE,patch3), (b.FILE,patch4), (b.MANIFEST,manifest), ('SHA256SUMS.txt',sums)):
            previous.put(stage,key,data)
            extra_hashes[key] = b.digest(data)
        restore.ROOT = stage
        restore.restore(release)
        b.require(not restore.missing(files | extra_hashes), '开发目录未通过完整校验。')
        b.require(restore.check_parents(dest) and not os.path.lexists(dest), '输出目录已被占用。')
        stage.rename(dest)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path, help='原始 Windows x64 Portable 或 Complete ZIP')
    parser.add_argument('--output', type=Path, default=ROOT/'dist'/'workbench-r4',
                        help='尚不存在的开发目录，默认 dist/workbench-r4')
    args = parser.parse_args()
    try:
        print('已准备 r4 开发目录', prepare(args.release, args.output))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
