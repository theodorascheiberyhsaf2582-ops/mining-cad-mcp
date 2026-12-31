"""Small, local per-user view preference shared by the live workbench clients."""
from pathlib import Path
import hashlib
import json
import os
import re
import time
import uuid
from mine_link import api, need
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



def workspace_id(work):
    return hashlib.sha256(os.path.normcase(str(work.resolve())).encode()).hexdigest()


def location(work):
    # Never take a filename from the WebView, or put a UI preference in a project.
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home()/'.local/share'))
    key = workspace_id(work)
    return S.local(base/'MiningCAD'/'Navigation'/(key+'.json'))


# Leave room for the workspace ID and transport envelope in a 64 KiB request.
BAR_BYTES = 60 * 1024
BAR_COUNT = 512
BAR_LISTS = ('pinned', 'hidden')


def _bar_path(work):
    base = location(work)
    return S.local(base.parent / 'ProjectBar' / base.name)


def _check_bar(record):
    from project_shelf import single
    need(type(record) is dict and set(record) == {'stamp', *BAR_LISTS} and
         type(record['stamp']) is str and re.fullmatch('[0-9a-f]{32}', record['stamp']) and
         all(type(record[k]) is list for k in BAR_LISTS), '项目栏设置格式无效。')
    need(sum(len(record[k]) for k in BAR_LISTS) <= BAR_COUNT,
         f'项目栏固定和隐藏的项目合计不能超过 {BAR_COUNT} 个。')
    names = record['pinned'] + record['hidden']
    need(all(type(n) is str and 0 < len(n) <= 80 and not re.search(r'[\ud800-\udfff]', n)
             for n in names), '项目栏名称无效。')
    need(len({single(n).casefold() for n in names}) == len(names),
         '项目不能重复，也不能同时固定和隐藏。')
    need(len(json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode()) <= BAR_BYTES,
         '项目栏设置超过 60 KiB，请减少固定或隐藏的项目。')


def _read_bar(path):
    if not path.exists():
        return dict(stamp='', pinned=[], hidden=[])
    codec = api()
    record = json.loads(S.file(path, BAR_BYTES).read_text('utf8'),
                        object_pairs_hook=codec.unique, parse_constant=codec.invalid_constant)
    _check_bar(record)
    return record


def _visible_bar(record, known):
    return dict(stamp=record['stamp'], **{k: [n for n in record[k] if n in known] for k in BAR_LISTS})


def project_bar(work, projects):
    try:
        return _visible_bar(_read_bar(_bar_path(work)), {p['name'] for p in projects})
    except (ValueError, OSError, RuntimeError):
        return dict(stamp='', pinned=[], hidden=[], invalid=True)


def save_project_bar(engine, args):
    from desk_appearance import _init_lock
    spec = args['project_bar']
    need(set(args) == {'project_bar'} and type(spec) is dict and
         set(spec) == {'workspace_id', 'stamp', *BAR_LISTS}, '项目栏请求无效。')
    path = _bar_path(engine.work)
    need(spec['workspace_id'] == path.stem, '工作区已切换，请刷新项目栏。')
    need(type(spec['stamp']) is str and (not spec['stamp'] or re.fullmatch('[0-9a-f]{32}', spec['stamp'])),
         '项目栏版本无效，请刷新后重试。')
    record = dict(stamp=uuid.uuid4().hex, pinned=spec['pinned'], hidden=spec['hidden'])
    _check_bar(record)
    home = engine.home()
    need(home['workspace_id'] == path.stem, '工作区已切换，请刷新项目栏。')
    known = {p['name'] for p in home['projects']}
    need(all(n in known for k in BAR_LISTS for n in spec[k]), '项目列表已变化，请刷新项目栏。')
    current = home['project_bar']
    need(not current.get('invalid'), '本机项目栏设置损坏或不可用，已保留原文件。')
    stale = '另一窗口已修改项目栏，请刷新后再保存。'
    need(current['stamp'] == spec['stamp'], stale)
    if all(current[k] == spec[k] for k in BAR_LISTS):
        return current

    path.parent.mkdir(parents=True, exist_ok=True)
    _init_lock(path.parent)
    with S.locked(path.parent, wait=.65):
        previous = _read_bar(path)
        need(previous['stamp'] == spec['stamp'], stale)
        # Keep absent projects in their old slots across a partial catalog scan.
        present = {n.casefold() for n in known}
        for key in BAR_LISTS:
            record[key] = list(spec[key])
            for index, name in enumerate(previous[key]):
                if name.casefold() not in present:
                    record[key].insert(index, name)
        _check_bar(record)
        return _visible_bar(_write(path, record, limit=BAR_BYTES), known)


