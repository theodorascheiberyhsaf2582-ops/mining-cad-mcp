"""Use a non-interactive, never-switched Win32 desktop to isolate the simulator windows."""
import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path
import subprocess
import uuid


class Startup(ct.Structure):
    _fields_=[('cb',w.DWORD),('lpReserved',w.LPWSTR),('lpDesktop',w.LPWSTR),('lpTitle',w.LPWSTR),
              *[(name,w.DWORD) for name in ('dwX','dwY','dwXSize','dwYSize','dwXCountChars','dwYCountChars','dwFillAttribute','dwFlags')],
              ('wShowWindow',w.WORD),('cbReserved2',w.WORD),('lpReserved2',ct.c_void_p),
              ('hStdInput',w.HANDLE),('hStdOutput',w.HANDLE),('hStdError',w.HANDLE)]


class Process(ct.Structure):
    _fields_=[('hProcess',w.HANDLE),('hThread',w.HANDLE),('dwProcessId',w.DWORD),('dwThreadId',w.DWORD)]


def run_private(exe,args,cwd,timeout):
    user=ct.WinDLL('user32',use_last_error=True)
    kernel=ct.WinDLL('kernel32',use_last_error=True)
    def declare(lib,name,ret,*types):
        fn=getattr(lib,name)
        fn.argtypes,fn.restype=types,ret
        return fn
    create=declare(user,'CreateDesktopW',w.HANDLE,w.LPCWSTR,w.LPCWSTR,ct.c_void_p,w.DWORD,w.DWORD,ct.c_void_p)
    close_desktop=declare(user,'CloseDesktop',w.BOOL,w.HANDLE)
    start=declare(kernel,'CreateProcessW',w.BOOL,w.LPCWSTR,w.LPWSTR,ct.c_void_p,ct.c_void_p,w.BOOL,w.DWORD,ct.c_void_p,w.LPCWSTR,ct.POINTER(Startup),ct.POINTER(Process))
    wait=declare(kernel,'WaitForSingleObject',w.DWORD,w.HANDLE,w.DWORD)
    close=declare(kernel,'CloseHandle',w.BOOL,w.HANDLE)
    terminate=declare(kernel,'TerminateProcess',w.BOOL,w.HANDLE,w.UINT)
    get_exit=declare(kernel,'GetExitCodeProcess',w.BOOL,w.HANDLE,ct.POINTER(w.DWORD))
    desktop='VentsimBatch_'+uuid.uuid4().hex
    handle=create(desktop,None,None,0,0x000F01FF,None)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    proc=Process()
    try:
        startup=Startup()
        startup.cb=ct.sizeof(startup)
        startup.lpDesktop=desktop
        startup.dwFlags=1
        startup.wShowWindow=0
        argv=ct.create_unicode_buffer(subprocess.list2cmdline([str(exe),*args]))
        if not start(str(exe),argv,None,None,False,0,None,str(cwd),ct.byref(startup),ct.byref(proc)):
            raise ct.WinError(ct.get_last_error())
        outcome=wait(proc.hProcess,timeout*1000)
        if outcome==258:
            if not terminate(proc.hProcess,124):
                raise ct.WinError(ct.get_last_error())
            wait(proc.hProcess,5000)
            return dict(pid=proc.dwProcessId,timed_out=True,exit_code=124)
        if outcome!=0:
            raise ct.WinError(ct.get_last_error())
        code=w.DWORD()
        if not get_exit(proc.hProcess,ct.byref(code)):
            raise ct.WinError(ct.get_last_error())
        return dict(pid=proc.dwProcessId,timed_out=False,exit_code=code.value)
    finally:
        for h in (proc.hThread,proc.hProcess):
            if h:close(h)
        close_desktop(handle)
