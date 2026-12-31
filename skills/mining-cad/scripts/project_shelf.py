"""Shared workspace navigation over separately verified project formats."""
from pathlib import Path
from collections import Counter, defaultdict
import csv
from io import StringIO
import hashlib, os, tempfile, json, re, time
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


def _project_groups(work, home, groups, reports, explicit, assigned):
    """Apply verified local project membership, leaving original records intact.

    The registry is optional. Only exact teaching sources may share a tab.
    Neither a prefix nor a similar filename is a reason to merge two projects.
    """
    claims=Counter()
    try:
        registry=S.local(L.folder(work)/'工作台导出'/'项目归属'/'项目分组.json')
        if not os.path.lexists(registry):return claims
        profile=L.data(registry,128*1024)
        need(profile.get('schema')=='desk-project-groups/1' and
             isinstance(profile.get('projects'),list) and len(profile['projects'])<=64,'项目分组格式无效。')
    except ERR:
        return
    sessions={x['session']:x for x in home['sessions']}
    raw=dict(groups)
    taken=set()
    for request in profile['projects']:
        try:
            # Even stale explicit pins must not silently acquire a different owner.
            if isinstance(request.get('reports'),list):
                claims.update(pin['project'].casefold() for pin in request['reports']
                              if isinstance(pin,dict) and isinstance(pin.get('project'),str))
            label=single(request['name'])
            key=label.casefold()
            claims[key]+=1
            # An explicit new assignment to an existing group may share its tab.
            # Never capture an unrelated same-name session, folder or report.
            prior=raw.get(key)
            need((key not in groups or (prior and prior is groups[key] and
                  not prior['report'] and not prior['created'] and prior['view'] in ('','session') and
                  all((label,'mine',s) in explicit for s in prior['sessions']) and
                  all((label,'road',s) in explicit for s in prior['roads']))) and
                 key not in taken and label!=CLOUD and not os.path.lexists(collection(work)/label),
                 '项目名称已占用。')
            points=request['reports']
            routes=request['sessions']
            need(type(points) is list and type(routes) is list and
                 0<len(points)+len(routes)<=128,'请核对报告和会话归属。')
            assigned.update(x['session'] for x in routes if isinstance(x,dict) and isinstance(x.get('session'),str))
            members=[]
            stages=[]
            choices=[]
            for pin in points:
                name=single(pin['project'])
                item=raw.get(name.casefold())
                record=reports.get(name)
                if not (item and record and record['teaching'] is True and
                        record['baseline_sha256']==pin['baseline_sha256'] and
                        not item['roads'] and item['view'] in ('','bundle','session') and
                        all(sessions[s]['teaching'] for s in item['sessions'])):
                    continue
                stages.append(dict(name=name,key=record['key'],model=item['view']=='bundle',
                                   stamp=item.get('modelStamp','')))
                members.append(item)
            for pin in routes:
                sid=single(pin['session'])
                item=raw.get(sid.casefold())
                s=sessions.get(sid)
                if not (s and s['teaching'] and not s.get('example') and
                        s['source_sha256']==pin['source_sha256'] and item and
                        item['sessions']==[sid] and not item['roads'] and
                        not item['report'] and not item['created'] and item['view']=='session'):
                    continue
                members.append(item)
            keys={g['name'].casefold() for g in members}
            need(keys and key not in keys and len(keys)==len(members) and not (keys & taken) and
                 all(groups.get(k) is raw[k] for k in keys),'已有其他归属。')
            # An unverified or absent member stays separate. Never relabel a field project.
            sources=[g for g in members if g['view']=='bundle']
            primary=(sources or members)[0]
            group=dict(primary)
            for entry in members:
                choices.extend(entry['sessions'])
            if prior:choices.extend(prior['sessions'])
            need(len(set(choices))==len(choices),'会话重复。')
            group.update(name=label,sessions=choices,report=bool(stages),roads=prior['roads'] if prior else [],
                         members=[g['name'] for g in members],reportStages=stages,
                         modelStages=[g['name'] for g in sources],
                         baseProject=primary['name'],created=any(g['created']for g in members))
            if sources:group['view']='bundle'
            elif choices:group['view']='session'
            else:group['view']=''
            group['tabs']=NAV.preferences(work,label) or primary.get('tabs',{})
            for member in keys:groups.pop(member)
            taken.update(keys)
            taken.add(key)
            groups[key]=group
        except ERR:
            continue
    # These links display an existing model only after a user clicks on it.
    try:
        jump=profile['quick']
        sid=single(jump['session'])
        ref=sessions[sid]
        axis=jump['airway']
        if (ref.get('example')=='yunxiu_air' and ref.get('teaching') and
            ref['source_sha256']==jump['source_sha256'] and type(axis) is int and 1<=axis<=238 and
            sid in groups[CLOUD.casefold()]['sessions']):
            groups[CLOUD.casefold()]['quick']=dict(session=sid,airway=axis)
    except ERR:pass
    return claims


def _stage_inputs(work,h):
    """Verify the two sealed inventories only. Never open paths taken from input rows."""
    from scene_evidence import _verified
    import project_inputs as inputs
    invalid='报告续建资料不符。'
    root=S.local(L.folder(work)/single(h['project']))
    base=_verified(root/'移交基线.json',h['baseline_sha256'],8*1024**2)
    need(base['schema']=='3dmine-handoff/1' and type(base['teaching']) is bool and
         base['teaching'] is h['teaching'] and base['status'] in ('study','blocked','partial') and
         (base['status']=='study')==(h['stage']!='needs_inputs'),invalid)
    files=base['files']
    entry=files[inputs.CONFIG]
    size=entry['bytes']
    need(type(size) is int and 0<size<=8*1024**2 and re.fullmatch(L.HASH,entry['sha256']) and
         S.file(root/inputs.CONFIG,size).stat().st_size==size,invalid)
    doc=_verified(root/inputs.CONFIG,entry['sha256'],size)
    need(doc['schema']==inputs.SCHEMA and type(doc['basic']) is type(doc['combined']) is bool and
         type(doc['grade']) is str and doc['grade'].strip() and type(doc['files']) is list,invalid)
    names=set()
    roles=defaultdict(list)
    for row in doc['files']:
        name=row['name']
        role=row['role']
        need(role in inputs.ROLES and (role in inputs.MANY or role not in roles) and
             L.api().relative(name,single=True).name==name and name.casefold() not in names and
             type(row['bytes']) is int and row['bytes']>0 and re.fullmatch(L.HASH,row['sha256']) and
             files['资料/'+name]==dict(bytes=row['bytes'],sha256=row['sha256']),invalid)
        names.add(name.casefold())
        roles[role].append(S.M.digest(row))
    need('report' in roles and not ('road' in roles and 'drifts' in roles) and
         sum(k.startswith('资料/') for k in files)==len(names),invalid)
    return (doc['basic'],doc['combined'],doc['grade']),dict(roles),len(names)


