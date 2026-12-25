# mypy: warn-unused-ignores
"""What a type checker reads through ``import nuiitivet.material as nv``.

mypy checks the annotated bodies below. Each ignore names an error an app
relies on a type checker to report. The file-level ``warn-unused-ignores``
makes mypy fail when one goes unused, as it does when a name of ``nv`` reads
as ``Any``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import assert_type

import nuiitivet.material as nv
from nuiitivet.material.navigator import MaterialNavigator
from nuiitivet.observable.protocols import Disposable


async def _search(query: str) -> list[str]:
    return [query]


def _a_core_name_has_its_type() -> None:
    assert_type(nv.State(0), nv.State[int])
    nv.State[int]("zero")  # type: ignore[arg-type]
    nv.Column(gap="wide")  # type: ignore[arg-type]


def _a_material_name_has_its_type() -> None:
    assert_type(nv.Button("OK"), nv.Button)
    nv.Button(label=1)  # type: ignore[arg-type]


def _a_name_material_replaces_has_the_material_type(navigator: nv.Navigator) -> None:
    assert_type(navigator, MaterialNavigator)


def _a_misspelt_name_is_an_error() -> None:
    nv.Colum  # type: ignore[attr-defined]


def _an_empty_initial_needs_its_element_type(query: nv.State[str]) -> object:
    return query.switch_map(_search, initial=[])  # type: ignore[arg-type]


def _a_write_only_state_reads_as_object(progress: nv.WriteOnlyState[float]) -> None:
    progress.value + 0.5  # type: ignore[operator]


class _Confirm(nv.ComposableWidget):
    def ask(self) -> None:
        # The lambda reads ``handle`` before the assignment gives it a type.
        handle = nv.Overlay.of(self).dialog(
            nv.BasicDialog(actions=[nv.Button("OK", on_click=lambda: handle.close("OK"))])  # type: ignore[has-type]
        )


def _a_state_goes_where_its_value_goes(hovered: nv.State[bool], tray: nv.TrayIcon) -> None:
    color = hovered.map(lambda hovered: "#2196F3" if hovered else "#E0E0E0")
    nv.background(color)
    nv.border(color, width=2)
    nv.Box(background_color=color, border_color=color)
    nv.LinearProgressIndicator(value=hovered.map(lambda hovered: 1.0 if hovered else 0.0))
    nv.CircularProgressIndicator(value=hovered.map(lambda hovered: 1.0 if hovered else 0.0))
    nv.Window(nv.Text("x"), close_action=tray.installed.map(lambda ok: "hide" if ok else "close"))


class _ColorLikeState:
    """Has the members of a read-only State and is none: a box would paint the object itself."""

    @property
    def value(self) -> str:
        return "#2196F3"

    def subscribe(self, cb: Callable[[str], None]) -> Disposable:
        return Disposable(lambda: None)


def _a_state_a_box_cannot_follow_is_refused(color: _ColorLikeState) -> None:
    nv.background(color)  # type: ignore[arg-type]
    nv.border(color, width=2)  # type: ignore[arg-type]
    nv.Box(background_color=color, border_color=color)  # type: ignore[arg-type]
