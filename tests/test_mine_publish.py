"""Exercise the final folder move using only temporary files."""
import errno
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
sys.path.insert(0, str(ROOT / "skills/3dmine-control/scripts"))

from mine_publish import publish_folder


def denied(code):
    exc = PermissionError(errno.EACCES, "simulated contention")
    exc.winerror = code
    return exc


class MinePublish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name).resolve() / "output"
        self.stage = self.parent / ".temp" / "data"
        self.stage.mkdir(parents=True)
        self.payload = self.stage / "model"
        self.payload.write_bytes(b"original")
        self.dest = self.parent / "成果"
        self.recheck = Mock(return_value=None)
        sleep = patch("time.sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def publish(self):
        return publish_folder(self.stage, self.dest, self.recheck)

    def test_first_move_needs_no_recheck(self):
        self.assertIsNone(self.publish())
        self.recheck.assert_not_called()
        self.assertFalse(self.stage.exists())
        self.assertEqual((self.dest / "model").read_bytes(), b"original")

    def test_transient_errors_recheck_before_each_move(self):
        rename = Path.rename
        failures = iter((5, 32, 33))
        attempts = []

        def move(src, target):
            self.assertEqual((src, target), (self.stage, self.dest))
            self.assertEqual(self.recheck.call_count, len(attempts))
            attempts.append(src)
            code = next(failures, None)
            if code is not None:
                raise denied(code)
            rename(src, target)
            return src  # A stale return path must not escape as the published result.

        with patch.object(Path, "rename", move):
            self.assertIsNone(self.publish())
        self.assertEqual(self.recheck.call_count, len(attempts) - 1)
        self.assertEqual((self.dest / "model").read_bytes(), b"original")

    def test_unrelated_errors_propagate_immediately(self):
        for error in (denied(87), PermissionError(errno.EACCES, "no winerror"), OSError(errno.EIO, "I/O")):
            with self.subTest(error=error), patch.object(Path, "rename", side_effect=error) as move:
                with self.assertRaises(OSError) as failure:
                    self.publish()
                self.assertIs(failure.exception, error)
                move.assert_called_once()
                self.recheck.assert_not_called()

    def test_competing_and_existing_destination_is_preserved(self):
        marker = self.dest / "existing"

        def compete():
            self.dest.mkdir()
            marker.write_bytes(b"other")

        self.recheck.side_effect = compete
        with patch.object(Path, "rename", side_effect=denied(5)) as move:
            with self.assertRaises(FileExistsError):
                self.publish()
            with self.assertRaises(FileExistsError):
                self.publish()
            move.assert_called_once()
        self.recheck.assert_called_once_with()
        self.assertEqual(list(self.dest.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"other")

    def test_recheck_failure_is_not_a_move_failure(self):
        error = denied(32)

        def validate():
            if self.payload.read_bytes() != b"original":
                raise error

        self.recheck.side_effect = validate
        self.sleep.side_effect = lambda _: self.payload.write_bytes(b"modified")
        with patch.object(Path, "rename", side_effect=denied(33)) as move:
            with self.assertRaises(PermissionError) as failure:
                self.publish()
            self.assertIs(failure.exception, error)
            move.assert_called_once()
        self.recheck.assert_called_once_with()
        self.assertFalse(self.dest.exists())

    def test_missing_stage_stops_retry(self):
        def remove_stage(_):
            self.stage.replace(self.parent / "moved")

        self.sleep.side_effect = remove_stage
        with patch.object(Path, "rename", side_effect=denied(5)) as move:
            with self.assertRaises(FileNotFoundError):
                self.publish()
            move.assert_called_once()
        self.assertFalse(self.dest.exists())

    def test_replaced_parent_with_original_stage_stops_retry(self):
        def swap_parent(_):
            old = self.parent.replace(self.parent.with_name("old"))
            self.parent.mkdir()
            (old / self.stage.parent.name).replace(self.stage.parent)

        self.sleep.side_effect = swap_parent
        with patch.object(Path, "rename", side_effect=denied(5)) as move:
            with self.assertRaises(OSError) as failure:
                self.publish()
            self.assertNotIsInstance(failure.exception, PermissionError)
            move.assert_called_once()
        self.assertEqual(self.payload.read_bytes(), b"original")
        self.assertFalse(self.dest.exists())

    def test_persistent_contention_stops(self):
        with patch.object(Path, "rename", side_effect=denied(33)) as move:
            with self.assertRaises(PermissionError) as failure:
                self.publish()
        self.assertEqual(failure.exception.winerror, 33)
        self.assertGreater(move.call_count, 1)
        self.assertEqual(self.recheck.call_count, move.call_count - 1)
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