def valid(view):
    return (type(view) is dict and set(view)=={'project','page','item'}
            and all(type(v) is str and len(v)<=255 and not any(ord(c)<32 for c in v)
                    for v in view.values()) and bool(view['project'])
            and (view['page']=='about' or view['page'] in TABS))


def _preview_work(engine, body, items):
    """Resolve the entire selection against a single catalog before reading models."""
    work = engine.work
    changed = '工作区已切换，请刷新项目概况。'
    need(body['workspace_id'] == workspace_id(work), changed)
    data = engine.home()
    need(data['workspace_id'] == body['workspace_id'] and engine.work == work, changed)
    group = next((g for g in data['projects'] if g['name'] == body['project']), None)
    current = {s['session']: (s['no'], s['revision']) for s in data['sessions']}
    need(group and all(i['session'] in group['sessions'] and
                       current.get(i['session']) == (i['no'], i['revision']) for i in items),
         '项目版本已变动，请刷新概况。')
    if 'items' in body:
        need('mine' not in group.get('tabs', {}).get('hide', []), '此项目已隐藏井巷模块。')
    return work


def _preview_line(row):
    need(all(type(row.get(k)) is list and len(row[k]) == 3 and all(map(S.M.finite, row[k]))
             for k in ('start_m', 'end_m')) and
         all(S.M.finite(row.get(k)) and row[k] > 0 for k in ('width_m', 'height_m')),
         '井巷轴线坐标或宽高无效。')
    return [*row['start_m'], *row['end_m'], row['width_m'], row['height_m']]


def _endpoint_name(value):
    # Only actual node identifiers can link segments. A missing label is
    # never synthesized from display order, coordinates, or a truncated ID.
    if type(value) is str and 0 < len(value) <= 128 and value.strip() and value.isprintable():
        return value
    if type(value) is int and abs(value) < 2**53:
        return value
    return None


def _wind_mark(row):
    # The overview needs the direction alone. Do not fall back to the
    # independent trial, even when the stored reading was exactly zero.
    q = row.get('saved_m3s')
    if not S.M.finite(q):
        return None
    if abs(q) <= 1e-7:
        return 'trace' if q else 'zero'
    return 'forward' if q > 0 else 'reverse'


