"""Material Theme factory."""

from __future__ import annotations

from typing import Optional, Tuple

from nuiitivet.matplotlib.theme_data import MatplotlibFigureThemeData
from nuiitivet.menubar.theme_data import MenuBarThemeData
from nuiitivet.scrolling import ScrollbarThemeData
from nuiitivet.theme.theme import Theme
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.form_factor import FormFactor, FormFactorLike, default_form_factor
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.material.theme.palette import from_seed
from nuiitivet.material.theme.scheme_variant import (
    DEFAULT_CONTRAST_LEVEL,
    DEFAULT_SPEC,
    DEFAULT_VARIANT,
    SchemeSpecLike,
    SchemeVariantLike,
)


def _material_menubar_theme_data() -> MenuBarThemeData:
    """Default menu bar palette mapped onto Material color roles.

    Colors are stored as tokens (not resolved RGBA), so the same instance
    resolves to the correct light/dark values against whichever theme is
    active. Under a Material theme these roles make the menubar popups match
    the MD3 ``Menu`` widgets.
    """
    return MenuBarThemeData(
        bar_background=ColorRole.SURFACE_CONTAINER,
        bar_foreground=ColorRole.ON_SURFACE,
        bar_disabled_foreground=(ColorRole.ON_SURFACE, 0.38),
        bar_open_background=ColorRole.SECONDARY_CONTAINER,
        bar_state_layer=ColorRole.ON_SURFACE,
        popup_background=ColorRole.SURFACE,
        popup_foreground=ColorRole.ON_SURFACE,
        popup_accelerator=ColorRole.ON_SURFACE_VARIANT,
        popup_disabled_foreground=ColorRole.ON_SURFACE,
        popup_state_layer=ColorRole.ON_SURFACE,
        popup_divider=ColorRole.OUTLINE_VARIANT,
    )


def _material_scrollbar_theme_data() -> ScrollbarThemeData:
    """Default scrollbar palette mapped onto Material color roles.

    Colors are stored as tokens (not resolved RGBA), so the same instance
    resolves to the correct light/dark values against whichever theme is active.
    """
    return ScrollbarThemeData(
        track=(ColorRole.ON_SURFACE, 0.12),
        thumb=(ColorRole.ON_SURFACE, 0.70),
        thumb_hover=(ColorRole.PRIMARY, 0.90),
        thumb_active=(ColorRole.PRIMARY, 1.0),
    )


def _material_matplotlib_figure_theme_data() -> MatplotlibFigureThemeData:
    """The figure palette mapped onto Material color roles.

    Text and ticks take the on-surface roles, spines the outline variant, and
    the series the primary, tertiary, secondary and error roles in turn; the
    zoom rectangle is drawn in the primary role.
    """
    return MatplotlibFigureThemeData(
        text=ColorRole.ON_SURFACE,
        ticks=ColorRole.ON_SURFACE_VARIANT,
        outline=ColorRole.OUTLINE_VARIANT,
        series=(ColorRole.PRIMARY, ColorRole.TERTIARY, ColorRole.SECONDARY, ColorRole.ERROR),
        legend=ColorRole.SURFACE_CONTAINER,
        rubberband=ColorRole.PRIMARY,
    )


class MaterialThemeFactory:
    """Factory for creating Themes with Material Design configuration."""

    @staticmethod
    def from_seed(
        seed_color: str,
        mode: str = "light",
        name: str = "",
        *,
        variant: SchemeVariantLike = DEFAULT_VARIANT,
        contrast_level: float = DEFAULT_CONTRAST_LEVEL,
        spec: SchemeSpecLike = DEFAULT_SPEC,
        form_factor: Optional[FormFactorLike] = None,
    ) -> Theme:
        """Create a Material theme from a seed color.

        `variant` derives the colors from the seed: `"tonal_spot"`,
        `"neutral"`, `"monochrome"`, `"vibrant"`, `"expressive"`,
        `"fidelity"`, `"content"`, `"rainbow"`, `"fruit_salad"` or a
        `SchemeVariant`. Omitted, it is `"tonal_spot"`.
        `contrast_level` runs from -1.0 to 1.0. Omitted, it is 0.0.
        `spec` is the edition of the Material 3 color spec: `"2021"`,
        `"2025"` or a `SchemeSpec`. Omitted, it is `"2021"`.
        `form_factor` sets the component sizes: `"desktop"`, `"mobile"` or a
        `FormFactor`. Omitted, it is `"desktop"`.

        Raises:
            ValueError: If `seed_color` is not a valid color, `contrast_level`
                is out of range, `variant`, `spec` or `form_factor` is an
                unknown name, or `spec` does not define `variant`.
        """
        roles = from_seed(
            seed_color, dark=(mode == "dark"), variant=variant, contrast_level=contrast_level, spec=spec
        )

        resolved_form_factor = default_form_factor() if form_factor is None else FormFactor.of(form_factor)
        material_data = MaterialThemeData(roles=roles, form_factor=resolved_form_factor)
        return Theme(
            mode=mode,
            extensions=[
                material_data,
                _material_scrollbar_theme_data(),
                _material_menubar_theme_data(),
                _material_matplotlib_figure_theme_data(),
            ],
            name=name,
        )

    @staticmethod
    def light(
        seed_color: str,
        *,
        variant: SchemeVariantLike = DEFAULT_VARIANT,
        contrast_level: float = DEFAULT_CONTRAST_LEVEL,
        spec: SchemeSpecLike = DEFAULT_SPEC,
        form_factor: Optional[FormFactorLike] = None,
    ) -> Theme:
        """Create the light Material theme of a seed color; see :meth:`from_seed`."""
        return MaterialThemeFactory.from_seed(
            seed_color,
            mode="light",
            variant=variant,
            contrast_level=contrast_level,
            spec=spec,
            form_factor=form_factor,
        )

    @staticmethod
    def dark(
        seed_color: str,
        *,
        variant: SchemeVariantLike = DEFAULT_VARIANT,
        contrast_level: float = DEFAULT_CONTRAST_LEVEL,
        spec: SchemeSpecLike = DEFAULT_SPEC,
        form_factor: Optional[FormFactorLike] = None,
    ) -> Theme:
        """Create the dark Material theme of a seed color; see :meth:`from_seed`."""
        return MaterialThemeFactory.from_seed(
            seed_color,
            mode="dark",
            variant=variant,
            contrast_level=contrast_level,
            spec=spec,
            form_factor=form_factor,
        )

    @staticmethod
    def from_seed_pair(
        seed_color: str,
        name: str = "",
        *,
        variant: SchemeVariantLike = DEFAULT_VARIANT,
        contrast_level: float = DEFAULT_CONTRAST_LEVEL,
        spec: SchemeSpecLike = DEFAULT_SPEC,
        form_factor: Optional[FormFactorLike] = None,
    ) -> Tuple[Theme, Theme]:
        """Create light and dark themes from a seed color."""
        return (
            MaterialThemeFactory.from_seed(
                seed_color,
                mode="light",
                name=name,
                variant=variant,
                contrast_level=contrast_level,
                spec=spec,
                form_factor=form_factor,
            ),
            MaterialThemeFactory.from_seed(
                seed_color,
                mode="dark",
                name=name,
                variant=variant,
                contrast_level=contrast_level,
                spec=spec,
                form_factor=form_factor,
            ),
        )
