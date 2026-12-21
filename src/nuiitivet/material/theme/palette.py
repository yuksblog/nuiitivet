"""Seed-based Material 3 palette generation.

Palettes are produced by `materialyoucolor`, a pure-Python implementation of the
HCT color space and the Material 3 dynamic color algorithm. It is a required
dependency, so it is the only generation path.

`materialyoucolor` defaults its role definitions to the 2025 color spec and
silently solves a variant that spec does not define against 2021. The spec, the
variant and the contrast level are therefore always passed explicitly, and an
undefined combination is refused before a scheme is built.
"""

from __future__ import annotations

import functools
from typing import Dict

from materialyoucolor.dynamiccolor.dynamic_scheme import DynamicScheme, SpecVersion
from materialyoucolor.dynamiccolor.material_dynamic_colors import MaterialDynamicColors
from materialyoucolor.dynamiccolor.variant import Variant
from materialyoucolor.hct.hct import Hct

from ...colors.utils import hex_to_rgb, normalize_literal_color
from .color_role import ColorRole
from .scheme_variant import (
    DEFAULT_CONTRAST_LEVEL,
    DEFAULT_SPEC,
    DEFAULT_VARIANT,
    MAX_CONTRAST_LEVEL,
    MIN_CONTRAST_LEVEL,
    SchemeSpec,
    SchemeSpecLike,
    SchemeVariant,
    SchemeVariantLike,
    check_spec_variant,
)

RoleMap = Dict[ColorRole, str]


# Every M3 role is a `MaterialDynamicColors` attribute named exactly like the
# `ColorRole` value, so roles need no key translation. Building a spec walks
# all its role definitions, so each is built once, on first use.
@functools.lru_cache(maxsize=None)
def _dynamic_colors(spec_version: SpecVersion) -> MaterialDynamicColors:
    return MaterialDynamicColors(spec_version)


def _normalize_seed(seed: str) -> str:
    """Validate a seed color and return it as an "#RRGGBB" string.

    Accepts hex (short or long form, with or without '#') and CSS color names.
    """
    normalized = normalize_literal_color(seed)
    if not isinstance(normalized, str):
        raise ValueError(f"Invalid seed color: {seed!r}")
    r, g, b = hex_to_rgb(normalized)
    return "#{:02X}{:02X}{:02X}".format(r, g, b)


def _validate_contrast_level(contrast_level: float) -> float:
    value = float(contrast_level)
    if not MIN_CONTRAST_LEVEL <= value <= MAX_CONTRAST_LEVEL:
        raise ValueError(
            f"contrast_level must be within [{MIN_CONTRAST_LEVEL}, {MAX_CONTRAST_LEVEL}], got {contrast_level!r}"
        )
    return value


def _seed_hct(seed_hex: str) -> Hct:
    r, g, b = hex_to_rgb(seed_hex)
    return Hct.from_int((0xFF << 24) | (r << 16) | (g << 8) | b)


def _build_scheme(
    seed: Hct, variant: SchemeVariant, dark: bool, contrast_level: float, spec: SchemeSpec
) -> DynamicScheme:
    return DynamicScheme(
        source_color_hct=seed,
        variant=Variant[variant.name],
        contrast_level=contrast_level,
        is_dark=dark,
        spec_version=spec.value,
    )


def _roles_from_scheme(scheme: DynamicScheme) -> RoleMap:
    """Resolve every `ColorRole` against one scheme."""
    # The scheme names its own spec, so the definitions never belong to the other one.
    definitions = _dynamic_colors(scheme.spec_version)
    roles: RoleMap = {}
    for role in ColorRole:
        argb = getattr(definitions, role.value).get_argb(scheme)
        roles[role] = "#{:06x}".format(argb & 0xFFFFFF)
    return roles


# Solving a scheme takes about 9 ms, and every app built without a theme asks
# for the same one. The roles depend on these five values only.
@functools.lru_cache(maxsize=32)
def _solved_roles(
    seed_hex: str, variant: SchemeVariant, dark: bool, contrast_level: float, spec: SchemeSpec
) -> RoleMap:
    """The roles of one scheme. Shared between callers: copy before handing out."""
    return _roles_from_scheme(_build_scheme(_seed_hct(seed_hex), variant, dark, contrast_level, spec))


def from_seed(
    seed_color: str,
    *,
    dark: bool = False,
    variant: SchemeVariantLike = DEFAULT_VARIANT,
    contrast_level: float = DEFAULT_CONTRAST_LEVEL,
    spec: SchemeSpecLike = DEFAULT_SPEC,
) -> RoleMap:
    """Generate the color roles of a single scheme from a seed color.

    Args:
        seed_color: Source color as hex or CSS color name.
        dark: Generate the dark scheme instead of the light one.
        variant: Palette derivation algorithm, a `SchemeVariant` or its name.
            Defaults to the M3 default, `"tonal_spot"`.
        contrast_level: Contrast adjustment in [-1.0, 1.0]. Defaults to the M3
            default of 0.0; higher values darken/lighten roles for more contrast.
        spec: Edition of the Material 3 color spec, a `SchemeSpec` or its name.
            Defaults to `"2021"`.

    Raises:
        ValueError: If `seed_color` is not a valid color, `contrast_level` is
            out of range, `variant` or `spec` is an unknown name, or `spec`
            does not define `variant`.
    """
    seed_hex = _normalize_seed(seed_color)
    level = _validate_contrast_level(contrast_level)
    scheme_variant, scheme_spec = SchemeVariant.of(variant), SchemeSpec.of(spec)
    check_spec_variant(scheme_spec, scheme_variant)
    return dict(_solved_roles(seed_hex, scheme_variant, bool(dark), level, scheme_spec))


__all__ = ["from_seed", "RoleMap"]
