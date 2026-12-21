"""One shared menu command acting on whichever pane is focused.

A shared "Save" entry must save the document the user is working in. The entry
names the command with an intent, ``Save``. Each pane handles it in the
``FOCUS`` scope, so the focused pane takes it, and the pane's label replaces
the entry's: the menu itself shows which document it will save.

Interactions:
    - Open File before clicking into a pane: Save is disabled.
    - Click into either editor, then File > Save (or Accel+S): the log names
      the focused pane's document.
    - Refocus the other pane and open File again: the Save label followed.
"""

from __future__ import annotations

from dataclasses import dataclass

import nuiitivet.material as nv

_MUTED = nv.TextStyle(color=nv.ColorRole.ON_SURFACE_VARIANT)


@dataclass(frozen=True)
class Save:
    """The user asked to save."""


class Document:
    """One pane's document: a name and its editable text."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.text = nv.State("")


class Pane(nv.ComposableWidget):
    def __init__(self, document: Document, log: nv.State[str]) -> None:
        super().__init__()
        self.document = document
        self.log = log

    def build(self) -> nv.Widget:
        return nv.TextField(value=self.document.text, label=self.document.name).modifier(
            nv.on_intent(
                Save,
                self._save,
                label=f"Save {self.document.name}",
                scope=nv.ShortcutScope.FOCUS,
            )
        )

    def _save(self, intent: Save) -> None:
        self.log.value = f"Saved {self.document.name} ({len(self.document.text.value)} characters)."


class Screen(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.notes = Document("notes.txt")
        self.draft = Document("draft.txt")
        self.log = nv.State("Click into a pane, then File > Save (or Accel+S).")

    def build(self) -> nv.Widget:
        return nv.Column(
            children=[
                nv.Row(
                    children=[
                        Pane(self.notes, self.log),
                        Pane(self.draft, self.log),
                    ],
                    gap=12,
                ),
                nv.Text(self.log, style=_MUTED),
            ],
            gap=12,
            padding=24,
        )


def build_root() -> nv.Widget:
    return Screen()


def main(png: str = ""):
    app = nv.App(
        nv.Window(
            content=build_root,
            title="menu_bar_active_pane",
            width=560,
            height=240,
            menu=nv.MenuBar(
                [
                    nv.MenuEntry(
                        "File",
                        submenu=[
                            nv.MenuEntry("Save", intent=Save(), shortcut="Accel+S"),
                            nv.MenuEntry.separator(),
                            nv.MenuEntry.quit(),
                        ],
                    ),
                ]
            ),
        )
    )
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
