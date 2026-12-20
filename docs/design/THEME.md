# Theme

## Theme

A theme gives an app's widgets the colours and the data they are drawn
with. The app switches it while it runs, and every widget that read it
follows.

### Structure

The roles of a theme, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    ds[a design system]
    provider[the provider]
    palettes[the palettes]
    subgraph T[the theme]
        theme["theme/<br>theme.py"]
        manager["theme/<br>manager.py"]
        dependency["theme/<br>dependency.py"]
        plain["theme/<br>plain_theme.py"]
        resolver["theme/<br>resolver.py"]
    end

    theme --> dependency
    manager --> theme
    plain --> theme
    resolver --> plain

    callers <--> T
    ds <--> T
    provider <--> T
    T --> palettes
    ds --> palettes

    classDef endpoint fill:none
    class callers,ds,provider,palettes endpoint
```

| Box | Role |
| --- | --- |
| `theme/theme.py` | `Theme`, the frozen container of the extensions a theme is made of, one of each type, which a widget reads from its nearest `AppScope` through `Theme.of` |
| `theme/manager.py` | `ThemeManager`, the current theme of one provider, which counts its changes and tells the provider of each |
| `theme/dependency.py` | what a theme change undoes for a widget: the mark on each reader, the invalidation of the marked readers under a root, and `ThemeKept`, a value a widget keeps until the next change |
| `theme/plain_theme.py` | `PlainTheme`, the framework's own light and dark themes, whose colours are the tokens of `PlainColorRole` |
| `theme/resolver.py` | a colour as a widget names it, a literal, a token or either with an alpha, turned into its RGBA in a theme |
| the callers | the code that builds a theme, reads it or resolves a colour in it, which a change marks for layout and repaint or queues for a rebuild, such as the app's code, `widgets/text.py`, `runtime/window.py` and the builder in `widgeting/widget_builder.py`, which stands a host as the reader while its `build()` runs ([TYPOGRAPHY.md](TYPOGRAPHY.md), [APP_WINDOW.md](APP_WINDOW.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| a design system | the theme a design system builds with an extension and tokens of its own, whose tokens the resolver asks for their colour ([MATERIAL.md](MATERIAL.md)) |
| the provider | the owner of a theme manager, which installs and switches the theme and has the readers under each root invalidated at a change, and the walk up to the `AppScope` a read resolves against: `runtime/app.py`, `testing/mount.py` in a widget test, and `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md), [TESTING.md](TESTING.md)) |
| the palettes | the colours of each widget of no design system, which a theme carries among its extensions, with neutral defaults: `scrolling/scrollbar_theme_data.py`, `menubar/theme_data.py` and `matplotlib/theme_data.py` |

### Rules

- `theme/` imports no design system's package.
- Nothing in `theme/` holds a reader past the call that marks or
  invalidates it, but `_reader_stack`, which holds a build host while its
  `build()` runs.
- `PlainTheme` and each design system's theme put among their extensions
  the palette of every widget of no design system, such as
  `ScrollbarThemeData` and `MenuBarThemeData`.
