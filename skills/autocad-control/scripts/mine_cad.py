"""Write known geometric entities only. AutoCAD 2026 opens a new ASCII DXF, never the input file."""
from __future__ import annotations
import hashlib
import math
import os
from pathlib import Path
import re
import stat
import subprocess
from tempfile import TemporaryDirectory

ENGINE="accoreconsole.exe"
PINS={ENGINE:"a2d97dbb1089917800cb8088e612e7784b26f40f527ca34c3f6cacab85b40cf0",
      "accore.dll":"54a5774a911e65239833c820b3121e48fae6f2d9b7d63887467ace012c712b7e",
      "acdb25.dll":"d8e7822ef09cf77a68f6eaf2fc85276445a9d59bb60981b450448d8a292dfd50"}
DEFAULT = Path(r"C:\Program Files\Autodesk\AutoCAD 2026")
MAX_DXF=256*1024**2
def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def _need(ok,why):
    if not ok:raise ValueError(why)

def engine():
    root=Path(os.environ.get("AUTOCAD2026_HOME","").strip() or DEFAULT)
    _need(os.name=="nt" and root.is_absolute() and len(root.drive)==2 and ".." not in root.parts,"需要本地 AutoCAD 2026。")
    import ctypes
    _need(ctypes.windll.kernel32.GetDriveTypeW(root.anchor)==3,"需要本机固定磁盘。")
    for p in (root,*root.parents):
        _need(not getattr(p.lstat(),"st_file_attributes",0)&0x400,"程序路径含重定向。")
    for name,sha in PINS.items():
        f=root/name
        info=f.lstat()
        _need(stat.S_ISREG(info.st_mode) and not getattr(info,"st_file_attributes",0)&0x400 and 0<info.st_size<256*1024**2
              and digest(f)==sha,"未找到已核对的 AutoCAD 2026 组件。")
    return root/ENGINE

def status():
    try:
        exe=engine()
        return dict(version="2026",matched=True,console=str(exe),license_checked=False)
    except (ValueError,OSError,RuntimeError):
        return dict(version="2026",matched=False,license_checked=False,
                    note="可生成 DXF。DWG 需要与实测版本相符的 AutoCAD 2026 控制台与合法授权。")

def compare(model,read):
    _need(set(model.layers)==set(read.layers),"图层集合变化。")
    group=lambda rows:sorted(rows,key=lambda s:s.layer)
    delta=0.
    for a,b in ((model.strings,read.strings),(model.meshes,read.meshes)):
        _need(len(a)==len(b),"对象数量变化。")
        for left,right in zip(group(a),group(b)):
            _need(left.layer==right.layer and len(left.vertices)==len(right.vertices),"图层或顶点数变化。")
            _need(getattr(left,'faces',None)==getattr(right,'faces',None),"网格拓扑变化。")
            for start,end in zip(left.vertices,right.vertices):
                for x,y in zip(start,end):
                    _need(math.isfinite(x) and math.isfinite(y) and abs(x-y)<=max(1e-8,8*math.ulp(x)),
                          "回读坐标超差。")
                    delta=max(delta,abs(x-y))
            _need(len(set(left.vertices))==len(set(right.vertices)),"回读时顶点合并或分离。")
    return delta

