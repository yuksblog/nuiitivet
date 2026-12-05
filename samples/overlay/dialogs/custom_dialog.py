"""
Custom Dialog Usage

Shows how to display any Widget as a modal dialog, and how the dialog closes
itself through the handle OverlayAware gives it.
"""

import nuiitivet.material as nv


class CounterDialog(nv.ComposableWidget, nv.OverlayAware[int]):
    """A custom dialog that returns its count when closed."""

    def __init__(self) -> None:
        super().__init__()
        self.counter = nv.State(0)

    def _increment(self) -> None:
        self.counter.value += 1

    def _close(self) -> None:
        self.overlay_handle.close(self.counter.value)

    def build(self) -> nv.Widget:
        return nv.Card(
            child=nv.Container(
                padding=24,
                child=nv.Column(
                    gap=16,
                    children=[
                        nv.Text("Custom Interactive Dialog"),
                        nv.Text("You can maintain state within the dialog."),
                        nv.Row(
                            gap=10,
                            children=[
                                nv.Text("Count:"),
                                nv.Text(self.counter.map(str)),
                            ],
                        ),
                        nv.Button("Increment", on_click=self._increment, style=nv.ButtonStyle.filled()),
                        nv.Spacer(height=8),
                        nv.Button("Close & Return Count", on_click=self._close, style=nv.ButtonStyle.outlined()),
                    ],
                ),
            ),
            width=300,
        )


class CustomDialogDemo(nv.ComposableWidget):
    last_count: nv.State[str] = nv.State("No count yet")

    async def _show_custom_dialog(self) -> None:
        result = await nv.Overlay.of(self).dialog(CounterDialog())

        if result.value is not None:
            self.last_count.value = f"Final Count: {result.value}"

    def build(self) -> nv.Widget:
        return nv.Container(
            alignment="center",
            child=nv.Column(
                gap=20,
                children=[
                    nv.Text(self.last_count),
                    nv.Button(
                        "Open Custom Dialog",
                        on_click=self._show_custom_dialog,
                        style=nv.ButtonStyle.filled()),
                ],
            ),
        )


def main(png_path: str = "") -> None:
    if png_path:
        # Screenshot: the dialog rendered as plain content, with no overlay to close it.
        content = CounterDialog()
        content.counter.value = 5
        app = nv.App(nv.Window(content=nv.Container(alignment="center", child=content), width=400, height=300))
        app.render_to_png(png_path)
        return

    app = nv.App(nv.Window(content=CustomDialogDemo, width=400, height=300))
    app.run()


if __name__ == "__main__":
    main()
