"""Offline, reversible update for released 2.9.16 desktop distributions.

Use the distribution's embedded Python with -I -B. The patch is cumulative.
The backup retains the exact incoming manifest, including edition and add-ons.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from uuid import uuid4

HERE = Path(__file__).absolute().parent
VERSION = '2.9.16-r2'
MANIFEST = 'checksums.json'
BACKUP = 'module-backup-' + VERSION
JOURNAL = 'module-state-' + VERSION + '.json'
PATCH_SHA256 = '16e93a937cce62c7f313cd87fa48cb31e98978954f22aa5620a16200d40e10ff'
# Original, r1 and the project-tab preview. A patch is not a release archive.
BASES = {
    '35bc4d7550f7fe1f11ad5facc112dbaa8c823d848459ee84bf9335e81c1a41fd': 'Portable',
    '6a8386f6351333d5fc09e5e04d67a553363eb135ca189cc7683fae081cd93c0f': 'Portable',
    '959058d5f068e48fe156cd0c86c53c6b863c8303e53bb00f70c9f8d0f108d7c7': 'Portable',
    '354571c047eaea2374362e9d2b50673898fbd0f4fe00ab0165f30ae3b7594ea5': 'Complete',
    '899fb28b48f2306591e9628ef977bc12aa2e7a4fd74faa28a93fab4277084b59': 'Complete',
    'e9aa27d67244e4fb6687e8dda9890674f43123403b6c5685b3aeb53c91595aa2': 'Complete',
}
UI = (
    'cad_move.js', 'cad_skin.css', 'cad_tools.js', 'cad_ui.css', 'compare.css', 'compare.js', 'desk.css', 'desk.html',
    'desk.js', 'desk_api.py', 'desk_appearance.py', 'desk_navigation.py', 'desk_plans.js', 'desk_report.py',
    'desk_realtime.js', 'desk_studies.css', 'desk_studies.js', 'desk_studies.py', 'desk_style_parts.py',
    'desk_station.js', 'desk_facility_map.js', 'desk_live_profile.js', 'desk_cut.js', 'desk_clearance.js', 'desk_contour.js', 'desk_depth.js', 'desk_lens.js', 'desk_marks.js', 'project_atlas.js', 'project_segments.js', 'project_landing.js',
    'desk_view.js', 'desk_controls.js', 'realtime.html', 'realtime.css',
    'mine_scene/viewer.js', 'panel_host.py', 'project_cover.js', 'project_report.js',
    'project_modules.py', 'project_shelf.css', 'project_shelf.js', 'project_shelf.py',
    'report_scene.js', 'yunxiu/viewer.js',
)
PATHS = tuple('skills/mining-cad/scripts/'+s for s in UI) + (
    'skills/mining-cad/references/workbench.md',
    'skills/3dmine-control/scripts/mine_publish.py',
    'skills/3dmine-control/scripts/native_project.py',
    'skills/3dmine-control/scripts/mine_gis.py',
    'skills/3dmine-control/scripts/mine_link.py',
    'skills/3dmine-control/scripts/sync_controls.py',
    'skills/3dmine-control/scripts/sync_layout.py',
    'skills/3dmine-control/scripts/sync_live.py',
    'skills/3dmine-control/scripts/sync_live_api.py',
    'skills/3dmine-control/scripts/sync_model.py',
    'skills/3dmine-control/scripts/sync_native_live.py',
    'skills/3dmine-control/scripts/sync_scenarios.py',
    'skills/3dmine-control/scripts/sync_store.py',
    'skills/solidcraft-control/scripts/live_sections.py',
    'skills/solidcraft-control/scripts/live_document.py',
)
ESSENTIALS = ('矿山模型工作台.exe', 'manage.py', 'skills/3dmine-control/runtime/python.exe')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1)+'\n').encode('utf8')


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def local(path):
    """Reject redirection, including a junction anywhere above the requested path."""
    for item in (*reversed(path.parents), path):
        require(item.name != '..', '请使用没有上级跳转的路径。')
        try:
            s = item.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(s.st_mode) and not (getattr(s, 'st_file_attributes', 0) &
                stat.FILE_ATTRIBUTE_REPARSE_POINT), '无法通过链接或重解析点操作文件。'+str(item))
    return path


def read(path):
    local(path)
    if not os.path.lexists(path):
        return None
    require(path.is_file() and path.stat().st_size <= 16*1024**2, '补丁文件无效。'+str(path))
    return path.read_bytes()


def read_spec():
    raw = read(HERE/'patch.json')
    require(raw is not None and digest(raw) == PATCH_SHA256, '补丁清单缺失或有改动。请重新解压。')
    spec = json.loads(raw)
    require(isinstance(spec, dict) and set(spec) == {'version', 'files', 'targets'} and
            spec['version'] == VERSION and isinstance(spec['files'], dict) and
            set(spec['files']) == set(PATHS) and isinstance(spec['targets'], dict) and
            set(spec['targets']) == {'Portable', 'Complete'} and
            all(isinstance(v, str) and re.fullmatch(r'[a-f0-9]{64}', v)
                for v in (*spec['targets'].values(), *spec['files'].values())),
            '补丁清单格式不正确。')
    return spec


def manifest(raw):
    # Only called for bytes matching a published or locally pinned digest.
    data = json.loads(raw)
    require(data['id'] == '3dmine-control' and data['version'] == '2.9.16' and
            isinstance(data['files'], dict) and set(ESSENTIALS) <= data['files'].keys(),
            '仅支持含工作台 EXE 和便携 Python 的 2.9.16 发行目录。')
    return data


def updated(original, spec):
    edition = BASES.get(digest(original))
    require(edition, '基础版本不匹配，或检查清单有改动。')
    record = manifest(original)
    record['files'].update(spec['files'])
    record.pop('local_extension', None)
    record['patch'] = VERSION
    result = encode(record)
    require(digest(result) == spec['targets'][edition], '补丁与当前发行目录不匹配。')
    return result


def verify_skill_inventory(root, files, skip):
    """Match manage.py's per-skill inventory without importing the installation."""
    def failed(exc):
        raise exc

    # Only the installed skills are whole trees. The backup and payload are
    # partial, and personal files elsewhere in the distribution are unrelated.
    skills = {name.split('/')[1] for name in files if name.startswith('skills/')}
    for skill in sorted(skills):
        base = local(root/'skills'/skill)
        for folder, dirs, names in os.walk(base, onerror=failed):
            for dirname in dirs:
                local(Path(folder)/dirname)
            for filename in names:
                path = Path(folder)/filename
                name = path.relative_to(root).as_posix()
                # interrupted() separately checks the exact old/new bytes for
                # these paths, including new files absent from the old manifest.
                if name in files or name in skip:
                    continue
                relative = path.relative_to(base).as_posix()
                if '/__pycache__/' in relative and relative.endswith('.pyc') and local(path).is_file():
                    continue
                raise ValueError('技能目录中有清单以外的文件，请先另存到技能目录外。'+name)


