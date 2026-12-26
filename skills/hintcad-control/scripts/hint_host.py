"""Read installation evidence for HintCAD 8 with its own AutoCAD 2014 host."""
import hashlib
import os
from pathlib import Path
import re
import stat
import hint_road

PINS={"cad2014":"7f4729b3fa7d0d10a56b4ca9922fdd8ee06eb48243ea272ffd570c45fd796d2b",
      "hint80":"513a5bb9a82a8bed35a5abb297a69fd7ebbfca9c91e8cd82cca146f8aa21907f"}
BASE=Path(r"C:\Hint80")
HOST=Path(r"C:\Program Files\Autodesk\AutoCAD 2014")
EXAMPLES={"1":"示例/示例1/test","2":"示例/示例2/test-dl","15t":"示例/数模/15t/15t"}
def root(kind):
    return Path((os.environ.get("HINTCAD_HOME","").strip() or BASE) if kind=="hint80" else
                (os.environ.get("AUTOCAD2014_HOME","").strip() or HOST))

def _local(path):
    if os.name!="nt" or len(path.drive)!=2 or not path.is_absolute() or ".." in path.parts:return False
    import ctypes
    if ctypes.windll.kernel32.GetDriveTypeW(path.anchor)!=3:return False
    if any(getattr(p.lstat(),"st_file_attributes",0)&0x400 for p in (path,*path.parents)):return False
    info=path.lstat()
    return stat.S_ISREG(info.st_mode) and 0<info.st_size<128*1024**2 and info.st_nlink==1
def matched(kind):
    file=root(kind)/("R2013/Hint80.arx" if kind=="hint80" else "acad.exe")
    try:
        if not _local(file):return False
        with file.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()==PINS[kind]
    except (OSError,ValueError,RuntimeError):return False

def status():
    cad,h=matched("cad2014"),matched("hint80")
    return dict(hint_root=str(root("hint80")) if h else None,adapter="HintCAD 8",
                component_version="8.0.8.2" if h else None,host="AutoCAD 2014",
                host_match=cad,component_match=h,formats=sorted(hint_road.EXTENSIONS),
                native_loaded_verified=False,license_checked=False,can_exchange=True,can_import=None,
                shortcut="纬地三维道路CAD系统(R2014)",command="JDZB_IN",
                menu=["数据","交点坐标导入/导出"], blocked_if=["未检测到软件锁","不能正常启动纬地软件"],
                note="组件指纹与菜单不能证明授权。先用 hint_native_prepare 准备副本，再由纬地 2014 导入。"
                     "遇到软件锁或加载警告请停止并记录。独立 DWG 出图另用 2026。")
def example(sample,format):
    if sample not in EXAMPLES or format not in hint_road.EXTENSIONS or not re.fullmatch("[a-z0-9]+",format):
        raise ValueError("不支持此示例或文件类型。")
    file=(root("hint80")/EXAMPLES[sample]).with_suffix("."+format)
    if not matched("hint80") or not _local(file):raise ValueError("此安装中找不到指定示例。")
    return file
