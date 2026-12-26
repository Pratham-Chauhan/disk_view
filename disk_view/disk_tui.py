from enum import Enum, auto
import argparse
import math
from textual.app import App, ComposeResult
from textual.reactive import reactive
from textual.widgets import DataTable, Footer, Header, Static
from textual.widget import Widget
from textual.screen import ModalScreen, Screen
from textual.containers import Vertical, VerticalScroll
from textual import events

from .disk_utils import DeviceManager, BlockDevice, PartitionInfo

PBOX_HEIGHT = 6
NUMBER_OF_COLS = 3
# Singleton instance
device_manager = DeviceManager()


class InfoScreen(Screen):
    BINDINGS = [
        ("escape", "app.pop_screen", "Close"),
        ("i", "app.pop_screen", "Close"),
        ("q", "app.pop_screen", "Close"),
    ]

    def __init__(self):
        super().__init__()
        self.info_tb = DataTable(id="info_tb", zebra_stripes=True)
        self.header_text = Static("", id="info_title")

    def compose(self) -> ComposeResult:
        with Vertical(id="info_modal"):
            yield self.header_text
            yield self.info_tb
            yield Static("Press ESC or 'i' to close", id="info_footer")

    # def on_mount(self):
    #     self.update_data()

    @staticmethod
    def _format_bytes(value):
        return "N/A" if value is None else f"{value / (1024**3):,.1f} GiB"

    def update_data(self, data: PartitionInfo):
        self.info_tb.clear(columns=True)
        self.info_tb.add_columns("Key", "Value")

        # data = self.pinfo
        self.header_text.content = f"[b]Details for {data.name}[/b]"
        self.info_tb.add_row("Name", data.name)
        self.info_tb.add_row("Path", data.path)
        self.info_tb.add_row("Type", data.type)

        if data.label:
            self.info_tb.add_row("Label", data.label)
        if data.part_name:
            self.info_tb.add_row("Partition Name", data.part_name)

        self.info_tb.add_row("Filesystem UUID", data.uuid or "Unknown")
        if data.signature_uuid:
            self.info_tb.add_row("Content Signature UUID", data.signature_uuid)
        self.info_tb.add_row("Size", data.size_str)
        self.info_tb.add_row("Storage node type", data.node_type)
        self.info_tb.add_row("Node identity", data.node_id or "Unknown")
        self.info_tb.add_row("Parent node", data.parent_name or "None / top-level")
        self.info_tb.add_row("Parent identity", data.parent_id or "Not in current inventory")
        self.info_tb.add_row("Major:Minor", data.major_minor or "Unknown")
        if data.vendor or data.model:
            self.info_tb.add_row("Device", " ".join(x for x in (data.vendor, data.model) if x))
        if data.serial:
            self.info_tb.add_row("Serial", data.serial)
        if data.transport:
            self.info_tb.add_row("Transport", data.transport)
        if data.filesystem_version:
            self.info_tb.add_row("Filesystem Version", data.filesystem_version)
        if data.partition_uuid:
            self.info_tb.add_row("Partition UUID", data.partition_uuid)
        if data.partition_type:
            self.info_tb.add_row("Partition Type", data.partition_type)
        if data.backing_devices:
            self.info_tb.add_row("Backed by", ", ".join(data.backing_devices))
        if data.holders:
            self.info_tb.add_row("Held by", ", ".join(data.holders))

        if data.is_mounted:
            self.info_tb.add_row("Filesystem Size", self._format_bytes(data.filesystem_size))
            self.info_tb.add_row("Free Size", self._format_bytes(data.free_size))
            self.info_tb.add_row("Available to User", self._format_bytes(data.available_size))
            self.info_tb.add_row("Used Size", data.used_size_str)
            self.info_tb.add_row("Usage %", "N/A" if data.used_percent is None else f"{data.used_percent:.2f}%")
            self.info_tb.add_row("Mount Point(s)", ", ".join(data.mount_points) or data.mount_point)
        else:
            self.info_tb.add_row("Mount Point", "[i]Not mounted[/i]")

        self.info_tb.cursor_type = "row"


