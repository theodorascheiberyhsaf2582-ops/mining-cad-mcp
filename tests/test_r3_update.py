"""Exercise the generated r3 updater using disposable, miniature releases only."""
import importlib.util
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock
import zipfile


TOOLS=Path(__file__).resolve().parents[1]/'tools'


def load(path):
    spec=importlib.util.spec_from_file_location(path.stem,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b=load(TOOLS/'build_r3_update.py')


def populate(root,rows):
    for key,data in rows.items():
        dest=root/key
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)


def hashes(rows):
    return {k:b.digest(v) for k,v in rows.items()}


def tree(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}


class R3(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source=self.tmp/'源码'
        self.target=self.tmp/'预发布'
        self.base=self.tmp/'原清单.json'
        self.roots={}
        self.old={}
        common={'manage.py':b'manager','skills/3dmine-control/runtime/python.exe':b'runtime',
                b.EXE:b'old desk',b.UI+'desk_api.py':b'old module'}
        for name in b.EDIT:
            common.setdefault(name,b'unchanged')
        for kind in ('Portable','Complete'):
            root=self.roots[kind]=self.tmp/kind
            files=dict(common)
            if kind=='Complete':
                files.update({'打开教程.html':b'guide','教程/1.txt':b'lesson'})
            raw=self.old[kind]=b.encode(dict(id='3dmine-control',version='2.9.16',
                                            patch='2.9.16-r2',files=hashes(files)))
            populate(root,files|{b.MANIFEST:raw,'module-state-2.9.16-r2.json':b'r2 ledger',
                                 'examples/dual/my-notes.txt':b'preserve me'})
        self.base.write_bytes(self.old['Complete'])
        pe=bytearray(96)
        pe[:2]=b'MZ'
        struct.pack_into('<I',pe,60,64)
        pe[64:70]=b'PE\0\0d\x86'
        self.change={k:b'new '+k.encode() for k in b.MUST}
        self.change[b.EXE]=bytes(pe)
        self.change[b.TERRAIN]=b'def height(x, y):\n    return (x + y) / 2\n'
        self.change['examples/dual/start.py']=b'import terrain\n'
        for k in b.DUAL:
            if k.endswith('.json'):self.change[k]=b.encode(dict(name=k))
        self.enterContext(mock.patch.dict(b.R2,hashes(self.old)))
        self.enterContext(mock.patch.object(b,'TEMPLATE',b.digest(self.change[b.UI+'cad_template.dxf'])))
        staged=json.loads(self.old['Complete'])
        staged['files'].update(hashes(self.change))
        staged['patch']=b.VERSION
        populate(self.target,self.change|{b.MANIFEST:b.encode(staged)})
        populate(self.source,{k:v for k,v in (common|self.change).items() if k!=b.EXE})
        populate(self.source,{'tools/apply_module_patch.py':(TOOLS/'apply_module_patch.py').read_bytes(),
                              'SHA256SUMS.txt':b'original entries\n'})
        self.artifacts,self.outputs=b.package(self.source,self.base,self.target)
        self.here=self.tmp/'update'/b.FOLDER
        with zipfile.ZipFile(io.BytesIO(self.artifacts[b.FILE])) as z:
            z.extractall(self.here.parent)
        self.patch=load(self.here/'apply_r3_update.py')
        self.enterContext(mock.patch.object(self.patch,'print',create=True))

    def test_both_editions_exact_roundtrip(self):
        p=self.patch
        for kind,root in self.roots.items():
            before=tree(root)
            p.apply(root,dry_run=True)
            self.assertEqual(tree(root),before)
            p.apply(root)
            self.assertEqual((root/b.MANIFEST).read_bytes(),self.outputs[kind])
            for k,v in self.change.items():self.assertEqual((root/k).read_bytes(),v)
            p.apply(root)
            p.apply(root,restore=True,dry_run=True)
            p.apply(root,restore=True)
            after={k:v for k,v in tree(root).items() if not k.startswith(p.BACKUP+'/')}
            self.assertEqual(after,before)

    def test_config_and_payload_are_exact(self):
        self.assertEqual((self.artifacts,self.outputs),b.package(self.source,self.base,self.target))
        self.assertEqual(tree(self.here/'payload'),self.change)
        self.assertEqual(self.artifacts[b.MANIFEST],self.outputs['Portable'])
        self.assertNotIn('local_extension',json.loads(self.artifacts[b.MANIFEST]))
        self.assertEqual(b.digest(self.artifacts[b.FILE]),self.artifacts['SHA256SUMS.txt'].decode().splitlines()[-1].split()[0])

    def test_dual_is_exactly_eleven_text_files_in_both_editions(self):
        expected={'启动双案例.cmd','examples/dual/start.py','examples/dual/terrain.py',
                  'examples/dual/README.md',b.PIT+'教学示例.json',b.PIT+'读图练习.txt',
                  b.PIT+'项目入口.json',*(b.PIT+m+'/模块.json' for m in ('地质','采场','道路','工业场地'))}
        self.assertEqual(b.DUAL,expected)
        self.assertEqual(len(expected),11)
        with zipfile.ZipFile(io.BytesIO(self.artifacts[b.FILE])) as z:
            prefix=b.FOLDER+'/payload/'
            names={k[len(prefix):] for k in z.namelist() if k.startswith(prefix)}
            self.assertFalse({n for n in names if Path(n).suffix.lower() in
                              {'.3dp','.3ds','.3dm','.glb','.gltf','.obj','.stl','.step','.zip'}})
            self.assertEqual({n for n in names if n.startswith('examples/dual/') or n=='启动双案例.cmd'},expected)
            for name in expected:z.read(prefix+name).decode('utf8')
        for raw in self.outputs.values():
            files=json.loads(raw)['files']
            self.assertEqual({k for k in files if k.startswith('examples/dual/') or k=='启动双案例.cmd'},expected)

    def test_effective_tree_rejects_stale_files_even_without_manifest_entry(self):
        for root in (self.source,self.target):
            for key in (b.PIT+'采场/青峰教学_采场.3dp','examples/dual/mesh.GLB','examples/dual/stale.zip'):
                with self.subTest(key=key,root=root.name):
                    populate(root,{key:b'old data'})
                    with self.assertRaisesRegex(ValueError,'未登记文件'):
                        b.package(self.source,self.base,self.target)
                    self.assertEqual((root/key).read_bytes(),b'old data')
                    (root/key).unlink()

    def test_no_binary_or_encoded_blob_in_terrain(self):
        for data in (b'MSCF',b'glTF',b'\0\0',b'x="'+b'A'*1600+b'"\n'):
            with self.subTest(size=len(data)),self.assertRaises(ValueError):
                b.scan(b.TERRAIN,data)

    def test_same_name_unmanaged_file_and_later_edit_block_changes(self):
        root=self.roots['Portable']
        key='examples/dual/start.py'
        path=root/key
        for value in (b'preexisting',self.change[key]):
            path.write_bytes(value)
            before=tree(root)
            with self.assertRaises(ValueError):self.patch.apply(root)
            self.assertEqual(tree(root),before)
            path.unlink()
        self.patch.apply(root)
        path.write_bytes(b'edited')
        before=tree(root)
        with self.assertRaises(ValueError):self.patch.apply(root,restore=True)
        self.assertEqual(tree(root),before)

    def test_reject_unauthorized_or_incomplete_input(self):
        originals=b.bases(self.base)
        def staged():
            return json.loads((self.target/b.MANIFEST).read_bytes())
        for key in ('../other','skills/3dmine-control/runtime/python.exe','examples/dual/personal.dxf',
                    'examples/dual/青峰露天矿/../model.py',b.UI+'other.py',
                    b.PIT+'道路/青峰教学_道路.3dp','examples/dual/terrain.glb'):
            m=staged()
            m['files'][key]='0'*64
            with self.assertRaises(ValueError):b.difference(originals,m)
        m=staged()
        m['local_extension']='preview'
        with self.assertRaises(ValueError):b.difference(originals,m)
        for k in b.DUAL:
            m=staged()
            del m['files'][k]
            with self.subTest(missing=k),self.assertRaises(ValueError):b.difference(originals,m)
        (self.source/'启动双案例.cmd').write_bytes(b'different')
        with self.assertRaises(ValueError):b.package(self.source,self.base,self.target)

    def test_rollback_on_commit_failure_then_retry(self):
        root=self.roots['Portable']
        p=self.patch
        before=tree(root)
        write=p.write
        def fail(path,data,expected):
            if path==root/b.MANIFEST:raise OSError('test failure')
            write(path,data,expected)
        with mock.patch.object(p,'write',side_effect=fail),self.assertRaises(OSError):
            p.apply(root)
        self.assertEqual({k:v for k,v in tree(root).items() if not k.startswith(p.BACKUP+'/')},before)
        p.apply(root)
        p.apply(root,restore=True)

    def test_restore_runtime_gets_only_the_pinned_exe_from_patch(self):
        tool=load(TOOLS/'restore_runtime.py')
        tool.ROOT=self.tmp/'checkout'
        populate(tool.ROOT,self.artifacts)
        part=self.tmp/'exe.tmp'
        part.write_bytes(b'original')
        tool.extract_r3_desktop({b.EXE:part})
        self.assertEqual(part.read_bytes(),self.change[b.EXE])
        (tool.ROOT/b.FILE).write_bytes(b'bad zip')
        with self.assertRaises(ValueError):tool.extract_r3_desktop({b.EXE:part})


if __name__=='__main__':
    unittest.main()
