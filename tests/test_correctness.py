import json
import os
import shutil
import tempfile
from concurrent.futures import Future
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from disk_view.disk_utils import DeviceManager
from disk_view.models import DeviceHealth, PartitionInfo, StorageNode
from textual.widgets import Input, Select, Tree
from disk_view import disk_tui


class CapacityModelTests(unittest.TestCase):
    def make_partition(self, **overrides):
        values = dict(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda",
                      size=1200, filesystem_size=1000, free_size=300,
                      available_size=250, mount_points=["/mnt/data"])
        values.update(overrides)
        return PartitionInfo(**values)

    def test_used_capacity_uses_filesystem_measurements(self):
        part = self.make_partition(size=1200, filesystem_size=1000, free_size=300)
        self.assertEqual(part.used_size, 700)
        self.assertEqual(part.used_percent, 70.0)

    def test_reserved_space_does_not_change_used_calculation(self):
        part = self.make_partition(filesystem_size=1000, free_size=300, available_size=200)
        self.assertEqual(part.used_size, 700)
        self.assertEqual(part.free_percent, 30.0)
        self.assertEqual(part.available_size, 200)

    def test_unknown_and_zero_measurements_are_not_fabricated(self):
        unknown = self.make_partition(filesystem_size=None, free_size=None)
        self.assertIsNone(unknown.used_size)
        self.assertIsNone(unknown.used_percent)
        self.assertIsNone(unknown.free_percent)
        zero = self.make_partition(filesystem_size=0, free_size=0)
        self.assertIsNone(zero.used_percent)
        self.assertIsNone(zero.free_percent)

    def test_unmounted_filesystem_has_no_usage_percentage(self):
        part = self.make_partition(mount_points=[], mount_point="")
        self.assertFalse(part.is_mounted)
        self.assertIsNone(part.used_percent)

    def test_contradictory_free_capacity_is_not_clamped_to_zero_usage(self):
        part = self.make_partition(filesystem_size=1000, free_size=1200)
        self.assertIsNone(part.used_size)
        self.assertIsNone(part.used_percent)
        self.assertIsNone(part.free_percent)
        self.assertIn("exceeds total", part.capacity_warning)

    def test_negative_capacity_measurements_are_reported(self):
        part = self.make_partition(filesystem_size=1000, free_size=-1)
        self.assertIsNone(part.used_size)
        self.assertIsNone(part.used_percent)
        self.assertIsNone(part.free_percent)
        self.assertIn("negative", part.capacity_warning)

    def test_contradictory_available_capacity_suppresses_percentages(self):
        part = self.make_partition(filesystem_size=1000, free_size=300, available_size=400)
        self.assertIsNone(part.used_size)
        self.assertIsNone(part.free_percent)
        self.assertIn("exceeds free", part.capacity_warning)


