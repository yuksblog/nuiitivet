# Dialogs

## Introduction

nuiitivet offers a robust dialog system built on top of the Overlay
architecture. While `BasicDialog` is the most common use case, the system is
flexible enough to display any widget as a modal dialog and supports
advanced architectural patterns like MVVM.

## Basic Usage

The most straightforward way to show a dialog is to create an `BasicDialog`
widget and pass it to `Overlay.of(self).dialog()`.

`dialog()` returns a handle. The dialog's buttons close it with
`handle.close(value)`. `await handle` returns the result.

Declare `handle` with its type before the line that assigns it. The lambdas
name `handle` before `dialog()` returns it. Without the declaration, mypy
reports `Cannot determine type`.

```python
import nuiitivet.material as nv
# samples/overlay/dialogs/basic_usage.py (Excerpt)

class BasicDialogDemo(nv.ComposableWidget):
    result_text: nv.State[str] = nv.State("Ready")

    async def _show_dialog(self):
        # No Overlay is nested above this screen, so this resolves to the window's.
        overlay = nv.Overlay.of(self)

        handle: nv.OverlayHandle[str]
        handle = overlay.dialog(
            nv.BasicDialog(
                title="CONFIRMATION",
                message="Do you want to proceed with this action?",
                actions=[
                    nv.Button("CANCEL", on_click=lambda: handle.close("Canceled"), style=nv.ButtonStyle.text()),
                    nv.Button("OK", on_click=lambda: handle.close("Confirmed"), style=nv.ButtonStyle.text()),
                ],
            )
        )

        # The result is an OverlayResult[T]
        result = await handle

        if result.value:
            self.result_text.value = f"Last Action: {result.value}"

    def build(self) -> nv.Widget:
        # User Interface building code...
        return nv.Container(
            alignment="center",
            child=nv.Column(
                gap=20,
                children=[
                    nv.Text(self.result_text),
                    nv.Button("Show Basic Dialog", on_click=self._show_dialog, style=nv.ButtonStyle.filled()),
                ],
            )
        )
```

![Basic Usage](../../assets/dialogs_basic_usage.png)

### Key Points

- `Overlay.of(self)`: Resolves the overlay to show in — the nearest nested
  one, otherwise the window's.
- `overlay.dialog(widget)`: Displays the widget as a modal dialog with a
  scrim.
- `handle.close(value)`: Closes this dialog. The `value` is wrapped in an
  `OverlayResult` and returned by `await handle`.

Close the dialog through its handle, not with `overlay.close(value)`. When a
tooltip is open on a dialog button, or a snackbar shows over the dialog,
`overlay.close(value)` closes that instead, and the dialog stays open.

## Custom Dialogs

You are not limited to `BasicDialog`. Any Widget can be shown in the
overlay. This is useful for custom forms, interactive tools, or specialized
prompts.

A dialog written as its own class has no handle to close. Inherit
`OverlayAware[T]`, and close the dialog with `self.overlay_handle.close(value)`.

```python
import nuiitivet.material as nv
# samples/overlay/dialogs/custom_dialog.py (Excerpt)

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
                        nv.Row(
                            gap=10,
                            children=[nv.Text("Count:"), nv.Text(self.counter.map(str))],
                        ),
                        nv.Button("Increment", on_click=self._increment, style=nv.ButtonStyle.filled()),
                        nv.Button("Close & Return Count", on_click=self._close, style=nv.ButtonStyle.outlined()),
                    ],
                ),
            ),
            width=300,
        )

# Usage in parent widget:
# result = await nv.Overlay.of(self).dialog(CounterDialog())
```

![Custom Dialog](../../assets/dialogs_custom_dialog.png)

### Notes

- `overlay_handle` is available from the moment the dialog is mounted.
  Accessing it before the widget has been shown raises `RuntimeError`.
- `OverlayAware` works with **all** overlay show APIs, including `show`,
  `dialog`, `side_sheet`, `bottom_sheet`, and `loading`, regardless of which
  axes were passed.
- Attempting to display the same `OverlayAware` widget instance while its
  previous handle is still active raises `RuntimeError`. Re-displaying after
  the previous handle has completed is allowed.

## Architecting Dialogs in MVVM

When building larger applications with patterns like MVVM
(Model-View-ViewModel), handling dialogs requires care regarding boundaries
and testing. To illustrate the differences, we will use the same "Operation
Complete" dialog in both coupled and decoupled patterns.

In both, the widget makes `nv.Overlay.proxy(self)` in its `__init__` and
passes it to the ViewModel's constructor. [Giving a ViewModel the overlay](../state-management/view_model.md#give-it-the-navigator-the-overlay-the-window-or-the-app)
covers why it is not `nv.Overlay.of(self)`, and what a call does once the
widget has left the tree.

### Coupled ViewModels

One approach is to have the ViewModel create Widgets directly. While simple
to implement, this couples your business logic to the UI framework.

**Direct Widget Creation Example:**

