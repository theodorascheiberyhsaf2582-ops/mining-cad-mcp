"""Exercise project overviews against isolated, synthetic revision stores."""
from contextlib import closing
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / 'src/skills').is_dir():
    ROOT /= 'src'
for mod in ('3dmine-control', 'ventsim-control', 'solidcraft-control', 'hintcad-control', 'mining-cad'):
    sys.path.insert(0, str(ROOT / 'skills' / mod / 'scripts'))

from desk_api import Desk
import mine_link as L
import project_shelf
import sync_store as S


def segment(i):
    return dict(start_node=str(i), end_node=str(i+1), start_m=[i, 0, 1],
                end_m=[i+1, 0, 1], width_m=4, height_m=3)


class CadOverview(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root / 'local'),
                                     APPDATA=str(self.root / 'roaming')))
        self.work = self.root / '甲' / '工作区'
        self.desk = self.enterContext(closing(Desk(self.work, desktop=True)))
        self.call = self.desk.request

    def publish(self, session, day=1, segments=None):
        # The overview reads only sealed records. Identical releases in different
        # sessions intentionally share a digest. There is no editable working copy.
        root = self.desk.work / S.ROOT / session
        record = root / S.RECORD
        info = dict(name='同名矿', kind='network', teaching=False)
        head = (json.loads(record.read_bytes()) if record.exists() else
                dict(info, schema='mine-sync/1', session=session, copies={}, seed='a'*64,
                     source_sha256='b'*64, history=[]))
        history = head['history']
        no = len(history)+1
        entry = dict(no=no, key=f'v{no:06d}-0123456789ab', at=f'2026-01-{day:02d}T12:00:00+08:00')
        version = root / S.VERSIONS / entry['key']
        version.mkdir(parents=True)
        model = version / 'model.json'
        S.save(model, dict(info, schema='mine-sync-model/1', files={},
                           segments=[dict(segment(0), airway_id=88)] if segments is None else segments))
        receipt = dict(entry=entry, seed=head['seed'], files={'model.json': L.sha(model)},
                       parent=history[-1]['sha256'] if history else None)
        S.save(version / '回执.json', receipt)
        history.append(dict(entry, sha256=S.M.digest(receipt)))
        record.write_text(json.dumps(head), encoding='utf8')
        return model

    def spec(self, session):
        home = self.call('home', {})
        owner, = [p for p in home['projects'] if session in p['sessions']]
        item, = [s for s in home['sessions'] if s['session'] == session]
        return dict(project=owner['name'], session=session, workspace_id=home['workspace_id'],
                    revision=item['revision'], no=item['no'])

    def outline(self, spec, **changes):
        return self.call('desk_nav', dict(outline=dict(spec, **changes)))

    def test_project_membership_survives_equal_revision_and_source_ids(self):
        self.publish('东翼')
        self.publish('西翼')
        self.call('project_create', dict(name='本矿'))
        self.call('project_attach', dict(project='本矿', kind='mine', name='东翼', pin='b'*64))
        east, west = self.spec('东翼'), self.spec('西翼')
        self.assertEqual(east['revision'], west['revision'])
        self.assertEqual((east['project'], west['project']), ('本矿', '西翼'))
        self.assertNotIn('东翼', [p['name'] for p in self.desk.home()['projects']])
        self.assertEqual(self.outline(east)['lines'], [[0, 0, 1, 1, 0, 1, 4, 3]])
        with patch.object(S, 'status') as read:
            for other in ('西翼', '东翼', '不存在'):
                with self.subTest(project=other), self.assertRaises(ValueError):
                    self.outline(east, project=other)
            with self.assertRaises(ValueError):
                self.outline(east, session='西翼')
            read.assert_not_called()

    def test_recent_choices_exclude_newer_foreign_session_and_lost_assignment(self):
        self.call('project_create', dict(name='本矿'))
        for day, name in enumerate(('旧方案', '新方案', '其他矿'), 1):
            self.publish(name, day=day)
            if name != '其他矿':
                self.call('project_attach', dict(project='本矿', kind='mine', name=name, pin='b'*64))

        def recent():
            home = self.call('home', {})
            group, = [p for p in home['projects'] if p['name'] == '本矿']
            return [s['session'] for s in home['sessions'] if s['session'] in group['sessions']]

        self.assertEqual(recent(), ['新方案', '旧方案'])
        old = self.spec('新方案')
        view = dict(project='本矿', page='mine', item='旧方案')
        saved = self.call('desk_nav', dict(view=view))
        link = project_shelf.linkpath(self.work, 'mine', '新方案')
        link.write_text('{', encoding='utf8')
        self.assertEqual(recent(), ['旧方案'])
        with self.assertRaises(ValueError):
            self.outline(old)
        for item in ('其他矿', '新方案'):
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.call('desk_nav', dict(view=dict(view, item=item)))
        self.assertEqual(self.call('desk_nav', {}), saved)

    def test_switch_same_names_and_revisions_keeps_navigation_and_previews_local(self):
        self.publish('一号')
        before = self.spec('一号')
        view = dict(project='一号', page='mine', item='一号')
        saved = self.call('desk_nav', dict(view=view))
        other = self.root / '乙' / '工作区'
        other.mkdir(parents=True)
        self.desk.switch(other)
        self.publish('一号')
        after = self.spec('一号')
        self.assertNotEqual(before['workspace_id'], after['workspace_id'])
        self.assertEqual(dict(before, workspace_id=after['workspace_id']), after)
        self.assertEqual(self.call('desk_nav', {}), {})
        with self.assertRaises(ValueError):
            self.outline(before)
        self.assertEqual(self.outline(after)['workspace_id'], after['workspace_id'])
        self.call('desk_nav', dict(view=dict(view, page='about', item='')))
        self.desk.switch(self.work)
        self.assertEqual(self.call('desk_nav', {}), saved)
        self.assertEqual(self.outline(before)['workspace_id'], before['workspace_id'])

    def test_only_current_revision_and_complete_request_can_read_geometry(self):
        self.publish('主巷')
        prior = self.spec('主巷')
        self.publish('主巷', day=2, segments=[dict(segment(2), airway_id=76)])
        current = self.spec('主巷')
        self.assertEqual(current['no'], 2)
        self.assertEqual(self.outline(current)['lines'], [[2, 0, 1, 3, 0, 1, 4, 3]])
        missing = dict(current)
        del missing['workspace_id']
        for bad in (missing, prior, dict(current, no=1), dict(current, no=True),
                    dict(current, revision=prior['revision']), dict(current, path='x')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.outline(bad)

    def test_empty_project_and_external_only_never_borrow_another_preview(self):
        self.call('project_create', dict(name='空项目'))
        self.publish('实体')
        self.publish('外部', segments=[dict(segment(5), role='external')])
        with self.assertRaises(ValueError):
            self.outline(self.spec('实体'), project='空项目')
        result = self.outline(self.spec('外部'))
        self.assertEqual((result['total'], result['nodes'], result['lines']), (0, 0, []))
        self.assertEqual(result['ids'], [])

    def test_outline_preserves_nonsequential_ids_across_external_gap(self):
        self.publish('实体', segments=[dict(segment(4), airway_id=88),
                                      dict(segment(5), airway_id=23, role='external'),
                                      dict(segment(6), airway_id=7)])
        result = self.outline(self.spec('实体'))
        self.assertEqual(result['ids'], [88, 7])
        self.assertEqual(result['lines'], [[4, 0, 1, 5, 0, 1, 4, 3], [6, 0, 1, 7, 0, 1, 4, 3]])

    def test_outline_rejects_invalid_or_ambiguous_ids_before_sampling(self):
        for bad in ({}, *(dict(airway_id=i) for i in (0, -1, True, 2.5, '8', 2**53, 88)),
                    dict(airway_id=88, role='external')):
            with self.subTest(bad=bad):
                self.publish('错误', segments=[dict(segment(0), airway_id=88), dict(segment(1), **bad)])
                with self.assertRaisesRegex(ValueError, '风路号'):
                    self.outline(self.spec('错误'))
        rows = [dict(segment(i), airway_id=3000-i) for i in range(1401)]
        rows[1]['airway_id'] = rows[0]['airway_id']
        self.publish('遗漏', segments=rows)
        with self.assertRaisesRegex(ValueError, '风路号'):
            self.outline(self.spec('遗漏'))

    def test_sampling_counts_full_physical_network_without_live_scan(self):
        rows = [dict(segment(i), airway_id=9000-i) for i in range(2801)]
        rows.insert(0, dict(segment(9999), role='external', airway_id=17))
        self.publish('网络', segments=rows)
        spec = self.spec('网络')
        with patch.object(S, 'scan', side_effect=AssertionError('read live copy')):
            result = self.outline(spec)
        self.assertEqual((result['total'], result['nodes']), (2801, 2802))
        self.assertEqual(result['revision'], spec['revision'])
        self.assertTrue(0 < len(result['lines']) <= 1400)
        self.assertTrue(all(len(row) == 8 and 0 <= row[0] < 2801 for row in result['lines']))
        self.assertEqual([row[0] for row in result['lines']], list(range(0, 2801, 3)))
        self.assertEqual(result['ids'], [9000-row[0] for row in result['lines']])
        self.assertEqual(result['ends'], [[str(line[0]), str(line[0]+1)] for line in result['lines']])
        self.assertEqual(result['wind'], [None] * len(result['ids']))

    def test_preview_only_shares_saved_direction_and_keeps_it_in_sample_order(self):
        values = [None, True, -1.945, 0, 0.5, -1e-8, '1', 0.0000001, 1.001e-7]
        physical = [dict(segment(i), airway_id=900-i, saved_m3s=q, independent_m3s=-42)
                    for i, q in enumerate(values)]
        self.publish('封存方向', segments=physical[:2] + [dict(segment(99), role='external',
                     airway_id=17, saved_m3s=4)] + physical[2:])
        result = self.outline(self.spec('封存方向'))
        self.assertEqual(result['ids'], [900-i for i in range(len(values))])
        self.assertEqual(result['wind'], [None, None, 'reverse', 'zero', 'forward',
                                         'trace', None, 'trace', 'forward'])
        self.assertNotIn('1.945', json.dumps(result))
        self.assertNotIn('independent_m3s', result)

    def test_node_ids_are_not_coerced_or_truncated_into_false_neighbours(self):
        self.publish('节点', segments=[
            dict(segment(0), airway_id=40, start_node='10', end_node=10),
            dict(segment(1), airway_id=8, start_node='X'*200, end_node='A\nB'),
            dict(segment(2), airway_id=9, start_node=2**53, end_node='\t'),
            dict(segment(3), airway_id=35, start_node='港口', end_node='负一层'),
        ])
        result = self.outline(self.spec('节点'))
        self.assertEqual(result['ids'], [40,8,9,35])
        self.assertEqual(result['ends'], [['10', 10], [None,None], [None,None], ['港口','负一层']])


    def test_damaged_record_and_changed_model_leave_healthy_project_available(self):
        self.publish('正常')
        good = self.spec('正常')
        model = self.publish('损坏')
        bad = self.spec('损坏')
        model.write_bytes(model.read_bytes()+b' ')
        with self.assertRaises(ValueError):
            self.outline(bad)
        record = self.work / S.ROOT / '损坏' / S.RECORD
        head = json.loads(record.read_bytes())
        head['history'][-1]['at'] = None
        for raw in (json.dumps(head).encode(), b'{'):
            with self.subTest(raw=raw[:10]):
                record.write_bytes(raw)
                self.assertEqual([s['session'] for s in self.desk.home()['sessions']], ['正常'])
                self.assertEqual(self.outline(good)['total'], 1)
                with self.assertRaises(ValueError):
                    self.outline(bad)
                self.assertEqual(record.read_bytes(), raw)



class PackedDesktopStyles(unittest.TestCase):
    def test_desktop_indent_removal_keeps_line_numbers_and_string_whitespace(self):
        import desk_api
        lean=desk_api._desktop_script
        code="  const text='  a  b ';\n    return\n\t   / x /.test(text);\n"
        self.assertEqual(lean(code),"const text='  a  b ';\nreturn\n/ x /.test(text);\n")
        for data in ["  const t=`a\n   b`;", "  const t='a" + chr(92) + "\n    b';", "  a\r\n    b"]:
            self.assertEqual(lean(data),data)
        self.assertEqual(lean("  // local note\n  run('// text');"),"\nrun('// text');")
        for code in ["/*\n// */ run();", "// notice\u2028run();","// notice\u2029run();",
                     "//# sourceURL=demo.js","// Copyright Local", "// SPDX-License-Identifier: MIT",
                     "var a='value'; // ok", "const v={} / 2;"]:
            self.assertEqual(lean(code),code)
        source=(desk_api.HERE/'desk_marks.js').read_text('utf8')
        page=desk_api.html()
        self.assertIn(lean(source),page)
        self.assertIn((desk_api.HERE/'vendor'/'three.min.js').read_text('utf8'),page)
        self.assertLess(len(page.encode('utf8'))+8192,2*1024**2)
        self.assertIn(source,desk_api.html(snapshot={'ok':1},desktop=True))
        self.assertIn(lean(source),desk_api.html(desktop=True))

    def test_only_trusted_styles_are_packed_and_all_have_their_original_text_and_order(self):
        import base64
        import gzip
        import desk_api
        page=desk_api.html(desktop=True)
        plain=desk_api.html()
        tag='<script id="desktopCSS" type="application/octet-stream">'
        self.assertNotIn(tag,plain)
        self.assertNotIn(tag,desk_api.html(snapshot={'name':'solo'}))
        self.assertNotIn(tag,desk_api.html(snapshot={'name':'solo'},desktop=True))
        self.assertEqual(page.count(tag),1)
        self.assertEqual(page,desk_api.html(desktop=True))
        self.assertIn("connect-src 'none'",page)
        self.assertIn('data-bundled-graphics="preload"',page)
        encoded=page.split(tag,1)[1].split('</script>',1)[0]
        data=json.loads(gzip.decompress(base64.b64decode(encoded,validate=True)))
        self.assertEqual(len(data),7)
        for name,s in zip(('cadStyle','deskBase','deskShelf'),data[:3]):
            marker='<style id="'+name+'">'
            self.assertIn(marker+'</style>',page)
            self.assertEqual(plain.split(marker,1)[1].split('</style>',1)[0],s)
        self.assertIn('<style id="deskWind"></style>', page)
        self.assertNotIn('id="deskWind"', plain)
        self.assertIn('<style>'+data[3]+'</style>', plain)
        skin='<template id="cadSkin">'
        self.assertEqual(page.count(skin+'<style></style></template>'),1)
        self.assertEqual(plain.split(skin,1)[1].split('</template>',1)[0],data[6])
        self.assertEqual(data[6],(desk_api.HERE/'cad_skin.css').read_text('utf8'))
        for name,s in zip(('yxShell','overlayShell'),data[4:6]):
            tag='<template id="'+name+'"><style>'
            self.assertEqual(page.count(tag+'</style>'),1)
            self.assertEqual(plain.split(tag,1)[1].split('</style>',1)[0],s)
        self.assertTrue(all(s.strip() and '<script' not in s.lower() for s in data))
        self.assertIn('id="deskWait"',page)
        # Include room for body attributes supplied by the desktop host.
        self.assertLess(len(page.encode('utf-16-le'))+8192,2*1024**2)

    def test_broken_or_duplicate_style_anchor_does_not_produce_a_partial_page(self):
        import desk_api
        single=''.join('<style id="'+k+'">test</style>' for k in ('cadStyle','deskBase','deskShelf','deskWind'))
        single+='<template id="yxShell"><style>demo</style></template>'
        single+='<template id="overlayShell"><style>overlay</style></template>'
        single+='<template id="cadSkin"><style>panel</style></template>'
        desk_api._pack_styles(single)
        for bad in ('',single+single,single.replace('deskBase','unused'),single.replace('test',''),
                    single.replace('demo','<script>'),single.replace('demo','</template>'),
                    single.replace('overlayShell','lost'),single.replace('cadSkin','lost')):
            with self.assertRaises(ValueError):
                desk_api._pack_styles(bad)


if __name__ == '__main__':
    unittest.main()
