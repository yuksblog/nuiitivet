import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)


def show() -> None:
    is_open.value = True


def close() -> None:
    is_open.value = False


def _menu() -> nv.Widget:
    return nv.Menu(
        items=[
            nv.MenuItem("New", on_click=close),
            nv.MenuItem("Open...", on_click=close),
            nv.MenuDivider(),
            nv.MenuItem("Save", leading_icon="save", on_click=close),
        ],
    )


def build_root() -> nv.Widget:
    button = nv.Button("File", on_click=show).modifier(nv.popup(_menu(), is_open=is_open))
    return nv.Column(children=[button], padding=16, cross_alignment="start")


def main(png: str = "") -> None:
    if png:
        # For screenshot: place menu directly in layout (overlay not captured by render_to_png)
        app = nv.App(
            nv.Window(
                content=nv.Column(
                    children=[nv.Button("File"), _menu()],
                    gap=4,
                    padding=16,
                    cross_alignment="start",
                ),
                title="popup Modifier (menu)",
                width=400,
                height=300,
            )
        )
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app = nv.App(
        nv.Window(
            content=build_root,
            title="popup Modifier (menu)",
            width=400,
            height=300,
        )
    )
    app.run()


if __name__ == "__main__":
    main()
