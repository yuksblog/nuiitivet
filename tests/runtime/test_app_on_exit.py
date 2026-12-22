"""``App(on_exit=...)`` takes a plain function with no arguments."""

from __future__ import annotations

from typing import Any

import pytest

from nuiitivet.layout.container import Container
from nuiitivet.material.app import MaterialApp
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window


def test_on_exit_must_be_callable() -> None:
    bad: Any = "save()"
    with pytest.raises(TypeError, match="on_exit"):
        App(Window(content=Container), on_exit=bad)


def test_an_async_on_exit_is_refused_because_the_loop_has_ended_by_then() -> None:
    async def save() -> None:
        return None

    on_exit: Any = save
    with pytest.raises(TypeError, match="cannot be async"):
        App(Window(content=Container), on_exit=on_exit)


def test_material_app_hands_on_exit_to_the_app() -> None:
    calls: list[str] = []
    app = MaterialApp(Window(content=Container), on_exit=lambda: calls.append("on_exit"))

    app._run_on_exit()

    assert calls == ["on_exit"]
