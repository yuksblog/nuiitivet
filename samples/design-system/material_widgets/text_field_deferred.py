"""Material Widgets - a TextField that hands its text over once the user is done.

The device owns the exposure, rounds what it is given, and drifts on its own
every few seconds. The field shows the device's value and edits a draft that
the drift does not replace. Enter, or leaving the field, calls ``on_commit``;
the field then shows what the device applied. Escape drops the draft.
"""

from __future__ import annotations

import asyncio

import nuiitivet.material as nv


class Device:
    """Owns the value and applies what it is given rounded to a multiple of 10."""

    def __init__(self) -> None:
        self.exposure = nv.State(100)

    def apply_exposure(self, text: str) -> None:
        try:
            self.exposure.value = round(int(text) / 10) * 10
        except ValueError:
            pass  # rejected: the value stays as it was

    async def drift(self) -> None:
        while True:
            await asyncio.sleep(3)
            self.exposure.value += 10


def build_root() -> nv.Widget:
    device = Device()
    return nv.Column(
        [
            nv.Text(device.exposure.map(lambda v: f"device: {v}"), key="device"),
            nv.TextField.deferred(
                device.exposure.map(str),
                on_commit=device.apply_exposure,
                label="Exposure",
                width=200,
                key="exposure",
            ),
        ],
        gap=8,
        padding=16,
    ).modifier(nv.on_mount(device.drift))


def main(png_path: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="TextField.deferred", width=400, height=200))
    if png_path:
        app.render_to_png(png_path)
    else:
        app.run()


if __name__ == "__main__":
    main()
