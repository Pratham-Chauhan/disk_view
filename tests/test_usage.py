"""Filesystem usage scanner safety and accounting tests."""
import os
import tempfile
import threading
import unittest
from pathlib import Path

from disk_view.usage import scan_directory


class UsageScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_aggregates_nested_files_and_orders_largest_first(self):
        (self.root / "small").write_bytes(b"x" * 10)
        (self.root / "large").write_bytes(b"x" * 100)
        child = self.root / "nested"
        child.mkdir()
        (child / "inside").write_bytes(b"x" * 50)
        result = scan_directory(self.root, mount_points=set())
        self.assertEqual(result.root.apparent_bytes, 160)
        self.assertEqual(result.root.file_count, 3)
        self.assertEqual(result.root.directory_count, 1)
        self.assertEqual(result.root.children[0].name, "large")
        nested = next(x for x in result.root.children if x.name == "nested")
        self.assertEqual(nested.apparent_bytes, 50)

    def test_symlinks_are_not_followed(self):
        outside = self.root.parent / (self.root.name + "-outside")
        outside.mkdir()
        try:
            (outside / "secret").write_bytes(b"x" * 4096)
            (self.root / "link").symlink_to(outside, target_is_directory=True)
            result = scan_directory(self.root, mount_points=set())
            self.assertEqual(result.root.apparent_bytes, 0)
            self.assertEqual(result.scanned_files, 0)
        finally:
            import shutil
            shutil.rmtree(outside)

    def test_nested_mount_boundary_is_skipped_even_on_same_device(self):
        nested = self.root / "nested-mount"
        nested.mkdir()
        (nested / "other").write_bytes(b"x" * 99)
        result = scan_directory(self.root, mount_points={str(nested)})
        self.assertEqual(result.root.apparent_bytes, 0)
        self.assertEqual(result.skipped_mounts, [str(nested)])

    def test_hard_links_are_counted_once(self):
        first = self.root / "first"
        second = self.root / "second"
        first.write_bytes(b"x" * 123)
        os.link(first, second)
        result = scan_directory(self.root, mount_points=set())
        self.assertEqual(result.root.apparent_bytes, 123)
        self.assertEqual(result.scanned_files, 1)

    def test_sparse_file_distinguishes_apparent_and_allocated_size(self):
        path = self.root / "sparse"
        with path.open("wb") as stream:
            stream.seek(1024 * 1024)
            stream.write(b"x")
        result = scan_directory(self.root, mount_points=set())
        self.assertEqual(result.root.apparent_bytes, 1024 * 1024 + 1)
        self.assertLessEqual(result.root.allocated_bytes, result.root.apparent_bytes)

    def test_cancellation_is_reported(self):
        event = threading.Event()
        event.set()
        result = scan_directory(self.root, cancel_event=event, mount_points=set())
        self.assertTrue(result.cancelled)

    def test_entry_limit_marks_truncated(self):
        for index in range(5):
            (self.root / str(index)).touch()
        result = scan_directory(self.root, mount_points=set(), max_entries=2)
        self.assertTrue(result.truncated)

    def test_missing_root_is_reported(self):
        with self.assertRaises(FileNotFoundError):
            scan_directory(self.root / "missing", mount_points=set())


if __name__ == "__main__":
    unittest.main()
