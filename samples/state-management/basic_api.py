"""Basic API: a volume control whose slider, buttons and player share one State.

Drag the slider, press Mute or Louder, and watch the console: the player
follows the volume the slider shows.
"""

import nuiitivet.material as nv


class VolumePanel(nv.ComposableWidget):
    """A slider between a Mute and a Louder button; the player follows the volume."""

    def __init__(self) -> None:
        super().__init__()
        self.volume = nv.State(0.5)
        self.volume.subscribe(self._apply_volume)
        self._apply_volume(self.volume.value)  # the value now

    def _apply_volume(self, volume: float) -> None:
        print(f"player volume: {volume:.2f}")  # stand-in for setting the player's volume

    def _louder(self) -> None:
        self.volume.value = min(1.0, self.volume.value + 0.1)

    def build(self) -> nv.Widget:
        return nv.Row(
            width=360,
            cross_alignment="center",
            children=[
                nv.IconButton("volume_off", on_click=lambda: self.volume.set(0.0)),
                nv.HorizontalSlider(self.volume),
                nv.IconButton("volume_up", on_click=self._louder),
            ],
        )


def build_root() -> nv.Widget:
    return nv.Box(padding=24, child=VolumePanel())


def main() -> None:
    app = nv.App(nv.Window(content=build_root))
    app.run()


if __name__ == "__main__":
    main()
