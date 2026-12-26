"""Regression coverage for the restored visual disk overview."""
import unittest

from disk_view import disk_tui
from disk_view.models import StorageNode


class VisualDiskLayoutTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.manager = disk_tui.device_manager
        self.original = (
            self.manager._storage_nodes, self.manager._roots,
            self.manager._mounts, self.manager._health_cache,
            self.manager._partitions,
        )
        disk = StorageNode(
            id="disk:8:0", name="sda", path="/dev/sda", node_type="disk",
            size=2_000_000, model="Fixture SSD", transport="sata",
            children=["part:8:1"],
        )
        partition = StorageNode(
            id="part:8:1", name="sda1", path="/dev/sda1", node_type="part",
            size=2_000_000, parent_id=disk.id, parent_name="sda",
            filesystem_type="ext4", filesystem_label="system",
            filesystem_size=1_000_000, filesystem_used=650_000,
            filesystem_available=350_000, filesystem_use_percent=65.0,
            mount_points=["/"],
        )
        self.manager._storage_nodes = {disk.id: disk, partition.id: partition}
        self.manager._roots = [disk.id]
        self.manager._mounts = []
        self.manager._health_cache = {}
        self.manager._partitions = {}

    def tearDown(self):
        (
            self.manager._storage_nodes, self.manager._roots,
            self.manager._mounts, self.manager._health_cache,
            self.manager._partitions,
        ) = self.original

    async def test_visual_layout_is_default_and_selects_partition_nodes(self):
        app = disk_tui.DiskTuiApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            self.assertEqual(app.view_mode, "visual")
            self.assertEqual(app._visual_node_ids, ["part:8:1"])
            self.assertEqual(app.selected_node_id, "disk:8:0")
            await pilot.press("j")
            await pilot.pause()
            self.assertEqual(app.selected_node_id, "part:8:1")

    async def test_view_toggle_preserves_the_same_inventory(self):
        app = disk_tui.DiskTuiApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("v")
            await pilot.pause()
            self.assertEqual(app.view_mode, "topology")
            self.assertEqual(set(app._node_tree), {"disk:8:0", "part:8:1"})
            await pilot.press("v")
            await pilot.pause()
            self.assertEqual(app.view_mode, "visual")
            self.assertEqual(app._visual_node_ids, ["part:8:1"])

    async def test_invalid_capacity_does_not_produce_a_usage_bar(self):
        node = self.manager._storage_nodes["part:8:1"]
        node.filesystem_used = 1_500_000
        self.assertIsNone(disk_tui.validated_usage_percent(node))
        node.filesystem_used = 650_000
        node.filesystem_available = 500_000
        self.assertIsNone(disk_tui.validated_usage_percent(node))
        node.filesystem_available = 350_000
        self.assertEqual(disk_tui.validated_usage_percent(node), 65.0)
        node.filesystem_used = 1_500_000
        app = disk_tui.DiskTuiApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            self.assertIn("part:8:1", app._visual_node_ids)
            # The renderer retains the node but suppresses the contradictory bar.
            self.assertIsNotNone(app.query_one("#visual"))


if __name__ == "__main__":
    unittest.main()
