"""Local H Plus session discovery and launch. No shell, macros or simulated input."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time
import stat
import secrets

from report_source import _local

# Exact known H build. Never use a caller-provided executable or commands.
VERSIONS = {
    "VisualMine.exe": "a5f1999326f1eb46f2af42d4bc51c6f05a4527506e2d5f3c48adf36084d24cc2",
    "MineApi.dll": "6cedb53d7409ccb186a86383ddad8f70d82e35fa791708403da2940f4442e714",
    "MineDB.dll": "bf7e133c524d154a4e6bc0f95375fb3de57cdd57636b4567d8731ce49836f46f",
    "MineBlock.dll": "f7e2e434db6e1b6e63a514bad8a1e1618c070794a8900755a2f7f5cc714645ad",
}
DEFAULT = Path(r"D:\3DMine Plus H版免安装程序")
LIMIT = 256 * 1024 * 1024


def digest(path, maximum=LIMIT):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("需要大小合规、没有重定向的本机普通文件。")
    with path.open("rb") as fd:
        return hashlib.file_digest(fd, "sha256").hexdigest()


def location():
    base = Path(os.environ.get("THREEDMINE_HOME", "").strip() or DEFAULT)
    if (sys.platform != "win32" or not base.is_absolute() or len(base.drive) != 2 or ".." in base.parts
            or str(base).startswith(("//", "\\\\"))):
        raise ValueError("请提供本机 Windows 版程序根目录。")
    import ctypes
    if ctypes.windll.kernel32.GetDriveTypeW(base.anchor) != 3:
        raise ValueError("3DMine 应安装在本机固定磁盘。")
    return _local(base / "bin/nt_x64")


def executable():
    binary = location()
    for name, expected in VERSIONS.items():
        file = _local(binary / name)
        if digest(file) != expected:
            raise ValueError("程序版本与已验证的 H 版不一致。")
    return binary / "VisualMine.exe"


def status():
    try:
        exe = executable()
    except (OSError, ValueError, RuntimeError):
        return {"installed_match": False, "launch_available": False, "active_view_verified": False,
                "note": "未找到匹配的 H 版程序及组件。可离线生成并核对原生文件。换机时检查 THREEDMINE_HOME。"}
    return {"installed_match": True, "program": str(exe), "launch_available": True, "active_view_verified": False,
            "note": "四个 H 版文件与本机验证版本相符。尚未验证当前图面。"}


def _created(pid, exe):
    """Identify only this launch of this H binary. None means no reliable observation."""
    if sys.platform != "win32" or type(pid) is not int or not 0 < pid <= 0xffffffff:
        return None
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL("kernel32", use_last_error=True)
    times = c.POINTER(w.FILETIME)
    for name, returns, args in (
        ("OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
        ("CloseHandle", w.BOOL, [w.HANDLE]),
        ("QueryFullProcessImageNameW", w.BOOL, [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]),
        ("GetProcessTimes", w.BOOL, [w.HANDLE, times, times, times, times]),
        ("WaitForSingleObject", w.DWORD, [w.HANDLE, w.DWORD]),
    ):
        method = getattr(k, name)
        method.restype, method.argtypes = returns, args
    # Query limited information and observe the lifetime. Never read process memory.
    handle = k.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        return False if c.get_last_error() == 87 else None
    try:
        size = w.DWORD(32768)
        buf = c.create_unicode_buffer(size.value)
        if not k.QueryFullProcessImageNameW(handle, 0, buf, c.byref(size)):
            return None
        if Path(buf.value) != exe:
            return False
        fields = [w.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(handle, *(c.byref(f) for f in fields)):
            return None
        wait = k.WaitForSingleObject(handle, 0)
        if wait != 258:
            return False if wait == 0 else None
        return str(fields[0].dwHighDateTime << 32 | fields[0].dwLowDateTime)
    finally:
        k.CloseHandle(handle)


def same_process(receipt):
    """PID reuse or a different application cannot establish a live H session."""
    start = receipt.get("created_filetime")
    if not (isinstance(start, str) and start.isascii() and start.isdecimal()):
        return None
    try:
        actual = _created(receipt.get("pid"), executable())
    except (OSError, RuntimeError, ValueError):
        return None
    return None if actual is None else start == actual


def launch(path=None, expected=None):
    """Open a separately prepared copy using the app's own command line."""
    exe = executable()
    cmd = [str(exe)]
    if path is not None:
        path = _local(path)
        if (path.suffix.lower() not in (".3dm", ".3ds", ".3dp", ".blk")
                or path.stat().st_nlink != 1 or digest(path) != expected):
            raise ValueError("只允许已核对的原生件副本。")
        name = str(path)
        if len(name.encode("mbcs", "strict")) >= 248 or name.encode("mbcs", "strict").decode("mbcs") != name:
            raise ValueError("H 版路径过长或当前代码页无法表示。")
        cmd.append(name)
    child = subprocess.Popen(cmd, cwd=exe.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, shell=False)
    try:
        returncode = child.wait(0.65)
    except subprocess.TimeoutExpired:
        returncode = None
    try:
        created = _created(child.pid, exe) if returncode is None else None
    except OSError:
        created = None
    return dict(pid=child.pid, exited=returncode is not None, returncode=returncode,
                created_filetime=created or None, may_close_with_client=True,
                lifetime_note="部分 MCP 客户端断开时会同时关闭子程序。编辑前请在独立 H 版打开工作副本，另存修改。",
                app_started=True, import_verified=False, note="已请求 H 版启动。需另查主窗口及对象，不能凭进程状态认定导入成功。")


