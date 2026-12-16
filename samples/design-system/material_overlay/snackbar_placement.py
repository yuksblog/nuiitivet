"""
Snackbar Placement

Shows a snackbar that stays above a floating toolbar and a custom status bar.
"""

from __future__ import annotations

import nuiitivet.material as nv


def status_bar() -> nv.Widget:
    # A bar of the app's own, which snackbars stay above.
    return nv.Box(
        child=nv.Text("3 files"),
        width="wt",
        height=32,
        padding=(16, 0, 16, 0),
        alignment="center-left",
        background_color=nv.ColorRole.SURFACE_CONTAINER,
    ).modifier(nv.overlay_obstacle())


class PlacementDemo(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__(width="wt", height="wt")
        self.saved = 0

    def save(self) -> None:
        self.saved += 1
        nv.Overlay.of(self).snackbar(f"Saved {self.saved:03d}.png")

    def build(self) -> nv.Widget:
        toolbar = nv.HorizontalFloatingToolbar(
            [nv.IconButton("save", on_click=self.save), nv.IconButton("delete")],
            padding=16,
        )
        return nv.Column(
            [nv.Container(toolbar, width="wt", height="wt", alignment="bottom-center"), status_bar()],
            width="wt",
            height="wt",
        )


def main(png_path: str = "") -> None:
    if png_path:
        toolbar = nv.HorizontalFloatingToolbar([nv.IconButton("save"), nv.IconButton("delete")], padding=16)
        screen = nv.Column(
            [
                nv.Container(
                    nv.Column(
                        [nv.Snackbar("Saved 001.png"), toolbar],
                        gap=8,
                        cross_alignment="center",
                    ),
                    width="wt",
                    height="wt",
                    alignment="bottom-center",
                ),
                status_bar(),
            ],
            width="wt",
            height="wt",
        )
        app = nv.App(nv.Window(content=nv.Stack(width=480, height=320, children=[screen]), width=480, height=320))
        app.render_to_png(png_path)
        return

    app = nv.App(nv.Window(content=PlacementDemo, width=480, height=320))
    app.run()


if __name__ == "__main__":
    main()
