"""Testing a ViewModel

Demonstrates:
- A ViewModel that receives the navigator and the overlay in its constructor
- A dialog whose answer decides what the ViewModel does
- A ViewModel that writes to the app's badge

tests/testing/test_guide_view_models.py tests both ViewModels with fakes.
"""

from dataclasses import dataclass

import nuiitivet.material as nv


@dataclass(frozen=True)
class Message:
    subject: str
    unread: bool = False


class Mailbox:
    """The app's own model."""

    def __init__(self, messages: list[Message]) -> None:
        self.messages = nv.State(messages)

    def delete(self, message: Message) -> None:
        self.messages.value = [kept for kept in self.messages.value if kept != message]

    def mark_all_read(self) -> None:
        self.messages.value = [Message(message.subject) for message in self.messages.value]


@dataclass(frozen=True)
class InboxIntent:
    pass


@dataclass(frozen=True)
class MessageIntent:
    message: Message


@dataclass(frozen=True)
class ConfirmDelete:
    """Asks before a message is deleted. Its dialog closes with True for Delete."""

    subject: str


class MessageViewModel(nv.ViewModel):
    """The logic of the screen that shows one message."""

    def __init__(
        self,
        message: Message,
        mailbox: Mailbox,
        navigator: nv.NavigatorProtocol,
        overlay: nv.OverlayProtocol,
    ) -> None:
        self.message = message
        self._mailbox = mailbox
        self._navigator = navigator
        self._overlay = overlay

    async def delete(self) -> None:
        result = await self._overlay.dialog(ConfirmDelete(self.message.subject))
        if not result.value:
            return
        self._mailbox.delete(self.message)
        self._overlay.snackbar(f"Deleted {self.message.subject}")
        self._navigator.pop()


class InboxViewModel(nv.ViewModel):
    """The logic of the inbox: the app's badge shows the number of unread messages."""

    def __init__(self, mailbox: Mailbox, app: nv.AppProtocol) -> None:
        self._mailbox = mailbox
        self._app = app
        mailbox.messages.subscribe(self._show_unread)
        self.while_active(self._show_unread_now)

    def _show_unread_now(self) -> None:
        self._show_unread(self._mailbox.messages.value)

    def _show_unread(self, messages: list[Message]) -> None:
        unread = sum(message.unread for message in messages)
        self._app.badge.value = unread or None

    def mark_all_read(self) -> None:
        self._mailbox.mark_all_read()


class ConfirmDeleteDialog(nv.ComposableWidget, nv.OverlayAware[bool]):
    def __init__(self, subject: str) -> None:
        super().__init__()
        self._subject = subject

    def build(self) -> nv.Widget:
        handle = self.overlay_handle
        return nv.BasicDialog(
            title="Delete this message?",
            message=self._subject,
            actions=[
                nv.Button("Cancel", on_click=lambda: handle.close(False), style=nv.ButtonStyle.text(), key="cancel"),
                nv.Button("Delete", on_click=lambda: handle.close(True), style=nv.ButtonStyle.text(), key="confirm"),
            ],
        )


class MessageScreen(nv.ComposableWidget):
    def __init__(self, message: Message, mailbox: Mailbox) -> None:
        super().__init__()
        self.vm = MessageViewModel(message, mailbox, nv.Navigator.proxy(self), nv.Overlay.proxy(self))

    def build(self) -> nv.Widget:
        return nv.Container(
            width="wt",
            height="wt",
            child=nv.Column(
                padding=24,
                gap=12,
                children=[
                    nv.Text(self.vm.message.subject),
                    nv.Row(
                        gap=8,
                        children=[
                            nv.Button(
                                "Back",
                                on_click=lambda: nv.Navigator.of(self).pop(),
                                style=nv.ButtonStyle.outlined(),
                                key="back",
                            ),
                            nv.Button("Delete", on_click=self.vm.delete, style=nv.ButtonStyle.filled(), key="delete"),
                        ],
                    ),
                ],
            ),
        ).modifier(nv.background("#F5F7FF"))


class InboxScreen(nv.ComposableWidget):
    def __init__(self, mailbox: Mailbox) -> None:
        super().__init__()
        self._mailbox = mailbox
        self.vm = InboxViewModel(mailbox, nv.App.proxy(self))

    def _row(self, message: Message, index: int) -> nv.Widget:
        return nv.Button(
            f"{message.subject} (unread)" if message.unread else message.subject,
            on_click=lambda: nv.Navigator.of(self).push(MessageIntent(message)),
            style=nv.ButtonStyle.text(),
            key=f"message-{index}",
        )

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=24,
            gap=12,
            children=[
                nv.Text("Inbox"),
                nv.Column.builder(self._mailbox.messages, self._row, gap=4),
                nv.Button(
                    "Mark all read",
                    on_click=self.vm.mark_all_read,
                    style=nv.ButtonStyle.outlined(),
                    key="mark-all-read",
                ),
            ],
        )


mailbox = Mailbox(
    [
        Message("Lunch on Friday?", unread=True),
        Message("Your invoice", unread=True),
        Message("Welcome"),
    ]
)


def build_root() -> nv.Widget:
    return nv.Navigator.intents(
        initial=InboxIntent(),
        routes={
            InboxIntent: lambda _: InboxScreen(mailbox),
            MessageIntent: lambda intent: MessageScreen(intent.message, mailbox),
        },
    )


def build_overlay() -> nv.Overlay:
    return nv.Overlay(intents={ConfirmDelete: lambda intent: ConfirmDeleteDialog(intent.subject)})


def main() -> None:
    window = nv.Window(content=build_root, overlay=build_overlay, width=480, height=360, title="Testing a ViewModel")
    nv.App(window).run()


if __name__ == "__main__":
    main()
