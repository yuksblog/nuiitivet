# UI Scale

The UI scale is how large the app draws: the number of device pixels one
logical pixel covers. Sizes in your code, such as `width=800` and
`padding=24`, are logical pixels. By default the scale follows the OS: `1.5`
on a Windows display scaled to 150%, `2.0` on a Retina display. Set your own
when the OS scale does not suit the app, for example to show camera images
pixel for pixel.

The runnable demo is at [`samples/window/ui_scale.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/ui_scale.py).

## Fix the scale when the app starts

Pass `ui_scale` to the `App`. With `1.0`, an image of 640 by 480 pixels
covers 640 by 480 pixels of the screen, at any OS display scaling.

```python
app = nv.App(nv.Window(content=build_root, width=800, height=600), ui_scale=1.0)
app.run()
```

The window opens at 800 by 600 device pixels. On a Retina display, `1.0`
draws the app at half the size of the other apps.

## Change the scale while the app runs

Write `ui_scale.value` from a settings screen. Each button below sets one
scale; `None` follows the OS again.

```python
class Settings(nv.ComposableWidget):
    def _set_scale(self, scale: Optional[float]) -> None:
        nv.App.of(self).ui_scale.value = scale

    def build(self) -> nv.Widget:
        return nv.Row(
            children=[
                nv.Button("System", on_click=lambda: self._set_scale(None)),
                nv.Button("100%", on_click=lambda: self._set_scale(1.0)),
                nv.Button("125%", on_click=lambda: self._set_scale(1.25)),
            ],
            gap=8,
        )
```

Press a button, and every open window redraws at the new scale. The window
keeps its size on screen, and the content inside it grows or shrinks.
