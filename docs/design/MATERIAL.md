# Material

## Overview

Material is the design system the framework ships. It gives an app the MD3
controls, dialogs and motion on top of the core widgets.

### Structure

#### A control takes input

A pointer or a key on a Material control, from the core's interaction to
the state layer and the ring the control draws.

```mermaid
flowchart LR
    interaction[the core interaction]
    iw["material/<br>interactive_widget.py"]
    controls[the Material controls]
    theme[the theme]

    interaction -- "the focus, its source and the keys" --> iw
    iw -- "activates the click on Space and Enter" --> interaction
    iw -- "hands a focus change on" --> controls
    iw -- "asks the control for the shape its layer and ring follow" --> controls
    controls -- "draw a ring of their own shape with the base's ring" --> iw
    controls -- "make their parts one Tab stop" --> interaction
    iw -- "resolves the colours of the state layer and the ring" --> theme

    classDef endpoint fill:none
    class interaction,theme endpoint
```

#### A menu is shown and roved

A menu, from the code or the bar that shows it to the items it roves and
the submenus it opens.

```mermaid
flowchart LR
    code[the app's code]
    bar[the menu bar]
    menu["material/<br>menu.py"]
    interaction[the core interaction]
    window[the window]
    overlay[the core overlay]
    clock[the clock]

    code -- "places a menu inline, or builds one for a popup" --> menu
    bar -- "shows a menu under each title" --> menu
    menu -- "roves its items through a scope" --> interaction
    menu -- "reads how the user opened it" --> window
    menu -- "shows a submenu anchored to its item" --> overlay
    menu -- "polls whether a submenu stays open" --> clock

    classDef endpoint fill:none
    class code,bar,interaction,window,overlay,clock endpoint
```

#### An app and its windows get the Material defaults

An app and its windows, from their construction to the theme, the overlay
and the navigator Material makes for them.

```mermaid
flowchart LR
    code[the app's code]
    mapp["material/<br>app.py"]
    mtheme[the Material theme]
    window[the window]
    mwindow["material/<br>window.py"]
    mnav["material/<br>navigator.py"]
    moverlay[the Material overlay]
    mtrans[the MD3 transitions]
    navigator[the core navigator]

    code -- "runs an app with its main window" --> mapp
    mapp -- "makes the MD3 theme by default" --> mtheme
    code -- "opens a window" --> mwindow
    window -- "asks for the default overlay and navigator" --> mwindow
    mwindow -- "makes the window's overlay" --> moverlay
    mwindow -- "makes the root navigator" --> mnav
    mwindow -- "makes the navigator's composer" --> mtrans
    code -- "nests a navigator of its own" --> mnav
    navigator -- "asks for the default transition" --> mnav

    classDef endpoint fill:none
    class code,mtheme,window,navigator endpoint
```

#### A surface moves with an MD3 transition

A page, a dialog, a sheet or a snackbar, from the transition it is given to
the frames the core runs.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]
    navigator[the core navigator]
    overlay[the core overlay]
    kernel[the animation kernel]

    code -- "customises a transition" --> mtrans
    moverlay -- "takes each shortcut's transition" --> mtrans
    mnav -- "takes the page transition and its composer" --> mtrans
    overlay & navigator -- "read a phase's motion from the spec" --> mtrans
    overlay & navigator -- "have a frame painted" --> mtrans
    mtrans -- "builds its definitions from the kernel's patterns" --> kernel

    classDef endpoint fill:none
    class code,navigator,overlay,kernel endpoint
