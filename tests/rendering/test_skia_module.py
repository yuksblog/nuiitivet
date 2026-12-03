"""get_skia() returns the module in sys.modules, and remembers only a failed import."""

from __future__ import annotations

import builtins
import sys
from types import SimpleNamespace
from typing import Any, Iterator, List

import pytest

from nuiitivet.rendering.skia import skia_module
from nuiitivet.rendering.skia.skia_module import get_skia


@pytest.fixture(autouse=True)
def no_failed_import_is_remembered() -> Iterator[None]:
    skia_module._reset_skia_import_state_for_tests()
    yield
    skia_module._reset_skia_import_state_for_tests()


@pytest.fixture
def import_attempts(monkeypatch: pytest.MonkeyPatch) -> List[str]:
    """Make every import of skia fail, and list the attempts."""
    attempts: List[str] = []
    original_import = builtins.__import__

    def failing_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "skia":
            attempts.append(name)
            raise ImportError("skia not installed")
        return original_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "skia", raising=False)
    monkeypatch.setattr(builtins, "__import__", failing_import)
    return attempts


def test_a_module_put_in_sys_modules_is_the_one_returned(monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = SimpleNamespace(), SimpleNamespace()

    monkeypatch.setitem(sys.modules, "skia", first)
    assert get_skia() is first

    monkeypatch.setitem(sys.modules, "skia", second)
    assert get_skia() is second


def test_a_module_taken_out_of_sys_modules_is_not_returned_again(
    monkeypatch: pytest.MonkeyPatch, import_attempts: List[str]
) -> None:
    fake = SimpleNamespace()
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "skia", fake)
        assert get_skia() is fake

    assert get_skia() is None
    assert import_attempts == ["skia"]


def test_a_failed_import_is_not_tried_again(import_attempts: List[str]) -> None:
    assert get_skia() is None
    assert get_skia() is None
    with pytest.raises(RuntimeError, match="skia-python is required"):
        get_skia(raise_if_missing=True)

    assert import_attempts == ["skia"]


def test_a_module_put_in_sys_modules_after_a_failed_import_is_returned(
    monkeypatch: pytest.MonkeyPatch, import_attempts: List[str]
) -> None:
    assert get_skia() is None
    fake = SimpleNamespace()

    monkeypatch.setitem(sys.modules, "skia", fake)

    assert get_skia() is fake
