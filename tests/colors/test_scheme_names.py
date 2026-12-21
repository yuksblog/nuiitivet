"""A theme takes a scheme variant and a color spec as a member or as its name."""

from typing import Any, Callable, get_args

import pytest

from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.theme.palette import from_seed
from nuiitivet.material.theme.scheme_variant import SchemeSpec, SchemeSpecName, SchemeVariant, SchemeVariantName
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.theme.theme import Theme

SEED = "#6750A4"

FACTORIES = [
    pytest.param(MaterialThemeFactory.from_seed, id="from_seed"),
    pytest.param(MaterialThemeFactory.light, id="light"),
    pytest.param(MaterialThemeFactory.dark, id="dark"),
    pytest.param(lambda *args, **kwargs: MaterialThemeFactory.from_seed_pair(*args, **kwargs)[0], id="pair-light"),
    pytest.param(lambda *args, **kwargs: MaterialThemeFactory.from_seed_pair(*args, **kwargs)[1], id="pair-dark"),
]


def test_the_names_are_the_values_of_the_members() -> None:
    assert list(get_args(SchemeVariantName)) == [variant.value for variant in SchemeVariant]
    assert list(get_args(SchemeSpecName)) == [spec.value for spec in SchemeSpec]


def test_of_takes_a_name_or_a_member() -> None:
    for variant in SchemeVariant:
        assert SchemeVariant.of(variant) is SchemeVariant.of(variant.value) is variant
    for spec in SchemeSpec:
        assert SchemeSpec.of(spec) is SchemeSpec.of(spec.value) is spec


@pytest.mark.parametrize("build", FACTORIES)
def test_a_name_and_its_member_give_the_same_theme(build: Callable[..., Theme]) -> None:
    by_name = build(SEED, variant="vibrant", spec="2025").extension(MaterialThemeData)
    by_member = build(SEED, variant=SchemeVariant.VIBRANT, spec=SchemeSpec.SPEC_2025).extension(MaterialThemeData)
    assert by_name is not None and by_member is not None
    assert by_name.roles == by_member.roles
    default = build(SEED).extension(MaterialThemeData)
    assert default is not None and by_name.roles != default.roles


@pytest.mark.parametrize("build", [from_seed, *FACTORIES])
def test_an_unknown_name_is_refused_with_the_accepted_ones(build: Callable[..., Any]) -> None:
    with pytest.raises(ValueError) as variant_error:
        build(SEED, variant="pastel")
    with pytest.raises(ValueError) as spec_error:
        build(SEED, spec="2026")
    for error, names in ((variant_error, get_args(SchemeVariantName)), (spec_error, get_args(SchemeSpecName))):
        assert all(repr(name) in str(error.value) for name in names)
    assert "'pastel'" in str(variant_error.value)
    assert "'2026'" in str(spec_error.value)
