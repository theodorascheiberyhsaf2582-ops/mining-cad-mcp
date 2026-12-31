"""Check the small, read-only JSON files supplied for drawing assistants.

No arguments run the checks against cad_ai in this source tree.
Pass --bundle and the unmodified matching reference ZIP for an additional
byte comparison. --output builds a fresh directory from that same pinned ZIP.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / 'skills/mining-cad/scripts'
BUNDLE = 'c2a19791e69d856a462196cc5a23a8058c0189172b1956850d91079e2e3d531a'
RELEASE = '2.9.16-r14'
VERSION = '2027.01.01.4'
SOURCE = '0318f01546b209fac64cbe7b8c0ebf0e362806cc'
COUNTS = dict(sheets=10, rules=44, sources=19, schemas=29, presets=4, pages=2)


def require(test, message):
    if not test:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compact(item):
    return json.dumps(item, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def encode(item):
    return (json.dumps(item, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def snapshot(bundle):
    """Copy only named public JSON from the verified synthetic fixture set."""
    raw = bundle.read_bytes()
    require(sha(raw) == BUNDLE, '请核对 r14 原始离线资料包版本和摘要。')
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        manifest = json.loads(z.read('manifest.json'))
        require(manifest['workbench'] == RELEASE and manifest['version'] == VERSION, '资料版本不符。')
        files = {}

        def include(name, key):
            require(name not in files and key.endswith('.json') and
                    re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9.-]+\.json', name), '资料文件名冲突。')
            files[name] = z.read(key)
            json.loads(files[name].decode('utf8'))
            return name

        index = dict(
            schema='mining-cad-reference/1', workbench=RELEASE, version=VERSION,
            verified_on=manifest['verified_on'], source_commit=SOURCE,
            counts=COUNTS, relative_to='reference/ai/index.json',
            catalog='../../skills/mining-cad/scripts/cad_standards.json',
            guide='../../docs/drawing-review.md', fixtures='synthetic',
            read_only=manifest['read_only'],
            save_after_confirmation=manifest['new_preset_after_confirmation'],
            notes=[
                '先选图种，再查 rules 和 schemas。所有 check 均为虚构示例。',
                '一份样式只改一组。未指定 sync 时沿用目标原有的同步关系。',
                '单页预估和全册变化分开核对。数量不说明图面清晰度或制图合规性。',
                '正式使用前核实适用标准、图种、版本、资料和审签。'
            ],
            sheets={}, examples=[], impact={})
        for code, entry in manifest['sheets'].items():
            index['sheets'][code] = dict(
                label=entry['label'],
                rules=include('rules/' + code + '.json', entry['rules']),
                check=include('checks/' + code + '.json', entry['synthetic_check']),
                schemas={scope: include('schemas/' + code + '-' + scope + '.schema.json', key)
                         for scope, key in entry['schemas'].items()})
        for case in manifest['styles']:
            sheet, group = case['sheet'], case['scope']
            leaf = sheet + '-' + group + '.json'
            index['examples'].append(dict(
                sheet=sheet, scope=group,
                check=index['sheets'][sheet]['check'],
                preset=include('presets/' + leaf, case['preset']),
                expected=include('assessments/' + leaf, case['expected'])))
        example = manifest['impact_example']
        index['impact'] = dict(
            sheet=example['sheet'], scope=example['scope'], origin=example['origin'],
            pages=[dict(number=p['number'], check=include('impact/check-%d.json' % p['number'], p['check']),
                        expected=include('impact/assessment-%d.json' % p['number'], p['assessment']))
                   for p in example['pages']],
            preset=include('impact/preset.json', example['preset']),
            result=include('impact/result.json', example['impact']),
            result_schema=include('impact/result.schema.json', example['schema']),
            note=example['note'])
        require(len(files) == 64, '请检查对照文件数量。')
        files['index.json'] = encode(index)
        files['sha256.json'] = encode({k: sha(data) for k, data in sorted(files.items())})
        return files


def verify(data):
    sys.path[:0] = [str(SCRIPTS), str(ROOT / 'skills/3dmine-control/scripts')]
    from cad_ai import process

    def get(name):
        return json.loads(data[name].decode('utf8'))

    index = get('index.json')
    require(index['workbench'] == RELEASE and index['version'] == VERSION and index['counts'] == COUNTS,
            '请检查工作台或制图版本。')
    require(get('sha256.json') == {k: sha(v) for k, v in data.items() if k != 'sha256.json'},
            '资料摘要不一致。')
    require(len(data) == 66, '资料文件数量不一致。')
    catalog = process('cad_standards', {})
    require(len(catalog['sources']) == COUNTS['sources'] and catalog['rule_count'] == COUNTS['rules']
            and catalog['version'] == VERSION, '索引与源码不一致。')
    require(set(index['sheets']) == {x['sheet'] for x in catalog['sheets']}, '图种不一致。')
    for code, entry in index['sheets'].items():
        check = get(entry['check'])
        require(check['sheet'] == code and check['version'] == VERSION, code)
        require(process('cad_standards', dict(sheet=code)) == get(entry['rules']), code + ' 规则不一致。')
        for group, name in entry['schemas'].items():
            request = dict(sheet=code, schema_scope=group)
            require(process('cad_standards', request) == get(name), name)
            narrow = process('cad_standards', dict(request, check_json=compact(check)))
            require(narrow['properties']['scope']['const'] == group, name)

    def assess(check, preset, expected):
        actual = process('cad_style_assess', dict(check_json=compact(get(check)), preset_json=compact(get(preset))))
        require(actual == get(expected), expected + ' 预估不一致。')

    for case in index['examples']:
        assess(case['check'], case['preset'], case['expected'])
    book = index['impact']
    for page in book['pages']:
        assess(page['check'], book['preset'], page['expected'])
    result = get(book['result'])
    require(result['columns'] == ['drawing', 'legend', 'frame'] and result['rows'] == [
        dict(number=1, color=[0, 1, 0], mono=[0, 0, 0]),
        dict(number=2, color=[2, 1, 0], mono=[0, 0, 0])], '跨页示例不一致。')
    require(len(index['sheets']) == 10 and sum(len(x['schemas']) for x in index['sheets'].values()) == 29
            and len(index['examples']) == 4 and len(book['pages']) == 2, '示例数量不一致。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, help='工作台 r14 的原始 AI 资料包。')
    parser.add_argument('--output', type=Path, help='还不存在的输出目录。须同时传 --bundle。')
    args = parser.parse_args()
    if args.output and not args.bundle:
        parser.error('生成时须提供已核对的资料包。')
    try:
        expected = snapshot(args.bundle) if args.bundle else None
        if args.output:
            verify(expected)
            dest = args.output.absolute()
            require(not os.path.lexists(dest) and dest.parent.is_dir() and dest.resolve() == dest,
                    '请选择一个新的本地目录。')
            with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.ai-check-') as tmp:
                draft = Path(tmp) / 'ai'
                for name, value in expected.items():
                    f = draft / name
                    f.parent.mkdir(exist_ok=True, parents=True)
                    with f.open('xb') as stream:
                        stream.write(value)
                    require(f.read_bytes() == value, name)
                require(not os.path.lexists(dest), '目录已被占用。')
                draft.rename(dest)
            print('已生成', len(expected), '份经过校验的 JSON。')
        else:
            folder = HERE / 'ai'
            require(folder.resolve() == folder, '请使用原始源码目录。')
            files = {}
            for f in folder.rglob('*.json'):
                require(f.resolve() == f and f.is_file(), '资料路径无效。')
                files[f.relative_to(folder).as_posix()] = f.read_bytes()
            if expected is not None:
                require(files == expected, '已提交 JSON 与资料包内容不一致。')
            verify(files)
            print('通过 10 个图种、29 份样式结构、6 次单页预估和两页影响结果。')
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
