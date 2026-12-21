"""Pin the palettes of the Material 3 2025 color spec, and the variants it refuses."""

from typing import Dict

import pytest
from materialyoucolor.dynamiccolor.dynamic_scheme import DynamicScheme
from materialyoucolor.dynamiccolor.variant import Variant
from materialyoucolor.hct.hct import Hct

from nuiitivet.colors.utils import passes_wcag
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.palette import RoleMap, from_seed
from nuiitivet.material.theme.scheme_variant import SPEC_2025_VARIANTS, SchemeSpec, SchemeVariant

SEED = "#6750A4"
SPEC_2025 = SchemeSpec.SPEC_2025

DEFINED = {
    SchemeVariant.TONAL_SPOT,
    SchemeVariant.NEUTRAL,
    SchemeVariant.VIBRANT,
    SchemeVariant.EXPRESSIVE,
}
UNDEFINED = [variant for variant in SchemeVariant if variant not in DEFINED]

LIGHT = {
    ColorRole.PRIMARY: "#655789",
    ColorRole.ON_PRIMARY: "#fdf7ff",
    ColorRole.PRIMARY_CONTAINER: "#d4c3fd",
    ColorRole.SECONDARY: "#625c71",
    ColorRole.TERTIARY: "#7b5270",
    ColorRole.SURFACE: "#fdf7fe",
    ColorRole.ON_SURFACE: "#34313a",
    ColorRole.ON_SURFACE_VARIANT: "#615d68",
    ColorRole.ERROR: "#a8364b",
}
DARK = {
    ColorRole.PRIMARY: "#cdc0ec",
    ColorRole.ON_PRIMARY: "#443a5f",
    ColorRole.PRIMARY_CONTAINER: "#574d72",
    ColorRole.SURFACE: "#0f0d12",
    ColorRole.ON_SURFACE: "#eae3ef",
    ColorRole.ON_SURFACE_VARIANT: "#aea9b4",
    ColorRole.SURFACE_CONTAINER_LOWEST: "#000000",
    ColorRole.ERROR: "#f97386",
}


def _pick(roles: RoleMap, expected: Dict[ColorRole, str]) -> Dict[ColorRole, str]:
    return {role: roles[role].lower() for role in expected}


def test_the_2025_scheme_matches_its_reference() -> None:
    assert _pick(from_seed(SEED, spec=SPEC_2025), LIGHT) == LIGHT
    assert _pick(from_seed(SEED, dark=True, spec=SPEC_2025), DARK) == DARK


def test_the_default_spec_is_2021() -> None:
    assert from_seed(SEED) == from_seed(SEED, spec=SchemeSpec.SPEC_2021)
    assert from_seed(SEED) != from_seed(SEED, spec=SPEC_2025)


@pytest.mark.parametrize("variant", UNDEFINED)
def test_a_variant_2025_does_not_define_is_refused(variant: SchemeVariant) -> None:
    with pytest.raises(ValueError) as refused:
        from_seed(SEED, variant=variant, spec=SPEC_2025)
    message = str(refused.value)
    for name in [variant.value, *(member.value for member in DEFINED)]:
        assert repr(name) in message


@pytest.mark.parametrize("variant", UNDEFINED)
def test_2021_defines_the_variants_2025_does_not(variant: SchemeVariant) -> None:
    assert set(from_seed(SEED, variant=variant, spec=SchemeSpec.SPEC_2021)) == set(ColorRole)


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("variant", [variant for variant in SchemeVariant if variant in DEFINED])
def test_a_variant_2025_defines_has_every_role_and_readable_text(variant: SchemeVariant, dark: bool) -> None:
    roles = from_seed(SEED, dark=dark, variant=variant, spec=SPEC_2025)
    assert set(roles) == set(ColorRole)
    assert roles != from_seed(SEED, dark=dark, variant=variant)
    for text in (ColorRole.ON_SURFACE, ColorRole.ON_SURFACE_VARIANT):
        assert passes_wcag(roles[text], roles[ColorRole.SURFACE], level="AA", large=False), text.name


def test_the_refused_variants_are_the_ones_the_library_downgrades() -> None:
    """`materialyoucolor` solves an undefined variant against 2021 without a word."""
    seed = Hct.from_int(0xFF6750A4)
    kept = {
        variant
        for variant in SchemeVariant
        if DynamicScheme(seed, Variant[variant.name], 0.0, False, spec_version="2025").spec_version == "2025"
    }
    assert kept == set(SPEC_2025_VARIANTS)
