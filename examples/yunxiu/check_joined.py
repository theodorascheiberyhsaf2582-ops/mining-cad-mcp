"""Extra, read-only checks for the local desktop/lab kit. Never launch an application."""
import hashlib
import json
from pathlib import Path

from t21_lab import build_data, require


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def validate(root):
    from assemble import connect
    skills = root / '工作台/skills'
    connect(skills)
    import native_return
    import sync_scenarios as C
    import sync_store as S
    import vent_bridge as V

    # Compare each H project to its DXF, independently of the top-level file list.
    r = root / '3DMine实机回件'
    rows = read(r / '实测记录.json')['data']
    topics = {'总图','井下','工业广场','地质采场','地表',*[f'中段{z}' for z in (920,840,760,680,600)]}
    require(len(rows) == len(topics) and {x['topic'] for x in rows} == topics, 'H 版回件清单不完整')
    require({x['file'] for x in rows} == {p.name for p in r.glob('*.3dp')}, 'H 版回件文件不完整')
    for row in rows:
        dxf = root / '设计文件' / row['topic'] / 'CAD/mine.dxf'
        result = native_return.compare_project(dxf, r / row['file'])
        keys = ('source_sha256','project_sha256','points','lines','layers','meshes','faces','max_coordinate_delta')
        require(all(row[k] == result[k] for k in keys), '几何复核差异 · ' + row['topic'])

    lab = root / '改线实算'
    w = root / '改线工作区'
    name = '云岫-通风教学'
    original = S.status(root / '工作区', name, verify=True)
    audit = S.audit(w,name)
    require(audit['checked'] == 4 and audit['clean'], '改线工作区与出厂记录有差异')
    records = read(lab / '版本摘要.json')
    calculated = build_data(skills)
    stored = read(lab / '风路对照/对照数据.json')
    require(len(stored['rows']) == 199 and stored['flow_axis'] == 'source', '交付页记录不完整')
    require(original['revision'] == records['original'], '原线基准版本已改变')
    for i in range(1,5):
        version = S.status(w,name,verify=True,revision_no=i)
        require(version['revision'] == records['versions'][str(i)]['revision'], '版本标识不匹配')
        if i == 2:
            require(original['revision'] == version['revision'], '第 2 版与原线不一致')
        label = 'before' if i <= 2 else 'after'
        src = Path(version['folder'])
        segments = {x['airway_id']:x for x in version['model']['segments']}
        require(len(segments) == 199, '风路数不符')
        for row, chart in zip(calculated['rows'],stored['rows']):
            target, x = row[label], segments[row['id']]
            require(row['id'] == chart['id'] and target['saved'] == chart[label]['saved'], '图表风量不符')
            require(abs(target['calculated']-chart[label]['calculated']) < 1e-9, '图表试算值不符')
            require(x['start_m'] == target['a'] and x['end_m'] == target['b'], '端点不符')
            require(abs(x['independent_m3s']-target['calculated']) < 1e-9, '工作台与试算值不符')
            expected = target['saved'] if i%2 == 0 else None
            require(x['saved_m3s'] == expected, '初值版本残留实算值或实算版本内容不符')
        if i%2:
            initial = src/'ventsim/model/initial.vsm'
            require(digest(initial) == calculated[label]['input_sha'], '初始 VSM 摘要不符')
        else:
            saved = src/'ventsim/saved.vsm'
            require(digest(saved) == calculated[label]['saved_sha'], '另存 VSM 摘要不符')
            spec = read(src/'model.json')['spec']
            proof = V.f5_compare(spec,initial,saved)
            require(proof['ok'] and len(proof['flows']) == 199, 'VSM 文件配对失败')
            require(all(segments[x['id']]['saved_m3s'] == x['saved_m3s'] for x in proof['flows']), '轴向修正结果不符')
    for key, fn in (('input_sha','T21ZERO.vsm'),('saved_sha','T21F5.vsm')):
        require(digest(lab / fn) == calculated['after'][key], '改线件与版本不符')
    delta = C.compare(w,name,audit['revision'],from_no=2,to_no=4)
    require(delta['comparison_sha256'] == read(lab/'工作台对比/校验清单.json')['comparison_sha256'], '版本差异报告不匹配')
    return dict(h_projects=len(rows),versions=audit['checked'],native_pairs=2,airways=199,
                moved=[x['id'] for x in calculated['rows'] if x['moved']],
                max_error_m3s=calculated['after']['max_diff'])


