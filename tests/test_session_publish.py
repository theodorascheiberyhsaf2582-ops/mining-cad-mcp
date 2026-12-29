"""Exercise publication of real teaching sessions without native engines or user projects."""
import errno
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control", "hintcad-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import mine_link as L
import sync_model as M
import sync_store as S


def denied(code):
    exc = PermissionError(errno.EACCES, "simulated Windows file contention")
    exc.winerror = code
    return exc


class SessionPublish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve() / "sample"
        self.dest = self.work / S.ROOT / "模拟"
        self.attempts = []
        vent = L.mod("vent_bridge")
        for stub in (patch.object(vent, "template", side_effect=vent.VError("offline")),
                     patch.object(L.mod("drift_solid"), "_engine", return_value=(None, "offline"))):
            stub.start()
            self.addCleanup(stub.stop)

    def intercept(self, fault):
        """Let every rename except the final staging-directory move pass through."""
        rename = Path.rename

        def publish(src, target):
            if (Path(target) == self.dest and src.name == "new"
                    and src.parent.name.startswith(".sync-") and src.parent.parent == self.dest.parent):
                self.attempts.append(src)
                self.assertLessEqual(len(self.attempts), 32, "unbounded publication retry")
                fault(src, len(self.attempts))
            return rename(src, target)

        return patch.object(Path, "rename", publish)

    def create(self):
        return S.create(self.work, self.dest.name, demo=True)

    def test_transient_contention_reuses_one_build(self):
        def fail_first_three(src, attempt):
            if attempt <= 3:
                raise denied((5, 32, 33)[attempt - 1])

        with self.intercept(fail_first_three), patch.object(M, "make", wraps=M.make) as make:
            result = self.create()
        make.assert_called_once()
        self.assertGreaterEqual(len(self.attempts), 4)
        self.assertEqual(len(set(self.attempts)), 1)
        saved = S.status(self.work, self.dest.name, verify=True)
        self.assertEqual(saved["revision"], result["revision"])
        self.assertEqual((saved["state"], saved["no"], len(saved["history"])), ("clean", 1, 1))

    def test_competing_destination_is_preserved(self):
        marker = self.dest / "existing.txt"

        def compete(src, attempt):
            if attempt == 1:
                self.dest.mkdir()
                marker.write_bytes(b"other session")
                raise denied(5)

        with self.intercept(compete), self.assertRaises(L.LinkError):
            self.create()
        self.assertEqual(len(self.attempts), 1)
        self.assertEqual(list(self.dest.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"other session")

    def test_modified_staged_copy_blocks_retry(self):
        def change_copy(src, attempt):
            if attempt == 1:
                path = src / S.WORK / M.NAMES["3dmine"]
                data = path.read_bytes()
                path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
                raise denied(32)

        with self.intercept(change_copy), self.assertRaises(L.LinkError):
            self.create()
        self.assertEqual(len(self.attempts), 1)
        self.assertFalse(self.dest.exists())

    @staticmethod
    def prepare(seed):
        base = M.example()
        return base, base["spec"], "open", "内置教学", {}

    def test_validation_denial_is_not_a_rename_failure(self):
        validate = Mock(side_effect=denied(5))
        with self.intercept(lambda *args: self.fail("invalid source published")), self.assertRaises(PermissionError):
            S.new_session(self.work, self.dest.name, self.prepare, validate=validate)
        validate.assert_called_once()
        self.assertFalse(self.dest.exists())

    def test_source_is_rechecked_before_retry(self):
        source = self.work.parent / "source.txt"
        source.write_bytes(b"original")

        def validate(doc):
            L.need(source.read_bytes() == b"original", "来源已改变")

        def change_source(src, attempt):
            if attempt == 1:
                source.write_bytes(b"changed")
                raise denied(33)

        with self.intercept(change_source), self.assertRaisesRegex(L.LinkError, "来源已改变"):
            S.new_session(self.work, self.dest.name, self.prepare, validate=validate)
        self.assertEqual(len(self.attempts), 1)
        self.assertFalse(self.dest.exists())

    def test_persistent_denial_is_bounded(self):
        def always_busy(src, attempt):
            raise denied(5)

        with self.intercept(always_busy), self.assertRaises(PermissionError) as failure:
            self.create()
        self.assertEqual(failure.exception.winerror, 5)
        self.assertGreater(len(self.attempts), 1)
        self.assertFalse(self.dest.exists())

    def test_unrelated_io_error_is_not_retried(self):
        def io_error(src, attempt):
            raise OSError(errno.EIO, "simulated I/O failure")

        with self.intercept(io_error), self.assertRaises(OSError) as failure:
            self.create()
        self.assertEqual(failure.exception.errno, errno.EIO)
        self.assertEqual(len(self.attempts), 1)
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
