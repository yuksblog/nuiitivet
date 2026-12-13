# Theme

## The Theme

A theme holds the colours and the data an app's widgets take from it. The
app switches it while it runs, and each widget that read it follows.

### Structure

#### A theme is built and installed

A theme, from the code that builds it to the manager that holds it.

```mermaid
flowchart LR
    code[the app's code]
    plain["theme/<br>plain_theme.py"]
    dstheme[a design system's theme]
    theme["theme/<br>theme.py"]
    palettes[the generic palettes]
    mbpalette[the menu bar's palette]
    provider[the provider]
    manager["theme/<br>manager.py"]

    code -- "builds a theme" --> plain & dstheme
    code -- "builds a theme with extensions of its own" --> theme
    plain & dstheme -- "fill a theme with their extensions" --> theme
    plain & dstheme -- "fill each generic palette with their tokens" --> palettes & mbpalette
    code -- "installs a theme" --> provider
    provider -- "makes a plain theme when given none or an unknown name" --> plain
    provider -- "keeps the current theme" --> manager

    classDef endpoint fill:none
    class code,dstheme,mbpalette,provider endpoint
```

#### A widget reads the theme

A read, from the widget that asks for the theme to the mark that records
it.

```mermaid
flowchart LR
    readers[the theme readers]
    builder["widgeting/<br>widget_builder.py"]
    theme["theme/<br>theme.py"]
    lookup["widgeting/<br>context_lookup.py"]
    provider[the provider]
    manager["theme/<br>manager.py"]
    dependency["theme/<br>dependency.py"]

    readers -- "read the theme" --> theme
    theme -- "finds the nearest AppScope" --> lookup
    lookup -- "the AppScope a walk ends at" --> provider
    theme -- "reads the current theme of the scope's manager" --> manager
    theme -- "marks the reader" --> dependency
    builder -- "stands a host as the reader while it builds" --> dependency

    classDef endpoint fill:none
    class readers,builder,lookup,provider endpoint
```

#### A leaf keeps a value

A value a leaf resolved from the theme, from its first resolution to the
change that makes it stale.

```mermaid
flowchart LR
    readers[the theme readers]
    dependency["theme/<br>dependency.py"]
    lookup["widgeting/<br>context_lookup.py"]
    provider[the provider]
    manager["theme/<br>manager.py"]

    readers -- "keep a value until the theme changes" --> dependency
    dependency -- "finds the nearest AppScope" --> lookup
    lookup -- "the AppScope a walk ends at" --> provider
    dependency -- "reads how many times the scope's theme changed" --> manager

    classDef endpoint fill:none
    class readers,lookup,provider endpoint
```

#### A colour is resolved

A colour, from the literal or the token that names it to the RGBA it is
painted in.

```mermaid
flowchart LR
    readers[the theme readers]
    window[the window]
    specs[the colour specs]
    plain["theme/<br>plain_theme.py"]
    dstheme[a design system's theme]
    theme["theme/<br>theme.py"]
    manager["theme/<br>manager.py"]

    readers -- "name their colours by tokens" --> plain & dstheme
    window -- "takes a plain token as its default background" --> plain
    readers -- "resolve a colour in the theme they read" --> specs
    window -- "reads the current theme" --> manager
    window -- "resolves its background and its border in that theme" --> specs
    specs -- "asks a token for its colour in the theme" --> plain & dstheme
    plain & dstheme -- "read a token's colour from their extension" --> theme

    classDef endpoint fill:none
    class readers,window,dstheme endpoint
```

#### A generic widget takes its palette

A generic widget, from its palette in the theme to the colours it paints
in.

```mermaid
flowchart LR
    generic[the generic widgets]
    theme["theme/<br>theme.py"]
    palettes[the generic palettes]
    mbpalette[the menu bar's palette]
    specs[the colour specs]

    generic -- "find their palette among the extensions" --> theme
    generic -- "take their colours from their palette" --> palettes & mbpalette
    generic -- "resolve each colour in the theme" --> specs

    classDef endpoint fill:none
    class generic,mbpalette endpoint
```

#### A theme change reaches the readers

A theme change, from the code that switches the theme to the widgets and
the windows that show it.