def _outline(doc):
    # Selection resolves against the entire revision, including unsampled and external rows.
    rows, seen = [], set()
    for row in doc['segments']:
        external = row.get('role') == 'external'
        if external and 'airway_id' not in row:
            continue
        key = row.get('airway_id')
        need(type(key) is int and 0 < key < 2**53 and key not in seen,
             '风路号无效或重复，无法定位预览巷段。')
        seen.add(key)
        if not external:
            rows.append(row)
    stride = max(1, (len(rows)+1399)//1400)
    sample = rows[::stride]
    lines = [_preview_line(x) for x in sample]
    nodes = {x[k] for x in rows for k in ('start_node', 'end_node') if type(x.get(k)) in (str, int)}
    ends = [[_endpoint_name(x.get(k)) for k in ('start_node', 'end_node')] for x in sample]
    return dict(total=len(rows), lines=lines, ids=[x['airway_id'] for x in sample],
                ends=ends, wind=[_wind_mark(x) for x in sample], nodes=len(nodes)), sample


def project_outline(engine, args):
    """An immutable, bounded centre-line preview. No scan or writes to a live copy."""
    body = args.get('outline')
    need(set(args) == {'outline'} and type(body) is dict
         and set(body) == {'project', 'session', 'revision', 'no', 'workspace_id'}
         and type(body['no']) is int and body['no'] > 0
         and all(isinstance(body[k], str) and 0 < len(body[k]) <= 255
                 for k in ('project', 'session', 'revision')), '项目预览参数无效。')
    work = _preview_work(engine, body, [body])
    ref = S.status(work, body['session'], revision_no=body['no'])
    need(ref['revision'] == body['revision'], '井巷版本已更新，请刷新。')
    preview, _ = _outline(ref['model'])
    return dict(workspace_id=body['workspace_id'], revision=ref['revision'], **preview)


def _atlas_scope(doc):
    """Canonical by ID, preserving design direction and all external branches."""
    def label(value):
        return type(value) is str and bool(value.strip())

    spec = doc.get('spec')
    if (type(spec) is not dict or type(spec.get('airways')) is not list
            or type(doc.get('teaching')) is not bool
            or not all(label(doc.get(k)) for k in ('kind', 'crs', 'z_datum'))):
        return None
    surface = spec.get('surface_elevation_m')
    if surface is not None and not S.M.finite(surface):
        return None
    edges = spec['airways']
    if len(edges) != len(doc['segments']) or any(type(e) is not dict or type(e.get('id')) is not int for e in edges):
        return None
    ways = S.M.ways(spec)
    if len(ways) != len(edges):
        return None
    mapping = []
    for row in doc['segments']:
        key = row.get('airway_id')
        edge = ways.get(key)
        if (not edge or not all(label(row.get(k)) for k in ('start_node', 'end_node', 'route', 'axis_layer', 'body'))
                or type(row.get('segment')) is not int or row['segment'] <= 0
                or (edge.get('from'), edge.get('to')) != (row['start_node'], row['end_node'])):
            return None
        mapping.append([key, row.get('role') == 'external', row['start_node'], row['end_node'],
                        row['route'], row['segment'], row['axis_layer'], row['body']])
    return S.M.digest([doc['kind'], doc['teaching'], doc['crs'], doc['z_datum'],
                       'surface_elevation_m' in spec, surface, sorted(mapping)])


def _settings(row):
    control = row.get('control') or {}
    need(type(control) is dict, '封存的通风设施参数无效。')
    return S.M.digest([row.get('k_kg_m3'), row.get('fixed_flow_m3s'), row.get('vent_area_m2'),
                       control.get('kind'), control.get('state'), control.get('position'),
                       control.get('resistance_ns2_m8')])


def project_atlas(engine, args):
    body = args['atlas']
    invalid = '项目对照参数无效。'
    need(set(args) == {'atlas'} and type(body) is dict and set(body) == {'workspace_id', 'project', 'items'}
         and type(body['workspace_id']) is str and type(body['project']) is str and 0 < len(body['project']) <= 255
         and type(body['items']) is list and 1 <= len(body['items']) <= 12, invalid)
    items = body['items']
    need(all(type(i) is dict and set(i) == {'session', 'revision', 'no'}
             and type(i['session']) is str and 0 < len(i['session']) <= 255
             and type(i['revision']) is str and re.fullmatch('[0-9a-f]{64}', i['revision'])
             and type(i['no']) is int and i['no'] > 0 for i in items)
         and len({i['session'] for i in items}) == len(items), invalid)
    work = _preview_work(engine, body, items)
    result = []
    remaining = 3200
    for item in items:
        root = S.directory(work, S.ROOT, item['session'])
        head = S._record(root)
        need(len(head['history']) == item['no'] and head['history'][-1]['sha256'] == item['revision'],
             '井巷版本已更新，请刷新。')
        # Validate the receipt and model digest without opening native exports or working copies.
        _, doc = S.version(root, head, item['no'], verify=False)
        preview, sample = _outline(doc)
        remaining -= len(sample)
        need(remaining >= 0, '项目对照超过 3200 条轴线，请减少方案。')
        scope = _atlas_scope(doc) if sample and len(sample) == preview['total'] else None
        fields = ('shape', 'section_xy_mm', 'equivalent')
        result.append(dict(item, **preview, scope=scope,
                           profiles=[S.M.digest([r.get(k) for k in fields]) for r in sample],
                           frames=[S.M.digest([r.get('u_axis'), r.get('v_axis')]) for r in sample],
                           settings=[_settings(r) for r in sample]))
    return dict(workspace_id=body['workspace_id'], project=body['project'], items=result)


def desk_theme(work):
    path = location(work)
    try:
        pref = S.local(path.parent / 'Theme' / path.name)
        if pref.exists():
            value = json.loads(S.file(pref, 256).read_bytes())
            if value == {'theme': 'dark'}:
                return 'dark'
    except (OSError, ValueError, RuntimeError):
        pass
    return 'light'


def _spot_path(base):
    return S.local(base.parent/'Position'/base.name)


def _spot_matches(view,value):
    if (type(value) is not dict or not view.get('item') or type(value.get('pin')) is not str
            or not re.fullmatch('[a-f0-9]{64}',value['pin'])):
        return False
    if view.get('page') in ('mine','network'):
        return set(value)=={'pin','airway'} and type(value['airway']) is int and 0<value['airway']<2**53
    if view.get('page')=='road':
        required={'pin','index','profile'}
        # An explicit view operation is replayed once. Never accept arbitrary camera data.
        return (set(value) in (required,required|{'frame'}) and type(value['index']) is int and
                0<=value['index']<2**31 and value['profile'] in ('cross','route') and
                ('frame' not in value or value['frame'] in ('station','all')))
    return False


def _with_spot(base,record):
    # Separate storage keeps the original navigation record readable by older clients.
    # A stale position cannot change the page or identify a file by itself.
    if record['view']['page'] not in ('mine','road','network'):
        return record
    try:
        p=_spot_path(base)
        if p.exists():
            r=json.loads(S.file(p,1024).read_bytes())
            if (type(r) is dict and set(r)=={'page_stamp','stamp','value'} and r['page_stamp']==record['stamp']
                    and type(r['stamp']) is str and re.fullmatch('[a-f0-9]{32}',r['stamp'])
                    and _spot_matches(record['view'],r['value'])):
                return dict(record,position=r)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError):
        pass
    return record


