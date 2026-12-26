"""Small confirmation and diagnostic screens for consequential operations."""
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, Horizontal, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Header, Static


class ConfirmOperationScreen(ModalScreen[bool]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, details: str, confirm_label: str = "Confirm"):
        super().__init__()
        self.dialog_title = title
        self.details = details
        self.confirm_label = confirm_label

    def compose(self) -> ComposeResult:
        with Vertical(id="operation-dialog"):
            yield Static(self.dialog_title, id="operation-title")
            yield Static(self.details, id="operation-details")
            with Horizontal(id="operation-buttons"):
                yield Button(self.confirm_label, id="confirm", variant="warning")
                yield Button("Cancel", id="cancel")
        yield Footer()

    def on_button_pressed(self, event: Button.Pressed):
        self.dismiss(event.button.id == "confirm")

    def action_cancel(self):
        self.dismiss(False)


class DiagnosticsScreen(Screen):
    BINDINGS = [
        Binding("escape", "app.pop_screen", "Back"),
        Binding("q", "app.pop_screen", "Back"),
    ]

    def __init__(self, title: str, content: str):
        super().__init__()
        self.dialog_title = title
        self.content = content

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self.dialog_title, id="diagnostics-title")
        with VerticalScroll(id="diagnostics-scroll"):
            yield Static(self.content, id="diagnostics-content", markup=False)
        yield Footer()