def _stamped(raw, marker, orient, bounds, *, legacy_camera=False):
    import native_cab as cab
    import native_scene
    members = cab.unpack(raw)
    anchor = None
    if not legacy_camera and bounds and cab.view_origin(bounds, bounds[0]) != cab.view_origin(bounds, bounds[1]):
        import native_geometry as geo
        items = (geo._read_meshes(members[cab.MESHES]) if cab.MESHES in members
                 else geo._read_strings(members[cab.STRINGS]))
        if not items or not items[0].vertices:
            raise ValueError("无法确定首个定位点。")
        anchor = items[0].vertices[0]
    # A v2.8 sealed project may still have a centred camera. Correct the camera
    # on the private copy only. Preserve the plan or axonometric orientation.
    if anchor is not None and orient == "default":
        for candidate in ("plan", "iso"):
            if members[cab.CONFIG] == native_scene._orient(bounds, candidate):
                orient = candidate
                break
    if orient != "default":
        if orient not in ("iso", "plan", "side", "front"):
            raise ValueError("视图参数不可用。")
        members[cab.CONFIG] = native_scene._orient(bounds, orient, anchor)
        raw = cab.pack(members)
    # Only rename cabinet directory entries, never strings inside compressed data.
    header_len = int.from_bytes(raw[36:40], "little")
    header, body = raw[:header_len], raw[header_len:]
    names, original = [], header
    for ext in ("3ds", "3dm"):
        name = "geometry." + ext
        if name in members:
            token = marker + "." + ext
            a, b = name.encode() + b"\0", token.encode() + b"\0"
            if len(a) != len(b) or header.count(a) != 1:
                raise ValueError("工程索引不符合本版结构。")
            header = header.replace(a, b)
            names.append(token)
    check = header
    for token in names:
        check = check.replace(token.encode()+b"\0", ("geometry."+token[-3:]).encode()+b"\0")
    if check != original or not names:
        raise ValueError("运行副本内容不完整。")
    return header+body, names


def _save(path, obj):
    import json
    with path.open("x", encoding="utf8") as fp:
        json.dump(obj, fp, ensure_ascii=False, allow_nan=False, indent=2)
        fp.write("\n")


