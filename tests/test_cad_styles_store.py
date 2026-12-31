"""Use only disposable profiles, including in subprocesses. No project or live host."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
SRC = HERE if (HERE/'cad_styles_store.py').is_file() else HERE.parent/'skills/mining-cad/scripts'
sys.path.insert(0,str(SRC))
import cad_styles_store as store


def validate(scope, data):
    if set(data) != {'text'} or type(data['text']) is not str or not data['text'].strip():
        raise ValueError('内容不合法。')
    return dict(text=data['text'].strip())


def call(**args):
    return store.service(args,validate)


def current():
    return call(op='list')


def save(revision, name='标准 A3', scope='frame', text='内容'):
    return call(op='save',revision=revision,scope=scope,name=name,data=dict(text=text))


def remove(revision,name='标准 A3',scope='frame'):
    return call(op='remove',revision=revision,name=name,scope=scope)


class StylesStore(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.local = self.root/'本机设置'
        self.enterContext(patch.dict(os.environ,LOCALAPPDATA=str(self.local),
                                     APPDATA=str(self.root/'roam'), USERPROFILE=str(self.root/'profile')))
        self.path = self.local/'MiningCAD'/'CadStyles'/'library.json'
        self.empty = current()['revision']

    def test_empty_list_and_invalid_arguments_are_read_only(self):
        self.assertRegex(self.empty,'^[a-f0-9]{64}$')
        self.assertEqual(current(),dict(ok=True,revision=self.empty,items=[]))
        spec=dict(op='save',scope='frame',name='标准',data={'text':'甲'},revision=self.empty)
        for args in [None,[],{},dict(op='list',path='mine'),dict(op='list',revision=self.empty),
                     dict(spec,path='X'),dict(spec,scope='all'),dict(spec,op='remove'),
                     dict(spec,op='clear'),dict(spec,revision='0'),dict(spec,revision=None),
                     dict(spec,revision='A'*64),dict(spec,data=[]),dict(spec,data={}),
                     dict(spec,data={1:0}),dict(spec,data={'text':'甲'*23000})]:
            with self.assertRaises(ValueError):
                store.service(args,validate)
        self.assertFalse(self.local.exists())

    def test_casefold_scope_normalization_and_isolation(self):
        spec=dict(op='save',scope='legend',name='图例 e\u0301',data={'text':'  蓝色 '},revision=self.empty)
        first=store.service(spec,validate)
        self.assertEqual(first['items'],[dict(scope='legend',name='图例 é',data=dict(text='蓝色'))])
        self.assertEqual(spec['data']['text'],'  蓝色 ')
        self.assertEqual(first['revision'],hashlib.sha256(self.path.read_bytes()).hexdigest())
        first['items'][0]['data']['text']='仅客户端'
        self.assertEqual(current()['items'][0]['data']['text'],'蓝色')
        second=save(first['revision'],'图例 É','legend','红色')
        third=save(second['revision'],'图例 é','layers','绿色')
        self.assertEqual([r['data']['text'] for r in current()['items']],['红色','绿色'])
        with patch.dict(os.environ,LOCALAPPDATA=str(self.root/'另一个用户')):
            self.assertEqual(current()['items'],[])
        self.assertEqual(remove(third['revision'],'图例 é','legend')['items'],third['items'][1:])
        self.assertEqual(list(self.local.rglob('*.json')),[self.path])
        self.assertFalse((self.root/'roam').exists())

    def test_writer_can_require_explicit_overwrite_of_equivalent_names(self):
        first = save(self.empty, 'Straße')
        args = dict(op='save', name='STRASSE', revision=first['revision'], scope='frame', data={'text': '新版'})
        for val in (False, None, 0, 1, 'true'):
            with self.assertRaises(ValueError):
                call(**args, replace=val)
            self.assertEqual(current(), first)
        newer = call(**args, replace=True)
        self.assertEqual(newer['items'], [dict(scope='frame',name='STRASSE',data={'text':'新版'})])
        with self.assertRaises(ValueError):
            call(**args, replace=True)
        with self.assertRaises(ValueError):
            call(op='remove', name='STRASSE', revision=newer['revision'], scope='frame', replace=True)

    def test_conflicts_noop_and_clear_prevent_aba(self):
        a=save(self.empty)
        with patch.object(store,'_commit',side_effect=AssertionError('unnecessary write')):
            self.assertEqual(save(a['revision']),a)
        b=remove(a['revision'],'标准 a3')
        self.assertNotEqual(self.empty,b['revision'])
        c=save(b['revision'])
        self.assertEqual(a['items'],c['items'])
        self.assertNotEqual(a['revision'],c['revision'])
        for revision in (self.empty,a['revision'],b['revision']):
            for action in (save,remove):
                with self.assertRaisesRegex(ValueError,'另一窗口'):
                    action(revision)
        with self.assertRaisesRegex(ValueError,'找不到'):
            remove(c['revision'],'未知')
        self.assertEqual(current(),c)

    def test_names_and_data_limits(self):
        for name in ('',None,False,'图纸'+'甲'*39,' abc','abc ','.a','..','1.','./b','图纸\n',
                     '图\u200b纸','a\u202e','\ud800','a:b','<img>','A\\B','a*','__proto__','constructor'):
            with self.assertRaises(ValueError):
                save(self.empty,name)
        cycle=[];cycle.append(cycle)
        spec=dict(op='save',scope='frame',name='标准',revision=self.empty)
        for value in (float('inf'),float('nan'),2**53,cycle,object(),b'bytes',(),{1:2},
                      {'__proto__':{}},'x'*store.MAX_DATA,'\udfff'):
            with self.assertRaises(ValueError):
                store.service(dict(spec,data=dict(x=value)),lambda _,x:x)
        for invalid in (None, [], {'x':'a'*store.MAX_DATA}):
            with self.assertRaises(ValueError):
                store.service(dict(spec,data=dict(text='ok')),lambda _,x:invalid)
        self.assertFalse(self.path.exists())

    def test_capacity_per_scope_and_byte_budget(self):
        rev=self.empty
        for scope in store.SCOPES:
            for i in range(24):
                rev=save(rev,'样式'+str(i),scope)['revision']
            with self.assertRaisesRegex(ValueError,'24'):
                save(rev,'超额',scope)
        self.assertEqual(len(current()['items']),72)
        revised=save(rev,'样式0','layers','大'*17500)
        self.assertLess(len(store._encode(revised)),110000)
        with self.assertRaisesRegex(ValueError,'106 KiB'):
            save(revised['revision'],'样式1','layers','大'*18500)
        self.assertEqual(current(),revised)

    def test_corrupt_never_repaired_or_replaced(self):
        a=save(self.empty)
        record=json.loads(self.path.read_bytes())
        row=record['items'][0]
        wrong=[b'',b'{',b'\xff',b'{"items":[],"items":[]}',b'['*1200+b']'*1200,
               b' '* (store.MAX_BYTES+1),store._encode(dict(record,extra=True)),
               store._encode(dict(record,stamp='wrong')),store._encode(dict(record,schema='future')),
               store._encode(dict(record,items=[row,dict(row,name=row['name'].lower())])),
               store._encode(dict(record,items=[dict(row,data=dict(text='  not normalized '))])),
               store._encode(dict(record,items=[dict(row,data=dict(unknown=True))])),
               store._encode(dict(record,items=[dict(row,scope='all')])),
               store._encode(dict(record,items=[dict(row,name=str(i)) for i in range(25)]))]
        for raw in wrong:
            self.path.write_bytes(raw)
            for operation in (current,lambda:save(a['revision']),lambda:remove(a['revision'])):
                with self.assertRaisesRegex(ValueError,'保留'):
                    operation()
                self.assertEqual(self.path.read_bytes(),raw)

    def test_filesystem_policy(self):
        for local in ('../relative','relative',str(self.root/'bad'/'..'/'redirected'),'//host/share'):
            with patch.dict(os.environ,LOCALAPPDATA=local),self.assertRaises(ValueError):
                current()
        self.path.mkdir(parents=True)
        with self.assertRaises(ValueError):
            current()
        self.path.rmdir()
        first=save(self.empty)
        lock=self.path.parent/'lock.dat'
        lstat=Path.lstat
        for f in (self.path,lock,self.path.parent,self.local):
            def redirected(path):
                if path!=f:return lstat(path)
                return SimpleNamespace(st_mode=lstat(path).st_mode,st_nlink=1,
                                       st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            with patch.object(Path,'lstat',redirected), self.assertRaises(ValueError):
                remove(first['revision'])
        for f in (self.path,lock):
            def linked(path):
                if path!=f:return lstat(path)
                return SimpleNamespace(st_mode=lstat(path).st_mode,st_nlink=2,st_file_attributes=0)
            with patch.object(Path,'lstat',linked),self.assertRaises(ValueError):
                remove(first['revision'])
        mode=self.path.stat().st_mode
        try:
            self.path.chmod(stat.S_IREAD)
            self.assertEqual(current(),first)
            with self.assertRaises((ValueError,PermissionError)):
                remove(first['revision'])
        finally:
            self.path.chmod(mode)
        self.assertEqual(current(),first)

    def test_failed_write_preserves_old_file_and_retries_brief_windows_contention(self):
        first=save(self.empty)
        for operation in ('fsync','replace'):
            with patch.object(os,operation,side_effect=PermissionError),self.assertRaises(PermissionError):
                remove(first['revision'])
            self.assertEqual(current(),first)
            self.assertEqual(list(self.path.parent.glob('*.tmp')),[])
        old_replace=os.replace
        attempts=[]
        def intermittent(src,dest):
            attempts.append(1)
            self.assertEqual(current(),first)
            if len(attempts)<3:raise PermissionError
            old_replace(src,dest)
        with patch.object(os,'replace',intermittent):
            after=remove(first['revision'])
        self.assertEqual(len(attempts),3)
        self.assertEqual(current(),after)

    def test_external_replacement_is_preserved(self):
        first=save(self.empty)
        def interfere(fd):
            self.path.write_bytes(b'changed outside the service')
        with patch.object(os,'fsync',side_effect=interfere),self.assertRaises(ValueError):
            remove(first['revision'])
        self.assertEqual(self.path.read_bytes(),b'changed outside the service')

    def test_incompatible_normalizer_and_busy_writer(self):
        a=save(self.empty)
        spec=dict(op='save',scope='legend',name='小图例',revision=a['revision'],data=dict(text='a'))
        with self.assertRaisesRegex(ValueError,'再次校验'):
            store.service(spec,lambda scope,data:dict(text=data['text']+'!'))
        with store._locked(self.path.parent),patch.object(store,'WAIT',0):
            self.assertEqual(current(),a)
            with self.assertRaisesRegex(ValueError,'正在保存'):
                remove(a['revision'])
        self.assertEqual(current(),a)
        self.assertEqual(remove(a['revision'])['items'],[])

    @unittest.skipUnless(os.name=='nt','Windows publication never overwrites a newly claimed name')
    def test_unexpected_first_file_appears_during_publish(self):
        rename=os.rename
        def claim(temp,target):
            self.path.write_bytes(b'created by another application')
            rename(temp,target)
        with patch.object(os,'rename',side_effect=claim),self.assertRaisesRegex(ValueError,'另一窗口'):
            save(self.empty)
        self.assertEqual(self.path.read_bytes(),b'created by another application')
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])

    def test_two_processes_one_winner_and_live_visibility(self):
        # Both readers obtain the same revision before either can attempt publication.
        worker = """
