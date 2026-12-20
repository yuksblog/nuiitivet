# Hit Testing

## Hit Testing

Hit participation lets the code above a subtree decide whether a point
reaches the subtree's widgets and whether the wrapper's own rect takes the
point.

### Structure

The roles of hit participation, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    shortcuts[the shortcut dispatch]
    widget[a widget]
    subgraph H[hit participation]
        postures[the postures]
    end

    callers --> H
    shortcuts --> H
    H --> widget

    classDef endpoint fill:none
    class callers,shortcuts,widget endpoint
```

| Box | Role |
| --- | --- |
| the postures | the wrappers that fix, while their condition holds, whether a point descends into the subtree they wrap and whether the wrapper's own rect takes it: `widgeting/hit_participation.py`, `modifiers/passthrough_pointer.py`, `modifiers/defer_pointer.py`, `modifiers/block_pointer.py` and `modifiers/absorb_pointer.py` |
| the callers | the code that wraps a subtree in a posture, such as the app's code, `modifiers/visible.py` and `overlay/overlay.py` ([MODIFIER.md](MODIFIER.md), [OVERLAY.md](OVERLAY.md)) |
| the shortcut dispatch | the test of whether a shortcut's widget is in the foreground: `runtime/shortcut_dispatch.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| a widget | the parts a widget is built on: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py`, `widgeting/widget_binding.py`, and `widgeting/widget_builder.py` for a widget with a `build()` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- `nuiitivet/__init__.py` and `nuiitivet/material/__init__.py` export
  neither `HitParticipationBox` nor a posture's box or modifier class.
- A wrapper that lets every point through its subtree is a
  `HitParticipationBox` with both axes off.
- The shortcut dispatch tells a subtree no point reaches only by
  `HitParticipationBox.is_inert`.