def _save_spot(engine,args):
    need(set(args)=={'position','workspace_id'} and args['workspace_id']==workspace_id(engine.work),
         '工作区已变化，请刷新后再定位。')
    spec=args['position']
    need(type(spec) is dict and set(spec)=={'page_stamp','value','view'} and valid(spec['view'])
         and type(spec['page_stamp']) is str and re.fullmatch('[a-f0-9]{32}',spec['page_stamp'])
         and _spot_matches(spec['view'],spec['value']), '仅可同步已打开的巷道或道路断面。')
    work=engine.work
    base=location(work)
    def active():
        r=request(engine,{})
        return r.get('stamp')==spec['page_stamp'] and r.get('view')==spec['view'] and engine.work==work
    if not active():return dict(stale=True)
    view,value=spec['view'],spec['value']
    h=engine.home()
    g=next((v for v in h['projects'] if v['name']==view['project']),None)
    if h.get('workspace_id')!=args['workspace_id'] or not g or view['page'] in g.get('tabs',{}).get('hide',[]):
        return dict(stale=True)
    if view['page']=='road':
        road=next((r for r in h['roads'] if r['name']==view['item'] and r['name'] in g['roads']),None)
        if not road or road['sha256']!=value['pin'] or value['index']>=road['stations']:return dict(stale=True)
    else:
        session=next((s for s in h['sessions'] if s['session']==view['item'] and s['session'] in g['sessions']),None)
        if not session or session['revision']!=value['pin']:return dict(stale=True)
        if view['page']=='network' and session.get('kind')!='network':return dict(stale=True)
        # The receiving client checks the airway against the loaded revision and layer visibility.
        # Never load a working copy, apply geometry, or touch a monitor to move a highlight.
    if not active():return dict(stale=True)
    result=dict(page_stamp=spec['page_stamp'],stamp=uuid.uuid4().hex,value=value)
    return _write(_spot_path(base),result,limit=1024)


