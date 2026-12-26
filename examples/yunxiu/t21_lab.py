"""Offline, reproducible signed-flow comparison for two recorded Yunxiu cases."""
import argparse
import csv
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PINS = {
    'f5_reference.json': 'fa76a2444164d2cee29b5eeac12a6534b3585c5e6fdef91328d09c0a0f919ebf',
    't21_reference.json': 'ff0bf5dadab38b578b830387535a76eb32d356d8ece4d6063a880f66146dbe3b',
    'wide_reference.json': 'c32bef97242921525748c9bf188d05632e5c314730f0ec25daedf08a0591586e',
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def reference(key):
    raw = (HERE / key).read_bytes()
    require(sha256(raw).hexdigest() == PINS[key], '存档记录与交付版本不一致')
    return json.loads(raw)


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return sha256(raw).hexdigest()


def sample(spec, record, solve):
    require(digest(spec) == record['spec_sha'], '工况与原生实算记录不符')
    values = record['stored_flow']
    require(len(spec['airways']) == len(values) == 199 and record['flow_axis'] == 'source', '风路或方向不符')
    points = {p['id']: [p[k] for k in 'xyz'] for p in spec['nodes']}
    balance = {k: 0.0 for k in points}
    rows = {}
    independent = {r['id']: r['flow_m3s'] for r in solve(spec)['airways']}
    require(len(independent) == 199 and len(points) == 170, '求解网络不完整')
    for edge in spec['airways']:
        k = edge['id']
        a, b = edge['from'], edge['to']
        q = values[str(k)]
        require(k not in rows and math.isfinite(q) and math.isfinite(independent[k]), '风路标识或风量无效')
        require((q < 0) == (k in record['reversed_airways']), '本例原轴标记不符')
        balance[a] -= q
        balance[b] += q
        rows[k] = dict(id=k, name=edge['name'].split(' ', 1)[-1], start=a, end=b,
                       a=points[a], b=points[b], length=math.dist(points[a], points[b]),
                       saved=q, calculated=independent[k], reversed_file=k in record['reversed_airways'])
    peak = max(abs(x['saved'] - x['calculated']) for x in rows.values())
    residual = max(map(abs, balance.values()))
    require(abs(peak - record['max_abs_delta']) < 1e-9 and peak < 1e-5, '独立复算偏差不符')
    require(residual < 1e-8 and abs(rows[239]['saved']-94) < 1e-8, '本例连续性或固定风量不符')
    return rows, dict(max_diff=peak, residual=residual, balance_t21=balance['T21'],
                      input_sha=record['initial_sha'], saved_sha=record['return_sha'],
                      auto=record['automatic_iterations'], f5=record['recalc_iterations'],
                      reopened=record['reopened_iterations'])


def solver(skills):
    path = skills / 'ventsim-control/scripts/solve-network.py'
    module = spec_from_file_location('yunxiu_air_solve', path)
    engine = module_from_spec(module)
    sys.path.insert(0, str(path.resolve().parent))
    try:
        module.loader.exec_module(engine)
    finally:
        sys.path.pop(0)
    return engine.solve


def build_data(skills):
    solve = solver(skills)
    spec = json.loads((skills/'3dmine-control/assets/yunxiu_air.json').read_bytes())['spec']
    old, old_record = sample(spec, reference('f5_reference.json'), solve)
    node, = [p for p in spec['nodes'] if p['id'] == 'T21']
    node['x'] += 4
    new, new_record = sample(spec, reference('t21_reference.json'), solve)
    require(set(old) == set(new), '编号不同')
    moved = [i for i in old if old[i]['a'] != new[i]['a'] or old[i]['b'] != new[i]['b']]
    require(sorted(moved) == [84, 85, 88], '关联段不同')
    rows = []
    for k, row in sorted(old.items()):
        after = new[k]
        require(all(after[f] == row[f] for f in ('name','start','end')), '节点配对变化')
        item = {f:row[f] for f in ('id','name','start','end')}
        for label, side in (('before',row),('after',after)):
            item[label] = {f:side[f] for f in ('a','b','length','saved','calculated','reversed_file')}
        rows.append(dict(**item, moved=k in moved, boundary=k > 238,
                         dq=after['saved']-row['saved'], dl=after['length']-row['length']))
    return dict(before=old_record, after=new_record, rows=rows, teaching=True, flow_axis='source',
                approval=False, max_change=max(abs(r['dq']) for r in rows))


def generate(out, skills):
    data = build_data(skills)
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
    html = (HERE/'t21_lab.html').read_text('utf-8')
    require(html.count('__T21_DATA__') == 1, '页面数据占位符错误')
    out.mkdir(exist_ok=False, parents=True)
    (out/'index.html').write_text(html.replace('__T21_DATA__', raw), encoding='utf8')
    (out/'对照数据.json').write_text(raw+'\n',encoding='utf8')
    with (out/'风路对照.csv').open('w', encoding='utf-8-sig', newline='') as fp:
        w = csv.writer(fp)
        w.writerow(['风路','名称','原轴起点','原轴终点','类型','原长 m','改后长 m','长度变化 m','原线存档 m³/s',
                    '改线存档 m³/s','改后减原线 m³/s','原线试算 m³/s','改线试算 m³/s','改线存档减试算 m³/s','改线文件调换首尾'])
        for row in data['rows']:
            a,b = row['before'], row['after']
            w.writerow(['V%03d' % row['id'],row['name'],row['start'],row['end'],
                        '虚拟边界' if row['boundary'] else '调整段' if row['moved'] else '共用段',
                        a['length'],b['length'],row['dl'],a['saved'],b['saved'],row['dq'],
                        a['calculated'],b['calculated'],b['saved']-b['calculated'],'是' if b['reversed_file'] else '否'])
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path,help='新建的输出目录')
    ap.add_argument('--skills',type=Path,default=HERE.parents[1]/'skills')
    arg=ap.parse_args()
    data=generate(arg.output,arg.skills)
    print('风路',len(data['rows']),'改线存档与独立试算最大绝对差',data['after']['max_diff'],'m³/s')
