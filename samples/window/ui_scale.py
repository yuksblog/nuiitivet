"""An in-app UI scale setting with ``app.ui_scale``.

The app writes a scale to ``app.ui_scale``: the number of device pixels one
logical pixel covers. ``None`` follows the OS display scaling.

Interactions:
    - "100%" draws one logical pixel on one device pixel: on a Windows
      display scaled to 150%, the UI shrinks to two thirds.
    - "125%" draws at that scale whatever the OS chose.
    - "System" follows the OS again.
    - The window keeps its size on screen; the content inside it scales.
"""

from __future__ import annotations

from typing import Optional

import nuiitivet.material as nv


class Settings(nv.ComposableWidget):
    def _set_scale(self, scale: Optional[float]) -> None:
        nv.App.of(self).ui_scale.value = scale

    def build(self) -> nv.Widget:
        return nv.Row(
            children=[
                nv.Button("System", on_click=lambda: self._set_scale(None)),
                nv.Button("100%", on_click=lambda: self._set_scale(1.0)),
                nv.Button("125%", on_click=lambda: self._set_scale(1.25)),
            ],
            gap=8,
            padding=24,
        )


def build_root() -> nv.Widget:
    return Settings()


def main(png: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="ui_scale", width=420, height=100))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
