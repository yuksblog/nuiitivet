# Overlay

## Overlay

An overlay shows a widget above the window's content until it is closed. It
tells the code that showed the widget how it ended.

### Structure

The roles of the overlay, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    dsoverlay[the design system's overlay]
    window[the window]
    dev[the dev tools]
    rest[the rest of the framework]
    subgraph O[the overlay]
        entries[the entries]
        handles[the handles]
        standin[the stand-in]
        placement[the placement]
    end

    entries <--> handles & standin & placement

    callers --> O
    dsoverlay --> O
    window --> O
    dev --> O
    O <--> rest

    classDef endpoint fill:none
    class callers,dsoverlay,window,dev,rest endpoint
```

| Box | Role |
| --- | --- |
| the entries | the entries one window shows above its content, one for each widget shown, each with its layer, its input and how it ended: `overlay/overlay.py` and `overlay/overlay_entry.py` |
| the handles | the handle of a shown widget, which closes it and tells how it ended, held by the code that showed it or by the widget itself: `overlay/overlay_handle.py` and `overlay/overlay_aware.py` |
| the stand-in | the overlay a ViewModel holds with no widget in hand, resolved again at each call: `overlay/proxy.py` |
| the placement | where a shown widget sits, kept off the widgets marked as obstacles where its position asks: `overlay/overlay_position.py` and `overlay/obstacles.py` |
| the callers | the code that shows a widget on the overlay, closes one or marks a widget as an obstacle, such as the app's code, `modifiers/popup.py` and `menubar/bar.py` ([MODIFIER.md](MODIFIER.md), [MENU_BAR.md](MENU_BAR.md)) |
| the design system's overlay | the `Overlay` subclass a design system adds, with its show methods, its composer and its intents ([MATERIAL.md](MATERIAL.md)) |
| the window | the window's input routing, which asks the overlay what a key, a focus move or a back action reaches, and has it take the back action: `runtime/window.py` and `runtime/shortcut_dispatch.py` ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the dev tools | the code that reads what the overlay shows, or carries its entries across a reload or a restart: `testing/harness.py`, `_interaction/perception.py`, `dev/overlay_snapshot.py` and `dev/restart.py` ([TESTING.md](TESTING.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the rest of the framework | the framework's other code that the overlay calls, or that registers with it, such as `layout/stack.py`, `transition/stack.py` and `widgeting/pop_guard.py` ([NAVIGATION.md](NAVIGATION.md), [LAYOUT.md](LAYOUT.md), [ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [APP_WINDOW.md](APP_WINDOW.md), [BOX.md](BOX.md), [HIT_TESTING.md](HIT_TESTING.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [OBSERVABLE.md](OBSERVABLE.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [MODIFIER.md](MODIFIER.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Rules

- `overlay/` imports no design system's package and nothing from
  `navigation/`.
- Every path that takes an entry out of `Overlay._entry_to_layer` settles
  the entry's outcome in the same call, unless the entry is in
  `_carried_entries`.
- `Overlay._carried_entries` holds its entries weakly.
- `overlay/obstacles.py` holds every widget weakly: the keys of `_MARKS`,
  the overlays and the obstacles of `_REGISTRY`, and the widget and the
  overlay of each mark.
- A method an `Overlay` subclass adds to show a modal entry from an intent
  records the entry with `_record_for_restore`.
- Outside the app's code, the handle of an entry recorded with
  `_record_for_restore` is held only in the entry's `_ShowRecord` and in
  its content's `_overlay_handle`.
