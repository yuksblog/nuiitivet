# Testing a screen

This page shows how to test a screen. A test opens the screen with no
window, clicks and types as the user does, and checks what the screen shows.
[Testing async flows](async.md) covers a handler that is `async def`, and a result that
comes after a delay.

## Test a screen by clicking and typing

A test that calls a handler directly cannot tell whether the button is wired
to it, or whether a click opens the next screen. A click on the screen can.

The example is a mail app. A click on a message in the inbox opens the
message screen. There the user writes a reply and presses Send, and the
screen shows "Reply sent". The inbox opens each message with a button:

```python
nv.Button(
    message.subject,
    on_click=lambda: nv.Navigator.of(self).push(MessageScreen(message, self._mailbox)),
    key=f"message-{index}",
)
```

The message screen gives a `key` to its field, its button and its status
line:

```python
nv.TextField(value=self.reply, label="Reply", key="reply"),
nv.Button("Send", on_click=self.send, key="send"),
nv.Text(self.status, key="status"),
```

The app is `samples/testing/screens.py`. Its tests are
`tests/testing/test_guide_screens.py`.

### 1. Open the screen with no window

Ask for the [`nuiitivet_app`](../../api/testing.md#nuiitivet.testing.plugin.nuiitivet_app) fixture. Call it with the app's first screen and
the size of the window to lay it out in:

```python
def test_a_reply_is_sent(nuiitivet_app):
    mailbox = Mailbox([Message("Lunch on Friday?"), Message("Welcome")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))
```

### 2. Click and type as the user does

Name each widget by its `key`. `type()` clicks the field, then types:

```python
    app.click(key="message-0")
    app.type("See you there", key="reply")
    app.click(key="send")
```

Each call returns once the screen has updated, so no `settle()` follows it.
The [API reference](../../api/testing.md#nuiitivet.testing.AppHarness) lists the other actions, such as `hover()` and
`scroll_into_view()`.

### 3. Check the result

`app.get()` reads what the screen shows. `app.current_screen` and
`app.route_stack` tell which screen is on top. A test checks one or both.

#### Check what the screen shows

Find the status line by its `key` and read its text:

```python
    assert app.get(key="status").text == "Reply sent"
```

#### Check which screen is on top

Check the class of `current_screen`, and how many screens `route_stack`
holds:

```python
    assert isinstance(app.current_screen, MessageScreen)
    assert len(app.route_stack) == 2
```

Right after a click that goes back, `route_stack` still holds the screen
that is leaving. A test of going back waits for it, as [Testing async flows](async.md#3-wait-for-the-list)
shows.

##### A navigator inside a screen

A screen pushed on a navigator inside a screen, such as one for tabs, does
not show in `route_stack`. Give that navigator a key,
`nv.Navigator(FolderScreen("Inbox"), key="tabs")`. `get()` returns a node,
and its `widget` is the Navigator itself. The test reads the Navigator's
`stack`:

```python
def test_a_folder_opens_in_the_tabs(nuiitivet_app):
    app = nuiitivet_app(FoldersScreen(), size=(480, 360))

    app.click(key="open-sent")

    tabs = app.get(key="tabs").widget  # the nested Navigator
    assert len(tabs.stack) == 2
    assert len(app.route_stack) == 1
```

---

## Next Steps

- [Testing async flows](async.md)
- [Testing Overview](index.md)
