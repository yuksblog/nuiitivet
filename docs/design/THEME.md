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
    provider[the provider]
    manager["theme/<br>manager.py"]

    code -- "builds a theme" --> plain & dstheme
    code -- "builds a theme with extensions of its own" --> theme
    plain & dstheme -- "fill a theme with their extensions" --> theme
    plain & dstheme -- "fill each generic palette with their tokens" --> palettes
    code -- "installs a theme" --> provider
    provider -- "makes a plain theme when given none or an unknown name" --> plain
    provider -- "keeps the current theme" --> manager

    classDef endpoint fill:none
    class code,dstheme,provider endpoint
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
    specs[the colour specs]

    generic -- "find their palette among the extensions" --> theme
    generic -- "take their colours from their palette" --> palettes
    generic -- "resolve each colour in the theme" --> specs

    classDef endpoint fill:none
    class generic endpoint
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
    builder["widgeting/<br>widget_builder.py"]
    window[the window]
    settle[the settle]

    code -- "switches the theme" --> provider
    provider -- "sets the current theme" --> manager
    manager -- "tells the provider of the change" --> provider
    provider -- "invalidates the readers under each root" --> dependency
    dependency -- "marks each leaf reader for layout and repaint" --> readers
    dependency -- "queues a rebuild of each host that read the theme" --> builder
    provider -- "has each window show the new theme" --> window
    window -- "runs the queued rebuilds at the next frame start" --> builder
    settle -- "runs the queued rebuilds before its layout" --> builder

    classDef endpoint fill:none
    class code,provider,readers,builder,window,settle endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `theme/theme.py` | `Theme`, the frozen container of a theme's extensions, each a `ThemeExtension`, and `Theme.of`, a widget's read of the theme |
| `theme/manager.py` | `ThemeManager`, the current theme of one provider, with the count of its changes and the one owner it tells |
| `theme/dependency.py` | the mark on each widget that read the theme, the refresh of the marked widgets at each change, and `ThemeKept`, a value a leaf keeps until the next change |
| `theme/plain_theme.py` | `PlainTheme`, the framework's own light and dark themes, with the tokens of `PlainColorRole` |
| the colour specs | a colour as a widget names it, a literal, a token or either with an alpha, and its RGBA in a theme: `theme/types.py`, beside the `ThemeExtension` protocol, and `theme/resolver.py` |
| the generic palettes | the colours a generic widget takes from the theme, each a frozen dataclass of colour specs with neutral defaults, such as `scrolling/scrollbar_theme_data.py` for the scrollbar, `matplotlib/theme_data.py` for the matplotlib figure and `menubar/theme_data.py` for the menu bar |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| a design system's theme | the theme a design system builds, with its own extension and tokens, and each generic palette filled: [MATERIAL.md](MATERIAL.md) |
| the provider | the owner of a theme manager, with the `AppScope` of each tree it serves: `runtime/app.py`, and `testing/mount.py` in a widget test ([APP_WINDOW.md](APP_WINDOW.md), [TESTING.md](TESTING.md)) |
| the theme readers | the widgets that read the theme or name its tokens, such as `widgets/text.py`, `widgets/icon.py`, `widgets/editable_text.py`, `rendering/background_renderer.py` for a box, `overlay/dialogs.py`, the generic widgets and a design system's widgets ([TYPOGRAPHY.md](TYPOGRAPHY.md), [TEXT_EDITING.md](TEXT_EDITING.md), [BOX.md](BOX.md), [MATERIAL.md](MATERIAL.md)) |
| `widgeting/widget_builder.py` | the builder, which runs a host's `build()` and holds the rebuilds queued for the next frame start ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/context_lookup.py` | the walk up from a widget to the nearest `AppScope`, remembered on the widget ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | the window, whose background and frame border are resolved outside the widget tree: `runtime/window.py` and `backends/pyglet/gpu_frame.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the settle | the pass a dev bridge action or a test runs to bring the tree up to date outside a frame: `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the generic widgets | the widgets that take their colours from a palette in the theme, and the styles that override a palette where a widget has one: `widgets/scrollbar.py` with `scrolling/scrollbar_style.py`, `menubar/bar.py` with `menubar/style.py`, and `matplotlib/figure.py` ([LAYOUT.md](LAYOUT.md), [MENU_BAR.md](MENU_BAR.md)) |

### Sequence

The stages of a theme change, up to the next frame.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant P as the provider
    participant M as theme/<br>manager.py
    participant D as theme/<br>dependency.py
    participant R as the theme readers
    participant B as widgeting/<br>widget_builder.py
    participant W as the window
    participant S as the settle

    C->>P: switches the theme
    P->>M: sets the current theme
    M->>P: tells of the change, already counted
    loop each root an AppScope of the provider serves
        P->>D: invalidates the readers under the root
        loop each marked reader
            alt a host
                D->>B: queues its rebuild for the next frame start
            else a leaf
                D->>R: marks it for layout and repaint
            end
        end
        opt the window's background is a token
            P->>W: resolves the background again
        end
        P->>W: requests a frame
    end
    alt in an app
        W->>B: runs the queued rebuilds at the next frame start
        W->>R: lays out and paints the readers in the next frame
    else in a widget test
        S->>B: runs the queued rebuilds before its layout
        S->>R: lays out the readers
    end
    R->>D: resolve a kept value again, the change count having moved
```

### Rules

- The provider's change handler has the owner of each colour kept outside
  the widget tree resolve it again, as a window resolves its token
  background.
- Nothing in `theme/` holds a reader but `_reader_stack`, while the
  reader's `build()` runs.
- `PlainTheme` and each design system's theme put every generic palette
  among their theme's extensions: `ScrollbarThemeData`, `MenuBarThemeData`
  and `MatplotlibFigureThemeData`.
- `theme/` and `matplotlib/` import no design system's package.
