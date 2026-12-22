"""StackItem: cards the pointer drags around a board.

Interactions:
    - Drag a card: it follows the pointer, and stays where you release it.
    - Drag it again from where it now is.
"""

import nuiitivet.material as nv


class DraggableCard(nv.ComposableWidget):
    """A card the pointer drags around the Stack it sits on."""

    def __init__(self, title: str, x: float, y: float) -> None:
        super().__init__()
        self.title = title
        self.position = nv.State((x, y))
        # The pointer and the card's offset at the press; None while no drag runs.
        self._grab: tuple[float, float, float, float] | None = None

    def _on_press(self, e: nv.PointerEvent) -> None:
        x, y = self.position.value
        self._grab = (e.x, e.y, x, y)

    def _on_move(self, e: nv.PointerEvent) -> None:
        if self._grab is None:
            return
        pointer_x, pointer_y, x, y = self._grab
        self.position.value = (x + e.x - pointer_x, y + e.y - pointer_y)

    def _on_release(self, e: nv.PointerEvent) -> None:
        self._grab = None

    def build(self) -> nv.Widget:
        card = nv.Card(
            nv.Text(self.title),
            width=160,
            height=96,
            padding=16,
            style=nv.CardStyle.elevated(),
        ).modifier(
            nv.cursor(nv.MouseCursor.MOVE)
            | nv.pointer_input(on_press=self._on_press, on_move=self._on_move, on_release=self._on_release)
        )
        return nv.StackItem(card, offset=self.position)


def build_root() -> nv.Widget:
    return nv.Stack(
        width="wt",
        height="wt",
        children=[
            DraggableCard("Write the release notes", 24, 24),
            DraggableCard("Review the pull request", 232, 120),
            nv.StackItem(nv.Text("Drag a card"), target_anchor="bottom-right", offset=(-16, -16)),
        ],
    ).modifier(nv.background(nv.ColorRole.SURFACE_CONTAINER))


def main(png: str = ""):
    app = nv.App(nv.Window(content=build_root, title="nv.StackItem Demo", width=480, height=280))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
