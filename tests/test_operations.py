"""Guardrails for explicit storage operations and diagnostic helpers."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from disk_view.disk_utils import DeviceManager
from disk_view.models import StorageNode
from disk_view.operations import collect_kernel_diagnostics, open_mount_point


class SafeEjectTests(unittest.TestCase):
    def make_manager(self, nodes, runner=None):
        manager = DeviceManager(runner=runner or (lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 0, "", "")))
        manager._storage_nodes = {node.id: node for node in nodes}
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
        def refresh():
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