def validate_shared(root):
    """Cross-check both hand-offs, the third native return and the offline study."""
    from assemble import connect
    from air_study import records
    from t21_lab import digest as spec_digest
    skills = root / '工作台/skills'
    connect(skills)
    import sync_geometry as G
    import sync_scenarios as C
    import sync_store as S
    import vent_bridge as V

    p, t, r, rw, tw, alt = ('云岫-'+name for name in ('实体井巷','通风教学','改线实体','加宽实体','加宽通风','异位方案'))
    case = root/'加宽实算'
    w = root/'改线工作区'
    counts = {p:1, t:4, r:1, rw:1, tw:2, alt:1}
    audit = {name:S.audit(w, name) for name in counts}
    for name, result in audit.items():
        require(result['clean'] and result['checked'] == counts[name], '交付会话有变化 · ' + name)
    def rev(name):
        return audit[name]['revision']
    def preview(a,b):
        return G.preview(w,a,rev(a),b,rev(b))
    def status(name,n=None):
        return S.status(w,name,verify=True,revision_no=n)
    def axes(s):
        return {e['airway_id']:e for e in s['model']['segments']}
    def transfer(a,b,new,ids,adopted):
        result = preview(a,b)
        origin = status(new)['history'][0]['forked_from']
        paths = origin['shared_geometry']
        require(result['state'] == 'ready' and result['preview_sha256'] == paths['preview_sha256'],
                '来源、目标与预览摘要不符 · ' + new)
        require(paths['source']['revision'] == rev(a) and origin['revision'] == rev(b), '交接版本不符 · ' + new)
        require(result['shared_axes'] == 196 and result['shared_nodes'] == 169
                and sorted((len(result['source_only']),len(result['target_only']))) == [3,42], '共用井巷范围不符')
        require(paths['adopted'] == result['adopted'] == adopted and paths['geometry_ids'] == result['geometry_ids'] == ids,
                '联动范围不符 · ' + new)
        check = preview(a,new)
        require(check['state'] == 'unchanged' and not check['fields'], '交接后仍有几何差异 · ' + new)
        return result
    first = transfer(t,p,r,[84,85,88],['node:T21'])
    second = transfer(rw,t,tw,[88],['section:88'])
    require(not first['retained_friction'] and second['retained_friction'] == [88], '摩擦系数差异记录不符')
    conflict = preview(t,alt)
    require(conflict['state'] == 'conflict' and conflict['unresolved'] == ['node:T21']
            and not conflict['preview_sha256'], '异位方案的冲突识别不符')
    a, b = status(tw,1), status(tw)
    x, y, solid = axes(a), axes(b), axes(status(rw))
    require(len(solid) == 238 and len(x) == len(y) == 199, '三方轴线规模不符')
    require(all(z['saved_m3s'] is None for z in x.values()) and a['model']['flow_source'] == 'independent'
            and b['model']['flow_source'] == 'saved', '新分支错误继承了实算读数，或重算结果未回收')
    require(solid[88]['k_kg_m3'] == .016 and x[88]['k_kg_m3'] == y[88]['k_kg_m3'] == .014,
            '实体与通风参数未按工况隔离')
    require(x[88]['width_m'] == y[88]['width_m'] == solid[88]['width_m'] == 5.6, '加宽未传递')
    initial, saved = case/'W56ZERO.vsm', case/'W56F5.vsm'
    data = records(skills)
    chart = read(root/'三工况/三工况.json')
    require(chart['schema'] == data['schema'] and chart['flow_axis'] == 'source' and chart['approval'] is False,
            '三工况页面记录格式不符')
    require(len(chart['rows']) == len(data['rows']) == 199 and len(chart['cases']) == 3, '三工况记录数不符')
    for actual, expected in zip(chart['cases'],data['cases']):
        require(actual['code'] == expected['code'] and actual['spec_sha'] == expected['spec_sha']
                and all(actual['proof'][k] == expected['proof'][k] for k in ('input_sha','saved_sha','f5','reopened')),
                '三工况原生记录不符')
    triple = data['cases'][-1]
    require(digest(initial) == triple['proof']['input_sha'] == digest(Path(a['folder'])/'ventsim/model/initial.vsm')
            and digest(saved) == triple['proof']['saved_sha'] == digest(Path(b['folder'])/'ventsim/saved.vsm'),
            '加宽 VSM 文件与工作台交件不匹配')
    spec = read(case/'network.json')
    require(spec_digest(spec) == triple['spec_sha'] and spec == read(Path(a['folder'])/'model.json')['spec']
            == read(Path(b['folder'])/'model.json')['spec'], '加宽风网与预览来源不匹配')
    proof = V.f5_compare(spec,initial,saved)
    require(proof['ok'] and len(proof['flows']) == 199, '加宽初始档和回件配对失败')
    for f in proof['flows']:
        require(y[f['id']]['saved_m3s'] == f['saved_m3s'], '加宽风量轴向不符')
    for row, stored in zip(data['rows'],chart['rows']):
        i = row['id']
        require(all(stored[k] == row[k] for k in ('id','start','end','boundary','reversed_file','k'))
                and len(stored['cases']) == 3, '三工况风路元数据不符')
        for exact, seen in zip(row['cases'],stored['cases']):
            require(all(exact[k] == seen[k] for k in ('a','b','width','height','saved'))
                    and abs(exact['calculated']-seen['calculated']) < 1e-9, '三工况核对页与复算值不符')
        final = row['cases'][2]
        require(y[i]['start_m'] == final['a'] and y[i]['end_m'] == final['b']
                and y[i]['width_m'] == final['width'] and y[i]['height_m'] == final['height']
                and y[i]['saved_m3s'] == final['saved'] and abs(y[i]['independent_m3s']-final['calculated']) < 1e-9,
                '加宽后逐段几何或风量不匹配')
    delta = C.compare(w,t,rev(t),other_session=tw,other_revision=rev(tw))
    require(delta['comparison_sha256'] == read(case/'工作台对比/校验清单.json')['comparison_sha256']
            and delta['summary']['geometry'] == 1 and delta['summary']['saved'] == 197, '加宽逐段对比不符')
    return dict(sessions=len(audit),versions=sum(counts.values()),shared_axes=196,shared_nodes=169,
                native_pairs=3,unresolved_example=conflict['unresolved'],max_error_m3s=triple['proof']['max_diff'],
                changed_flow=delta['summary']['saved'],approval=False)
