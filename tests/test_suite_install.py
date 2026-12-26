"""Check full-group install and reversal against synthetic skills in a disposable local directory."""
import importlib.util, json, os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

root=Path(__file__).resolve().parents[1]
source=(root/'src/manage.py' if (root/'src/manage.py').is_file() else root/'manage.py')
spec=importlib.util.spec_from_file_location('local_installer',source)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ImportIsolation(TestCase):
    def test_nonroad_accepts_only_paired_runtime_and_adapter_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            base = root / "skills"
            src = base / m.ID
            rt = src / "runtime"
            common = [rt, rt/"python314.zip", rt/"DLLs", rt/"Lib/site-packages", src/"scripts"]
            extra = [base/name/"scripts" for name in
                     ("mining-cad", "ventsim-control", "solidcraft-control")]
            with mock.patch.object(m, "ROOT", root), mock.patch.object(m, "SRC", src):
                m.verify_import_paths(common, False)
                m.verify_import_paths(common + extra, True)
                for path in extra:
                    with self.assertRaises(ValueError):
                        m.verify_import_paths(common + [path], False)
                for outside in (root, base, rt/"other", extra[0]/"unlisted", base/"fake/scripts",
                                root.parent/"scripts", Path("scripts"), extra[0]/".."/"scripts"):
                    with self.subTest(path=outside), self.assertRaises(ValueError):
                        m.verify_import_paths(common + extra + [outside], True)


class Installation(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target=Path(temp.name)
        self.home=target/'用户'
        self.parent=self.home/'skills'
        self.kit=target/'包'
        self.src=self.kit/'skills'
        self.backups=self.home/'backups'/m.GROUP
        for patch in [mock.patch.object(m,'ROOT',self.kit),mock.patch.dict(os.environ,{'CODEX_HOME':str(self.home)}),
                      mock.patch.object(m,'confirmed',return_value=True),mock.patch('builtins.print')]:
            patch.start()
            self.addCleanup(patch.stop)
        for skill in m.IDS:
            d=self.src/skill
            (d/'scripts').mkdir(parents=True)
            (d/'SKILL.md').write_text('new '+skill,'utf8')
            (d/'scripts/runner.py').write_text('# sample','utf8')
        for skill in m.IDS[:2]:
            d=self.parent/skill
            d.mkdir(parents=True)
            (d/'SKILL.md').write_text('previous '+skill,'utf8')
            (d/'extra.txt').write_text('retain me','utf8')
        self.unrelated=self.parent/'unrelated';self.unrelated.mkdir()
        (self.unrelated/'keep.txt').write_bytes(b'SAFE')
        self.old=m.snapshot(self.parent)
        self.new=m.snapshot(self.src)
    def test_upgrade_idempotence_and_reversible_restore(self):
        m.install(self.new)
        self.assertEqual(m.snapshot(self.parent),self.new)
        m.install(self.new)
        self.assertEqual(len(list(self.backups.iterdir())),1)
        m.restore()
        self.assertEqual(m.snapshot(self.parent),self.old)
        m.restore()
        self.assertEqual(m.snapshot(self.parent),self.new)
        self.assertEqual((self.unrelated/'keep.txt').read_bytes(),b'SAFE')
    def test_interrupted_upgrade_restores_old_directories(self):
        use=m.checked_move
        def stop(src,dst):
            if dst==self.parent/m.IDS[2]:raise PermissionError('occupied')
            return use(src,dst)
        with mock.patch.object(m,'checked_move',side_effect=stop),self.assertRaises(PermissionError):
            m.install(self.new)
        self.assertEqual(m.snapshot(self.parent),self.old)
        self.assertFalse(list(self.backups.glob('*/backup.json')))
    def test_preflight_and_backup_changes_block_overwrite(self):
        extra=self.parent/m.ID/'new-input.txt';extra.write_text('changed','utf8')
        with self.assertRaises(ValueError):m.apply(self.src,self.new,self.old)
        self.assertTrue(extra.is_file())
        m.install(self.new)
        backup=next(self.backups.iterdir())
        (backup/m.ID/'extra.txt').write_bytes(b'change')
        with self.assertRaises(ValueError):m.restore()
        self.assertEqual(m.snapshot(self.parent),self.new)
    def test_unknown_existing_directory_never_replaced(self):
        other=self.parent/m.IDS[3];other.mkdir()
        (other/'notes.txt').write_text('keep','utf8')
        with self.assertRaises(ValueError):m.install(self.new)
        self.assertEqual((other/'notes.txt').read_text(),'keep')