def verify(root, raw, *, skip=()):
    require(read(root/MANIFEST) == raw, '清单已被其他程序修改。')
    files = manifest(raw)['files']
    verify_skill_inventory(root, files, skip)
    for name, expected in files.items():
        if name in skip:
            continue
        path = local(root/name)
        require(path.is_file(), '发行文件缺失。'+name)
        with path.open('rb') as f:
            actual = hashlib.file_digest(f, 'sha256').hexdigest()
        require(actual == expected, '文件校验失败，已保留本机内容。'+name)


def snapshot(root, raw):
    files = manifest(raw)['files']
    data = {}
    for name in PATHS:
        data[name] = read(root/name)
        require(digest(data[name]) == files.get(name), '文件缺失、已修改或有同名文件。'+name)
    data[MANIFEST] = raw
    return data


def staging_file(path):
    # A killed process can leave this file behind. Keep it on the same volume
    # but outside the skills that manage.py checks, including during rollback.
    for name in (JOURNAL, MANIFEST, *PATHS):
        if path.match(name):
            return path.parents[name.count('/')] / ('.patch-'+uuid4().hex)
    raise ValueError('无法确定发行目录。'+str(path))


def write(path, data, expected):
    """Replace one file atomically. Never remove a pre-existing staging file."""
    local(path)
    if data is None:
        require(read(path) == expected, '文件已发生变化，未移除。'+str(path))
        path.unlink()
        return
    temp = staging_file(path)
    created = False
    try:
        with temp.open('xb') as f:
            created = True
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        require(read(path) == expected, '临提交时文件发生变化，已保留。'+str(path))
        if expected is not None:
            os.replace(temp, path)
        elif os.name == 'nt':
            # Windows rename will not replace a destination created concurrently.
            temp.rename(path)
        else:
            os.link(temp, path)
            temp.unlink()
        created = False
    finally:
        if created:
            temp.unlink(missing_ok=True)


@contextmanager
def exclusive(root):
    path = local(root/('.'+VERSION+'.lock'))
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_TEMPORARY', 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        raise ValueError('该目录正在更新或还原，请稍后重试。') from None
    try:
        yield
    finally:
        os.close(fd)
        if not getattr(os, 'O_TEMPORARY', 0):
            path.unlink(missing_ok=True)


def backup_once(path, original):
    if not os.path.lexists(local(path)):
        with tempfile.TemporaryDirectory(dir=path.parent, prefix='.saving-') as tmp:
            stage = Path(tmp)/'original'
            for name, data in original.items():
                if data is None:
                    continue
                dst = local(stage/name)
                dst.parent.mkdir(parents=True, exist_ok=True)
                # Backups never use write(), which is reserved for live changes.
                with dst.open('xb') as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
            require(not os.path.lexists(path), '备份目录已被其他程序占用。')
            stage.rename(path)
    require(all(read(path/name) == data for name, data in original.items()),
            '已有备份与当前版本不符，未覆盖任何文件。')


