"""On-demand directory usage screen."""
import threading

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Footer, Header, Static, Tree

from .usage import scan_directory


def _fmt(value):
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if amount < 1024 or unit == "PiB":
            return f"{int(amount):,} B" if unit == "B" else f"{amount:,.1f} {unit}"
        amount /= 1024
    return f"{amount:,.1f} PiB"


class UsageScreen(Screen):
    """Read-only, cancellable directory usage explorer for one mount."""

    BINDINGS = [
        Binding("escape", "app.pop_screen", "Back"),
        Binding("q", "app.pop_screen", "Back"),
        Binding("r", "rescan", "Rescan"),
        Binding("c", "cancel_scan", "Cancel scan"),
        Binding("j", "down", "Next"),
        Binding("k", "up", "Previous"),
        Binding("enter", "toggle_node", "Open/close"),
    ]

    def __init__(self, mount_path):
        super().__init__()
        self.mount_path = mount_path
        self._cancel_event = threading.Event()
        self._scan_worker = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(f"FILESYSTEM USAGE  ·  {self.mount_path}", id="usage-heading")
        yield Static("Preparing directory scan…", id="usage-status")
        yield Tree("Directory usage", id="usage-tree")
        yield Footer()

    def on_mount(self):
        self._start_scan()

    def _start_scan(self):
        previous_event = self._cancel_event
        previous_event.set()
        if self._scan_worker is not None and not self._scan_worker.is_finished:
            self._scan_worker.cancel()
        scan_event = threading.Event()
        self._cancel_event = scan_event
        self.query_one("#usage-status", Static).update("Scanning…  Press C to cancel.")
        self._scan_worker = self.run_worker(
            lambda: self._scan(self.mount_path, scan_event),
            thread=True, exclusive=True,
        )

    def _scan(self, mount_path, scan_event):
        return scan_directory(
            mount_path, cancel_event=scan_event, max_entries=50000,
            progress_callback=lambda files, directories: self._report_progress(
                scan_event, files, directories
            ),
        )

    def on_unmount(self):
        self._cancel_event.set()
        if self._scan_worker is not None and not self._scan_worker.is_finished:
            self._scan_worker.cancel()

    def _report_progress(self, scan_event, files, directories):
        try:
            self.app.call_from_thread(self._set_progress, scan_event, files, directories)
        except RuntimeError:
            # The screen may have been dismissed while the worker was winding down.
            pass

    def _set_progress(self, scan_event, files, directories):
        if scan_event is not self._cancel_event:
            return
        self.query_one("#usage-status", Static).update(
            f"Scanning… {files:,} files · {directories:,} directories · "
            "press C to cancel"
        )


    def on_worker_state_changed(self, event):
        if event.worker is not self._scan_worker or not event.worker.is_finished:
            return
        if event.worker.error:
            self.query_one("#usage-status", Static).update(f"Scan failed: {event.worker.error}")
            return
        result = event.worker.result
        tree = self.query_one("#usage-tree", Tree)
        tree.clear()
        root = result.root
        tree.root.label = Text(
            f"{root.name}  ·  apparent {_fmt(root.apparent_bytes)}  ·  allocated {_fmt(root.allocated_bytes)}"
        )
        tree.root.expand()
        self._add_entries(tree.root, root.children)
        status = (
            f"{result.scanned_files:,} files · {result.scanned_directories:,} directories"
            f" · {len(result.issues)} unreadable paths · {len(result.skipped_mounts)} nested mounts skipped"
        )
        if result.cancelled:
            status += " · CANCELLED (partial results)"
        if result.truncated:
            status += " · ENTRY LIMIT REACHED (partial results)"
        self.query_one("#usage-status", Static).update(status)
        tree.focus()

    def _add_entries(self, parent, entries):
        for entry in entries:
            label = (
                f"{entry.name}  ·  apparent {_fmt(entry.apparent_bytes)}"
                f"  ·  allocated {_fmt(entry.allocated_bytes)}"
            )
            if entry.is_directory:
                node = parent.add(label, data=entry.path, expand=False)
                self._add_entries(node, entry.children)
            else:
                parent.add_leaf(label, data=entry.path)

    def action_cancel_scan(self):
        self._cancel_event.set()
        self.query_one("#usage-status", Static).update("Cancellation requested…")

    def action_rescan(self):
        self._cancel_event.set()
        self._start_scan()

    def action_down(self):
        self.query_one("#usage-tree", Tree).action_cursor_down()

    def action_up(self):
        self.query_one("#usage-tree", Tree).action_cursor_up()

    def action_toggle_node(self):
        tree = self.query_one("#usage-tree", Tree)
        node = tree.cursor_node
        if node and node.children:
            node.toggle()
