# Basic API

A `State` holds a value the screen shows. Pass it to a widget, and the widget
shows each value you write.

## Keep the screen in step with a value

A volume control has a slider, a Mute button at its left end and a Louder
button at its right. The player must play at the volume the slider shows.
Without a `State`, a drag, a press of Mute and a press of Louder would each
have to move the handle and tell the player.

One `State` holds the volume. The slider shows it. The buttons write it. A
method subscribed to it sets the player's volume. The sample is
`samples/state-management/basic_api.py`.

The diagram follows one press of Mute:

```mermaid
sequenceDiagram
    actor you as You
    participant mute as Mute button
    participant volume as volume (State)
    participant slider as HorizontalSlider
    participant panel as VolumePanel
    you->>mute: press Mute
    mute->>volume: set(0.0)
    volume->>slider: 0.0
    Note over slider: the handle moves to the left end
    volume->>panel: _apply_volume(0.0)
    Note over panel: sets the player's volume
```

### 1. Show the value in a widget

Create the `State` in the widget's `__init__`, with the value the screen
starts from. Pass it to the slider:

```python
import nuiitivet.material as nv


class VolumePanel(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.volume = nv.State(0.5)

    def build(self) -> nv.Widget:
        return nv.HorizontalSlider(self.volume)
```

Drag the handle, and `self.volume.value` follows it.

### 2. Write a new value

Assign to `.value` to write. The Louder button raises the volume by a tenth:

```python
    def _louder(self) -> None:
        self.volume.value = min(1.0, self.volume.value + 0.1)
```

In a lambda, write with `set()`, as the Mute button does. The two buttons go
on either side of the slider:

```python
nv.IconButton("volume_off", on_click=lambda: self.volume.set(0.0)),
nv.HorizontalSlider(self.volume),
nv.IconButton("volume_up", on_click=self._louder),
```

### 3. Run your code when the value changes

The player is not a widget, so it cannot take the `State`. Subscribe a method
of the widget in `__init__`, and set the player's volume in it:

```python
    def __init__(self) -> None:
        super().__init__()
        self.volume = nv.State(0.5)
        self.volume.subscribe(self._apply_volume)
        self._apply_volume(self.volume.value)  # the value now

    def _apply_volume(self, volume: float) -> None:
        print(f"player volume: {volume:.2f}")  # stand-in for setting the player's volume
```

The last line of `__init__` hands the player the value the `State` holds
now. Without it, the player keeps its own volume until the volume first
changes.

Press Mute twice, and the player is set once: the second press writes the
value the `State` already holds.

You keep nothing that `subscribe()` returns: once the panel leaves the
screen, the method is no longer called. A lambda keeps being called after the
panel leaves the screen. Subscribe one in `on_mount`, and pass what
`subscribe()` returns to `self.bind()`.

---

## Next Steps

- [Operators](operators.md)
- [State Management Overview](index.md)
