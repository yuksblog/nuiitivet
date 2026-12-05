import nuiitivet.material as nv


def delete() -> None:
    print("Deleted")  # stand-in for deleting the selection


def build_root() -> nv.Widget:
    button = nv.IconButton("delete", on_click=delete).modifier(nv.tooltip(nv.Tooltip("Delete")))
    return nv.Column(children=[nv.Container(height=20), button], padding=24)


def main(png: str = "") -> None:
    if png:
        # For screenshot: place Tooltip widget directly above anchor (overlay not captured by render_to_png)
        app = nv.App(
            nv.Window(
                content=nv.Column(
                    children=[nv.Tooltip("Delete"), nv.IconButton("delete")],
                    gap=4,
                    padding=24,
                    cross_alignment="center",
                ),
                title="tooltip Modifier",
                width=400,
            ),
        )
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app = nv.App(nv.Window(content=build_root, title="tooltip Modifier", width=400, height=200))
    app.run()


if __name__ == "__main__":
    main()