def open_copy(source, sha, root, result, scene, *, direction="default", bounds=None):
    """Launch verified private copies. Never pass a path supplied by an MCP caller."""
    from native_geometry import _bytes
    source, root = _local(source), _local(root)
    raw = _bytes(source, LIMIT)
    if hashlib.sha256(raw).hexdigest() != sha or source.suffix.lower() not in (".blk",".3dp"):
        raise ValueError("原生件与清单不符，不能打开。")
    return work_copy(raw, root, result, scene, direction=direction, bounds=bounds, open_in_3dmine=True)


def work_copy(raw, root, result, scene, *, direction="default", bounds=None, selection=None,
              details=None, open_in_3dmine=False, reopened_from=None):
    """Materialize a verified render in a new directory, then optionally launch that copy."""
    from native_geometry import _plain
    from h_receipt import ExtractWatch
    from project_inputs import SEALS
    root = _local(root)
    if not 0 < len(raw) <= LIMIT or any(os.path.lexists(root / x) for x in SEALS):
        raise ValueError("工作副本大小超限或输出位置与已有工程冲突。")
    sha = hashlib.sha256(raw).hexdigest()
    ext = ".blk" if scene == "model" else ".3dp"
    run = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(6)
    marker = "m" + run[-7:]
    batch = _local(root / run)
    names = []
    if ext == ".3dp":
        raw, names = _stamped(raw, marker, direction, bounds)
    tmp_name = marker + ext
    snapshot = hashlib.sha256(raw).hexdigest()
    batch.mkdir(parents=True, exist_ok=False)
    _plain(batch, directory=True)
    path = batch / tmp_name
    with path.open("xb") as f:
        f.write(raw)
    if digest(path) != snapshot:
        raise ValueError("运行副本写入后复核失败。")
    req = dict(schema="mine3d-launch/1", project=result["project"], baseline_sha256=result["baseline_sha256"],
               native_sha256=result["native_sha256"], scene=scene, direction=direction, run_id=run, member_names=names,
               source_sha256=sha, copy_file=tmp_name, copy_sha256=snapshot, selection=selection or {},
               open_requested=open_in_3dmine, camera_rule="first_vertex")
    if reopened_from is not None:
        req["reopened_from"] = reopened_from
    _save(batch / "请求.json", req)
    info = dict(run_id=run, project=result["project"], scene=scene, direction=direction, folder=str(batch),
                copy=tmp_name, copy_path=str(path), copy_sha256=snapshot, open_requested=open_in_3dmine,
                native_sha256=result["native_sha256"], baseline_sha256=result["baseline_sha256"],
                teaching=result.get("teaching", False), details=details or {})
    if reopened_from is not None:
        info["reopened_from"] = reopened_from
    if not open_in_3dmine:
        state = dict(**info, ok=True, app_started=False, import_verified=False, extraction_observed=False,
                     note="独立工作副本已生成并核对，未启动 H 版。复查另存成果时带上 run_id。")
        _save(batch / "回执.json", state)
        return state
    watcher = None
    try:
        exe = executable()
        watcher = ExtractWatch(exe.parents[2], names)
        state = launch(path, snapshot)
    except (OSError,ValueError,RuntimeError):
        if watcher:
            watcher.close()
        state = dict(**info, ok=False, app_started=False, import_verified=False, extraction_observed=False,
                     launch_failed=True, note="副本已保存。未能启动已核实的 H 版，请核对本机版本、路径长度和当前代码页。")
        _save(batch / "回执.json",state)
        return state
    try:
        proof = watcher.collect(0 if state["exited"] else 16)
    except (OSError,ValueError,RuntimeError):
        proof = dict(complete=False,observed=[])
    finally:
        watcher.close()
    state.update(**info, extraction_observed=proof["complete"], extracted_members=proof["observed"],
                 ok=not state["exited"])
    if proof["complete"]:
        state["note"] = "H 版已解包本次唯一标记的原生文件。请用图面或另存复核确认模型，解包本身不证明图元正确。"
    elif state["exited"]:
        state["note"] = "启动进程提前返回，无法核实接收情况。请先检查正在运行的 H 版。"
    _save(batch / "回执.json", state)
    return state
