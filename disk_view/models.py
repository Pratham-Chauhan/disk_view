from pydantic import BaseModel, computed_field
from typing import Literal, Optional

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
    mount_point: str = ""
    disk_parent: str
    size: int
    size_str: str
    free_size: int = 0
    free_size_str: str = "N/A"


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
        return round((self.used_size / self.size) * 100, 2)

    @computed_field
    @property
    def free_percent(self) -> float:
        if not self.mount_point or self.size == 0:
            return 100.0
        return round((self.free_size / self.size) * 100, 2)

    @property
    def is_mounted(self) -> bool:
        return bool(self.mount_point)
