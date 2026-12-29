"""Publish verified report outputs without rebuilding on a brief Windows lock."""
import os
from pathlib import Path
import stat
import time
from typing import Callable


def _identity(folder: Path):
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise NotADirectoryError("发布路径不是原本的普通目录。")
    return info.st_dev, info.st_ino


def publish_folder(stage: Path, dest: Path, recheck: Callable[[], None]) -> None:
    """Move a checked tree out of a temporary sibling. Never retry validation."""
    if stage.parent.parent != dest.parent or stage.parent == dest:
        raise ValueError("暂存目录应位于目标目录的同层临时目录中。")
    pinned = [(p, _identity(p)) for p in (dest.parent, stage.parent, stage)]

    def guard():
        if os.path.lexists(dest):
            raise FileExistsError("同名目录已经存在，已保留原件。")
        if any(_identity(p) != key for p, key in pinned):
            raise OSError("发布前目录发生变化，已停止。")

    # Re-use the exact staged bytes. In particular never repeat a CAD export,
    # session creation or simulation when a scanner holds a directory handle.
    delays = (0, .016, .032, .064, .128, .256)
    for attempt, delay in enumerate(delays):
        if delay:
            time.sleep(delay)
            guard()
            recheck()
        guard()
        try:
            stage.rename(dest)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == len(delays)-1:
                raise