```mermaid
flowchart LR
    code[the app's code]
    provider[the provider]
    manager["theme/<br>manager.py"]
    dependency["theme/<br>dependency.py"]
    readers[the theme readers]
    window[the window]

    code -- "switches the theme" --> provider
    provider -- "sets the current theme" --> manager
    manager -- "tells the provider of the change" --> provider
    provider -- "invalidates the readers under each root" --> dependency
    dependency -- "refreshes each marked reader" --> readers
    provider -- "redraws each window in the new theme" --> window

    classDef endpoint fill:none
    class code,provider,readers,window endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `theme/theme.py` | `Theme`, the frozen container of a theme's extensions, each a `ThemeExtension`, and `Theme.of`, a widget's read of the theme |
| `theme/manager.py` | `ThemeManager`, the current theme of one provider, with the count of its changes and the one owner it tells |
| `theme/dependency.py` | the mark on each widget that read the theme, the refresh of the marked widgets at each change, and `ThemeKept`, a value a leaf keeps until the next change |
| `theme/plain_theme.py` | `PlainTheme`, the framework's own light and dark themes, with the tokens of `PlainColorRole` |
| the colour specs | a colour as a widget names it, a literal, a token or either with an alpha, and its RGBA in a theme: `theme/types.py`, beside the `ThemeExtension` protocol, and `theme/resolver.py` |
| the generic palettes | the colours a generic widget takes from the theme, each a frozen dataclass of colour specs with neutral defaults: `scrolling/scrollbar_theme_data.py` for the scrollbar and `matplotlib/theme_data.py` for the matplotlib figure |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| a design system's theme | the theme a design system builds, with its own extension and tokens, and each generic palette filled: [MATERIAL.md](MATERIAL.md) |
| the menu bar's palette | the generic palette of the menu bar: `menubar/theme_data.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the provider | the owner of a theme manager, with the `AppScope` of each tree it serves: `runtime/app.py`, and `testing/mount.py` in a widget test ([APP_WINDOW.md](APP_WINDOW.md)) |
| the theme readers | the widgets that read the theme or name its tokens, such as `widgets/text.py`, `widgets/icon.py`, `widgets/editable_text.py`, `rendering/background_renderer.py` for a box, `overlay/dialogs.py`, the generic widgets and a design system's widgets ([TYPOGRAPHY.md](TYPOGRAPHY.md), [TEXT_EDITING.md](TEXT_EDITING.md), [BOX.md](BOX.md), [MATERIAL.md](MATERIAL.md)) |
| `widgeting/widget_builder.py` | the builder, which runs a host's `build()` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/context_lookup.py` | the walk up from a widget to the nearest `AppScope`, remembered on the widget ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | the window, whose background and frame border are resolved outside the widget tree: `runtime/window.py` and `backends/pyglet/gpu_frame.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the generic widgets | the widgets that take their colours from a palette in the theme, each with the style that overrides its palette: `widgets/scrollbar.py` with `scrolling/scrollbar_style.py`, `menubar/bar.py` with `menubar/style.py`, and `matplotlib/figure.py` ([LAYOUT.md](LAYOUT.md), [MENU_BAR.md](MENU_BAR.md)) |

### Sequence

The stages of a theme change, up to the next frame.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant P as the provider
    participant M as theme/<br>manager.py
    participant D as theme/<br>dependency.py
    participant R as the theme readers
    participant W as the window

    C->>P: switches the theme
    P->>M: sets the current theme
    M->>P: tells of the change, already counted
    loop each root an AppScope of the provider serves
        P->>D: invalidates the readers under the root
        loop each marked reader
            alt a build host
                D->>R: rebuilds it
            else a leaf
                D->>R: marks it for layout and repaint
            end
        end
        opt the window's background is a token
            P->>W: resolves the background again
        end
        P->>W: requests a frame
    end
    W->>R: lays out and paints them in the next frame
    R->>D: resolve a kept value again, the change count having moved
```

### Rules

- A colour kept outside the widget tree is resolved again by the provider
  at each change, as a window's token background is.
- Nothing in `theme/` holds a reader but `_reader_stack`, while the
  reader's `build()` runs.
- `PlainTheme` and each design system's theme put every generic palette
  among their theme's extensions: `ScrollbarThemeData`, `MenuBarThemeData`
  and `MatplotlibFigureThemeData`.
- `theme/` and `matplotlib/` import no design system's package.
