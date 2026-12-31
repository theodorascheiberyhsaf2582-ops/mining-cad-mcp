"""Build/check the Windows r2 -> r3 patch offline. Never scan a workspace for payloads.

Input: a complete r2 checksums.json (or its official directory/ZIP), and a
staged Win64 tree whose checksums.json already includes the reviewed changes.
Outputs go into a new directory. Without --output, compare against the checkout.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = '2.9.16-r3'
KIT = 'mining-cad-mcp-2.9.16-Win64'
FILE = 'updates/mining-cad-mcp-' + VERSION + '-Win64-Update.zip'
FOLDER = 'ModuleUpdate-' + VERSION
EXE = '矿山模型工作台.exe'
MANIFEST = 'checksums.json'
UI = 'skills/mining-cad/scripts/'
R2 = {'Complete': '7ccc939c221f57eff1ef58f5a49af3b5a553ef05012938c888eda558152a6819',
      'Portable': '5af9399358f7a51561625538a90728230dfe3b79550080ec580d6706ab264adc'}
# Pin the r2 transaction engine before specializing the release and handling new directories.
ENGINE = '9e00ecf574d6e06ffc5f98bf1f2c276b8db087737b502b3c74aa24242d174c43'
TEMPLATE = '697a2d3e67589979e17479efb4d6403569eba7d6c30d0a36d4f6902aa8a31b49'
NEW = {UI+n for n in ('cad_plot.py', 'cad_sheet.py', 'cad_report.py', 'cad_pit.py',
                       'cad_template.dxf', 'cad_sheet.js')}
EDIT = {UI+n for n in ('desk.js','desk.css','desk.html','desk_view.js','desk_api.py',
                        'desk_navigation.py','desk_studies.js','project_cover.js','project_landing.js',
                        'project_shelf.css','project_shelf.js','project_shelf.py','desk_realtime.js',
                        'yunxiu/viewer.js','cad_tools.js','cad_ui.css','cad_skin.css')}
EDIT.update((EXE,'skills/mining-cad/references/workbench.md','skills/mining-cad/SKILL.md',
             '工作台快速入门.txt','工作台使用说明.html'))
MUST = NEW | {EXE, UI+'desk_api.py'}
PIT='examples/dual/青峰露天矿/'
TERRAIN='examples/dual/terrain.py'
DUAL={'启动双案例.cmd','examples/dual/start.py',TERRAIN,'examples/dual/README.md',
      PIT+'教学示例.json',PIT+'项目入口.json',PIT+'读图练习.txt',
      *(PIT+m+'/模块.json' for m in ('地质','采场','道路','工业场地'))}
NEW.update(DUAL)
MUST.update(DUAL)
CMD = r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if "%~1"=="" goto missing
set "P=%~f1\skills\3dmine-control\runtime\python.exe"
if not exist "%P%" goto missing
if not exist "%~f1\manage.py" goto missing
if not exist "%~f1\矿山模型工作台.exe" goto missing
"%P%" -I -B -X utf8 "%~dp0apply_r3_update.py" "%~f1\." ACTION
set "status=%errorlevel%"
if /i not "%~2"=="--quiet" pause
exit /b %status%
:missing
echo 请把包含矿山模型工作台 EXE 的 2.9.16-r2 发行文件夹拖到这个 CMD 文件上。
if /i not "%~2"=="--quiet" pause
exit /b 2
"""
INFO = """矿山模型工作台 2.9.16-r3 离线更新

仅适用于已更新到 2.9.16-r2 的 Windows 64 位便携版和一体包。此前版本请先安装 r2 累积更新。
包含新版程序、空白 A3 图纸模板、双案例生成器和青峰教学说明。青峰教学模型首次启动双案例时由本机计算生成。更新工具不会复制或修改现有工作区、个人偏好和 Python 运行库。

1. 保存工作并完全退出工作台。请将更新 ZIP 解压到发行目录以外的新文件夹。
2. 将含矿山模型工作台.exe 和 manage.py 的发行文件夹拖到 Check.cmd，先核对版本。
3. 将同一发行文件夹拖到 Update.cmd。成功后可运行原目录中的「检查插件.cmd」。
4. 保留 module-backup-2.9.16-r3 和 module-state-2.9.16-r3.json。核对还原条件可用 Check-Restore.cmd，恢复至 r2 可用 Restore.cmd。
5. 异常中断时，可再次执行 Update.cmd 或 Restore.cmd。如有本地文件冲突，请保留备份和改动，先核对文件来源。

升级后如需教学示例，可双击「启动双案例.cmd」。独立安装的 Codex 技能需要另行更新。还原程序不会还原工程数据或撤销已导出的图纸。
"""


def require(condition, why):
    if not condition:
        raise ValueError(str(why))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1)+'\n').encode('utf8')


def unique(pairs):
    answer = dict(pairs)
    require(len(answer) == len(pairs), '清单含重复字段')
    return answer


