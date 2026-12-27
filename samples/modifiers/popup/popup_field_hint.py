import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)

rules = nv.Card(
    nv.Column([nv.Text("At least 8 characters"), nv.Text("At least one number")], gap=4),
    padding=12,
)


def follow_focus(focused: bool, source: nv.FocusSource) -> None:
    is_open.value = focused


def build_root() -> nv.Widget:
    return nv.Column(
        [
            nv.TextField(label="Password", obscure_text=True, on_focus_change=follow_focus).modifier(
                nv.popup(rules, is_open=is_open, passthrough=True, offset=(0.0, 4.0))
            ),
            nv.Button("Sign up", on_click=lambda: print("Signed up")),
        ],
        gap=96,
        padding=24,
    )


def main(png: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="popup Modifier (field hint)", width=300, height=250))
    if png:
        # The render has no focus to follow.
        is_open.value = True
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
