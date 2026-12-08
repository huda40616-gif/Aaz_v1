"""Tes Target ID Lock: satu target aktif, anti-substitution, path kanonik."""

import tempfile
import unittest
from pathlib import Path

from security.target_lock import TargetLockError, TargetLockRegistry


class TargetLockTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.locks = TargetLockRegistry()

    def test_acquire_check_release(self):
        target = self.root / "a.txt"
        lock = self.locks.acquire("t-1", str(target))

        self.assertTrue(self.locks.is_locked)
        self.assertEqual(lock.target_id, "t-1")
        self.locks.check("t-1", str(target))

        self.locks.release(lock, target_id="t-1", path=str(target))
        self.assertFalse(self.locks.is_locked)
        self.assertTrue(lock.released)

    def test_target_substitution_is_rejected(self):
        first = self.root / "a.txt"
        second = self.root / "b.txt"

        lock = self.locks.acquire("t-1", str(first))
        self.locks.release(lock)

        with self.assertRaises(TargetLockError):
            self.locks.acquire("t-1", str(second))

    def test_only_one_active_target(self):
        self.locks.acquire("t-1", str(self.root / "a.txt"))

        with self.assertRaises(TargetLockError):
            self.locks.acquire("t-2", str(self.root / "b.txt"))

    def test_check_rejects_path_change(self):
        target = self.root / "a.txt"
        self.locks.acquire("t-1", str(target))

        with self.assertRaises(TargetLockError):
            self.locks.check("t-1", str(self.root / "b.txt"))

    def test_release_rejects_path_mismatch(self):
        target = self.root / "a.txt"
        lock = self.locks.acquire("t-1", str(target))

        with self.assertRaises(TargetLockError):
            self.locks.release(lock, path=str(self.root / "b.txt"))

    def test_hold_releases_on_exit(self):
        target = self.root / "a.txt"

        with self.locks.hold("t-1", str(target)):
            self.assertTrue(self.locks.is_locked)

        self.assertFalse(self.locks.is_locked)

    def test_invalid_paths_are_rejected(self):
        for bad in ("", "   ", "a\x00b"):
            with self.assertRaises(TargetLockError):
                TargetLockRegistry.canonicalize(bad)


if __name__ == "__main__":
    unittest.main()
