from diskinfo import DiskType, DiskInfo, Disk
import subprocess
from typing import List, Literal, Optional
from pydantic import BaseModel, computed_field


class BlockDevice(BaseModel):
    model_family: Optional[str] = None
    model: str
    name: str
    path: str
    type: Literal['HDD', 'SSD', 'NVME', 'LOOP']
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
    free_size: int
    free_size_str: str
    mount_pont: str

    @computed_field
    @property
    def used_size(self) -> int:
        return self.size - self.free_size

    @computed_field
    @property
    def used_size_str(self) -> str:
        return f"{self.used_size / (1000**3):,.1f} GB"
    

def get_model_family(block_path):
    res = subprocess.run(['sudo', 'smartctl', '-i', block_path], stdout=subprocess.PIPE)
    res = res.stdout.decode('utf-8').split('\n')
    model_family = None
    for line in res:
        if 'Model Family:' in line:
            model_family = line.split(':')[1].strip()

    return model_family


di = DiskInfo()
block_devices: List[BlockDevice] = []
partition_dict = {}


# Get all partitions for each block
def get_partitions(block_name):
    d = Disk(block_name)
    plist = d.get_partition_list()
    lis = []

    for partition in plist:
        fstype = partition.get_fs_type()
        part_name = partition.get_part_label()
        part_label = partition.get_fs_label()

        size, unit = partition.get_part_size_in_hrf()
        fsize, funit = partition.get_fs_free_size_in_hrf()
        
        if 'EFI system' in part_name:
            continue

        if fstype in ['vfat', 'ntfs', 'ext4', 'btrfs', 'exfat']:
            p = PartitionInfo(
                name=partition.get_name(),
                path=partition.get_path(),
                type=fstype,
                part_name=part_name,
                label=part_label,
                uuid=partition.get_fs_uuid(),
                size=partition.get_part_size()*512,
                size_str=f"{int(size)} {unit}",
                free_size=partition.get_fs_free_size()*512,
                free_size_str=f"{fsize:,.1f} {funit}",
                mount_pont=partition.get_fs_mounting_point()
            )

            # print(p)
            if p.size/(1024**3) > 1:  # > 1GB
                lis.append(p)

    return lis

# get_partitions('sda')


# Get all block devices
for block in di.get_disk_list(sorting=True):
    if 'zram' in block.get_name():
        continue

    size, unit = block.get_size_in_hrf()

    blk = BlockDevice(
        model_family=get_model_family(block.get_path()),
        model=block.get_model(),
        name=block.get_name(),
        path=block.get_path(),
        type=block.get_type_str(),
        size=block.get_size()*512,
        size_str=f"{int(size)} {unit}"
    )

    block_devices.append(blk)

    # print(blk)
    # print()

    lis = get_partitions(blk.name)
    partition_dict[blk.name] = lis
