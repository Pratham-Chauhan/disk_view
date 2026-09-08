import os
import subprocess
from diskinfo import DiskInfo, Disk
from .models import BlockDevice, PartitionInfo
from typing import List, Dict, Optional, Tuple

COMMON_FS = {
    "ext4",
    "xfs",
    "btrfs",
    "ntfs",
    "ntfs3",
    "vfat",
    "exfat",
    "f2fs",
}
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

    def get_all_partitions(self, block: BlockDevice) -> List[PartitionInfo]:
        return self._partitions.get(block.name, [])

    def get_partitons_count(self, block: BlockDevice) -> int:
        return len(self._partitions.get(block.name, []))

    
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
            fs = partition.get_filesystem()
            fstype = fs.get_fs_type()
            part_label = fs.get_fs_label() or ""
            part_name = partition.get_part_label() or ""

            size, unit = partition.get_part_size_in_hrf()
            
            if ('EFI system' in part_name) or (fstype == 'vfat' and part_name == ''):
                # Potentially skip small EFI or boot partitions if desired, 
                # but let's keep it consistent.
                ...

            # Only include common data partitions to avoid clutter
            if fstype in COMMON_FS:
                f_size = fs.get_fs_free_size()
                if f_size is not None:
                    free_size = f_size * 512
                    fsize_hr, funit = fs.get_fs_free_size_in_hrf()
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
                    uuid=fs.get_fs_uuid() or "",
                    size=partition.get_part_size() * 512,
                    size_str=f"{int(size)} {unit}",
                    free_size=free_size,
                    free_size_str=free_size_str,
                    mount_point=fs.get_fs_mounting_point() or "",
                    disk_parent=disk_name
                )

                # Filter out very small partitions if desired (e.g. < 100MB)
                # if p.size > 100 * 1024 * 1024:
                parts.append(p)

        return parts

    def refresh_partition_info(self, part: PartitionInfo) -> None:
        """Update a single partition's info (e.g. after mount/umount)"""
        updated_parts = self._fetch_partitions(part.disk_parent)
        for up in updated_parts:
            if up.name == part.name:
                # Update fields in-place if possible or just replace in the list
                part.free_size = up.free_size
                part.free_size_str = up.free_size_str
                part.mount_point = up.mount_point
                break

    @staticmethod
    def _subprocess_error_message(error: subprocess.CalledProcessError) -> str:
        output = error.stderr or error.output or ""
        message = output.strip()
        if message:
            return message

        return f"Command failed with exit code {error.returncode}."

    def mount_partition(self, part: PartitionInfo) -> Tuple[bool, str]:
        if part.is_mounted:
            return True, ""

        # Use UUID if available, else name
        target_name = part.uuid if part.uuid else part.name
        target = os.path.join('/mnt/', target_name)

        try:
            subprocess.run(['sudo', 'mkdir', '-p', target], check=True, capture_output=True, text=True)
            subprocess.run(['sudo', 'mount', part.path, target], check=True, capture_output=True, text=True)
            self.refresh_partition_info(part)
            # if not part.mount_point:
            #     part.mount_point = target
            return True, ""
        except subprocess.CalledProcessError as error:
            return False, self._subprocess_error_message(error)

    def umount_partition(self, part: PartitionInfo) -> Tuple[bool, str]:
        try:
            subprocess.run(['sudo', 'umount', part.path], check=True, capture_output=True, text=True)
            self.refresh_partition_info(part)
            if part.mount_point:
                part.mount_point = ""
            return True, ""
        
        except subprocess.CalledProcessError as error:
            return False, self._subprocess_error_message(error)