def _plan_summary(model,card,limit=720):
    """Thin the verified centreline for a bounded plan preview. Indexes always address the source."""
    import math
    def finite(v):
        return type(v) in (float,int) and abs(v)<1e12 and math.isfinite(v)
    bad='道路视图断面或待核数据不一致，请重新核对道路文件。'
    need(type(model) is dict and model.get('schema')=='mining-road-view/1',bad)
    rows,pts,origin,gaps=(model.get(k) for k in ('sections','points','origin','gaps'))
    need(type(origin) is list and len(origin)==3 and all(map(finite,origin)) and
         type(rows) is list and 0<len(rows)<=250000 and len(rows)==card['station_count'] and
         type(pts) is list and len(pts)%3==0 and type(gaps) is list and
         len(gaps)==(card['open_ends'] or 0) and len(gaps)<=2*len(rows),bad)
    centres=[]
    for i,r in enumerate(rows):
        need(type(r) is list and len(r)>=10 and finite(r[0]) and (not i or r[0]>rows[i-1][0]) and
             type(r[1]) is int and 0<=r[1]<len(pts)//3,bad)
        x,y,z=pts[3*r[1]:3*r[1]+3]
        need(all(map(finite,(x,y,z))),bad)
        centres.append([i,r[0],round(x,5),round(y,5),round(z+origin[2],6),0])
    # Assign each marker to the exact section and side, including missing elevations.
    by_chain={c[1]:c[0] for c in centres}
    counts=[0,0]
    alerts=set()
    worst=None
    unknown=0
    for gap in gaps:
        need(type(gap) is list and len(gap)==3 and finite(gap[0]) and gap[0] in by_chain and
             gap[1] in ('left','right') and (gap[2] is None or finite(gap[2])),bad)
        j=by_chain[gap[0]]
        side=int(gap[1]=='right')
        bit=1<<side
        need(not centres[j][5]&bit and rows[j][8+side]==gap[2],bad)
        centres[j][5]|=bit
        counts[side]+=1
        alerts.add(j)
        if gap[2] is None:unknown+=1
        elif not worst or abs(gap[2])>abs(worst[2]):worst=[j,gap[1],gap[2]]
    first,last=0,len(centres)-1
    low=min(centres,key=lambda c:c[4])[0]
    high=max(centres,key=lambda c:c[4])[0]
    selected={first,last,low,high}
    if worst:selected.add(worst[0])
    if alerts:selected.update((min(alerts),max(alerts)))
    def spread(indices,n):
        if n<=0:return
        if len(indices)<=n:selected.update(indices)
        else:selected.update(indices[round(k*(len(indices)-1)/max(1,n-1))] for k in range(n))
    if len(centres)>limit:
        spread(sorted(alerts-selected),limit//3)
        spread(range(len(centres)),limit-len(selected))
    else:
        selected.update(range(len(centres)))
    return dict(points=[centres[i] for i in sorted(selected)],low=low,high=high,
                ground=bool(card['ground_checked']),sides=counts,unknown=unknown,
                flagged=len(alerts),worst=worst,stations=len(centres),triangles=card['triangles'])


def road_outline(engine,args):
    import gzip,io,zlib
    import sync_roads as roads
    query=args.get('road_outline')
    work=engine.work
    changed='道路或工作区有变化，请刷新项目概况。'
    need(set(args)=={'road_outline'} and type(query) is dict and
         set(query)=={'project','name','sha256','workspace_id'} and
         all(type(x) is str and 0<len(x)<=255 for x in query.values()) and
         re.fullmatch('[0-9a-f]{64}',query['sha256']) and query['workspace_id']==workspace_id(work),changed)
    h=engine.home()
    group=next((g for g in h['projects'] if g['name']==query['project']),None)
    need(work==engine.work and h.get('workspace_id')==query['workspace_id'] and group and
         query['name'] in group['roads'] and 'road' not in group.get('tabs',{}).get('hide',[]) and
         any(r['name']==query['name'] and r['sha256']==query['sha256'] for r in h['roads']),changed)
    # A preview must not replace the bytes used by an in-flight 3D model request.
    reader=roads.Road()
    card=reader.open(work,query['name'],query['sha256'])['info']
    cap=32*1024**2
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(reader.data)) as f:raw=f.read(cap+1)
        need(len(raw)<=cap,'路线预览数据较大，请直接查看道路模型。')
        summary=_plan_summary(json.loads(raw),card)
    except (EOFError,OSError,zlib.error,UnicodeError,json.JSONDecodeError,RecursionError):
        raise ValueError('读取道路预览失败，请核对道路文件。') from None
    need(work==engine.work,changed)
    return dict(**query,**summary)


def request(engine, args):
    if 'road_outline' in args:return road_outline(engine,args)
    if 'position' in args:return _save_spot(engine,args)
    if 'theme' in args:
        need(set(args) == {'theme', 'workspace_id'} and
             args['workspace_id'] == workspace_id(engine.work) and
             args['theme'] in ('light', 'dark'), '主题或工作区已变更，请刷新后重试。')
        base = location(engine.work)
        return _write(S.local(base.parent / 'Theme' / base.name), {'theme': args['theme']}, limit=256)
    if 'stage_locate' in args:
        import project_shelf
        return project_shelf.stage_locate(engine, args)
    if 'stage_preview' in args:
        import project_shelf
        return project_shelf.stage_preview(engine, args)
    if 'atlas' in args:return project_atlas(engine,args)
    if 'project_bar' in args:return save_project_bar(engine,args)
    if 'outline' in args:return project_outline(engine,args)
    if 'appearance_part' in args:
        from desk_style_parts import receive
        return receive(engine,args)
    if 'appearance' in args:
        from desk_appearance import appearance
        return appearance(engine,args)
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
                return _with_spot(path,record)
        except (ValueError, UnicodeError):
            pass
        return {}
    view = args.get('view')
    need(set(args)=={'view'} and valid(view), '工作台页面信息无效。')
    data=engine.home()
    group = next((g for g in data['projects'] if g['name']==view['project']), None)
    need(group is not None, '项目已变化，请刷新项目列表。')
    page, item = view['page'], view['item']
    choices = (group['roads'] if page=='road' else group['sessions'] if
               page=='mine' or (page=='full' and group['view']=='session') else [])
    if page=='network' and item:
        choices=[s['session'] for s in data['sessions'] if s['session'] in group['sessions'] and s.get('kind')=='network']
        need(item in choices,'所选通风方案不属于此项目。')
    if group.get('modelStages') and (page=='full' or page.startswith('m-')):
        choices=group['modelStages'] if item else []
    if page=='report' and item and 'report' not in group.get('tabs',{}).get('hide',[]):
        choices=[s['name'] for s in group.get('reportStages',()) if s.get('brief',{}).get('key')==s['key']]
    need(item in choices if choices else not item, '所选成果不属于此项目。')
    record = dict(stamp=uuid.uuid4().hex, view=view)
    return _write(path,record)


def _write(path,record,*,limit=8192):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        S.file(path,limit)
    # Readers always see a complete choice. Windows can briefly hold a read handle.
    # Keep the sibling shorter than the hashed destination on Windows.
    temp = path.parent / ('nav-'+uuid.uuid4().hex+'.tmp')
    created = False
    try:
        with temp.open('x', encoding='utf8', newline='\n') as handle:
            created = True
            json.dump(record, handle, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            handle.flush()
            os.fsync(handle.fileno())
        for retry in range(5):
            try:
                os.replace(temp,path)
                created = False
                return record
            except PermissionError:
                if retry==4:
                    raise
                time.sleep(.015)
    finally:
        if created:
            temp.unlink(missing_ok=True)
