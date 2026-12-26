"""Portable 3dmine-control. Run from a complete, extracted directory."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
import hashlib, importlib.util, json, os, platform, shutil, sys, subprocess, tempfile, uuid

ROOT=Path(__file__).resolve().parent
ID='3dmine-control'
SRC=ROOT/'skills'/ID
RELEASE='2.4.0'
def demand(flag,text):
    if not flag:raise ValueError(text)
def link(p):
    return p.is_symlink() or getattr(p,'is_junction',lambda:False)()
def local(p):
    p=Path(p).expanduser()
    demand(p.is_absolute() and not str(p).startswith(('\\\\','//')) and '..' not in p.parts,'请使用本机绝对路径。')
    for q in (p,*p.parents):
        demand(not link(q),'路径包含目录联接或符号链接，已停止。'+str(q))
    return p
def digest(f):
    with f.open('rb') as fh:return hashlib.file_digest(fh,'sha256').hexdigest()
def inventory(base):
    local(base);demand(base.is_dir(),'找不到文件夹 '+str(base))
    result={}
    for top,dirs,files in os.walk(base,onerror=lambda x:(_ for _ in ()).throw(x),followlinks=False):
        for name in dirs+files:
            p=Path(top)/name
            demand(not link(p),'文件夹中有链接，不能整体替换。'+str(p))
        for name in files:
            p=Path(top)/name
            demand(p.is_file(),'无法校验 '+str(p))
            result[p.relative_to(base).as_posix()]=digest(p)
    return result
def verify():
    demand(Path(sys.executable).resolve().parent==SRC/'runtime' and sys.version_info[:3]==(3,14,10) and sys.flags.isolated,'请双击包内 CMD 入口，使用随附的 Python。')
    local(ROOT)
    manifest=local(ROOT/'checksums.json')
    data=json.loads(manifest.read_text(encoding='utf-8'))
    demand(data['id']==ID and data['version']==RELEASE,'清单与程序版本不一致。')
    needed=data['files']
    prefix='skills/'+ID+'/'
    skill={k[len(prefix):]:v for k,v in needed.items() if k.startswith(prefix)}
    required={'SKILL.md','scripts/practice.py','runtime/python.exe','runtime/pythonw.exe','runtime/python314.dll','runtime/python314._pth','runtime/python314.zip','runtime/DLLs/_tkinter.pyd','runtime/fonts/MinePracticeSC-Regular.ttf'}
    required.update('scripts/'+name+'.py' for name in ('project_ui','project_inputs','project_workbench',
        'project_summary','project_check','from_report','practice_ui','practice_extra','mine_mcp','mcp_setup'))
    demand(required<=set(skill) and {'manage.py','start.pyw','我的地质报告.cmd','打开练习.cmd','检查MCP.cmd',
           '连接Codex-MCP.cmd','安装到Codex.cmd','.codex-plugin/plugin.json'}<=set(needed),'技能或运行库清单不完整。')
    for key,h in needed.items():
        demand(not Path(key).is_absolute() and '..' not in Path(key).parts and ':' not in key,'无效的清单路径。')
        if key.startswith(prefix):continue
        f=local(ROOT/key)
        demand(f.is_relative_to(ROOT) and f.is_file(),'插件文件缺失 '+key)
        demand(digest(f)==h,'文件内容变化 '+key+'，请重新解压到新目录。')
    got=inventory(SRC)
    for name,h in skill.items():demand(got.get(name)==h,'文件内容变化或缺失 '+name+'，请重新解压到新的文件夹。')
    extra=set(got)-set(skill)
    demand(all('/__pycache__/' in n and n.endswith('.pyc') for n in extra),'插件目录混入额外文件，请在新的文件夹解压。')
    name=json.loads((ROOT/'.codex-plugin/plugin.json').read_text(encoding='utf8'))
    demand(name['name']==ID and name['version']==RELEASE and name['skills']=='./skills/','插件描述与内容不一致。')
    return skill
def locations():
    home=local(Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex'))
    demand(home.parent!=home,'CODEX_HOME 不可直接指向磁盘根目录。')
    dest=local(home/'skills'/ID)
    archives=local(home/'backups'/ID)
    for folder in [dest,archives]:
        demand(not ROOT.is_relative_to(folder) and not folder.is_relative_to(ROOT),'请把安装包先解压到 Codex 目录以外。')
    return home,dest,archives
def same(payload,files):
    return all(files.get(k)==v for k,v in payload.items()) and all(k in payload or '/__pycache__/' in k and k.endswith('.pyc') for k in files)
def confirmed(text):
    return input(text+'\n输入 YES 并回车继续，其他输入取消。 ').strip()=='YES'
def preserve(dest,archives):
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+uuid.uuid4().hex[:6]
    holder=local(archives/stamp);holder.mkdir(parents=True,exist_ok=False)
    save=local(holder/ID)
    demand(dest.parent.name=='skills' and dest.name==ID and save.parent.parent==archives and not save.exists(),'备份位置不正确。')
    demand(dest.resolve()==dest and save.resolve()==save,'无法安全备份当前版本。')
    dest.rename(save)
    return save
def apply(source,payload,dest,archives,old):
    local(source);local(dest);local(archives)
    demand(dest.name==ID and dest.parent.name=='skills' and archives==dest.parent.parent/'backups'/ID,'目标与包名不一致。')
    dest.parent.mkdir(parents=True,exist_ok=True)
    local(dest.parent)
    backup=None
    with tempfile.TemporaryDirectory(dir=dest.parent.parent,prefix='.3dmine-setup-') as stage:
        fresh=local(Path(stage)/ID);fresh.mkdir()
        for rel,h in payload.items():
            a=local(source/rel);b=local(fresh/rel)
            demand(a.is_relative_to(source) and b.is_relative_to(fresh),'安装文件路径越界。')
            b.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(a,b)
            demand(digest(b)==h,'复制时源文件发生变化 '+rel)
        demand(inventory(fresh)==payload,'临时副本校验未通过。')
        if old is not None:
            demand(inventory(dest)==old,'已安装的技能有新变化，取消替换。')
            backup=preserve(dest,archives)
        try:
            demand(not dest.exists() and not link(dest),'安装目录已被其他程序占用。')
            demand(fresh.resolve().parent==Path(stage).resolve() and dest.resolve()==dest,'目录变化，取消操作。')
            fresh.rename(dest)
        except Exception:
            if backup and not dest.exists() and not link(dest):
                local(backup);local(dest)
                backup.rename(dest)
            raise
    demand(inventory(dest)==payload,'安装后校验失败。若原有版本已备份，请从备份目录恢复。')
    return backup
def install(skill):
    home,dest,archives=locations()
    old=inventory(dest) if dest.exists() else None
    print('安装目标',dest)
    if old is not None and same(skill,old):
        print('已经是相同版本，无需重复安装。');return
    if old is not None:
        demand('SKILL.md' in old,'目标不是现有技能文件夹，已停止。')
        print('已有不同副本，继续会先完整保存在',archives)
        if not confirmed('请先关闭正在使用这个技能的任务和练习窗口。覆盖安装当前包吗？'):
            print('已取消，现有版本未变。');return
    backed=apply(SRC,skill,dest,archives,old)
    if backed:print('上个版本保存在',backed)
    print('安装完成，已核对',len(skill),'个文件。请在 Codex 新对话输入「用 $3dmine-control 开始 P12」。')
def restore():
    _,dest,archives=locations()
    demand(archives.is_dir(),'没有由本安装程序保存的旧版本。')
    choices=[]
    for d in sorted(archives.iterdir(),reverse=True):
        if link(d) or not d.is_dir() or not d.name[:8].isdigit():continue
        prior=local(d/ID)
        if (prior/'SKILL.md').is_file():choices.append(prior)
    demand(choices,'没有可恢复的旧版本。')
    prior=choices[0];old=inventory(dest) if dest.exists() else None;files=inventory(prior)
    if old==files:print('最新备份与已安装版本相同。');return
    if old is not None:demand('SKILL.md' in old,'目标不是现有技能文件夹，已停止。')
    print('拟恢复',prior,'\n目标',dest)
    if not confirmed('恢复最近备份并另存当前版本吗？'):
        print('已取消，现有版本未变。');return
    backed=apply(prior,files,dest,archives,old)
    print('已恢复并核对旧版本。')
    if backed:print('替换前的副本保存在',backed)
def diagnostics(skill):
    print('插件名称',ID,'版本',RELEASE,'已核对',len(skill),'个技能与运行库文件。')
    print('当前 Python',platform.python_version(),sys.executable)
    print('技能目标',locations()[1])
    for key,name in [('tkinter','窗口'),('docx','Word 方案'),('reportlab','PDF 图册'),('pypdf','PDF 读取')]:
        print(name,'可用' if importlib.util.find_spec(key) else '当前 Python 未检测到 '+key)
    sys.path.insert(0,str(SRC/'scripts'))
    import practice
    m=practice.validate()
    print('练习题',m['cards'],'读数',m['questions'],'文件题',m['file_tasks'])
    print('练习目录',practice.DEF_HOME)
    import tkinter,ctypes,ssl,sqlite3
    from docx import Document
    from pypdf import PdfReader
    from lxml import etree
    from PIL import Image
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas
    import io
    demand(all(Path(k).resolve().is_relative_to(SRC) for k in sys.path),'检出了包外模块目录。')
    demand(practice.design.RUNTIME==SRC/'runtime/python.exe','设计入口没有使用随包 Python。')
    w=tkinter.Tk();w.withdraw()
    print('窗口组件',str(w.tk.call('info','patchlevel')),str(w.tk.call('set','tk_library')))
    w.update_idletasks();w.destroy()
    for n in ('Regular','Bold'):
        f=TTFont('Check'+n,str(SRC/'runtime/fonts'/('MinePracticeSC-'+n+'.ttf')))
        demand(all(ord(c) in f.face.charToGlyph for c in '地质勘探设计方案'),'缺少图册字形。')
    b=io.BytesIO();doc=Document();doc.add_paragraph('青岚铜矿');doc.save(b);b.seek(0)
    demand(Document(b).paragraphs[0].text=='青岚铜矿','Word 读写未完成。')
    b=io.BytesIO();cv=Canvas(b);cv.drawString(40,50,'3DMine');cv.save();b.seek(0)
    demand(len(PdfReader(b).pages)==1,'PDF 读写未完成。')
    print('通过。练习窗口、题库、中文字体、Word 及 PDF 组件均来自当前便携包。')
def entry():
    op=(sys.argv[1:2] or ['check'])[0]
    skill=verify()
    if op=='check':diagnostics(skill)
    elif op=='install':install(skill)
    elif op=='restore':restore()
    elif op in ('mcp-check','mcp-setup'):
        sys.path.insert(0,str(SRC/'scripts'))
        import mcp_setup
        if op=='mcp-check':
            print(mcp_setup.probe(SRC))
        else:
            dest=locations()[1]
            demand(dest.is_dir() and same(skill,inventory(dest)),'请先双击本包的「安装到Codex.cmd」，再连接已安装的版本。')
            print('将连接到本机已安装技能。项目和练习文件仅在本地指定的目录内读写。')
            print(mcp_setup.register(dest) if confirmed('使用 Codex CLI 登记名为 mine3d 的本机 MCP 服务吗？') else '已取消。')
    elif op in ('open','project'):
        import tkinter
        w=Path(sys.executable).with_name('pythonw.exe')
        demand(w.is_file(),'便携环境不完整，请完整解压。')
        subprocess.Popen([str(w),'-I','-B','-X','utf8',str(ROOT/'start.pyw'),op],cwd=ROOT)
    else:raise ValueError('操作必须为 check、open、project、mcp-check、mcp-setup、install 或 restore。')
if __name__=='__main__':
    try:entry()
    except (Exception,KeyboardInterrupt) as exc:
        print('操作未完成。',str(exc),file=sys.stderr)
        raise SystemExit(1)

