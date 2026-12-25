# mypy: warn-unused-ignores
"""The tests the guide's "Testing a ViewModel" page shows, on the ViewModels of its sample.

The first part is written as an app's test suite: through ``nv``, the test
functions not annotated. A fake that has only the members a ViewModel calls is
not the whole protocol to mypy: the file-level ``warn-unused-ignores`` makes
mypy fail when the ignores below go unused. The second part runs the same
ViewModels on the real navigator, overlay and app.
"""

from __future__ import annotations

from typing import Any, cast

import nuiitivet.material as nv
from nuiitivet.material.app import MaterialApp
from nuiitivet.material.navigator import MaterialNavigator
from nuiitivet.widgeting.widget import Widget
from samples.testing.view_models import (
    ConfirmDelete,
    InboxIntent,
    InboxScreen,
    InboxViewModel,
    Mailbox,
    Message,
    MessageIntent,
    MessageScreen,
    MessageViewModel,
    build_overlay,
)

# --- The page's fakes and tests ----------------------------------------------


class FakeNavigator:
    def __init__(self) -> None:
        self.pops = 0

    def pop(self) -> None:
        self.pops += 1


class FakeOverlay:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.dialogs: list[object] = []
        self.snackbars: list[str] = []

    async def dialog(self, dialog: object) -> nv.OverlayResult[bool]:
        self.dialogs.append(dialog)
        return nv.OverlayResult(self.answer, nv.OverlayDismissReason.CLOSED)

    def snackbar(self, message: str) -> None:
        self.snackbars.append(message)


class FakeApp:
    def __init__(self) -> None:
        self.badge = nv.State[int | str | None](None)


async def test_delete_removes_the_message_and_goes_back():
    message = Message("Lunch on Friday?")
    mailbox = Mailbox([message, Message("Welcome")])
    navigator = FakeNavigator()
    overlay = FakeOverlay(answer=True)

    await MessageViewModel(message, mailbox, navigator, overlay).delete()

    assert overlay.dialogs == [ConfirmDelete("Lunch on Friday?")]
    assert mailbox.messages.value == [Message("Welcome")]
    assert overlay.snackbars == ["Deleted Lunch on Friday?"]
    assert navigator.pops == 1


async def test_cancel_keeps_the_message():
    message = Message("Lunch on Friday?")
    mailbox = Mailbox([message])
    navigator = FakeNavigator()
    overlay = FakeOverlay(answer=False)

    await MessageViewModel(message, mailbox, navigator, overlay).delete()

    assert mailbox.messages.value == [message]
    assert overlay.snackbars == []
    assert navigator.pops == 0


def _a_fake_is_not_the_protocol(message: Message, mailbox: Mailbox) -> None:
    """The page's "If a type checker rejects a fake": mypy checks this body."""
    MessageViewModel(
        message,
        mailbox,
        FakeNavigator(),  # type: ignore[arg-type]
        FakeOverlay(answer=True),  # type: ignore[arg-type]
    )


async def test_a_cast_fake_passes_the_type_checker() -> None:
    message = Message("Lunch on Friday?")
    mailbox = Mailbox([message])
    navigator = FakeNavigator()
    overlay = FakeOverlay(answer=True)
    view_model = MessageViewModel(
        message,
        mailbox,
        cast(nv.NavigatorProtocol, navigator),
        cast(nv.OverlayProtocol, overlay),
    )

    await view_model.delete()

    assert navigator.pops == 1


def test_the_badge_shows_the_unread_messages():
    mailbox = Mailbox([Message("Lunch on Friday?", unread=True), Message("Welcome")])
    app = FakeApp()

    view_model = InboxViewModel(mailbox, app)
    assert app.badge.value == 1

    view_model.mark_all_read()
    assert app.badge.value is None


# --- The same ViewModels on the real navigator, overlay and app ---------------


def _inbox(mailbox: Mailbox) -> Widget:
    return MaterialNavigator.intents(
        initial=InboxIntent(),
        routes={
            InboxIntent: lambda _: InboxScreen(mailbox),
            MessageIntent: lambda intent: MessageScreen(intent.message, mailbox),
        },
    )


async def test_the_cancel_button_closes_the_dialog_with_false(nuiitivet_app: Any):
    message = Message("Lunch on Friday?")
    mailbox = Mailbox([message])
    app = nuiitivet_app(lambda: _inbox(mailbox), size=(480, 360), overlay=build_overlay)
    app.click(key="message-0")
    await app.idle()

    app.click(key="delete")
    await app.idle()
    app.click(key="cancel")
    await app.wait_for(lambda: not app.open_overlays)

    assert mailbox.messages.value == [message]
    assert isinstance(app.current_screen, MessageScreen)


async def test_the_delete_button_deletes_and_goes_back(nuiitivet_app: Any):
    mailbox = Mailbox([Message("Lunch on Friday?", unread=True), Message("Welcome")])
    app = nuiitivet_app(lambda: _inbox(mailbox), size=(480, 360), overlay=build_overlay)
    assert MaterialApp.of(app.current_screen).badge.value == 1

    app.click(key="message-0")
    await app.idle()
    app.click(key="delete")
    await app.idle()
    app.click(key="confirm")
    await app.wait_for(lambda: len(app.route_stack) == 1)

    assert mailbox.messages.value == [Message("Welcome")]
    assert MaterialApp.of(app.current_screen).badge.value is None
