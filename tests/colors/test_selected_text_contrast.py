"""Selected text stays readable whatever scheme the theme derives."""

import pytest

from nuiitivet.colors.utils import contrast_ratio
from nuiitivet.material.styles.search_bar_style import SearchBarStyle
from nuiitivet.material.styles.text_field_style import TextFieldStyle
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.theme.scheme_variant import SPEC_2025_VARIANTS, SchemeSpec, SchemeVariant
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.types import ColorSpec

SCHEMES = [(SchemeSpec.SPEC_2021, variant) for variant in SchemeVariant] + [
    (SchemeSpec.SPEC_2025, variant) for variant in SPEC_2025_VARIANTS
]


def _seen(color: ColorSpec, background: ColorRole, theme: Theme) -> str:
    """The hex color seen where ``color`` is painted on ``background``."""
    r, g, b, a = resolve_color_to_rgba(color, theme=theme)
    under = resolve_color_to_rgba(background, theme=theme)
    mixed = [round(top * a / 255 + low * (1 - a / 255)) for top, low in zip((r, g, b), under)]
    return "#{:02x}{:02x}{:02x}".format(*mixed)


@pytest.mark.parametrize(("spec", "variant"), SCHEMES)
@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("contrast_level", [-1.0, 0.0, 0.5, 1.0])
def test_selected_text_is_readable(
    spec: SchemeSpec, variant: SchemeVariant, mode: str, contrast_level: float
) -> None:
    for seed in ("#6750A4", "#00639B", "#B3261E"):
        theme = MaterialThemeFactory.from_seed(
            seed, mode, variant=variant, contrast_level=contrast_level, spec=spec
        )
        for selection, field in (
            (TextFieldStyle.filled().selection_color, ColorRole.SURFACE_CONTAINER_HIGHEST),
            (TextFieldStyle.outlined().selection_color, ColorRole.SURFACE),
            (SearchBarStyle().selection_color, ColorRole.SURFACE_CONTAINER_HIGH),
        ):
            text = _seen(ColorRole.ON_SURFACE, field, theme)
            assert contrast_ratio(text, _seen(selection, field, theme)) >= 3.0
