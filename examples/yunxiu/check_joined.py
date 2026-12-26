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