class DeviceManagerTests(unittest.TestCase):
    def test_partition_builder_rejects_used_capacity_above_total(self):
        manager = DeviceManager()
        node = StorageNode(
            id="dev:8:1", name="sda1", path="/dev/sda1", node_type="part",
            filesystem_type="ext4", filesystem_size=100, filesystem_used=120,
            filesystem_available=10,
        )
        part = manager._partition_from_node(node, "sda")
        self.assertIsNone(part.free_size)
        self.assertIsNone(part.used_size)
        self.assertIn("exceeds total", part.capacity_warning)

    def test_mount_targets_parses_multiple_mounts(self):
        class Runner:
            def __call__(self, *args, **kwargs):
                return subprocess.CompletedProcess(args[0], 0, json.dumps({
                    "filesystems": [
                        {"target": "/mnt/a", "children": [{"target": "/mnt/a/nested"}]},
                        {"target": "/mnt/b"},
                    ]
                }), "")
        manager = DeviceManager(runner=Runner())
        self.assertEqual(manager._mount_targets("/dev/sda1"),
                         ["/mnt/a", "/mnt/a/nested", "/mnt/b"])


    def test_mount_paths_decode_kernel_octal_escapes(self):
        self.assertEqual(DeviceManager._decode_mount_path(r"/mnt/My\040Drive"), "/mnt/My Drive")
        self.assertEqual(DeviceManager._decode_mount_path(r"/mnt/a\134b"), r"/mnt/a\b")

    def test_mount_target_missing_command_is_nonfatal(self):
        def runner(*args, **kwargs):
            raise FileNotFoundError("findmnt")
        manager = DeviceManager(runner=runner)
        self.assertEqual(manager._mount_targets("/dev/sda1"), [])

    def test_unmount_uses_mount_targets_and_reconciles_observed_state(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             disk_parent="sda", mount_points=["/mnt/a", "/mnt/a/nested", "/mnt/b"])
        snapshots = [
            [PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda",
                           mount_points=["/mnt/a", "/mnt/a/nested", "/mnt/b"])],
            [PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")],
        ]
        manager._fetch_partitions = lambda _disk: snapshots.pop(0)
        ok, message = manager.umount_partition(part)
        self.assertTrue(ok)
        self.assertEqual(message, "")
        self.assertEqual([call for call in calls if call[0] == "sudo"], [
            ["sudo", "umount", "/mnt/a/nested"],
            ["sudo", "umount", "/mnt/a"],
            ["sudo", "umount", "/mnt/b"],
        ])
        self.assertFalse(part.is_mounted)

    def test_unmount_fails_closed_when_preflight_inventory_is_unavailable(self):
        manager = DeviceManager(runner=lambda *a, **k: self.fail("must not execute"))
        manager.refresh = lambda: False
        manager._last_error = "lsblk unavailable"
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             disk_parent="sda", mount_points=["/mnt/a"])
        ok, message = manager.umount_partition(part)
        self.assertFalse(ok)
        self.assertIn("Cannot verify current storage state", message)

    def test_unmount_ignores_stale_targets_when_fresh_inventory_is_unmounted(self):
        manager = DeviceManager(runner=lambda *a, **k: self.fail("must not execute"))
        manager.refresh = lambda: True
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             disk_parent="sda", mount_points=["/mnt/stale"])
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        ]
        ok, message = manager.umount_partition(part)
        self.assertFalse(ok)
        self.assertIn("changed since confirmation", message)
        self.assertTrue(part.is_mounted)

    def test_unmount_aborts_if_targets_change_after_confirmation(self):
        manager = DeviceManager(runner=lambda *a, **k: self.fail("must not execute"))
        manager.refresh = lambda: True
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             disk_parent="sda", mount_points=["/mnt/confirmed"])
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                          disk_parent="sda", mount_points=["/mnt/replaced"])
        ]
        ok, message = manager.umount_partition(part)
        self.assertFalse(ok)
        self.assertIn("changed since confirmation", message)
        self.assertEqual(part.mount_points, ["/mnt/confirmed"])

    def test_unmount_failure_does_not_clear_observed_mount(self):
        def runner(args, **kwargs):
            raise subprocess.CalledProcessError(1, args, stderr="target is busy")
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             disk_parent="sda", mount_points=["/mnt/a"])
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                          disk_parent="sda", mount_points=["/mnt/a"])
        ]
        ok, message = manager.umount_partition(part)
        self.assertFalse(ok)
        self.assertIn("busy", message)
        self.assertEqual(part.mount_points, ["/mnt/a"])

    def test_unsupported_filesystem_is_not_mounted(self):
        manager = DeviceManager(runner=lambda *a, **k: self.fail("must not run"))
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="swap", disk_parent="sda")
        ok, message = manager.mount_partition(part)
        self.assertFalse(ok)
        self.assertIn("supported mountable", message)


    def test_mount_success_is_verified_against_observed_mount_table(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        manager.MOUNT_ROOT = tempfile.mkdtemp(prefix="disk-view-mount-")
        self.addCleanup(shutil.rmtree, manager.MOUNT_ROOT, ignore_errors=True)
        target = os.path.join(manager.MOUNT_ROOT, "disk-id")
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             uuid="disk-id", disk_parent="sda")
        refreshed = [
            [PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", uuid="disk-id",
                           disk_parent="sda")],
            [PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", uuid="disk-id",
                           disk_parent="sda", mount_points=[target])],
        ]
        manager._fetch_partitions = lambda _disk: refreshed.pop(0)
        ok, message = manager.mount_partition(part)
        self.assertTrue(ok)
        self.assertEqual(message, "")
        self.assertEqual([call for call in calls if call[0] == "sudo"], [
            ["sudo", "mkdir", "--", target],
            ["sudo", "mount", "/dev/sda1", target],
        ])
        self.assertEqual(part.mount_points, [target])

    def test_mount_command_success_without_observed_mount_is_failure(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, "", "")
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        manager.MOUNT_ROOT = tempfile.mkdtemp(prefix="disk-view-mount-")
        self.addCleanup(shutil.rmtree, manager.MOUNT_ROOT, ignore_errors=True)
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        ]
        ok, message = manager.mount_partition(part)
        self.assertFalse(ok)
        self.assertIn("not present", message)
        self.assertFalse(part.is_mounted)

    def test_mount_timeout_is_reported_without_claiming_success(self):
        def runner(args, **kwargs):
            raise subprocess.TimeoutExpired(args, 15)
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        manager.MOUNT_ROOT = tempfile.mkdtemp(prefix="disk-view-mount-")
        self.addCleanup(shutil.rmtree, manager.MOUNT_ROOT, ignore_errors=True)
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        ]
        ok, message = manager.mount_partition(part)
        self.assertFalse(ok)
        self.assertIn("timed out", message)

    def test_missing_mount_command_is_reported(self):
        def runner(args, **kwargs):
            raise FileNotFoundError("sudo")
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        manager.MOUNT_ROOT = tempfile.mkdtemp(prefix="disk-view-mount-")
        self.addCleanup(shutil.rmtree, manager.MOUNT_ROOT, ignore_errors=True)
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        ]
        ok, message = manager.mount_partition(part)
        self.assertFalse(ok)
        self.assertIn("sudo", message)


    def test_permission_denial_is_reported_and_state_is_reconciled(self):
        def runner(args, **kwargs):
            raise subprocess.CalledProcessError(1, args, stderr="permission denied")
        manager = DeviceManager(runner=runner)
        manager.refresh = lambda: True
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        ]
        ok, message = manager.mount_partition(part)
        self.assertFalse(ok)
        self.assertIn("permission denied", message)


    def test_mount_success_with_failed_inventory_refresh_is_unverified(self):
        def runner(args, **kwargs):
            if args[0] == "sudo":
                return subprocess.CompletedProcess(args, 0, "", "")
            return subprocess.CompletedProcess(args, 1, "", "lsblk unavailable")
        manager = DeviceManager(runner=runner)
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda")
        ok, message = manager.mount_partition(part)
        self.assertFalse(ok)
        self.assertIn("Cannot verify current storage state", message)
        self.assertFalse(part.is_mounted)

    def test_unmount_success_with_failed_inventory_refresh_preserves_unknown_state(self):
        def runner(args, **kwargs):
            if args[0] == "sudo":
                return subprocess.CompletedProcess(args, 0, "", "")
            return subprocess.CompletedProcess(args, 1, "", "lsblk unavailable")
        manager = DeviceManager(runner=runner)
        part = PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                             disk_parent="sda", mount_points=["/mnt/a"])
        refresh_count = {"value": 0}
        def refresh():
            refresh_count["value"] += 1
            if refresh_count["value"] == 1:
                manager._capabilities = {"findmnt": True}
                return True
            return False
        manager.refresh = refresh
        manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sda1", path="/dev/sda1", type="ext4",
                          disk_parent="sda", mount_points=["/mnt/a"])
        ]
        ok, message = manager.umount_partition(part)
        self.assertFalse(ok)
        self.assertIn("could not be verified", message)
        self.assertEqual(part.mount_points, ["/mnt/a"])

    def test_base_refresh_does_not_run_health_enrichment(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args[0])
            if args[0] == "lsblk":
                return subprocess.CompletedProcess(args, 0, json.dumps({"blockdevices": []}), "")
            return subprocess.CompletedProcess(args, 1, "", "optional tool unavailable")
        manager = DeviceManager(runner=runner)
        self.assertTrue(manager.refresh())
        self.assertEqual(calls, ["lsblk", "blkid", "findmnt", "findmnt"])
        self.assertNotIn("smartctl", calls)
        self.assertNotIn("nvme", calls)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Disk View targets Linux")
    def test_read_only_host_inventory_smoke(self):
        manager = DeviceManager()
        manager.refresh()
        for device in manager.block_devices:
            self.assertGreaterEqual(device.size, 0)
        for partitions in manager.partitions.values():
            for part in partitions:
                self.assertGreaterEqual(part.size, 0)
                if part.used_size is not None:
                    self.assertGreaterEqual(part.used_size, 0)


class EmptyInventoryTuiTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_inventory_startup_navigation_and_refresh(self):
        manager = disk_tui.device_manager
        original_devices = manager._block_devices
        original_partitions = manager._partitions
        manager._block_devices = []
        manager._partitions = {}
        try:
            with patch.object(manager, "refresh", lambda: True):
                app = disk_tui.DiskTuiApp()
                async with app.run_test() as pilot:
                    await pilot.press("j", "k", "h", "l", "m", "M", "i", "r")
                    await pilot.pause(0.2)
                    self.assertEqual(app.b_idx, 0)
                    self.assertEqual(app.p_idx, 0)
        finally:
            manager._block_devices = original_devices
            manager._partitions = original_partitions


    async def test_manual_inventory_refresh_runs_off_ui_thread(self):
        manager = disk_tui.device_manager
        original_devices = manager._block_devices
        original_partitions = manager._partitions
        manager._block_devices = []
        manager._partitions = {}
        ui_thread = threading.get_ident()
        refresh_threads = []
        completed = threading.Event()
        def refresh():
            refresh_threads.append(threading.get_ident())
            completed.set()
            return True
        try:
            with patch.object(manager, "refresh", refresh):
                app = disk_tui.DiskTuiApp()
                async with app.run_test() as pilot:
                    await pilot.press("r")
                    await pilot.pause(0.2)
                    self.assertTrue(completed.wait(1))
                    self.assertNotEqual(refresh_threads[0], ui_thread)
        finally:
            manager._block_devices = original_devices
            manager._partitions = original_partitions


