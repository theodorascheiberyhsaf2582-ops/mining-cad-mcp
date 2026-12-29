"""Small, local per-user view preference shared by the live workbench clients."""
from pathlib import Path
import hashlib
import json
import os
import time
import uuid
from mine_link import need
import sync_store as S
from project_modules import NAMES


# Model tabs use a separate namespace from the unchanged road (纬地) page.
TABS = frozenset({'full','mine','road','report','route','quantities','network','facilities',
                  'ventsim','plans','history'} | {'m-'+key for key in NAMES})


def pref_location(work,project):
    base=location(work)
    key=hashlib.sha256((base.stem+'\n'+os.path.normcase(project)).encode()).hexdigest()
    return S.local(base.parent/'Tabs'/(key+'.json'))


def valid_tabs(tabs):
    return (type(tabs) is dict and set(tabs)=={'show','hide'} and all(
        type(ids) is list and len(ids)<=len(TABS) and
        all(type(item) is str and item in TABS for item in ids) and len(ids)==len(set(ids))
        for ids in tabs.values()) and set(tabs['show']).isdisjoint(tabs['hide']))


def preferences(work,project):
    try:
        path=pref_location(work,project)
        if path.exists():
            record=json.loads(S.file(path,8192).read_bytes())
            if valid_tabs(record):return record
    except (ValueError,OSError,RuntimeError):
        pass
    return {}


def save_tabs(engine,args):
    need(set(args)=={'project','tabs'} and valid_tabs(args['tabs']),'请核对项目模块选择。')
    group=next((g for g in engine.home()['projects'] if g['name']==args['project']),None)
    need(group is not None,'项目已变化，请刷新项目列表。')
    # Only changed checkboxes are sent. Untouched modules remain eligible for automatic discovery.
    prior=group.get('tabs',{})
    result={}
    for key,opposite in [('show','hide'),('hide','show')]:
        kept=[k for k in prior.get(key,[]) if k not in args['tabs'][opposite]]
        result[key]=list(dict.fromkeys(kept+args['tabs'][key]))
    return _write(pref_location(engine.work,group['name']),result)



def location(work):
    # Never take a filename from the WebView, or put a UI preference in a project.
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home()/'.local/share'))
    key = hashlib.sha256(os.path.normcase(str(work.resolve())).encode()).hexdigest()
    return S.local(base/'MiningCAD'/'Navigation'/(key+'.json'))


def valid(view):
    return (type(view) is dict and set(view)=={'project','page','item'}
            and all(type(v) is str and len(v)<=255 and not any(ord(c)<32 for c in v)
                    for v in view.values()) and bool(view['project'])
            and (view['page']=='about' or view['page'] in TABS))


def request(engine, args):
    if 'tabs' in args:return save_tabs(engine,args)
    path = location(engine.work)
    if not args:
        if not path.exists():
            return {}
        try:
            record = json.loads(S.file(path,8192).read_bytes())
            if (type(record) is dict and set(record)=={'stamp','view'}
                    and type(record['stamp']) is str and len(record['stamp'])==32
                    and valid(record['view'])):
                return record
        except (ValueError, UnicodeError):
            pass
        return {}
    view = args.get('view')
    need(set(args)=={'view'} and valid(view), '工作台页面信息无效。')
    group = next((g for g in engine.home()['projects'] if g['name']==view['project']), None)
    need(group is not None, '项目已变化，请刷新项目列表。')
    page, item = view['page'], view['item']
    choices = (group['roads'] if page=='road' else group['sessions'] if
               page=='mine' or (page=='full' and group['view']=='session') else [])
    if group.get('modelStages') and (page=='full' or page.startswith('m-')):
        choices=group['modelStages'] if item else []
    need(item in choices if choices else not item, '所选成果不属于此项目。')
    record = dict(stamp=uuid.uuid4().hex, view=view)
    return _write(path,record)


def _write(path,record):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        S.file(path,8192)
    # Readers always see a complete choice. Windows can briefly hold a read handle.
    # Keep the sibling shorter than the hashed destination on Windows.
    temp = path.parent / ('nav-'+uuid.uuid4().hex+'.tmp')
    S.save(temp,record)
    try:
        for retry in range(5):
            try:
                os.replace(temp,path)
                return record
            except PermissionError:
                if retry==4:
                    raise
                time.sleep(.015)
    finally:
        temp.unlink(missing_ok=True)
