"""Shared workspace navigation over separately verified project formats."""
from pathlib import Path
import hashlib, os, tempfile, json
import mine_link as L
import sync_store as S
from mine_link import need
import mine_scene
import project_modules as PM
import desk_navigation as NAV

ROOT='全矿项目'
CLOUD='云岫铜矿'
ERR=(ValueError,TypeError,OSError,KeyError,RuntimeError,IndexError,AttributeError,RecursionError)

def single(name):
    need(isinstance(name,str) and name.strip()==name and not name.startswith('.') and
         str(L.single(name))==name and name not in ('','..',ROOT) and not any(ord(c)<32 for c in name),
         '请使用单层项目名称。')
    return name

def collection(work):
    return S.local(L.folder(work)/ROOT)

def linkpath(work,kind,name):
    key=hashlib.sha256((kind+'\n'+single(name)).encode()).hexdigest()
    return S.local(L.folder(work)/'工作台导出'/'项目归属'/(key+'.json'))

def catalog(work,home):
    groups={}; sessionmap={}; batchmap={}
    def group(name):
        name=single(name)
        return groups.setdefault(name.casefold(),dict(name=name,view='',sessions=[],roads=[],report=False,created=False))
    root=collection(work)
    if root.is_dir():
        for path in sorted(root.iterdir(),key=lambda p:p.name):
            try:
                base=S.local(root/single(path.name))
                if not base.is_dir():continue
                if (base/'3DMine'/'manifest.json').is_file():
                    bundle=S.file(base/'3DMine'/'manifest.json',4*1024**2).stat()
                    group(path.name).update(view='bundle',modelStamp=str(bundle.st_mtime_ns))
                if (base/'项目.json').is_file() and (base/'全矿模型.json').is_file():
                    try:
                        info,_=mine_scene.describe(base)
                        group(path.name).update(info)
                    except ERR:pass
                if (base/'项目入口.json').is_file():
                    a=L.data(base/'项目入口.json',4096)
                    if a==dict(schema='desk-project/1',name=path.name):
                        group(path.name)['created']=True
                entry=groups.get(path.name.casefold())
                if entry is None and any((base/n/'模块.json').is_file() or (base/n/'3DMine'/'manifest.json').is_file() for _,n in PM.MODULES):
                    entry=group(path.name)
                if entry is not None and path.name!=CLOUD:
                    try:PM.overview(base,entry)
                    except ERR as exc:entry['moduleError']=str(exc)[:180]
            except ERR:continue
    try:
        import desk_studies as studies
        shelf=studies.chain.shelf(work)
        for ref in sorted(shelf.glob('*.json'),reverse=True) if shelf.is_dir() else ():
            try:
                h=studies.record(work,ref.name)
                g=group(h['project'])
                g['report']=True
                if h.get('session'):sessionmap.setdefault(h['session'],g['name'])
                if h.get('batch_sha256'):batchmap[h['batch_sha256']]=g['name']
            except ERR:continue
    except ERR:pass
    def owner(kind,name,ident):
        try:
            path=linkpath(work,kind,name)
            if path.is_file():
                row=L.data(path,4096)
                if (row['kind'],row['name'],row['pin'])==(kind,name,ident):
                    return single(row['project'])
        except ERR:pass
    for s in home['sessions']:
        name=s['session']
        try:
            project=(CLOUD if str(s.get('example','')).startswith('yunxiu') else
                sessionmap.get(name) or owner('mine',name,s['source_sha256']) or batchmap.get(s['source_sha256']) or name)
            group(project)['sessions'].append(name)
        except ERR:continue
    for r in home['roads']:
        try:
            group(owner('road',r['name'],r['sha256']) or r['name'])['roads'].append(r['name'])
        except ERR:continue
    group(CLOUD)['view']='yunxiu'
    for g in groups.values():
        if g['sessions'] and not g['view']:g['view']='session'
        prefs=NAV.preferences(work,g['name'])
        if prefs:g['tabs']=prefs
    return sorted(groups.values(),key=lambda g:(g['view']=='yunxiu',not g['view'],g['name'].casefold()))