def encode(model):
    # AC1009 polyface uses signed 16-bit indices. Do not silently wrap or split meshes.
    _need(len(model.layers) and all(re.fullmatch(r"[A-Za-z0-9_$-]{1,31}",l) for l in model.layers),
          "DXF 只接受本工具生成的短 ASCII 图层名。")
    seq=[]
    def emit(*items):
        seq.extend(map(str,items))
    def vertex(p):
        _need(len(p)==3 and all(type(x) in (float,int) and math.isfinite(x) and abs(x)<=1e9 for x in p),
              "无效的矿区坐标。")
        emit(10,p[0],20,p[1],30,p[2])
    emit(0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1009",0,"ENDSEC",0,"SECTION",2,"TABLES",0,"TABLE",2,"LAYER",70,len(model.layers))
    colors=(3,4,5,1,2,6,7,30,140,93,163,202)
    for i,layer in enumerate(model.layers):
        emit(0,"LAYER",2,layer,70,0,62,colors[i%len(colors)],6,"CONTINUOUS")
    emit(0,"ENDTAB",0,"ENDSEC",0,"SECTION",2,"ENTITIES")
    for s in model.strings:
        _need(s.layer in model.layers and len(s.vertices)>0,"无图层或空折线。")
        if len(s.vertices)==1:
            emit(0,"POINT",8,s.layer);vertex(s.vertices[0])
        else:
            emit(0,"POLYLINE",8,s.layer,66,1,10,0,20,0,30,0,70,8)
            for p in s.vertices:
                emit(0,"VERTEX",8,s.layer,70,32);vertex(p)
            emit(0,"SEQEND",8,s.layer)
    for m in model.meshes:
        _need(m.layer in model.layers and 0<len(m.vertices)<=32767 and 0<len(m.faces)<=32767,
              "单组网格数量超过 R12 安全范围。")
        emit(0,"POLYLINE",8,m.layer,66,1,10,0,20,0,30,0,70,64,71,len(m.vertices),72,len(m.faces))
        for p in m.vertices:
            emit(0,"VERTEX",8,m.layer,70,192);vertex(p)
        for a,b,c in m.faces:
            _need(all(type(i)==int and 0<=i<len(m.vertices) for i in (a,b,c)),"网格索引无效。")
            emit(0,"VERTEX",8,m.layer,70,128,10,0,20,0,30,0,71,a+1,72,b+1,73,c+1,74,0)
        emit(0,"SEQEND",8,m.layer)
    emit(0,"ENDSEC",0,"EOF","")
    raw="\r\n".join(seq).encode("ascii")
    _need(len(raw)<=MAX_DXF,"DXF 超限。")
    return raw

def _run(exe,folder,drawing,command,script):
    # Constant script names/contents and an empty random working directory.
    with (folder/script).open("x",encoding="ascii") as f:f.write(command)
    proc=subprocess.run([str(exe),"/i",str(folder/drawing),"/s",str(folder/script),
                         "/isolate","MineLink2026",str(folder/"User")],
                        stdin=subprocess.DEVNULL,cwd=folder,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                        timeout=90,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    _need(proc.returncode==0,"AutoCAD 控制台未成功返回。")
    return proc.returncode

def _result(folder,name):
    p=folder/name
    st=p.lstat()
    _need(st.st_nlink==1 and stat.S_ISREG(st.st_mode) and not getattr(st,"st_file_attributes",0)&0x400
          and 0<st.st_size<=MAX_DXF,"控制台未生成可核对的图纸。")
    return p.read_bytes()

def _write(dest,raw):
    with dest.open("xb") as f:f.write(raw)
    _need(digest(dest)==hashlib.sha256(raw).hexdigest(),"写入后文件复核失败。")

def build(model,out:Path,*,dwg=False):
    import native_geometry as geo
    out=Path(out)
    raw=encode(model)
    probe=geo._parse(raw)
    check=compare(model,probe)
    out.mkdir(exist_ok=False,parents=True)
    _write(out/"mine.dxf",raw)
    pts=sum(len(s.vertices)==1 for s in model.strings)
    info=dict(status="dxf_verified",dwg_requested=dwg,dwg_verified=False,application="AutoCAD 2026",
              layers=len(model.layers),points=pts,lines=len(model.strings)-pts,
              meshes=len(model.meshes),faces=sum(len(m.faces) for m in model.meshes),
              units="m",dxf_delta_m=check,files=["mine.dxf"],
              note="模型空间绝对坐标，1 绘图单位等于 1 米。闭合折线保留重复首点。未生成图框、标注或打印布局。")
    if not dwg:return info
    stage="engine"
    try:
        exe=engine()
        with TemporaryDirectory(prefix="MineCAD26-") as tmp:
            folder=Path(tmp)
            _write(folder/"input.dxf",raw)
            stage="save"
            _run(exe,folder,"input.dxf","_.ZOOM\n_E\n_.SAVEAS\n_2018\nmodelout.dwg\n_.QUIT\n_Y\n","write.scr")
            b=_result(folder,"modelout.dwg")
            _need(b[:6]==b"AC1032","DWG 文件头不符。")
            stage="reopen"
            _run(exe,folder,"modelout.dwg","_.DXFOUT\nback.dxf\n16\n_.QUIT\n_Y\n","check.scr")
            stage="compare"
            back=_result(folder,"back.dxf")
            delta=compare(model,geo._parse(back))
            _need(_result(folder,"modelout.dwg")==b,"重开时图纸发生变化。")
            _write(out/"mine.dwg",b)
            _write(out/"reopened.dxf",back)
            info.update(status="dwg_verified",dwg_verified=True,dwg_header="AC1032",
                        dwg_roundtrip_delta_m=delta,files=["mine.dxf","mine.dwg","reopened.dxf"])
    except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired):
        if (out/"mine.dwg").exists():raise
        info.update(status="dwg_unverified",failed_stage=stage,
                    action="DXF 已保留。请检查 AutoCAD 2026 版本、授权、控制台运行权限及回导差异。未发布未核实的 DWG。")
    return info
