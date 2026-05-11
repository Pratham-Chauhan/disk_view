import os
import subprocess
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, computed_field
from diskinfo import DiskInfo, Disk


class BlockDevice(BaseModel):
    model_family: Optional[str] = None
    model: str
    name: str
    path: str
    type: Literal['HDD', 'SSD', 'NVME', 'LOOP']
    size: int
    size_str: str


class PartitionInfo(BaseModel):
    name: str
    path: str
    type: str
    part_name: str
    label: str
    uuid: str
    size: int
    size_str: str
    free_size: int = 0
    free_size_str: str = "N/A"
    mount_point: str = ""

    @computed_field
    @property
    def used_size(self) -> int:
        return self.size - self.free_size

    @computed_field
    @property
    def used_size_str(self) -> str:
        if self.used_size < 0: return "0 GB"
        return f"{self.used_size / (1024**3):,.1f} GiB"

    @computed_field
    @property
    def used_percent(self) -> float:
        if not self.mount_point or self.size == 0:
            return 0.0
        return (self.used_size / self.size)

    @computed_field
    @property
    def free_percent(self) -> float:
        if not self.mount_point or self.size == 0:
            return 1.0
        return (self.free_size / self.size)

    def is_mounted(self) -> bool:
        return bool(self.mount_point)


class DeviceManager:
    """Repository pattern: single source of truth for all block devices & partitions."""

    def __init__(self):
        self._di = DiskInfo()
        self._block_devices: List[BlockDevice] = []
        self._partitions: Dict[str, List[PartitionInfo]] = {}

    @property
    def block_devices(self) -> List[BlockDevice]:
        return self._block_devices

    @property
    def partitions(self) -> Dict[str, List[PartitionInfo]]:
        return self._partitions

    def get_partitions(self, block: BlockDevice) -> List[PartitionInfo]:
        return self._partitions.get(block.name, [])

    @staticmethod
    def _get_model_family(block_path: str) -> Optional[str]:
        try:
            out = subprocess.run(['sudo', 'smartctl', '-i', block_path], capture_output=True, text=True, timeout=2)
            if out.returncode != 0:
                return None

            for line in out.stdout.split('\n'):
                if 'Model Family:' in line:
                    return line.split(':')[1].strip()
        except (subprocess.SubprocessError, subprocess.TimeoutExpired):
            pass
        return None

    def refresh(self) -> None:
        """Fetch all block devices and their partitions."""
        self._block_devices.clear()
        self._partitions.clear()

        for block in self._di.get_disk_list(sorting=True):
            if 'zram' in block.get_name().lower():
                continue

            size, unit = block.get_size_in_hrf()

            blk = BlockDevice(
                model_family=self._get_model_family(block.get_path()),
                model=block.get_model(),
                name=block.get_name(),
                path=block.get_path(),
                type=block.get_type_str(),
                size=block.get_size() * 512,
                size_str=f"{int(size)} {unit}",
            )

            self._block_devices.append(blk)
            self._partitions[blk.name] = self._fetch_partitions(blk.name)

    def _fetch_partitions(self, disk_name: str) -> List[PartitionInfo]:
        parts: List[PartitionInfo] = []
        disk = Disk(disk_name)
        
        for partition in disk.get_partition_list():
            fstype = partition.get_fs_type()
            part_name = partition.get_part_label() or ""
            part_label = partition.get_fs_label() or ""

            size, unit = partition.get_part_size_in_hrf()
            
            if 'EFI system' in part_name or fstype == 'vfat' and part_name == '':
                # Potentially skip small EFI or boot partitions if desired, 
                # but let's keep it consistent.
                pass

            # Only include common data partitions to avoid clutter
            if fstype in ['vfat', 'ntfs', 'ext4', 'btrfs', 'exfat', 'xfs']:
                f_size = partition.get_fs_free_size()
                if f_size is not None:
                    free_size = f_size * 512
                    fsize_hr, funit = partition.get_fs_free_size_in_hrf()
                    free_size_str = f"{fsize_hr:,.1f} {funit}"
                else:
                    free_size = 0
                    free_size_str = "N/A"

                p = PartitionInfo(
                    name=partition.get_name(),
                    path=partition.get_path(),
                    type=fstype,
                    part_name=part_name,
                    label=part_label,
                    uuid=partition.get_fs_uuid() or "",
                    size=partition.get_part_size() * 512,
                    size_str=f"{int(size)} {unit}",
                    free_size=free_size,
                    free_size_str=free_size_str,
                    mount_point=partition.get_fs_mounting_point() or "",
                )

                # Filter out very small partitions if desired (e.g. < 100MB)
                if p.size > 100 * 1024 * 1024:
                    parts.append(p)

        return parts

    def refresh_partition_info(self, part: PartitionInfo) -> None:
        """Update a single partition's info (e.g. after mount)."""
        # Find the disk name from part name (e.g. sda1 -> sda)
        # This is a bit naive but works for most linux naming
        import re
        match = re.match(r'([a-z]+[a-z])\d+', part.name)
        if not match:
            match = re.match(r'(nvme\d+n\d+)p\d+', part.name)
        
        if match:
            disk_name = match.group(1)
            updated_parts = self._fetch_partitions(disk_name)
            for up in updated_parts:
                if up.name == part.name:
                    # Update fields in-place if possible or just replace in the list
                    part.free_size = up.free_size
                    part.free_size_str = up.free_size_str
                    part.mount_point = up.mount_point
                    break

    def mount_partition(self, part: PartitionInfo) -> bool:
        if part.is_mounted():
            return True

        # Use UUID if available, else name
        target_name = part.uuid if part.uuid else part.name
        target = os.path.join('/mnt/', target_name)

        try:
            subprocess.run(['sudo', 'mkdir', '-p', target], check=True, capture_output=True)
            subprocess.run(['sudo', 'mount', part.path, target], check=True, capture_output=True)
            self.refresh_partition_info(part)
            return True
        except subprocess.CalledProcessError:
            return False

    def umount_partition(self, part: PartitionInfo) -> bool:
        try:
            subprocess.run(['sudo', 'umount', part.path], check=True, capture_output=True)
            self.refresh_partition_info(part)
            return True
        except subprocess.CalledProcessError:
            return False


# Singleton instance
device_manager = DeviceManager()