class PartUsageBar(Widget):
    free_percent = reactive(1.0)

    def __init__(self, free_percent: float):
        super().__init__()
        self.free_percent = free_percent

    def compose(self) -> ComposeResult:
        yield Static("", id="occupy_space")
        yield Static("", id="free_space")

    def watch_free_percent(self, value: float) -> None:
        self.update_bar()

    def on_mount(self) -> None:
        self.update_bar()

    def update_bar(self) -> None:
        occupy = next(iter(self.query("#occupy_space")), None)
        free = next(iter(self.query("#free_space")), None)
        if occupy is None or free is None:
            return
        occupy.styles.width = f"{max(0.0, min(100.0, 100-self.free_percent))}%"
        free.styles.width = f"{max(0.0, min(100.0, self.free_percent))}%"


class PartBox(Widget):
    # can_focus = True
    show_used = reactive(False)

    def __init__(self, pinfo: PartitionInfo, **kwargs):
        super().__init__(**kwargs)
        self.pinfo = pinfo
        # self.small_p = pinfo.size <= (100 * 1024 * 1024)

    def compose(self):
        with Vertical():
            display_name = self.pinfo.label or self.pinfo.part_name or ""

            yield Static(f"[b]{display_name}[/b]", id="part_label")

            self.usage_bar = PartUsageBar(self.pinfo.free_percent or 0.0)
            yield self.usage_bar
            yield Static("", id="size_info")

    def on_mount(self):
        self.border_title = self.pinfo.name  # + f" #{self.id}"
        self.update_info()

    def set_hidden(self, hidden: bool):
        if hidden:
            self.add_class("hidden")
        else:
            self.remove_class("hidden")

    def is_navigable(self):
        return not self.has_class("hidden")

    def update_info(self):
        size_info_widget = self.query_one("#size_info")
        if self.pinfo.is_mounted:
            if self.show_used:
                size_info_widget.update(
                    f"{self.pinfo.used_size_str} used of {self.pinfo.filesystem_size / (1024**3):,.1f} GiB filesystem ({self.pinfo.type.upper()})" if self.pinfo.filesystem_size is not None else "Filesystem usage unavailable"
                )
            else:
                size_info_widget.update(
                    f"{self.pinfo.free_size_str} free of {self.pinfo.filesystem_size / (1024**3):,.1f} GiB filesystem ({self.pinfo.type.upper()})" if self.pinfo.filesystem_size is not None else "Filesystem capacity unavailable"
                )
        else:
            size_info_widget.update(
                f"{self.pinfo.size_str} ({self.pinfo.type.upper()})"
            )

        self.usage_bar.display = self.pinfo.free_percent is not None
        self.usage_bar.free_percent = self.pinfo.free_percent or 0.0

    def watch_show_used(self, show_used: bool):
        self.update_info()


class BlockDeviceBox(Widget):
    n_cols = reactive(NUMBER_OF_COLS)

    def __init__(self, info: BlockDevice, b_idx: int, **kwargs):
        super().__init__(**kwargs)
        self.block_data = info
        self.b_idx = b_idx
        self.partitions = device_manager.get_all_partitions(self.block_data)
        self.part_len = len(self.partitions)

        self.nav_map = []

    def compose(self) -> ComposeResult:
        for p_idx, part in enumerate(self.partitions):
            yield PartBox(part, id=f"p_{self.b_idx}_{p_idx}")

    def on_mount(self):
        model = self.block_data.model_family or self.block_data.model
        transport = f" [{self.block_data.transport}]" if self.block_data.transport else ""
        title_str = f"{model}{transport} {self.block_data.size_str:>6}"

        if self.block_data.type in ['NVME', 'SSD']:
            self.add_class("ssd")

        self.border_title = title_str
        self.border_subtitle = self.block_data.name

        self.update_navigation_map()
        self.watch_n_cols()

    def update_navigation_map(self):
        self.nav_map.clear()

        for p_widget in self.query(PartBox):
            if p_widget.is_navigable():
                p_i = int(p_widget.id.split("_")[2])
                self.nav_map.append(p_i)


    def first_partition(self):
        if not self.nav_map:
            return None

        return self.nav_map[0]

    def get_nav_index(self, p_idx):
        try:
            return self.nav_map.index(p_idx)
        except ValueError:
            return -1
    
    def next_partition(self, curr_p, inc) -> int | None:
        if not self.nav_map:
            return None
        try:
            current = self.get_nav_index(curr_p)
            if current < 0:
                return self.nav_map[0] if inc >= 0 else self.nav_map[-1]
            next_ = self.nav_map[(current + inc) % len(self.nav_map)]
            return next_

        except ValueError:
            return self.nav_map[0]

    def watch_n_cols(self):
        ''' Refresh block widget height and number of columns '''
        self.NUMBER_OF_ROWS = math.ceil(len(self.nav_map) / self.n_cols) if self.n_cols > 0 else 1
        self.styles.height = self.NUMBER_OF_ROWS * PBOX_HEIGHT + 2
        self.styles.grid_size_columns = self.n_cols

    def on_resize(self, event: events.Resize):
        if event.size.width < 80:
            self.n_cols = 1
        elif event.size.width < 120:
            self.n_cols = 2
        else:
            self.n_cols = NUMBER_OF_COLS


