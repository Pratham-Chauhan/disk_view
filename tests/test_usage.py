"""Filesystem usage scanner safety and accounting tests."""
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from disk_view.usage import scan_directory
from disk_view.usage_tui import UsageScreen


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

    def test_worker_uses_the_cancellation_event_captured_for_its_scan(self):
        screen = UsageScreen("/tmp")
        worker_event = threading.Event()
        screen._cancel_event = threading.Event()
        with patch("disk_view.usage_tui.scan_directory") as scanner:
            screen._scan("/tmp", worker_event)
        self.assertIs(scanner.call_args.kwargs["cancel_event"], worker_event)

    def test_stale_worker_progress_is_ignored_after_rescan(self):
        screen = UsageScreen("/tmp")
        screen._cancel_event = threading.Event()
        stale_event = threading.Event()
        with patch.object(screen, "query_one") as query_one:
            screen._set_progress(stale_event, 5, 2)
        query_one.assert_not_called()

    def test_missing_root_is_reported(self):
        with self.assertRaises(FileNotFoundError):
            scan_directory(self.root / "missing", mount_points=set())

    def test_permission_denied_directory_is_reported_and_siblings_continue(self):
        blocked = self.root / "blocked"
        blocked.mkdir()
        (self.root / "readable").write_text("visible")
        blocked_inode = blocked.stat().st_ino
        original_scandir = os.scandir

        def guarded_scandir(fd):
            if os.fstat(fd).st_ino == blocked_inode:
                raise PermissionError("permission denied")
            return original_scandir(fd)

        with patch("disk_view.usage.os.scandir", side_effect=guarded_scandir):
            result = scan_directory(self.root, mount_points=set())
        self.assertEqual(result.root.file_count, 1)
        self.assertTrue(any("permission denied" in issue.message for issue in result.issues))

    def test_disappearing_entry_is_reported_without_aborting_siblings(self):
        (self.root / "vanishing").write_text("temporary")
        (self.root / "survivor").write_text("still here")
        original_stat = os.stat

        def disappearing(path, *args, **kwargs):
            if path == "vanishing" and kwargs.get("dir_fd") is not None:
                raise FileNotFoundError("entry disappeared")
            return original_stat(path, *args, **kwargs)

        with patch("disk_view.usage.os.stat", side_effect=disappearing):
            result = scan_directory(self.root, mount_points=set())
        self.assertEqual(result.root.file_count, 1)
        self.assertTrue(any("entry disappeared" in issue.message for issue in result.issues))

    def test_directory_replaced_by_symlink_is_not_followed(self):
        victim = self.root / "victim"
        victim.mkdir()
        outside = self.root.parent / (self.root.name + "-outside-race")
        outside.mkdir()
        try:
            (outside / "secret").write_text("must not be read")
            original_open = os.open
            swapped = {"done": False}

            def swapping_open(path, flags, mode=0o777, *, dir_fd=None):
                if path == "victim" and dir_fd is not None and not swapped["done"]:
                    swapped["done"] = True
                    os.rmdir(victim)
                    os.symlink(outside, victim, target_is_directory=True)
                return original_open(path, flags, mode, dir_fd=dir_fd)

            with patch("disk_view.usage.os.open", side_effect=swapping_open):
                result = scan_directory(self.root, mount_points=set())
            self.assertTrue(swapped["done"])
            self.assertEqual(result.root.file_count, 0)
            self.assertTrue(any("victim" in issue.path for issue in result.issues))
        finally:
            import shutil
            shutil.rmtree(outside)



if __name__ == "__main__":
    unittest.main()