def _stage_session(work,h,child,sessions,session_counts,assigned):
    """A session carried into another tab must be the original report batch's own copy."""
    from scene_evidence import _verified
    invalid='续建会话来源不符。'
    sid=h.get('session')
    need(child['sessions']==([sid] if sid else []) and bool(sid)==(h['reached']=='session') and
         bool(h.get('batch'))==(h['reached']!='project'),invalid)
    if not sid:return
    row=sessions[sid]
    pin=h['batch_sha256']
    need(session_counts[sid]==1 and sid not in assigned and not os.path.lexists(linkpath(work,'mine',sid))
         and row['kind']=='report' and row['teaching'] is h['teaching'] and not row.get('example') and
         row['source_sha256']==pin and re.fullmatch(L.HASH,pin) and h['stage']=='native_ready' and
         h.get('native_sha256'),invalid)
    meta=_verified(L._dest(work,h['batch'])/L.MANIFEST,pin,16*1024**2)
    need(meta['schema']==L.VERSION and meta['operation']=='shared_from_report' and meta['scene']=='drifts' and
         meta['teaching'] is h['teaching'] and all(meta[k]==h[k] for k in
         ('batch','project','baseline_sha256','native_sha256')),invalid)
    root=S.directory(work,S.ROOT,sid)
    head=S._record(root)
    S.receipt(root,head,1)
    _,source=S.source(root,head)
    need(head['history'][0]['source']=='open' and head['history'][0]['sha256']==h['revision'] and
         head['history'][-1]['sha256']==row['revision'] and 'forked_from' not in source and
         head['source']==source['source']==h['batch'] and head['source_sha256']==source['pin']==pin and
         source['kind']=='report' and source['teaching'] is h['teaching'],invalid)


def _report_continuations(work,home,groups,reports,report_counts,session_counts,claims,assigned):
    """Follow complete, unambiguous previous chains outwards from existing report owners."""
    if claims is None or not any(h.get('previous') for h in reports.values()):return
    bar=NAV.project_bar(work,groups.values())
    if bar.get('invalid'):return
    reserved={n.casefold() for n in bar['pinned']+bar['hidden']}
    sessions={s['session']:s for s in home['sessions']}
    counts=Counter()
    for n,c in report_counts.items():counts[n.casefold()]+=c
    children=defaultdict(list)
    for name,h in reports.items():
        parent=h.get('previous')
        if type(parent) is str and parent in reports and counts[name.casefold()]==1 and (
            h.get('prior_sha256')==reports[parent]['baseline_sha256'] and
            h['teaching'] is reports[parent]['teaching']):
            children[parent].append(name)
    owners={}
    for g in groups.values():
        if not g['report'] or g['view'] not in ('','bundle','session'):continue
        for stage in g.get('reportStages',[g]):
            name=stage['name']
            key=name.casefold()
            if counts[key]==1 and claims[key]==(0 if stage is g else 1):owners[name]=g
    # A malformed or cyclic chain has no verified root. Each accepted edge must
    # strictly increase the file count, preserving the order within every role.
    queue=[(owners[n],n,None) for n,h in reports.items() if n in owners and n in children and
           h.get('previous') is None and h.get('prior_sha256') in (None,h['baseline_sha256'])]
    for target,parent,inputs in queue:
        try:
            options,roles,count=inputs or _stage_inputs(work,reports[parent])
        except ERR:continue
        for name in sorted(children[parent]):
            key=name.casefold()
            child=owners.get(name)
            if child is None:continue
            h=reports[name]
            try:
                data=_stage_inputs(work,h)
                opts,rows,total=data
                if (opts!=options or total<=count or
                    any(rows.get(k,[])[:len(v)]!=v for k,v in roles.items())):continue
                # Continue through a pinned report inside its existing owner,
                # but never use a pin to bypass a broken or cyclic ancestry.
                if child.get('reportStages'):
                    if name in children:queue.append((child,name,data))
                    continue
                if (child is target or child['name']!=name or child['created'] or child['roads'] or
                    child.get('tabs') or child['view'] not in ('','session') or key in reserved or
                    os.path.lexists(collection(work)/name) or os.path.lexists(NAV.pref_location(work,name))):continue
                _stage_session(work,h,child,sessions,session_counts,assigned)
            except ERR:continue
            if 'reportStages' not in target:
                model=target['view']=='bundle'
                stage=dict(name=parent,key=reports[parent]['key'],model=model,stamp=target.get('modelStamp',''))
                target.update(members=[parent],baseProject=parent,modelStages=[parent] if model else [],
                              reportStages=[stage])
            target['reportStages'].append(dict(name=name,key=h['key'],model=False,stamp=''))
            target['members'].append(name)
            target['sessions'].extend(child['sessions'])
            if target['sessions'] and not target['view']:target['view']='session'
            del groups[key]
            if name in children:queue.append((target,name,data))


