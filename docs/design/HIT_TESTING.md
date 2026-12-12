# Hit Testing

## The Hit Test

The hit test finds the widget under a point. The code above a subtree can
change which of its widgets take that point.

### Structure

#### A subtree is given a posture

A posture, from the code that picks it to the box that wraps the subtree.

```mermaid
flowchart LR
    code[the app's code]
    users[the pass-through users]
    overlay["overlay/<br>overlay.py"]
    postures[the other posture modifiers]
    passthrough["modifiers/<br>passthrough_pointer.py"]
    hitpart["widgeting/<br>hit_participation.py"]

    code -- "gives a subtree a posture" --> postures & passthrough
    users -- "let a point through a subtree" --> passthrough
    overlay -- "wraps its backdrop and its blocking layer" --> hitpart

    classDef endpoint fill:none
    class code,users,overlay endpoint
```

#### A box turns on and off

A box's condition, from its `State` to the box and to the code that asks
whether its subtree takes a point.

```mermaid
flowchart LR
    hitpart["widgeting/<br>hit_participation.py"]
    base[the widget base]
    observable[observable/]
    shortcuts["runtime/<br>shortcut_dispatch.py"]

    hitpart -- "reads the condition at its construction" --> observable
    hitpart -- "follows the condition while mounted" --> base
    base -- "subscribes to the condition" --> observable
    observable -- "each new value" --> base
    base -- "delivers each new value of the condition" --> hitpart
    hitpart -- "asks for a frame when it turns on or off" --> base
    shortcuts -- "asks whether no widget of the subtree takes a point" --> hitpart

    classDef endpoint fill:none
    class base,observable,shortcuts endpoint
```

#### A point is resolved

A point, from the code that asks for the widget under it to the widget that
takes it.

```mermaid
flowchart LR
    askers[the askers]
    base[the widget base]
    surfaces[the input widgets]
    boxw["widgets/<br>box.py"]
    narrowing[the narrowing containers]
    hitpart["widgeting/<br>hit_participation.py"]

    askers -- "ask the root for the widget under a point" --> base
    base -- "asks a child for the widget under the point" --> narrowing & boxw & hitpart
    base -- "asks whether a widget's own rect takes the point" --> surfaces & boxw
    narrowing & boxw -- "resolve the point among the children they show" --> base
    hitpart -- "resolves the point by its posture" --> base

    classDef endpoint fill:none
    class askers,base,surfaces,boxw,narrowing endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/hit_participation.py` | `HitParticipationBox`, which fixes whether a point descends into the subtree it wraps and whether the box's own rect takes it, while its condition holds |
| `modifiers/passthrough_pointer.py` | `passthrough_pointer`, the posture that lets a point through the whole subtree, in a `HitParticipationBox` subclass with both axes off |
| the other posture modifiers | the postures that keep the descent or the box's own rect, each in a `HitParticipationBox` subclass with its axes fixed: `modifiers/defer_pointer.py`, `modifiers/block_pointer.py` and `modifiers/absorb_pointer.py` |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the pass-through users | the framework's code that lets a point through a subtree: `modifiers/visible.py` for a hidden widget, and a design system's list items for their selection control ([MODIFIER.md](MODIFIER.md), [MATERIAL.md](MATERIAL.md)) |
| `overlay/overlay.py` | the overlay, the entries a window shows above its content ([OVERLAY.md](OVERLAY.md)) |
| the widget base | the descent into the children, the own-surface policy and the `State` a widget follows: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_builder.py`, `widgeting/widget_binding.py`, `widgeting/widget_lifecycle.py` and `widgeting/held_subscription.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State` a condition may be, read and subscribed through `StateBase` in `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `runtime/shortcut_dispatch.py` | the test that decides whether a shortcut's widget is in the foreground ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the askers | the code that asks for the widget under a point: `runtime/app_events.py` for a pointer event, and `dev/interaction.py` and `_interaction/perception.py` for the dev bridge ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the input widgets | the widgets whose own rect takes a point: `widgeting/widget_input.py` for a widget that handles pointer or scroll input, `widgets/interaction.py` for a host of interaction nodes, and a design system's controls inside their content rect ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [MATERIAL.md](MATERIAL.md)) |
| `widgets/box.py` | `Box`, which resolves a point inside its clip among its child and its painted surface ([BOX.md](BOX.md)) |
| the narrowing containers | the containers that hit-test only the children they show, or where they show them, such as `layout/deck.py`, `layout/scroll_viewport.py`, `layout/collapsible.py`, `navigation/navigator.py` and `overlay/overlay.py` ([LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |

### Rules

- `nuiitivet/__init__.py` and `nuiitivet/material/__init__.py` export no
  posture's box class, `HitParticipationBox` included.
