# Testing a ViewModel

This page shows how to test a ViewModel. A test passes hand-written fakes to
the ViewModel's constructor. It mounts no widget.

## Test a method of the ViewModel

The example is a mail app. Its message screen has a Delete button. The
screen's ViewModel asks in a dialog first. On Delete it removes the message,
shows a snackbar and goes back to the inbox:

```python
import nuiitivet.material as nv


class MessageViewModel(nv.ViewModel):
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
```

`Message` and `ConfirmDelete` are dataclasses. The app shows a dialog of its
own for a `ConfirmDelete`. The dialog closes with `True` for Delete and
`False` for Cancel. `Mailbox` keeps its messages in a `State`.

The screen passes `nv.Navigator.proxy(self)` and `nv.Overlay.proxy(self)` to
the constructor. The test passes a fake for each.

### 1. Record what the ViewModel asks the navigator

`delete()` calls `pop()` on the navigator and nothing else. Write a class
with that one method, counting the calls:

```python
class FakeNavigator:
    def __init__(self) -> None:
        self.pops = 0

    def pop(self) -> None:
        self.pops += 1
```

A fake has only the members the ViewModel calls. It subclasses nothing.

### 2. Answer what the ViewModel asks the overlay

`delete()` awaits `dialog()` and reads the `value` of what comes back. Write
`dialog()` as an `async def` that returns an `nv.OverlayResult` with the
answer the test chose. `snackbar()` keeps each message it is given:

```python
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
```

### 3. Call the method and check

Build the ViewModel with the fakes and await the method. An `async def` test
[runs as it is](plugin.md#what-every-test-gets):

```python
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
```

Answer `False`, and the message stays:

```python
async def test_cancel_keeps_the_message():
    message = Message("Lunch on Friday?")
    mailbox = Mailbox([message])
    navigator = FakeNavigator()
    overlay = FakeOverlay(answer=False)

    await MessageViewModel(message, mailbox, navigator, overlay).delete()

    assert mailbox.messages.value == [message]
    assert overlay.snackbars == []
    assert navigator.pops == 0
```

The app is `samples/testing/view_models.py`. Its tests are
`tests/testing/test_guide_view_models.py`.

## Fake a member that is a State

The inbox's ViewModel shows the number of unread messages on the app's
badge. It writes `app.badge.value`:

```python
class InboxViewModel(nv.ViewModel):
    def __init__(self, mailbox: Mailbox, app: nv.AppProtocol) -> None:
        ...
        mailbox.messages.subscribe(self._show_unread)
        self.while_active(self._show_unread_now)

    def _show_unread_now(self) -> None:
        self._show_unread(self._mailbox.messages.value)

    def _show_unread(self, messages: list[Message]) -> None:
        unread = sum(message.unread for message in messages)
        self._app.badge.value = unread or None

    def mark_all_read(self) -> None:
        self._mailbox.mark_all_read()
```

The fake holds an `nv.State`. The test reads its value:

```python
class FakeApp:
    def __init__(self) -> None:
        self.badge = nv.State[int | str | None](None)


def test_the_badge_shows_the_unread_messages():
    mailbox = Mailbox([Message("Lunch on Friday?", unread=True), Message("Welcome")])
    app = FakeApp()

    view_model = InboxViewModel(mailbox, app)
    assert app.badge.value == 1

    view_model.mark_all_read()
    assert app.badge.value is None
```

The badge is `1` right after `InboxViewModel(mailbox, app)`. In the app,
`_show_unread_now` runs when the inbox screen is shown. A test shows no
screen, and `_show_unread_now` runs when the test creates the ViewModel.

A fake window holds an `nv.State` for each of `is_open` and `is_visible` the
ViewModel reads.

## If a type checker rejects a fake

A type checker that checks the test reports that `FakeOverlay` is not an
`nv.OverlayProtocol`. The fake lacks the members the ViewModel never calls,
and its `dialog()` returns another type than the protocol's. Pass each fake
through `cast()`:

```python
from typing import cast

navigator = FakeNavigator()
overlay = FakeOverlay(answer=True)
view_model = MessageViewModel(
    message,
    mailbox,
    cast(nv.NavigatorProtocol, navigator),
    cast(nv.OverlayProtocol, overlay),
)
```

## If a coroutine function given to `while_active()` does not run

A ViewModel can give `while_active()` a coroutine function, such as one that
asks a server once a second. In a `def` test it never runs, and the test
still passes. Write the test as `async def`. The coroutine function then
runs from the line that creates the ViewModel.

---

## Next Steps

- [Testing a widget](widgets.md)
- [Testing Overview](index.md)