def _branch_members(work, home, groups, candidates, assigned):
    """A branch follows its receiving session, never a similarly named model.

    Verify the original fork and the exact referenced parent revision. A newer
    parent is fine. An existing explicit assignment or independent project wins.
    This is a view over the catalog, not a repair of any project on disk.
    """
    sessions={s['session']:s for s in home['sessions']}
    owned={s:g for g in groups.values() for s in g['sessions']}
    links={}
    verified={}
    def source(name):
        if name not in verified:
            entry=sessions[name]
            root=S.directory(work,S.ROOT,single(name))
            head=S._record(root)
            need(head['history'][-1]['sha256']==entry['revision'] and
                 head['source_sha256']==entry['source_sha256'],'方案索引已变化。')
            _,base=S.source(root,head)
            need(base['pin']==entry['source_sha256'] and head['source']==base['source'] and
                 base['kind']==entry['kind'] and
                 base['teaching'] is entry['teaching'],'来源标识不一致。')
            # Keep a compact identity, not a copy of the entire model, for this pass.
            verified[name]=(root,head,base.get('forked_from'),base.get('report_air',{}).get('origin'))
        return verified[name]
    for name,entry in sessions.items():
        if candidates is not None and name not in candidates:continue
        try:
            child=owned.get(name)
            if (not child or child['name']!=name or child['sessions']!=[name] or child.get('members') or
                child['created'] or child['report'] or child['roads'] or child['view']!='session' or
                name in assigned or os.path.lexists(linkpath(work,'mine',name)) or
                os.path.lexists(collection(work)/name)):continue
            root,h,origin,air=source(name)
            if not origin or h['history'][0]['source']!='fork':continue
            _,sealed=S.receipt(root,h,1)
            if sealed['entry'].get('forked_from')!=origin:continue
            parent=single(origin['session'])
            if parent==name or parent not in owned:continue
            row=sessions[parent]
            if row['teaching'] is not entry['teaching']:continue
            p,head,_,_=source(parent)
            S.receipt(p,head,origin['no'])
            if head['history'][origin['no']-1]['sha256']!=origin['revision']:continue
            # A new layout or report-derived network has a new source digest.
            # Require its own explicit cross-reference in addition to the fork.
            if entry['source_sha256']!=row['source_sha256']:
                if row['kind']!='report':continue
                ref=entry.get('layout_origin') if entry['kind']=='report' else air
                expected=dict(session=parent,revision=origin['revision'],no=origin['no'],source_sha256=row['source_sha256'])
                if ref!=expected:continue
            elif row['kind']!=entry['kind']:continue
            links[name]=parent
        except ERR:continue
    for name in links:
        parent=name
        seen=set()
        while parent in links and parent not in seen:
            seen.add(parent)
            parent=links[parent]
        if parent in seen:continue
        target=owned[parent]
        if target is owned[name]:continue
        target['sessions'].append(name)
        del groups[name.casefold()]


def catalog(work,home,*,forks=None,report_preview=False):
    groups={}; sessionmap={}; batchmap={}; reports={}; explicit=set()
    report_counts=Counter(); session_counts=Counter(); report_links={}; briefs={}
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
                    # Display metadata only. It grants no editing or clean-up privileges.
                    if entry.get('created') and (base/'教学示例.json').is_file():
                        marker=L.data(S.file(base/'教学示例.json',4096),4096)
                        if (isinstance(marker,dict) and marker.get('fictional') is True and
                            marker==dict(schema='desk-teaching/1',name=path.name,kind='pit',fictional=True)
                            and any(m['id']=='pit' and m['count'] for m in entry.get('modules',[]))):
                            entry['lesson']='pit'
            except ERR:continue
    try:
        import desk_studies as studies
        shelf=studies.chain.shelf(work)
        for ref in sorted(shelf.glob('*.json'),reverse=True) if shelf.is_dir() else ():
            try:
                h=studies.record(work,ref.name)
                g=group(h['project'])
                g['report']=True
                stamp=S.M.digest(h)
                if h['project'] not in reports:
                    reports[h['project']]=dict(h,key=ref.name)
                    briefs[h['project']]=dict(key=ref.name,stamp=stamp,stage=h['stage'],
                                              reached=h['reached'],teaching=h['teaching'])
                    if h['stage']=='native_ready' and h.get('native_sha256'):
                        briefs[h['project']]['native']=True
                report_counts[h['project']]+=1
                if h.get('session'):
                    sessionmap.setdefault(h['session'],g['name'])
                    session_counts[h['session']]+=1
                    report_links[h['project']]=dict(key=ref.name,sha256=stamp)
                if h.get('batch_sha256'):batchmap[h['batch_sha256']]=g['name']
            except ERR:continue
    except ERR:pass
    def owner(kind,name,ident):
        try:
            path=linkpath(work,kind,name)
            if path.is_file():
                row=L.data(path,4096)
                if (row['kind'],row['name'],row['pin'])==(kind,name,ident):
                    label=single(row['project'])
                    explicit.add((label,kind,name))
                    return label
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
    assigned=set()
    claims=_project_groups(work,home,groups,reports,explicit,assigned)
    _report_continuations(work,home,groups,reports,report_counts,session_counts,claims,assigned)
    # A stage preview needs the same report ownership, visibility and model pins.
    # Branch adoption runs only after that ownership is final and can only move
    # session-only children. Never expose the reduced catalog to editing tools.
    if not report_preview:_branch_members(work,home,groups,forks,assigned)
    # Add briefs only after grouping so the primary stage cannot leak into its parent.
    for g in groups.values():
        if not g['report']:continue
        for stage in g.get('reportStages',[g]):
            n=stage['name']
            if n in briefs:stage['brief']=briefs[n]
            # Only unambiguous entries may link a model to its editable session.
            if n not in report_links or report_counts[n]!=1:continue
            sid=reports[n]['session']
            if session_counts[sid]==1 and sid in g['sessions']:
                if g['view']=='bundle' and stage.get('model',True):
                    stage['reportLink']=report_links[n]
                elif stage.get('brief',{}).get('native'):
                    stage['snapshotLink']=report_links[n]
    if report_preview:return [g for g in groups.values() if g['report']]
    if any(g.get('members') or g.get('quick') for g in groups.values()):
        def order(g):
            rank=0 if g.get('reportStages') else 1 if g.get('quick') else 2 if g.get('members') else 3
            return rank,not g['view'],g['name'].casefold()
        return sorted(groups.values(),key=order)
    return sorted(groups.values(),key=lambda g:(g['view']=='yunxiu',not g['view'],g['name'].casefold()))

