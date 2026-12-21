"""A scheme is solved once for its seed, mode, variant, contrast level and color spec."""

from typing import Any, Iterator, List

import pytest

from nuiitivet.material.theme import palette
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.theme.scheme_variant import SchemeSpec, SchemeVariant
from nuiitivet.material.theme.theme_data import MaterialThemeData

SEED = "#6750A4"


@pytest.fixture
def solved(monkeypatch: pytest.MonkeyPatch) -> Iterator[List[Any]]:
    """The schemes solved during the test, starting from nothing remembered."""
    calls: List[Any] = []
    build = palette._build_scheme

    def recording(*args: Any) -> Any:
        calls.append(args[1:])
        return build(*args)

    palette._solved_roles.cache_clear()
    monkeypatch.setattr(palette, "_build_scheme", recording)
    yield calls


def test_the_same_request_solves_the_scheme_once(solved: List[Any]) -> None:
    first = palette.from_seed(SEED)
    assert palette.from_seed(SEED) == first
    assert len(solved) == 1


def test_one_color_written_two_ways_is_one_request(solved: List[Any]) -> None:
    assert palette.from_seed("#00F") == palette.from_seed("#0000ff") == palette.from_seed("blue")
    assert len(solved) == 1


def test_each_of_the_five_values_asks_for_its_own_scheme(solved: List[Any]) -> None:
    base = palette.from_seed(SEED)
    others = [
        palette.from_seed("#386A20"),
        palette.from_seed(SEED, dark=True),
        palette.from_seed(SEED, variant=SchemeVariant.VIBRANT),
        palette.from_seed(SEED, contrast_level=1.0),
        palette.from_seed(SEED, spec=SchemeSpec.SPEC_2025),
    ]
    assert len(solved) == 6
    assert all(other != base for other in others)


def test_a_name_and_its_member_are_one_request(solved: List[Any]) -> None:
    member = palette.from_seed(SEED, variant=SchemeVariant.VIBRANT, spec=SchemeSpec.SPEC_2025)
    assert palette.from_seed(SEED, variant="vibrant", spec="2025") == member
    assert len(solved) == 1


def test_switching_the_spec_never_returns_the_roles_of_the_other(solved: List[Any]) -> None:
    old = palette.from_seed(SEED)
    new = palette.from_seed(SEED, spec=SchemeSpec.SPEC_2025)
    assert old != new
    assert palette.from_seed(SEED) == old
    assert palette.from_seed(SEED, spec=SchemeSpec.SPEC_2025) == new
    assert len(solved) == 2


def test_a_caller_may_change_the_roles_it_was_given() -> None:
    mine = palette.from_seed(SEED)
    primary = mine[ColorRole.PRIMARY]
    mine[ColorRole.PRIMARY] = "#000000"
    assert palette.from_seed(SEED)[ColorRole.PRIMARY] == primary


def test_two_themes_of_one_seed_do_not_share_their_roles() -> None:
    one = MaterialThemeFactory.light(SEED).extension(MaterialThemeData)
    other = MaterialThemeFactory.light(SEED).extension(MaterialThemeData)
    assert one is not None and other is not None
    assert one.roles == other.roles
    assert one.roles is not other.roles


def test_a_refused_request_is_refused_every_time() -> None:
    for _ in range(2):
        with pytest.raises(ValueError):
            palette.from_seed("nonsense")
        with pytest.raises(ValueError):
            palette.from_seed(SEED, contrast_level=2.0)
        with pytest.raises(ValueError):
            palette.from_seed(SEED, variant=SchemeVariant.RAINBOW, spec=SchemeSpec.SPEC_2025)
