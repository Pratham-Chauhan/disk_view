"""Keyboard-first Linux storage console built on Textual.

The inventory remains read-only. Optional device-health queries and inventory
refreshes run in worker threads so they do not block navigation.
"""
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Input, Select, Static, Tree
from rich.text import Text
from rich.panel import Panel
from rich.columns import Columns
import os

from .disk_utils import DeviceManager
from .usage_tui import UsageScreen
from .operation_screens import ConfirmOperationScreen, DiagnosticsScreen
from .operations import collect_kernel_diagnostics, open_mount_point

# One inventory snapshot is shared by the app and its worker callbacks.
device_manager = DeviceManager()


class DetailPanel(Static):
    can_focus = True


def format_bytes(value):
    """Format a byte count without inventing a value for missing measurements."""
    if value is None:
        return "Unknown"
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if amount < 1024 or unit == "PiB":
            return f"{amount:,.1f} {unit}" if unit != "B" else f"{int(amount):,} B"
        amount /= 1024
    return f"{amount:,.1f} PiB"


def _capacity_label(node):
    return format_bytes(node.size)


def validated_usage_percent(node):
    """Return filesystem utilisation only when its capacity inputs are coherent."""
    percent = node.filesystem_use_percent
    total = node.filesystem_size
    used = node.filesystem_used
    available = node.filesystem_available
    if percent is None or not 0 <= percent <= 100:
        return None
    if total is None or total <= 0 or used is None or not 0 <= used <= total:
        return None
    if available is not None and not 0 <= available <= total - used:
        return None
    return percent


