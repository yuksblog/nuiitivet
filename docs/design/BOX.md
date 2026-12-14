# Box

## The Box

A box gives a widget a painted surface: a background, a border and rounded
corners on its rect, with shadows behind it.

### Structure

#### A box is decorated

A decoration, from the code that gives it to the box that keeps it.

```mermaid
flowchart LR
    code[the app's code]
    builders[the framework's widgets]
    boxmods[the box modifiers]
    dselev[the design system's elevation]
    devmodes[the dev modes]
    box["widgets/<br>box.py"]
    shadow["rendering/<br>shadow.py"]
    observable[observable/]
    base[the widget base]

    code & builders -- "build a box with a surface" --> box
    boxmods -- "decorate a widget's box" --> box
    code & dselev -- "build shadow layers" --> shadow
    boxmods & box -- "drop the layers that draw nothing" --> shadow
    box -- "follows a State given for a decoration" --> observable
    box -- "tells the containers above that its reach changed" --> base
    devmodes -- "aligns a box's child, and sees through a modifier's box" --> box

    classDef endpoint fill:none
    class code,builders,boxmods,dselev,devmodes,observable,base endpoint
```

#### A box is laid out

A box's child, from its measure to its place inside the padding and the
border.

```mermaid
flowchart LR
    box["widgets/<br>box.py"]
    measure["layout/<br>measure.py"]
    engine["layout/<br>layout_engine.py"]
    alignment["layout/<br>alignment.py"]

    box -- "measures its child" --> measure
    box -- "insets its child by the padding and the border, and places it" --> engine
    engine -- "reads the padding, the border and the alignment" --> box
    box -- "reads where its child sits in the nine points" --> alignment

    classDef endpoint fill:none
    class measure,engine,alignment endpoint
```

#### A box is painted

One paint of a box, from its recording to the pixels on the canvas.

```mermaid
flowchart LR
    box["widgets/<br>box.py"]
    renderer["rendering/<br>background_renderer.py"]
    shadow["rendering/<br>shadow.py"]
    paintcache["rendering/skia/<br>paint_cache.py"]
    theme[the theme]
    canvas[the canvas]
    base[the widget base]

    box -- "records its shadows and background, replayed until they change" --> paintcache
    box -- "drops its recording when its decoration changes" --> paintcache
    paintcache -- "sizes the box's recording to its rect and its reach" --> box
    paintcache -- "marks the box changed after a drop" --> base
    paintcache -- "records the box's recording, and draws it" --> canvas
    box -- "measures how far its shadows reach" --> shadow
    box -- "has its surface drawn" --> renderer
    box -- "has its child clipped to its corners" --> renderer
    renderer -- "reads the decoration and the corner radii" --> box
    renderer -- "resolves each colour in the box's theme" --> theme
    theme -- "refreshes the box, its recording included, at a theme change" --> box
    renderer -- "draws the box's surface" --> canvas
    renderer -- "clips the canvas to the box's corners" --> canvas

    classDef endpoint fill:none
    class theme,canvas,base endpoint
```

#### A point meets a box

A point, from the walk that asks the box to the child or the surface that
takes it.

```mermaid
flowchart LR
    base[the widget base]
    bridge[the dev bridge]
    box["widgets/<br>box.py"]

    base -- "asks the box for the widget under a point" --> box
    box -- "resolves a point inside its clip among its child and its own surface" --> base
    bridge -- "reads the rect the box clips its child to" --> box

    classDef endpoint fill:none
    class base,bridge endpoint
```

#### A back action passes a modifier's box

A back action, from the navigator or the overlay through a modifier's box
to the widget it wraps.

```mermaid
flowchart LR
    askers[the back askers]
    box["widgets/<br>box.py"]
    scope[the back handlers below]

    askers -- "ask a modifier's box, as a route's root or an entry's content, before a back action" --> box
    box -- "hands the question to its child" --> scope

    classDef endpoint fill:none
    class askers,scope endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/box.py` | `Box`, a background, a border and rounded corners on its rect, with shadows behind it, around one aligned child; `ModifierBox`, the `Box` a decoration modifier wraps a widget in |
| `rendering/background_renderer.py` | `BackgroundRenderer`, which draws a box's shadows, background and border, and clips its child to the box's rounded rect |
| `rendering/shadow.py` | `Shadow`, one shadow layer in CSS `box-shadow` terms, and how far a stack of layers reaches past a rect |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's widgets | the widgets that build a box for a surface of their own: `menubar/bar.py`, `overlay/overlay.py` for its backdrop, `overlay/dialogs.py`, `overlay/toast.py`, and a design system's widgets ([MENU_BAR.md](MENU_BAR.md), [OVERLAY.md](OVERLAY.md), [MATERIAL.md](MATERIAL.md)) |
| the box modifiers | the decorations an app gives a widget's box: `modifiers/background.py`, `modifiers/border.py`, `modifiers/corner_radius.py`, `modifiers/shadow.py` and `modifiers/clip.py` ([MODIFIER.md](MODIFIER.md)) |
| the design system's elevation | the shadow layers of each elevation level of a design system: [MATERIAL.md](MATERIAL.md) |
| the dev modes | the layout edit gestures that align a child or move one: `dev/align.py`, `dev/reorder.py` and `dev/landing.py` ([DEV_MODES.md](DEV_MODES.md)) |
| `observable/` | the `State` a decoration follows ([OBSERVABLE.md](OBSERVABLE.md)) |
| the widget base | the rects, the reach, the change mark and the hit resolution every widget has: `widgeting/widget.py` and `widgeting/widget_kernel.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `layout/measure.py` | the measure of a widget's preferred size ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `layout/layout_engine.py` | `LayoutEngine`, the padding, border and placement arithmetic of one single-child container ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `layout/alignment.py` | the nine-point vocabulary a child's place is read in ([LAYOUT.md](LAYOUT.md)) |
| `rendering/skia/paint_cache.py` | `CachedPaintMixin`, the recording a box draws its shadows and background into, drawn again until it is dropped or the rect, the reach or the device scale differ |
| the theme | the colour a decoration names, resolved in the widget's theme, and the refresh of the widgets that read it: `theme/theme.py`, `theme/resolver.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| the canvas | the Skia canvas, with the paints, the shapes and the blur drawn on it: `rendering/skia/color.py`, `rendering/skia/geometry.py` and `rendering/skia/effects.py` |
| the dev bridge | the reading of where a widget is on screen: `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the back askers | the surfaces that ask before a pop or a dismissal: `navigation/navigator.py` and `overlay/overlay.py` ([NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |
| the back handlers below | the widget a box wraps, which may refuse a back action or hand it on: `modifiers/will_pop.py` and `widgeting/widget_builder.py` ([MODIFIER.md](MODIFIER.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- What `BackgroundRenderer` draws for a box stays inside the box's rect,
  except its shadows, which stay inside `shadow_outsets` of the layers.
- `Box._bgcolor`, `_border_color`, `_border_width`, `_corner_radius` and
  `_shadows` are written by their setters in `Box` alone.
- `widgets/box.py`, `rendering/background_renderer.py`,
  `rendering/shadow.py` and `rendering/skia/paint_cache.py` import no design
  system's package.
