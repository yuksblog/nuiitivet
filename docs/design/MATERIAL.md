# Material

## Overview

Material is the design system the framework ships. It gives an app the MD3
theme, controls, dialogs and motion on top of the core widgets.

### Structure

#### A control takes its input

A pointer, a key or a focus change, from the core's interaction to the
Material control that takes it.

```mermaid
flowchart LR
    interaction[the core interaction]
    widgets[the Material widgets]
    editable[the editable text]
    window[the window]

    interaction -- "hands a control its input" --> widgets
    widgets -- "takes its input through the core's nodes and scopes" --> interaction
    widgets -- "routes a field's typing into its editable text" --> editable
    editable -- "asks for the nodes of a text that takes no typing" --> widgets
    widgets -- "reads how the user last acted" --> window
    widgets -- "clears the focus it holds" --> window
    window -- "offers Escape as a back action" --> widgets

    classDef endpoint fill:none
    class interaction,editable,window endpoint
```

#### A control describes itself

A Material control, from the semantics tree that asks about it to the node
it answers through.

```mermaid
flowchart LR
    semtree[the semantics tree]
    widgets[the Material widgets]
    editable[the editable text]
    toggle[the core toggle]

    semtree -- "asks a control what it says about itself" --> widgets
    semtree -- "adjusts a part for assistive technology" --> widgets
    widgets -- "answers through a node of its own" --> semtree
    widgets -- "hands over its editable text's node" --> editable
    toggle -- "asks a control the role it announces" --> widgets

    classDef endpoint fill:none
    class semtree,editable,toggle endpoint
```

#### A control draws itself

A paint of a Material control, from the control to the box that draws its
surface and the containers above that bound it.

```mermaid
flowchart LR
    widgets[the Material widgets]
    box[the box]
    reach[the paint reach]
    canvas[the canvas]

    widgets -- "draws its surface through a box" --> box
    widgets -- "reports what it draws past its rect" --> reach
    widgets -- "bounds a faded part by its reach" --> reach
    widgets -- "fades a disabled control on a layer" --> canvas

    classDef endpoint fill:none
    class box,reach,canvas endpoint
```

#### A control runs entries on the overlay

A menu, a submenu, a popup, a sheet or a modal picker, from the control to
the overlay entry that holds it.

```mermaid
flowchart LR
    widgets[the Material widgets]
    popup[the popup modifier]
    overlay[the core overlay]

    widgets -- "shows a popup anchored to it" --> popup
    popup -- "shows the popup as an entry" --> overlay
    widgets -- "runs entries of its own" --> overlay
    widgets -- "finds whether it sits on an overlay" --> overlay
    overlay -- "hands its handle to the content it shows" --> widgets

    classDef endpoint fill:none
    class popup,overlay endpoint
```

#### A control animates

A Material animation, from the widget or the transition that runs it to the
curve and the clock it runs on.

```mermaid
flowchart LR
    widgets[the Material widgets]
    styles[the Material styles]
    mtrans[the MD3 transitions]
    motion["material/<br>motion.py"]
    clock[the clock]
    animatable[the animated value]
    shapes[the MD3 shapes]
    kernel[the animation kernel]

    widgets -- "runs its timers on the clock" --> clock
    widgets -- "runs its states as animated values" --> animatable
    widgets -- "times its states on the MD3 curves" --> motion
    widgets -- "times a step on a linear motion" --> kernel
    widgets -- "morphs between the MD3 shapes" --> shapes
    styles -- "name an MD3 curve for a motion of their widget" --> motion
    styles -- "name the shapes a loading indicator morphs between" --> shapes
    mtrans -- "times its presets on the MD3 curves" --> motion
    motion -- "builds each curve as a kernel motion" --> kernel

    classDef endpoint fill:none
    class clock,animatable,shapes,kernel endpoint
```

#### A widget builds its parts

A Material widget's parts, from the widget to the pieces outside the
Material widgets it builds them with.

```mermaid
flowchart LR
    widgets[the Material widgets]
    containers[the core containers]
    image[the core image]
    stick[the stick modifier]
    collapsible[the collapsible]
    scrolling[the scrolling]
    mods[the core modifiers]
    tipbox[the tooltip modifier]
    dateformat[the date format]
    labels[the calendar labels]

    widgets -- "lays its parts out in core containers" --> containers
    widgets -- "shows a picture in a part" --> image
    widgets -- "pins a part to another widget" --> stick
    widgets -- "collapses a part in place" --> collapsible
    widgets -- "scrolls a part" --> scrolling
    widgets -- "wraps its parts in core modifiers" --> mods
    widgets -- "finds a part inside its tooltip" --> tipbox
    widgets -- "converts a typed date by its date format" --> dateformat
    widgets -- "names its calendar by its labels" --> labels

    classDef endpoint fill:none
    class containers,image,stick,collapsible,scrolling,mods,tipbox,dateformat,labels endpoint
```

