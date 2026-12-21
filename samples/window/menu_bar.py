"""Application menu bar with ``Window(menu=...)``.

The menu is a declarative model registered on the window — not widgets in the
tree. It renders as a bar below the chrome, popups included; items carry
accelerators (displayed and registered from the same declaration), State-backed
``enabled``, check marks, nested submenus, a submenu whose entries come from a
State, and standard items like ``MenuEntry.quit()``.

Interactions:
    - Click File / Edit / View, or open a menu and switch with Left / Right.
    - "Save" is enabled only after "Open..." ran; Accel+S fires it without
      opening the menu.
    - Each "Open..." adds a file to File > Open Recent, greyed out until then.
      "Clear" empties it.
    - View > Word Wrap is checkable; the readout follows it.
    - View > Text Size keeps one of Small / Large checked.
"""

from __future__ import annotations

import nuiitivet.material as nv

_MUTED = nv.TextStyle(color=nv.ColorRole.ON_SURFACE_VARIANT)


class AppState:
    """App-level state: the menu binds to it, so it is created once in main
    and survives hot reloads of the widget tree."""

    def __init__(self) -> None:
        self.log = nv.State("Pick something from the menu.")
        self.can_save = nv.State(False)
        self.recent: nv.State[list[str]] = nv.State([])
        self.word_wrap = nv.State(False)
        self.text_size = nv.State("small")

    def open(self) -> None:
        self.recent.value = [f"note{len(self.recent.value) + 1}.txt", *self.recent.value]
        self.open_recent(self.recent.value[0])

    def open_recent(self, name: str) -> None:
        self.can_save.value = True
        self.say(f"Opened {name}; Save is now enabled.")

    def clear_recent(self) -> None:
        self.recent.value = []

    def say(self, message: str) -> None:
        self.log.value = message


def _recent_entries(state: AppState, names: list[str]) -> list[nv.MenuEntry]:
    if not names:
        return []
    return [
        *(nv.MenuEntry(name, on_select=lambda name=name: state.open_recent(name)) for name in names),
        nv.MenuEntry.separator(),
        nv.MenuEntry("Clear", on_select=state.clear_recent),
    ]


def _menu(state: AppState) -> nv.MenuBar:
    return nv.MenuBar(
        [
            nv.MenuEntry(
                "File",
                submenu=[
                    nv.MenuEntry("Open...", shortcut="Accel+O", on_select=state.open),
                    nv.MenuEntry(
                        "Open Recent",
                        submenu=state.recent.map(lambda names: _recent_entries(state, names)),
                    ),
                    nv.MenuEntry(
                        "Save",
                        shortcut="Accel+S",
                        on_select=lambda: state.say("Saved."),
                        enabled=state.can_save,
                    ),
                    nv.MenuEntry.separator(),
                    nv.MenuEntry.quit(),
                ],
            ),
            nv.MenuEntry(
                "Edit",
                submenu=[
                    nv.MenuEntry("Undo", shortcut="Accel+Z", on_select=lambda: state.say("Undo.")),
                    nv.MenuEntry("Redo", shortcut="Accel+Shift+Z", on_select=lambda: state.say("Redo.")),
                    nv.MenuEntry.separator(),
                    nv.MenuEntry(
                        "Advanced",
                        submenu=[
                            nv.MenuEntry("Sort Lines", on_select=lambda: state.say("Sorted.")),
                        ],
                    ),
                ],
            ),
            nv.MenuEntry(
                "View",
                submenu=[
                    nv.MenuEntry(
                        "Word Wrap",
                        on_select=lambda: state.say(f"Word wrap: {state.word_wrap.value}"),
                        checked=state.word_wrap,
                    ),
                    nv.MenuEntry(
                        "Text Size",
                        submenu=[
                            nv.MenuEntry("Small", group=state.text_size, option="small"),
                            nv.MenuEntry("Large", group=state.text_size, option="large"),
                        ],
                    ),
                    nv.MenuEntry.full_screen(),
                ],
            ),
        ]
    )


class Screen(nv.ComposableWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state

    def build(self):
        return nv.Column(
            children=[
                nv.Text("Menu bar", type_scale=nv.TypeScale.TITLE_MEDIUM),
                nv.Text(self.state.log, style=_MUTED),
                nv.Text(self.state.word_wrap.map(lambda w: f"word wrap: {'on' if w else 'off'}"), style=_MUTED),
                nv.Text(self.state.text_size.map(lambda s: f"text size: {s}"), style=_MUTED),
            ],
            gap=12,
            padding=24,
        )


def main(png: str = ""):
    state = AppState()
    app = nv.App(
        nv.Window(content=lambda: Screen(state), title="menu_bar", width=560, height=320, menu=_menu(state))
    )
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
