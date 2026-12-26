"""Typed, loss-minimising models for Linux block storage and filesystems."""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field


class MountInstance(BaseModel):
    """One mount namespace entry; a filesystem may have several instances."""
    source: str = ""
    sources: list[str] = Field(default_factory=list)
    target: str
    filesystem_type: str = "unknown"
    options: str = ""
    uuid: str = ""


class FilesystemInfo(BaseModel):
    """Filesystem identity and capacity, independent of its backing block node."""
    identity: str
    source: str = ""
    sources: list[str] = Field(default_factory=list)
    filesystem_type: str = "unknown"
    version: str = ""
    label: str = ""
    uuid: str = ""
    size: Optional[int] = None
    used: Optional[int] = None
    available: Optional[int] = None
    mount_targets: list[str] = Field(default_factory=list)


class HealthMetric(BaseModel):
    name: str
    value: str | int | float | bool
    unit: str = ""
    meaning: str = ""
    source: str = ""


class DeviceHealth(BaseModel):
    device_id: str
    path: str
    device_class: str
    source: str = "none"
    status: str = "unavailable"
    metrics: list[HealthMetric] = Field(default_factory=list)
    error: str = ""


class StorageNode(BaseModel):
    """A block-layer node. Edges are explicit and IDs are stable within a host scan."""
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    path: str = ""
    kernel_name: str = ""
    node_type: str = "unknown"
    size: int = 0
    parent_name: str = ""
    parent_id: Optional[str] = None
    children: list[str] = Field(default_factory=list)
    backing_devices: list[str] = Field(default_factory=list)
    holders: list[str] = Field(default_factory=list)
    topology_complete: bool = True
    model: str = ""
    vendor: str = ""
    serial: str = ""
    transport: str = ""
    rotational: Optional[bool] = None
    removable: Optional[bool] = None
    read_only: Optional[bool] = None
    major_minor: str = ""
    filesystem_type: str = "unknown"
    filesystem_version: str = ""
    filesystem_label: str = ""
    filesystem_uuid: str = ""
    signature_uuid: str = ""
    partition_label: str = ""
    partition_uuid: str = ""
    partition_type: str = ""
    partition_table_type: str = ""
    mount_points: list[str] = Field(default_factory=list)
    filesystem_size: Optional[int] = None
    filesystem_used: Optional[int] = None
    filesystem_available: Optional[int] = None
    filesystem_use_percent: Optional[float] = None

    @property
    def is_partition(self) -> bool:
        return self.node_type.lower() == "part"


class BlockDevice(BaseModel):
    model_config = ConfigDict(extra="ignore")
    model_family: Optional[str] = None
    model: str = "Unknown"
    name: str
    path: str
    type: str = "UNKNOWN"
    node_type: str = "unknown"
    size: int = 0
    size_str: str = "N/A"
    identity: str = ""
    transport: str = ""
    vendor: str = ""
    serial: str = ""
    rotational: Optional[bool] = None
    removable: Optional[bool] = None
    read_only: Optional[bool] = None


class PartitionInfo(BaseModel):
    name: str
    path: str
    type: str = "unknown"
    part_name: str = ""
    label: str = ""
    uuid: str = ""
    signature_uuid: str = ""
    mount_point: str = ""
    mount_points: list[str] = Field(default_factory=list)
    disk_parent: str
    size: int = 0
    size_str: str = "N/A"
    filesystem_size: Optional[int] = None
    free_size: Optional[int] = None
    available_size: Optional[int] = None
    free_size_str: str = "N/A"
    capacity_issue: str = ""
    node_id: str = ""
    parent_id: Optional[str] = None
    parent_name: str = ""
    backing_devices: list[str] = Field(default_factory=list)
    holders: list[str] = Field(default_factory=list)
    node_type: str = "part"
    partition_uuid: str = ""
    partition_type: str = ""
    filesystem_version: str = ""
    vendor: str = ""
    model: str = ""
    serial: str = ""
    transport: str = ""
    major_minor: str = ""

    @computed_field
    @property
    def used_size(self) -> Optional[int]:
        if self.filesystem_size is None or self.free_size is None or self.capacity_warning:
            return None
        return self.filesystem_size - self.free_size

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
        if not self.mount_points or not self.filesystem_size or self.free_size is None or self.capacity_warning:
            return None
        return round(self.free_size / self.filesystem_size * 100, 2)

    @computed_field
    @property
    def capacity_warning(self) -> str:
        if self.capacity_issue:
            return self.capacity_issue
        total, free, available = self.filesystem_size, self.free_size, self.available_size
        if total is not None and total < 0:
            return "Filesystem total capacity is negative."
        if free is not None and free < 0:
            return "Filesystem free capacity is negative."
        if total is not None and free is not None and free > total:
            return "Filesystem free capacity exceeds total capacity."
        if available is not None and available < 0:
            return "Filesystem available capacity is negative."
        if free is not None and available is not None and available > free:
            return "Filesystem available capacity exceeds free capacity."
        if total is not None and available is not None and available > total:
            return "Filesystem available capacity exceeds total capacity."
        return ""

    @property
    def is_mounted(self) -> bool:
        return bool(self.mount_points or self.mount_point)

    def set_mount_points(self, points: list[str]) -> None:
        self.mount_points = list(dict.fromkeys(points))
        self.mount_point = self.mount_points[0] if self.mount_points else ""
