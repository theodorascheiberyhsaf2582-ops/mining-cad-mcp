"""One-preset exchange tests use a disposable library and a synthetic workspace."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/mining-cad/scripts'))
import desk_api
import cad_style_transfer as transfer
import cad_styles_store as store
import cad_appearance as ink
import cad_trial
from desk_navigation import workspace_id


class Exchange(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.workspace = self.root/'示例'
        self.workspace.mkdir()
        self.library = self.root/'styles'
        self.library.mkdir()
        self.enterContext(patch.object(store, '_folder', return_value=self.library))
        self.desk = object.__new__(desk_api.Desk)
        self.desk.desktop = False
        self.desk.work = self.workspace

    def call(self, op, scope, **params):
        return self.desk.export(dict(kind='cad_preset_transfer', op=op, scope=scope,
                                     workspace_id=workspace_id(self.workspace), **params))

    def library_call(self, **params):
        return self.desk.export(dict(kind='cad_style_library', **params))

    def add(self, scope, name, data):
        lib = self.library_call(op='list')
        return self.library_call(op='save', name=name, scope=scope, data=data,
                                 replace=False, revision=lib['revision'])

    def export(self, index, scope, name, include=False):
        r = self.call('file_save',scope,name=name,revision=index['revision'],include_text=include)
        p = Path(r['file'])
        self.assertEqual(p.parent, self.workspace/'工作台导出')
        self.assertNotIn(name,p.name)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),r['sha256'])
        self.assertEqual(p.stat().st_size,r['size'])
        return p

    def test_default_excludes_name_and_text_and_pins_one_row(self):
        data = dict(border='corner', color='#445566', banner='示例公司', reference='TJ-02')
        self.add('legend','不得带出',{'heading':'非本条'})
        index = self.add('frame','甲矿图签',data)
        p = self.export(index,'frame','甲矿图签')
        raw = p.read_text('utf8')
        self.assertEqual(json.loads(raw),dict(schema=transfer.SCHEMA,scope='frame',name='图框样式',
                                              data={'border':'corner','color':'#445566'}))
        for word in ['示例公司','TJ-02','甲矿','不得带出','非本条',str(self.workspace),index['revision']]:
            self.assertNotIn(word,raw)
        q = self.export(index,'frame','甲矿图签',True)
        self.assertNotEqual(p,q)
        self.assertEqual(self.call('file_read','frame',text='\ufeff'+q.read_text('utf8')),
                         dict(ok=True, scope='frame', name='甲矿图签',data=data))
        self.assertEqual(index,self.library_call(op='list'))

    def test_legend_text_and_unbacked_sync_on_are_omitted_but_sync_off_survives(self):
        data = {'heading':'说明','items':{'A':{'label':'指定矿区'},'B':{'label':'风路名称','sync':True},
                                     'C':{'label':'留外观','color':'#134599','sync':True},
                                     'D':{'sync':False},'E':{'weight':'bold'},
                                     'F':{'label':'私有文字','sync':False},
                                     'G':{'weight':'bold','sync':True}}}
        index = self.add('legend','说明样式',data)
        p = self.export(index,'legend','说明样式')
        expected = {'items':{'C':{'color':'#134599','sync':True},'D':{'sync':False},
                             'E':{'weight':'bold'},'F':{'sync':False},'G':{'weight':'bold'}}}
        self.assertEqual(self.call('file_read','legend',text=p.read_text('utf8'))['data'],expected)
        q = self.export(index,'legend','说明样式',True)
        self.assertEqual(json.loads(q.read_text('utf8'))['data'],data)

    def test_explicit_off_only_is_exportable_and_still_requires_a_boolean(self):
        data = {'items':{'DESIGN_LINE':{'sync':False}}}
        index = self.add('legend','仅解除联动',data)
        raw = self.export(index,'legend','仅解除联动').read_text('utf8')
        self.assertEqual(self.call('file_read','legend',text=raw)['data'],data)
        for invalid in ('0','null','"false"'):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                self.call('file_read','legend',text=raw.replace('false',invalid))
        self.assertEqual(self.library_call(op='list'),index)

    def test_anonymous_transfer_releases_only_the_requested_main_stroke(self):
        source = {'heading':'来源标题','items':{'DESIGN_LINE':{'label':'来源名称','weight':'bold','sync':False},
                                              'EXISTING_GROUND':{'weight':'bold'}}}
        index = self.add('legend','来源样式',source)
        raw = self.export(index,'legend','来源样式').read_text('utf8')
        expected = {'items':{'DESIGN_LINE':{'weight':'bold','sync':False},
                             'EXISTING_GROUND':{'weight':'bold'}}}
        self.assertEqual(json.loads(raw),dict(schema='mining-cad-preset/1',scope='legend',
                                              name='图例样式',data=expected))
        target = {'heading':'本机标题','items':{'DESIGN_LINE':{'sync':True,'width':35,'label':'本机设计线'},
                                              'EXISTING_GROUND':{'sync':True,'width':20}}}
        other = self.root/'receiver'
        other.mkdir()
        with patch.object(store,'_folder',return_value=other):
            before = self.add('legend','原图例',target)
            view = self.call('file_read','legend',text=raw)
            self.assertEqual(self.library_call(op='list'),before)
            saved = self.add('legend','接收副本',view['data'])
            self.assertEqual(saved['items'][0]['data'],target)
            again = self.export(saved,'legend','接收副本').read_text('utf8')
            self.assertEqual(again,raw)
            merged = cad_trial._merge(target,transfer.inspect('legend',again)['data'])
        self.assertEqual(self.library_call(op='list'),index)
        self.assertEqual(merged,{'heading':'本机标题','items':{
            'DESIGN_LINE':{'width':35,'label':'本机设计线','weight':'bold','sync':False},
            'EXISTING_GROUND':{'sync':True,'width':20,'weight':'bold'}}})
        stroke = dict(type='path',layer='DESIGN_LINE',color='#112233',width=.20,xy=[(1,2),(3,4)])
        sheet = dict(code='RD-02-0001',ops=[stroke,dict(stroke,layer='LEGEND'),
                     dict(type='text',layer='LEGEND_TEXT',value='设计横断线',x=340,y=60,
                          align='start',size=3.,bold=False)])
        def painted(legend):
            return ink.apply(sheet,dict(layers={'DESIGN_LINE':{'width':70}},legend=legend))['ops']
        self.assertEqual(painted(target)[0]['width'],.35)
        main, sample, label = painted(merged)
        self.assertEqual((main['width'], sample['width']),(.70,.35))
        self.assertEqual((label['value'], label['bold']),('本机设计线',True))
        self.assertEqual(stroke['width'],.20)

    def test_text_only_stays_local_until_chosen(self):
        idx = self.add('frame','仅文字',{'banner':'课堂测试'})
        with self.assertRaisesRegex(ValueError,'去除文字'):
            self.export(idx,'frame','仅文字')
        self.assertFalse((self.workspace/'工作台导出').exists())
        self.assertTrue(self.export(idx,'frame','仅文字',True).is_file())

    def test_read_is_not_save_and_import_refuses_overwrite(self):
        data = {'FOCUS_NODE':{'color':'#486377','symbol':'diamond'}}
        index = self.add('layers','Plan A',data)
        p = self.export(index,'layers','Plan A',True)
        view = self.call('file_read','layers',text=p.read_text('utf8'))
        self.assertEqual(view['data'],data)
        self.assertEqual(index,self.library_call(op='list'))
        with self.assertRaisesRegex(ValueError,'同名样式'):
            self.add('layers','plan a',view['data'])
        saved = self.add('layers','Plan A (2)',view['data'])
        self.assertEqual([x['name'] for x in saved['items']],['Plan A','Plan A (2)'])
        with self.assertRaisesRegex(ValueError,'另一窗口'):
            self.export(index,'layers','Plan A')
        self.assertEqual([p],list(p.parent.iterdir()))

    def test_malformed_input_size_and_wrong_scope_never_write(self):
        base = dict(schema=transfer.SCHEMA,scope='frame',name='图签',data={'accent':'#2c3e56'})
        valid = json.dumps(base,ensure_ascii=False)
        with self.assertRaisesRegex(ValueError,'图框'):
            self.call('file_read','legend',text=valid)
        for text in ['{}','null','{','[[]]','1e400','NaN','\udcff','{'*6000,
                     ' '*transfer.LIMIT+'{}', '矿'*(transfer.LIMIT//2),
                     valid.replace('"name":','"name":"A","name":'),
                     valid.replace('"accent":','"accent":"#00ff00","accent":')]:
            with self.subTest(n=len(text)), self.assertRaises(ValueError):
                self.call('file_read','frame',text=text)
        for patch_data in [dict(schema='other'),dict(scope=['frame']),dict(scope='incorrect'),
                           dict(name='constructor'),dict(path='sample.json'),dict(data={}),
                           dict(data={'__proto__':{}}),dict(data={'color':'blue'}),
                           dict(data={'border':'<frame>'}),dict(data={'banner':' 说明 '})]:
            with self.subTest(data=patch_data), self.assertRaises(ValueError):
                self.call('file_read','frame',text=json.dumps(base|patch_data))
        self.assertFalse(list(self.library.iterdir()))
        self.assertFalse(list(self.workspace.iterdir()))

    def test_checks_glyphs_without_creating_library(self):
        text = json.dumps(dict(schema=transfer.SCHEMA,scope='frame',name='A',data={'banner':'印刷字'}))
        with patch.object(ink,'check_lettering',side_effect=ValueError('印刷字体不可用')):
            with self.assertRaisesRegex(ValueError,'字体'):
                self.call('file_read','frame',text=text)
        self.assertFalse(list(self.library.iterdir()))

    def test_workspace_binding_and_file_name_do_not_come_from_input(self):
        idx = self.add('frame','测试',dict(color='#c34719'))
        args = dict(kind='cad_preset_transfer', op='file_save', scope='frame', name='测试',
                    revision=idx['revision'],include_text=False,workspace_id=workspace_id(self.workspace))
        for invalid in [dict(include_text=1),dict(workspace_id='stale'),dict(path='other.json'),
                        dict(data={}),dict(scope='other'),dict(op='overwrite')]:
            with self.subTest(change=invalid), self.assertRaises(ValueError):
                self.desk.export(args|invalid)
        self.assertFalse(list(self.workspace.iterdir()))
        self.desk.desktop=True
        r=self.desk.export(args)
        self.assertTrue(r['desktop'])
        self.assertEqual(Path(r['file']).parent,self.workspace/'工作台导出')


if __name__ == '__main__':
    unittest.main()
