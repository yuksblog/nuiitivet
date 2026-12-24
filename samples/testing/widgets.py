"""Testing a widget

Demonstrates:
- A widget that shows a State the app passes in
- A widget that writes the app's badge from a method subscribed in __init__

tests/testing/test_guide_widgets.py mounts ActiveDownloads with mount().
"""

import nuiitivet.material as nv


class ActiveDownloads(nv.ComposableWidget):
    """A download manager's status line: how many downloads run, also on the app's badge."""

    def __init__(self, active: nv.State[int]) -> None:
        super().__init__()
        self.active = active
        active.subscribe(self._show_on_badge)

    def on_mount(self) -> None:
        super().on_mount()
        self._show_on_badge(self.active.value)  # the count it starts with

    def _show_on_badge(self, count: int) -> None:
        nv.App.of(self).badge.value = count or None

    def build(self) -> nv.Widget:
        return nv.Text(
            self.active.map(lambda count: f"{count} downloading" if count else "No downloads"),
            key="downloads",
        )


active = nv.State(3)


def build_root() -> nv.Widget:
    return nv.Column(
        padding=24,
        gap=12,
        children=[
            ActiveDownloads(active),
            nv.Row(
                gap=8,
                children=[
                    nv.Button(
                        "Start a download",
                        on_click=lambda: active.set(active.value + 1),
                        style=nv.ButtonStyle.filled(),
                        key="start",
                    ),
                    nv.Button(
                        "Finish all",
                        on_click=lambda: active.set(0),
                        style=nv.ButtonStyle.outlined(),
                        key="finish-all",
                    ),
                ],
            ),
        ],
    )


def main() -> None:
    nv.App(nv.Window(content=build_root, width=420, height=200, title="Testing a widget")).run()


if __name__ == "__main__":
    main()
