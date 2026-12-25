# Testing async flows

This page shows how to test a screen whose handler is `async def`, or whose
result comes after a delay. An `async def` test awaits `idle()` or
`wait_for()` after each action, then checks.

## Test a handler that awaits a dialog

The example is a contacts app. The contact screen's Delete button asks in a
dialog first. When the user confirms, the handler removes the contact and
goes back to the list:

```python
async def delete(self) -> None:
    result = await nv.Overlay.of(self).dialog(ConfirmDeleteDialog(self.contact.name))
    if not result.value:
        return
    self._book.remove(self.contact)
    nv.Navigator.of(self).pop()
```

`ConfirmDeleteDialog` closes with `True` for Delete and `False` for Cancel.
Its buttons are keyed `confirm` and `cancel`.

`click()` only starts an `async def` handler. The handler runs when the test
awaits `idle()` or `wait_for()`. The diagram shows what runs at each await,
from the click to the list on top:

```mermaid
sequenceDiagram
    participant Test
    participant Handler as delete()
    participant Screen
    Test->>Handler: click(key="delete") starts it
    Test->>Handler: await idle()
    Handler->>Screen: open the dialog
    Handler-->>Test: idle() returns: delete() waits for the answer
    Test->>Screen: click(key="confirm")
    Screen->>Handler: the dialog closes with True
    Handler->>Screen: remove the contact, pop()
    Note over Screen: exit animation
    Screen-->>Test: wait_for() returns: the list is on top
```

The app is `samples/testing/async_flows.py`. Its tests are
`tests/testing/test_guide_async.py`.

### 1. Click and wait for the dialog

Write the test as `async def`. It needs no [`@pytest.mark.asyncio`](plugin.md#what-every-test-gets). Click,
then await `idle()`:

```python
async def test_delete_asks_then_goes_back(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))
    app.click(key="contact-0")  # opens the contact screen; a push needs no wait

    app.click(key="delete")
    await app.idle()  # returns while the handler awaits the dialog
    assert isinstance(app.top_overlay, ConfirmDeleteDialog)
```

### 2. Answer the dialog

Click Delete in the dialog:

```python
    app.click(key="confirm")
```

### 3. Wait for the list

The contact screen stays until its exit animation ends, and `idle()` does
not wait for an animation. Await `wait_for()` until the list is on top:

```python
    await app.wait_for(lambda: isinstance(app.current_screen, ContactsScreen))
    assert book.contacts.value == [Contact("Grace Hopper")]
```

A test of Cancel keeps the contact screen. It waits for the dialog to close:

```python
async def test_cancel_keeps_the_contact(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))
    app.click(key="contact-0")
    app.click(key="delete")
    await app.idle()

    app.click(key="cancel")
    await app.wait_for(lambda: not app.open_overlays)
    assert book.contacts.value == [Contact("Ada Lovelace"), Contact("Grace Hopper")]
```

## Test a result that comes after a delay

The list's search field narrows the list once the typing pauses for 0.3 s:

```python
self.shown = book.contacts.combine(self.search.debounce(0.3)).compute(contacts_matching)
```

A check right after `type()` still sees Ada Lovelace. Type, then await
`wait_for()` until she leaves the list:

```python
async def test_the_list_follows_the_search(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))

    app.type("grace", key="search")
    await app.wait_for(label="Ada Lovelace", present=False)
    assert app.get(key="contact-0").text == "Grace Hopper"
```

The [API reference](../../api/testing.md#nuiitivet.testing.AppHarness.wait_for) lists the conditions `wait_for()` takes. It gives up after
one second. Its `timeout=` waits longer for one call, and [The pytest plugin](plugin.md#change-a-default)
for a file or the suite.

!!! warning "Wait with `wait_for()`, never with `asyncio.sleep()`"
    A sleep fires no timer. Only `idle()` and `wait_for()` fire them, so
    after a sleep the list still shows Ada Lovelace.

## If a check after `idle()` sees the screen from before

`idle()` returns while a handler waits for a timer, a sleep, or work it
started with `asyncio.create_task()`, such as an upload. Await `wait_for()`
with what the screen shows when that work ends:

```python
async def test_the_upload_finishes(nuiitivet_app):
    app = nuiitivet_app(UploadScreen(), size=(480, 420))

    app.click(key="upload")
    await app.wait_for(label="Uploaded")
```

---

## Next Steps

- [The pytest plugin](plugin.md)
- [Testing Overview](index.md)
