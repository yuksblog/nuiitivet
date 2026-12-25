"""Testing async flows

Demonstrates:
- A Delete button whose async handler awaits a dialog, then goes back to the list
- A search field that narrows the list once the typing pauses (a debounce)

tests/testing/test_guide_async.py drives both with AppHarness.
"""

from dataclasses import dataclass

import nuiitivet.material as nv


@dataclass(frozen=True)
class Contact:
    name: str


class AddressBook:
    """The app's own model."""

    def __init__(self, contacts: list[Contact]) -> None:
        self.contacts = nv.State(contacts)

    def remove(self, contact: Contact) -> None:
        self.contacts.value = [kept for kept in self.contacts.value if kept != contact]


def contacts_matching(contacts: list[Contact], text: str) -> list[Contact]:
    """The contacts whose name holds the search text."""
    return [contact for contact in contacts if text.lower() in contact.name.lower()]


class ConfirmDeleteDialog(nv.ComposableWidget, nv.OverlayAware[bool]):
    """Asks before a contact is deleted. Closes with True for Delete."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self._name = name

    def build(self) -> nv.Widget:
        handle = self.overlay_handle
        return nv.BasicDialog(
            title=f"Delete {self._name}?",
            actions=[
                nv.Button("Cancel", on_click=lambda: handle.close(False), style=nv.ButtonStyle.text(), key="cancel"),
                nv.Button("Delete", on_click=lambda: handle.close(True), style=nv.ButtonStyle.text(), key="confirm"),
            ],
        )


class ContactScreen(nv.ComposableWidget):
    """One contact, with a Delete button."""

    def __init__(self, contact: Contact, book: AddressBook) -> None:
        super().__init__()
        self.contact = contact
        self._book = book

    async def delete(self) -> None:
        result = await nv.Overlay.of(self).dialog(ConfirmDeleteDialog(self.contact.name))
        if not result.value:
            return
        self._book.remove(self.contact)
        nv.Navigator.of(self).pop()

    def build(self) -> nv.Widget:
        return nv.Container(
            width="wt",
            height="wt",
            child=nv.Column(
                padding=24,
                gap=12,
                children=[
                    nv.Text(self.contact.name),
                    nv.Button("Delete", on_click=self.delete, style=nv.ButtonStyle.filled(), key="delete"),
                ],
            ),
        ).modifier(nv.background("#F5F7FF"))


class ContactsScreen(nv.ComposableWidget):
    """The list of contacts, narrowed by the search field."""

    def __init__(self, book: AddressBook) -> None:
        super().__init__()
        self._book = book
        self.search = nv.State("")
        self.shown = book.contacts.combine(self.search.debounce(0.3)).compute(contacts_matching)

    def _row(self, contact: Contact, index: int) -> nv.Widget:
        return nv.Button(
            contact.name,
            on_click=lambda: nv.Navigator.of(self).push(ContactScreen(contact, self._book)),
            style=nv.ButtonStyle.text(),
            key=f"contact-{index}",
        )

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=24,
            gap=12,
            children=[
                nv.TextField(value=self.search, label="Search", key="search"),
                nv.Column.builder(self.shown, self._row, gap=4),
            ],
        )


book = AddressBook([Contact("Ada Lovelace"), Contact("Alan Turing"), Contact("Grace Hopper")])


def build_root() -> nv.Widget:
    return ContactsScreen(book)


def main() -> None:
    nv.App(nv.Window(content=build_root, width=480, height=420, title="Testing async flows")).run()


if __name__ == "__main__":
    main()
