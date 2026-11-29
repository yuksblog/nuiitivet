import nuiitivet.material as nv


def build_root() -> nv.Widget:
    widget = nv.Card(
        width=150,
        height=150,
        padding=10,
        child=nv.Card(  # larger than the parent
            width=200,
            height=200,
            child=nv.Text("Overflow Content"),
        ),
        style=nv.CardStyle.outlined(),
    )

    # Center it so we can see the overflow clearly
    root = nv.Container(padding=100, child=widget)
    return root


def main(png: str = ""):
    app = nv.App(nv.Window(content=build_root, title="Default Overflow", width=400))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