```

#### An animation runs on an MD3 curve

A Material animation, from the widget that runs it to the curve it takes.

```mermaid
flowchart LR
    controls[the Material controls]
    mtrans[the MD3 transitions]
    others[the other Material widgets]
    motion["material/<br>motion.py"]
    kernel[the animation kernel]

    controls -- "animate their states on the MD3 curves" --> motion
    mtrans -- "times its presets on the MD3 curves" --> motion
    others -- "animate on the MD3 curves" --> motion
    motion -- "builds each curve as a kernel motion" --> kernel

    classDef endpoint fill:none
    class others,kernel endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/interactive_widget.py` | `InteractiveWidget`, the `Clickable` every Material control is built on, with the MD3 state layer, the focus ring and activation by Space and Enter |
| the Material controls | the MD3 widgets built on `InteractiveWidget`: `material/buttons.py`, `material/button_group.py`, `material/chip.py`, `material/date_picker.py`, `material/fab_menu.py`, `material/lists.py`, `material/menu.py`, `material/navigation_rail.py`, `material/search.py`, `material/selection_controls.py`, `material/slider.py`, `material/split_button.py` and `material/text_fields.py` |
| `material/menu.py` | `Menu`, the inline or popup menu, with its items and its submenus |
| `material/app.py` | `MaterialApp`, an app with the MD3 theme by default |
| `material/window.py` | `MaterialWindow`, a window with the Material overlay, navigator and background by default |
| `material/navigator.py` | `MaterialNavigator`, a navigator whose routes move with the MD3 page transition by default |
| the Material overlay | the MD3 shortcuts on the overlay, the intents they resolve and the surface a ViewModel is typed against: `material/overlay.py`, `material/intents.py` and `material/protocols.py` (The Material Overlay) |
| the MD3 transitions | the specs a surface moves with, and the composers that paint a frame of one: `material/transition_spec.py`, `material/transitions.py`, `material/transition_visual_spec.py`, `material/navigation_visual_state.py` and `material/overlay_visual_state.py` (The MD3 Transitions) |
| `material/motion.py` | the MD3 motion scheme, a curve per speed for movement and for effects |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the core interaction | the host every control inherits, with the nodes and the scopes it takes its input through: `widgets/clickable.py` and `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the theme | the colour roles and their resolution in the theme: `theme/theme.py`, `theme/resolver.py` and `material/theme/color_role.py` ([STYLE_THEME.md](STYLE_THEME.md)) |
| the Material theme | the MD3 theme a seed colour builds: `material/theme/material_theme.py` ([STYLE_THEME.md](STYLE_THEME.md)) |
| the menu bar | the in-app bar that shows a menu under each title: `menubar/bar.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the window | the core window, the holder of its root, its overlay and its focus: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the core overlay | the entries a window shows above its content, each anchored, timed and composed: `overlay/overlay.py`, `overlay/overlay_position.py` and `overlay/layer_composer.py` ([OVERLAY.md](OVERLAY.md)) |
| the core navigator | the routes of a window and the motion between them: `navigation/navigator.py` and `navigation/layer_composer.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the animation kernel | the definitions, the patterns and the motions a transition is built from: `animation/transition_definition.py`, `animation/transition_pattern.py` and `animation/motion.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the other Material widgets | the MD3 widgets and styles that animate and are no control: `material/sheet.py`, `material/loading_indicator.py`, `material/progress_indicators.py` and `material/styles/` ([STYLE_THEME.md](STYLE_THEME.md)) |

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
    moverlay -- "builds the default dialog, snackbar and indicator" --> components
    moverlay -- "checks a sheet's kind" --> components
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
    mwindow[the Material window]
    moverlay["material/<br>overlay.py"]
    mcomposer[the Material composer]
    core[the core overlay]

    mwindow -- "makes a Material overlay by default" --> moverlay
    code -- "adds its own intents through a factory" --> moverlay
    moverlay -- "makes its composer" --> mcomposer
    moverlay -- "gives the core overlay its composer" --> core
    core -- "has each layer's content and scrim painted" --> mcomposer

    classDef endpoint fill:none
    class code,mwindow,mcomposer,core endpoint
```

#### A ViewModel reaches the overlay

A ViewModel's overlay, from its type to the window's overlay it reaches.

```mermaid
flowchart LR
    code[the app's code]
    mprotocols["material/<br>protocols.py"]
    moverlay["material/<br>overlay.py"]
    core[the core overlay]

    code -- "types the overlay a ViewModel takes" --> mprotocols
    code -- "keeps a stand-in made from a widget" --> moverlay
    mprotocols -- "types the loading block" --> moverlay
    moverlay -- "forwards each call of the stand-in to the window's overlay, or ends it" --> core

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
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the core overlay | the entries, their handles, their positions, the intent table and the stand-in base: `overlay/overlay.py`, `overlay/overlay_handle.py`, `overlay/overlay_position.py`, `overlay/intent_resolver.py` and `overlay/proxy.py` ([OVERLAY.md](OVERLAY.md)) |
| the Material components | the widgets a shortcut builds or checks for: `material/dialogs.py`, `material/sheet.py`, `material/snackbar.py`, `material/loading_indicator.py` and `material/buttons.py` (Overview) |
| the MD3 transitions | the transition each shortcut runs: `material/transition_spec.py` (The MD3 Transitions) |
| the Material composer | the content moving with the transition, and the scrim: `material/overlay_visual_state.py` (The MD3 Transitions) |
| the Material window | the window that makes a Material overlay by default: `material/window.py` (Overview) |
| the dev runner | the restart of an app under hot reload: `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Rules

- `material/overlay.py` imports `material/protocols.py` only under
  `TYPE_CHECKING`.
