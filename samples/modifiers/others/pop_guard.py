import nuiitivet.material as nv


class HomeScreen(nv.ComposableWidget):
    def build(self) -> nv.Widget:
        return nv.Container(
            padding=24,
            child=nv.Column(
                children=[
                    nv.Text("Open the editor, change the text, then press Esc or Back."),
                    nv.Button(
                        "Open editor",
                        on_click=lambda: nv.Navigator.of(self).push(EditScreen()),
                        style=nv.ButtonStyle.filled(),
                    ),
                ],
                gap=14,
                cross_alignment="start",
            ),
        )


class EditScreen(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.saved = nv.State("Hello")
        self.text = nv.State("Hello")
        self.unchanged = nv.combine(self.text, self.saved).compute(lambda text, saved: text == saved)

    def _ask_to_discard(self) -> None:
        handle: nv.OverlayHandle[None]
        handle = nv.Overlay.of(self).dialog(
            nv.BasicDialog(
                "Discard changes?",
                "You have unsaved changes.",
                actions=[
                    nv.Button("Cancel", on_click=lambda: handle.close(), style=nv.ButtonStyle.text()),
                    nv.Button("Discard", on_click=lambda: self._discard(handle), style=nv.ButtonStyle.filled()),
                ],
            ),
            dismiss_on_outside_tap=False,
        )

    def _discard(self, handle: nv.OverlayHandle[None]) -> None:
        handle.close()
        nv.Navigator.of(self).pop(force=True)

    def _save(self) -> None:
        self.saved.value = self.text.value

    def build(self) -> nv.Widget:
        return nv.Container(
            padding=24,
            child=nv.Column(
                children=[
                    nv.Text("Esc and Back ask first while the text is unsaved."),
                    nv.TextField(self.text, width=420, padding=10),
                    nv.Row(
                        children=[
                            nv.Button(
                                "Back",
                                on_click=lambda: nv.Navigator.of(self).pop(),
                                style=nv.ButtonStyle.text(),
                            ),
                            nv.Button("Save", on_click=self._save, style=nv.ButtonStyle.filled()),
                        ],
                        gap=10,
                    ),
                ],
                gap=14,
                cross_alignment="start",
            ),
        ).modifier(nv.pop_guard(self.unchanged, on_pop_blocked=self._ask_to_discard))


def build_root() -> nv.Widget:
    # Starts on the editor, with the home screen below it to go back to.
    return nv.Navigator.routes([HomeScreen(), EditScreen()])


def main(png: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, width=480, height=220, title="pop_guard Modifier"))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
