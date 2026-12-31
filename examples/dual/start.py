"""Local Windows launcher for the two fictional lessons. No user paths accepted."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).absolute().parent
APP = HERE.parents[1]
PY = 'skills/3dmine-control/runtime/python.exe'
EXE = '矿山模型工作台.exe'
API = 'skills/mining-cad/scripts'
WORK = '双案例工作区'
SETTINGS = '教学设置'
PIT, CLOUD, WEST = '青峰露天矿', '云岫铜矿', '西翼调坡加宽风网'
EXAMPLES = {'云岫-实体井巷': 'yunxiu_physical', '云岫-通风教学': 'yunxiu_air', WEST: 'yunxiu_west'}
AIR = '0b844666f0f04b560de32d8b52e4311577b4f343583e40f5e7b82770a40d4198'
GROUP = '工作台导出/项目归属/项目分组.json'
GROUPS = dict(schema='desk-project-groups/1', projects=[],
              quick=dict(session=WEST, source_sha256=AIR, airway=88))
SEED_SHA = '1288d408226f3cb9d8b1ed15ce3b6794a92cd08d781737732e81bf3387d9257b'
GEOMETRY = {
    '地质': '591aa4ff1ed37a20290ef19fcc5981d8129a859bc8968fa0a8bf180de6513b71',
    '采场': '9860004f98d5576fa16443c61e235d4fcac2a78c2172b5b41e9b31ab723b7ecc',
    '道路': '1b41d1e268e259c5f19522b8323e4414ab29188384b1b4e0bc643f97d7844ec8',
    '工业场地': '7c9954608b6917b779a59067e3d7b5163628d9a4be0508cec16fbd0249a0d263',
}
MARKER = '双案例入口.json'
STAMP = dict(schema='desk-dual/1', projects=[PIT, CLOUD], fictional=True)
BUSY = '另一个窗口正在准备教学工作区，请稍后再打开。'
CONFLICT = '同名目录、文件或工程已存在。已保留原内容，请在新的空目录完整解压后重试。'


class LessonError(ValueError):
    pass


def require(test, message):
    if not test:
        raise LessonError(message)


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode('utf8')


def local(p):
    """Reject redirected parents, including broken directory junctions."""
    require(p.is_absolute() and '..' not in p.parts and not str(p).startswith(('\\\\', '//')),
            '请在本机普通文件夹运行。')
    for folder in (*reversed(p.parents), p):
        try:
            s = folder.lstat()
        except FileNotFoundError:
            break
        require(not stat.S_ISLNK(s.st_mode) and
                not getattr(s, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                '教学目录不支持链接或重解析点。')
    return p


def read(p, limit=1024*1024):
    s = local(p).lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_size <= limit and s.st_nlink == 1,
            '教学文件应为本机独立文件。')
    return p.read_bytes()


def write(p, raw):
    local(p).parent.mkdir(parents=True, exist_ok=True)
    with p.open('xb') as stream:
        stream.write(raw)


def make_terrain():
    """Compute the four fictional scenes from the bundled, readable formulae."""
    from importlib.util import module_from_spec, spec_from_file_location
    scripts = local(APP/'skills/3dmine-control/scripts')
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    spec = spec_from_file_location('workbench_dual_terrain', local(HERE/'terrain.py'))
    terrain = module_from_spec(spec)
    spec.loader.exec_module(terrain)
    return terrain.generate()


def seed(source):
    modules = ('地质', '采场', '道路', '工业场地')
    allowed = ['教学示例.json', '读图练习.txt', '项目入口.json']
    allowed.extend(module+'/模块.json' for module in modules)
    files = {k: read(source/k) for k in allowed}
    hashes = {k: sha256(v).hexdigest() for k, v in files.items()}
    require(sha256(encode(hashes)).hexdigest() == SEED_SHA,
            '青峰教学源与发行版不同。请核对解压结果，不会导入其他数据。')
    models = make_terrain()
    require(set(models) == {f'{m}/青峰教学_{m}.3dp' for m in modules} and
            all(type(b) is bytes and 0 < len(b) <= 1024*1024 for b in models.values()),
            '青峰教学模型生成结果异常，未写入工作区。')
    import native_cab
    # Verify the raw member names and contents. Different compatible zlib
    # implementations can produce different compressed bytes for the same model.
    for key, raw in models.items():
        module = key.split('/')[0]
        try:
            items = native_cab.unpack(raw)
        except ValueError as exc:
            raise LessonError('无法核对青峰教学模型。') from exc
        members = {str(k): sha256(v).hexdigest() for k, v in items.items()}
        require(sha256(encode(members)).hexdigest() == GEOMETRY[module],
                '青峰教学几何与公式校验不一致，未写入工作区。')
        metadata = module+'/模块.json'
        expected = json.loads(files[metadata])['sources'][0]['sha256'].encode('ascii')
        require(files[metadata].count(expected) == 1, '请核对模块清单。')
        files[metadata] = files[metadata].replace(expected, sha256(raw).hexdigest().encode('ascii'))
        files[key] = raw
    return files


def environment(work):
    home = local(work/SETTINGS)
    paths = dict(USERPROFILE=home, LOCALAPPDATA=home, APPDATA=home, TEMP=home, TMP=home,
                 WEBVIEW2_USER_DATA_FOLDER=home/'WebView')
    return {key: str(local(path)) for key, path in paths.items()}


@contextmanager
def isolated(work):
    changes = environment(work)
    old = {key: os.environ.get(key) for key in changes}
    try:
        os.environ.update(changes)
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def inspect_initial(work):
    import desk_api as api
    desk = api.Desk(work, desktop=True)
    try:
        home = desk.home()
        projects = {g['name']: g for g in home['projects']}
        require(len(home['projects']) == 2 and set(projects) == {PIT, CLOUD} and
                not home['roads'] and not home['batches'] and not home['monitored'],
                '教学项目范围异常。')
        pit, mine = projects[PIT], projects[CLOUD]
        require(pit.get('lesson') == 'pit' and pit['view'] == 'bundle' and
                mine['view'] == 'yunxiu' and mine.get('quick') == dict(session=WEST, airway=88) and
                set(mine['sessions']) == set(EXAMPLES) and len(home['sessions']) == 3,
                '请核对双案例标记和工作台更新版本。')
        scene = desk.request('project_model', dict(project=PIT, session=None))
        require(len(scene['layers']) == 35 and scene['meshes'] == 30 and scene['lines'] == 21,
                '青峰教学几何校验失败。')
        for name, example in EXAMPLES.items():
            status = api.S.status(work, name, verify=True)
            expected = 'yunxiu_air' if name == WEST else example
            require(status['state'] == 'clean' and status['teaching'] is True and
                    status['no'] == 1 and status['example'] == expected and
                    status['metrics']['airways'] == (238 if expected == 'yunxiu_physical' else 199),
                    '云岫教学会话校验失败。')
            if name == WEST:
                require(status['source_sha256'] == AIR and
                        status['history'][0]['fields']['edge:88:width']['after'] == 5.6,
                        '西翼 V088 初始方案有误。')
    finally:
        desk.close()


def create(work, files):
    work.mkdir()
    (work/SETTINGS).mkdir()
    with isolated(work):
        import desk_api as api
        for key, raw in files.items():
            write(work/'全矿项目'/PIT/key, raw)
        write(work/GROUP, encode(GROUPS))
        for name, example in EXAMPLES.items():
            print('正在生成', name, flush=True)
            api.S.create(work, name, example=example)
        inspect_initial(work)
        write(work/MARKER, encode(STAMP))


def existing(work):
    require(local(work).is_dir() and local(work/MARKER).is_file() and
            read(work/MARKER, 4096) == encode(STAMP), CONFLICT)
    # After publication the workspace belongs to the user. Do not restore old
    # files, validate against initial geometry, reset progress or merge data.
    for key in [GROUP, '全矿项目/'+PIT+'/教学示例.json',
                *('实时联用/'+name+'/会话.json' for name in EXAMPLES)]:
        require(local(work/key).is_file(), '教学目录不完整，已保留进度。请先备份，或另用新目录。')
    # Some ZIP extractors drop empty folders. Recreate only the known empty
    # settings directory, after verifying the workspace marker and all entries.
    prefs = local(work/SETTINGS)
    require(not os.path.lexists(prefs) or prefs.is_dir(), CONFLICT)
    prefs.mkdir(exist_ok=True)
    environment(work)
    return work


def prepare(app, source=HERE/PIT, check=False):
    app = local(app)
    target = app/WORK
    if not check and os.path.lexists(target):
        return existing(target)
    require(not any(os.path.lexists(app/name) for name in
                    ('全矿项目', '实时联用', '工作台导出', '道路三维', '联合建模', '工作台资料',
                     '项目入口.json', '会话.json', '项目.json', '移交基线.json')), CONFLICT)
    files = seed(source)
    with TemporaryDirectory(dir=app, prefix='.dual-') as tmp:
        stage = Path(tmp)/'lesson'
        create(stage, files)
        if check:
            return None
        # Windows rename never replaces an existing file or directory. Avoid
        # replace(), including when antivirus briefly holds the new files.
        require(os.name == 'nt', '请在 Windows 上使用教学启动器。')
        for delay in (0, .04, .12, .32, .64):
            if delay:
                time.sleep(delay)
            require(not os.path.lexists(target), CONFLICT)
            try:
                local(stage).rename(local(target))
                break
            except OSError as exc:
                if getattr(exc, 'winerror', None) not in (5, 32, 33) or delay == .64:
                    raise
    return existing(target)


@contextmanager
def start_guard(app, wait=False):
    """Serialize normal launches. Diagnostic checks still report a busy starter."""
    import ctypes
    from ctypes import wintypes as win
    dll = ctypes.WinDLL('kernel32', use_last_error=True)
    mutex = dll.CreateMutexW
    mutex.argtypes = [win.LPVOID, win.BOOL, win.LPCWSTR]
    mutex.restype = win.HANDLE
    acquire = dll.WaitForSingleObject
    acquire.argtypes = [win.HANDLE, win.DWORD]
    acquire.restype = win.DWORD
    release = dll.ReleaseMutex
    release.argtypes = [win.HANDLE]
    release.restype = win.BOOL
    close = dll.CloseHandle
    close.argtypes = [win.HANDLE]
    close.restype = win.BOOL
    token = sha256(os.path.normcase(str(app.resolve())).encode('utf8')).hexdigest()
    handle = mutex(None, True, 'Local\\MiningDeskDual-'+token)
    error = ctypes.get_last_error()
    require(handle, '无法确认启动状态，请稍后再试。')
    owned = error != 183
    try:
        if not owned:
            require(wait, BUSY)
            # A crashed creator leaves only its private staging directory. The
            # normal checks below also run on WAIT_ABANDONED (0x80).
            owned = acquire(handle, 120000) in (0, 0x80)
            require(owned, BUSY)
        yield
    finally:
        if owned:
            release(handle)
        close(handle)


def check_app(app):
    manifest = json.loads(read(app/'checksums.json', 8*1024**2))
    require(manifest.get('version') == '2.9.16' and manifest.get('patch') == '2.9.16-r10',
            '请先完成工作台 2.9.16-r10 更新。')
    protected = ('sync_store.py', 'native_geometry.py', 'native_cab.py', 'view_dxf.py')
    for key in (PY, EXE, API+'/desk_api.py', API+'/project_shelf.py', API+'/project_modules.py',
                'examples/dual/terrain.py', *('skills/3dmine-control/scripts/'+x for x in protected)):
        require(sha256(read(app/key, 16*1024**2)).hexdigest() == manifest['files'].get(key),
                '程序文件与清单不一致，请先运行检查插件。')


def main():
    args = sys.argv[1:]
    require(args in ([], ['--check']), '参数无效，仅支持 --check。')
    require(os.name == 'nt' and sys.flags.isolated and sys.dont_write_bytecode and
            Path(sys.executable).absolute() == local(APP/PY) and local(APP/EXE).is_file(),
            '请使用完整 Windows 发行包内的启动双案例.cmd。')
    import ctypes
    require(ctypes.windll.kernel32.GetDriveTypeW(APP.anchor) in (2, 3, 6),
            '请先将程序完整解压到本机普通可写目录。')
    check = bool(args)
    sys.path.insert(0, str(local(APP/API)))
    with start_guard(APP, wait=not check):
        check_app(APP)
        if check or not os.path.lexists(APP/WORK):
            print('正在本机生成青峰露天矿和云岫铜矿两个虚构案例，请稍候。', flush=True)
        work = prepare(APP, check=check)
        if check:
            print('自检通过。青峰 35 个图层，云岫 3 套会话，西翼入口 V088。未启动窗口。')
            return
        env = os.environ.copy()
        env.update(environment(work))
        subprocess.Popen([str(APP/EXE), '--workspace', str(work)], cwd=APP, env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        hint = str(exc) if isinstance(exc, LessonError) else (
            '无法准备双案例。请检查发行版本、文件完整性、路径长度和目录写入权限。'
            '已存在的进度不会被覆盖。')
        print(hint, file=sys.stderr)
        sys.exit(2)
