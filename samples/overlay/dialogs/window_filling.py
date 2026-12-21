"""
Window-Filling Dialog

A filter dialog that needs the whole window: a list of filters beside a
before and an after preview. A ViewModel shows it from an intent, awaits the
chosen filter, and picks its own transition with no scrim.
"""

from dataclasses import dataclass

import nuiitivet.material as nv

FILTERS = ["None", "Warm", "Cool", "Mono"]

SLIDE_UP = nv.MaterialTransitions.dialog(
    enter=nv.FadeIn() | nv.SlideInVertically(initial_offset_y=50.0),
    exit_=nv.FadeOut() | nv.SlideOutVertically(target_offset_y=50.0),
)


@dataclass(frozen=True)
class FilterIntent:
    current: str


def _preview(text: str | nv.State[str]) -> nv.Widget:
    return nv.Box(
        child=nv.Text(text),
        width="wt",
        height="wt",
        background_color=nv.ColorRole.SURFACE_CONTAINER_HIGH,
        corner_radius=12,
    )


class FilterDialog(nv.ComposableWidget, nv.OverlayAware[str]):
    def __init__(self, current: str) -> None:
        super().__init__(width="wt", height="wt")
        self.chosen = nv.State(current)

    def _pick(self, name: str) -> None:
        self.chosen.value = name

    def build(self) -> nv.Widget:
        top_bar = nv.Row(
            [
                nv.IconButton("close", on_click=lambda: self.overlay_handle.close(None)),
                nv.Text("Filter", width="wt"),
                nv.Button(
                    "Apply",
                    on_click=lambda: self.overlay_handle.close(self.chosen.value),
                    style=nv.ButtonStyle.text(),
                ),
            ],
            width="wt",
            padding=(8, 8, 16, 8),
            gap=8,
            cross_alignment="center",
        )
        filters = nv.Column(
            [
                nv.Button(name, on_click=lambda name=name: self._pick(name), style=nv.ButtonStyle.text())
                for name in FILTERS
            ],
            width=120,
            gap=4,
        )
        previews = nv.Row(
            [_preview("Before"), _preview(self.chosen.map(lambda name: f"After: {name}"))],
            width="wt",
            height="wt",
            gap=16,
        )
        return nv.Box(
            child=nv.Column(
                [top_bar, nv.Row([filters, previews], width="wt", height="wt", padding=16, gap=16)],
                width="wt",
                height="wt",
            ),
            width="wt",
            height="wt",
            background_color=nv.ColorRole.SURFACE,
        )


class PhotoViewModel(nv.ViewModel):
    def __init__(self, overlay: nv.OverlayProtocol) -> None:
        self._overlay = overlay
        self.filter = nv.State("None")

    async def choose_filter(self) -> None:
        result = await self._overlay.dialog(
            FilterIntent(self.filter.value),
            backdrop=False,
            transition=SLIDE_UP,
        )
        if result.value is not None:
            self.filter.value = result.value


class PhotoScreen(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__(width="wt", height="wt")
        self.vm = PhotoViewModel(nv.Overlay.proxy(self))

    def build(self) -> nv.Widget:
        return nv.Container(
            alignment="center",
            width="wt",
            height="wt",
            child=nv.Column(
                [
                    nv.Text(self.vm.filter.map(lambda name: f"Filter: {name}")),
                    nv.Button("Choose filter", on_click=self.vm.choose_filter, style=nv.ButtonStyle.filled()),
                ],
                gap=20,
                cross_alignment="center",
            ),
        )


def build_overlay() -> nv.Overlay:
    return nv.Overlay(intents={FilterIntent: lambda intent: FilterDialog(intent.current)})


def build_root() -> nv.Widget:
    return PhotoScreen()


def main(png_path: str = "") -> None:
    if png_path:
        app = nv.App(nv.Window(content=lambda: FilterDialog("Warm"), width=640, height=400))
        app.render_to_png(png_path)
        return

    app = nv.App(
        nv.Window(
            content=build_root,
            overlay=build_overlay,
            title="Window-Filling Dialog",
            width=640,
            height=400,
        )
    )
    app.run()


if __name__ == "__main__":
    main()