```python
import nuiitivet.material as nv
# samples/overlay/dialogs/view_model_direct.py (Excerpt)

class CoupledViewModel(nv.ViewModel):
    """
    This ViewModel knows about types like BasicDialog.
    It imports widgets which ties it to the UI layer.
    """
    
    def __init__(self, overlay: nv.OverlayProtocol):
        self._overlay = overlay
        self.status = nv.State("Ready")

    async def process_action(self):
        self.status.value = "Processing..."
        
        # Logic creates UI components directly
        handle: nv.OverlayHandle[bool]
        handle = self._overlay.dialog(
            nv.BasicDialog(
                title="Operation Complete",
                message="Process finished successfully.",
                icon="check_circle",
                actions=[nv.Button("OK", on_click=lambda: handle.close(True), style=nv.ButtonStyle.text())],
            )
        )

        await handle
        self.status.value = "Finished"

class DirectViewModelDemo(nv.ComposableWidget):
    def __init__(self):
        super().__init__()
        self.vm = CoupledViewModel(nv.Overlay.proxy(self))

    def build(self) -> nv.Widget:
        return nv.Button("Run Process", on_click=self.vm.process_action, style=nv.ButtonStyle.filled())
```

![Coupled ViewModel](../../assets/dialogs_view_model_direct.png)

### Decoupling with Intents

For those who prefer a stricter separation of concerns, nuiitivet supports
**Intents**. An Intent is a plain data class that describes *what* needs to
happen, not *how* it looks. The ViewModel emits an Intent, and the View (or
Overlay system) decides how to render it.

By using `BasicDialogIntent`, the ViewModel remains pure logic.

```python
# samples/overlay/dialogs/view_model_intent.py (Excerpt)

import nuiitivet.material as nv

class DecoupledViewModel(nv.ViewModel):
    """
    Pure logic. No Widget imports.
    Easier to test: we just assert that proper Intent was emitted.
    """
    
    def __init__(self, overlay: nv.OverlayProtocol):
        self._overlay = overlay
        self.status = nv.State("Ready")

    async def process_action(self):
        self.status.value = "Processing..."
        
        # We just create a data description of what we want
        intent = nv.BasicDialogIntent(
            title="Operation Complete",
            message="Process finished successfully.",
            icon="check_circle"
        )
        
        # Dispatch the intent. The system handles the UI.
        await self._overlay.dialog(intent)
        self.status.value = "Finished"

class IntentDemo(nv.ComposableWidget):
    def __init__(self):
        super().__init__()
        self.vm = DecoupledViewModel(nv.Overlay.proxy(self))
```

![Decoupled Intent](../../assets/dialogs_view_model_intent.png)

[Testing a ViewModel](../testing/view_models.md) tests such a ViewModel with a fake overlay that answers
the dialog.

## Custom Intents

The same principle applies to custom UI. You can define your own Intent
classes and register them to render specific Widgets, keeping your
ViewModels free of UI dependencies.

Below, we show how to implement the same "Counter Card" logic using Intents.

1. **Define the Intent**: A simple data class.

   ```python
   # samples/overlay/dialogs/custom_intent.py (Excerpt)

   @dataclass(frozen=True)
   class CounterIntent:
       initial_value: int = 0
   ```

2. **Map Intent to Dialog**: Register the connection between the Intent data
   and its Widget on the window's overlay.

   ```python
   def create_counter_dialog(intent: CounterIntent) -> nv.Widget:
       # This function knows about Widgets, but ViewModel doesn't. The dialog
       # is OverlayAware, so it closes itself through its own handle.
       return CustomDialogContent(initial=intent.initial_value)

   def build_overlay() -> nv.Overlay:
       return nv.Overlay(intents={CounterIntent: create_counter_dialog})

   app = nv.App(
       nv.Window(
           content=HomeView,
           overlay=build_overlay,
       ),
   )
   ```

3. **Use in ViewModel**:

   ```python
   class MyViewModel(nv.ViewModel):
       def __init__(self, overlay: nv.OverlayProtocol):
           self._overlay = overlay
           self.message = nv.State("No result yet")

       async def open_counter(self):
           # Pure logic, using our custom intent
           result = await self._overlay.dialog(CounterIntent(initial_value=5))
           
           if result.value is not None:
              self.message.value = f"Final Count: {result.value}"
   ```

![Custom Intent](../../assets/dialogs_custom_intent.png)

## Filling the window

A filter dialog shows a list of filters, a before preview and an after
preview, so it needs the whole window. The ViewModel still awaits the chosen
filter, as with any dialog.

1. **Size the dialog with weights.** `width="wt"` and `height="wt"` make the
   dialog fill the window.

   ```python
   # samples/overlay/dialogs/window_filling.py (Excerpt)

   class FilterDialog(nv.ComposableWidget, nv.OverlayAware[str]):
       def __init__(self, current: str) -> None:
           super().__init__(width="wt", height="wt")
           self.chosen = nv.State(current)
   ```

2. **Map an intent to it.** `FilterIntent` maps to `FilterDialog` on the
   window's overlay, as in [Custom Intents](#custom-intents).

3. **Show it with no scrim and its own transition.** `backdrop=False` leaves
   out the scrim. Nothing shows behind this dialog to dim. Without
   `transition=`, the dialog scales in from the centre of the window.
   `nv.MaterialTransitions.dialog()` builds one that slides up instead.

   ```python
   SLIDE_UP = nv.MaterialTransitions.dialog(
       enter=nv.FadeIn() | nv.SlideInVertically(initial_offset_y=50.0),
       exit_=nv.FadeOut() | nv.SlideOutVertically(target_offset_y=50.0),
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
   ```

   A hot reload keeps the dialog open, still with no scrim and the same
   transition.

![Window-Filling Dialog](../../assets/dialogs_window_filling.png)
