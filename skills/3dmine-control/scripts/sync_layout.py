"""Explicit, independent layout alternatives for surveyed report drifts.

The sealed source, profile outlines, normal-plane anchors and branch topology
remain intact. Only a new session is allowed to use the rebuilt centre lines.
"""
import math
import re
from types import SimpleNamespace
import design_drifts as dr
import design_geometry as geo
import mine_link as L
from mine_link import need
import sync_model as M
import sync_scenarios as C
import shared_model as shared

SCHEMA = 'mine-layout/1'


def signature(origin):
    return M.digest([SCHEMA, origin])


def check(base):
    origin = base.get('layout_origin')
    need(base['kind']=='report' and type(origin) is dict and
         set(origin)=={'session','revision','source_sha256','no'} and
         isinstance(origin['session'], str) and L.single(origin['session']).name==origin['session'] and
         type(origin['no']) is int and origin['no']>0 and
         all(isinstance(origin[k],str) and re.fullmatch(L.HASH,origin[k])
             for k in ('revision','source_sha256')) and base['pin']==signature(origin),
         '独立设计方案缺少来源记录，请重新核对。')
    return origin


def verify_origin(head, record=None, *, model=False):
    # Independent branches may outlive their parent. Verify the recorded
    # provenance against their own sealed files without opening another project.
    present = 'layout_origin' in head
    if record is not None:
        need(('layout_origin' in record) == present and
             (not model or (record.get('source_kind') == 'layout_study') == present),
             '设计方案的来源标记与封存记录不一致。')
    if not present:
        return
    origin = check(dict(kind=head['kind'], pin=head['source_sha256'],
                        layout_origin=head['layout_origin']))
    need(head['source'] == '报告井巷设计方案 · '+origin['session'],
         '设计方案的来源会话名不一致。')
    if record is not None:
        need(record.get('kind') == 'report' and signature(record['layout_origin']) == head['source_sha256'],
             '设计方案的来源与封存记录不一致。')
        if not model:
            need(check(record) == origin and record.get('source') == head['source'],
                 '设计方案的来源与建模依据不一致。')


def geometry(seed, base, spec):
    """Rebuild the original swept profiles, including mitred joints, in ENZ."""
    check(base)
    source=base['data']
    fixed=M.ways(base['spec'])
    ways=M.ways(spec)
    nodes=M.xyz(spec)
    need(set(ways)==set(fixed) and nodes.keys()==M.xyz(base['spec']).keys(),
         '设计方案不支持增加或删除巷道。')
    for i,e in ways.items():
        need(all(e[k]==fixed[i][k] for k in ('from','to','width','height')),
             '设计方案必须保持原断面和连接关系。')
    conditions=source['conditions']
    routes=shared._index(conditions['routes'],lambda r:r['id'],'断面依据')
    profiles=shared._index(source['profiles'],lambda r:r['id'],'断面')
    original=L.data(seed/'ventsim/drift_map.json',128*1024**2)
    links=shared._index(original['airways'],shared._pair,'风路映射')
    design_hash=M.digest([SCHEMA,base['pin'],spec])
    doc={k:source[k] for k in ('schema','crs','z_datum','units','conditions','conditions_sha256','profiles')}
    doc['conditions']=dict(conditions,design_sha256=design_hash)
    doc['conditions_sha256']=M.digest(doc['conditions'])
    doc.update(name=base['name'],design_sha256=design_hash,routes=[],segments=[],network=[],joints=[],origin=SCHEMA)
    net=dict(spec=spec,nodes=spec['nodes'],airways=[],metrics=L.mod('vent_bridge').validate(spec))
    model=SimpleNamespace(world=lambda p:p,points=[('UG_NODES',p) for p in nodes.values()],lines=[],meshes=[],tables={},metrics={})
    size=0
    used=set()
    for route in source['routes']:
        name=route['route']
        config=routes[name]
        profile=profiles[config['profile']]
        xy=[dr.sub(q,config['anchor']) for q in profile['points']]
        area=profile['mesh_area_m2']
        parts=sorted((s for s in source['segments'] if s['route']==name),key=lambda s:s['segment'])
        need(parts and [s['segment'] for s in parts]==list(range(1,len(parts)+1)),name+' 的分段不连续。')
        chain=[links[shared._pair(s)] for s in parts]
        need(all(a['to']==b['from'] for a,b in zip(chain,chain[1:])),name+' 的节点未连续。')
        ids=[chain[0]['from']]+[e['to'] for e in chain]
        pts=[nodes[k] for k in ids]
        ref=pts[0]
        path=[dr.sub(p,ref) for p in pts]
        size+=2*len(pts)*len(xy)-4
        need(size<=90000,'方案的网格数量超过当前工作台容量。')
        rings,frames,joints=dr.stations(path,xy,config['up'],name)
        gross=[]
        for j,(ax,u,v) in enumerate(frames):
            e=chain[j]
            i=e['id']
            need(i not in used and ways[i]['from']==e['from'] and ways[i]['to']==e['to'],
                 '分段和风路端点不匹配。')
            used.add(i)
            low,high=rings[j],rings[j+1]
            span=[dr.dot(ax,dr.sub(b,a)) for a,b in zip(low,high)]
            need(min(span)>=dr.MIN,name+' 的接头重叠或出现折返，请减小位移。')
            volume=dr.integrate(xy,span)
            gross.append(volume)
            a,b=pts[j],pts[j+1]
            length=math.dist(a,b)
            dz=b[2]-a[2]
            run=math.hypot(b[0]-a[0],b[1]-a[1])
            segment=dict(route=name,segment=j+1,from_m=joints[j]['chain_m'],to_m=joints[j+1]['chain_m'],length_m=length)
            doc['segments'].append(dict(segment,start=a,end=b,plan_m=run,dz_m=dz,
                slope_pct=100*dz/run if run>1.e-8 else None,vertical=run<=1.e-8,
                u_axis=list(u),v_axis=list(v),normal_area_m2=area,min_generator_m=min(span),
                prism_m3=length*area,gross_m3=volume,miter_delta_m3=volume-length*area))
            doc['network'].append(dict(segment,start_node=e['from'],end_node=e['to']))
            net['airways'].append(dict(segment,id=i,profile=route['profile'],name=ways[i]['name'],
                rectangle=e['rectangle'],area_m2=area,model_k_kg_m3=ways[i]['k'],
                **{'from':e['from'],'to':e['to']}))
        total=math.fsum(gross)
        shell,measured=geo.shell(rings,total)
        need(len({p for ring in rings for p in ring})==len(rings)*len(xy),name+' 出现重复网点。')
        model.meshes.append((route['solid_layer'],[tuple(dr.add(p,ref) for p in tri) for tri in shell]))
        model.lines.append((route['axis_layer'],pts,False))
        for ring,point,joint in zip(rings,pts,joints):
            model.lines.append((route['section_layer'],[dr.add(q,ref) for q in ring],True))
            doc['joints'].append(dict(joint,xyz=point))
        length=joints[-1]['chain_m']
        info={k:route[k] for k in ('route','profile','axis_layer','solid_layer','section_layer','area_m2')}
        doc['routes'].append(dict(info,length_m=length,prism_m3=length*area,
             gross_m3=total,miter_delta_m3=total-length*area,shell_m3=measured,faces=len(shell),vertices=len(pts)*len(xy)))
    need(used==set(ways),'设计方案有未映射的风路。')
    return doc,net,geo.Model.dxf(model)