#### A text or an icon is drawn

A Material text or icon, from the widget that shows it to the core widget
that draws it.

```mermaid
flowchart LR
    widgets[the Material widgets]
    styles[the Material styles]
    coretext[the core text]
    coreicon[the core icon]
    symbols[the symbols]
    font[the font path]

    widgets -- "builds its texts on the core text" --> coretext
    coretext -- "asks a Material text for its style" --> widgets
    coretext -- "reads a Material text style" --> styles
    widgets -- "draws a glyph centred in its box" --> coreicon
    widgets -- "takes its glyphs from the symbols" --> symbols
    widgets -- "has a glyph shaped in the icon font" --> font

    classDef endpoint fill:none
    class coretext,coreicon,symbols,font endpoint
```

#### An app gets the Material theme

A Material app, from its construction to the theme it hands the core app.

```mermaid
flowchart LR
    code[the app's code]
    harness[the test harness]
    mapp["material/<br>app.py"]
    mtheme[the Material theme]
    coreapp[the core app]

    code -- "runs an app with its main window" --> mapp
    harness -- "builds a Material app by default" --> mapp
    mapp -- "makes the MD3 theme by default" --> mtheme
    mapp -- "hands the core app its theme" --> coreapp

    classDef endpoint fill:none
    class code,harness,coreapp endpoint
```

#### A window gets the Material defaults

A window, from its construction to the background, the overlay and the
navigator Material makes for it.

```mermaid
flowchart LR
    code[the app's code]
    harness[the test harness]
    window[the window]
    mwindow["material/<br>window.py"]
    mtheme[the Material theme]
    moverlay[the Material overlay]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]

    code -- "builds a window" --> mwindow
    harness -- "builds a Material window by default" --> mwindow
    window -- "asks for its defaults" --> mwindow
    mwindow -- "makes the window's overlay" --> moverlay
    moverlay -- "makes its layer composer" --> mtrans
    mwindow -- "makes the root navigator" --> mnav
    mwindow -- "makes the navigator's composer" --> mtrans
    mwindow -- "names its background by a colour role" --> mtheme
    mwindow -- "hands the core window its background" --> window

    classDef endpoint fill:none
    class code,harness,window endpoint
```

#### A navigator gets the MD3 page transition

A navigator, from its construction to the page transition and the composer
it moves its routes with.

```mermaid
flowchart LR
    code[the app's code]
    navigator[the core navigator]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]

    code -- "nests a navigator of its own" --> mnav
    navigator -- "asks for the default transition" --> mnav
    mnav -- "takes the page transition by default" --> mtrans
    mnav -- "makes its layer composer" --> mtrans
    mnav -- "hands the core navigator its composer" --> navigator

    classDef endpoint fill:none
    class code,navigator endpoint
```

#### A Material theme is built

A Material theme, from the seed colour and the form factor the code picks to
the theme that holds its extensions.

```mermaid
flowchart LR
    code[the app's code]
    mtheme[the Material theme]
    colorlib[the colour library]
    generic[the generic palettes]
    theme[the core theme]

    code -- "builds a theme" --> mtheme
    mtheme -- "solves the colour scheme of the seed" --> colorlib
    mtheme -- "fills each generic widget's palette with roles" --> generic
    mtheme -- "returns a theme holding the extensions" --> theme

    classDef endpoint fill:none
    class code,colorlib,generic,theme endpoint
```

#### A colour role is named and resolved

A colour role, from the widget or the style that names it to the colour the
theme above the widget holds for it.

