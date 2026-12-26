"""Offline Windows x64 build. Inputs: official Microsoft.Web.WebView2 1.0.3537.50 NuGet package and a local stage."""
from pathlib import Path
import argparse, hashlib, math, os, struct, subprocess, tempfile, zipfile, zlib
root=Path(__file__).resolve().parents[1]
PIN="5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa"
CORE="Microsoft.Web.WebView2.Core.dll"
FORMS="Microsoft.Web.WebView2.WinForms.dll"
SDK_FILES={
    CORE:"e6c517412c245c0f0d65fc494d4f7bf883eba3cfd7023c3f66cc1fe774ec0a22",
    FORMS:"362ede7adc427ff631cd313418d6d331c01eb1f7874a5ca54911130739792145",
    "WebView2Loader.dll":"2f965e10aed3b356a408978a0e6d74eb86e3e722dd008fa9ad39f68884479e85",
    "WebView2-LICENSE.txt":"0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55",
}


def webview_files(package):
    """Accept the pinned NuGet archive or the four exact files shipped in the portable kit."""
    if package.is_dir():
        data={k:(package/k).read_bytes() for k in SDK_FILES}
    else:
        raw=package.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError("WebView2 SDK hash mismatch")
        import io
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            data={k:z.read(v) for k,v in {CORE:'lib/net462/'+CORE,FORMS:'lib/net462/'+FORMS,
                  'WebView2Loader.dll':'runtimes/win-x64/native/WebView2Loader.dll',
                  'WebView2-LICENSE.txt':'LICENSE.txt'}.items()}
    if {k:hashlib.sha256(v).hexdigest() for k,v in data.items()}!=SDK_FILES:
        raise ValueError("WebView2 SDK file hash mismatch")
    return data

def icon(size):
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    def stroke(x,y,a,b,c,d,w):
        u,v=c-a,d-b
        s=max(0,min(1,((x-a)*u+(y-b)*v)/(u*u+v*v)))
        return (x-(a+s*u))**2+(y-(b+s*v))**2<w*w
    edges=[(5,20,13,9),(13,9,20,19),(20,19,24,13),(24,13,31,23),(31,23,7,23)]
    def pixel(x,y):
        if (max(0,abs(x-18)-8)**2+max(0,abs(y-18)-8)**2)>100:return (0,0,0,0)
        if (x-24)**2+(y-8)**2<4 or (abs(y-27)<.8 and 9<x<28) or (abs(y-30)<.8 and 13<x<24):
            return (174,229,157,255)
        if any(stroke(x,y,*e,1.15) for e in edges):return (240,247,238,255)
        return (21,79,78,255)
    raster=bytearray()
    for j in range(size):
        raster.append(0)
        for i in range(size):
            sample=(pixel((i+dx)*36/size,(j+dy)*36/size) for dx in (.25,.75) for dy in (.25,.75))
            raster.extend(sum(c)//4 for c in zip(*sample))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack(">IIBBBBB",size,size,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(raster),9))+chunk(b'IEND',b'')

def build(package,dest):
    data=webview_files(package)
    if dest.is_symlink() or dest.is_junction():raise ValueError("Use an ordinary staging folder")
    dest.mkdir(parents=True,exist_ok=True)
    for name,content in data.items():
        f=dest/name
        if f.is_symlink() or f.is_junction():raise ValueError("Unexpected link in output")
        if not f.exists() or f.read_bytes()!=content:f.write_bytes(content)
    if (dest/'矿山模型工作台.exe').is_symlink():raise ValueError("Unexpected link in output")
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    with tempfile.TemporaryDirectory() as scratch:
        sizes=(16,24,32,48,64,128)
        ico=Path(scratch)/'desk.ico'
        images=b''
        header=struct.pack('<HHH',0,1,len(sizes))
        for n in sizes:
            img=icon(n)
            header+=struct.pack('<BBBBHHII',n,n,0,0,1,32,len(img),6+len(sizes)*16+len(images))
            images+=img
        ico.write_bytes(header+images)
        subprocess.run([str(compiler),'/nologo','/platform:x64','/target:winexe','/optimize+','/codepage:65001',
            '/win32icon:'+str(ico),'/win32manifest:'+str(root/'desktop/MiningDesk.manifest'),
            '/reference:'+str(dest/CORE),'/reference:'+str(dest/FORMS),'/out:'+str(dest/'矿山模型工作台.exe'),
            str(root/'desktop/MiningDesk.cs')],check=True,cwd=root)
    print("Windows x64:",dest/'矿山模型工作台.exe')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('sdk',type=Path,help='Microsoft.Web.WebView2 1.0.3537.50 的 nupkg 或含对应四份文件的便携包目录')
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    build(args.sdk.resolve(),args.output.absolute())