class DiskTuiApp(App):
    """A storage overview and topology explorer."""

    CSS_PATH = "disk_tui.tcss"
    TITLE = "Disk View"
    SUB_TITLE = "Linux storage console"

    BINDINGS = [
        ("v", "toggle_view", "Visual / topology"),
        ("j", "move_down", "Next node"),
        ("k", "move_up", "Previous node"),
        ("h", "collapse_or_parent", "Parent"),
        ("left", "collapse_or_parent", "Parent"),
        ("l", "expand_or_child", "Expand"),
        ("right", "expand_or_child", "Expand"),
        ("/", "focus_search", "Search"),
        ("s", "focus_sort", "Sort"),
        ("H", "check_health", "Device health"),
        ("u", "usage_analysis", "Filesystem usage"),
        ("c", "copy_identifier", "Copy identifiers"),
        ("o", "open_mount_point", "Open mount point"),
        ("d", "show_diagnostics", "Kernel diagnostics"),
        ("e", "eject_device", "Safe eject"),
        ("m", "mount_partition", "Mount"),
        ("M", "umount_partition", "Unmount"),
        ("r", "refresh", "Refresh"),
        ("p", "toggle_expand_all", "Expand/collapse all"),
        ("i", "focus_details", "Details"),
        ("q", "quit", "Quit"),
    ]

    def __init__(self):
        super().__init__()
        self.b_idx = 0  # retained as harmless compatibility state for callers
        self.p_idx = 0
        self.selected_node_id = None
        self.search_query = ""
        self.sort_mode = "name"
        self._node_tree = {}
        self._children = {}
        self._health_snapshot = {}
        self._health_request_node = None
        self.view_mode = "visual"
        self._visual_node_ids = []

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Discovering storage inventory…", id="overview")
        with Horizontal(id="toolbar"):
            yield Input(placeholder="Filter by device, path, filesystem, UUID or mount point  (/)", id="search")
            yield Select(
                [("Name", "name"), ("Capacity (largest first)", "capacity"),
                 ("Mount point", "mount"), ("Filesystem", "filesystem"),
                 ("Health (attention first)", "health")],
                value="name", allow_blank=False, id="sort",
            )
        with Horizontal(id="workspace"):
            yield Static("", id="visual")
            yield Tree("Storage topology", id="topology")
            with Vertical(id="detail-panel"):
                yield DetailPanel("Select a storage node to inspect its details.", id="details", markup=False)
                yield Static("Health is queried on demand. Press H on a physical disk.", id="health")
        yield Footer()

    def on_mount(self):
        if device_manager.last_error:
            self.notify(
                f"Storage inventory could not be refreshed: {device_manager.last_error}",
                title="Inventory error", severity="error",
            )
        self._update_overview()
        self._rebuild_topology()
        self._sync_view_visibility()
        if not device_manager.storage_nodes:
            self.action_refresh()

    def _matches(self, node, query):
        if not query:
            return True
        health_cache = self._health_snapshot
        values = (
            node.name, node.path, node.node_type, node.filesystem_type,
            node.filesystem_label, node.filesystem_uuid, node.signature_uuid,
            node.partition_label, node.partition_uuid, node.model, node.vendor,
            node.transport, " ".join(node.mount_points),
            health_cache[node.id].status if node.id in health_cache else "not queried",
        )
        haystack = " ".join(str(value or "") for value in values).casefold()
        return query in haystack

    def _build_relationships(self):
        nodes = device_manager.storage_nodes
        self._health_snapshot = device_manager.health_cache
        children = {identity: [] for identity in nodes}
        for identity, node in nodes.items():
            for child_id in node.children:
                if child_id in nodes and child_id != identity and child_id not in children[identity]:
                    children[identity].append(child_id)
            if node.parent_id in nodes and identity not in children[node.parent_id]:
                children[node.parent_id].append(identity)
        self._children = children
        self._node_tree = nodes

    def _sort_key(self, identity):
        node = self._node_tree[identity]
        if self.sort_mode == "capacity":
            return (-node.size, node.name.casefold())
        if self.sort_mode == "mount":
            return ((min(node.mount_points).casefold() if node.mount_points else "~"),
                    node.name.casefold())
        if self.sort_mode == "filesystem":
            return ((node.filesystem_type or "~").casefold(), node.name.casefold())
        if self.sort_mode == "health":
            health = self._health_snapshot.get(identity)
            status = health.status if health else "not-queried"
            rank = {"warning": 0, "unknown": 1, "unavailable": 2,
                    "not-queried": 3, "healthy": 4}
            return (rank.get(status, 2), node.name.casefold())
        return node.name.casefold()

    def _visible_node_ids(self, query):
        nodes = self._node_tree
        if not query:
            return set(nodes)
        visible = {identity for identity, node in nodes.items() if self._matches(node, query)}
        # Keep ancestors visible so a matching descendant remains in context.
        for identity in tuple(visible):
            parent = nodes[identity].parent_id
            seen = set()
            while parent in nodes and parent not in seen:
                seen.add(parent)
                visible.add(parent)
                parent = nodes[parent].parent_id
        return visible

    def _node_label(self, node):
        mounted = "  [mounted]" if node.mount_points else ""
        fs = f"  {node.filesystem_type}" if node.filesystem_type != "unknown" else ""
        usage = (f"  {node.filesystem_use_percent:.0f}% used"
                 if node.filesystem_use_percent is not None else "")
        health = self._health_snapshot.get(node.id)
        health_label = f"  [health: {health.status}]" if health else ""
        return Text(
            f"{node.name}  {node.node_type}{fs}  {_capacity_label(node)}"
            f"{usage}{mounted}{health_label}"
        )

    def _rebuild_topology(self, preferred_id=None):
        tree = self.query_one("#topology", Tree)
        tree.auto_expand = False
        if preferred_id is None:
            preferred_id = self.selected_node_id
        self._build_relationships()
        nodes = self._node_tree
        tree.clear()
        tree.root.label = Text(f"Storage topology · {len(nodes)} nodes")
        tree.root.expand()
        if not nodes:
            tree.root.add_leaf("No block devices detected", data=None)
            self.selected_node_id = None
            self._show_empty_details()
            self._render_visual_overview()
            return

        query = self.search_query.casefold().strip()
        visible = self._visible_node_ids(query)
        roots = [identity for identity, node in nodes.items()
                 if node.parent_id not in nodes or node.parent_id == identity]
        # Any cyclic or otherwise disconnected nodes are attached once below.
        roots.sort(key=self._sort_key)
        visited = set()

        def add_branch(parent, identity, depth=0):
            if identity in visited or identity not in visible:
                return None
            visited.add(identity)
            node = nodes[identity]
            children = [child for child in self._children.get(identity, []) if child in visible]
            branch = parent.add(
                self._node_label(node), data=identity,
                expand=(depth == 0 or bool(query)),
            ) if children else parent.add_leaf(self._node_label(node), data=identity)
            for child in sorted(children, key=self._sort_key):
                add_branch(branch, child, depth + 1)
            return branch

        for identity in roots:
            add_branch(tree.root, identity)
        for identity in sorted(visible - visited, key=self._sort_key):
            add_branch(tree.root, identity)

        target = preferred_id if preferred_id in visible else None
        if target is None:
            visible_roots = [
                identity for identity in visible
                if nodes[identity].parent_id not in visible
            ]
            candidates = visible_roots or list(visible)
            target = sorted(candidates, key=self._sort_key)[0] if candidates else None
        if target is not None:
            # Expand the path to the selected node before moving the cursor.
            ancestor = nodes[target].parent_id
            seen = set()
            while ancestor in nodes and ancestor not in seen:
                seen.add(ancestor)
                try:
                    tree.get_node_by_id(self._tree_node_ids[ancestor]).expand()
                except (AttributeError, KeyError, ValueError):
                    pass
                ancestor = nodes[ancestor].parent_id
            try:
                self.selected_node_id = target
                self._show_node_details(target)
                self.call_after_refresh(self._focus_tree_node, target)
            except (AttributeError, KeyError, ValueError):
                self.selected_node_id = None
                self._show_empty_details()
        else:
            self.selected_node_id = None
            self._show_empty_details()
        self._render_visual_overview()

    def _render_visual_overview(self):
        """Render each physical disk as a panel of validated partition usage cards."""
        nodes = device_manager.storage_nodes
        panels = []
        visual_ids = []
        visible = self._visible_node_ids(self.search_query.casefold().strip())
        roots = [nodes[key] for key in device_manager.roots if key in nodes and key in visible]
        for disk in sorted(roots, key=lambda item: self._sort_key(item.id)):
            cards = []
            if disk.is_partition:
                pending = [disk.id]
            else:
                pending = list(self._children.get(disk.id, []))
            seen = set() if disk.is_partition else {disk.id}
            while pending:
                identity = pending.pop(0)
                if identity in seen or identity not in nodes or identity not in visible:
                    continue
                seen.add(identity)
                node = nodes[identity]
                children = self._children.get(identity, [])
                if node.is_partition or node.filesystem_type != "unknown" or not children:
                    visual_ids.append(identity)
                    label = node.filesystem_label or node.partition_label or node.name
                    detail = Text()
                    detail.append(f"{label}  ", style="bold")
                    detail.append(f"{node.path or node.name}  ", style="cyan")
                    capacity = node.filesystem_size if node.filesystem_size is not None else node.size
                    detail.append(format_bytes(capacity))
                    detail.append(f"  {node.filesystem_type.upper()}", style="dim")
                    detail.append("\n")
                    percent = validated_usage_percent(node)
                    if percent is not None:
                        filled = round(percent / 100 * 24)
                        detail.append("  ")
                        detail.append("█" * filled, style="bright_blue")
                        detail.append("░" * (24 - filled), style="grey50")
                        detail.append(f"  {percent:.1f}% used", style="bold")
                    else:
                        detail.append("  Capacity utilisation unavailable / not validated", style="yellow")
                    detail.append("\n")
                    detail.append("  " + (", ".join(node.mount_points) if node.mount_points else "Not mounted"),
                                  style="green" if node.mount_points else "dim")
                    if node.backing_devices or node.holders:
                        detail.append("\n  Layer links: " + ", ".join(node.backing_devices + node.holders), style="dim")
                    cards.append(Panel(detail, title=node.node_type.upper(),
                                       border_style="bright_blue" if identity == self.selected_node_id else "grey50",
                                       padding=(0, 1)))
                pending.extend(sorted(children, key=self._sort_key))
            if not cards:
                cards = [Panel(Text("No child partitions or filesystem layers reported.", style="dim"))]
            title = f"{disk.vendor} {disk.model}".strip() or disk.name
            subtitle = f"{disk.path or disk.name} · {format_bytes(disk.size)} · {disk.transport or 'transport unknown'}"
            panels.append(Panel(Columns(cards, equal=True, expand=True), title=title,
                                subtitle=subtitle, border_style="bright_blue"))
        self._visual_node_ids = list(dict.fromkeys(visual_ids))
        renderable = (Columns(panels, equal=True, expand=True, padding=(0, 1)) if panels
                      else Panel(Text("No block devices detected. Refresh to retry discovery.", style="yellow"),
                                 title="Storage overview"))
        self.query_one("#visual", Static).update(renderable)

    def _sync_view_visibility(self):
        visual = self.query_one("#visual", Static)
        tree = self.query_one("#topology", Tree)
        visual.styles.display = "block" if self.view_mode == "visual" else "none"
        tree.styles.display = "none" if self.view_mode == "visual" else "block"
        if self.view_mode == "topology":
            tree.focus()
        else:
            self.set_focus(None)

    def action_toggle_view(self):
        self.view_mode = "topology" if self.view_mode == "visual" else "visual"
        self._sync_view_visibility()
        self.notify("Visual disk layout" if self.view_mode == "visual" else "Storage topology")

    def _move_visual_selection(self, delta):
        if not self._visual_node_ids:
            self.notify("No partition or filesystem layers are available to select.", severity="warning")
            return
        try:
            index = self._visual_node_ids.index(self.selected_node_id)
        except ValueError:
            index = -1 if delta > 0 else 0
        identity = self._visual_node_ids[(index + delta) % len(self._visual_node_ids)]
        self.selected_node_id = identity
        self._show_node_details(identity)
        self._render_visual_overview()

    def _focus_tree_node(self, identity):
        if identity != self.selected_node_id:
            return
        try:
            tree = self.query_one("#topology", Tree)
            tree_node = tree.get_node_by_id(self._tree_node_ids[identity])
            tree.move_cursor(tree_node)
        except (AttributeError, KeyError, ValueError):
            return

    @property
    def _tree_node_ids(self):
        """Map stable inventory IDs to the current Textual tree's internal IDs."""
        tree = self.query_one("#topology", Tree)
        result = {}
        def visit(parent):
            for child in parent.children:
                if child.data is not None:
                    result[child.data] = child.id
                visit(child)
        visit(tree.root)
        return result

    def _update_overview(self):
        nodes = device_manager.storage_nodes
        roots = [nodes[key] for key in device_manager.roots if key in nodes]
        mounts = device_manager.mounts
        health = device_manager.health_cache
        largest = max(roots, key=lambda node: node.size, default=None)
        largest_label = (
            f"LARGEST ROOT NODE  {largest.name} {format_bytes(largest.size)}"
            if largest else "LARGEST ROOT NODE  Unknown"
        )
        warnings = sum(1 for item in health.values() if item.status == "warning")
        text = (
            f"DEVICES  {len(roots)}     "
            f"STORAGE LAYERS  {len(nodes)}     "
            f"MOUNT INSTANCES  {len(mounts)}     "
            f"{largest_label}     "
            f"HEALTH WARNINGS  {warnings}"
        )
        self.query_one("#overview", Static).update(text)

    def _show_empty_details(self):
        self.query_one("#details", Static).update(
            "No storage node is selected.\n\n"
            "The inventory may be empty, or the current filter has no matches. "
            "Clear the search field or refresh the inventory."
        )
        self.query_one("#health", Static).update(
            "DEVICE HEALTH\nNot queried. Select a physical disk and press H."
        )

    def _show_node_details(self, identity):
        node = device_manager.storage_nodes.get(identity)
        if node is None:
            self._show_empty_details()
            return
        parent = device_manager.storage_nodes.get(node.parent_id) if node.parent_id else None
        children = [device_manager.storage_nodes[item].name
                    for item in self._children.get(identity, [])
                    if item in device_manager.storage_nodes]
        capacity = format_bytes(node.size)
        capacity_warning = ""
        total, used, available = (
            node.filesystem_size, node.filesystem_used, node.filesystem_available
        )
        if total is not None and total < 0:
            capacity_warning = "Filesystem total capacity is negative."
        elif used is not None and used < 0:
            capacity_warning = "Filesystem used capacity is negative."
        elif total is not None and used is not None and used > total:
            capacity_warning = "Filesystem used capacity exceeds total capacity."
        elif node.filesystem_use_percent is not None and not 0 <= node.filesystem_use_percent <= 100:
            capacity_warning = "Reported filesystem utilisation is outside the 0–100% range."
        elif available is not None and (
            available < 0 or (total is not None and available > total)
            or (total is not None and used is not None and available > total - used)
        ):
            capacity_warning = "Filesystem available capacity is inconsistent with total/used capacity."
        utilisation = node.filesystem_use_percent
        if capacity_warning or (utilisation is not None and not 0 <= utilisation <= 100):
            utilisation = None
        lines = [
            f"{node.name}  ·  {node.node_type.upper()}",
            f"PATH                 {node.path or 'Unknown'}",
            f"BLOCK CAPACITY      {capacity}",
            f"DEVICE CLASS        {node.transport or node.node_type or 'Unknown'}",
            f"MODEL               {' '.join(x for x in (node.vendor, node.model) if x) or 'Unknown'}",
            f"READ ONLY           {'Yes' if node.read_only else 'No' if node.read_only is False else 'Unknown'}",
            f"ROTATIONAL          {'Yes' if node.rotational else 'No' if node.rotational is False else 'Unknown'}",
            f"REMOVABLE           {'Yes' if node.removable else 'No' if node.removable is False else 'Unknown'}",
            "",
            "FILESYSTEM",
            f"TYPE                {node.filesystem_type or 'Unknown'}",
            f"VERSION             {node.filesystem_version or 'Unknown'}",
            f"LABEL               {node.filesystem_label or node.partition_label or 'Unknown'}",
            f"FILESYSTEM UUID     {node.filesystem_uuid or 'Unknown'}",
            f"CONTENT SIGNATURE   {node.signature_uuid or 'None'}",
            f"FILESYSTEM CAPACITY {format_bytes(node.filesystem_size)}",
            f"FILESYSTEM USED     {format_bytes(node.filesystem_used)}",
            f"AVAILABLE TO USER   {format_bytes(node.filesystem_available)}",
            f"UTILISATION         {f'{utilisation:.1f}%' if node.filesystem_use_percent is not None else 'Unknown'}",
            f"CAPACITY VALIDATION {capacity_warning or 'Consistent / not reported'}",
            f"MOUNT STATE         {'Mounted' if node.mount_points else 'Not mounted / unknown'}",
            f"MOUNT TARGETS       {', '.join(node.mount_points) or 'None observed'}",
            "",
            "TOPOLOGY",
            f"PARENT              {parent.name if parent else node.parent_name or 'Top-level / unknown'}",
            f"CHILDREN            {', '.join(children) or 'None'}",
            f"BACKING DEVICES     {', '.join(node.backing_devices) or 'None reported'}",
            f"HOLDERS             {', '.join(node.holders) or 'None reported'}",
            f"IDENTITY            {node.id}",
            f"MAJOR:MINOR         {node.major_minor or 'Unknown'}",
        ]
        self.query_one("#details", Static).update("\n".join(lines))
        health = device_manager.health_cache.get(identity)
        self._show_health(health, node)

    def _show_health(self, health, node):
        panel = self.query_one("#health", Static)
        panel.remove_class("warning", "unknown")
        if health is None:
            panel.add_class("unknown")
            panel.update(
                "DEVICE HEALTH  ·  NOT QUERIED\n"
                "Press H on a physical disk to request optional SMART / NVMe telemetry.\n"
                "Health is independent of filesystem utilisation."
            )
            return
        if health.status == "warning":
            panel.add_class("warning")
        elif health.status != "healthy":
            panel.add_class("unknown")
        lines = [
            f"DEVICE HEALTH  ·  {health.status.upper()}",
            f"Source: {health.source}  |  Device: {health.path}",
        ]
        if health.error:
            lines.append(f"Unavailable: {health.error}")
        for metric in health.metrics:
            suffix = f" {metric.unit}" if metric.unit else ""
            lines.append(f"{metric.name}: {metric.value}{suffix}")
        panel.update("\n".join(lines))

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted):
        if event.node.data in device_manager.storage_nodes:
            self.selected_node_id = event.node.data
            self._show_node_details(self.selected_node_id)

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "search":
            self.search_query = event.value
            self._rebuild_topology(self.selected_node_id)

    def on_select_changed(self, event: Select.Changed):
        if event.select.id == "sort" and event.value is not Select.BLANK:
            self.sort_mode = str(event.value)
            self._rebuild_topology(self.selected_node_id)

    def on_resize(self, event):
        workspace = self.query_one("#workspace", Horizontal)
        tree = self.query_one("#topology", Tree)
        details = self.query_one("#detail-panel", Vertical)
        toolbar = self.query_one("#toolbar", Horizontal)
        search = self.query_one("#search", Input)
        sort = self.query_one("#sort", Select)
        overview = self.query_one("#overview", Static)
        if event.size.width < 60:
            toolbar.styles.layout = "vertical"
            toolbar.styles.height = 5
            search.styles.width = "100%"
            sort.styles.width = "100%"
            overview.styles.height = 4
        else:
            toolbar.styles.layout = "horizontal"
            toolbar.styles.height = 3
            search.styles.width = "1fr"
            sort.styles.width = 32
            overview.styles.height = 3
        if event.size.width < 100:
            workspace.styles.layout = "vertical"
            tree.styles.width = "100%"
            tree.styles.height = "1fr"
            details.styles.width = "100%"
            details.styles.height = "1fr"
        else:
            workspace.styles.layout = "horizontal"
            tree.styles.width = "42%"
            tree.styles.height = "1fr"
            details.styles.width = "58%"
            details.styles.height = "1fr"

    def action_move_down(self):
        if self.view_mode == "visual":
            self._move_visual_selection(1)
        else:
            self.query_one("#topology", Tree).action_cursor_down()

    def action_move_up(self):
        if self.view_mode == "visual":
            self._move_visual_selection(-1)
        else:
            self.query_one("#topology", Tree).action_cursor_up()

    def action_collapse_or_parent(self):
        tree = self.query_one("#topology", Tree)
        node = tree.cursor_node
        if node and node.children and node.is_expanded:
            node.collapse()
        elif node and node.parent and not node.parent.is_root:
            tree.move_cursor(node.parent)

    def action_expand_or_child(self):
        tree = self.query_one("#topology", Tree)
        node = tree.cursor_node
        if node and node.children:
            if node.is_collapsed:
                node.expand()
            else:
                tree.action_cursor_down()

    def action_select_node(self):
        self.query_one("#topology", Tree).action_select_cursor()

    def action_toggle_node(self):
        self.query_one("#topology", Tree).action_toggle_node()

    def action_toggle_expand_all(self):
        tree = self.query_one("#topology", Tree)
        if any(node.is_collapsed for node in tree.root.children):
            tree.root.expand_all()
        else:
            tree.root.collapse_all()

    def action_focus_search(self):
        self.query_one("#search", Input).focus()

    def action_focus_sort(self):
        self.query_one("#sort", Select).focus()

    def action_focus_details(self):
        self.query_one("#details", DetailPanel).focus()

    def action_show_info(self):
        self.action_focus_details()

    def _selected_partition(self):
        identity = self.selected_node_id
        node = device_manager.storage_nodes.get(identity) if identity else None
        if node is None:
            return None
        for partitions in device_manager.partitions.values():
            for partition in partitions:
                if partition.node_id == identity or partition.path == node.path:
                    return partition
        return None

    def action_mount_partition(self):
        partition = self._selected_partition()
        if partition is None:
            self.notify("Select a filesystem-bearing storage node first.", severity="warning")
            return
        target = os.path.join("/mnt", partition.uuid or partition.name)
        details = (
            f"Device: {partition.path}\nFilesystem: {partition.type}\n"
            f"Proposed mount target: {target}\n\n"
            "This changes the system mount table and may require polkit/sudo authorisation. "
            "No formatting or filesystem modification will be performed."
        )
        self.push_screen(
            ConfirmOperationScreen("Confirm filesystem mount", details, "Mount"),
            lambda confirmed: self._run_storage_operation("mount", partition) if confirmed else None,
        )

    def action_umount_partition(self):
        partition = self._selected_partition()
        if partition is None:
            self.notify("Select a filesystem-bearing storage node first.", severity="warning")
            return
        targets = list(partition.mount_points) or ([partition.mount_point] if partition.mount_point else [])
        if not targets:
            self.notify("The selected filesystem is not mounted.", severity="warning")
            return
        details = (
            f"Device: {partition.path}\nMount targets to unmount:\n"
            + "\n".join(f"  • {target}" for target in targets)
            + "\n\nApplications using these filesystems may receive I/O errors. "
              "Unmount is not forced; busy targets will be reported."
        )
        self.push_screen(
            ConfirmOperationScreen("Confirm filesystem unmount", details, "Unmount"),
            lambda confirmed: self._run_storage_operation("unmount", partition) if confirmed else None,
        )

    def _run_storage_operation(self, operation, partition):
        self.notify(f"{operation.title()} requested for {partition.path}…")
        def work():
            result = (device_manager.mount_partition(partition) if operation == "mount"
                      else device_manager.umount_partition(partition))
            self.call_from_thread(self._complete_storage_operation, operation, partition.path, result)
        self.run_worker(work, name=f"storage-{operation}", group="storage-operation",
                        exclusive=True, thread=True, exit_on_error=False)

    def _complete_storage_operation(self, operation, path, result):
        success, message = result
        if success:
            self.notify(message or f"{operation.title()} completed and verified for {path}.")
        else:
            self.notify(message, title=f"{operation.title()} not verified", severity="error")
        self._update_overview()
        self._rebuild_topology(self.selected_node_id)

    def action_copy_identifier(self):
        node = device_manager.storage_nodes.get(self.selected_node_id)
        if node is None:
            self.notify("Select a storage node first.", severity="warning")
            return
        values = [f"Device: {node.path or node.name}"]
        if node.filesystem_uuid:
            values.append(f"Filesystem UUID: {node.filesystem_uuid}")
        if node.partition_uuid:
            values.append(f"PARTUUID: {node.partition_uuid}")
        if node.signature_uuid and node.signature_uuid not in {node.filesystem_uuid, node.partition_uuid}:
            values.append(f"Signature UUID: {node.signature_uuid}")
        self.copy_to_clipboard("\n".join(values))
        self.notify("Selected device identifiers copied to the terminal clipboard.")

    def action_open_mount_point(self):
        node = device_manager.storage_nodes.get(self.selected_node_id)
        if node is None or not node.mount_points:
            self.notify("Select a mounted filesystem node first.", severity="warning")
            return
        target = sorted(node.mount_points, key=lambda value: (value.count("/"), value))[0]
        def work():
            result = open_mount_point(target)
            self.call_from_thread(self._complete_open_mount_point, target, result)
        self.run_worker(work, name="open-mount-point", group="storage-convenience",
                        exclusive=True, thread=True, exit_on_error=False)

    def _complete_open_mount_point(self, target, result):
        success, message = result
        if success:
            self.notify(f"Opened mount point: {target}")
        else:
            self.notify(message, title="Open mount point", severity="error")

    def action_show_diagnostics(self):
        self.notify("Collecting recent kernel warnings and errors…")
        def work():
            content, source = collect_kernel_diagnostics()
            self.call_from_thread(self._show_diagnostics, content, source)
        self.run_worker(work, name="kernel-diagnostics", group="storage-convenience",
                        exclusive=True, thread=True, exit_on_error=False)

    def _show_diagnostics(self, content, source):
        self.push_screen(DiagnosticsScreen(f"KERNEL DIAGNOSTICS · {source}", content))

    def action_eject_device(self):
        identity = self.selected_node_id
        node = device_manager.storage_nodes.get(identity) if identity else None
        if node is None or node.node_type.lower() != "disk":
            self.notify("Select a physical disk before requesting safe eject.", severity="warning")
            return
        if node.removable is not True and (node.transport or "").casefold() != "usb":
            self.notify("Safe eject is available only for disks identified as removable or USB.",
                        severity="warning")
            return
        details = (
            f"Device: {node.path}\nModel: {node.vendor} {node.model}\n"
            f"Transport: {node.transport or 'unknown'}\n\n"
            "The device will be asked to power off. All descendant filesystems must be unmounted. "
            "This action disconnects the device from the running system."
        )
        self.push_screen(
            ConfirmOperationScreen("Confirm device power-off", details, "Power off"),
            lambda confirmed: self._run_eject(identity, node.path) if confirmed else None,
        )

    def _run_eject(self, identity, path):
        self.notify(f"Requesting safe power-off for {path}…")
        def work():
            result = device_manager.eject_device(identity)
            self.call_from_thread(self._complete_eject, path, result)
        self.run_worker(work, name="storage-eject", group="storage-operation",
                        exclusive=True, thread=True, exit_on_error=False)

    def _complete_eject(self, path, result):
        success, message = result
        if success:
            self.notify(f"Device powered off and removal verified: {path}.")
        else:
            self.notify(message, title="Device power-off not verified", severity="error")
        self._update_overview()
        self._rebuild_topology(self.selected_node_id)

    def action_check_health(self):
        identity = self.selected_node_id
        node = device_manager.storage_nodes.get(identity) if identity else None
        if node is None:
            self.notify("Select a physical disk before requesting health telemetry.", severity="warning")
            return
        if node.node_type.lower() != "disk":
            self.notify("Health telemetry is queried on physical disk nodes, not partitions or mapper layers.", severity="warning")
            return
        self._health_request_node = identity
        self.query_one("#health", Static).update(
            f"DEVICE HEALTH  ·  QUERYING {node.path}\n"
            "Optional SMART / NVMe command running in the background…"
        )
        def work():
            try:
                health = device_manager.request_health(identity).result(timeout=12)
            except Exception as error:
                self.call_from_thread(self._complete_health, identity, None, str(error))
                return
            self.call_from_thread(self._complete_health, identity, health, "")
        self.run_worker(work, name="device-health", group="device-health",
                        exclusive=True, thread=True, exit_on_error=False)

    def _complete_health(self, identity, health, error):
        if error:
            self.notify(f"Health query failed: {error}", title="Device health", severity="error")
        self._update_overview()
        self._rebuild_topology(identity)
        if identity == self.selected_node_id:
            node = device_manager.storage_nodes.get(identity)
            if node:
                self._show_health(health, node)

    def action_refresh(self):
        selected = self.selected_node_id
        self.notify("Refreshing storage inventory…")
        self.query_one("#overview", Static).update("REFRESHING STORAGE INVENTORY…")
        def work():
            success = device_manager.refresh()
            self.call_from_thread(self._complete_inventory_refresh, success, selected)
        self.run_worker(work, name="inventory-refresh", group="inventory",
                        exclusive=True, thread=True, exit_on_error=False)

    def _complete_inventory_refresh(self, success, selected_id):
        if not success:
            self._update_overview()
            self.notify(
                f"Inventory refresh failed; retaining the last known snapshot: {device_manager.last_error}",
                title="Refresh failed", severity="error",
            )
            return
        self._update_overview()
        self._rebuild_topology(selected_id)
        self.notify("Storage inventory refreshed.")

    def action_usage_analysis(self):
        """Open a read-only usage scan rooted at a selected mounted filesystem."""
        node = device_manager.storage_nodes.get(self.selected_node_id)
        if node is None or not node.mount_points:
            self.notify(
                "Select a mounted filesystem node before opening usage analysis.",
                title="Filesystem usage", severity="warning",
            )
            return
        # Multiple mount instances may exist; use the first observed target and
        # let the scanner enforce every nested mount boundary below that root.
        mount_path = sorted(node.mount_points, key=lambda value: (value.count("/"), value))[0]
        if not os.path.isdir(mount_path):
            self.notify(
                f"Mount target is no longer accessible: {mount_path}",
                title="Filesystem usage", severity="error",
            )
            return
        self.push_screen(UsageScreen(mount_path))

    def action_quit(self):
        self.exit()


def main():
    DiskTuiApp().run()


if __name__ == "__main__":
    main()
