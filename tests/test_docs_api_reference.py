"""The API reference lists every modifier."""

from __future__ import annotations

from pathlib import Path

import pytest

import nuiitivet.modifiers

_PAGE = Path(__file__).resolve().parents[1] / "docs" / "api" / "modifiers.md"


@pytest.mark.parametrize("name", nuiitivet.modifiers.__all__)
def test_a_modifier_named_as_its_module_has_its_own_entry(name: str) -> None:
    # ``::: nuiitivet.modifiers`` leaves these out: it takes the name for the submodule.
    module = getattr(nuiitivet.modifiers, name).__module__
    if module == f"nuiitivet.modifiers.{name}":
        assert f"::: {module}.{name}" in _PAGE.read_text(encoding="utf-8").splitlines()
