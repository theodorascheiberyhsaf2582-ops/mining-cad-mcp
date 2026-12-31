"""In-memory update ZIPs and miniature offline developer trees. No real workspace."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
prepare = load(HERE.parent/'tools/prepare_r4.py')
fixtures = load(HERE/'test_prepare_r3.py')
archive, hashes = fixtures.archive, fixtures.hashes
put, snapshot = fixtures.write_fixture, fixtures.snapshot
previous, b = prepare.previous, prepare.build
r3 = previous.build
API = b.UI+'desk_api.py'


class Replay(unittest.TestCase):
    def setUp(self):
        self.restore = previous.helper('restore_runtime')
        self.enterContext(patch.object(previous,'helper',return_value=self.restore))
        self.enterContext(patch.object(self.restore,'print',create=True))
        self.assets = {k: b'base ' + k.encode() for k in self.restore.DESKTOP}
        self.assets[self.restore.RUNTIME+'python.exe'] = b'python'
        old = self.assets | {'manage.py':b'manager', b.UI+'desk.js':b'old',
                             b.UI+'project_shelf.js':b'old', API:b'api v2',
                             'skills/3dmine-control/SKILL.md':b'skill'}
        start = dict(id='3dmine-control', version='2.9.16', patch='2.9.16-r2', files=hashes(old))
        self.base = b.encode(start)
        changed3 = {k:b'r3 '+k.encode() for k in r3.MUST}
        changed3[API] = b"            data['desk_patch']=VERSION+'-r3'\n"
        for k,n in b.LESSON.items():
            changed3[k] = b'# ' + b'2.9.16-r3 ' * n
        changed3['examples/dual/README.md'] += '先完成 r3 更新。'.encode()
        self.files3 = old | changed3
        m3 = b.encode(dict(start, patch=r3.VERSION, files=hashes(self.files3)))
        self.patch3 = self.bundle(r3, changed3, m3)
        self.enterContext(patch.dict(r3.R2, Portable=b.digest(self.base)))
        self.enterContext(patch.object(r3,'TEMPLATE',b.digest(changed3[r3.UI+'cad_template.dxf'])))
        self.enterContext(patch.object(previous,'PATCH_SHA',b.digest(self.patch3)))
        self.enterContext(patch.object(b,'R3_ZIP_SHA',b.digest(self.patch3)))
        self.enterContext(patch.dict(b.R3,Portable=b.digest(m3)))
        self.changes = {k:b'r4 '+k.encode() for k in b.MUST}
        self.changes[API] = changed3[API].replace(b'-r3',b'-r4')
        for k in b.LESSON:
            self.changes[k] = changed3[k].replace(b'2.9.16-r3',b'2.9.16-r4').replace(
                '先完成 r3 更新。'.encode(), '依次完成 r3、r4 更新。'.encode())
        self.files = self.files3 | self.changes
        self.manifest = b.encode(dict(start, patch=b.VERSION, files=hashes(self.files)))
        self.patch4 = self.bundle(b,self.changes,self.manifest)
        self.enterContext(patch.object(prepare,'PATCH_SHA',b.digest(self.patch4)))

    @staticmethod
    def bundle(tool, changed, manifest):
        spec = dict(version=tool.VERSION,files=hashes(changed),targets=dict(Portable=b.digest(manifest)))
        return archive(tool.FOLDER, {'patch.json':b.encode(spec)} |
                       {'payload/'+k:v for k,v in changed.items()})

    def reject(self, patch4):
        with patch.object(prepare,'PATCH_SHA',b.digest(patch4)), self.assertRaises(ValueError):
            prepare.portable(self.base,self.patch3,patch4)

    def test_replay_only_approved_changes_and_exact_version_line(self):
        files, data = prepare.portable(self.base,self.patch3,self.patch4)
        self.assertEqual((files,data),(hashes(self.files),self.manifest))
        self.assertEqual(files[r3.EXE],b.digest(self.files3[r3.EXE]))
        for key in (r3.EXE,'work/private.json','manage.py',API,'../escape',self.restore.RUNTIME+'python.exe',*b.LESSON):
            with self.subTest(key=key):
                changed = self.changes | {key:self.changes[API]+b'# additional line\n'}
                doc = dict(json.loads(data),files=hashes(self.files3 | changed))
                self.reject(self.bundle(b,changed,b.encode(doc)))
        self.reject(self.bundle(b,self.changes,self.base))

    def test_payload_mismatch_and_unregistered_member(self):
        with zipfile.ZipFile(io.BytesIO(self.patch4)) as z:
            rows = {name.removeprefix(b.FOLDER+'/'):z.read(name) for name in z.namelist()}
        for key in ('payload/'+API,'payload/extra.py','payload/'+API.upper()):
            self.reject(archive(b.FOLDER,rows | {key:b'tampered'}))


@unittest.skipUnless(os.name=='nt','Windows non-replacing rename')
class DeveloperTree(unittest.TestCase):
    def setUp(self):
        self.case = Replay()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        c = self.case
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.temp/'源码'
        self.dest = self.root/'dist'/'r4'
        self.dest.parent.mkdir(parents=True)
        self.release = self.temp/'base.zip'
        self.release.write_bytes(archive(r3.KIT,c.assets | {'个人/private.3dp':b'ignore'}))
        self.support = {'tools/prepare_r4.py':b'tool','tests/tool.test.cjs':b'node',
                        'tests/test_other.mjs':b'js','tests/test_other.py':b'python'}
        self.enterContext(patch.object(prepare,'EXTRA_NAMES_SHA',b.digest(b.encode(sorted(self.support)))))
        self.enterContext(patch.object(prepare,'SUMS_SHA',''))
        for key,data in (c.files | self.support).items():
            if key not in c.assets:
                put(self.root,key,data)
        put(self.root,b.MANIFEST,c.base)
        put(self.root,r3.FILE,c.patch3)
        put(self.root,b.FILE,c.patch4)
        self.set_sums('Portable')

    def set_sums(self, edition, extra=''):
        self.sums = (f'{b.digest(self.release.read_bytes())}  {r3.KIT}-{edition}.zip\n'
                     f'{b.R3_ZIP_SHA}  {r3.FILE}\n{prepare.PATCH_SHA}  {b.FILE}\n'+extra).encode('ascii')
        prepare.SUMS_SHA = b.digest(self.sums)
        (self.root/'SHA256SUMS.txt').write_bytes(self.sums)

    def run_build(self,dest):
        return prepare.prepare(self.release,dest,root=self.root)

    def reject(self,dest):
        before = snapshot(self.temp)
        with self.assertRaises((OSError,ValueError,KeyError,zipfile.BadZipFile)):
            self.run_build(dest)
        self.assertEqual(snapshot(self.temp),before)

    def test_preserves_patches_and_uses_r3_desktop(self):
        c = self.case
        for name in ('inspector/skip.cjs','viewer/skip.py','work/private.3dp','tests/isolated/test_local.py',
                     'tools/cache/a.py',r3.EXE,c.restore.RUNTIME+'python.exe'):
            put(self.root,name,b'unrelated')
        for edition,dest in [('Portable',self.dest),('Complete',self.temp/'外部')]:
            self.set_sums(edition)
            before = snapshot(self.root)
            self.assertEqual(self.run_build(dest),dest)
            expected = c.files | self.support | {b.MANIFEST:c.manifest,r3.FILE:c.patch3,b.FILE:c.patch4,
                                                 'SHA256SUMS.txt':self.sums}
            self.assertEqual({k:v for k,v in snapshot(dest).items() if v is not None},expected)
            self.assertEqual({k:v for k,v in snapshot(self.root).items()
                              if not (self.root/k).is_relative_to(dest)},before)
            (dest/r3.EXE).unlink()
            c.restore.ROOT = dest
            c.restore.restore(self.release)
            self.assertEqual((dest/r3.EXE).read_bytes(),c.files3[r3.EXE])

    def test_no_overwrite_or_in_place_output(self):
        put(self.root,'dist/used/notes.md',b'keep')
        for path in ('dist/used','dist/../escape','tests/new','dist/child/new','new'):
            self.reject(self.root/path)
        restore = self.case.restore.restore
        def claim(path):
            restore(path)
            put(self.dest,'notes.txt',b'claimed')
        with patch.object(self.case.restore,'restore',side_effect=claim), self.assertRaises(ValueError):
            self.run_build(self.dest)
        self.assertEqual(snapshot(self.dest),{'notes.txt':b'claimed'})

    def test_modified_files_and_unknown_support_are_rejected(self):
        for path in [self.release]+[self.root/k for k in
                (r3.FILE,b.FILE,'SHA256SUMS.txt',b.MANIFEST,API,'manage.py',r3.TERRAIN)]:
            with self.subTest(name=path.name):
                saved = path.read_bytes()
                path.write_bytes(saved+b'!')
                self.reject(self.dest)
                path.write_bytes(saved)
        self.set_sums('Portable',f'{prepare.PATCH_SHA}  {b.FILE}\n')
        self.reject(self.dest)
        self.set_sums('Portable')
        put(self.root,'tests/property.test.cjs',b'private')
        self.reject(self.dest)

    def test_interrupted_or_damaged_staging_is_discarded(self):
        restore = self.case.restore.restore
        def damage(path):
            restore(path)
            (self.case.restore.ROOT/r3.FILE).write_bytes(b'changed after extraction')
        with patch.object(self.case.restore,'restore',side_effect=damage):
            self.reject(self.dest)
        with patch.object(self.case.restore,'publish',side_effect=InterruptedError):
            self.reject(self.dest)


if __name__=='__main__':
    unittest.main()
