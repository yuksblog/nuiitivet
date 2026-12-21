"""MaterialThemeFactory must forward variant/contrast_level/spec to palette generation."""

import pytest

from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.theme.scheme_variant import SchemeSpec, SchemeVariant
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.theme.theme import Theme

SEED = "#6750A4"


def _primary(theme: Theme) -> str:
    material = theme.extension(MaterialThemeData)
    assert material is not None
    primary = material.roles.get(ColorRole.PRIMARY)
    assert isinstance(primary, str)
    return primary.lower()


def test_factory_defaults_to_m3_reference() -> None:
    assert _primary(MaterialThemeFactory.light(SEED)) == "#65558f"


def test_light_and_dark_honor_variant() -> None:
    assert _primary(MaterialThemeFactory.light(SEED, variant=SchemeVariant.VIBRANT)) == "#6f19ff"
    assert _primary(MaterialThemeFactory.dark(SEED, variant=SchemeVariant.VIBRANT)) != "#cfbdfe"


def test_from_seed_pair_honors_contrast_level() -> None:
    default_light, _ = MaterialThemeFactory.from_seed_pair(SEED)
    high_light, _ = MaterialThemeFactory.from_seed_pair(SEED, contrast_level=1.0)
    assert _primary(default_light) != _primary(high_light)


def test_every_factory_method_honors_the_spec() -> None:
    spec = SchemeSpec.SPEC_2025
    light, dark = MaterialThemeFactory.from_seed_pair(SEED, spec=spec)
    lights = [light, MaterialThemeFactory.light(SEED, spec=spec), MaterialThemeFactory.from_seed(SEED, spec=spec)]
    darks = [dark, MaterialThemeFactory.dark(SEED, spec=spec), MaterialThemeFactory.from_seed(SEED, "dark", spec=spec)]
    assert [_primary(theme) for theme in lights] == ["#655789"] * 3
    assert [_primary(theme) for theme in darks] == ["#cdc0ec"] * 3


def test_every_factory_method_refuses_a_variant_the_spec_does_not_define() -> None:
    for build in (
        MaterialThemeFactory.from_seed,
        MaterialThemeFactory.light,
        MaterialThemeFactory.dark,
        MaterialThemeFactory.from_seed_pair,
    ):
        with pytest.raises(ValueError, match="fidelity"):
            build(SEED, variant=SchemeVariant.FIDELITY, spec=SchemeSpec.SPEC_2025)
        with pytest.raises(ValueError, match="fidelity"):
            build(SEED, variant="fidelity", spec="2025")
