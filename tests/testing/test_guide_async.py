"""The tests the guide's "Testing async flows" page shows, on the screens of its sample.

Written as an app's test suite: through ``nv`` and ``nuiitivet.testing``, the
test functions not annotated. The second part checks what the page's
sentences claim.
"""

from __future__ import annotations

import asyncio

import pytest

import nuiitivet.material as nv
from nuiitivet.testing import WaitTimeoutError
from samples.testing.async_flows import AddressBook, ConfirmDeleteDialog, Contact, ContactScreen, ContactsScreen

# --- The page's tests ----------------------------------------------------------


async def test_delete_asks_then_goes_back(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))
    app.click(key="contact-0")  # opens the contact screen; a push needs no wait

    app.click(key="delete")
    await app.idle()  # returns while the handler awaits the dialog
    assert isinstance(app.top_overlay, ConfirmDeleteDialog)

    app.click(key="confirm")

    await app.wait_for(lambda: isinstance(app.current_screen, ContactsScreen))
    assert book.contacts.value == [Contact("Grace Hopper")]


async def test_cancel_keeps_the_contact(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))
    app.click(key="contact-0")
    app.click(key="delete")
    await app.idle()

    app.click(key="cancel")
    await app.wait_for(lambda: not app.open_overlays)
    assert book.contacts.value == [Contact("Ada Lovelace"), Contact("Grace Hopper")]


async def test_the_list_follows_the_search(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))

    app.type("grace", key="search")
    await app.wait_for(label="Ada Lovelace", present=False)
    assert app.get(key="contact-0").text == "Grace Hopper"


class UploadScreen(nv.ComposableWidget):
    """The page's If case: a handler that starts a task of its own and returns."""

    def __init__(self) -> None:
        super().__init__()
        self.status = nv.State("Not uploaded")

    async def _upload(self) -> None:
        await asyncio.sleep(0.05)  # stand-in for sending the file
        self.status.value = "Uploaded"

    def upload(self) -> None:
        self._task = asyncio.create_task(self._upload())

    def build(self) -> nv.Widget:
        return nv.Column(
            children=[
                nv.Button("Upload", on_click=self.upload, key="upload"),
                nv.Text(self.status, key="status"),
            ]
        )


async def test_the_upload_finishes(nuiitivet_app):
    app = nuiitivet_app(UploadScreen(), size=(480, 420))

    app.click(key="upload")
    await app.wait_for(label="Uploaded")


# --- What the page's sentences claim -------------------------------------------


async def test_right_after_the_click_the_dialog_is_not_up_yet(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))
    app.click(key="contact-0")

    app.click(key="delete")
    assert app.top_overlay is None
    await app.idle()
    assert app.top_overlay is not None


async def test_idle_returns_while_the_contact_screen_is_still_leaving(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))
    app.click(key="contact-0")
    app.click(key="delete")
    await app.idle()

    app.click(key="confirm")
    await app.idle()
    assert isinstance(app.current_screen, ContactScreen)
    await app.wait_for(lambda: isinstance(app.current_screen, ContactsScreen))


async def test_right_after_typing_the_list_still_shows_everyone(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))

    app.type("grace", key="search")
    await app.idle()
    assert app.query(label="Ada Lovelace") is not None
    await app.wait_for(label="Ada Lovelace", present=False)


async def test_idle_does_not_wait_for_the_handlers_own_task(nuiitivet_app):
    screen = UploadScreen()
    app = nuiitivet_app(screen, size=(480, 420))

    app.click(key="upload")
    await app.idle()
    assert screen.status.value == "Not uploaded"
    await screen._task


async def test_wait_for_gives_up_after_one_second_and_names_what_is_pending(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))

    loop = asyncio.get_running_loop()
    started = loop.time()
    with pytest.raises(WaitTimeoutError, match="after 1.0s") as raised:
        await app.wait_for(label="Nobody")
    assert loop.time() - started >= 1.0
    assert "runtime.clock" in str(raised.value)
    assert "asyncio" in str(raised.value)


async def test_after_a_sleep_the_list_still_shows_everyone(nuiitivet_app):
    book = AddressBook([Contact("Ada Lovelace"), Contact("Grace Hopper")])
    app = nuiitivet_app(ContactsScreen(book), size=(480, 420))

    app.type("grace", key="search")
    await asyncio.sleep(0.4)
    assert app.query(label="Ada Lovelace") is not None
    await app.wait_for(label="Ada Lovelace", present=False)


class SavingScreen(nv.ComposableWidget):
    """A handler that awaits a sleep, as a call to a slow service would."""

    def __init__(self) -> None:
        super().__init__()
        self.status = nv.State("Not saved")

    async def save(self) -> None:
        await asyncio.sleep(0.05)  # stand-in for a slow service
        self.status.value = "Saved"

    def build(self) -> nv.Widget:
        return nv.Button("Save", on_click=self.save, key="save")


async def test_idle_returns_while_the_handler_awaits_a_sleep(nuiitivet_app):
    screen = SavingScreen()
    app = nuiitivet_app(screen, size=(480, 420))

    app.click(key="save")
    await app.idle()
    assert screen.status.value == "Not saved"
    await app.wait_for(lambda: screen.status.value == "Saved")


async def test_wait_for_takes_a_timeout_for_one_call(nuiitivet_app):
    screen = SavingScreen()
    app = nuiitivet_app(screen, size=(480, 420))

    app.click(key="save")
    await app.wait_for(lambda: screen.status.value == "Saved", timeout=2.0)
