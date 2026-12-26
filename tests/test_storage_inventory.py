import json
import subprocess
import unittest
from unittest.mock import patch

from disk_view.disk_utils import DeviceManager
from disk_view.models import StorageNode


def fixture_lsblk():
    return {
        "blockdevices": [
            {
                "name": "sda", "kname": "sda", "path": "/dev/sda",
                "type": "disk", "size": 1000000000, "maj:min": "8:0",
                "model": "Example SATA", "vendor": "Example", "tran": "sata",
                "rota": True, "rm": False, "ro": False,
                "children": [
                    {
                        "name": "sda1", "kname": "sda1", "path": "/dev/sda1",
                        "type": "part", "pkname": "sda", "size": 500000000,
                        "maj:min": "8:1", "fstype": "ext4", "fsver": "1.0",
                        "label": "rootfs", "uuid": "fs-root", "partuuid": "part-root",
                        "partlabel": "Root partition", "parttype": "8300",
                        "fssize": 490000000, "fsused": 200000000,
                        "fsavail": 270000000, "fsuse%": "40.8",
                        "mountpoints": ["/"],
                    },
                    {
                        "name": "sda2", "kname": "sda2", "path": "/dev/sda2",
                        "type": "part", "pkname": "sda", "size": 500000000,
                        "maj:min": "8:2", "fstype": "mysteryfs",
                    },
                ],
            },
            {
                "name": "dm-0", "kname": "dm-0", "path": "/dev/dm-0",
                "type": "crypt", "pkname": "sda2", "size": 400000000,
                "maj:min": "253:0", "fstype": "xfs", "uuid": "crypt-fs",
                "mountpoints": ["/srv"],
            },
            {
                "name": "loop0", "kname": "loop0", "path": "/dev/loop0",
                "type": "loop", "size": 123456, "maj:min": "7:0",
            },
        ]
    }


def fixture_findmnt():
    return {
        "filesystems": [
            {"source": "/dev/sda1", "sources": ["/dev/sda1"],
             "fstype": "ext4", "target": "/", "options": "rw,relatime"},
            {"source": "/dev/dm-0", "sources": ["/dev/dm-0"],
             "fstype": "xfs", "target": "/srv", "options": "rw"},
            {"source": "tmpfs", "sources": ["tmpfs"],
             "fstype": "tmpfs", "target": "/run", "options": "rw"},
        ]
    }