def transaction(root, before, after):
    changed = []
    try:
        for name, data in after.items():  # manifest goes last, in either direction
            target = root/name
            require(read(target) == before[name], '操作期间文件发生变化。'+name)
            if before[name] != data:
                write(target, data, before[name])
                changed.append(name)
        verify(root, after[MANIFEST])
        require(all(read(root/n) == v for n, v in after.items()), '更新后文件复核失败。')
    except BaseException as cause:
        conflicts = []
        for name in reversed(changed):
            try:
                path = root/name
                if read(path) != after[name]:
                    conflicts.append(name)
                    continue
                write(path, before[name], after[name])
                if read(path) != before[name]:
                    conflicts.append(name)
            except (OSError, ValueError):
                conflicts.append(name)
        if conflicts:
            raise ValueError('更新未完成，以下文件被占用或已变更，请保留原备份并核对。'+'、'.join(conflicts)) from cause
        raise


def journal(base, target, state):
    return encode(dict(version=VERSION, base=digest(base), target=digest(target), state=state))


def interrupted(root, before, target, raw):
    """Recognize only exact old/new bytes after a terminated installer."""
    require(raw in (before[MANIFEST], target), '更新记录与发行清单不匹配，已保留目录。')
    verify(root, raw, skip=PATHS)
    expected = manifest(target)['files']
    current = {}
    for name in PATHS:
        data = read(root/name)
        require(data == before[name] or digest(data) == expected[name],
                '上次操作中断后此文件还有其他改动，已保留。'+name)
        current[name] = data
    current[MANIFEST] = raw
    return current


def apply(root, restore=False, *, dry_run=False):
    root = local(Path(root).absolute())
    require(root.is_dir() and local(root/ESSENTIALS[0]).is_file(),
            '请选择包含矿山模型工作台 EXE 的发行目录。')
    spec = read_spec()
    raw = read(root/MANIFEST)
    tag = digest(raw)
    current = tag in spec['targets'].values()
    require(current or tag in BASES, '未识别的发行版本或校验清单。请勿覆盖自定义版本。')
    backup = local(root/BACKUP)
    ledger = local(root/JOURNAL)
    prior = read(ledger)
    if prior is not None:
        original = read(backup/MANIFEST)
        require(original is not None and digest(original) in BASES, '原版备份缺失或被修改。')
        target = updated(original, spec)
        state = next((s for s in ('apply', 'restore', 'installed')
                      if journal(original, target, s) == prior), None)
        require(state, '本机更新记录与备份不一致，请保留原文件。')
        old = snapshot(backup, original)
        if state == 'installed':
            require(raw == target, '安装记录与当前版本不匹配。')
            verify(root, raw)
            if not restore:
                print('已安装当前版本，已复核发行文件和原版备份。')
                return
            before = snapshot(root, raw)
        else:
            before = interrupted(root, old, target, raw)
            print('已核对上次中断的操作，可继续更新或还原。')
    else:
        require(not current, '本机缺少更新记录，无法确定原版本，请保留当前目录。')
        verify(root, raw)
        before = snapshot(root, raw)
        if restore:
            print('当前目录尚未安装此更新，已复核发行文件。')
            return
        original = raw
        target = updated(original, spec)
        old = before
        if os.path.lexists(backup):
            require(all(read(backup/n) == data for n, data in old.items()),
                    '已有备份与当前版本不一致，未覆盖任何文件。')
    after = old if restore else snapshot(HERE/'payload', target)
    if dry_run:
        print('校验通过，可以还原。' if restore else '校验通过，可以更新。')
        return
    with exclusive(root):
        require(read(root/MANIFEST) == raw and read(ledger) == prior, '版本已变化，请重试。')
        if prior is None:
            backup_once(backup, old)
        else:
            require(all(read(backup/n) == data for n, data in old.items()), '备份发生变化。')
        # A durable intent precedes any program file replacement. Keep it on
        # incomplete rollback so the next attempt can verify both byte sets.
        pending = journal(original, target, 'restore' if restore else 'apply')
        write(ledger, pending, prior)
        try:
            transaction(root, before, after)
        except BaseException:
            if all(read(root/n) == data for n, data in before.items()):
                write(ledger, prior, pending)
            raise
        try:
            write(ledger, None if restore else journal(original, target, 'installed'), pending)
        except OSError as exc:
            # The files and manifest already passed verification. The pending
            # journal lets the same command verify them again and finish.
            status, command = (('程序文件已还原，更新记录尚未清除。', 'Restore.cmd') if restore else
                               ('程序文件已更新，安装记录尚未写完。', 'Update.cmd'))
            raise ValueError(status + '请保留备份和记录，排除文件占用或写入错误后，'
                             '将同一发行目录重新拖到 ' + command + '。' + str(exc)) from exc
    print('已还原至更新前的版本。' if restore else
          '已更新到 '+VERSION+'，请重新打开工作台。独立安装的技能需另行更新。')


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 3 and sys.argv[2] in ('apply', 'restore', 'check', 'check-restore'),
                '请使用更新包内的 CMD 入口。')
        mode = sys.argv[2]
        apply(Path(sys.argv[1]), mode.endswith('restore'), dry_run=mode.startswith('check'))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print('未完成。', exc, file=sys.stderr)
        raise SystemExit(1)