def _publish_folder(tmp, target):
    # Brief Windows indexer or antivirus locks should not replay project creation.
    # Recheck the destination before each rename, including dangling links.
    delays = (0, .016, .032, .064, .128, .256)
    for attempt, delay in enumerate(delays):
        if delay:
            time.sleep(delay)
        need(not os.path.lexists(target), '项目名已占用。')
        try:
            tmp.rename(target)
            return
        except OSError as exc:
            if getattr(exc, 'winerror', None) not in (5, 32, 33) or attempt == len(delays) - 1:
                raise


def create(work,home,args):
    need(set(args)=={'name'},'请填写项目名称。')
    name=single(args['name'])
    need(name.casefold() not in {n.casefold() for p in home['projects'] for n in [p['name'],*p.get('members',[])]},'项目已存在或使用了内置项目名。')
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
        _publish_folder(tmp,target)
    return dict(name=name)

def road_target(work,home,name,owner,workspace_id):
    """Check the real catalog, including members hidden behind a combined tab."""
    name=single(name)
    need(workspace_id==home.get('workspace_id')==NAV.workspace_id(work),
         '工作区已切换，请重新打开道路导入窗口。')
    groups=home['projects']
    if owner is not None:
        owner=single(owner)
        matches=[g['name'] for g in groups if g['name'].casefold()==owner.casefold()]
        need(matches==[owner],'目标项目已变化，请刷新项目目录后重新导入。')
    key=name.casefold()
    for g in groups:
        if key==g['name'].casefold() and g['name']==owner:continue
        if any(key==n.casefold() for n in (g['name'],*g.get('members',()),*g.get('sessions',()))):
            raise L.LinkError('新成果名称与项目「'+g['name']+'」或其成员重名，请更换道路成果名称。')
    dest=S.directory(work,'道路三维',name)
    need((owner and owner.casefold()==key or not os.path.lexists(collection(work)/name)) and
         not any(r['name'].casefold()==key for r in home['roads']) and
         not os.path.lexists(dest) and not os.path.lexists(linkpath(work,'road',name)),
         '已有同名道路目录或项目归属记录，请更换道路成果名称。')


def road_owner(home,name,pin):
    """A name-only match can describe a different, concurrently published surface."""
    key=name.casefold()
    entries=[(r['name'],r['sha256']) for r in home['roads'] if r['name'].casefold()==key]
    owners=[(g['name'],n) for g in home['projects'] for n in g['roads'] if n.casefold()==key]
    need(entries==[(name,pin)] and len(owners)==1 and owners[0][1]==name,
         '无法核对道路摘要与唯一项目归属，请刷新项目目录。')
    return owners[0][0]


def independent_road(work,home,name):
    """A temporary name-only group is eligible for its first explicit link."""
    group=next((g for g in home['projects'] if g['name']==name),None)
    return bool(group and group['roads']==[name] and not group['sessions'] and not group.get('members')
                and not group['created'] and not group['report'] and not group['view']
                and not os.path.lexists(collection(work)/name))


def attach(work,home,args):
    need(set(args)=={'project','kind','name','pin'},'项目关联信息不完整。')
    name=single(args['name'])
    target=single(args['project'])
    kind=args['kind']
    need(kind in ('mine','road') and any(p['name']==target for p in home['projects']),'未找到目标项目。')
    mine=kind=='mine'
    bucket='sessions' if mine else 'roads'
    item=next((i for i in home[bucket] if i['session' if mine else 'name']==name),None)
    need(item and item['source_sha256' if mine else 'sha256']==args['pin'],'成果已变化，请刷新项目。')
    if mine:need(not item.get('teaching') and not item.get('example'),'教学会话单独显示。')
    if not mine:road_owner(home,name,args['pin'])
    prev=next((p for p in home['projects'] if name in p[bucket]),None)
    if prev and prev['name']==target:return {'ok':True}
    if mine:
        need(prev and prev['name']==name and not (prev['created'] or prev['view'] not in ('','session') or prev['report']),'该成果已归属其他项目。')
    else:
        need(independent_road(work,home,name),'道路成果已归属其他项目或与其重名，原归属未改变。')
    path=linkpath(work,kind,name)
    path.parent.mkdir(exist_ok=True,parents=True)
    need(not os.path.lexists(path),'该成果已有归属记录。')
    S.save(path,args)
    return dict(ok=True)



def _stage_pin(group,selection):
    stale='报告阶段或项目归属已变化，请刷新。'
    stage=next((s for s in group.get('reportStages',[group]) if s['name']==selection['stage']),None)
    need(stage and stage.get('brief',{}).get('stamp')==selection['stamp'],stale)
    key=stage['brief']['key']
    if stage is group:
        physical=group['view']=='bundle'
        model_stamp=group.get('modelStamp')
    else:
        need(stage['key']==key,stale)
        physical=(group['view']=='bundle' and stage['model'] is True and
                  stage['name'] in group.get('modelStages',()))
        model_stamp=stage.get('stamp')
    if not physical and stage['brief'].get('native'):
        physical=True
        model_stamp='native:'+stage['brief']['stamp']
    hidden=group.get('tabs',{}).get('hide',[])
    available=physical and type(model_stamp) is str and 0<len(model_stamp)<=128 and 'full' not in hidden
    return key,model_stamp,available


def _preview_stage(engine,work,body):
    changed='工作区已切换，请刷新报告建模。'
    need(engine.work==work and NAV.workspace_id(work)==body['workspace_id'],changed)
    home=engine.home(report_preview=True)
    need(engine.work==work and home['workspace_id']==body['workspace_id'],changed)
    group=next((g for g in home['projects'] if g['name']==body['project']),None)
    need(group and group['report'],'报告阶段或项目归属已变化，请刷新。')
    need('report' not in group.get('tabs',{}).get('hide',[]),'此项目已隐藏报告建模。')
    pin=_stage_pin(group,body)
    peer=None
    if 'peer' in body:
        # Resolve both sides in the same catalog. Never reopen the displayed model.
        peer=_stage_pin(group,body['peer'])
        _,stamp,available=peer
        need(body['peer']['modelStamp']==(stamp if available else ''),'对照阶段已更新，请刷新。')
    return home,pin,peer


