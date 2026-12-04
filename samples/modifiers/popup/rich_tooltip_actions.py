import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)


def show() -> None:
    is_open.value = True


def close() -> None:
    is_open.value = False


tip = nv.RichTooltip(
    "Autosave keeps a copy of the file every five minutes.",
    subhead="Autosave",
    action_label="Got it",
    on_action_click=close,
)

info = nv.IconButton("info", on_click=show, key="info").modifier(
    nv.popup(
        tip,
        is_open=is_open,
        target_anchor="top-center",
        content_anchor="bottom-center",
        offset=(0.0, -4.0),
    )
)


def build_root() -> nv.Widget:
    return nv.Column(children=[nv.Container(height=140), info], padding=24, cross_alignment="center")


def main(png: str = "") -> None:
    if png:
        # For screenshot: place the RichTooltip directly above the anchor (overlay not captured by render_to_png)
        _tip = nv.RichTooltip(
            "Autosave keeps a copy of the file every five minutes.",
            subhead="Autosave",
            action_label="Got it",
        )
        app = nv.App(
            nv.Window(
                content=nv.Column(
                    children=[_tip, nv.IconButton("info")],
                    gap=4,
                    padding=24,
                    cross_alignment="center",
                ),
                title="Rich tooltip with actions",
                width=400,
            ),
        )
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app = nv.App(nv.Window(content=build_root, title="Rich tooltip with actions", width=400, height=260))
    app.run()


if __name__ == "__main__":
    main()
