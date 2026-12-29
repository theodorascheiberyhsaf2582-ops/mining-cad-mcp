"""Project -> engineering module -> layers for verified local desktop models."""
from __future__ import annotations
import hashlib
import re
from pathlib import Path
import sync_store as S
import mine_link as L
from mine_link import need

MODULES=(('geology','地质'),('pit','采场'),('road','道路'),('dump','排土场'),
         ('industrial','工业场地'),('drainage','排水'),('reclamation','复垦'))
NAMES=dict(MODULES)
CONFIG='模块.json'
SCHEMA='desk-module/1'
MAX_LAYER_COUNT=2048
MAX_SOURCES=40

def _short(text):
    need(type(text) is str and 0<len(text)<=128 and text.strip()==text and
         not any(ord(c)<32 for c in text),'模型图层名称无效。')
    return text

def _digest(s):
    need(isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s),'请核对模块文件摘要。')
    return s

def _read(folder,src):
    need(isinstance(src,dict) and set(src)=={'file','sha256','layers'},'模块文件登记不完整。')
    name=str(L.single(src['file']))
    need(name==src['file'] and Path(name).suffix.lower()=='.3dp','模块仅支持本目录中的原生 3DP 文件。')
    target=S.file(folder/name,65*1024**2)
    need(target.parent==folder,'请在模块目录中选择模型。')
    stamp=target.stat()
    digest=_digest(src['sha256'])
    rows=src['layers']
    need(isinstance(rows,list) and 0<len(rows)<=MAX_LAYER_COUNT,'请核对模块图层表。')
    bykey={}
    for row in rows:
        need(isinstance(row,dict) and set(row)<={'layer','label','visible','color','group'} and 'layer' in row,'请核对图层参数。')
        key=_short(row['layer'])
        need(key not in bykey,'一个文件中的同名图层只登记一次。')
        _short(row.get('label',key))
        need(type(row.get('visible',True)) is bool,'图层显示状态应为开或关。')
        if 'group' in row:_short(row['group'])
        color=row.get('color')
        need(color is None or (type(color) is str and re.fullmatch(r'#[0-9a-fA-F]{6}',color)),'图层颜色无效。')
        bykey[key]=row
    return target,digest,bykey,(stamp.st_mtime_ns,stamp.st_size)

def _standard(path):
    f=S.file(path/'manifest.json',4*1024**2)
    data=L.data(f,4*1024**2)
    names=data.get('by_layer')
    need(data.get('ok') is True and isinstance(names,dict) and 0<len(names)<=MAX_LAYER_COUNT,
         '模块原生项目清单不完整。')
    return f,L.sha(f),list(names)

def classify(key):
    for mid,title in MODULES:
        if key.startswith(title+'_') or key.startswith(title+'·'):return mid
    return None

def layout(base,created=False):
    """Read only catalog metadata. Geometry is decoded after the user enters the model."""
    root=S.local(base/'3DMine')
    labels={key:[] for key,_ in MODULES}
    native=[];sources=[];checks=[];discard='';registered=False;rootpin='';views={}
    if (root/'manifest.json').is_file():
        manifest,rootpin,keys=_standard(root)
        checks.append(rootpin)
        native.append((None,root,keys))
    for mid,title in MODULES:
        folder=S.local(base/title)
        if not folder.is_dir():continue
        link=folder/CONFIG
        sub=S.local(folder/'3DMine')
        if (sub/'manifest.json').is_file():
            f,digest,keys=_standard(sub)
            checks.append(digest)
            native.append((mid,sub,keys));registered=True
        if not link.is_file():continue
        meta=L.data(link,1024**2)
        checks.append(L.sha(link))
        need(set(meta)<={'schema','id','replaces','sources','views'} and
             meta.get('schema')==SCHEMA and meta.get('id')==mid and
             type(meta.get('sources')) is list and len(meta['sources'])<=MAX_SOURCES,
             '请核对“'+title+'”模块清单。')
        if meta.get('replaces') is not None:
            # Never suppress a changed or unrelated root project.
            pin=_digest(meta['replaces'])
            need(not discard and bool(meta['sources']) and (not rootpin or pin==rootpin),
                 '全矿主模型已变化，请重新核对模块对应版本。')
            discard=pin
        registered=True
        for src in meta['sources']:
            f,digest,rows,stat=_read(folder,src)
            checks.append((mid,digest,stat))
            sources.append((mid,f,digest,rows))
            labels[mid].extend(_short(r.get('label',k)) for k,r in rows.items())
        if 'views' in meta:
            presets=meta['views']
            need(isinstance(presets,list) and len(presets)<=16,'预设视图数量有误。')
            views[mid]=[]
            for preset in presets:
                need(isinstance(preset,dict) and set(preset)=={'name','layers'} and
                     type(preset['layers']) is list and 0<len(preset['layers'])<=MAX_LAYER_COUNT,
                     '请核对模块预设。')
                name=_short(preset['name'])
                items=[_short(k) for k in preset['layers']]
                need(len(set(items))==len(items) and set(items)<=set(labels[mid]),'预设中存在未知图层。')
                views[mid].append(dict(name=name,layers=items))
    if discard:
        native=[t for t in native if t[0] is not None]
    if not registered and not created and not any(classify(k) for mid,_,keys in native for k in keys):
        return None # Preserve legacy unclassified projects and existing session workflows.
    need(len(sources)<=MAX_SOURCES,'模块原生文件较多，请先分项目整理。')
    for mid,folder,keys in native:
        for k in keys:
            m=mid or classify(k) or 'other'
            labels.setdefault(m,[]).append(strip_prefix(m,k))
    for mid,items in labels.items():
        need(len(items)==len(set(items)),'同一模块的图层显示名称重复，请分别命名。')
    groups=[dict(id=m,name=NAMES.get(m,'其他图层'),count=len(t)) for m,t in labels.items()]
    for g in groups:
        if g['id'] in views:g['views']=views[g['id']]
    need(sum(row['count'] for row in groups)<=MAX_LAYER_COUNT,'图层过多，请先分项目整理。')
    return dict(modules=groups,native=native,sources=sources,
                stamp=hashlib.sha256(repr(checks).encode()).hexdigest())

