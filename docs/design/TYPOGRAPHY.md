# Typography

## The Text

The text widget draws a string in lines inside its box, in the metrics of a
type-scale role and the colour and family of a style. Its glyphs come from
the fonts the platform offers or from font files the app registers.

### Structure

#### A text is built and restyled

A text, from the code that builds it to the role and the style it is given.

```mermaid
flowchart LR
    code[the app's code]
    builders[the framework's widgets]
    dswidgets[the design system's text components]
    dsstyle[the design system's text style]
    dev[the dev modes]
    text["widgets/<br>text.py"]
    token["theme/<br>type_scale.py"]
    tstyle["widgets/<br>text_style.py"]

    code & builders & dswidgets -- "build a text with a role, a style and its line options" --> text
    code & builders & dswidgets -- "pick a role, or make a token" --> token
    builders -- "build a style" --> tstyle & dsstyle
    code & dswidgets -- "build a style" --> dsstyle
    dswidgets -- "replaces a text's style to recolour it" --> text
    dev -- "reads which keyword of a text takes a role, and the role in effect" --> text
    dev -- "lists the roles to pick from" --> token

    classDef endpoint fill:none
    class code,builders,dswidgets,dsstyle,dev endpoint
```

#### A text is measured and painted

One measure and one paint of a text, from the frame that asks for them to
the glyphs on the canvas.

```mermaid
flowchart LR
    frame[the frame]
    text["widgets/<br>text.py"]
    token["theme/<br>type_scale.py"]
    tstyle["widgets/<br>text_style.py"]
    dswidgets[the design system's text components]
    breaks[the line break table]
    font["rendering/skia/<br>font.py"]
    theme[the theme]
    canvas[the canvas]
    reach["widgeting/<br>paint_reach.py"]

    frame -- "measures its preferred size" --> text
    frame -- "paints it, or replays its recording" --> text
    text -- "reads its role's metrics" --> token
    text -- "reads the colour and the family of its style" --> tstyle
    text -- "asks for the default style of a text given none" --> dswidgets
    text -- "reads where a line may not break" --> breaks
    text -- "measures and shapes its lines in a typeface" --> font
    text -- "resolves its colour in its theme" --> theme
    theme -- "re-measures and repaints it at a theme change" --> text
    text -- "draws its lines" --> canvas
    text -- "records how far its glyphs reach past its rect" --> reach

    classDef endpoint fill:none
    class frame,dswidgets,breaks,theme,canvas,reach endpoint
```

#### A text follows its label

A `State` label, from the mount that subscribes to it to the layout each new
value asks for.

```mermaid
flowchart LR
    base[the widget base]
    text["widgets/<br>text.py"]
    observable[observable/]
    probe[the dev profiler]

    base -- "mounts and unmounts it" --> text
    text -- "subscribes to a State label while mounted" --> observable
    observable -- "each new value" --> text
    text -- "asks for a layout at each new value" --> base
    text -- "counts each new value" --> probe

    classDef endpoint fill:none
    class base,observable,probe endpoint
```

#### A text is read aloud

What a text says, from the tree that asks for it to the node the text
builds.

```mermaid
flowchart LR
    semantics[the semantics]
    text["widgets/<br>text.py"]

    semantics -- "asks what the text says" --> text
    text -- "attaches a node that says its label" --> semantics

    classDef endpoint fill:none
    class semantics endpoint
```

#### A typeface is resolved

A typeface, from the font configuration and the code that draws text, to
the Skia binding.

```mermaid
flowchart LR
    code[the app's code]
    fonts["rendering/<br>fonts.py"]
    text["widgets/<br>text.py"]
    icon[the design system's icon]
    drawers[the other text drawers]
    font["rendering/skia/<br>font.py"]
    os[the operating system]
    skia[the Skia binding]

    code -- "configures the fonts at startup" --> fonts
    fonts -- "hands on the default family and the font files" --> font
    text & icon & drawers -- "take their typefaces, measures and blobs" --> font
    icon -- "hands its typeface cache to the tests' reset" --> font
    font -- "reads the UI language" --> os
    font -- "makes the typefaces, fonts and blobs it hands out" --> skia

    classDef endpoint fill:none
    class code,icon,drawers,os,skia endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/text.py` | `TextBase`, a string laid out in lines inside its box and painted in its role's metrics and its style's colour and family |
