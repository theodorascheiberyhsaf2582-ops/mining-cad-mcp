"""Portable 3dmine-control. Run from a complete, extracted directory."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
import hashlib, importlib.util, json, os, platform, shutil, sys, subprocess, tempfile, uuid

ROOT=Path(__file__).resolve().parent
ID='3dmine-control'
SRC=ROOT/'skills'/ID
RELEASE='2.9.15'
IDS=(ID,'ventsim-control','solidcraft-control','hintcad-control','autocad-control','mining-cad')
GROUP='3dmine-control-suite'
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
        'project_summary','project_check','from_report','practice_ui','practice_extra','mine_mcp','mcp_setup','mine_link','link_mcp','link_ui','mine_gis','shared_model','vent_placement','solid_return'))
    required.add("scripts/shared_view.html")
    required.update("scripts/"+n+".py" for n in ("sync_store","sync_mcp","sync_model","sync_roads","sync_returns","sync_scenarios","sync_geometry"))
    demand(all("skills/mining-cad/scripts/"+f in needed for f in ("desk_api.py","desk_host.py","desk.html","desk.css","desk_view.js",
               "desk.js","desk_live.js","desk_check.py","desk_report.py","desk_plans.js","desk_classroom.py","desk_classroom.js","desk_examples.js","desk_share.js",
               "project_shelf.py","project_shelf.js","project_shelf.css","mine_scene/__init__.py",
               "mine_scene/viewer.html","mine_scene/viewer.css","mine_scene/viewer.js",
               "compare.js","compare.css","compare.html","panel_host.py","panel_client.js","vendor/three.min.js","vendor/THREE-LICENSE.txt")),"缺少工作台资源。")
    demand(all("skills/hintcad-control/scripts/"+f in needed for f in ("hint_mesh.py","hint_surface.py")),"缺少道路建模工具。")
    demand({"矿山模型工作台.exe","Microsoft.Web.WebView2.Core.dll","Microsoft.Web.WebView2.WinForms.dll",
            "WebView2Loader.dll","WebView2-LICENSE.txt","工作台快速入门.txt","矿山非道路自检.cmd","工作台示例.html","工作台使用说明.html",
            "skills/mining-cad/references/workbench.md","skills/mining-cad/references/live.md",
            "examples/yunxiu/west_check.py","西翼双算法复核.cmd"} <= set(needed),"缺少 Windows 桌面组件。")
    demand("skills/solidcraft-control/scripts/drift_assembly.py" in needed,"缺少井巷总装模块。")
    demand(required<=set(skill) and {'manage.py','start.pyw','我的地质报告.cmd','联合建模.cmd','打开练习.cmd','检查MCP.cmd',
           '连接Codex-MCP.cmd','安装到Codex.cmd','矿山设计.cmd','三软件联用.html','.codex-plugin/plugin.json'}<=set(needed),'技能或运行库清单不完整。')
    expected={key:{n[len('skills/'+key+'/'):]:h for n,h in needed.items() if n.startswith('skills/'+key+'/')} for key in IDS}
    for key,entry in zip(IDS,('mine_mcp','ventsim_mcp','drift_solid','hintcad_mcp','mine_cad','suite_mcp')):
        demand({'SKILL.md','agents/openai.yaml','scripts/'+entry+'.py'}<=expected[key].keys(),'缺少技能或入口。'+key)
    demand('scripts/mining_suite.py' in expected['mining-cad'],'缺少统一调度模块。')
    demand(all(not n.startswith('skills/') or n.split('/')[1] in IDS for n in needed),'技能清单混入其他目录。')
    for key,h in needed.items():
        demand(not Path(key).is_absolute() and '..' not in Path(key).parts and ':' not in key,'无效的清单路径。')
        if key.startswith('skills/'):continue
        f=local(ROOT/key)
        demand(f.is_relative_to(ROOT) and f.is_file(),'插件文件缺失 '+key)
        demand(digest(f)==h,'文件内容变化 '+key+'，请重新解压到新目录。')
    for key,got in snapshot(ROOT/'skills').items():
        demand(got is not None and same(expected[key],got),'技能文件有变化、混入或缺失，请解压到新目录。'+key)
    name=json.loads((ROOT/'.codex-plugin/plugin.json').read_text(encoding='utf8'))
    demand(name['name']==ID and name['version']==RELEASE and name['skills']=='./skills/','插件描述与内容不一致。')
    return expected
def locations():
    home=local(Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex'))
    demand(home.parent!=home,'CODEX_HOME 不可直接指向磁盘根目录。')
    dest=local(home/'skills'/ID)
    archives=local(home/'backups'/GROUP)
    for folder in [dest.parent,archives]:
        demand(not ROOT.is_relative_to(folder) and not folder.is_relative_to(ROOT),'请把安装包先解压到 Codex 目录以外。')
    return home,dest,archives
def same(payload,files):
    return all(files.get(k)==v for k,v in payload.items()) and all(k in payload or '/__pycache__/' in k and k.endswith('.pyc') for k in files)
def confirmed(text):
    return input(text+'\n输入 YES 并回车继续，其他输入取消。 ').strip()=='YES'
def snapshot(parent):
    local(parent)
    ans={}
    for key in IDS:
        dest=local(parent/key)
        ans[key]=inventory(dest) if dest.exists() else None
        demand(ans[key] is None or 'SKILL.md' in ans[key],'已有同名目录缺少技能描述，保留目录并停止。'+key)
    return ans
def equal(a,b):
    return a==b if a is None or b is None else same(a,b)
def transfer(source,payload,target):
    local(source);local(target)
    target.mkdir(exist_ok=False)
    for rel,h in payload.items():
        demand(not Path(rel).is_absolute() and '..' not in Path(rel).parts and ':' not in rel,'无效的技能文件路径。')
        a=local(source/rel);b=local(target/rel)
        demand(a.is_relative_to(source) and b.is_relative_to(target) and a.is_file(),'安装文件路径越界。')
        b.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(a,b)
        demand(digest(b)==h,'复制时源文件发生变化 '+rel)
    demand(inventory(target)==payload,'临时副本校验未通过。')
def checked_move(src,dst):
    local(src);local(dst)
    demand(src.resolve(strict=True)==src and dst.resolve()==dst and not os.path.lexists(dst),'技能目录已变化，停止替换。')
    src.rename(dst)
def apply(source,desired,old):
    home,main,archives=locations()
    dest=main.parent
    demand(set(old)==set(desired)==set(IDS),'安装清单与技能组不匹配。')
    demand(dest==home/'skills' and archives==home/'backups'/GROUP,'请核对本机技能位置。')
    demand(source==ROOT/'skills' or source.parent==archives,'安装源只能是当前包或本组备份。')
    local(source)
    changes=[k for k in IDS if not equal(desired[k],old[k])]
    if not changes:return None
    dest.mkdir(parents=True,exist_ok=True)
    archives.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+uuid.uuid4().hex[:6]
    holder=local(archives/stamp)
    with tempfile.TemporaryDirectory(dir=home,prefix='.3dmine-setup-') as stage:
        stage=local(Path(stage))
        for key in changes:
            if desired[key] is not None:
                demand('SKILL.md' in desired[key],'准备安装的技能不完整。')
                transfer(source/key,desired[key],stage/key)
        demand(snapshot(dest)==old,'已安装的技能发生变化，取消替换。')
        holder.mkdir(exist_ok=False)
        pending=holder/'pending.json'
        record={'schema':'3dmine-backup/1','version':RELEASE,'previous':{k:old[k] for k in changes},
                'installed':{k:desired[k] for k in changes}}
        with pending.open('x',encoding='utf8') as f:json.dump(record,f,ensure_ascii=False,indent=1)
        saved=[];placed=[]
        try:
            for key in changes:
                folder=dest/key
                if old[key] is not None:
                    demand(inventory(folder)==old[key],'技能在安装中发生变化。'+key)
                    checked_move(folder,holder/key);saved.append(key)
                if desired[key] is not None:
                    checked_move(stage/key,folder);placed.append(key)
            installed=snapshot(dest)
            demand(all(installed[k]==desired[k] for k in changes),'安装后核验失败。')
            demand(all(inventory(holder/k)==old[k] for k in saved),'安装备份不一致。')
            checked_move(pending,holder/'backup.json')
        except BaseException as exc:
            errors=[]
            for key in reversed(changes):
                try:
                    if key in placed:checked_move(dest/key,holder/('failed-'+key))
                    if key in saved:checked_move(holder/key,dest/key)
                except Exception:
                    errors.append(key)
            if errors:raise RuntimeError('回退受阻，请保留备份并核对 '+str(holder)+' '+str(errors)) from exc
            raise
    return holder
def install(skills):
    _,dest,archives=locations()
    old=snapshot(dest.parent)
    changes=[k for k in IDS if not equal(skills[k],old[k])]
    print('安装到',dest.parent,' '.join(changes))
    if not changes:
        print('统一入口与五个专项技能均为相同版本，无需重复安装。');return
    if any(old[k] is not None for k in changes):
        print('继续会先保留旧版和未安装状态。备份目录',archives)
        if not confirmed('请先关闭正在使用这些技能的任务和练习窗口。更新以上技能吗？'):
            print('已取消，现有版本未变。');return
    backed=apply(ROOT/'skills',skills,old)
    print('上次状态和备份保存在',backed)
    print('已核对统一入口与五个专项技能共',sum(len(d) for d in skills.values()),'个文件。可另行运行「连接Codex-MCP.cmd」。')
def restore():
    _,dest,archives=locations()
    demand(archives.is_dir(),'没有由本版安装程序保存的技能组备份。')
    choices=[d for d in sorted(archives.iterdir(),reverse=True)
             if d.name[:8].isdigit() and not link(d) and d.is_dir() and local(d/'backup.json').is_file()]
    demand(choices,'没有可用的技能组备份。')
    prior=choices[0]
    record=json.loads((prior/'backup.json').read_text('utf8'))
    before=record['previous']
    demand(record['schema']=='3dmine-backup/1' and 0<len(before)<=len(IDS) and set(before)<=set(IDS)
           and set(before)==set(record['installed']),'技能组备份索引无效。')
    old=snapshot(dest.parent)
    for key,previous in before.items():
        saved=local(prior/key)
        demand((previous is None and not saved.exists()) or (previous is not None and inventory(saved)==previous),
               '备份内容已变化，取消恢复。'+key)
    desired={**old,**before}
    print('上次备份',prior,'\n技能目录',dest.parent)
    for k,f in before.items():print(k,'恢复旧版' if f is not None else '恢复成未安装状态')
    print('恢复前请先移除旧版不支持的 MCP 登记。此命令不会更改 Codex 设置。')
    if not confirmed('要另存当前状态并恢复以上技能吗？'):
        print('已取消，现有版本未变。');return
    backed=apply(prior,desired,old)
    if backed:print('已恢复并核对。替换前的副本保存在',backed)
    else:print('备份与当前状态一致。')
def verify_import_paths(paths,nonroad):
    # The isolated runtime's ._pth file lists these five entries. The non-road
    # teaching case also imports the bundled workbench and two sibling adapters.
    rt=SRC/'runtime'
    allowed={rt,rt/'python314.zip',rt/'DLLs',rt/'Lib/site-packages',SRC/'scripts'}
    if nonroad:
        allowed.update(ROOT/'skills'/name/'scripts' for name in
                       ('mining-cad','ventsim-control','solidcraft-control'))
    for raw in paths:
        p=local(Path(raw))
        demand(p in allowed and p.resolve()==p,'检出了包外或未经登记的模块目录。')

def diagnostics(skill,nonroad=False):
    verify_import_paths(sys.path,False)
    print('插件名称',ID,'版本',RELEASE,'已核对',sum(len(d) for d in skill.values()),'个技能与运行库文件。')
    print('当前 Python',platform.python_version(),sys.executable)
    print('技能目标',locations()[1])
    for key,name in [('tkinter','窗口'),('docx','Word 方案'),('reportlab','PDF 图册'),('pypdf','PDF 读取')]:
        print(name,'可用' if importlib.util.find_spec(key) else '当前 Python 未检测到 '+key)
    sys.path.insert(0,str(SRC/'scripts'))
    import practice
    if nonroad:
        sys.path.insert(0,str(ROOT/'skills/mining-cad/scripts'))
        import desk_check
        results=desk_check.run()
        print(results['scope'])
        for row in results['rows']:print('通过' if row['passed'] else '待查',row['title'],row['detail'])
        demand(results['ok'],'教学自检有未通过项。')
        m=practice.validate(codes=set(practice.index()['cards'])-desk_check.EXCLUDED)
    else:m=practice.validate()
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
    verify_import_paths(sys.path,nonroad)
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
    if op in ('check','check-mine'):diagnostics(skill,nonroad=op=='check-mine')
    elif op=='install':install(skill)
    elif op=='restore':restore()
    elif op in ('mcp-check','mcp-setup'):
        sys.path.insert(0,str(SRC/'scripts'))
        import mcp_setup
        if op=='mcp-check':
            for key in mcp_setup.PROFILES:print(mcp_setup.probe(SRC,key))
        else:
            dest=locations()[1]
            current=snapshot(dest.parent)
            demand(all(equal(skill[key],current[key]) for key in IDS),'请先双击本包的「安装到Codex.cmd」，再连接已安装的版本。')
            print('将连接到本机已安装技能。项目和练习文件仅在本地指定的目录内读写。')
            states={k:mcp_setup.status(dest,k) for k in mcp_setup.PROFILES}
            selected=mcp_setup.choose_servers(states)
            if confirmed('通过 Codex CLI 登记或检查本机服务 '+ '、'.join(selected)+' 吗？'):
                for k in selected:
                    if states[k] in ('active','absent'):print(mcp_setup.register(dest,k))
                    else:print(k,'已有其他配置或已停用，保留原设置。')
            else:print('已取消。')
    elif op in ('open','project','link','suite'):
        import tkinter
        w=Path(sys.executable).with_name('pythonw.exe')
        demand(w.is_file(),'便携环境不完整，请完整解压。')
        subprocess.Popen([str(w),'-I','-B','-X','utf8',str(ROOT/'start.pyw'),op],cwd=ROOT)
    else:raise ValueError('操作必须为 check、check-mine、open、project、link、suite、mcp-check、mcp-setup、install 或 restore。')
if __name__=='__main__':
    try:entry()
    except (Exception,KeyboardInterrupt) as exc:
        print('操作未完成。',str(exc),file=sys.stderr)
        raise SystemExit(1)