def create(work,home,args):
    need(set(args)=={'name'},'请填写项目名称。')
    name=single(args['name'])
    need(name.casefold() not in {p['name'].casefold() for p in home['projects']},'项目已存在或使用了内置项目名。')
    root=collection(work)
    # A first launch can point at a workspace that does not exist yet.
    # Only materialize it after the explicit request and name checks above.
    root.mkdir(parents=True,exist_ok=True)
    target=S.local(root/name)
    need(target.parent==root and not os.path.lexists(target),'同名项目目录已存在。')
    with tempfile.TemporaryDirectory(dir=root,prefix='.creating-') as td:
        tmp=Path(td)/'project'
        tmp.mkdir()
        for _,module_name in PM.MODULES:(tmp/module_name).mkdir()
        S.save(tmp/'项目入口.json',dict(schema='desk-project/1',name=name))
        need(not os.path.lexists(target),'项目名已占用。')
        tmp.rename(target)
    return dict(name=name)

def attach(work,home,args):
    need(set(args)=={'project','kind','name','pin'},'项目关联信息不完整。')
    name=single(args['name'])
    target=single(args['project'])
    kind=args['kind']
    need(kind in ('mine','road') and any(p['name']==target for p in home['projects']),'未找到目标项目。')
    mine=kind=='mine'
    collection='sessions' if mine else 'roads'
    item=next((i for i in home[collection] if i['session' if mine else 'name']==name),None)
    need(item and item['source_sha256' if mine else 'sha256']==args['pin'],'成果已变化，请刷新项目。')
    if mine:need(not item.get('teaching') and not item.get('example'),'教学会话单独显示。')
    prev=next((p for p in home['projects'] if name in p[collection]),None)
    if prev and prev['name']==target:return {'ok':True}
    need(prev and prev['name']==name and not (prev['created'] or prev['view'] not in ('','session') or prev['report']),'该成果已归属其他项目。')
    path=linkpath(work,kind,name)
    path.parent.mkdir(exist_ok=True,parents=True)
    need(not os.path.lexists(path),'该成果已有归属记录。')
    S.save(path,args)
    return dict(ok=True)



def model(work,home,args):
    """Read a fixed project bundle or verified immutable session, never supplied paths."""
    need(set(args) in ({'project','session'},{'project','session','module'}),'全矿模型参数无效。')
    mid=args.get('module')
    need(mid is None or (type(mid) is str and mid in PM.NAMES),'模块名称无效。')
    n=single(args['project'])
    g=next((g for g in home['projects'] if g['name']==n),None)
    need(g and g['view'] in ('bundle','session'),'当前项目没有可读取的全矿数据。')
    need(mid is None or (g['view']=='bundle' and g.get('modules')),'此成果只支持全矿浏览。')
    selection=args['session']
    if g['view']=='session':
        need(selection in g['sessions'],'井巷数据归属已变化。')
        ref=S.status(work,selection,verify=True,include=False)
        folder=S.local(Path(ref['folder'])/'shared'/'mine')
        version=selection+' · 第 '+str(ref['no'])+' 版'
    else:
        need(selection is None,'全矿项目无需指定会话。')
        base=S.local(collection(work)/n)
        need(not g.get('moduleError'),g.get('moduleError','请核对项目模块。'))
        if g.get('modules'):return PM.combined(base,g,_standard_model,mid)
        folder=S.local(base/'3DMine')
        version=n+' · 3DMine'
    return _standard_model(folder,version)

def _standard_model(folder,version):
    import native_geometry as ng
    man=L.data(folder/'manifest.json',4*1024**2)
    need(man.get('ok') is True,'模型尚未通过原生文件校验。')
    def read(file):
        raw=S.file(folder/file).read_bytes()
        need(hashlib.sha256(raw).hexdigest()==man['files'][file],'模型和清单不一致，请先复核原生文件。')
        return raw
    layers={}
    def record(key):
        return layers.setdefault(key,dict(layer=key,paths=[],solids=[],scene='全矿模型',object=dict(id=key)))
    read('geometry.3dp')
    if 'geometry.3ds' in man['files']:
        for k,pts in ng._read_strings(read('geometry.3ds')):
            record(k)['paths'].append([False,pts])
    if 'geometry.3dm' in man['files']:
        for k,pts,faces in ng._read_meshes(read('geometry.3dm')):
            record(k)['solids'].append([pts,faces])
    # A point is a one-vertex string. The native manifest counts it separately.
    lengths=[len(pts) for g in layers.values() for _,pts in g['paths']]
    need(layers and all(lengths) and sum(len(g['solids']) for g in layers.values())==man['meshes'] and
         lengths.count(1)==man.get('points',0) and len(lengths)-lengths.count(1)==man['lines'],
         '图层或几何数量不一致。')
    return dict(layers=list(layers.values()),scene='overlay',version=version,points=man.get('points',0),meshes=man['meshes'],lines=man['lines'])