def local(path):
    for p in (*reversed(path.absolute().parents), path.absolute()):
        require(p.name != '..',p)
        if os.path.lexists(p):
            info=p.lstat()
            require(not stat.S_ISLNK(info.st_mode) and
                    not getattr(info,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,p)
    return path


def read(path):
    local(path)
    s=path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and 0 < s.st_size <= 16*1024**2, path)
    return path.read_bytes()


def bases(baseline):
    local(baseline)
    if baseline.is_dir():
        raw=read(baseline/MANIFEST)
    elif baseline.suffix.lower()=='.zip':
        with zipfile.ZipFile(baseline) as z:
            choices=[info for info in z.infolist() if info.filename in (MANIFEST,KIT+'/'+MANIFEST)]
            require(len(choices)==1 and choices[0].file_size<=16*1024**2,'请指定 r2 一体包清单')
            raw=z.read(choices[0])
    else:
        raw=read(baseline)
    require(digest(raw)==R2['Complete'],'仅接受未改动的 r2 一体包校验清单')
    complete=json.loads(raw)
    portable=dict(complete,files={k:v for k,v in complete['files'].items()
                                 if not k.startswith('教程/') and k!='打开教程.html'})
    require(digest(encode(portable))==R2['Portable'],'无法重建 r2 便携版清单')
    return {'Complete':complete,'Portable':portable}


def difference(originals, staged):
    # Validate the entire submitted inventory before using a single filename.
    kind='Complete' if '打开教程.html' in staged['files'] else 'Portable'
    old=originals[kind]['files']
    new=staged['files']
    require(staged['id']=='3dmine-control' and staged['version']=='2.9.16' and
            staged.get('patch')==VERSION and set(staged)==set(originals[kind]),'目标版本错误')
    require(isinstance(new,dict) and set(old)<=set(new),'目标清单删除了原版文件')
    added=set(new)-set(old)
    changed={k for k in old if old[k]!=new[k]}
    require(added<=NEW and changed<=EDIT,'未授权的文件差异 '+str(sorted((added-NEW)|(changed-EDIT))))
    require(MUST<=added|changed,'缺少必要的桌面程序、CAD 或双案例文件 '+str(sorted(MUST-(added|changed))))
    require(new[UI+'cad_template.dxf']==TEMPLATE,'A3 空白模板需要重新审查')
    return {name:new[name] for name in sorted(added|changed)}


def check_dual(root):
    """Check only the curated example tree. Never collect files from a workspace."""
    folder=local(root/'examples/dual')
    require(folder.is_dir(),'缺少双案例源码目录')
    found=set()
    def failed(exc):
        raise exc
    for current,dirs,names in os.walk(folder,onerror=failed):
        for child in dirs:
            local(Path(current)/child)
        for child in names:
            path=local(Path(current)/child)
            key=path.relative_to(root).as_posix()
            if path.parent.name=='__pycache__' and path.suffix=='.pyc':
                continue
            require(key in DUAL,'双案例目录有未登记文件，禁止发布。'+key)
            found.add(key)
    require(found==DUAL-{'启动双案例.cmd'},'双案例源码清单不完整')


def scan(name,data):
    if name==EXE:
        offset=struct.unpack_from('<I',data,60)[0]
        require(data[:2]==b'MZ' and data[offset:offset+6]==b'PE\0\0d\x86','需要 Win64 桌面程序')
    else:
        data.decode('utf8')
    if name in DUAL:
        require(b'\0' not in data and not data.startswith((b'MSCF',b'glTF',b'ISO-10303-21')),
                '双案例只允许教学文本与源码。'+name)
        if name.endswith('.py'):
            compile(data,name,'exec')
        elif name.endswith('.json'):
            json.loads(data,object_pairs_hook=unique)
        require(not re.search(rb'[A-Za-z0-9+/]{1024,}',data),
                '教学文件包含长编码数据，请改用可读公式。'+name)
    for b in (data, data.replace(b'\x00',b'')):
        require(not re.search(rb'(?i)(?:[a-z]:[\\/]+users[\\/]|github_pat_[a-z0-9_]{20,}|'
                              rb'gh[pousr]_[a-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',b),
                '可疑本机路径或密钥，已拒绝打包 '+name)


def engine(root,spec,config):
    template=read(root/'tools/apply_module_patch.py')
    require(digest(template)==ENGINE,'请使用未修改的 r2 离线更新工具')
    text=template.decode('utf8')
    start=text.index("VERSION = '2.9.16-r2'")
    end=text.index('ESSENTIALS = ',start)
    cfg=("VERSION = "+repr(VERSION)+"\nMANIFEST = 'checksums.json'\n"
         "BACKUP = 'module-backup-' + VERSION\nJOURNAL = 'module-state-' + VERSION + '.json'\n"
         "PATCH_SHA256 = "+repr(digest(config))+"\nBASES = "+repr({v:k for k,v in R2.items()})+
         "\nPATHS = "+repr(tuple(spec['files']))+"\n")
    text=text[:start]+cfg+text[end:]
    text=text.replace('The patch is cumulative.', 'Requires the exact r2 release.')
    text=text.replace('require(path.is_file() and path.stat().st_size <=',
                      'require(path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size <=')
    anchor='    temp = staging_file(path)'
    require(text.count(anchor)==1,'无法确认新目录处理位置')
    text=text.replace(anchor,'''    # A new dual example may need parents that did not exist in r2.
    # Never remove those directories on rollback: they may contain user files.
    if expected is None:
        base = staging_file(path).parent
        for folder in reversed(path.parents):
            if folder != base and folder.is_relative_to(base):
                local(folder).mkdir(exist_ok=True)
                require(local(folder).is_dir(), '无法创建教学目录。'+str(folder))
    temp = staging_file(path)''')
    compile(text,'apply_r3_update.py','exec')
    return text.encode('utf8')


