"""Window opened maximized; Restore returns it to 800 x 600 in the centre of the screen."""

import nuiitivet.material as nv


class MaximizedScreen(nv.ComposableWidget):
    def build(self) -> nv.Widget:
        return nv.Column(
            children=[
                nv.Text("Maximized Window"),
                nv.Button("Restore", on_click=lambda: nv.Window.of(self).restore()),
            ],
            gap=12,
            padding=24,
        )


def build_root() -> nv.Widget:
    return MaximizedScreen()


def main(png: str = "") -> None:
    app = nv.App(
        nv.Window(
            content=build_root,
            width=800,
            height=600,
            window_position="center",
            maximized=True,
        ),
    )
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
