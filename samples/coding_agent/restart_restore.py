"""Restart demo: a page number and a dialog that come back after a restart.

Run under the dev runner::

    python -m nuiitivet.dev run samples/coding_agent/restart_restore.py

Press "next page" twice and "open details". Then, from another terminal::

    python -m nuiitivet.dev snapshot    # write the screen's state
    python -m nuiitivet.dev restart     # a new process shows page 2 and the dialog

"load" sets ``loading`` and waits five seconds. A snapshot taken while it
waits keeps ``loading`` as it was before the press, and names the handler.
"""

import asyncio
from dataclasses import dataclass

import nuiitivet.material as nv


@dataclass(frozen=True)
class DetailsIntent:
    item: str


class Home(nv.ComposableWidget):
    """A page counter, a dialog shown from an intent, and a slow load."""

    def __init__(self) -> None:
        super().__init__()
        self.page = nv.State(0)
        self.loading = nv.State(False)

    def _open(self) -> None:
        nv.Overlay.of(self).dialog(DetailsIntent("b"))

    async def _load(self) -> None:
        self.loading.value = True
        await asyncio.sleep(5)
        self.loading.value = False

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=24,
            gap=12,
            children=[
                nv.Text(self.page.map(lambda p: f"page {p}")),
                nv.Text(self.loading.map(lambda busy: "loading..." if busy else "idle")),
                nv.Button("next page", on_click=lambda: self.page.set(self.page.value + 1)),
                nv.Button("open details", on_click=self._open),
                nv.Button("load", on_click=self._load),
            ],
        )


def build_overlay() -> nv.Overlay:
    return nv.Overlay(intents={DetailsIntent: lambda i: nv.Text(f"details of {i.item}", padding=24)})


def main(png: str = "") -> None:
    app = nv.App(nv.Window(content=Home, overlay=build_overlay, title="Restart", width=360, height=320))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
