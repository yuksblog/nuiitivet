# Box

## Box

A box gives a widget a painted surface: a background, a border and rounded
corners on its rect, with shadows behind it. It holds one child inside its
padding and its border.

### Structure

The roles of a box, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    dswidgets[the design system's widgets]
    theme[the theme]
    skia[the Skia binding]
    base[the widget base]
    layout[the layout]
    handlers[the back handlers]
    subgraph B[a box]
        box["widgets/<br>box.py"]
        painter[the painter]
    end

    box --> painter

    callers --> B
    B <--> dswidgets
    B --> theme
    B --> skia
    B --> base
    B --> layout
    B --> handlers

    classDef endpoint fill:none
    class callers,dswidgets,theme,skia,base,layout,handlers endpoint
```

| Box | Role |
| --- | --- |
| `widgets/box.py` | `Box`, the widget that paints a surface around one aligned child, built directly or as the `ModifierBox` a decoration modifier wraps a widget in |
| the painter | the drawing of a box's rounded rect on the canvas, as its shadows, background and border or as the clip of its child, the shadows and background replayed from a recording until the box drops it: `rendering/background_renderer.py` and `rendering/skia/paint_cache.py` |
| the callers | the code that builds a box, sets its decoration, or asks it before a back action, such as the app's code, `modifiers/background.py` and `navigation/navigator.py` ([MODIFIER.md](MODIFIER.md), [MENU_BAR.md](MENU_BAR.md), [OVERLAY.md](OVERLAY.md), [NAVIGATION.md](NAVIGATION.md)) |
| the design system's widgets | the widgets of a design system that build a box or are one, and call or override its draw steps ([MATERIAL.md](MATERIAL.md)) |
| the theme | the theme a colour of the decoration is resolved in, which drops the recording of a box that read it at a theme change: `theme/theme.py` and `theme/resolver.py` ([THEME.md](THEME.md)) |
| the Skia binding | the canvas a box draws on, the offscreen surface its recording is kept in, and the paints and shapes drawn: `rendering/skia/skia_module.py`, `rendering/skia/color.py`, `rendering/skia/geometry.py` and `rendering/skia/effects.py`, over skia-python on the desktop and `backends/web/skia.py` in the browser ([WEB_TARGET.md](WEB_TARGET.md)) |
| the widget base | the base every widget shares, which holds a box's child, follows the `State`s of its decoration, tells the containers above that its reach changed and asks for a repaint: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py` and `widgeting/widget_binding.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the layout | the measure of a box's child and the padding, border and placement arithmetic of its place: `layout/measure.py` and `layout/layout_engine.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the back handlers | the widget a `ModifierBox` wraps, which answers `handle_back_event`: it may refuse a back action or hand it on to its own child ([MODIFIER.md](MODIFIER.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- `widgets/box.py`, `rendering/background_renderer.py` and
  `rendering/skia/paint_cache.py` import no design system's package.
- A `Box`'s `_bgcolor`, `_border_color`, `_border_width`, `_corner_radius`
  and `_shadows` are written by the methods `widgets/box.py` defines alone.
- The painter resolves each colour it draws through `Theme.of` on its box.
- The painter draws nothing outside the box's rect but its shadows. The
  shadows stay inside the reach `shadow_outsets` measures for their layers.