def layout_action(work, args, *, publish=False):
    """Preview a possible alternative or fork the exact version just reviewed."""
    fields={'session','revision','changes','layout'}
    if publish:fields.update(('new_session','reason','preview_sha256'))
    need(set(args)==fields and args['layout'] is True,'请从报告井巷的移动工具创建独立方案。')
    name=L.single(args['session']).name
    with C._current(work,name,args['revision'],writing=publish) as (seed,base,fetch,stable):
        tag,doc=fetch()
        need(base['kind']=='report' and not base.get('layout_origin') and doc['source_kind']=='report_drifts',
             '所选会话不是报告井巷原版。')
        changes=args['changes']
        edits=M.manual(doc,changes)
        need(all(k.startswith('node:') for k in edits),'独立设计首版只接收节点坐标。')
        origin={k:tag[k] for k in ('session','revision','source_sha256','no')}
        alternative=dict(base,layout_origin=origin,pin=signature(origin),name=doc['name']+' · 设计方案',
                         source='报告井巷设计方案 · '+name)
        check(alternative)
        spec=C._modified(alternative,doc,changes)
        pin=M.digest([SCHEMA,origin,spec])
        if publish:
            new=L.single(args['new_session']).name
            reason=args['reason']
            need(new.casefold()!=name.casefold() and new==args['new_session'],'请填写独立的设计方案名称。')
            need(type(reason) is str and len(reason)<=256 and (not reason or reason.isprintable()) and
                 (base['teaching'] or reason.strip()),'实际项目须填写变更依据，限单行 256 字。')
            need(args['preview_sha256']==pin,'方案与预览不一致，请重新核对。')
            return C._branch(work,new,seed,alternative,tag,doc,spec,reason,stable)
        draft=C._draft(seed,alternative,spec)
        import sync_quantities as Q
        result=C._pair(Q.attach(seed,base,(tag,doc)),
                       (dict(session=name,no=None,revision=pin,source_sha256=alternative['pin'],
                             flow_source=draft['flow_source']),draft),'draft')
        result.update(preview_sha256=pin,layout=True,independent_check=draft['independent_check'],
                      invalidates_saved=doc['flow_source']=='saved')
        result['notes'].insert(0,'保留报告原版，按原断面另建设计方案。矿界、采场、净距及通风条件需要重新复核。')
        return result
