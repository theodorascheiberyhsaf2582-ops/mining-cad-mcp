"""Reproduce the three signed-flow teaching cases from pinned records and the independent solver."""
import argparse
from copy import deepcopy
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from t21_lab import reference, require, sample, solver


def variants(skills, original=None):
    solve = solver(skills)
    if original is None:
        original = json.loads((skills / '3dmine-control/assets/yunxiu_air.json').read_bytes())['spec']
    spec = deepcopy(original)
    cases = []
    for code, name, file in (('base', '原线', 'f5_reference.json'),
                             ('shift', '改线', 't21_reference.json'),
                             ('wide', '加宽', 'wide_reference.json')):
        if code == 'shift':
            node, = [p for p in spec['nodes'] if p['id'] == 'T21']
            node['x'] += 4
        if code == 'wide':
            branch, = [s for s in spec['airways'] if s['id'] == 88]
            require(branch['width'] == 5.4 and branch['height'] == 4.7, '加宽基准不符')
            branch['width'] = 5.6
        record = reference(file)
        segments, summary = sample(spec, record, solve)
        require(record['reversed_airways'] == [88, 117, 146, 175], '源文件端点互换记录不同')
        for e in spec['airways']:
            segments[e['id']].update(width=e['width'], height=e['height'], k=e['k'])
        cases.append(dict(code=code, name=name, rows=segments, proof=summary, spec_sha=record['spec_sha']))
    a, b, c = [s['rows'] for s in cases]
    require(set(a) == set(b) == set(c), '工况风路编号不完整')
    for x, y, expected in ((a, b, [84, 85, 88]), (b, c, [88])):
        require(all(x[i][k] == y[i][k] for i in x for k in ('name', 'start', 'end', 'k')), '同工况的标识或摩擦系数不同')
        changes = sorted(i for i in x if any(x[i][k] != y[i][k] for k in ('a', 'b', 'width', 'height')))
        require(changes == expected, '现场实算记录与教学轴线不匹配')
    require(len({r['proof'][k] for r in cases for k in ('input_sha', 'saved_sha')}) == 6, '工况文件重复')
    return cases


def experiments(skills, original):
    """Only three actual prisms change. Keep the original GLB and full precision airflow arrays."""
    baseline, *others = variants(skills, original)
    result = {}
    for x in others:
        shape = {}
        air = {}
        for i, r in x['rows'].items():
            if i > 238:  # Boundary-only branches never enter the above/below ground scene.
                continue
            air[str(i)] = [r['saved'], r['calculated']]
            if all(r[k] == baseline['rows'][i][k] for k in ('a', 'b', 'width', 'height')):
                continue
            a, b = r['a'], r['b']
            require(a[2] == b[2] == 840 and r['length'] > 0, '本组三段必须是同一水平的矩形井巷')
            normal = [(a[1]-b[1])/r['length'], (b[0]-a[0])/r['length'], 0]
            shape[str(i)] = dict(a=a, b=b, width=r['width'], height=r['height'], u=normal, v=[0, 0, 1])
        require(len(air) == 196 and sorted(map(int, shape)) == [84, 85, 88], '场景映射不完整')
        result[x['code']] = dict(geometry=shape, flow=air, proof=x['proof'])
    return result


def records(skills):
    cases = variants(skills)
    rows = []
    for i in sorted(cases[0]['rows']):
        a, b, c = [x['rows'][i] for x in cases]
        details = []
        for r in (a, b, c):
            details.append({k: r[k] for k in ('a', 'b', 'length', 'width', 'height', 'saved', 'calculated')})
        rows.append(dict(id=i, name=a['name'], start=a['start'], end=a['end'], boundary=i>238,
                         k=a['k'], reversed_file=a['reversed_file'], cases=details))
    return dict(schema='yunxiu-three-cases/1', teaching=True, approval=False, flow_axis='source',
                cases=[{k: x[k] for k in ('code', 'name', 'proof', 'spec_sha')} for x in cases], rows=rows)


def generate(out, skills):
    data = records(skills)
    out.mkdir(exist_ok=False, parents=True)
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
    template = (HERE/'air_study.html').read_text('utf8')
    require(template.count('__THREE_STUDIES__') == 1, '工况页面模板数据位置不正确')
    (out/'index.html').write_text(template.replace('__THREE_STUDIES__', raw), 'utf8')
    (out/'三工况.json').write_text(raw+'\n', 'utf8')
    with (out/'逐段核对.csv').open('w', encoding='utf-8-sig', newline='') as fp:
        writer = csv.writer(fp)
        columns = ('轴长 m', '宽 m', '高 m', '存档 m³/s', '独立试算 m³/s')
        writer.writerow(['编号', '名称', '起点', '终点', '类别', '摩擦系数 kg/m³']+
                        [c['name']+' '+col for c in data['cases'] for col in columns]+
                        ['改线减原线 m³/s', '加宽减改线 m³/s', '加宽减原线 m³/s', '三个存档均调换了端点'])
        for row in data['rows']:
            a, b, c = [r['saved'] for r in row['cases']]
            writer.writerow([f"V{row['id']:03d}", row['name'], row['start'], row['end'],
                             '虚拟边界' if row['boundary'] else '共用轴线', row['k']]+
                            [r[k] for r in row['cases'] for k in ('length', 'width', 'height', 'saved', 'calculated')]+
                            [b-a, c-b, c-a, '是' if row['reversed_file'] else '否'])
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='生成云岫教学三工况核对表')
    parser.add_argument('output', type=Path)
    parser.add_argument('--skills', type=Path, default=HERE.parents[1]/'skills')
    args = parser.parse_args()
    data = generate(args.output, args.skills)
    print(len(data['cases']), '组工况 ·', len(data['rows']), '条风路')
