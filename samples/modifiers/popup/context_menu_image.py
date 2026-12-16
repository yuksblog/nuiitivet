"""Right-click a tile to open a menu at the pointer.

Each tile holds its own open state, and each item's handler closes the menu.
Right-click near the right or bottom edge to see the menu clamp back into view.
"""

from typing import Callable

import nuiitivet.material as nv


def _menu(run: Callable[[str], None]) -> nv.Widget:
    return nv.Menu(
        items=[
            nv.MenuItem("Open", leading_icon="open_in_new", on_click=lambda: run("Open")),
            nv.MenuItem("Rename", leading_icon="edit", on_click=lambda: run("Rename")),
            nv.MenuDivider(),
            nv.MenuItem("Delete", leading_icon="delete", on_click=lambda: run("Delete")),
        ],
    )


def _tile(label: str, color: str) -> nv.Widget:
    is_open = nv.State(False)

    def run(action: str) -> None:
        print(f"{action} {label}")
        is_open.value = False

    return nv.Container(
        width=160,
        height=110,
        child=nv.Text(label),
        alignment="center",
    ).modifier(nv.background(color) | nv.corner_radius(12) | nv.context_menu(_menu(run), is_open=is_open))


def build_root() -> nv.Widget:
    content = nv.Column(
        children=[
            nv.Text("Right-click a tile — the menu opens at the pointer"),
            nv.Row(
                children=[
                    _tile("Photo", "#90CAF9"),
                    _tile("Document", "#A5D6A7"),
                ],
                gap=16,
            ),
            nv.Text("Near an edge, the menu is clamped back into view"),
        ],
        gap=16,
        padding=24,
        cross_alignment="start",
    )
    return content


def main(png: str = "") -> None:
    if png:
        # For screenshot: place the menu at a click point on the Photo tile (overlay not captured by render_to_png)
        _menu_at_click = nv.Container(child=_menu(print), padding=(110, 100, 0, 0))
        app = nv.App(
            nv.Window(
                content=nv.Stack(children=[build_root(), _menu_at_click]),
                title="context_menu Modifier",
                width=440,
                height=320,
            )
        )
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app = nv.App(nv.Window(content=build_root, title="context_menu Modifier", width=440, height=320))
    app.run()


if __name__ == "__main__":
    main()
