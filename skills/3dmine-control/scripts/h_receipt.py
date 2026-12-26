"""Correlate one H launch with extraction of the named 3DP members.

Only the application's own project scratch directory is watched. No file data
or unrelated names are returned. A matching notification proves extraction,
not that H accepted the geometry. No background watcher survives the call.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
import re
from struct import unpack_from
import time

from report_source import _local


def matched(buffer, allowed):
    i, result = 0, set()
    while i + 12 <= len(buffer):
        nxt, action, n = unpack_from("<III", buffer, i)
        if n % 2 or i + 12 + n > len(buffer):
            return set()
        if action in (1, 5):
            name = buffer[i+12:i+12+n].decode("utf-16-le", "replace").lower()
            folder, _, filename = name.rpartition("\\")
            if re.fullmatch(r"project(?:_\d+)?", folder) and filename in allowed:
                result.add(filename)
        if not nxt:
            return result
        if nxt < n + 12 or i + nxt > len(buffer):
            return set()
        i += nxt
    return set()


class Overlapped(C.Structure):
    _fields_ = [("internal", C.c_size_t), ("high", C.c_size_t),
                ("off", W.DWORD), ("off2", W.DWORD), ("event", W.HANDLE)]


class ExtractWatch:
    def __init__(self, home: Path, members):
        self.want, self.got = set(members), set()
        self.armed = False
        self.handle = self.event = None
        if os.name != "nt" or not self.want:
            return
        try:
            where = _local(home / "common" / "temp")
            if not where.is_dir():
                return
            k = C.WinDLL("kernel32", use_last_error=True)
            self.k = k
            ole = C.POINTER(Overlapped)
            p32 = C.POINTER(W.DWORD)
            for fn, restype, argtypes in (
                ("CreateFileW", W.HANDLE, [W.LPCWSTR,W.DWORD,W.DWORD,W.LPVOID,W.DWORD,W.DWORD,W.HANDLE]),
                ("CreateEventW", W.HANDLE, [W.LPVOID,W.BOOL,W.BOOL,W.LPCWSTR]),
                ("ReadDirectoryChangesW", W.BOOL, [W.HANDLE,W.LPVOID,W.DWORD,W.BOOL,W.DWORD,p32,ole,W.LPVOID]),
                ("GetOverlappedResult", W.BOOL,[W.HANDLE,ole,p32,W.BOOL]),
                ("WaitForSingleObject", W.DWORD,[W.HANDLE,W.DWORD]), ("CancelIoEx",W.BOOL,[W.HANDLE,ole]),
                ("ResetEvent",W.BOOL,[W.HANDLE]), ("CloseHandle",W.BOOL,[W.HANDLE])):
                meth = getattr(k,fn)
                meth.argtypes, meth.restype = argtypes, restype
            self.buf = C.create_string_buffer(32768)
            # FILE_LIST_DIRECTORY, shared read/write/delete, overlapped directory handle.
            fd = k.CreateFileW(str(where),1,7,None,3,0x42000000,None)
            if fd in (None, C.c_void_p(-1).value):
                return
            self.handle = fd
            self.event = k.CreateEventW(None,True,False,None)
            if self.event:
                self._start()
        except (OSError, ValueError, RuntimeError):
            self.close()

    def _start(self):
        self.k.ResetEvent(self.event)
        self.ov = Overlapped(event=self.event)
        self.armed = bool(self.k.ReadDirectoryChangesW(self.handle, self.buf, len(self.buf), True, 1,
                                                       None, C.byref(self.ov), None))

    def collect(self, timeout):
        end = time.monotonic() + timeout
        while self.armed and self.got != self.want:
            ms = max(0, min(30000, int((end - time.monotonic()) * 1000)))
            if not ms or self.k.WaitForSingleObject(self.event, ms) != 0:
                break
            n = W.DWORD()
            ok = self.k.GetOverlappedResult(self.handle, C.byref(self.ov), C.byref(n), False)
            self.armed = False
            if not ok or not n.value:
                break
            self.got.update(matched(self.buf.raw[:n.value], self.want))
            if self.got != self.want:
                self._start()
        return dict(observed=sorted(self.got), complete=bool(self.want and self.got == self.want))

    def close(self):
        if self.armed:
            self.k.CancelIoEx(self.handle, C.byref(self.ov))
            self.k.GetOverlappedResult(self.handle, C.byref(self.ov), C.byref(W.DWORD()), True)
            self.armed = False
        for f in (self.event, self.handle):
            if f:
                self.k.CloseHandle(f)
        self.event = self.handle = None
