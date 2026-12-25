"""Testing a screen

Demonstrates:
- An inbox whose rows open a message screen
- A message screen where the user writes a reply and presses Send

tests/testing/test_guide_screens.py drives both screens with AppHarness.
"""

from dataclasses import dataclass

import nuiitivet.material as nv


@dataclass(frozen=True)
class Message:
    subject: str


class Mailbox:
    """The app's own model."""

    def __init__(self, messages: list[Message]) -> None:
        self.messages = nv.State(messages)
        self.replies = nv.State[list[str]]([])

    def send_reply(self, message: Message, text: str) -> None:
        self.replies.value = [*self.replies.value, f"Re: {message.subject}: {text}"]


class MessageScreen(nv.ComposableWidget):
    """One message, with a field for the reply."""

    def __init__(self, message: Message, mailbox: Mailbox) -> None:
        super().__init__()
        self.message = message
        self._mailbox = mailbox
        self.reply = nv.State("")
        self.status = nv.State("")

    def send(self) -> None:
        self._mailbox.send_reply(self.message, self.reply.value)
        self.reply.value = ""
        self.status.value = "Reply sent"

    def build(self) -> nv.Widget:
        return nv.Container(
            width="wt",
            height="wt",
            child=nv.Column(
                padding=24,
                gap=12,
                children=[
                    nv.Text(self.message.subject),
                    nv.TextField(value=self.reply, label="Reply", key="reply"),
                    nv.Button("Send", on_click=self.send, style=nv.ButtonStyle.filled(), key="send"),
                    nv.Text(self.status, key="status"),
                ],
            ),
        ).modifier(nv.background("#F5F7FF"))


class InboxScreen(nv.ComposableWidget):
    """The list of messages. A click on one opens it."""

    def __init__(self, mailbox: Mailbox) -> None:
        super().__init__()
        self._mailbox = mailbox

    def _row(self, message: Message, index: int) -> nv.Widget:
        return nv.Button(
            message.subject,
            on_click=lambda: nv.Navigator.of(self).push(MessageScreen(message, self._mailbox)),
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
            ],
        )


mailbox = Mailbox([Message("Lunch on Friday?"), Message("Your invoice"), Message("Welcome")])


def build_root() -> nv.Widget:
    return InboxScreen(mailbox)


def main() -> None:
    nv.App(nv.Window(content=build_root, width=480, height=360, title="Testing a screen")).run()


if __name__ == "__main__":
    main()
