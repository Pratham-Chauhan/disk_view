"""UI tests proving consequential operations require explicit confirmation."""
import unittest
from unittest.mock import patch

from textual.screen import Screen
from disk_view import disk_tui
from disk_view.models import PartitionInfo, StorageNode
from disk_view.operation_screens import ConfirmOperationScreen


class OperationConfirmationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.manager = disk_tui.device_manager
        self.original = (
            self.manager._storage_nodes, self.manager._roots,
            self.manager._mounts, self.manager._health_cache,
            self.manager._partitions,
        )
        node = StorageNode(
            id="dev:8:1", name="sda1", path="/dev/sda1", node_type="part",
            size=1024, filesystem_type="ext4",
        )
        self.partition = PartitionInfo(
            name="sda1", path="/dev/sda1", type="ext4", disk_parent="sda",
            uuid="fs-uuid", node_id=node.id,
        )
        self.manager._storage_nodes = {node.id: node}
        self.manager._roots = [node.id]
        self.manager._mounts = []
        self.manager._health_cache = {}
        self.manager._partitions = {"sda": [self.partition]}

    def tearDown(self):
        (
            self.manager._storage_nodes, self.manager._roots,
            self.manager._mounts, self.manager._health_cache,
            self.manager._partitions,
        ) = self.original

    async def test_mount_cancel_does_not_invoke_operation(self):
        with patch.object(self.manager, "mount_partition") as mount:
            app = disk_tui.DiskTuiApp()
            async with app.run_test() as pilot:
                await pilot.press("m")
                await pilot.pause()
                self.assertIsInstance(app.screen, ConfirmOperationScreen)
                details = str(app.screen.query_one("#operation-details").render())
                self.assertIn("/dev/sda1", details)
                self.assertIn("/mnt/fs-uuid", details)
                await pilot.press("escape")
                await pilot.pause()
                mount.assert_not_called()

    async def test_mount_runs_only_after_confirm_button(self):
        with patch.object(self.manager, "mount_partition", return_value=(True, "")) as mount:
            app = disk_tui.DiskTuiApp()
            async with app.run_test() as pilot:
                await pilot.press("m")
                await pilot.pause()
                mount.assert_not_called()
                await pilot.click("#confirm")
                await pilot.pause(0.3)
                mount.assert_called_once_with(self.partition)


if __name__ == "__main__":
    unittest.main()