```mermaid
flowchart LR
    widgets[the Material widgets]
    styles[the Material styles]
    mtheme[the Material theme]
    theme[the core theme]

    widgets & styles -- "name a colour by its role" --> mtheme
    theme -- "asks a role for its colour" --> mtheme
    mtheme -- "reads the Material extension of a theme" --> theme
    widgets & styles -- "resolve a colour in the theme above a widget" --> theme
    widgets -- "keeps a resolved colour until the theme changes" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### A widget takes its look

A Material widget's style, from the style the code gives it to the theme it
falls back on.

```mermaid
flowchart LR
    code[the app's code]
    widgets[the Material widgets]
    styles[the Material styles]
    mtheme[the Material theme]
    theme[the core theme]

    code -- "builds a style from a preset" --> styles
    code -- "gives a widget its style" --> widgets
    widgets -- "reads the theme above it" --> theme
    widgets -- "reads the theme's style of its kind" --> mtheme
    widgets -- "falls back to its style class's default" --> styles
    styles -- "read the theme's style of their kind" --> mtheme
    mtheme -- "builds the default style of an empty slot" --> styles

    classDef endpoint fill:none
    class code,theme endpoint
```

#### A control's size follows the device

A control's measure, from its size to the form factor of the theme above
it.

```mermaid
flowchart LR
    widgets[the Material widgets]
    styles[the Material styles]
    mtheme[the Material theme]
    theme[the core theme]

    widgets -- "reads the form factor where it measures" --> mtheme
    styles -- "check a density step" --> mtheme
    mtheme -- "reads the theme above the control" --> theme

    classDef endpoint fill:none
    class theme endpoint
```

#### A surface stands at an elevation

A surface's shadows, from its elevation level to the box that draws them.

```mermaid
flowchart LR
    code[the app's code]
    widgets[the Material widgets]
    mtheme[the Material theme]
    shadow["rendering/<br>shadow.py"]
    box[the box]

    code & widgets -- "turn an elevation level into shadow layers" --> mtheme
    mtheme -- "builds the shadow layers of each elevation" --> shadow
    code & widgets -- "give the layers to a box" --> box

    classDef endpoint fill:none
    class code,shadow,box endpoint
```

#### A Material part is shown on the overlay

A dialog, a sheet, a snackbar or a loading indicator, from the call that
shows it to the entry the core overlay holds.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    widgets[the Material widgets]
    styles[the Material styles]
    cornermod[the corner modifier]
    overlay[the core overlay]

    code -- "shows a Material part through a shortcut" --> moverlay
    moverlay -- "builds a shortcut's content" --> widgets
    moverlay -- "checks a sheet's kind" --> widgets
    moverlay -- "gives the default dialog's button its style" --> styles
    moverlay -- "rounds a side sheet's inner corners" --> cornermod
    moverlay -- "turns an intent into its widget" --> overlay
    moverlay -- "shows each shortcut's content as an entry" --> overlay
    moverlay -- "closes the loading indicator as its block ends" --> overlay

    classDef endpoint fill:none
    class code,cornermod,overlay endpoint
```

#### A reload carries a Material part

A modal entry shown from an intent, from its record to its replay after a
reload or a restart.

```mermaid
flowchart LR
    dev[the dev runner]
    moverlay[the Material overlay]
    overlay[the core overlay]

    moverlay -- "records a modal entry shown from an intent" --> overlay
    overlay -- "replays a record on the rebuilt overlay" --> moverlay
    dev -- "carries the records across a reload or a restart" --> overlay
    dev -- "replays a recorded entry in a new process" --> moverlay
    moverlay -- "resolves an intent made before the reload" --> overlay

    classDef endpoint fill:none
    class dev,overlay endpoint
```

#### A surface's MD3 transition is chosen

A transition, from the code or the default that picks it to the kernel
definitions it is built from.

```mermaid
flowchart LR
    code[the app's code]
    moverlay[the Material overlay]
    mnav["material/<br>navigator.py"]
    mtrans[the MD3 transitions]
    kernel[the animation kernel]

    code -- "customises a transition" --> mtrans
    moverlay -- "takes the transition of each shortcut that has one" --> mtrans
    mnav -- "takes the page transition by default" --> mtrans
    mtrans -- "builds its definitions from the kernel's patterns" --> kernel

    classDef endpoint fill:none
    class code,kernel endpoint
```

#### A surface moves with an MD3 transition

A page, a dialog, a sheet or a snackbar in motion, from the core surface
that runs its phase to the frame the composer paints.

```mermaid
flowchart LR
    mtrans[the MD3 transitions]
    navigator[the core navigator]
    overlay[the core overlay]
    mtheme[the Material theme]

    overlay & navigator -- "read a phase's motion from the spec" --> mtrans
    overlay & navigator -- "have a frame painted" --> mtrans
    mtrans -- "names the scrim's colour by its role" --> mtheme

    classDef endpoint fill:none
    class navigator,overlay endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| the Material widgets | the MD3 widgets an app builds its screens from, and the control base they share: such as `material/interactive_widget.py`, `material/buttons.py` and `material/text.py` |
| the Material styles | the style class of each Material widget, and the size tokens the button styles read: `material/styles/`, such as `material/styles/button_style.py` and `material/styles/menu_style.py` |
| `material/motion.py` | the MD3 motion scheme, a curve per speed for movement and for effects |
| `material/app.py` | `MaterialApp`, an app with the MD3 theme by default |
| `material/window.py` | `MaterialWindow`, a window with the Material overlay, navigator and background by default |
| `material/navigator.py` | `MaterialNavigator`, a navigator whose routes move with the MD3 page transition by default |
| the Material theme | the MD3 theme a seed colour builds, with what a widget takes from it: `material/theme/material_theme.py`, `material/theme/palette.py`, `material/theme/theme_data.py`, `material/theme/color_role.py`, `material/theme/form_factor.py` and `material/theme/elevation.py` (The Material Theme) |
| the Material overlay | the MD3 shortcuts on the overlay, the intents they resolve and the surface a ViewModel is typed against: `material/overlay.py`, `material/intents.py` and `material/protocols.py` (The Material Overlay) |
| the MD3 transitions | the specs a surface moves with, and the composers that paint a frame of one: `material/transition_spec.py`, `material/transitions.py`, `material/transition_visual_spec.py`, `material/navigation_visual_state.py` and `material/overlay_visual_state.py` (The MD3 Transitions) |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the core interaction | the host every control inherits, with the nodes and the scopes it takes its input through: `widgets/clickable.py` and `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the editable text | the text a field edits, with the semantics node of the field, the filter of its typing and the keys it edits by: `widgets/editable_text.py`, `widgets/input_filter.py` and `widgets/text_editing.py` ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the core toggle | the clickable that flips a value and says it is checked: `widgets/toggleable.py` |
| the window | the core window, the holder of its root, its overlay and its focus: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the semantics tree | what assistive technology is told about each widget, and the node a widget answers through: `runtime/semantics_tree.py` and `widgets/semantics.py` ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the box | the box that draws a widget's container, border and shadows, and the modifier that gives a widget's box its layers: `widgets/box.py` and `modifiers/shadow.py` ([BOX.md](BOX.md), [MODIFIER.md](MODIFIER.md)) |
| the paint reach | what a widget draws past its rect, told to the containers above: `widgeting/paint_reach.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the canvas | the opacity layer a faded control or page is painted on: `rendering/skia/color.py` |
| the popup modifier | the transient entry anchored to a widget: `modifiers/popup.py` ([MODIFIER.md](MODIFIER.md)) |
| the core overlay | the entries a window shows above its content, each anchored, timed and composed, with the intent table and the stand-in base: `overlay/overlay.py`, `overlay/overlay_position.py`, `overlay/layer_composer.py`, `overlay/overlay_handle.py`, `overlay/overlay_aware.py`, `overlay/intent_resolver.py` and `overlay/proxy.py` ([OVERLAY.md](OVERLAY.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the animated value | a value that moves to its target on a motion, and the converters it moves a value of another kind by: `animation/animatable.py` and `animation/converter.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the MD3 shapes | the MD3 shape outlines a loading indicator morphs between: `material/shapes.py` |
| the animation kernel | the definitions, the patterns and the motions a transition is built from: `animation/transition_definition.py`, `animation/transition_pattern.py` and `animation/motion.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the core containers | the containers a widget lays its parts out in, such as `layout/row.py`, `layout/column.py` and `layout/stack.py` ([LAYOUT.md](LAYOUT.md)) |
| the core image | the widget that draws a picture: `widgets/image.py` |
| the stick modifier | the placement of a widget at a point of another: `modifiers/stick.py` ([MODIFIER.md](MODIFIER.md)) |
| the collapsible | the container that opens and closes its child along one axis: `layout/collapsible.py` ([LAYOUT.md](LAYOUT.md)) |
| the scrolling | the viewport, the scrollable and the controller a part scrolls in: `layout/scroll_viewport.py`, `layout/scrollable.py` and `scrolling/controller.py` ([LAYOUT.md](LAYOUT.md)) |
| the core modifiers | the rotation, the move, the fade, the hiding, the focus block and the pass-through a part is wrapped in: `modifiers/transform.py`, `modifiers/visible.py`, `modifiers/block_focus_traversal.py` and `modifiers/passthrough_pointer.py` ([MODIFIER.md](MODIFIER.md), [HIT_TESTING.md](HIT_TESTING.md)) |
| the tooltip modifier | the box a tooltip wraps its widget in: `modifiers/tooltip.py` ([MODIFIER.md](MODIFIER.md)) |
| the corner modifier | the rounded corners a side sheet is clipped to: `modifiers/corner_radius.py` ([MODIFIER.md](MODIFIER.md)) |
| the date format | the pattern a typed date is formatted and parsed by: `material/date_format.py` |
| the calendar labels | the month and weekday names a date picker shows: `material/calendar_labels.py` |
| the core text | the text widget a Material text is built on, the style it reads and the type scale a label's role comes from: `widgets/text.py`, `widgets/text_style.py` and `theme/type_scale.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the core icon | the icon widget a Material icon is built on, which centres a shaped glyph in its box: `widgets/icon.py` |
| the symbols | the Material Symbols names and glyphs, and the icon fonts packaged beside them: `material/symbols/` |
| the font path | the typeface of a family, and a glyph shaped in it: `rendering/skia/font.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the test harness | the app a test mounts its widget in: `testing/harness.py` ([TESTING.md](TESTING.md)) |
| the core app | the app a Material app is built on, the holder of the theme: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the core navigator | the routes of a window and the motion between them: `navigation/navigator.py` and `navigation/layer_composer.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the colour library | the MD3 dynamic colour algorithm: `materialyoucolor` |
| the generic palettes | the palette extension of each widget that belongs to no design system, such as `scrolling/scrollbar_theme_data.py` and `menubar/theme_data.py` ([THEME.md](THEME.md)) |
| the core theme | the theme above a widget, the colour token, the resolution of a colour and the generation a kept colour is checked against: `theme/theme.py`, `theme/types.py`, `theme/resolver.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| `rendering/shadow.py` | `Shadow`, one shadow layer in CSS `box-shadow` terms ([BOX.md](BOX.md)) |
| the dev runner | the reload and the restart of an app under hot reload: `dev/overlay_snapshot.py` and `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Rules

- Every style a widget takes from `material/styles/` is a frozen dataclass.
- No module of `material/styles/` reads the form factor of a theme.
- `check_density` is all a module of `material/styles/` imports from
  `material/theme/form_factor.py`.
- Outside `TextBase.__init__` and `Icon.__init__` in `material/icon.py`, the
  `_style` of a `TextBase` or of a Material `Icon` is written only by the
  Material widget that built it.
- `Menu._width_source`, `Menu._open_item` and `MenuItem._set_selected` are
  called or written from outside `material/menu.py` by
  `material/dropdown_field.py` only.

## The Material Theme

The Material theme holds what a Material widget takes from the app's theme:
its colours, its size, its shadows and its default style.

### Structure

#### A theme is built from a seed

A theme, from the seed colour and the form factor the code picks to the
extensions the core theme holds.

```mermaid
flowchart LR
    code[the app's code]
    mapp[the Material app]
    factory["material/theme/<br>material_theme.py"]
    palette["material/theme/<br>palette.py"]
    formf["material/theme/<br>form_factor.py"]
    data["material/theme/<br>theme_data.py"]
    role["material/theme/<br>color_role.py"]
    schemes[the scheme variants]
    colorlib[the colour library]
    generic[the generic palettes]
    theme[the core theme]

    code & mapp -- "build a theme from a seed colour" --> factory
    code & factory & palette -- "name a scheme variant" --> schemes
    palette -- "keys each colour by its role" --> role
    code -- "picks a form factor" --> formf
    factory -- "derives the colour roles of one scheme" --> palette
    palette -- "solves the scheme of the seed" --> colorlib
    factory -- "resolves the form factor it is given" --> formf
    factory -- "fills the Material extension" --> data
    factory -- "names each generic palette colour by its role" --> role
    data -- "falls back to the default form factor" --> formf
    factory -- "fills each generic widget's palette with roles" --> generic
    factory -- "returns a theme holding the extensions" --> theme

    classDef endpoint fill:none
    class code,mapp,schemes,colorlib,generic,theme endpoint
```

#### A colour role is resolved

A colour role, from the code that names it to the colour the Material
extension holds for it.

```mermaid
flowchart LR
    users[the role users]
    theme[the core theme]
    role["material/theme/<br>color_role.py"]
    data["material/theme/<br>theme_data.py"]

    users -- "name a colour by its role" --> role
    users -- "resolve a colour in the theme above them" --> theme
    theme -- "asks a role for its colour in the theme" --> role
    role -- "looks up the Material extension" --> theme
    role -- "reads its colour from the Material extension" --> data

    classDef endpoint fill:none
    class users,theme endpoint
```

#### A control is sized by the form factor

A control's size, from its measure to the form factor of the theme above
it.

```mermaid
flowchart LR
    widgets[the Material widgets]
    styles[the Material styles]
    formf["material/theme/<br>form_factor.py"]
    data["material/theme/<br>theme_data.py"]
    theme[the core theme]

    widgets -- "reads the form factor where it measures" --> formf
    styles -- "check a density step" --> formf
    formf -- "reads the theme above the control" --> theme
    formf -- "reads the form factor of the Material extension" --> data

    classDef endpoint fill:none
    class widgets,styles,theme endpoint
```

#### A surface is raised to an elevation

An elevation level, from the widget that has one to the shadow layers its
box draws.

```mermaid
flowchart LR
    code[the app's code]
    widgets[the Material widgets]
    elevation["material/theme/<br>elevation.py"]
    role["material/theme/<br>color_role.py"]
    shadow["rendering/<br>shadow.py"]
    box[the box]

    code & widgets -- "turn an elevation level into shadow layers" --> elevation
    elevation -- "builds the layers of each level" --> shadow
    elevation -- "colours the layers by the shadow role" --> role
    code & widgets -- "give the layers to a box" --> box

    classDef endpoint fill:none
    class code,widgets,shadow,box endpoint
```

#### A widget takes its default style

A widget's default style, from the read of its slot to the default an
empty slot builds.

```mermaid
flowchart LR
    styles[the Material styles]
    widgets[the Material widgets]
    data["material/theme/<br>theme_data.py"]

    styles & widgets -- "read the style of their kind" --> data
    data -- "builds the default style of an empty slot" --> styles

    classDef endpoint fill:none
    class styles,widgets endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/theme/material_theme.py` | `MaterialThemeFactory`, which builds a Material theme from a seed colour, a scheme variant, a contrast level and a form factor |
| `material/theme/palette.py` | `from_seed`, the colour of every MD3 role in one scheme of a seed colour |
| `material/theme/form_factor.py` | `FormFactor`, the component sizes of one kind of device, with the reads of it a control makes where it measures |
| `material/theme/theme_data.py` | `MaterialThemeData`, the Material extension of a theme: the colour roles, the form factor and a style slot for each widget variant a theme restyles, such as the button and card variants |
| `material/theme/color_role.py` | `ColorRole`, the MD3 colour roles, each a colour token a theme resolves |
| `material/theme/elevation.py` | `elevation_shadows`, the MD3 shadow layers of each elevation level |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels (Overview) |
| the Material app | the app that builds the default theme: `material/app.py` (Overview) |
| the scheme variants | the algorithms a scheme is derived from a seed by, and the default contrast: `material/theme/scheme_variant.py` |
| the colour library | the MD3 dynamic colour algorithm: `materialyoucolor` (Overview) |
| the generic palettes | the palette extension of each widget that belongs to no design system, such as `scrolling/scrollbar_theme_data.py` and `menubar/theme_data.py` (Overview) |
| the core theme | the theme above a widget, the colour token, the resolution of a colour and the generation a kept colour is checked against: `theme/theme.py`, `theme/types.py`, `theme/resolver.py` and `theme/dependency.py` (Overview) |
| the role users | the code that names a colour by its role, such as the Material widgets, the Material styles and `material/window.py` |
| the Material widgets | the MD3 widgets an app builds its screens from, and the control base they share: such as `material/interactive_widget.py`, `material/buttons.py` and `material/text.py` (Overview) |
| the Material styles | the style class of each Material widget, and the size tokens the button styles read: `material/styles/`, such as `material/styles/button_style.py` and `material/styles/menu_style.py` (Overview) |
| `rendering/shadow.py` | `Shadow`, one shadow layer in CSS `box-shadow` terms (Overview) |
| the box | the box that draws a widget's container, border and shadows, and the modifier that gives a widget's box its layers: `widgets/box.py` and `modifiers/shadow.py` (Overview) |

### Rules

- `material/theme/` imports a module of `material/styles/` only under
  `TYPE_CHECKING` or inside a function.

## The Material Overlay

The Material overlay shows the MD3 dialog, sheets, snackbar and loading
indicator, one call each. A ViewModel shows a dialog, a sheet or a loading
indicator from an intent, with no widget in hand.

### Structure

#### An intent is turned into a widget

An intent a dialog or a loading indicator is named by, from the code that
names it to the widget the overlay shows for it.

```mermaid
flowchart LR
    code[the app's code]
    moverlay["material/<br>overlay.py"]
    mintents["material/<br>intents.py"]
    core[the core overlay]

    code -- "names a dialog or a loading indicator" --> mintents
    code -- "adds its own intents through a factory" --> moverlay
    moverlay -- "maps the default intents to their widgets" --> mintents
    moverlay -- "turns an intent into its widget" --> core

    classDef endpoint fill:none
    class code,core endpoint
```

#### A shortcut shows an entry

A dialog, a sheet, a snackbar or a loading indicator, from the call to the
entry the core overlay shows, until the entry closes.

```mermaid
flowchart LR
    code[the app's code]
    moverlay["material/<br>overlay.py"]
    widgets[the Material widgets]
    transitions[the transition presets]
    buttonstyle[the button style]
    cornermod[the corner modifier]
    core[the core overlay]

    code -- "shows a Material part through a shortcut" --> moverlay
    moverlay -- "builds a shortcut's default content" --> widgets
    moverlay -- "checks a sheet's kind" --> widgets
    moverlay -- "gives the default dialog's button its style" --> buttonstyle
    moverlay -- "rounds a side sheet's inner corners" --> cornermod
    moverlay -- "takes a shortcut's transition" --> transitions
    moverlay -- "shows each shortcut's content as an entry" --> core
    moverlay -- "closes the loading indicator as its block ends" --> core

    classDef endpoint fill:none
    class code,widgets,transitions,buttonstyle,cornermod,core endpoint
```

#### A window gets its overlay

A window's overlay, from its default factory to the composer that paints
its layers.

```mermaid
flowchart LR
    mwindow[the Material window]
    moverlay["material/<br>overlay.py"]
    mcomposer[the Material composer]
    core[the core overlay]

    mwindow -- "makes a Material overlay by default" --> moverlay
    moverlay -- "makes its composer" --> mcomposer
    moverlay -- "gives the core overlay its composer" --> core
    core -- "has each layer's content and scrim painted" --> mcomposer

    classDef endpoint fill:none
    class mwindow,mcomposer,core endpoint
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
    moverlay -- "resolves the overlay of each call through the core stand-in" --> core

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
    dev -- "carries the records across a reload or a restart" --> core
    dev -- "replays a recorded entry in a new process" --> moverlay
    moverlay -- "resolves an intent made before the reload" --> core

    classDef endpoint fill:none
    class dev,core endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/overlay.py` | `MaterialOverlay`, an `Overlay` subclass with the MD3 shortcuts and the Material composer; `MaterialOverlayProxy`, its stand-in, an `OverlayProxy`; `WhileLoading`, a loading indicator held for a block |
| `material/intents.py` | `BasicDialogIntent` and `LoadingIntent`, the intents every `MaterialOverlay` resolves by default |
| `material/protocols.py` | `MaterialOverlayProtocol`, the `OverlayProtocol` extended with the shortcuts, which a ViewModel is typed against |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels (Overview) |
| the core overlay | the entries a window shows above its content, each anchored, timed and composed, with the intent table and the stand-in base: `overlay/overlay.py`, `overlay/overlay_position.py`, `overlay/layer_composer.py`, `overlay/overlay_handle.py`, `overlay/overlay_aware.py`, `overlay/intent_resolver.py` and `overlay/proxy.py` (Overview) |
| the Material widgets | the MD3 widgets an app builds its screens from, and the control base they share: such as `material/interactive_widget.py`, `material/buttons.py` and `material/text.py` (Overview) |
| the transition presets | the transition a dialog, a sheet and a snackbar run: `material/transition_spec.py` (The MD3 Transitions) |
| the Material composer | the content moving with the transition, and the scrim: `material/overlay_visual_state.py` (The MD3 Transitions) |
| the button style | the style of the default dialog's button, one of the Material styles: `material/styles/button_style.py` (Overview) |
| the corner modifier | the rounded corners a side sheet is clipped to: `modifiers/corner_radius.py` (Overview) |
| the Material window | the window that makes a Material overlay by default: `material/window.py` (Overview) |
| the dev runner | the reload and the restart of an app under hot reload: `dev/overlay_snapshot.py` and `dev/restart.py` (Overview) |

### Rules

- `material/overlay.py` imports `material/protocols.py` only under
  `TYPE_CHECKING`.
- Each shortcut of `MaterialOverlay` is declared on
  `MaterialOverlayProtocol`. `MaterialOverlayProxy` forwards each of them.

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

    code -- "customises a preset" --> spec
    code -- "builds a definition of its own" --> factories
    moverlay -- "takes each shortcut's preset" --> spec
    mnav -- "takes the page preset by default" --> spec
    spec -- "times each definition on an MD3 curve" --> motion
    spec -- "builds each definition from the kernel's patterns" --> kernel
    factories -- "builds each definition from a pattern and a curve of the kernel" --> kernel

    classDef endpoint fill:none
    class code,moverlay,mnav,motion,kernel endpoint
```

#### A surface gets its composer

The Material composers, from the defaults that make them.

```mermaid
flowchart LR
    mdefaults[the Material defaults]
    navstate["material/<br>navigation_visual_state.py"]
    overlaystate["material/<br>overlay_visual_state.py"]

    mdefaults -- "make the Material composers" --> overlaystate & navstate

    classDef endpoint fill:none
    class mdefaults endpoint
```

#### A frame is painted

One frame of a page's or a layer's transition, as the core surface that
runs it has it painted.

```mermaid
flowchart LR
    navigator[the core navigator]
    overlay[the core overlay]
    navstate["material/<br>navigation_visual_state.py"]
    overlaystate["material/<br>overlay_visual_state.py"]
    visual["material/<br>transition_visual_spec.py"]
    spec["material/<br>transition_spec.py"]
    tstate[the transition state]
    modifiers[the layer modifiers]
    containers[the core containers]
    canvas[the canvas]
    reach[the paint reach]
    roles[the colour roles]
    observable[the derived States]
    kernel[the animation kernel]

    overlay & navigator -- "read a phase's motion from the spec" --> spec
    navigator -- "has the pages of a push or a pop painted" --> navstate
    overlay -- "has each layer composed" --> overlaystate
    overlaystate -- "follows the layer's phase and progress" --> tstate
    navstate & overlaystate -- "resolve the look of a frame" --> visual
    visual -- "picks a frame's definition" --> spec
    visual -- "resolves the frame's values from the definition's pattern" --> kernel
    navstate -- "paints each page's frame" --> canvas
    navstate -- "bounds a fading page by its reach" --> reach
    overlaystate -- "wraps a layer in its frame's modifiers" --> modifiers
    overlaystate -- "builds the scrim on a container" --> containers
    overlaystate -- "names the scrim's colour by its role" --> roles
    overlaystate -- "derives each frame's values from the layer's phase" --> observable
    overlaystate -- "has the content positioned" --> overlay

    classDef endpoint fill:none
    class navigator,overlay,tstate,modifiers,containers,canvas,reach,roles,observable,kernel endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `material/transition_spec.py` | `MaterialTransitionSpec`, an enter and an exit definition, their backward variants and the scrim's mode; `MaterialTransitions`, the MD3 preset of each surface |
| `material/transitions.py` | the factories of the fade, scale and slide definitions an app customises a preset with, on the MD3 durations |
| `material/transition_visual_spec.py` | `resolve_material_transition_visual_spec`, the look of one frame of a spec: the content's opacity, scale and translation, and the scrim's opacity |
| `material/navigation_visual_state.py` | `MaterialNavigationLayerComposer`, which paints the two pages of a push or a pop |
| `material/overlay_visual_state.py` | `MaterialOverlayLayerComposer`, which wraps a layer's content and scrim in the modifiers of each frame |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels (Overview) |
| the Material overlay | the overlay whose dialog, sheets and snackbar each run a preset: `material/overlay.py` (The Material Overlay) |
| the Material navigator | the navigator whose routes run the page preset by default: `material/navigator.py` (Overview) |
| the MD3 motion | the curves a preset is timed on: `material/motion.py` (Overview) |
| the Material defaults | the window, the overlay and the navigator, which make the Material composers: `material/window.py`, `material/overlay.py` and `material/navigator.py` (Overview, The Material Overlay) |
| the animation kernel | the definitions, the patterns and the motions a transition is built from: `animation/transition_definition.py`, `animation/transition_pattern.py` and `animation/motion.py` (Overview) |
| the core navigator | the routes of a window and the motion between them: `navigation/navigator.py` and `navigation/layer_composer.py` (Overview) |
| the core overlay | the entries a window shows above its content, each anchored, timed and composed, with the intent table and the stand-in base: `overlay/overlay.py`, `overlay/overlay_position.py`, `overlay/layer_composer.py`, `overlay/overlay_handle.py`, `overlay/overlay_aware.py`, `overlay/intent_resolver.py` and `overlay/proxy.py` (Overview) |
| the transition state | the phase and the progress of a layer's transition: `transition/state.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the layer modifiers | the opacity, scale, translation and background a layer is wrapped in: `modifiers/transform.py` and `modifiers/background.py` ([MODIFIER.md](MODIFIER.md)) |
| the core containers | the containers a widget lays its parts out in, such as `layout/row.py`, `layout/column.py` and `layout/stack.py` (Overview) |
| the canvas | the opacity layer a faded control or page is painted on: `rendering/skia/color.py` (Overview) |
| the paint reach | what a widget draws past its rect, told to the containers above: `widgeting/paint_reach.py` (Overview) |
| the colour roles | the colour roles a scrim is named by: `material/theme/color_role.py` (The Material Theme) |
| the derived States | the States a composer derives from the phase of a layer: `observable/combine.py` and `observable/computed.py` ([OBSERVABLE.md](OBSERVABLE.md)) |

### Rules

- A frame's opacity, scale and translation, and the scrim's opacity, are
  resolved from a spec only in `resolve_material_transition_visual_spec`. A
  composer only turns a fraction of the content's size into pixels.
