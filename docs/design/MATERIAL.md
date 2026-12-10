# Material

## The Material Overlay

The Material overlay shows the MD3 dialog, sheets, snackbar and loading
indicator, one call each. A ViewModel shows them from an intent, with no
widget in hand.

### Structure

#### A shortcut shows an entry

A dialog, a sheet, a snackbar or a loading indicator, from the call to the
entry the core overlay shows.

```mermaid
flowchart LR
    code[the app's code]
    moverlay["material/<br>overlay.py"]
    mintents["material/<br>intents.py"]
    components[the Material components]
    transitions[the MD3 transitions]
    core[the core overlay]

    code -- "shows a dialog, a sheet, a snackbar or a loading indicator" --> moverlay
    code -- "names a dialog or a loading indicator" --> mintents
    moverlay -- "maps the default intents to their widgets" --> mintents
    moverlay -- "turns an intent into its widget" --> core
    moverlay -- "builds the default dialog, snackbar and indicator, checks a sheet's kind" --> components
    moverlay -- "takes each shortcut's transition" --> transitions
    moverlay -- "shows each shortcut's content with its transition and position" --> core
    moverlay -- "closes the loading indicator as its block ends" --> core

    classDef endpoint fill:none
    class code,components,transitions,core endpoint
```

#### A window gets its overlay

A window's overlay, from its default factory to the composer that paints
its layers.

```mermaid
flowchart LR
    code[the app's code]
    mwindow["material/<br>window.py"]
    moverlay["material/<br>overlay.py"]
    mcomposer[the Material composer]
    core[the core overlay]

    mwindow -- "makes a Material overlay by default" --> moverlay
    code -- "adds its own intents through a factory" --> moverlay
    moverlay -- "makes its composer" --> mcomposer
    moverlay -- "gives the core overlay its composer" --> core
    core -- "has each layer's backdrop and content painted" --> mcomposer

    classDef endpoint fill:none
    class code,mcomposer,core endpoint
```

#### A ViewModel reaches the overlay

The overlay a ViewModel calls, typed by its protocol and kept as a stand-in.

```mermaid
flowchart LR
    code[the app's code]
    mprotocols["material/<br>protocols.py"]
    moverlay["material/<br>overlay.py"]
    core[the core overlay]

    code -- "types the overlay a ViewModel takes" --> mprotocols
    code -- "keeps a stand-in made from a widget" --> moverlay
    mprotocols -- "types the loading block" --> moverlay
    moverlay -- "resolves the window's overlay at each call of the stand-in" --> core
    moverlay -- "returns an ended handle from a stand-in whose widget is gone" --> core

    classDef endpoint fill:none
    class code,core endpoint
```

#### A reload carries an entry

A modal entry shown from an intent, from its record to its replay after a
reload or a restart.

```mermaid
flowchart LR
    dev[the dev runner]
    moverlay["material/<br>overlay.py"]
    core[the core overlay]

    moverlay -- "records a modal entry shown from an intent, with its replay" --> core
    core -- "replays a record on the rebuilt overlay" --> moverlay
    dev -- "replays a recorded entry in the new process" --> moverlay
    moverlay -- "resolves an intent made before the reload" --> core

    classDef endpoint fill:none
    class dev,core endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/overlay.py` | `MaterialOverlay`, an `Overlay` subclass with the MD3 shortcuts and the Material composer; `MaterialOverlayProxy`, its stand-in, an `OverlayProxy`; `WhileLoading`, a loading indicator held for a block |
| `material/intents.py` | `BasicDialogIntent` and `LoadingIntent`, the intents every `MaterialOverlay` resolves by default |
| `material/protocols.py` | `MaterialOverlayProtocol`, the `OverlayProtocol` extended with the shortcuts, which a ViewModel is typed against, exported as `nv.OverlayProtocol` |
| `material/window.py` | `MaterialWindow`, a window with the Material defaults |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the core overlay | the entries, their handles, their positions, the intent table and the stand-in base: `overlay/overlay.py`, `overlay/overlay_handle.py`, `overlay/overlay_position.py`, `overlay/intent_resolver.py` and `overlay/proxy.py` ([OVERLAY.md](OVERLAY.md)) |
| the Material components | the widgets a shortcut builds or checks for: `material/dialogs.py`, `material/sheet.py`, `material/snackbar.py`, `material/loading_indicator.py` and `material/buttons.py` ([BOX_MODEL.md](BOX_MODEL.md)) |
| the MD3 transitions | the transition each shortcut runs: `material/transition_spec.py` ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| the Material composer | the scrim and the content moving with the transition: `material/overlay_visual_state.py` ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| the dev runner | the restart of an app under hot reload: `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Rules

- `material/overlay.py` imports `material/protocols.py` only under
  `TYPE_CHECKING`.