def package(root,baseline,target):
    originals=bases(baseline)
    original_bytes=read(target/MANIFEST)
    staged=json.loads(original_bytes,object_pairs_hook=unique)
    hashes=difference(originals,staged)
    check_dual(root)
    check_dual(target)
    payload={}
    for name,want in hashes.items():
        data=read(target/name)
        require(digest(data)==want,'目标文件摘要不符 '+name)
        if name!=EXE:
            require(read(root/name)==data,'源码与暂存目录不一致 '+name)
        scan(name,data)
        payload[name]=data
    outputs={edition:encode(dict(doc,patch=VERSION,files=doc['files']|hashes))
             for edition,doc in originals.items()}
    require(original_bytes in outputs.values(),'目标清单序列化与发行格式不同，请使用 UTF-8、排序、缩进 1、LF 及末尾换行')
    # Do not silently release stale reviewed sources if the staging step missed a change.
    files=json.loads(outputs['Portable'])['files']
    for name in sorted((EDIT|NEW)-{EXE}):
        path=root/name
        if name in files or os.path.lexists(path):
            require(name in files and digest(read(path))==files[name],'源码未同步到目标清单 '+name)
    spec=dict(version=VERSION,files=hashes,targets={k:digest(v) for k,v in outputs.items()})
    config=encode(spec)
    members={'patch.json':config,'apply_r3_update.py':engine(root,spec,config),
             '使用说明.txt':INFO.replace('\n','\r\n').encode('utf-8-sig')}
    for key,mode in [('Check','check'),('Check-Restore','check-restore'),
                     ('Update','apply'),('Restore','restore')]:
        members[key+'.cmd']=CMD.replace('ACTION',mode).replace('\n','\r\n').encode('utf8')
    members.update({'payload/'+k:v for k,v in payload.items()})
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        for name,data in sorted(members.items()):
            info=zipfile.ZipInfo(FOLDER+'/'+name,(2026,12,31,0,0,0))
            info.create_system=0
            info.external_attr=0x20
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    content=buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        require(len(z.infolist())==len(members) and
                all(z.read(FOLDER+'/'+k)==v for k,v in members.items()),'更新包复核失败')
    rows=read(root/'SHA256SUMS.txt').decode('ascii').splitlines()
    sums=[line for line in rows if line.strip() and line.split()[-1]!=FILE]
    sums.append(digest(content)+'  '+FILE)
    return {FILE:content,MANIFEST:outputs['Portable'],
            'SHA256SUMS.txt':('\n'.join(sums)+'\n').encode('ascii')},outputs


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=ROOT,help='源码根目录')
    ap.add_argument('--baseline',type=Path,required=True,help='r2 一体包目录、清单或含清单的 ZIP')
    ap.add_argument('--target',type=Path,required=True,help='含新版程序及校验清单的暂存目录')
    ap.add_argument('--output',type=Path,help='仅写入新目录，缺省只核对仓库')
    ap.add_argument('--complete-manifest',type=Path,help='额外将 r3 一体包清单另存为新文件')
    args=ap.parse_args()
    artifacts,outputs=package(args.root,args.baseline,args.target)
    if args.output:
        local(args.output).mkdir(exist_ok=False)
    for name,data in artifacts.items():
        if args.output:
            dst=args.output/name
            dst.parent.mkdir(parents=True,exist_ok=True)
            with dst.open('xb') as stream:stream.write(data)
        else:
            existing=read(args.root/name)
            if name==MANIFEST and digest(existing)==R2['Portable']:
                # A checkout retains the signed-off r2 baseline. Verify its r3 projection locally.
                with zipfile.ZipFile(io.BytesIO(artifacts[FILE])) as archive:
                    patch=json.loads(archive.read(FOLDER+'/patch.json'),object_pairs_hook=unique)
                base=json.loads(existing,object_pairs_hook=unique)
                projection=encode(dict(base,patch=VERSION,files=base['files']|patch['files']))
                require(data==projection and digest(data)==patch['targets']['Portable'],
                        '发行基线、补丁与目标不匹配')
            else:
                require(existing==data,'请重新生成 '+name)
        print(digest(data),name)
    if args.complete_manifest:
        with local(args.complete_manifest).open('xb') as stream:stream.write(outputs['Complete'])
    print(digest(outputs['Complete']),'Complete/'+MANIFEST)


if __name__=='__main__':
    main()
