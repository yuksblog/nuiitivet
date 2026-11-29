"""Material Widgets - a slider that hands its value over once the user lets go.

The device owns the exposure, rounds what it is given to a multiple of 10, and
drifts on its own every few seconds. The slider shows the device's value and
drags a draft that the drift does not move. Releasing calls ``on_commit``; the
slider then shows what the device applied.
"""

from __future__ import annotations

import asyncio

import nuiitivet.material as nv


class Device:
    """Owns the value and applies what it is given rounded to a multiple of 10."""

    def __init__(self) -> None:
        self.exposure = nv.State(50.0)

    def apply_exposure(self, value: float) -> None:
        self.exposure.value = round(value / 10) * 10

    async def drift(self) -> None:
        while True:
            await asyncio.sleep(3)
            self.exposure.value = (self.exposure.value + 10) % 110


def build_root() -> nv.Widget:
    device = Device()
    draft = nv.State(device.exposure.value)
    return nv.Column(
        [
            nv.Text(device.exposure.map(lambda v: f"device: {v:.0f}"), key="device"),
            nv.Text(draft.map(lambda v: f"draft: {v:.0f}"), key="draft"),
            nv.HorizontalSlider.deferred(
                device.exposure.map(float),
                on_commit=device.apply_exposure,
                on_change=draft.set,
                min_value=0.0,
                max_value=100.0,
                width=300,
                key="exposure",
            ),
        ],
        gap=8,
        padding=16,
    ).modifier(nv.on_mount(device.drift))


def main(png_path: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="HorizontalSlider.deferred", width=400, height=200))
    if png_path:
        app.render_to_png(png_path)
    else:
        app.run()


if __name__ == "__main__":
    main()