- Each shortcut of `MaterialOverlay` is declared on
  `MaterialOverlayProtocol` and forwarded by `MaterialOverlayProxy`.

## The MD3 Transitions

The MD3 transitions move a page, a dialog, a sheet or a snackbar in and out
the way MD3 asks. An app changes one by customising its preset.

### Structure

#### A transition is chosen

A transition, from the code that picks or customises it to the definitions
it is built from.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    mnav[the Material navigator]
    spec["material/<br>transition_spec.py"]
    factories["material/<br>transitions.py"]
    motion[the MD3 motion]
    kernel[the animation kernel]

    code -- "customises a preset's enter and exit" --> spec
    code -- "builds a fade, a scale or a slide" --> factories
    moverlay -- "takes each shortcut's preset" --> spec
    mnav -- "takes the page preset by default" --> spec
    spec -- "times each definition on an MD3 curve" --> motion
    spec -- "builds each definition from the kernel's patterns" --> kernel
    factories -- "builds each definition from a pattern and a curve of the kernel" --> kernel

    classDef endpoint fill:none
    class code,moverlay,mnav,motion,kernel endpoint
```

#### A frame is painted

One frame of a page's or a layer's transition, as the core surface that
runs it has it painted.

```mermaid
flowchart LR
    navigator[the core navigator]
    overlay[the core overlay]
    mdefaults[the Material defaults]
    navstate["material/<br>navigation_visual_state.py"]
    overlaystate["material/<br>overlay_visual_state.py"]
    visual["material/<br>transition_visual_spec.py"]
    spec["material/<br>transition_spec.py"]
    tstate[the transition state]
    modifiers[the modifiers]
    canvas[the canvas]

    mdefaults -- "make the composer of the overlay and of the navigator" --> overlaystate & navstate
    overlay & navigator -- "read a phase's motion from the spec" --> spec
    navigator -- "has the pages of a push or a pop painted" --> navstate
    overlay -- "has each layer composed" --> overlaystate
    overlaystate -- "follows the layer's phase and progress" --> tstate
    navstate & overlaystate -- "resolve the look of a frame" --> visual
    visual -- "picks the definition of the phase and the direction" --> spec
    navstate -- "paints each page faded, scaled and moved" --> canvas
    overlaystate -- "wraps the content and the scrim in their frame's modifiers" --> modifiers

    classDef endpoint fill:none
    class navigator,overlay,mdefaults,tstate,modifiers,canvas endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/transition_spec.py` | `MaterialTransitionSpec`, an enter and an exit definition, their backward variants and the scrim's mode; `MaterialTransitions`, the MD3 preset of each surface |
| `material/transitions.py` | the factories of the fade, scale and slide definitions an app customises a preset with, on the MD3 durations |
| `material/transition_visual_spec.py` | `resolve_material_transition_visual_spec`, the look of one frame of a spec: the content's opacity, scale and translation, and the scrim's opacity |
| `material/navigation_visual_state.py` | `MaterialNavigationLayerComposer`, which paints the two pages of a push or a pop |
| `material/overlay_visual_state.py` | `MaterialOverlayLayerComposer`, which wraps a layer's content and scrim in the modifiers of each frame |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the Material overlay | the overlay whose shortcuts each run a preset: `material/overlay.py` (The Material Overlay) |
| the Material navigator | the navigator whose routes run the page preset by default: `material/navigator.py` (Overview) |
| the MD3 motion | the curves a preset is timed on: `material/motion.py` (Overview) |
| the Material defaults | the window, the overlay and the navigator, which make the Material composers: `material/window.py`, `material/overlay.py` and `material/navigator.py` (Overview, The Material Overlay) |
| the animation kernel | the definitions, the patterns and the motions a transition is built from: `animation/transition_definition.py`, `animation/transition_pattern.py` and `animation/motion.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the core navigator | the routes of a window and the push and pop between them: `navigation/navigator.py` and `navigation/layer_composer.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the core overlay | the entries a window shows above its content, each with its layer: `overlay/overlay.py` and `overlay/layer_composer.py` ([OVERLAY.md](OVERLAY.md)) |
| the transition state | the phase and the progress of a layer's transition: `transition/state.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the modifiers | the opacity, scale, translation and background a layer is wrapped in: `modifiers/transform.py` and `modifiers/background.py` ([MODIFIER.md](MODIFIER.md)) |
| the canvas | the opacity layer a fading page is painted on, and the reach that bounds it: `rendering/skia/color.py` and `widgeting/paint_reach.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- Each Material composer takes a frame's opacity, scale and translation
  from `resolve_material_transition_visual_spec`. The overlay's composer
  takes the scrim's opacity from it too.
