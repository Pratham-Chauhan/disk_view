import math
from textual.app import App, ComposeResult
from textual.containers import HorizontalGroup, VerticalScroll
from textual.reactive import reactive
from textual.widgets import Button, Digits, Footer, Header, ProgressBar, Static, DataTable
from textual.widget import Widget
from textual.screen import ModalScreen

from textual.strip import Strip
from rich.segment import Segment
from rich.style import Style
from textual.containers import Vertical, Horizontal
from textual import events
from textual.screen import Screen

from disk_info import block_devices, BlockDevice, partition_dict, PartitionInfo



class InfoBox(Screen):
    BINDINGS = [("escape", "app.pop_screen", "Pop screen"),
                ("i", "app.pop_screen", "Pop screen")]

    def __init__(self, block_i, p_i, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.block_i = block_i
        self.current_block = block_devices[self.block_i]
        self.pinfo: PartitionInfo = partition_dict[self.current_block.name][p_i]
        
    def compose(self) -> ComposeResult:
        # yield Static('info', id='mess')
        self.info_tb = DataTable(id="info_tb")
        yield self.info_tb


    def on_mount(self):
        self.info_tb.add_columns("Key", "Value")

        # for attr_name, attr_value in vars(self.pinfo).items():
        #     self.info_tb.add_row(attr_name, str(attr_value))

        self.info_tb.add_row("Name", self.pinfo.name)
        self.info_tb.add_row("Path", self.pinfo.path)
        self.info_tb.add_row("Type", self.pinfo.type)

        if self.pinfo.label:
            self.info_tb.add_row("Label", self.pinfo.label)
        if self.pinfo.part_name:
            self.info_tb.add_row("Partition Name", self.pinfo.part_name)

        self.info_tb.add_row("UUID", self.pinfo.uuid)
        # self.info_tb.add_row("Size", self.pinfo.size)
        self.info_tb.add_row("Size", self.pinfo.size_str)
        # self.info_tb.add_row("Free Size", self.pinfo.free_size)
        if self.pinfo.mount_pont: 
            self.info_tb.add_row("Free Size", self.pinfo.free_size_str)
            # self.info_tb.add_row("Used Size", self.pinfo.used_size)
            self.info_tb.add_row("Used Size", self.pinfo.used_size_str)
            self.info_tb.add_row("Mount Point", self.pinfo.mount_pont)
        else:
            self.info_tb.add_row("Mount Point", "[b]Not mounted[/b]")
            
        self.info_tb.add_row('','')
        # self.query_one('#mess').update(str(self.is_active))

    # def on(self, event: Button.Pressed) -> None:
    #     self.app.pop_screen()

class PartUsageBar(Widget):
    def __init__(self, free_percent: float = 0.0):
        super().__init__()
        self.free_percent = free_percent

    def compose(self) -> ComposeResult:
        # with Horizontal(classes='box'):
        yield Static("", id="occupy_space")
        yield Static("", id="free_space")

    def on_mount(self) -> None:
        self.query_one("#occupy_space").styles.width = f"{(1-self.free_percent)*100:.0f}%"
        self.query_one("#free_space").styles.width = f"{self.free_percent*100:.0f}%"

        
class PartBox(Static):
    show_used = reactive(False)

    def __init__(self, pinfo: PartitionInfo):
        super().__init__()
        self.pinfo = pinfo
        if self.pinfo.mount_pont:
            self.free_percent = self.pinfo.free_size / self.pinfo.size
        else:
            self.free_percent = 1.0

    def compose(self):
        with Vertical():
            yield Static(f"[b]{self.pinfo.label} [/b]")
            yield PartUsageBar(self.free_percent)
            yield Static(
                f"{self.pinfo.free_size_str} free of {self.pinfo.size_str} ({self.pinfo.type.upper()})",
                id="size_info",
            )

    def on_mount(self):
        self.border_title = self.pinfo.name

    def watch_show_used(self, show_used: bool):
        size_info_widget = self.query_one("#size_info")
        if self.pinfo.mount_pont:
            if show_used:
                size_info_widget.update(
                    f"{self.pinfo.used_size_str} used of {self.pinfo.size_str} ({self.pinfo.type.upper()})"
                )
            else:
                size_info_widget.update(
                    f"{self.pinfo.free_size_str} free of {self.pinfo.size_str} ({self.pinfo.type.upper()})"
                )
        else:
            size_info_widget.update(
                f"{self.pinfo.size_str} ({self.pinfo.type.upper()})"
            )


PBOX_HEIGHT = 5
NUMBER_OF_COLS = 3


class BlockDeviceBox(Widget):
    n_cols = reactive(NUMBER_OF_COLS)


    def __init__(self, info: BlockDevice):
        super().__init__()
        self.block_data = info
        self.part_len = len(partition_dict[self.block_data.name])

    def compose(self) -> ComposeResult:
        for part in partition_dict[self.block_data.name]:
            yield PartBox(part)

    def on_mount(self):
        if self.block_data.model_family:
            title_str = f"{self.block_data.model_family:<40} {self.block_data.size_str}"
        else:
            title_str = f"{self.block_data.model:<40} {self.block_data.size_str}"

        if self.block_data.type == 'NVME' or self.block_data.type == 'SSD':
            self.styles.border_title_background = "#5c8d3bff"

        self.border_title = title_str 
        self.border_subtitle = self.block_data.name


    def watch_n_cols(self):
        # update height of block container  
        self.NUMBER_OF_ROWS = math.ceil(self.part_len/self.n_cols)
        self.styles.height = self.NUMBER_OF_ROWS*PBOX_HEIGHT + 3
        self.styles.grid_size_columns = self.n_cols

    def on_resize(self):
        if self.size.width < 100:
            self.n_cols = NUMBER_OF_COLS -1 
        else:
            self.n_cols = NUMBER_OF_COLS


class DiskTuiApp(App):
    CSS_PATH = "disk_tui.tcss"
    SCREENS = {"partition_info": InfoBox}

    BINDINGS = [
        ("j", "move_ud(1)", "Down"),
        ("k", "move_ud(-1)", "Up"),
        ("l", "move_lr(1)", "Right"),
        ("h", "move_lr(-1)", "Left"),
        ("i", "show_info", "Info"),
        ("m", 'mount_partition', 'Mount'),
        ("u", "free_toggle", "free/usage toggle"),

        ("q", "quit", "Quit"),
    ]
    idx = reactive(0)
    b_idx = reactive(0)
    info_box = None

    def compose(self) -> ComposeResult:
        # yield Static("fuck", id="debug_message")
        yield Header()
        for block in block_devices:
            yield BlockDeviceBox(block)
        
        yield Footer()

    def on_mount(self):
        current_block = self.query(BlockDeviceBox)[self.b_idx]
        self.query_one(PartBox).add_class('selected')
        self.total_parts = len(current_block.query(PartBox))




    def action_show_info(self):
        self.info_box = InfoBox(self.b_idx, self.idx)
        self.push_screen(self.info_box)

    
    def action_move_lr(self, dir_):
        current_block = self.query(BlockDeviceBox)[self.b_idx]
        # remove current selected partition box
        current_block.query(PartBox)[self.idx].remove_class('selected')

        self.idx = (self.idx + dir_) % len(current_block.query(PartBox))

        current_block.query(PartBox)[self.idx].add_class('selected')
        current_block.query(PartBox)[self.idx].scroll_visible()

        if self.info_box and self.info_box.is_attached:
            self.app.pop_screen()
            self.action_show_info()
            # self.info_box = InfoBox(self.b_idx, self.idx)
            # self.push_screen(self.info_box)



    def action_move_ud(self, dir_):
        current_block = self.query(BlockDeviceBox)[self.b_idx]
        # remove current selected partition box
        current_block.query(PartBox)[self.idx].remove_class('selected')

        self.b_idx = (self.b_idx + dir_) % len(block_devices)

        self.idx = 0
        next_block = self.query(BlockDeviceBox)[self.b_idx]

        next_block.query_one(PartBox).add_class('selected')
        next_block.query_one(PartBox).scroll_visible()

        if self.info_box and self.info_box.is_attached:
            self.app.pop_screen()
            self.action_show_info()

        # self.query_one('#debug_message').update( str(self.info_box.is_active))


    def action_free_toggle(self):
        # To keep all boxes in sync, we check the state of the first one
        # and set all to the opposite of that.
        all_part_boxes = self.query(PartBox)
        if not all_part_boxes:
            return
        
        target_state = not all_part_boxes[0].show_used
        for pbox in all_part_boxes:
            pbox.show_used = target_state

    def action_quit(self):
        self.exit()


if __name__ == "__main__":
    app = DiskTuiApp()
    app.run()