def strip_prefix(mid,key):
    prefix=NAMES.get(mid,'')
    return key[len(prefix)+1:] if prefix and key.startswith((prefix+'_',prefix+'·')) else key

def overview(base,entry):
    if entry.get('view') not in ('','bundle'):return
    plan=layout(base,entry['created'])
    if plan is None:return
    entry['modules']=plan['modules']
    if plan['sources'] or plan['native']:
        entry.update(view='bundle',modelStamp=plan['stamp'])

def _part(path,digest,config):
    import native_cab as cab
    import native_geometry as ng
    raw=S.file(path,65*1024**2).read_bytes()
    need(hashlib.sha256(raw).hexdigest()==digest,'模块文件已变更，请重新核对“'+path.name+'”和清单。')
    items=cab.unpack(raw)
    found={}
    def row(k):
        return found.setdefault(k,dict(layer=k,paths=[],solids=[]))
    if cab.STRINGS in items:
        for k,p in ng._read_strings(items[cab.STRINGS]):
            if k in config:row(k)['paths'].append([False,p])
    if cab.MESHES in items:
        for k,v,f in ng._read_meshes(items[cab.MESHES]):
            if k in config:row(k)['solids'].append([v,f])
    need(set(config)==set(found),'登记的图层与原生文件不一致，请核对“'+path.name+'”。')
    return [found[k] for k in config]

def combined(base,entry,standard,module=None):
    plan=layout(base,entry['created'])
    need(plan and (plan['sources'] or plan['native']) and plan['stamp']==entry.get('modelStamp'),
         '项目模块已更新，请刷新项目列表后重试。')
    # V1 manifests without a group remain valid. Read just the requested module's geometry.
    groups=[m for m in plan['modules'] if module is None or m['id']==module]
    need(any(m['count'] for m in groups),'该模块没有可读取的图层。')
    result=[];totals=dict(points=0,lines=0,meshes=0);weight=0
    def add(mid,l,style=None):
        nonlocal weight
        if module is not None and module!=mid:return
        style=style or {}
        key=l['layer'];name=NAMES.get(mid,'其他图层')
        label=style.get('label',strip_prefix(mid,key))
        paths=l['paths'];solids=l['solids']
        weight+=sum(len(p) for _,p in paths)+sum(len(p)+len(f) for p,f in solids)
        need(weight<=2200000,'合并显示的数据较大，请拆分原生项目。')
        totals['points']+=sum(len(p)==1 for _,p in paths)
        totals['lines']+=sum(len(p)>1 for _,p in paths)
        totals['meshes']+=len(solids)
        result.append(dict(layer=name+'_'+label if mid!='other' else key,module=mid,
                           label=label,visible=style.get('visible',True),color=style.get('color'),
                           paths=paths,solids=solids,scene='全矿模型',object=dict(id=name+' · '+label)))
        if style.get('group'):result[-1]['group']=style['group']
    for mid,folder,keys in plan['native']:
        if module is not None and not any((mid or classify(k) or 'other')==module for k in keys):continue
        data=standard(folder,entry['name']+' · 3DMine')
        need(set(keys)=={l['layer'] for l in data['layers']},'原生图层与项目清单不一致。')
        for l in data['layers']:add(mid or classify(l['layer']) or 'other',l)
    for mid,file,digest,config in plan['sources']:
        if module is not None and module!=mid:continue
        for l in _part(file,digest,config):add(mid,l,config[l['layer']])
    need(result and len(result)==sum(m['count'] for m in groups),'项目中未找到登记的图层。')
    result.sort(key=lambda l:list(NAMES).index(l['module']) if l['module'] in NAMES else len(NAMES))
    title=NAMES[module] if module is not None else '全矿模型'
    return dict(layers=result,modules=groups,scene='overlay',version=entry['name']+' · '+title,**totals)
