# Box

## The Box

A box gives a widget a painted surface: a background, a border and rounded
corners on its rect, with shadows behind it. It holds one child inside its
padding and its border.

### Structure

#### A box is decorated

A decoration, from the code that gives it to the box that keeps it or wraps
a widget for it.

```mermaid
flowchart LR
    code[the app's code]
    builders[the framework's widgets]
    boxmods[the decoration modifiers]
    dselev[the design system's elevation]
    box["widgets/<br>box.py"]
    shadow["rendering/<br>shadow.py"]
    base[the widget base]

    code & builders -- "build a box with a surface, or set its decoration" --> box
    code -- "applies a decoration modifier" --> boxmods
    boxmods -- "decorate a widget's box, or wrap the widget in one" --> box
    code & dselev -- "build shadow layers" --> shadow
    box -- "drops the layers that draw nothing" --> shadow
    box -- "follows a State given for a decoration" --> base
    box -- "takes the cross alignment of the widget it wraps" --> base

    classDef endpoint fill:none
    class code,builders,boxmods,dselev,base endpoint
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
    base[the widget base]

    box -- "measures its child" --> measure
    box -- "works out its child's place and its own size" --> engine
    engine -- "reads the padding, the border and the alignment" --> box
    box -- "reads where its child sits in the nine points" --> alignment
    box -- "lays its child out at its place" --> base
    box -- "marks itself for layout when its alignment changes" --> base

    classDef endpoint fill:none
    class measure,engine,alignment,base endpoint
```

#### A box is painted

One paint of a box, from its surface to its child on the canvas.

```mermaid
flowchart LR
    dswidgets[a design system's widgets]
    box["widgets/<br>box.py"]
    paintcache["rendering/skia/<br>paint_cache.py"]
    renderer["rendering/<br>background_renderer.py"]
    theme[the theme]
    canvas[the canvas]
    base[the widget base]

    dswidgets -- "paint a surface of their own through the box's draw steps" --> box
    box -- "records its shadows and background, or draws their recording" --> paintcache
    paintcache -- "sizes the recording to the box's rect and its reach" --> box
    paintcache -- "draws the recording on the canvas" --> canvas
    box -- "has its surface drawn" --> renderer
    box -- "has its child clipped to its corners" --> renderer
    renderer -- "reads the decoration and the corner radii" --> box
    renderer -- "resolves each colour in the box's theme" --> theme
    renderer -- "draws the box's surface" --> canvas
    renderer -- "clips the canvas to the box's corners" --> canvas
    box -- "saves the canvas around its child's clip" --> canvas
    box -- "paints its child at its place" --> base

    classDef endpoint fill:none
    class dswidgets,theme,canvas,base endpoint
```

#### A box's reach is reported

A box's reach, from its shadows to the containers above that read it.

```mermaid
flowchart LR
    box["widgets/<br>box.py"]
    shadow["rendering/<br>shadow.py"]
    base[the widget base]

    box -- "measures how far its shadows reach" --> shadow
    base -- "asks how far the box paints past its rect" --> box
    box -- "tells the containers above that its reach changed" --> base

    classDef endpoint fill:none
    class base endpoint
```

#### A box's recording is dropped

A box's recording, from the change that outdates it to the mark that has
the box painted again.

```mermaid
flowchart LR
    box["widgets/<br>box.py"]
    paintcache["rendering/skia/<br>paint_cache.py"]
    theme[the theme]
    base[the widget base]

    box -- "drops its recording when its decoration changes" --> paintcache
    theme -- "drops the recording of a box that read it, at a theme change" --> paintcache
    paintcache -- "marks the box changed after a drop" --> base

    classDef endpoint fill:none
    class theme,base endpoint
```

#### A point meets a box

A point, from the walk that asks the box to the child or the surface that
takes it.

```mermaid
flowchart LR
    base[the widget base]
    box["widgets/<br>box.py"]

    base -- "asks the box for the widget under a point" --> box
    box -- "hands the walk only a point inside its clip" --> base
    base -- "asks whether the box's painted surface takes the point" --> box

    classDef endpoint fill:none
    class base endpoint
```

#### A box's clip is read

A box's clip, from the box to the dev bridge that reports where a widget
shows.

```mermaid
flowchart LR
    bridge[the dev bridge]
    box["widgets/<br>box.py"]

    bridge -- "reads the rect the box clips its child to" --> box

    classDef endpoint fill:none
    class bridge endpoint
```

