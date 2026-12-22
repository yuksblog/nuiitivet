# Modifier

## Modifier

A modifier gives any widget a decoration, an input or a behaviour, with no
widget class written for it.

### Structure

The roles of a modifier, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    askers[the askers]
    widgets[the widgets]
    states[observable/]
    animation[the animated values]
    overlay[the overlay]
    rendering[the rendering]
    subgraph M[a modifier]
        mods[the core modifiers]
        chain["widgeting/<br>modifier.py"]
    end

    mods --> chain

    callers --> M
    askers <--> M
    M <--> widgets
    M --> states
    M --> animation
    M <--> overlay
    M --> rendering

    classDef endpoint fill:none
    class callers,askers,widgets,states,animation,overlay,rendering endpoint
```

| Box | Role |
| --- | --- |
| the core modifiers | the modifiers that give any widget a decoration, an input or a behaviour outside the subject of another page: `modifiers/` but the modules other pages home, such as `modifiers/background.py`, `modifiers/clickable.py` and `modifiers/popup.py` |
| `widgeting/modifier.py` | `Modifier`, the chain of elements that `\|` and `then()` build, each applied to what the one before returned |
| the callers | the code that applies a modifier or chains modifiers, such as the app's code, the design system's widgets and `menubar/bar.py` ([MATERIAL.md](MATERIAL.md), [MENU_BAR.md](MENU_BAR.md)) |
| the askers | the code, beside the overlay and the widgets, that asks a modifier's wrapper before it acts: whether its subtree is out of the Tab sequence, in `runtime/window.py`, `runtime/shortcut_dispatch.py` and `runtime/semantics_tree.py`, whether its subtree is shown, in `widgeting/shown.py`, which the wrapper tells when that changes, and whether a pop may go ahead, in `navigation/navigator.py` ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md), [NAVIGATION.md](NAVIGATION.md)) |
| the widgets | the widgets a modifier changes, or builds its wrapper on or from, among them the builder and `ModifierBox`, which hand a back action on to a modifier's wrapper: the base every widget shares, in `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py`, `widgeting/widget_binding.py`, `widgeting/widget_lifecycle.py`, `widgeting/widget_builder.py` and `widgeting/paint_reach.py`, `Box` and `ModifierBox` in `widgets/box.py`, the interaction region and its nodes in `widgets/interaction.py`, and `PassthroughPointerBox` in `modifiers/passthrough_pointer.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [BOX.md](BOX.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [HIT_TESTING.md](HIT_TESTING.md)) |
| `observable/` | the `State`s a modifier makes, writes or derives, and the clock it schedules its timers on: `observable/value.py`, `observable/computed.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the animated values | the animated value a transition's progress runs on: `animation/animatable.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the overlay | the entries a window shows above its content, where a popup shows its content, and which ask an entry's content before a dismissal: `overlay/overlay.py`, `overlay/overlay_position.py` and `overlay/overlay_handle.py` ([OVERLAY.md](OVERLAY.md)) |
| the rendering | the measure a wrapper sizes its child by, the mark that lets a frame skip its paint, the canvas layer it fades its child on, and the look and the drawing of a child at a transition's progress: `layout/measure.py`, `widgeting/paint_replay.py`, `rendering/skia/color.py` and `layout/child_transition.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [LAYOUT.md](LAYOUT.md)) |

### Rules

- `modifiers/` imports no design system's package.
- No package that `modifiers/` imports imports `modifiers/`, not even
  inside a function.
