import nuiitivet.material as nv


class ConnectForm(nv.ComposableWidget):
    error: nv.State[str | None] = nv.State("Could not reach the server.")

    def build(self) -> nv.Widget:
        message = nv.Slot(
            self.error,
            lambda text: nv.Text(text, style=nv.TextStyle(color=nv.ColorRole.ERROR)) if text is not None else None,
        )
        return nv.Column(
            gap=8,
            padding=16,
            children=[
                nv.Button(
                    "Connect",
                    on_click=lambda: self.error.set(None if self.error.value else "Could not reach the server."),
                    style=nv.ButtonStyle.filled(),
                ),
                message,
                nv.Text("Recent servers", type_scale=nv.TypeScale.TITLE_SMALL),
                nv.Text("build.example.com"),
            ],
        )


def build_root() -> nv.Widget:
    return ConnectForm()


def main(png: str = ""):
    app = nv.App(nv.Window(content=build_root, title="nv.Slot Message Demo", width=360, height=220))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
