"""Read a local, versioned full-mine overlay. Only application assets enter the HTML."""
import hashlib
import json
import math
from pathlib import Path
import re

import mine_link as L
from mine_link import need
import sync_store as S

HERE = Path(__file__).resolve().parent


def shell(script):
    def read(name):
        return (HERE / name).read_text("utf8")
    return ('<dialog aria-label="项目全矿模型" id="overlayCase">'
            '<div id="overlayHost"></div></dialog>'
            '<template id="overlayShell"><style>'+read('viewer.css')+'</style>'
            +read('viewer.html')+'</template>'
            '<script>'+script(read('viewer.js'))+'</script>')


def describe(root):
    # Older /1 exporters used a project-specific schema prefix.
    header = S.file(root/'项目.json', 65536).read_bytes()
    meta = json.loads(header.decode('utf-8-sig'), object_pairs_hook=L.api().unique,
                      parse_constant=L.api().invalid_constant)
    need(isinstance(meta, dict) and meta.get('project') == root.name and
         re.fullmatch(r'[\w-]+/1', meta.get('schema', '')), '全矿项目格式不匹配。')
    digest = meta['files']['全矿模型.json']
    revision = meta.get('session_revision', '')
    need(re.fullmatch('[0-9a-f]{64}', digest) and
         (revision == '' or re.fullmatch('[0-9a-f]{64}', revision)), '项目清单格式无效。')
    return dict(view='overlay', session_revision=revision,
                manifest_sha256=hashlib.sha256(header).hexdigest()), digest


def validate(scene):
    def number(x):
        return type(x) in (float, int) and abs(x) < 1e12 and math.isfinite(x)

    def points(seq, minimum):
        return isinstance(seq, list) and len(seq) >= minimum and all(
            isinstance(p, list) and len(p) == 3 and all(map(number, p)) for p in seq)

    need(isinstance(scene, dict) and isinstance(scene.get('rows'), list)
         and scene['rows'], '没有全矿图层。')
    seen = set()
    for row in scene['rows']:
        key = row['key']
        need(re.fullmatch(r'[A-Z][A-Z0-9_-]{0,79}', key) and key not in seen and
             isinstance(row['name'], str) and re.fullmatch(r'[a-z][a-z0-9_-]*|L-?\d+(?:\.\d+)?', row['g']),
             '全矿图层编号重复或格式无效。')
        seen.add(key)
        paths, meshes = row['paths'], row['meshes']
        need(isinstance(paths, list) and isinstance(meshes, list) and (paths or meshes)
             and all(points(line, 2) for line in paths), '全矿轴线坐标无效。')
        for vertices, faces in meshes:
            need(points(vertices, 3) and isinstance(faces, list) and faces and all(
                isinstance(f, list) and len(f) == 3 and
                all(type(i) is int and 0 <= i < len(vertices) for i in f) for f in faces),
                '全矿网面坐标或索引无效。')
        if row.get('links') is not None:
            ids = row['links']
            need(isinstance(ids, list) and paths and len(ids) == len(paths[0])-1
                 and all(type(i) is int and i > 0 for i in ids), '井巷分段与轴线不匹配。')
        for attr in ('length', 'rep'):
            need(row.get(attr) is None or (paths and number(row[attr])), '井巷长度无效。')
    if 'portal' in scene or 'h' in scene:
        need(points(scene['portal'], 0) and isinstance(scene['h'], list)
             and len(scene['portal']) == len(scene['h']) and all(map(number, scene['h'])),
             '井口坐标或高程无效。')


def read_project(work, args):
    from project_shelf import single, collection
    need(set(args) == {'project', 'manifest_sha256'}, '请从项目列表打开全矿模型。')
    name = single(args['project'])
    root = S.local(collection(work)/name)
    info, digest = describe(root)
    need(args['manifest_sha256'] == info['manifest_sha256'], '项目清单已变动，请刷新项目。')
    raw = S.file(root/'全矿模型.json', 8*1024**2).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == digest, '全矿模型与清单不一致。')
    scene = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=L.api().unique,
                       parse_constant=L.api().invalid_constant)
    validate(scene)
    return dict(info=dict(project=name, session_revision=info['session_revision']), scene=scene)