import sys
sys.path.insert(0,sys.argv[1])
from cad_styles_store import service
v=lambda scope,data:data
rev=service(dict(op='list'),v)['revision']
print(rev,flush=True)
input()
try:
    service(dict(op='save',scope='layers',name=sys.argv[2],data=dict(text='value'),revision=rev),v)
    print('saved',flush=True)
except ValueError as error:
    print('stale' if '另一窗口' in str(error) else 'failed',flush=True)
input()
print(service(dict(op='list'),v)['revision'])
"""
        with ExitStack() as stack:
            clients=[stack.enter_context(subprocess.Popen(
                [sys.executable,'-I','-B','-X','utf8','-c',worker,str(SRC),name],
                cwd=self.root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                text=True,encoding='utf8')) for name in ('甲','乙')]
            self.assertEqual([p.stdout.readline().strip() for p in clients],[self.empty]*2)
            for p in clients:
                p.stdin.write('\n');p.stdin.flush()
            self.assertEqual(sorted(p.stdout.readline().strip() for p in clients),['saved','stale'])
            entry=current()
            self.assertEqual(len(entry['items']),1)
            winner=entry['items'][0]['name']
            self.assertIn(winner,('甲','乙'))
            new=save(entry['revision'],'另一个样式')
            for p in clients:
                output,_=p.communicate('\n',timeout=15)
                self.assertEqual(output.strip(),new['revision'])
                self.assertEqual(p.returncode,0)


if __name__=='__main__':
    unittest.main()
