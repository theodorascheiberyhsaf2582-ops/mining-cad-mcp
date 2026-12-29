"""Read-only overlays of synthetic sealed versions. No native files or working copies."""
import json
import unittest
from unittest.mock import patch

import test_cad_overview as fixture
import desk_navigation as nav
import sync_store as S


def row(i, **changes):
    data = dict(fixture.segment(i), airway_id=i, route=f'R{i}', segment=1, axis_layer=f'AX{i}',
                body=f'S{i}', shape='rectangle', section_xy_mm=[[0, 0], [1, 0], [1, 1], [0, 1]],
                u_axis=[1, 0, 0], v_axis=[0, 0, 1], equivalent=False,
                k_kg_m3=.01, fixed_flow_m3s=None, vent_area_m2=12)
    return dict(data, **changes)


def basis(rows):
    edges = [{'id': r['airway_id'], 'from': r['start_node'], 'to': r['end_node']} for r in rows]
    return dict(crs='教学平面', z_datum='教学高程', spec=dict(airways=edges), segments=rows)


class CadAtlas(unittest.TestCase):
    def setUp(self):
        fixture.CadOverview.setUp(self)
        self.call('project_create', dict(name='本矿'))

    def publish(self, name, rows, *, attach=True, **changes):
        # Augment the overview fixture before it hashes the model and seals the receipt.
        save = S.save
        def with_basis(path, doc):
            if path.name == 'model.json':
                doc.update(basis(rows))
                doc.update(changes)
            save(path, doc)

        with patch.object(S, 'save', side_effect=with_basis):
            model = fixture.CadOverview.publish(self, name, segments=rows)
        if attach:
            self.call('project_attach', dict(project='本矿', kind='mine', name=name, pin='b'*64))
        return model

    def selection(self, *names):
        home = self.desk.home()
        by_name = {s['session']: s for s in home['sessions']}
        return dict(workspace_id=home['workspace_id'], project='本矿',
                    items=[{k: by_name[n][k] for k in ('session', 'revision', 'no')} for n in names])

    def atlas(self, body):
        return self.call('desk_nav', dict(atlas=body))

    def test_order_one_catalog_no_live_read_and_no_private_fields(self):
        ctrl = dict(kind='door', state='open', position=.6, resistance_ns2_m8=2.1)
        a, b, ext = row(88, control=ctrl), row(7), row(11, role='external')
        self.publish('甲', [a, ext, b])
        self.publish('乙', [dict(b, shape='arch', k_kg_m3=.04), ext,
                           dict(a, saved_m3s=50, independent_m3s=99, airway_name='私有',
                                control=dict(ctrl, point_m=[1, 2, 3], basis='私有', notes='私有'))])
        body = self.selection('乙', '甲')
        with patch.object(self.desk, 'home', wraps=self.desk.home) as home, \
             patch.object(S, 'scan', side_effect=AssertionError), patch.object(S, 'status', side_effect=AssertionError), \
             patch.object(S, 'save', side_effect=AssertionError), patch.object(S, 'write', side_effect=AssertionError):
            result = self.atlas(body)
            home.assert_called_once_with()
        self.assertNotIn('私有', json.dumps(result, ensure_ascii=False))
        self.assertEqual(dict(result, items=body['items']), body)
        second, first = result['items']
        self.assertEqual(first['scope'], second['scope'])
        self.assertRegex(first['scope'], '^[0-9a-f]{64}$')
        self.assertEqual(first['ids'], [88, 7])
        self.assertEqual(second['ids'], [7, 88])
        for label in ('profiles', 'settings'):
            self.assertEqual(first[label][0], second[label][1])
            self.assertNotEqual(first[label][1], second[label][0])
        for item, out in zip(body['items'], result['items']):
            outline = self.call('desk_nav', dict(outline=dict(item, project='本矿', workspace_id=body['workspace_id'])))
            outline.pop('workspace_id')
            self.assertEqual(out, dict(item, **outline, scope=out['scope'], profiles=out['profiles'], frames=out['frames'], settings=out['settings']))

    def test_scope_requires_complete_directed_mapping_including_external(self):
        a, b = row(5), row(8, role='external')
        doc = dict(basis([a, b]), kind='network', teaching=True)
        sig = nav._atlas_scope(doc)
        self.assertTrue(sig)
        for key, value in dict(kind='report', teaching=False, crs='其他', z_datum='相对').items():
            self.assertNotEqual(nav._atlas_scope(dict(doc, **{key: value})), sig)
        for change in (dict(role='added'), dict(route='R3'), dict(segment=2), dict(axis_layer='X'),
                       dict(body='S3'), dict(start_node='9', end_node='8'), dict(airway_id=9)):
            alt = nav._atlas_scope(dict(doc, **basis([a, dict(b, **change)])))
            self.assertTrue(alt)
            self.assertNotEqual(alt, sig)
        surface = [nav._atlas_scope(dict(doc, spec=dict(doc['spec'], surface_elevation_m=x))) for x in (0, 100)]
        self.assertEqual(len(set([sig, *surface])), 3)
        edges = doc['spec']['airways']
        for changes in (dict(spec=None), dict(crs=''), dict(z_datum=None), dict(teaching=0),
                        dict(segments=[a, dict(b, body=None)]), dict(segments=[a, dict(b, end_node='1')]),
                        dict(spec=dict(airways=edges[:1])), dict(spec=dict(airways=[edges[0]]*2)),
                        dict(spec=dict(airways=[edges[0], dict(edges[1], id=True)]))):
            self.assertIsNone(nav._atlas_scope(dict(doc, **changes)))

    def test_profile_and_control_fields(self):
        ctrl = dict(kind='door', state='open', position=.25, resistance_ns2_m8=1)
        base = row(1, control=ctrl)
        variants = [base, dict(base, shape='arch'), dict(base, section_xy_mm=[[0, 1]]),
                    dict(base, u_axis=[0, 1, 0]), dict(base, v_axis=[0, 0, -1]), dict(base, equivalent=True),
                    dict(base, k_kg_m3=.02), dict(base, fixed_flow_m3s=20), dict(base, vent_area_m2=13)]
        variants += [dict(base, control=dict(ctrl, **c)) for c in
                     (dict(kind='regulator'), dict(state='closed'), dict(position=.5), dict(resistance_ns2_m8=2))]
        self.publish('设置', [dict(r, airway_id=n) for n, r in enumerate(variants, 1)])
        item, = self.atlas(self.selection('设置'))['items']
        self.assertEqual(len(set(item['profiles'])), 4)
        self.assertEqual(len(set(item['frames'])), 3)
        self.assertEqual(item['profiles'][0], item['profiles'][4])
        self.assertNotEqual(item['frames'][0], item['frames'][4])
        self.assertEqual(len(set(item['settings'])), 8)

    def test_schema_and_batch_membership_before_any_model_read(self):
        self.publish('甲', [row(1)])
        self.publish('乙', [row(1)], attach=False)
        body = self.selection('甲')
        a, b = self.selection('甲', '乙')['items']
        self.assertEqual(a['revision'], b['revision'])
        invalid = [None, {}, dict(body, workspace_id='x'), dict(body, project='乙'), dict(body, path='x'),
                   dict(body, items=()), dict(body, items=[]), dict(body, items=[a, a]), dict(body, items=[a, b]),
                   dict(body, items=[dict(a, session=str(i)) for i in range(13)])]
        invalid += [dict(body, items=[bad]) for bad in (None, {}, dict(a, no=True), dict(a, no=1.0),
                    dict(a, session=[]), dict(a, path='x'), dict(a, revision='0'*64), dict(a, no=2))]
        with patch.object(S, 'version', side_effect=AssertionError):
            for value in invalid:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    self.atlas(value)
            with self.assertRaises(ValueError):
                self.call('desk_nav', dict(atlas=body, view={}))
            self.call('desk_nav', dict(project='本矿', tabs=dict(show=[], hide=['mine'])))
            with self.assertRaisesRegex(ValueError, '隐藏'):
                self.atlas(body)

    def test_recheck_head_after_catalog_and_verify_model_digest(self):
        self.publish('甲', [row(1)])
        body, stale = self.selection('甲'), self.desk.home()
        model = self.publish('甲', [row(2)])
        with patch.object(self.desk, 'home', return_value=stale), self.assertRaises(ValueError):
            self.atlas(body)
        model.write_bytes(model.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError, '外部修改'):
            self.atlas(self.selection('甲'))

    def test_only_numeric_geometry_can_leave_the_store(self):
        for key, value in dict(start_m=['私有', 2, 3], end_m=[1, 2], width_m=True, height_m={'name':'私有'}).items():
            self.publish('异常', [row(1, **{key: value})])
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, '坐标或宽高'):
                self.atlas(self.selection('异常'))

    def test_sampling_budget_and_no_guessing(self):
        rows = [row(i) for i in range(1, 2801)]
        self.publish('抽样', rows)
        self.publish('全部', rows[:1400])
        self.publish('无基准', rows[:400], spec=None)
        self.publish('边界', [row(1, role='external')])
        self.publish('超额', [row(1)])
        names = ['抽样', '全部', '无基准', '边界']
        a, b, c, d = self.atlas(self.selection(*names))['items']
        self.assertEqual([a['scope'], c['scope'], d['scope']], [None]*3)
        self.assertTrue(b['scope'])
        self.assertEqual(a['ids'], list(range(1, 2801, 2)))
        self.assertEqual((a['total'], a['nodes']), (2800, 2801))
        for item in (a, b, c, d):
            for k in ('profiles', 'settings', 'lines'):
                self.assertEqual(len(item[k]), len(item['ids']))
        with self.assertRaisesRegex(ValueError, '3200'):
            self.atlas(self.selection(*names, '超额'))


if __name__ == '__main__':
    unittest.main()
