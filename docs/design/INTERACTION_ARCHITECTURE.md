# Interaction Architecture

## Interaction Architecture

Input and focus carry what the user does with the pointer and the keys to
the widget it is meant for.

### Structure

The roles of input and focus, and who reaches whom.

```mermaid
flowchart LR
    window[the window]
    callers[the callers]
    widget[a widget]
    rest[the rest of the framework]
    subgraph I[input and focus]
        dispatch["runtime/<br>app_events.py"]
        capture["runtime/<br>pointer.py"]
        entry["widgeting/<br>widget_input.py"]
        nodes["widgets/<br>interaction.py"]
    end

    dispatch --> capture & entry & nodes
    entry --> capture
    nodes --> entry

    window <--> I
    callers <--> I
    I <--> widget
    I --> rest

    classDef endpoint fill:none
    class window,callers,widget,rest endpoint
```

| Box | Role |
| --- | --- |
| `runtime/app_events.py` | the window's pointer dispatch, which finds the widget each pointer event and file drop goes to, and the cursor over it |
| `runtime/pointer.py` | `PointerCaptureManager`, the record of which widget owns each pointer, one per window |
| `widgeting/widget_input.py` | `InputHubMixin`, every widget's pointer input: the pointer events and file drops it takes, and the pointer it captures |
| `widgets/interaction.py` | the nodes a widget takes its input and focus through, and `InteractionHostMixin`, which carries them |
| the window | the one holder of the focused `FocusNode`, through which every input event enters, found from a widget through its lookup: `runtime/window.py` and `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the callers | the code a widget's input comes from: the nodes and handlers it gives a widget, the focus it asks for and the hooks of a host and a scope it answers, such as `modifiers/clickable.py`, `runtime/semantics_tree.py` and a design system's widgets ([MODIFIER.md](MODIFIER.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [MATERIAL.md](MATERIAL.md)) |
| a widget | the parts a widget is built on, which take a repaint mark, cancel an unmounting widget's captures and say which widget a component builds: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py`, `widgeting/widget_builder.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the rest of the framework | the framework's other code that input and focus call, such as `observable/batching.py`, which holds back the derivations of an input handler's `State` writes, and `widgeting/callbacks.py`, which runs an app's handler ([OBSERVABLE.md](OBSERVABLE.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |

### Rules

- `widgets/interaction.py` imports nothing from `runtime/`.
- `backends/` and `_interaction/action.py` hand every input event to the
  window, never to `runtime/app_events.py` or a widget.
- `runtime/window.py` and `widgeting/widget_input.py` run a widget's
  handlers for each pointer event, file drop, key, text and focus change
  inside `batch()`.
- While a `FocusNode`'s owner is in a window, only `Window.request_focus`
  gives it the focus.
- Only `FocusNode._set_focused` writes `InteractionState.focused`.
- Only `runtime/window.py` and `runtime/app_events.py` write the window's
  `_last_hover_target`, `_last_hover_refusing`, `_last_hover_pos`,
  `_last_pointer_pos` and `_last_pointer_buttons`.
- No pointer capture outlives the mount of its widget.
- `runtime/app_events.py` shows a cursor only through
  `Window._apply_mouse_cursor`.