#### A layout edit meets a box

A layout edit gesture, from the dev modes to the box it aligns a child in
or looks through.

```mermaid
flowchart LR
    devmodes[the dev modes]
    box["widgets/<br>box.py"]

    devmodes -- "read how a box places its child" --> box
    devmodes -- "see through a modifier's box to the widget it wraps" --> box

    classDef endpoint fill:none
    class devmodes endpoint
```

#### A back action passes a modifier's box

A back action, from the navigator or the overlay through a modifier's box
to the widget it wraps.

```mermaid
flowchart LR
    askers[the back askers]
    box["widgets/<br>box.py"]
    scope[the back handlers]

    askers -- "ask a modifier's box before a pop or a dismissal" --> box
    box -- "hands the question to its child" --> scope

    classDef endpoint fill:none
    class askers,scope endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/box.py` | `Box`, the widget that paints a surface around one aligned child, and `ModifierBox`, the `Box` a decoration modifier wraps a widget in |
| `rendering/background_renderer.py` | `BackgroundRenderer`, which draws a box's shadows, background and border, and clips its child to the box's rounded rect |
| `rendering/shadow.py` | `Shadow`, one shadow layer in CSS `box-shadow` terms, and how far a stack of layers reaches past a rect |
| `rendering/skia/paint_cache.py` | `CachedPaintMixin`, the recording of a box's shadows and background, drawn in their place until it is dropped |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's widgets | the widgets that build a box for a surface of their own, or are one, such as `widgets/clickable.py`, `menubar/bar.py` and a design system's widgets ([MENU_BAR.md](MENU_BAR.md), [MATERIAL.md](MATERIAL.md)) |
| the decoration modifiers | the modifiers that set a decoration on a widget's box, or wrap the widget in one, such as `modifiers/background.py`, `modifiers/shadow.py` and `modifiers/clip.py` ([MODIFIER.md](MODIFIER.md)) |
| a design system's widgets | the widgets of a design system that draw the box's surface on a rect of their own, such as its buttons: [MATERIAL.md](MATERIAL.md) |
| the design system's elevation | the shadow layers of each elevation level of a design system: [MATERIAL.md](MATERIAL.md) |
| the widget base | the base every widget shares, the box's own and its child's, which lays a widget out, paints it, resolves a point, follows its `State`s, keeps its reach and marks it changed: `widgeting/widget.py`, `widgeting/widget_kernel.py` and `widgeting/widget_binding.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `layout/measure.py` | the one path a widget's measurement is kept and reused through ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `layout/layout_engine.py` | `LayoutEngine`, the padding, border and placement arithmetic of one single-child container ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `layout/alignment.py` | the nine-point vocabulary a child's place is read in ([LAYOUT.md](LAYOUT.md)) |
| the theme | the colour a decoration names, resolved in the widget's theme, and the refresh of the widgets that read it: `theme/theme.py`, `theme/resolver.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| the canvas | the Skia canvas and the offscreen surface, with the paints, the shapes and the blur drawn on them: `rendering/skia/skia_module.py`, `rendering/skia/color.py`, `rendering/skia/geometry.py` and `rendering/skia/effects.py` |
| the dev bridge | the reading of where a widget is on screen: `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the dev modes | the layout edit gestures that align a child or move one: `dev/align.py`, `dev/reorder.py` and `dev/landing.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the back askers | the surfaces that ask before a pop or a dismissal: `navigation/navigator.py` and `overlay/overlay.py` ([NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |
| the back handlers | the widget a box wraps, which may refuse a back action or hand it on: `modifiers/will_pop.py` and `widgeting/widget_builder.py` ([MODIFIER.md](MODIFIER.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- What `BackgroundRenderer` draws for a box stays inside the box's rect,
  except its shadows, which stay inside `shadow_outsets` of the layers.
- Each colour `BackgroundRenderer` draws for a box is resolved through
  `Theme.of` on the box.
- `Box._bgcolor`, `_border_color`, `_border_width`, `_corner_radius` and
  `_shadows` are written by `Box`'s own methods alone. Any other code sets
  them through their setters.
- `widgets/box.py`, `rendering/background_renderer.py`,
  `rendering/shadow.py` and `rendering/skia/paint_cache.py` import no design
  system's package.
