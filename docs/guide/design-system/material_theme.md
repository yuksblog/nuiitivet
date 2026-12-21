# Material Theme

`MaterialThemeFactory` is a factory that creates `Theme` objects pre-configured with Material Design 3 color roles derived from a seed color.

!!! note "Import convention"
    `App` and `ThemeFactory` are the public names exported from `nuiitivet.material` for these classes.
    Import and use them by these names throughout your code.

    ```python
    import nuiitivet.material as nv
    ```

    The rest of this guide follows this convention.

## Setting the Theme

Pass a `Theme` to `App` via the `theme` parameter to apply it to the entire application.

### No theme

When `theme` is omitted, `App` applies the default M3 light theme (`#6750A4`).

```python
import nuiitivet.material as nv

nv.App(nv.Window(content=HomeScreen)).run()
```

![No Theme](../../assets/material_theme_no_theme.png)

### Seed color

Pass a different seed color to generate a distinct M3 palette:

```python
import nuiitivet.material as nv

nv.App(nv.Window(content=HomeScreen), theme=nv.ThemeFactory.light("#00639B")).run()
```

![Seed Color](../../assets/material_theme_seed_color.png)

### Dark mode

```python
nv.App(nv.Window(content=HomeScreen), theme=nv.ThemeFactory.dark("#00639B")).run()
```

![Dark Mode](../../assets/material_theme_dark_mode.png)

---

## Tuning the Palette

A seed color does not fully determine the palette. Three further inputs shape
how roles are derived from it. `ThemeFactory.light`, `dark`, `from_seed`, and
`from_seed_pair` accept all of them. The names below also exist as enum
members, `nv.SchemeVariant.VIBRANT` and `nv.SchemeSpec.SPEC_2025`.

### Scheme variant

`variant` selects the algorithm that derives the tonal palettes from the seed. It defaults to `"tonal_spot"`, the M3 default, which keeps colors close to the seed's hue at a moderate chroma.

```python
import nuiitivet.material as nv

nv.App(nv.Window(content=HomeScreen), theme=nv.ThemeFactory.light("#6750A4", variant="vibrant")).run()
```

| Variant | Character |
| --- | --- |
| `"tonal_spot"` | M3 default; moderate chroma near the seed hue |
| `"neutral"` | Near-grayscale, seed hue barely present |
| `"monochrome"` | Pure grayscale |
| `"vibrant"` | Maximum chroma; strongly saturated |
| `"expressive"` | Shifts hue away from the seed for contrast |
| `"fidelity"` / `"content"` | Stays as close to the literal seed color as possible |
| `"rainbow"` / `"fruit_salad"` | Playful multi-hue schemes |

### Contrast level

`contrast_level` accepts a value in `[-1.0, 1.0]` and defaults to `0.0`. Higher values push foreground roles further from their backgrounds, which helps meet accessibility requirements.

```python
nv.App(nv.Window(content=HomeScreen), theme=nv.ThemeFactory.light("#6750A4", contrast_level=0.5)).run()
```

### Color spec

The default colors are those of the 2021 edition of Material 3. Pass
`spec="2025"` for the colors of Material 3 Expressive:

```python
nv.App(nv.Window(content=HomeScreen), theme=nv.ThemeFactory.light("#6750A4", spec="2025")).run()
```

Text in a light theme is then lighter. Surfaces in a dark theme are darker.

`"2025"` works only with the variants `"tonal_spot"`, `"neutral"`, `"vibrant"`
and `"expressive"`. Any other variant raises a `ValueError`. The `"expressive"`
variant is a separate choice, and works with either edition.

---

## Choosing the Component Sizes

```python
import nuiitivet.material as nv

nv.App(
    nv.Window(content=build_root),
    # use this: "desktop" (default), "mobile" or a FormFactor
    theme=nv.ThemeFactory.light("#6750A4", form_factor="mobile"),
).run()
```

![Form Factor](../../assets/material_theme_form_factor.png)

`form_factor` sets how large the controls are. Colors, shapes and font sizes stay the same.

| Form factor | Sizes |
| --- | --- |
| `"desktop"` | The default. The controls of one row are 40dp tall: `TextField`, `SearchBar`, `Button`, `Checkbox`, `RadioButton`, `Switch`. A menu item is 32dp. |
| `"mobile"` | The Material Design 3 sizes, built for touch. A `TextField` is 56dp, and a control smaller than 48dp reserves a 48dp touch target. |

See the full runnable demo: `samples/design-system/material_theme/form_factor.py`

### If a filled text field loses its label

Under `"desktop"` a filled `TextField` shows its label only while the field is empty. A 40dp filled field has no room for a label above the text.

Use `TextFieldStyle.outlined()` to keep the label on the outline, or put a `Text` beside the field.

### Resizing one component in the whole app

Start from a built-in form factor and change one density step. A step takes 4dp off the Material Design 3 height: `0` is 56dp for a `TextField`, `-2` is 48dp.

```python
theme = nv.ThemeFactory.light(
    "#6750A4",
    form_factor=nv.FormFactor.desktop().copy_with(text_field=-2),
)
```

### Resizing one widget

A style's `density` wins over the form factor.

```python
nv.TextField(label="Name", style=nv.TextFieldStyle.outlined().copy_with(density=-2))
```

---

## Switching Themes at Runtime

To switch the active theme, call `App.of(self).set_theme(...)` with a `Theme`
instance or a registered name.

### Light / Dark Toggle

`from_seed_pair` generates both a light and a dark `Theme` from a single seed color. Use a `State[str]` for the button label so it updates reactively without a full rebuild:

