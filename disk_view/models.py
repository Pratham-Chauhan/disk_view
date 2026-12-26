from typing import Optional
from pydantic import BaseModel, computed_field, ConfigDict

class BlockDevice(BaseModel):
    model_config = ConfigDict(extra="ignore")
    model_family: Optional[str] = None
    model: str = "Unknown"
    name: str
    path: str
    type: str = "UNKNOWN"
    size: int = 0  # bytes
    size_str: str = "N/A"

class PartitionInfo(BaseModel):
    name: str
    path: str
    type: str = "unknown"
    part_name: str = ""
    label: str = ""
    uuid: str = ""
    mount_point: str = ""
    mount_points: list[str] = []
    disk_parent: str
    size: int = 0  # partition capacity, bytes
    size_str: str = "N/A"
    filesystem_size: Optional[int] = None
    free_size: Optional[int] = None
    available_size: Optional[int] = None
    free_size_str: str = "N/A"

    @computed_field
    @property
    def used_size(self) -> Optional[int]:
        if self.filesystem_size is None or self.free_size is None:
            return None
        return max(0, self.filesystem_size - self.free_size)

    @computed_field
    @property
    def used_size_str(self) -> str:
        return "N/A" if self.used_size is None else f"{self.used_size / (1024**3):,.1f} GiB"

    @computed_field
    @property
    def used_percent(self) -> Optional[float]:
        if not self.mount_points or not self.filesystem_size or self.used_size is None:
            return None
        return round(self.used_size / self.filesystem_size * 100, 2)

    @computed_field
    @property
    def free_percent(self) -> Optional[float]:
        if not self.mount_points or not self.filesystem_size or self.free_size is None:
            return None
        return round(self.free_size / self.filesystem_size * 100, 2)

    @property
    def is_mounted(self) -> bool:
        return bool(self.mount_points or self.mount_point)

    def set_mount_points(self, points: list[str]) -> None:
        self.mount_points = list(dict.fromkeys(points))
        self.mount_point = self.mount_points[0] if self.mount_points else ""