def _review_title(title):
    # design_project also puts user-supplied case names and fields in this column.
    # Only fixed, generated labels are safe to echo, even from a sealed CSV.
    if title in ('方案及专项','核查','核查提示','运行提示','图册','Word 报告','原块质心','配套','道路','井巷',
                 '井巷接触','地形限制下切方','计量口径','补充线位与方案平距差','道路边界','平台切方','平台填方',
                 '与坑内切方重复','扣重后新增切方','几何目标','纳入计量体积','计量覆盖缺口','入选原矿','原矿品位',
                 '明确废石','排除量','回收矿量','混入量','采出混合矿','采出品位','等效年限','原计划生产期',
                 '扣投资后简化收支','能力约束试算','年运输能力','废石接纳空间余量'):
        return title
    if re.fullmatch(r'道路 · (纵坡|平面矿界|标高范围|用地边界)|配套与年表(混合矿|废石|排除量)未逐年对齐',title):
        return title
    if match:=re.fullmatch(r'原计划第 [0-9]{1,4} 年(运输|加工)',title):
        return '原计划年度'+match[1]
    if match:=re.fullmatch(r'.+ · (有缺口|不闭合|待核通路|待补)',title):
        return '配套工况 · '+match[1]
    return '详见复核任务表'


def _stage_review(work,body,key):
    """Check only the selected handoff inventory and its generated review table."""
    import desk_studies as studies
    import project_summary as summary
    from scene_evidence import _verified
    invalid='无法核对本阶段复核任务表。'
    try:
        h=studies.record(work,key)
        need(h['project']==body['stage'] and S.M.digest(h)==body['stamp'],invalid)
        root=S.local(L.folder(work)/single(h['project']))
        base=_verified(root/'移交基线.json',h['baseline_sha256'],8*1024**2)
        need(set(base)=={'schema','teaching','status','files'} and base['schema']=='3dmine-handoff/1' and
             type(base['teaching']) is bool and base['teaching'] is h['teaching'] and
             base['status'] in ('study','blocked','partial') and
             (base['status']=='study')==(h['stage']!='needs_inputs'),invalid)
        entry=base['files']['复核任务.csv']
        size=entry['bytes']
        need(set(entry)=={'bytes','sha256'} and type(size) is int and 0<size<=1024**2 and
             re.fullmatch(L.HASH,entry['sha256']),invalid)
        with S.file(root/'复核任务.csv',size).open('rb') as stream:
            raw=stream.read(size+1)
        need(len(raw)==size and L.match(hashlib.sha256(raw).hexdigest(),entry['sha256']),invalid)
        rows=csv.reader(StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
        need(next(rows,None)==list(summary.COLUMNS),invalid)
        tasks=urgent=0
        items=[]
        for row in rows:
            need(tasks<4096 and len(row)==len(summary.COLUMNS) and
                 all(len(cell)<=4096 and '\0' not in cell for cell in row),invalid)
            kind,title=row[:2]
            need(kind in summary.ORDER and title.strip() and len(title)<=512 and title.isprintable()
                 and row[6]==summary.FOLLOW[kind],invalid)
            # Same priority definition as native_flow.evidence. Preserve file order within priority.
            priority=summary.ORDER[kind]<4
            if len(items)<2 or (priority and urgent<2):
                item=dict(kind=kind,title=_review_title(title),urgent=priority)
                items.insert(urgent if priority else len(items),item)
                del items[2:]
            tasks+=1
            urgent+=priority
        return dict(tasks=tasks,urgent=urgent,items=items)
    except ERR+(csv.Error,):
        return None


def _edition_pin(work,home,answer,key):
    """Only follow the selected report's unique link, never another session in the group."""
    import desk_studies as studies
    owner,=[g for g in home['projects'] if g['name']==answer['project']]
    stage,=[s for s in owner.get('reportStages',[owner]) if s['name']==answer['stage']]
    link=stage.get('snapshotLink' if answer['modelStamp'].startswith('native:') else 'reportLink')
    if (link!=dict(key=key,sha256=answer['stamp']) or
        {'mine','plans','history','report','full'}.intersection(owner.get('tabs',{}).get('hide',()))):
        return
    h=studies.record(work,key)
    sid=single(h['session'])
    row,=[s for s in home['sessions'] if s['session']==sid]
    if not (type(row['no']) is int and row['no']>=2 and owner['sessions'].count(sid)==1 and
            h['project']==answer['stage'] and h['stage']=='native_ready' and h['reached']=='session' and
            h['native_sha256'] and h['batch_sha256'] and h['revision'] and S.M.digest(h)==answer['stamp'] and
            row['kind']=='report' and not row.get('example') and row['teaching'] is h['teaching'] and
            row['source_sha256']==h['batch_sha256'] and row['revision']!=h['revision']):return
    bar=NAV.project_bar(work,home['projects'])
    if bar.get('invalid') or owner['name'] in bar['hidden'] or os.path.lexists(linkpath(work,'mine',sid)):return
    return h,dict(session=sid,revision=row['revision'],first=h['revision'],no=row['no'])


def _edition_source(work,h,edition,native):
    """Validate the sealed endpoints and intervening receipts without mapping geometry."""
    root=S.directory(work,S.ROOT,edition['session'])
    head=S._record(root)
    history=head['history']
    if not (len(history)==edition['no'] and history[-1]['sha256']==edition['revision'] and
            history[0]['source']=='open' and history[0]['sha256']==edition['first'] and
            head['source']==h['batch'] and head['source_sha256']==h['batch_sha256'] and
            not os.path.lexists(root/S.MARK) and S.scan(root,head)==head['copies']):return
    _,basis=S.source(root,head)
    if not (basis['kind']=='report' and basis['teaching'] is h['teaching'] and 'forked_from' not in basis and
            basis['source']==h['batch'] and basis['pin']==h['batch_sha256']):return
    for no in range(2,len(history)):S.receipt(root,head,no)
    for no in (1,len(history)):
        _,doc=S.version(root,head,no)
        if not (doc['source_kind']=='report_drifts' and doc['kind']=='report' and
                doc['teaching'] is h['teaching'] and (no!=1 or doc['spec']==basis['spec'])):return
    # The native preview has just verified this exact baseline and H package.
    # For an installed bundle these checks still have to run with the batch inventory.
    folder,meta,pin=L._verified(work,h['batch'],h['batch_sha256'],kind='shared',verify_source=not native)
    if not (pin==h['batch_sha256'] and meta['operation']=='shared_from_report' and meta['scene']=='drifts' and
            all(meta[k]==h[k] for k in ('project','batch','teaching','baseline_sha256','native_sha256'))):return
    if not native:
        # A valid report link alone does not establish the identity of a separately installed bundle.
        bundle=collection(work)/h['project']/'3DMine'
        for name in ('manifest.json','geometry.3dp','geometry.3ds','geometry.3dm'):
            if L.sha(S.file(bundle/name))!=meta['files']['shared/mine/'+name]['sha256']:return
    return root,head,folder


def stage_preview(engine,args):
    """Resolve a report stage twice, returning only bounded physical geometry."""
    invalid='报告阶段预览参数无效。'
    need(type(args) is dict and set(args)=={'stage_preview'},invalid)
    body=args['stage_preview']
    fields={'workspace_id','project','stage','stamp'}
    need(type(body) is dict and set(body) in (fields,fields|{'peer'}) and
         all(type(body[k]) is str and re.fullmatch('[0-9a-f]{64}',body[k])
             for k in ('workspace_id','stamp')),invalid)
    single(body['project'])
    name=single(body['stage'])
    if 'peer' in body:
        peer=body['peer']
        need(type(peer) is dict and set(peer)=={'stage','stamp','modelStamp'} and
             type(peer['stamp']) is str and re.fullmatch('[0-9a-f]{64}',peer['stamp']) and
             type(peer['modelStamp']) is str and len(peer['modelStamp'])<=128 and
             single(peer['stage']).casefold()!=name.casefold(),invalid)
    work=engine.work
    home,pin,peer_pin=_preview_stage(engine,work,body)
    key,model_stamp,available=pin
    answer=dict(body,modelStamp=model_stamp if available else '',model=None,review=_stage_review(work,body,key))
    if available:
        native=model_stamp.startswith('native:')
        try:
            if native:
                import desk_studies as studies
                record=studies.record(work,key)
                need(record['project']==name and S.M.digest(record)==body['stamp'],invalid)
                data=studies._model(work,name,record['baseline_sha256'],record['native_sha256'],
                                    'overview',preview=True)
            else:
                data=model(work,home,dict(project=name,session=None),preview=True)
            layers=[{k:row[k] for k in ('layer','color','module','paths','solids') if row.get(k) is not None}
                    for row in data['layers']]
            answer['model']=dict(layers=layers,points=data['points'],lines=data['lines'],meshes=data['meshes'])
            if native:answer['model']['native']=True
            # Match the desktop codec without allocating an unbounded JSON string.
            budget=1024**2
            codec=json.JSONEncoder(ensure_ascii=False,allow_nan=False,separators=(',',':'))
            for chunk in codec.iterencode(answer):
                budget-=len(chunk.encode('utf8'))
                if budget<0:
                    answer.update(model=None,oversized=True)
                    break
        except ERR+(ArithmeticError,):
            if not native:raise ValueError('无法核对该阶段的全矿模型，请刷新。') from None
            # Never fall back to an unrelated session or another stage's geometry.
            answer.update(model=None,unavailable=True)
    verified=None
    if 'peer' not in body and answer['model'] and answer['model']['layers']:
        try:
            candidate=_edition_pin(work,home,answer,key)
            if candidate:
                h,edition=candidate
                # Keep the existing transport limit. An optional link must never displace a model.
                if len(codec.encode(dict(edition=edition)).encode('utf8'))-1<=budget:
                    verified=_edition_source(work,h,edition,native)
        except ERR+(ArithmeticError,):pass
    final,current,current_peer=_preview_stage(engine,work,body)
    need(current==pin and current_peer==peer_pin,'阶段模型已更新，请刷新。')
    if verified:
        root,head,folder=verified
        try:
            if (_edition_pin(work,final,answer,key)==candidate and
                L.sha(S.file(folder/L.MANIFEST,16*1024**2))==h['batch_sha256'] and
                S.scan(root,head)==head['copies'] and not os.path.lexists(root/S.MARK) and
                S._record(root)==head and engine.work==work):
                answer['edition']=edition
        except ERR+(ArithmeticError,):pass
    return answer


def _same_overview(row,original):
    """Overview exports tag closed section rings, while drifts repeats their first point."""
    if row['solids']!=original['solids']:return False
    if row['paths']==original['paths']:return True
    if not re.fullmatch(r'UG_CUT_\d+',original['layer']) or not row['paths']:return False
    if len(row['paths'])!=len(original['paths']):return False
    for (closed,path),(flag,other) in zip(row['paths'],original['paths']):
        if not (closed is True and flag is False and path==other and len(path)>=4 and path[0]==path[-1]):
            return False
    return True


def _locate_context(engine,work,body):
    stale='报告阶段或所属工作副本已变化，请刷新。'
    home,pin,_=_preview_stage(engine,work,body)
    key,stamp,visible=pin
    need(visible and stamp==body['modelStamp'],stale)
    owner=next(g for g in home['projects'] if g['name']==body['project'])
    stage=next(s for s in owner.get('reportStages',[owner]) if s['name']==body['stage'])
    link=stage.get('snapshotLink' if stamp.startswith('native:') else 'reportLink')
    need('mine' not in owner.get('tabs',{}).get('hide',[]) and
         link==dict(key=key,sha256=body['stamp']),stale)
    return home,owner,key


def stage_locate(engine,args):
    """A pick in a read-only snapshot can only navigate to its verified original."""
    invalid='请重新选择报告阶段和巷道图层。'
    need(type(args) is dict and set(args)=={'stage_locate'},invalid)
    b=args['stage_locate']
    need(type(b) is dict and set(b)=={'workspace_id','project','stage','stamp','modelStamp','layer'}
         and all(type(x) is str for x in b.values())
         and all(re.fullmatch('[0-9a-f]{64}',b[k]) for k in ('workspace_id','stamp'))
         and 0<len(b['layer'])<=256 and 0<len(b['modelStamp'])<=128,invalid)
    single(b['project'])
    name=single(b['stage'])
    work=engine.work
    failed='未核对到同源的首版巷道副本。请检查阶段、版本、归属和待处理的保存。'
    try:
        import desk_studies as studies
        home,owner,key=_locate_context(engine,work,b)
        code=b['layer']
        native=b['modelStamp'].startswith('native:')
        if native:
            h=studies.record(work,key)
            need(h['project']==name and S.M.digest(h)==b['stamp'],failed)
            scene=studies._model(work,name,h['baseline_sha256'],h['native_sha256'],'overview',preview=True)
            chosen,=[r for r in scene['layers'] if r['layer']==code]
            need(chosen['scene']=='overview',failed)
            if code.startswith('U_UG_'):code=code[2:]
            base=L.folder(work)/name
            result=_standard_model(S.local(L.native_project._target(base)/'drifts'),'')
            _report_layers(work,owner,base,result,native_only=True)
        else:
            result=model(work,home,dict(project=name,session=None))
        match,=[r for r in result['layers'] if r['layer']==code]
        ids=match['airwayIds']
        need(0<len(ids)<=250 and match['displayGroup'] in ('巷道中心线','巷道断面','巷道实体') and
             (not native or _same_overview(chosen,match)),failed)
        sid,revision=result['sessionName'],result['sessionRevision']
        final,group,again=_locate_context(engine,work,b)
        need(sid in group['sessions'] and again==key and any(
             row['session']==sid and row['revision']==revision for row in final['sessions']),failed)
        root=S.directory(work,S.ROOT,sid)
        head=S._record(root)
        need(len(head['history'])==1 and head['history'][0]['sha256']==revision and
             S.scan(root,head)==head['copies'] and not os.path.lexists(root/S.MARK) and
             engine.work==work and S.M.digest(studies.record(work,key))==b['stamp'],failed)
        return dict(b,sourceLayer=code,displayGroup=match['displayGroup'],airwayIds=ids,
                    sessionName=sid,sessionRevision=revision)
    except ERR+(ArithmeticError,StopIteration):
        raise ValueError(failed) from None


def model(work,home,args,*,preview=False):
    """Read a fixed project bundle or verified immutable session, never supplied paths."""
    need(set(args) in ({'project','session'},{'project','session','module'}),'全矿模型参数无效。')
    mid=args.get('module')
    need(mid is None or (type(mid) is str and mid in PM.NAMES),'模块名称无效。')
    n=single(args['project'])
    g=next((g for g in home['projects'] if g['name']==n),None)
    owner=g
    # A stage may address only a verified physical model owned by this project.
    if g is None:
        parent=next((p for p in home['projects'] if n in p.get('modelStages',())),None)
        if parent:
            owner=parent
            g=dict(name=n,view='bundle',created=True)
            PM.overview(S.local(collection(work)/n),g)
    elif g.get('modelStages'):
        n=g['baseProject']
    need(g and g['view'] in ('bundle','session'),'当前项目没有可读取的全矿数据。')
    need(not preview or g['view']=='bundle','仅支持全矿模型预览。')
    need(mid is None or (g['view']=='bundle' and g.get('modules')),'此成果只支持全矿浏览。')
    selection=args['session']
    if g['view']=='session':
        need(selection in g['sessions'],'井巷数据归属已变化。')
        ref=S.status(work,selection,verify=True,include=True)
        folder=S.local(Path(ref['folder'])/'shared'/'mine')
        version=selection+' · 第 '+str(ref['no'])+' 版'
        result=_standard_model(folder,version)
        result['sessionRevision']=ref['revision']
        _session_layers(result['layers'],ref.get('model'),ref.get('kind')=='report')
        return result
    else:
        need(selection is None,'全矿项目无需指定会话。')
        base=S.local(collection(work)/n)
        need(not g.get('moduleError'),g.get('moduleError','请核对项目模块。'))
        if g.get('modules'):
            result=PM.combined(base,g,_standard_model,mid)
        else:
            result=_standard_model(S.local(base/'3DMine'),n+' · 3DMine')
        if not preview and mid is None and owner.get('report'):
            try:_report_layers(work,owner,base,result)
            except ERR+(ArithmeticError,):pass  # A failed link must not block a valid overview.
        return result

def _report_layers(work,owner,base,result,*,native_only=False):
    """Only the report's original, clean session can edit its physical drift layers."""
    import desk_studies as studies
    stage,=[s for s in owner.get('reportStages',[owner]) if s['name']==base.name]
    link=stage.get('snapshotLink' if native_only else 'reportLink')
    if not link:return
    h=studies.record(work,link['key'])
    sid=single(h['session'])
    if not (stage.get('key',link['key'])==link['key'] and S.M.digest(h)==link['sha256'] and
            h['project']==base.name and h['stage']=='native_ready' and h['reached']=='session' and
            h['native_sha256'] and h['batch_sha256'] and h['revision'] and sid in owner['sessions']):return
    folder,meta,pin=L._verified(work,h['batch'],h['batch_sha256'],kind='shared')
    if not (pin==h['batch_sha256'] and meta['operation']=='shared_from_report' and meta['scene']=='drifts'
            and all(meta[k]==h[k] for k in ('project','teaching','baseline_sha256','native_sha256'))):return
    # _verified rechecks the report and the original H package. This overview must
    # contain that exact drifts scene, not a replacement module or a later export.
    native=L.native_project._target(L.folder(work)/base.name)/'drifts'
    for name in ('manifest.json','geometry.3dp','geometry.3ds','geometry.3dm'):
        expected=meta['files']['shared/mine/'+name]['sha256']
        targets=(native,) if native_only else (base/'3DMine',native)
        if any(L.sha(S.file(d/name))!=expected for d in targets):return
    ref=S.status(work,sid,verify=True,include=True)
    if not (ref['session']==sid and ref['state']=='clean' and not ref['pending'] and
            ref['no']==1 and ref['revision']==h['revision'] and ref['kind']=='report' and
            ref['teaching'] is h['teaching'] and ref['source']==h['batch'] and ref['source_sha256']==pin and
            ref['history'][0]['source']=='open' and ref['model']['source_kind']=='report_drifts'):return
    source=L.data(folder/'shared/model.json',S.LIMIT)
    if L.sha(S.file(folder/'shared/model.json'))!=meta['files']['shared/model.json']['sha256']:return
    hints=_drift_hints(result['layers'],ref,source)
    if not hints:return
    # Recheck the sealed source independently of the mutable session header.
    root=S.directory(work,S.ROOT,sid)
    head=S._record(root)
    if head['history'][-1]['sha256']!=h['revision']:return
    _,basis=S.source(root,head)
    if not (basis['source']==h['batch'] and basis['pin']==pin and basis['kind']=='report' and
            'forked_from' not in basis and not os.path.lexists(root/S.MARK) and
            S.scan(root,head)==head['copies'] and studies.record(work,link['key'])==h):return
    for row,hint in hints:
        row.update({k:hint[k] for k in ('displayName','displayGroup','airwayIds')})
    result.update(sessionName=sid,sessionRevision=ref['revision'])

def _drift_hints(layers,ref,source):
    """Check the entire correspondence before adding any UI fields."""
    current=ref['model']
    fields=('route','segment','airway_id','axis_layer','mesh_layer','section_layer',
            'start_m','end_m','profile','section_xy_mm','u_axis','v_axis')
    if not (source['source_kind']=='report_drifts' and current['segments'] and
            all(a[k]==b[k] for a,b in zip(source['segments'],current['segments'],strict=True)
                for k in fields)):return
    sealed=_standard_model(S.local(Path(ref['folder'])/'shared'/'mine'),'')
    _session_layers(sealed['layers'],current,True)
    hints={row['layer']:row for row in sealed['layers'] if row.get('airwayIds')}
    physical=[row for row in layers if row.get('module','other')=='other']
    original={row['layer']:row for row in physical}
    if len(original)!=len(physical):return
    # Session publication marks the node layer. Compare each unmarked axis,
    # section ring and mesh (including face indices) before exposing any link.
    for segment in current['segments']:
        for role in ('axis_layer','section_layer','mesh_layer'):
            key=segment[role]
            if segment['airway_id'] not in hints[key]['airwayIds']:return
    for key,row in hints.items():
        if any(row[k]!=original[key][k] for k in ('paths','solids')):return
    return [(original[key],row) for key,row in hints.items()]

def _session_layers(layers,model,report):
    """Add navigation hints only for unambiguous native layers in this revision."""
    groups={'axis_layer':'巷道中心线','mesh_layer':'巷道实体','section_layer':'巷道断面'}
    rows=model.get('segments') if isinstance(model,dict) else None
    if not isinstance(rows,list) or not all(isinstance(s,dict) for s in rows):return
    claims=defaultdict(list)
    ids=Counter(s['airway_id'] for s in rows if type(s.get('airway_id')) is int)
    for s in rows:
        for key in groups:
            layer=s.get(key)
            if isinstance(layer,str) and layer:claims[layer].append((key,s))
    for item in layers:
        layer=item['layer']
        paths=item['paths']
        solids=item['solids']
        if re.fullmatch(r'UG_NODES(?:_MC_[0-9A-Fa-f]{16})?',layer):
            if layer not in claims and paths and not solids and all(len(p)==1 for _,p in paths):
                item.update(displayName='全部节点',displayGroup='井巷节点',airwayIds=[])
            continue
        stope=report and re.fullmatch(r'ST_([0-9]{3})_(TOP|BASE|SIDE)',layer)
        if stope:
            number,face=stope.groups()
            if layer in claims or not int(number) or not paths or solids:continue
            if face=='SIDE':
                if not all(len(p)==2 for _,p in paths):continue
            elif len(paths)!=1 or len(paths[0][1])<4 or paths[0][1][0]!=paths[0][1][-1]:continue
            title={'TOP':'顶面轮廓','BASE':'底面轮廓','SIDE':'侧棱'}[face]
            item.update(displayName=f'采场 {number} · {title}',displayGroup='采场轮廓',airwayIds=[])
            continue
        matches=claims.get(layer)
        if not matches:continue
        role,first=matches[0]
        route=first.get('route')
        if not isinstance(route,str) or not route.strip():continue
        if any(key!=role or s.get('route')!=route for key,s in matches):continue
        links=[s.get('airway_id') for _,s in matches]
        if any(type(i) is not int or i<=0 or ids[i]!=1 for i in links):continue
        count=len(links)
        numbers=[s.get('segment') for _,s in matches]
        if any(type(n) is not int or not 1<=n<=count for n in numbers) or len(set(numbers))!=count:continue
        if role=='mesh_layer':
            if paths or len(solids)!=1:continue
        elif role=='axis_layer':
            if solids or len(paths)!=1 or len(paths[0][1])!=count+1:continue
        elif solids or len(paths)!=count+1 or not all(len(p)>=4 and p[0]==p[-1] for _,p in paths):
            continue
        if count==1:
            name=first.get('airway_name')
            if name is None:name=route
            if not isinstance(name,str):continue
            suffix=re.sub(rf'^V0*{links[0]}(?:[\s·:：_-]+|$)','',name.strip() or route.strip(),flags=re.I)
            title=f'V{links[0]:03d}'+(' · '+suffix if suffix else '')
        else:
            title=f'{route} · {count} 段'
        item.update(displayName=title,displayGroup=groups[role],airwayIds=links)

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