class StorageConsoleTests(unittest.IsolatedAsyncioTestCase):
    async def test_overview_builds_topology_and_updates_details(self):
        manager = disk_tui.device_manager
        originals = (manager._storage_nodes, manager._roots, manager._mounts, manager._health_cache)
        disk = StorageNode(id="dev:8:0", name="sda", path="/dev/sda",
                           node_type="disk", size=1000, children=["dev:8:1"])
        part = StorageNode(id="dev:8:1", name="sda1", path="/dev/sda1",
                           node_type="part", size=900, parent_id="dev:8:0",
                           parent_name="sda", filesystem_type="ext4",
                           filesystem_size=800, filesystem_used=300,
                           filesystem_available=450, filesystem_use_percent=37.5,
                           mount_points=["/mnt/data"])
        manager._storage_nodes = {disk.id: disk, part.id: part}
        manager._roots = [disk.id]
        manager._mounts = []
        manager._health_cache = {}
        try:
            app = disk_tui.DiskTuiApp()
            async with app.run_test() as pilot:
                tree = app.query_one("#topology", Tree)
                self.assertEqual(tree.root.children[0].data, disk.id)
                self.assertEqual(tree.root.children[0].children[0].data, part.id)
                self.assertEqual(app.selected_node_id, disk.id)
                tree.move_cursor(tree.root.children[0].children[0])
                await pilot.pause()
                self.assertEqual(app.selected_node_id, part.id)
                detail_text = str(app.query_one("#details").render())
                self.assertIn("FILESYSTEM USED", detail_text)
                self.assertIn("MOUNTED", detail_text.upper())
        finally:
            manager._storage_nodes, manager._roots, manager._mounts, manager._health_cache = originals


    async def test_health_is_requested_only_on_explicit_keypress(self):
        manager = disk_tui.device_manager
        originals = (manager._storage_nodes, manager._roots, manager._mounts, manager._health_cache)
        disk = StorageNode(id="dev:8:0", name="sda", path="/dev/sda",
                           node_type="disk", size=1000)
        manager._storage_nodes = {disk.id: disk}
        manager._roots = [disk.id]
        manager._mounts = []
        manager._health_cache = {}
        future = Future()
        future.set_result(DeviceHealth(
            device_id=disk.id, path=disk.path, device_class="disk",
            source="smartctl", status="warning",
        ))
        try:
            with patch.object(manager, "request_health", return_value=future) as request:
                app = disk_tui.DiskTuiApp()
                async with app.run_test() as pilot:
                    await pilot.pause()
                    request.assert_not_called()
                    await pilot.press("H")
                    await pilot.pause(0.2)
                    request.assert_called_once_with(disk.id)
                    self.assertIn("WARNING", str(app.query_one("#health").render()).upper())
        finally:
            manager._storage_nodes, manager._roots, manager._mounts, manager._health_cache = originals

    async def test_search_retains_matching_node_and_sort_is_read_only(self):
        manager = disk_tui.device_manager
        originals = (manager._storage_nodes, manager._roots, manager._mounts, manager._health_cache)
        first = StorageNode(id="dev:8:0", name="sda", path="/dev/sda",
                            node_type="disk", size=1000, filesystem_type="ext4")
        second = StorageNode(id="dev:8:16", name="sdb", path="/dev/sdb",
                             node_type="disk", size=2000, filesystem_type="xfs")
        manager._storage_nodes = {first.id: first, second.id: second}
        manager._roots = [first.id, second.id]
        manager._mounts = []
        manager._health_cache = {}
        try:
            app = disk_tui.DiskTuiApp()
            async with app.run_test() as pilot:
                sort = app.query_one("#sort", Select)
                sort.value = "capacity"
                await pilot.pause()
                tree = app.query_one("#topology", Tree)
                self.assertEqual(tree.root.children[0].data, second.id)
                sort.value = "filesystem"
                await pilot.pause()
                self.assertEqual(tree.root.children[0].data, first.id)
                manager._health_cache = {
                    first.id: DeviceHealth(device_id=first.id, path=first.path,
                                           device_class="disk", source="smartctl", status="healthy"),
                    second.id: DeviceHealth(device_id=second.id, path=second.path,
                                            device_class="disk", source="smartctl", status="warning"),
                }
                sort.value = "health"
                await pilot.pause()
                self.assertEqual(tree.root.children[0].data, second.id)
                search = app.query_one("#search", Input)
                search.value = "sda"
                await pilot.pause()
                self.assertEqual(app.selected_node_id, first.id)
                self.assertEqual({child.data for child in tree.root.children}, {first.id})
                self.assertEqual(set(manager.storage_nodes), {first.id, second.id})
        finally:
            manager._storage_nodes, manager._roots, manager._mounts, manager._health_cache = originals


if __name__ == "__main__":
    unittest.main()
