import json
import os
import re
import subprocess
from typing import List, Dict, Optional, Tuple
from diskinfo import DiskInfo, Disk
from .models import BlockDevice, PartitionInfo

COMMON_FS = {"ext4", "xfs", "btrfs", "ntfs", "ntfs3", "vfat", "exfat", "f2fs"}
BLOCK_SIZE = 512  # diskinfo explicitly documents these APIs in 512-byte blocks.

class DeviceManager:
    """Collect block-device data; re-observe operating-system state after mutations."""
    def __init__(self, disk_info=None, runner=subprocess.run):
        self._di = disk_info if disk_info is not None else DiskInfo()
        self._runner = runner
        self._block_devices: List[BlockDevice] = []
        self._partitions: Dict[str, List[PartitionInfo]] = {}

    @property
    def block_devices(self): return self._block_devices
    @property
    def partitions(self): return self._partitions
    def get_all_partitions(self, block): return self._partitions.get(block.name, [])
    def get_partitons_count(self, block): return len(self.get_all_partitions(block))

    @staticmethod
    def _bytes_from_blocks(value):
        return None if value is None else int(value) * BLOCK_SIZE

    @staticmethod
    def _human_bytes(value):
        return "N/A" if value is None else f"{value / (1024**3):,.1f} GiB"

    @staticmethod
    def _get_model_family(block_path: str) -> Optional[str]:
        """Optional SMART enrichment; never part of base inventory discovery."""
        try:
            result = subprocess.run(["smartctl", "-i", block_path], capture_output=True,
                                    text=True, timeout=2, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode:
            return None
        for line in result.stdout.splitlines():
            if "Model Family:" in line:
                return line.split(":", 1)[1].strip() or None
        return None

    def refresh(self):
        devices, partitions = [], {}
        for block in self._di.get_disk_list(sorting=True):
            name = block.get_name()
            if "zram" in name.lower():
                continue
            size, unit = block.get_size_in_hrf(units=1)
            devices.append(BlockDevice(model=block.get_model() or "Unknown", name=name,
                path=block.get_path(), type=block.get_type_str() or "UNKNOWN",
                size=self._bytes_from_blocks(block.get_size()) or 0,
                size_str=f"{size:.1f} {unit}"))
            partitions[name] = self._fetch_partitions(name)
        self._block_devices, self._partitions = devices, partitions

    @staticmethod
    def _decode_mount_path(path):
        return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), path)

    def _mount_targets(self, path):
        try:
            result = self._runner(["findmnt", "--json", "--source", path, "--output", "TARGET"],
                capture_output=True, text=True, timeout=3, check=False)
            if result.returncode:
                return []
            data = json.loads(result.stdout or "{}")
            targets = []
            def collect(entries):
                for item in entries:
                    if item.get("target"):
                        targets.append(self._decode_mount_path(item["target"]))
                    collect(item.get("children", []))
            collect(data.get("filesystems", []))
            return list(dict.fromkeys(targets))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            return []

    def _fetch_partitions(self, disk_name):
        parts = []
        for partition in Disk(disk_name).get_partition_list():
            fs = partition.get_filesystem()
            fstype = (fs.get_fs_type() or "unknown") if fs else "unknown"
            part_name = partition.get_part_label() or ""
            size, unit = partition.get_part_size_in_hrf(units=1)
            fs_total = self._bytes_from_blocks(fs.get_fs_size()) if fs and fs.get_fs_size() else None
            points = self._mount_targets(partition.get_path())
            legacy = fs.get_fs_mounting_point() if fs else ""
            if legacy and legacy not in points:
                points.append(legacy)
            fs_free = available = None
            if points:
                try:
                    stats = os.statvfs(points[0])
                    block_bytes = stats.f_frsize or stats.f_bsize
                    fs_total = stats.f_blocks * block_bytes
                    fs_free = stats.f_bfree * block_bytes
                    available = stats.f_bavail * block_bytes
                except OSError:
                    pass
            parts.append(PartitionInfo(name=partition.get_name(), path=partition.get_path(),
                type=fstype, part_name=part_name, label=(fs.get_fs_label() or "") if fs else "",
                uuid=(fs.get_fs_uuid() or "") if fs else "", disk_parent=disk_name,
                size=self._bytes_from_blocks(partition.get_part_size()) or 0,
                size_str=f"{size:.1f} {unit}", filesystem_size=fs_total, free_size=fs_free,
                available_size=available, free_size_str=self._human_bytes(fs_free),
                mount_points=points, mount_point=points[0] if points else ""))
        return parts

    def refresh_partition_info(self, part):
        for updated in self._fetch_partitions(part.disk_parent):
            if updated.path == part.path:
                for field in ("type", "label", "uuid", "mount_point", "mount_points", "filesystem_size",
                              "free_size", "available_size", "free_size_str"):
                    setattr(part, field, getattr(updated, field))
                return
        part.set_mount_points([])
        part.filesystem_size = part.free_size = part.available_size = None
        part.free_size_str = "N/A"

    @staticmethod
    def _error_message(error):
        if isinstance(error, subprocess.CalledProcessError):
            detail = (error.stderr or error.stdout or "").strip()
            return detail or f"Command failed with exit code {error.returncode}."
        if isinstance(error, subprocess.TimeoutExpired):
            return f"Command timed out: {error.cmd}"
        return str(error)

    def _run_privileged(self, args):
        return self._runner(["sudo", *args], capture_output=True, text=True, timeout=15, check=True)

    def mount_partition(self, part) -> Tuple[bool, str]:
        if part.is_mounted: return True, "Already mounted."
        if part.type.lower() in {"", "unknown", "swap", "crypto_luks", "lvm2_member", "linux_raid_member"}:
            return False, "This partition does not have a supported mountable filesystem."
        target = os.path.join("/mnt", part.uuid or part.name)
        try:
            self._run_privileged(["mkdir", "-p", target])
            self._run_privileged(["mount", part.path, target])
        except (subprocess.SubprocessError, OSError) as error:
            self.refresh_partition_info(part)
            return False, self._error_message(error)
        self.refresh_partition_info(part)
        if target not in part.mount_points:
            return False, "Mount command completed, but the mount is not present in the system mount table."
        return True, ""

    def umount_partition(self, part) -> Tuple[bool, str]:
        targets = list(part.mount_points) or ([part.mount_point] if part.mount_point else [])
        if not targets: return False, "Partition is not mounted."
        errors = []
        targets.sort(key=lambda target: target.count(os.sep), reverse=True)
        for target in targets:
            try: self._run_privileged(["umount", target])
            except (subprocess.SubprocessError, OSError) as error: errors.append(self._error_message(error))
        self.refresh_partition_info(part)
        if part.mount_points:
            return False, "; ".join(errors) if errors else "One or more mount targets remain mounted."
        return True, "; ".join(errors) if errors else ""
