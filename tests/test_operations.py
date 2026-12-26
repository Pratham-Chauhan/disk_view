"""Guardrails for explicit storage operations and diagnostic helpers."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from disk_view.disk_utils import DeviceManager
from disk_view.models import MountInstance, PartitionInfo, StorageNode
from disk_view.operations import collect_kernel_diagnostics, open_mount_point


class SafeEjectTests(unittest.TestCase):
    def make_manager(self, nodes, runner=None):
        manager = DeviceManager(runner=runner or (lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 0, "", "")))
        manager._storage_nodes = {node.id: node for node in nodes}
        manager.refresh = lambda: True
        manager._capabilities = {"findmnt": True}
        return manager

    def test_eject_rejects_non_disk(self):
        node = StorageNode(id="part:1", name="sda1", path="/dev/sda1", node_type="part",
                           removable=True)
        manager = self.make_manager([node], runner=lambda *a, **k: self.fail("must not execute"))
        ok, message = manager.eject_device(node.id)
        self.assertFalse(ok)
        self.assertIn("physical disk", message)

    def test_eject_rejects_non_removable_disk(self):
        node = StorageNode(id="disk:1", name="sda", path="/dev/sda", node_type="disk",
                           removable=False, transport="sata")
        manager = self.make_manager([node], runner=lambda *a, **k: self.fail("must not execute"))
        ok, message = manager.eject_device(node.id)
        self.assertFalse(ok)
        self.assertIn("removable or USB", message)

    def test_eject_refuses_mounted_descendant(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, children=["part:1"])
        part = StorageNode(id="part:1", name="sdb1", path="/dev/sdb1", node_type="part",
                           parent_id=disk.id, mount_points=["/media/data"])
        manager = self.make_manager([disk, part], runner=lambda *a, **k: self.fail("must not execute"))
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("/media/data", message)

    def test_eject_verifies_device_disappeared_after_refresh(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb")
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, "Powered off", "")
        manager = self.make_manager([disk], runner=runner)
        refresh_count = {"value": 0}
        def refresh():
            refresh_count["value"] += 1
            if refresh_count["value"] == 2:
                manager._storage_nodes = {}
            return True
        manager.refresh = refresh
        ok, message = manager.eject_device(disk.id)
        self.assertTrue(ok, message)
        self.assertEqual(calls[0], [
            "udisksctl", "power-off", "--block-device", "/dev/sdb"
        ])

    def test_eject_does_not_claim_success_if_device_remains(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True)
        manager = self.make_manager([disk])
        manager.refresh = lambda: True
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("remains in the refreshed inventory", message)


    def test_eject_refuses_mounted_holder_layer_not_in_child_tree(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, children=["part:1"])
        part = StorageNode(id="part:1", name="sdb1", path="/dev/sdb1", node_type="part",
                           parent_id=disk.id, holders=["dm:1"])
        mapper = StorageNode(id="dm:1", name="dm-1", path="/dev/dm-1", node_type="crypt",
                             mount_points=["/srv/secure"])
        manager = self.make_manager([disk, part, mapper],
                                    runner=lambda *a, **k: self.fail("must not execute"))
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("/srv/secure", message)

    def test_eject_fails_closed_when_findmnt_is_unavailable(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb")
        manager = self.make_manager([disk],
                                    runner=lambda *a, **k: self.fail("must not execute"))
        manager._capabilities["findmnt"] = False
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("findmnt inventory is unavailable", message)

    def test_eject_fails_closed_when_fresh_inventory_cannot_be_read(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb")
        manager = self.make_manager([disk],
                                    runner=lambda *a, **k: self.fail("must not execute"))
        manager.refresh = lambda: False
        manager._last_error = "lsblk unavailable"
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("lsblk unavailable", message)

    def test_eject_refuses_incomplete_sysfs_relationships(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb", topology_complete=False)
        manager = self.make_manager([disk],
                                    runner=lambda *a, **k: self.fail("must not execute"))
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("complete storage relationship graph", message)

    def test_eject_refuses_unresolved_holder_edge(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb", holders=["missing:holder"])
        manager = self.make_manager([disk],
                                    runner=lambda *a, **k: self.fail("must not execute"))
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("missing:holder", message)

    def test_eject_graph_cycle_is_traversed_once_and_can_complete(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb", holders=["dm:1"])
        mapper = StorageNode(id="dm:1", name="dm-1", path="/dev/dm-1", node_type="crypt",
                             holders=["disk:1"])
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        manager = self.make_manager([disk, mapper], runner=runner)
        refresh_count = {"value": 0}
        def refresh():
            refresh_count["value"] += 1
            if refresh_count["value"] == 2:
                manager._storage_nodes = {}
            return True
        manager.refresh = refresh
        ok, message = manager.eject_device(disk.id)
        self.assertTrue(ok, message)
        self.assertEqual(len(calls), 1)

    def test_eject_refuses_selected_disk_that_changed_during_refresh(self):
        disk = StorageNode(id="disk:1", name="sdb", path="/dev/sdb", node_type="disk",
                           removable=True, transport="usb")
        manager = self.make_manager([disk],
                                    runner=lambda *a, **k: self.fail("must not execute"))
        def refresh():
            manager._storage_nodes[disk.id] = disk.model_copy(update={"path": "/dev/sdc"})
            return True
        manager.refresh = refresh
        ok, message = manager.eject_device(disk.id)
        self.assertFalse(ok)
        self.assertIn("changed or disappeared", message)


class MountTargetSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.part = PartitionInfo(
            name="sdb1", path="/dev/sdb1", type="ext4", uuid="safe-id",
            disk_parent="sdb", node_id="dev:8:17",
        )
        self.calls = []
        def runner(args, **kwargs):
            self.calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        self.manager = DeviceManager(runner=runner)
        self.manager.MOUNT_ROOT = self.temp.name
        self.manager.refresh = lambda: True
        self.manager._fetch_partitions = lambda _disk: [self.part]

    def test_mount_rejects_nonempty_existing_target_without_mutation(self):
        target = Path(self.temp.name) / "safe-id"
        target.mkdir()
        (target / "valuable-data").write_text("keep")
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)
        self.assertIn("not empty", message)
        self.assertEqual(self.calls, [])

    def test_mount_rejects_symlink_target_without_mutation(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        target = Path(self.temp.name) / "safe-id"
        target.symlink_to(outside, target_is_directory=True)
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)
        self.assertIn("symlink", message)
        self.assertEqual(self.calls, [])

    def test_mount_rejects_non_directory_target_without_mutation(self):
        target = Path(self.temp.name) / "safe-id"
        target.write_text("not a directory")
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)
        self.assertIn("not a directory", message)
        self.assertEqual(self.calls, [])

    def test_mount_rejects_target_already_in_mount_table(self):
        target = Path(self.temp.name) / "safe-id"
        target.mkdir()
        self.manager._mounts = [MountInstance(source="/dev/other", target=str(target))]
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)
        self.assertIn("already a mount point", message)
        self.assertEqual(self.calls, [])

    def test_mount_uses_single_level_mkdir_for_missing_safe_target(self):
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)  # no refreshed mount is reported by the fixture
        self.assertEqual(self.calls[0], ["sudo", "mkdir", "--", str(Path(self.temp.name) / "safe-id")])

    def test_mount_accepts_an_existing_empty_directory_without_recreating_it(self):
        target = Path(self.temp.name) / "safe-id"
        target.mkdir()
        self.manager.refresh_partition_info = lambda part: (
            part.set_mount_points([str(target)]) or True
        )
        ok, message = self.manager.mount_partition(self.part)
        self.assertTrue(ok, message)
        self.assertEqual(self.calls, [["sudo", "mount", "/dev/sdb1", str(target)]])

    def test_mount_fails_closed_when_findmnt_is_unavailable(self):
        self.manager._capabilities["findmnt"] = False
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)
        self.assertIn("findmnt inventory is unavailable", message)
        self.assertEqual(self.calls, [])

    def test_mount_aborts_if_filesystem_identity_changes_after_confirmation(self):
        self.manager._fetch_partitions = lambda _disk: [
            PartitionInfo(name="sdb1", path="/dev/sdb1", type="ext4", uuid="changed-id",
                          disk_parent="sdb", node_id="dev:8:17")
        ]
        ok, message = self.manager.mount_partition(self.part)
        self.assertFalse(ok)
        self.assertIn("changed since confirmation", message)
        self.assertEqual(self.calls, [])


class ConvenienceOperationTests(unittest.TestCase):
    def test_open_mount_point_rejects_missing_target(self):
        ok, message = open_mount_point("/path/that/does/not/exist")
        self.assertFalse(ok)
        self.assertIn("not an accessible directory", message)

    def test_open_mount_point_uses_argument_vector_without_shell(self):
        with tempfile.TemporaryDirectory() as target:
            with patch("disk_view.operations.shutil.which", return_value="/usr/bin/xdg-open"), \
                 patch("disk_view.operations.subprocess.Popen") as popen:
                ok, message = open_mount_point(target)
                self.assertTrue(ok, message)
                args = popen.call_args.args[0]
                self.assertEqual(args, ["/usr/bin/xdg-open", os.path.realpath(target)])
                self.assertNotIn("shell", popen.call_args.kwargs)

    def test_kernel_diagnostics_uses_journal_without_privilege(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, "kernel warning", "")
        content, source = collect_kernel_diagnostics(runner)
        self.assertEqual(content, "kernel warning")
        self.assertEqual(source, "journalctl")
        self.assertEqual(calls[0][0], "journalctl")
        self.assertIn("--priority=warning", calls[0])
        self.assertNotIn("sudo", calls[0])

    def test_kernel_diagnostics_falls_back_to_dmesg(self):
        def runner(args, **kwargs):
            if args[0] == "journalctl":
                return subprocess.CompletedProcess(args, 1, "", "permission denied")
            return subprocess.CompletedProcess(args, 0, "dmesg warning", "")
        content, source = collect_kernel_diagnostics(runner)
        self.assertEqual(content, "dmesg warning")
        self.assertEqual(source, "dmesg")


if __name__ == "__main__":
    unittest.main()
