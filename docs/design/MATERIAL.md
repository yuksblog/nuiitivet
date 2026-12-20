# Material

## Overview

Material is the design system the framework ships. It gives an app the MD3
theme, controls, dialogs and motion on top of the core.

### Structure

The roles of Material, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    users[the framework's Material users]
    core[the core]
    subgraph MAT[Material]
        widgets[the Material widgets]
        styles[the Material styles]
        theme[the Material theme]
        defaults[the Material defaults]
        moverlay[the Material overlay]
        transitions[the MD3 transitions]
    end

    widgets --> styles & theme
    styles <--> theme
    defaults --> theme & moverlay & transitions
    moverlay --> widgets & styles & transitions

    code --> MAT
    users --> MAT
    MAT <--> core

    classDef endpoint fill:none
    class code,users,core endpoint
```

| Box | Role |
| --- | --- |
| the Material widgets | the MD3 widgets an app builds its screens from, and the control base they share: such as `material/interactive_widget.py`, `material/buttons.py` and `material/text.py` |
| the Material styles | the look of each Material widget, built from a preset: `material/styles/`, such as `material/styles/button_style.py` and `material/styles/menu_style.py` |
| the Material theme | the Material part of the app's theme, from the seed colour it is built from to the reads a widget makes of it: `material/theme/material_theme.py`, `material/theme/palette.py`, `material/theme/theme_data.py`, `material/theme/color_role.py` and `material/theme/form_factor.py` |
| the Material defaults | the app, the window and the navigator that hand the core the MD3 theme, overlay, background and page transition by default: `material/app.py`, `material/window.py` and `material/navigator.py` |
| the Material overlay | the shortcuts that show an MD3 dialog, sheet, snackbar or loading indicator in one call, from a widget or from an intent a ViewModel names: `material/overlay.py`, `material/intents.py` and `material/protocols.py` |
| the MD3 transitions | the transitions a page or an overlay layer moves with, from the preset an app picks to the frame it paints: `material/transition_spec.py`, `material/transitions.py`, `material/transition_visual_spec.py`, `material/navigation_visual_state.py` and `material/overlay_visual_state.py` |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's Material users | the framework's own code that builds Material widgets and defaults: `menubar/bar.py`, `dev/error_overlay.py` and `testing/harness.py` ([MENU_BAR.md](MENU_BAR.md), [HOT_RELOAD.md](HOT_RELOAD.md), [TESTING.md](TESTING.md)) |
| the core | the framework Material is built on, which takes Material's defaults, colour roles and composers through its hooks, such as the core widgets, the core modifiers, the layout, the core theme, the core overlay, the core navigator and the core window ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [MODIFIER.md](MODIFIER.md), [LAYOUT.md](LAYOUT.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [HIT_TESTING.md](HIT_TESTING.md), [TEXT_EDITING.md](TEXT_EDITING.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [TYPOGRAPHY.md](TYPOGRAPHY.md), [BOX.md](BOX.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [THEME.md](THEME.md), [ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [OBSERVABLE.md](OBSERVABLE.md), [OVERLAY.md](OVERLAY.md), [NAVIGATION.md](NAVIGATION.md), [APP_WINDOW.md](APP_WINDOW.md), [TRAY_ICON.md](TRAY_ICON.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |

### Rules

- No module of `material/styles/` reads the form factor of a theme.
- `check_density` is all a module of `material/styles/` imports from
  `material/theme/form_factor.py`.
- `material/theme/` imports a module of `material/styles/` only under
  `TYPE_CHECKING` or inside a function.
- Code outside the Material widgets reaches a `Menu` and its items only
  through their public members and the calls `Menu` keeps for its owner.

## The Material Overlay

The Material overlay shows the MD3 dialog, sheets, snackbar and loading
indicator, one call each. A ViewModel reaches them through a stand-in, with
no widget in hand.

### Structure

The stand-in a ViewModel holds, and the overlay it calls.

```mermaid
flowchart LR
    subgraph O[the Material overlay]
        proxy[MaterialOverlayProxy]
        moverlay[MaterialOverlay]
    end

    proxy -- "forwards each shortcut" --> moverlay
```

| Box | Role |
| --- | --- |
| `MaterialOverlayProxy` | the stand-in for the `MaterialOverlay` of a widget's window, which a ViewModel holds: `material/overlay.py` |
| `MaterialOverlay` | the `Overlay` subclass with the MD3 shortcuts: `material/overlay.py` |

### Rules

- `material/overlay.py` imports `material/protocols.py` only under
  `TYPE_CHECKING`.
- Each shortcut of `MaterialOverlay` is declared on
  `MaterialOverlayProtocol` with the same parameters. `MaterialOverlayProxy`
  forwards each of them with every argument.

## The MD3 Transitions

The MD3 transitions move a page, a dialog, a sheet or a snackbar in and out
the way MD3 asks.

### Structure

The composers, and the one place the look of a frame is resolved.

```mermaid
flowchart LR
    core[the core]
    subgraph T[the MD3 transitions]
        navstate["material/<br>navigation_visual_state.py"]
        overlaystate["material/<br>overlay_visual_state.py"]
        visual["material/<br>transition_visual_spec.py"]
    end

    navstate & overlaystate -- "resolve the look of a frame" --> visual
    T -- "resolves the frame's values from the definition's pattern" --> core

    classDef endpoint fill:none
    class core endpoint
```

| Box | Role |
| --- | --- |
| `material/navigation_visual_state.py` | `MaterialNavigationLayerComposer`, which paints the two pages of a push or a pop |
| `material/overlay_visual_state.py` | `MaterialOverlayLayerComposer`, which wraps a layer's content and scrim in the modifiers of each frame |
| `material/transition_visual_spec.py` | `resolve_material_transition_visual_spec`, the look of one frame of a spec |
| the core | the framework Material is built on, which takes Material's defaults, colour roles and composers through its hooks, such as the core widgets, the core modifiers, the layout, the core theme, the core overlay, the core navigator and the core window (Overview) |

### Rules

- A frame's opacity, scale and translation, and the fade of the scrim, are
  resolved from a spec only in `resolve_material_transition_visual_spec`.