```python
import nuiitivet.material as nv

light, dark = nv.ThemeFactory.from_seed_pair("#6750A4")

class HomeScreen(nv.ComposableWidget):
    _is_dark = False

    def on_toggle() -> None:
        next_theme = light if self._is_dark else dark
        nv.App.of(self).set_theme(next_theme)

nv.App(nv.Window(content=HomeScreen), theme=light).run()
```

See the full runnable demo: `samples/design-system/material_theme/light_dark_toggle.py`

### Multiple Themes

When themes are too many to hold in local scope everywhere, register them by name with `app.register_themes(...)` and switch by string key:

```python
import nuiitivet.material as nv

ocean_light, ocean_dark   = nv.ThemeFactory.from_seed_pair("#00639B")
forest_light, forest_dark = nv.ThemeFactory.from_seed_pair("#386A20")

app = nv.App(nv.Window(content=HomeScreen), theme=ocean_light)

# Register before run() — safe before the event loop starts
app.register_themes({
    "ocean-light":  ocean_light,
    "ocean-dark":   ocean_dark,
    "forest-light": forest_light,
    "forest-dark":  forest_dark,
})

app.run()


# Switch from anywhere in the widget tree
nv.App.of(self).set_theme("forest-dark")
```

See the full runnable demo: `samples/design-system/material_theme/multiple_themes.py`

!!! note "Registry keys and `from_seed_pair` names"
    `from_seed_pair` accepts an optional `name` argument, but it assigns the **same** label to both the light and dark `Theme` — no `-light` / `-dark` suffix is appended automatically. The dictionary keys passed to `register_themes` are the actual lookup keys; choose them freely.

    ```python
    light, dark = nv.ThemeFactory.from_seed_pair("#6750A4", name="brand")
    light.name  # "brand"
    dark.name   # "brand"  ← same, not "brand-dark"
    ```

!!! note "`\"light\"` and `\"dark\"` as built-in fallbacks"
    `set_theme("light")` and `set_theme("dark")` are reserved shortcuts. When no theme with that exact name is registered, they fall back to a plain (non-Material) default theme.

    These strings happen to equal the values of `Theme.mode`, but they are separate concepts — one is a registry lookup key, the other is a property of the `Theme` object itself.

---

## Advanced: Color Roles in Custom Widgets

!!! note "Target audience"
    This section is for authors building **custom widgets**. Built-in Material widgets apply color roles automatically; if you are only composing them, you do not need this.

### Reading the current theme

Inside any mounted widget, `Theme.of(self)` returns the active `Theme`:

```python
import nuiitivet.material as nv

theme = nv.Theme.of(self)
is_dark = theme.mode == "dark"
```

!!! warning "A theme read in `__init__` or `on_mount` leaves the widget stuck"
    Read the theme in `build()`. A widget with no `build()` reads it in
    `paint()`.

    A widget that reads in `__init__` and keeps the value paints light for
    good, in a dark app too. A widget that reads in `on_mount` keeps the theme
    it mounted under and ignores every later `set_theme`. Neither case raises
    or logs.

### Applying a color role

Call `theme.extension(MaterialThemeData)` to retrieve M3-specific data, then look up a `ColorRole`:

```python
import nuiitivet.material as nv
from nuiitivet.material.theme.theme_data import MaterialThemeData

mat = nv.Theme.of(self).extension(MaterialThemeData)
if mat is not None:
    surface_color = mat.roles.get(nv.ColorRole.SURFACE_CONTAINER)
```

`ColorRole` also provides a `resolve` shorthand that combines both steps:

```python
color = nv.ColorRole.SURFACE_CONTAINER.resolve(nv.Theme.of(self))  # str | None
```

Both `extension()` and `resolve()` return `None` outside an initialized widget tree (e.g. during construction), so always guard against `None`.

### Example: theme-aware custom widget

```python
import nuiitivet.material as nv


class ThemedCard(nv.ComposableWidget):
    def __init__(self, child: nv.Widget) -> None:
        super().__init__()
        self.child = child

    def build(self) -> nv.Widget:
        bg = nv.ColorRole.SURFACE_CONTAINER.resolve(nv.Theme.of(self)) or "#FFFFFF"
        return nv.Container(color=bg, padding=16, child=self.child)
```

### Available Color Roles

| Group | Roles |
| ----- | ----- |
| Primary | `PRIMARY`, `ON_PRIMARY`, `PRIMARY_CONTAINER`, `ON_PRIMARY_CONTAINER`, `INVERSE_PRIMARY` |
| Secondary | `SECONDARY`, `ON_SECONDARY`, `SECONDARY_CONTAINER`, `ON_SECONDARY_CONTAINER` |
| Tertiary | `TERTIARY`, `ON_TERTIARY`, `TERTIARY_CONTAINER`, `ON_TERTIARY_CONTAINER` |
| Background | `BACKGROUND`, `ON_BACKGROUND` |
| Surface | `SURFACE`, `ON_SURFACE`, `INVERSE_SURFACE`, `INVERSE_ON_SURFACE`, `SURFACE_VARIANT`, `ON_SURFACE_VARIANT` |
| Surface containers | `SURFACE_CONTAINER_LOWEST`, `SURFACE_CONTAINER_LOW`, `SURFACE_CONTAINER`, `SURFACE_CONTAINER_HIGH`, `SURFACE_CONTAINER_HIGHEST` |
| Outline | `OUTLINE`, `OUTLINE_VARIANT` |
| Utility | `SHADOW`, `SCRIM` |
| Error | `ERROR`, `ON_ERROR`, `ERROR_CONTAINER`, `ON_ERROR_CONTAINER` |

---

[API Reference](../../api/material.md#nuiitivet.material.ThemeFactory)