class PartitionFilter(Enum):
    ALL = auto()
    HIDE_EXTRA = auto()
    HIDE_EXTRA_PLUS = auto()


class DiskTuiApp(App):
    CSS_PATH = "disk_tui.tcss"

    BINDINGS = [
        ("j", "move_ud(1)", "Down"),
        ("k", "move_ud(-1)", "Up"),
        ("l", "move_lr(1)", "Right"),
        ("h", "move_lr(-1)", "Left"),
        ("down", "move_ud(1)", "Down"),
        ("up", "move_ud(-1)", "Up"),
        ("right", "move_lr(1)", "Right"),
        ("left", "move_lr(-1)", "Left"),

        ("i", "show_info", "Info"),
        ("m", "mount_partition", "Mount"),
        ("M", "umount_partition", "Unmount"),
        ("u", "toggle_usage", "Usage Toggle"),
        ("r", "refresh", "Refresh"),
        ("p", "toggle_partition_filter", "all/<100MiB/<=1GiB"),
        ("q", "quit", "Quit"),
    ]

    def __init__(self):
        super().__init__()
        self.b_idx = 0  # current selected block
        self.p_idx = 0  # current selected partition
        self.ibox = None
        self.partition_filter = PartitionFilter.ALL

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll(id="main_container"):
            for b_idx, block in enumerate(device_manager.block_devices):
                yield BlockDeviceBox(block, b_idx, id=f"block_{b_idx}")

        yield Footer()

    def on_mount(self):
        if device_manager.last_error:
            self.notify(
                f"Storage inventory could not be refreshed: {device_manager.last_error}",
                title="Inventory error", severity="error",
            )
        if not self.query(PartBox):
            self.notify("No block-device partitions or layers are available.", severity="warning")
            return
        self._select_first_visible()

    @property
    def current_selected(self) -> PartBox:
        """Returns the currently selected PartBox widget based on b_idx and p_idx."""
        return self.query_one(f"#p_{self.b_idx}_{self.p_idx}", PartBox)

    def part_exist(self, b_idx: int, p_idx: int) -> bool:
        return next(iter(self.query(f"#p_{b_idx}_{p_idx}")), None)

    def action_move_lr(self, dir_):
        """Move selection Left/Right within the current block device."""
        target_block = next(iter(self.query(f"#block_{self.b_idx}")), None)
        if target_block is None:
            return None
        # look at navigation map and give next non-hidden partition
        new_index = target_block.next_partition(self.p_idx, dir_)

        if new_index is None:
            return None

        else:
            self._navigate_to(self.b_idx, new_index)
            if self.ibox:  # update info box as well
                self.ibox.update_data(self.current_selected.pinfo)

    def action_move_ud(self, dir_):
        """Move selection Up/Down between block devices."""
        n_blocks = len(device_manager.block_devices)
        if n_blocks == 0 or not self.query(BlockDeviceBox):
            self.b_idx = self.p_idx = 0
            return None
        new_b_idx = (self.b_idx + dir_) % n_blocks

        # current_block = self.query_one(f"#block_{self.b_idx}", BlockDeviceBox)
        # new_index = current_block.get_nav_index(self.p_idx)

        target_block = self.query_one(f"#block_{new_b_idx}", BlockDeviceBox)
        new_p_idx = target_block.first_partition()
        
        # try:
        #     new_p_idx = target_block.nav_map[new_index]
        # except: 
        #     new_p_idx = target_block.nav_map[-1]

        if new_p_idx is None:
            return None
        else:
            self._navigate_to(new_b_idx, new_p_idx)
            target_block.scroll_visible() # focus blockdevice widget

            if self.ibox:  # update info box as well
                self.ibox.update_data(self.current_selected.pinfo)

    # def _checking_next_move(self, x: int, y: int, dir_: str = 'lr') -> tuple[int, int] | None:
    #     print(f"Navigate to {x}, {y}")

    #     # Update block index with wrapping
    #     n_blocks = len(device_manager.block_devices)
    #     new_b_idx = x % n_blocks

    #     # Get number of partitions in target block to wrap partition index
    #     target_block = self.query_one(f"#block_{new_b_idx}", BlockDeviceBox)
    #     n_parts = target_block.part_len

    #     if n_parts > 0:
    #         if dir_ == 'ud':
    #             new_p_idx = y
    #         elif dir_ == 'lr':
    #             new_p_idx = y % n_parts

    #         if self.part_exist(new_b_idx, new_p_idx):
    #             return (new_b_idx, new_p_idx)
    #         else:  # go to last possible partition
    #             return (new_b_idx, n_parts-1)

        # else:
        #     return False

    def _navigate_to(self, new_b_idx: int, new_p_idx: int) -> None:

        current = next(iter(self.query(f"#p_{self.b_idx}_{self.p_idx}")), None)
        if current is not None:
            current.remove_class("selected")

        self.b_idx = new_b_idx
        self.p_idx = new_p_idx

        target = next(iter(self.query(f"#p_{self.b_idx}_{self.p_idx}")), None)
        if target is None:
            return
        target.add_class("selected")
        target.scroll_visible() # focus selected

        # print(target.pinfo.name, target.pinfo.free_percent, target.pinfo.mount_point)

    def refresh_partition_visibility(self):

        for part in self.query(PartBox):
            if self.partition_filter == PartitionFilter.ALL:
                part.set_hidden(False)

            elif self.partition_filter == PartitionFilter.HIDE_EXTRA:
                condition = part.pinfo.size < (100 * 1024 * 1024)  # 100 MiB
                part.set_hidden(condition)

            elif self.partition_filter == PartitionFilter.HIDE_EXTRA_PLUS:
                condition = part.pinfo.size <= (1024 * 1024 * 1024)  # 1 GiB
                part.set_hidden(condition)

    # ── actions ──────────────────────────────────────────────

    def _select_first_visible(self):
        for block in self.query(BlockDeviceBox):
            first = block.first_partition()
            if first is not None:
                self._navigate_to(block.b_idx, first)
                return
        self.b_idx = self.p_idx = 0

    def action_toggle_partition_filter(self):
        modes = list(PartitionFilter)
        next_mode = modes[(modes.index(self.partition_filter) + 1) % len(modes)]

        self.partition_filter = next_mode
        self.refresh_partition_visibility()

        for block in self.query(BlockDeviceBox):
            block.update_navigation_map()
            block.watch_n_cols()
        selected = self.query_one_optional(f"#p_{self.b_idx}_{self.p_idx}", PartBox)
        if selected is None or not selected.is_navigable():
            self._select_first_visible()

    # def action_move_lr(self, dir_: int) -> None:
    #     """Move selection Left/Right within the current block device."""

    #     next_moves = self._checking_next_move(self.b_idx, self.p_idx + dir_, "lr")
    #     if next_moves:
    #         self._navigate_to(*next_moves)

    #         if self.ibox: # update info box as well
    #             self.ibox.update_data(self.current_selected.pinfo)
    #     else:
    #         print('Next move not possible')

    # def action_move_ud(self, dir_: int) -> None:
    #     """Move selection Up/Down between block devices."""

    #     next_moves =  self._checking_next_move(self.b_idx + dir_, self.p_idx, "ud")
    #     if next_moves:
    #         self._navigate_to(*next_moves)

    #         # update info box as well
    #         if self.ibox:
    #             self.ibox.update_data(self.current_selected.pinfo)
    #     else:
    #         print('Next move not possible - up/down')

    # Mount Partition

    def action_mount_partition(self):
        """Attempts to mount the currently selected partition."""
        part_box = self.query_one_optional(f"#p_{self.b_idx}_{self.p_idx}", PartBox)
        if part_box is None or not part_box.is_navigable():
            self.notify("No visible partition is selected.", severity="warning")
            return

        success, message = device_manager.mount_partition(part_box.pinfo)
        if success:
            part_box.update_info()
            if self.ibox:
                self.ibox.update_data(part_box.pinfo)
            self.notify(message=f"Mounted {part_box.pinfo.name}")
        else:
            self.notify(message=message, title=f"Failed to mount {part_box.pinfo.name}", severity="error")

    # Unmount Partition
    def action_umount_partition(self):
        """Attempts to unmount the currently selected partition."""
        part_box = self.query_one_optional(f"#p_{self.b_idx}_{self.p_idx}", PartBox)
        if part_box is None or not part_box.is_navigable():
            self.notify("No visible partition is selected.", severity="warning")
            return

        success, message = device_manager.umount_partition(part_box.pinfo)
        if success:
            part_box.update_info()
            if self.ibox:
                self.ibox.update_data(part_box.pinfo)

            self.notify(f"Unmounted {part_box.pinfo.name}")
        else:
            self.notify(message, title=f"Failed to unmount {part_box.pinfo.name}", severity="error")

    def action_show_info(self):
        """Opens the detailed information modal for the selected partition."""
        part_box = self.query_one_optional(f"#p_{self.b_idx}_{self.p_idx}", PartBox)
        if part_box is not None and part_box.is_navigable():
            self.ibox = InfoScreen()
            self.ibox.update_data(part_box.pinfo)
            self.push_screen(self.ibox)

    def action_toggle_usage(self):
        all_part_boxes = self.query(PartBox)
        if not all_part_boxes:
            return
        target_state = not all_part_boxes[0].show_used
        for pbox in all_part_boxes:
            pbox.show_used = target_state

    def action_refresh(self):
        selected = self.query_one_optional(f"#p_{self.b_idx}_{self.p_idx}", PartBox)
        selected_path = selected.pinfo.path if selected else None
        self.notify("Refreshing storage inventory...")
        self.run_worker(
            lambda: self._refresh_inventory_worker(selected_path),
            name="inventory-refresh", group="inventory", exclusive=True,
            thread=True, exit_on_error=False,
        )

    def _refresh_inventory_worker(self, selected_path):
        from textual.worker import get_current_worker
        worker = get_current_worker()
        success = device_manager.refresh()
        if not worker.is_cancelled:
            self.call_from_thread(self._complete_inventory_refresh, success, selected_path)

    def _complete_inventory_refresh(self, success, selected_path):
        if not success:
            self.notify(
                f"Inventory refresh failed; retaining the last known snapshot: {device_manager.last_error}",
                title="Refresh failed", severity="error",
            )
            return
        self.b_idx = self.p_idx = 0
        self.refresh(recompose=True)
        def restore_selection():
            self.refresh_partition_visibility()
            for block in self.query(BlockDeviceBox):
                block.update_navigation_map()
                block.watch_n_cols()
                for part_box in block.query(PartBox):
                    if selected_path and part_box.pinfo.path == selected_path and part_box.is_navigable():
                        self._navigate_to(block.b_idx, int(part_box.id.split("_")[-1]))
                        return
            self._select_first_visible()
        self.call_after_refresh(restore_selection)

    def action_quit(self):
        self.exit()


def main():             
    device_manager.refresh()
    app = DiskTuiApp()
    app.run()


if __name__ == "__main__":
    main()
