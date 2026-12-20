# Typography

## Typography

Typography draws a string as lines of glyphs, in the metrics of a
type-scale role and the colour and family of a style. The glyphs come from
the fonts the platform offers or from font files the app registers.

### Structure

The roles of typography, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    dswidgets[the design system's widgets]
    rest[the rest of the framework]
    skia[the Skia binding]
    os[the operating system]
    subgraph T[typography]
        text[the text]
        config[the font configuration]
        fontpath[the font path]
    end

    text --> fontpath
    config --> fontpath

    callers --> T
    T <--> dswidgets
    T --> rest
    T --> skia
    T --> os

    classDef endpoint fill:none
    class callers,dswidgets,rest,skia,os endpoint
```

| Box | Role |
| --- | --- |
| the text | `TextBase`, the widget that draws a string or a `State` of one in lines inside its box: `widgets/text.py` |
| the font configuration | `Fonts`, the namespace through which the app sets the default family and registers font files at startup: `rendering/fonts.py` |
| the font path | the typeface a family and a weight resolve to, kept for the process, in which every drawer of text measures and draws a string: `rendering/skia/font.py` |
| the callers | the code that configures the fonts, builds a text, or measures and draws text in typefaces of the font path, such as the app's code, `overlay/toast.py` and `widgets/editable_text.py` ([TEXT_EDITING.md](TEXT_EDITING.md), [DEV_MODES.md](DEV_MODES.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the design system's widgets | the widgets a design system adds that build a text, recolour it, answer the style it draws with, or draw text in typefaces of their own ([MATERIAL.md](MATERIAL.md)) |
| the rest of the framework | the framework's other code that the text and the font path call, such as `theme/resolver.py`, `observable/` and `widgets/semantics.py` ([THEME.md](THEME.md), [OBSERVABLE.md](OBSERVABLE.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the Skia binding | the canvas a text draws on, and the typefaces, fonts and text blobs the font path makes: `rendering/skia/color.py`, `rendering/skia/geometry.py` and `rendering/skia/skia_module.py`, over skia-python on the desktop and `backends/web/skia.py` in the browser ([WEB_TARGET.md](WEB_TARGET.md)) |
| the operating system | the user's UI language, which orders the default font families |

### Rules

- `widgets/text.py`, `rendering/fonts.py` and `rendering/skia/font.py`
  import no design system's package.
- `TextBase._style` is written by its constructor and by the design
  system's widget that built the text, to recolour it.
- A recolour puts a new style object in `TextBase._style` and invalidates
  the text.
- `TextBase._type_scale` is written by its constructor alone.