| `theme/type_scale.py` | `TypeScaleToken`, the font size, line height, weight and tracking of one type-scale role, and `TypeScale`, the baseline roles |
| `widgets/text_style.py` | `TextStyle`, the colour and the font family of a text, and `TextStyleProtocol`, the two a text reads from any style |
| `rendering/fonts.py` | `Fonts`, the app's font configuration: the default family and the registered font files |
| `rendering/skia/font.py` | the font path: the typeface of a family and a weight, cached for the process, and the measures and the shaped blob of a string |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's widgets | the framework's widgets that build a text of their own: `overlay/dialogs.py`, `overlay/toast.py`, `menubar/bar.py` and `dev/error_overlay.py` ([MENU_BAR.md](MENU_BAR.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the design system's text components | the design system's text, a `TextBase` subclass whose default style is its theme's, and the widgets that build texts in its roles and recolour them: [MATERIAL.md](MATERIAL.md) |
| the design system's text style | the design system's style of a text, which satisfies `TextStyleProtocol`: [MATERIAL.md](MATERIAL.md) |
| the dev modes | layout edit mode's choices for a widget, which offer the roles a text can take: `dev/presets.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the frame | the layout and the paint of a frame: `layout/measure.py`, which measures a widget's preferred size, `layout/layout_utils.py`, which paints a container's children or replays their recordings, and `widgeting/paint_replay.py`, where a paint is declared safe to replay ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [PAINT_CACHE.md](PAINT_CACHE.md)) |
| the line break table | the Unicode line break classes a line may not start or end on: `widgets/_line_break_data.py` |
| the theme | the colour a style names, resolved in the text's theme, and the refresh of the widgets that read it: `theme/theme.py`, `theme/resolver.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| the canvas | the Skia canvas the lines are drawn on, with the paint of their colour and the rect of their clip: `rendering/skia/color.py` and `rendering/skia/geometry.py` |
| `widgeting/paint_reach.py` | `DrawnReach`, what one paint drew past its rect ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the widget base | the mount, the unmount and the layout request every widget has: `widgeting/widget.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State` a label may be, subscribed through `ReadOnlyStateProtocol` in `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the dev profiler | the count of the `State` values delivered to each widget: `widgeting/binding_probe.py` |
| the semantics | what assistive technology is told of each widget: `runtime/semantics_tree.py`, which asks a widget for its node, and `widgets/semantics.py`, the node ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the design system's icon | the design system's icon, a glyph of an icon font it ships: [MATERIAL.md](MATERIAL.md) |
| the other text drawers | the code that draws text without a `TextBase`: `widgets/editable_text.py`, the dev tools' text on the glass in `dev/hud.py`, `dev/comment_overlay.py`, `dev/inline_field.py`, `dev/layout_edit_overlay.py` and `dev/action_overlay.py`, and a design system's text fields, search bars, date pickers and sliders ([TEXT_EDITING.md](TEXT_EDITING.md), [DEV_MODES.md](DEV_MODES.md), [MATERIAL.md](MATERIAL.md)) |
| the operating system | the user's UI language |
| the Skia binding | the typefaces, the fonts and the text blobs: skia-python on the desktop and `backends/web/skia.py` in the browser, reached through `rendering/skia/skia_module.py` ([WEB_TARGET.md](WEB_TARGET.md), [PAINT_CACHE.md](PAINT_CACHE.md)) |

### Rules

- `rendering/fonts.py`, `rendering/skia/font.py`, `theme/type_scale.py`,
  `widgets/text.py` and `widgets/text_style.py` import no design system's
  package.
- `TextBase._style` is written by its constructor and by a design system's
  widgets that recolour their label. A recolour puts a new style object
  there.
- `TextBase._type_scale` is written by its constructor alone.
- `TextBase` breaks its lines in `preferred_size` and in `paint` with one
  measure: the advance width in the typeface, the size and the tracking its
  blobs are made with.
- `paint` stacks the lines of a `TextBase` in the line boxes
  `preferred_size` counts, each its role's `line_height` tall.
- A typeface that `get_typeface`, `typeface_from_file` or
  `typeface_from_bytes` returns stays alive until the process ends.