class StructuredInventoryTests(unittest.TestCase):
    def manager(self, lsblk=None, findmnt=None, blkid=None):
        lsblk = fixture_lsblk() if lsblk is None else lsblk
        findmnt = fixture_findmnt() if findmnt is None else findmnt
        blkid = "DEVNAME=/dev/sda2\nTYPE=crypto_LUKS\nUUID=luks-id\n"
        def runner(args, **kwargs):
            command = args[0]
            if command == "lsblk":
                return subprocess.CompletedProcess(args, 0, json.dumps(lsblk), "")
            if command == "blkid":
                return subprocess.CompletedProcess(args, 0, blkid, "")
            if command == "findmnt":
                return subprocess.CompletedProcess(args, 0, json.dumps(findmnt), "")
            raise AssertionError(f"Unexpected command: {args}")
        manager = DeviceManager(runner=runner)
        manager._read_sysfs_edges = lambda node: None
        return manager

    def test_structured_inventory_preserves_nested_and_non_partition_nodes(self):
        manager = self.manager()
        self.assertTrue(manager.refresh(), manager.last_error)
        self.assertEqual({node.name for node in manager.storage_nodes.values()},
                         {"sda", "sda1", "sda2", "dm-0", "loop0"})
        sda = next(node for node in manager.storage_nodes.values() if node.name == "sda")
        sda1 = next(node for node in manager.storage_nodes.values() if node.name == "sda1")
        dm0 = next(node for node in manager.storage_nodes.values() if node.name == "dm-0")
        self.assertEqual(sda1.parent_id, sda.id)
        self.assertIn(sda1.id, sda.children)
        self.assertEqual(dm0.parent_name, "sda2")
        self.assertEqual(dm0.node_type, "crypt")
        self.assertEqual(len(manager.block_devices), 2)  # disk and loop are top-level
        self.assertIn("sda", manager.partitions)
        self.assertEqual({part.name for part in manager.partitions["sda"]},
                         {"sda1", "sda2", "dm-0"})
        self.assertIn("loop0", manager.partitions)

    def test_blkid_fills_missing_identity_without_overwriting_lsblk(self):
        manager = self.manager()
        self.assertTrue(manager.refresh())
        node = next(n for n in manager.storage_nodes.values() if n.name == "sda2")
        self.assertEqual(node.filesystem_type, "mysteryfs")
        self.assertEqual(node.filesystem_uuid, "luks-id")
        root = next(n for n in manager.storage_nodes.values() if n.name == "sda1")
        self.assertEqual(root.filesystem_uuid, "fs-root")

    def test_findmnt_creates_independent_mount_instances_and_filesystems(self):
        manager = self.manager()
        self.assertTrue(manager.refresh())
        self.assertEqual({m.target for m in manager.mounts}, {"/", "/srv", "/run"})
        self.assertEqual({m.filesystem_type for m in manager.mounts}, {"ext4", "xfs", "tmpfs"})
        root = next(n for n in manager.storage_nodes.values() if n.name == "sda1")
        self.assertIn("/", root.mount_points)
        self.assertTrue(any(fs.uuid == "fs-root" for fs in manager.filesystems))



    def test_nvme_usb_mapper_lvm_raid_and_nested_partition_fixtures(self):
        payload = {"blockdevices": [
            {"name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk",
             "tran": "nvme", "size": 2000, "maj:min": "259:0",
             "children": [{"name": "nvme0n1p1", "path": "/dev/nvme0n1p1",
                           "type": "part", "pkname": "nvme0n1",
                           "size": 1000, "maj:min": "259:1"}]},
            {"name": "sdc", "path": "/dev/sdc", "type": "disk",
             "tran": "usb", "size": 1000, "maj:min": "8:32",
             "children": [{"name": "sdc1", "path": "/dev/sdc1",
                           "type": "part", "pkname": "sdc",
                           "size": 1000, "maj:min": "8:33"}]},
            {"name": "dm-1", "path": "/dev/dm-1", "type": "crypt",
             "size": 800, "maj:min": "253:1"},
            {"name": "vg0-root", "path": "/dev/mapper/vg0-root", "type": "lvm",
             "pkname": "dm-1", "size": 700, "maj:min": "253:2"},
            {"name": "md0", "path": "/dev/md0", "type": "raid1",
             "size": 1500, "maj:min": "9:0"},
        ]}
        manager = self.manager(lsblk=payload, findmnt={"filesystems": []}, blkid="")
        self.assertTrue(manager.refresh())
        by_name = {node.name: node for node in manager.storage_nodes.values()}
        self.assertEqual(by_name["nvme0n1"].transport, "nvme")
        self.assertEqual(by_name["sdc"].transport, "usb")
        device_by_name = {device.name: device for device in manager.block_devices}
        self.assertEqual(device_by_name["nvme0n1"].type, "NVME")
        self.assertEqual(device_by_name["nvme0n1"].node_type, "disk")
        self.assertEqual(by_name["dm-1"].node_type, "crypt")
        self.assertEqual(by_name["vg0-root"].node_type, "lvm")
        self.assertEqual(by_name["vg0-root"].parent_id, by_name["dm-1"].id)
        self.assertEqual(by_name["md0"].node_type, "raid1")
        self.assertEqual(by_name["nvme0n1p1"].parent_id, by_name["nvme0n1"].id)

    def test_path_is_stable_identity_fallback_when_major_minor_is_missing(self):
        payload = {"blockdevices": [
            {"name": "loop7", "path": "/dev/loop7", "type": "loop", "size": 123}
        ]}
        manager = self.manager(lsblk=payload, findmnt={"filesystems": []}, blkid="")
        self.assertTrue(manager.refresh())
        self.assertIn("/dev/loop7", manager.storage_nodes)

    def test_unrecognised_block_node_type_is_retained(self):
        payload = {"blockdevices": [
            {"name": "future0", "path": "/dev/future0", "type": "future-layer",
             "size": 4096, "maj:min": "240:0"}
        ]}
        manager = self.manager(lsblk=payload, findmnt={"filesystems": []}, blkid="")
        self.assertTrue(manager.refresh())
        node = manager.storage_nodes["dev:240:0"]
        self.assertEqual(node.node_type, "future-layer")
        self.assertEqual(manager.block_devices[0].type, "FUTURE-LAYER")

    def test_unknown_filesystem_and_unusual_node_types_are_retained(self):
        manager = self.manager()
        self.assertTrue(manager.refresh())
        node = next(n for n in manager.storage_nodes.values() if n.name == "sda2")
        self.assertEqual(node.filesystem_type, "mysteryfs")
        self.assertIn("sda2", {p.name for p in manager.partitions["sda"]})
        loop = next(n for n in manager.storage_nodes.values() if n.name == "loop0")
        self.assertEqual(loop.node_type, "loop")

    def test_malformed_nested_lsblk_entry_is_rejected(self):
        manager = self.manager(lsblk={"blockdevices": ["not-a-device-object"]},
                               findmnt={"filesystems": []}, blkid="")
        self.assertFalse(manager.refresh())
        self.assertFalse(manager.capabilities["lsblk"])
        self.assertIn("lsblk", manager.last_error.lower())

    def test_malformed_successful_findmnt_is_not_treated_as_empty_mount_table(self):
        manager = self.manager(findmnt={}, blkid="")
        self.assertTrue(manager.refresh())
        self.assertFalse(manager.capabilities["findmnt"])
        self.assertTrue(any("findmnt" in warning for warning in manager.warnings))

    def test_missing_optional_blkid_and_findmnt_do_not_discard_block_inventory(self):
        lsblk = fixture_lsblk()
        def runner(args, **kwargs):
            if args[0] == "lsblk":
                return subprocess.CompletedProcess(args, 0, json.dumps(lsblk), "")
            if args[0] in {"blkid", "findmnt"}:
                raise FileNotFoundError(args[0])
            raise AssertionError(args)
        manager = DeviceManager(runner=runner)
        manager._read_sysfs_edges = lambda node: None
        self.assertTrue(manager.refresh(), manager.last_error)
        self.assertEqual(len(manager.storage_nodes), 5)
        self.assertEqual(manager.mounts, [])
        self.assertFalse(manager.capabilities["blkid"])
        self.assertFalse(manager.capabilities["findmnt"])
        self.assertEqual(len(manager.warnings), 2)

    def test_lsblk_malformed_output_preserves_last_good_snapshot(self):
        calls = {"count": 0}
        def runner(args, **kwargs):
            if args[0] == "lsblk":
                calls["count"] += 1
                if calls["count"] == 1:
                    return subprocess.CompletedProcess(args, 0, json.dumps(fixture_lsblk()), "")
                return subprocess.CompletedProcess(args, 0, "{broken", "")
            if args[0] in {"blkid", "findmnt"}:
                return subprocess.CompletedProcess(args, 1, "", "not available")
            raise AssertionError(args)
        manager = DeviceManager(runner=runner)
        manager._read_sysfs_edges = lambda node: None
        self.assertTrue(manager.refresh())
        old_ids = set(manager.storage_nodes)
        self.assertFalse(manager.refresh())
        self.assertTrue(manager.last_error)
        self.assertEqual(set(manager.storage_nodes), old_ids)

    def test_lsblk_retries_with_compatibility_column_set(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            if args[0] == "lsblk" and len(calls) == 1:
                return subprocess.CompletedProcess(args, 1, "", "unknown column FSSIZE")
            if args[0] == "lsblk":
                return subprocess.CompletedProcess(args, 0, json.dumps({"blockdevices": []}), "")
            return subprocess.CompletedProcess(args, 1, "", "optional")
        manager = DeviceManager(runner=runner)
        self.assertTrue(manager.refresh())
        lsblk_calls = [call for call in calls if call[0] == "lsblk"]
        self.assertEqual(len(lsblk_calls), 2)
        self.assertIn("MOUNTPOINT", lsblk_calls[1][-1])


    def test_lsblk_falls_back_when_merge_option_is_unavailable(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            if args[0] == "lsblk" and "--merge" in args:
                return subprocess.CompletedProcess(args, 1, "", "unrecognized option --merge")
            if args[0] == "lsblk":
                return subprocess.CompletedProcess(args, 0, json.dumps({"blockdevices": []}), "")
            return subprocess.CompletedProcess(args, 1, "", "optional")
        manager = DeviceManager(runner=runner)
        self.assertTrue(manager.refresh())
        lsblk_calls = [call for call in calls if call[0] == "lsblk"]
        self.assertEqual(len(lsblk_calls), 3)
        self.assertNotIn("--merge", lsblk_calls[2])

    def test_mount_namespace_source_can_be_uuid(self):
        data = {"filesystems": [{
            "source": "UUID=fs-root", "sources": ["UUID=fs-root"],
            "fstype": "ext4", "target": "/mnt/root",
        }]}
        manager = self.manager(findmnt=data)
        self.assertTrue(manager.refresh())
        root = next(n for n in manager.storage_nodes.values() if n.name == "sda1")
        self.assertIn("/mnt/root", root.mount_points)
        self.assertEqual(manager.mounts[0].uuid, "fs-root")



    def test_multi_source_mount_is_reconciled_to_all_backing_nodes(self):
        payload = {"blockdevices": [
            {"name": "sda", "path": "/dev/sda", "type": "disk", "size": 1000,
             "maj:min": "8:0", "children": [
                {"name": "sda1", "path": "/dev/sda1", "type": "part",
                 "pkname": "sda", "size": 500, "maj:min": "8:1",
                 "fstype": "btrfs", "uuid": "shared-fs"}]},
            {"name": "sdb", "path": "/dev/sdb", "type": "disk", "size": 1000,
             "maj:min": "8:16", "children": [
                {"name": "sdb1", "path": "/dev/sdb1", "type": "part",
                 "pkname": "sdb", "size": 500, "maj:min": "8:17",
                 "fstype": "btrfs", "uuid": "shared-fs"}]},
        ]}
        mounts = {"filesystems": [{
            "source": "/dev/sda1", "sources": ["/dev/sda1", "/dev/sdb1"],
            "fstype": "btrfs", "target": "/mnt/shared",
        }]}
        manager = self.manager(lsblk=payload, findmnt=mounts, blkid="")
        self.assertTrue(manager.refresh())
        for node_name in ("sda1", "sdb1"):
            node = next(n for n in manager.storage_nodes.values() if n.name == node_name)
            self.assertIn("/mnt/shared", node.mount_points)
        filesystem = next(fs for fs in manager.filesystems if fs.uuid == "shared-fs")
        self.assertIn("/mnt/shared", filesystem.mount_targets)

    def test_shared_filesystem_uuid_aggregates_multiple_block_sources(self):
        payload = {
            "blockdevices": [
                {"name": "sda", "path": "/dev/sda", "type": "disk", "size": 1000,
                 "maj:min": "8:0", "children": [
                    {"name": "sda1", "path": "/dev/sda1", "type": "part",
                     "pkname": "sda", "size": 500, "maj:min": "8:1",
                     "fstype": "btrfs", "uuid": "shared-fs"}]},
                {"name": "sdb", "path": "/dev/sdb", "type": "disk", "size": 1000,
                 "maj:min": "8:16", "children": [
                    {"name": "sdb1", "path": "/dev/sdb1", "type": "part",
                     "pkname": "sdb", "size": 500, "maj:min": "8:17",
                     "fstype": "btrfs", "uuid": "shared-fs"}]},
            ]
        }
        manager = self.manager(lsblk=payload, findmnt={"filesystems": []}, blkid="")
        self.assertTrue(manager.refresh())
        filesystem = next(fs for fs in manager.filesystems if fs.uuid == "shared-fs")
        self.assertEqual(set(filesystem.sources), {"/dev/sda1", "/dev/sdb1"})

    def test_multiple_mount_instances_are_retained_for_one_source(self):
        mounts = {"filesystems": [
            {"source": "/dev/sda1", "sources": ["/dev/sda1"],
             "fstype": "ext4", "target": "/"},
            {"source": "/dev/sda1", "sources": ["/dev/sda1"],
             "fstype": "ext4", "target": "/mnt/root-view"},
        ]}
        manager = self.manager(findmnt=mounts)
        self.assertTrue(manager.refresh())
        node = next(n for n in manager.storage_nodes.values() if n.name == "sda1")
        self.assertEqual(set(node.mount_points), {"/", "/mnt/root-view"})
        filesystem = next(fs for fs in manager.filesystems if fs.uuid == "fs-root")
        self.assertEqual(set(filesystem.mount_targets), {"/", "/mnt/root-view"})


    def test_encryption_and_lvm_signatures_are_not_misclassified_as_filesystems(self):
        payload = {"blockdevices": [
            {"name": "sda", "path": "/dev/sda", "type": "disk", "size": 1000,
             "maj:min": "8:0", "children": [
                {"name": "sda1", "path": "/dev/sda1", "type": "part",
                 "pkname": "sda", "size": 1000, "maj:min": "8:1",
                 "fstype": "crypto_LUKS", "uuid": "luks-container"}]},
        ]}
        manager = self.manager(lsblk=payload, findmnt={"filesystems": []}, blkid="")
        self.assertTrue(manager.refresh())
        self.assertEqual(manager.storage_nodes["dev:8:1"].filesystem_type, "crypto_luks")
        self.assertEqual(manager.storage_nodes["dev:8:1"].filesystem_uuid, "")
        self.assertEqual(manager.storage_nodes["dev:8:1"].signature_uuid, "luks-container")
        self.assertEqual(manager.filesystems, [])

    def test_sysfs_read_failure_marks_relationship_graph_incomplete(self):
        manager = DeviceManager(runner=lambda *a, **k: None)
        node = StorageNode(id="253:0", name="dm-0", kernel_name="dm-0")
        with patch("disk_view.disk_utils.os.listdir", side_effect=PermissionError("denied")):
            manager._read_sysfs_edges(node)
        self.assertFalse(node.topology_complete)

    def test_sysfs_relationships_are_retained_and_resolved(self):
        manager = DeviceManager(runner=lambda *a, **k: None)
        node = StorageNode(id="253:0", name="dm-0", kernel_name="dm-0")
        def listdir(path):
            if path.endswith("/slaves"):
                return ["sda2"]
            if path.endswith("/holders"):
                return ["dm-1"]
            return []
        with patch("disk_view.disk_utils.os.listdir", side_effect=listdir):
            manager._read_sysfs_edges(node)
        self.assertEqual(node.backing_devices, ["sda2"])
        self.assertEqual(node.holders, ["dm-1"])

        def fake_edges(candidate):
            if candidate.name == "dm-0":
                candidate.backing_devices = ["sda2"]
                candidate.holders = ["dm-1"]
        manager._read_sysfs_edges = fake_edges
        nodes = manager._parse_nodes(fixture_lsblk(), {})
        mapper = next(n for n in nodes.values() if n.name == "dm-0")
        self.assertEqual(mapper.backing_devices, ["dev:8:2"])



class OptionalHealthTests(unittest.TestCase):
    def test_health_is_opt_in_and_scheduled_off_caller_thread(self):
        calls = []
        payload = {
            "smart_status": {"passed": True},
            "temperature": {"current": 34},
            "power_on_time": {"hours": 1200},
        }
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")
        manager = DeviceManager(runner=runner)
        node = StorageNode(id="8:0", name="sda", path="/dev/sda",
                           node_type="disk", transport="sata")
        manager._storage_nodes[node.id] = node
        self.assertEqual(calls, [])
        with patch("disk_view.disk_utils.shutil.which", side_effect=lambda name: "/usr/sbin/smartctl" if name == "smartctl" else None):
            health = manager.request_health(node.id).result(timeout=3)
        self.assertEqual(health.status, "healthy")
        self.assertEqual(health.source, "smartctl")
        self.assertEqual({metric.name for metric in health.metrics},
                         {"temperature", "power_on_hours"})
        self.assertTrue(all(call[0] == "smartctl" for call in calls))
        manager.shutdown_health_workers()

    def test_nvme_metrics_use_nvme_specific_semantics(self):
        calls = []
        payload = {
            "critical_warning": 0, "temperature": 310, "available_spare": 98,
            "available_spare_threshold": 10, "percentage_used": 12,
            "media_errors": 0, "power_on_hours": 200,
        }
        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")
        manager = DeviceManager(runner=runner)
        node = StorageNode(id="259:0", name="nvme0n1", path="/dev/nvme0n1",
                           node_type="disk", transport="nvme")
        manager._storage_nodes[node.id] = node
        with patch("disk_view.disk_utils.shutil.which", side_effect=lambda name: "/usr/bin/nvme" if name == "nvme" else None):
            health = manager.collect_health(node.id)
        self.assertEqual(health.status, "healthy")
        self.assertEqual(health.source, "nvme-cli")
        self.assertEqual(next(m for m in health.metrics if m.name == "percentage_used").meaning,
                         "Estimated endurance consumed; not filesystem usage")
        self.assertEqual(calls[0][0], "nvme")


    def test_partial_nvme_health_log_is_unknown_not_healthy(self):
        payload = {"percentage_used": 8, "media_errors": 0}
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")
        manager = DeviceManager(runner=runner)
        node = StorageNode(id="259:2", name="nvme2n1", path="/dev/nvme2n1",
                           node_type="disk", transport="nvme")
        manager._storage_nodes[node.id] = node
        with patch("disk_view.disk_utils.shutil.which", side_effect=lambda name: "/usr/bin/nvme" if name == "nvme" else None):
            health = manager.collect_health(node.id)
        self.assertEqual(health.status, "unknown")

    def test_nvme_critical_warning_is_not_reported_healthy(self):
        payload = {"critical_warning": 2, "percentage_used": 5}
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")
        manager = DeviceManager(runner=runner)
        node = StorageNode(id="259:1", name="nvme1n1", path="/dev/nvme1n1",
                           node_type="disk", transport="nvme")
        manager._storage_nodes[node.id] = node
        with patch("disk_view.disk_utils.shutil.which", side_effect=lambda name: "/usr/bin/nvme" if name == "nvme" else None):
            health = manager.collect_health(node.id)
        self.assertEqual(health.status, "warning")


    def test_smartctl_warning_exit_is_not_reported_healthy(self):
        payload = {"smart_status": {"passed": True}, "temperature": {"current": 45}}
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 4, json.dumps(payload), "")
        manager = DeviceManager(runner=runner)
        node = StorageNode(id="8:2", name="sdc", path="/dev/sdc", node_type="disk")
        manager._storage_nodes[node.id] = node
        with patch("disk_view.disk_utils.shutil.which", side_effect=lambda name: "/usr/sbin/smartctl" if name == "smartctl" else None):
            health = manager.collect_health(node.id)
        self.assertEqual(health.status, "warning")

    def test_missing_health_utilities_are_explicitly_unavailable(self):
        manager = DeviceManager(runner=lambda *args, **kwargs: self.fail("no utility should run"))
        node = StorageNode(id="8:1", name="sdb", path="/dev/sdb", node_type="disk")
        manager._storage_nodes[node.id] = node
        with patch("disk_view.disk_utils.shutil.which", return_value=None):
            health = manager.collect_health(node.id)
        self.assertEqual(health.status, "unavailable")
        self.assertEqual(health.source, "none")
        self.assertTrue(health.error)


if __name__ == "__main__":
    unittest.main()
