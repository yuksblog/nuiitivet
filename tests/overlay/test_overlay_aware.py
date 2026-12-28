"""Tests for OverlayAware mixin auto-injection."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from nuiitivet.layout.container import Container
from nuiitivet.material.date_picker import ModalDatePicker
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.sheet import BottomSheet, SideSheet
from nuiitivet.material.transition_spec import MaterialTransitions
from nuiitivet.overlay import Overlay, OverlayAware, OverlayHandle
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box


class _AwareDialog(ComposableWidget, OverlayAware[str]):
    def build(self) -> Widget:
        return Container(width=10, height=10)


def test_overlay_aware_injected_on_blocking_show() -> None:
    overlay = Overlay()
    dialog = _AwareDialog()

    handle = overlay.show(dialog, backdrop=True)

    assert dialog.overlay_handle is handle


def test_overlay_aware_injected_on_passthrough_show() -> None:
    overlay = Overlay()
    dialog = _AwareDialog()

    handle = overlay.show(dialog, passthrough=True)

    assert dialog.overlay_handle is handle


def test_overlay_aware_injected_on_outside_tap_dismissible_show() -> None:
    overlay = Overlay()
    dialog = _AwareDialog()

    handle = overlay.show(dialog, dismiss_on_outside_tap=True)

    assert dialog.overlay_handle is handle


def test_overlay_aware_close_via_handle() -> None:
    overlay = Overlay()
    dialog = _AwareDialog()

    overlay.show(dialog, backdrop=True)
    dialog.overlay_handle.close("done")

    assert dialog.overlay_handle.done() is True
    result = dialog.overlay_handle.result()
    assert result is not None
    assert result.value == "done"


def test_overlay_handle_raises_before_display() -> None:
    dialog = _AwareDialog()

    with pytest.raises(RuntimeError, match="not available yet"):
        _ = dialog.overlay_handle


def test_overlay_aware_concurrent_display_raises() -> None:
    overlay = Overlay()
    dialog = _AwareDialog()

    overlay.show(dialog, backdrop=True)

    with pytest.raises(RuntimeError, match="already attached"):
        overlay.show(dialog, backdrop=True)


class _ShowOpenDialog:
    """An intent that resolves to a widget the app keeps."""


_SHOWS: list[tuple[str, Callable[[], Widget], Callable[[MaterialOverlay, Widget], OverlayHandle[Any]]]] = [
    ("show", _AwareDialog, lambda overlay, widget: overlay.show(widget, timeout=60.0)),
    ("dialog", _AwareDialog, lambda overlay, widget: overlay.dialog(widget)),
    ("intent", _AwareDialog, lambda overlay, widget: overlay.dialog(_ShowOpenDialog())),
    ("loading", _AwareDialog, lambda overlay, widget: overlay.loading(widget)),
    ("date_picker", ModalDatePicker, lambda overlay, widget: overlay.dialog(widget)),
    (
        "side_sheet",
        lambda: SideSheet(Container(), headline="Sheet"),
        lambda overlay, widget: overlay.side_sheet(widget),
    ),
    (
        "bottom_sheet",
        lambda: BottomSheet(Container(), headline="Sheet"),
        lambda overlay, widget: overlay.bottom_sheet(widget),
    ),
]


@pytest.mark.parametrize("make, show", [case[1:] for case in _SHOWS], ids=[case[0] for case in _SHOWS])
async def test_a_refused_show_leaves_nothing_behind(
    nuiitivet_app: Any,
    make: Callable[[], Widget],
    show: Callable[[MaterialOverlay, Widget], OverlayHandle[Any]],
) -> None:
    widget = make()
    assert isinstance(widget, OverlayAware)
    app = nuiitivet_app(
        Container(),
        size=(600, 600),
        overlay=lambda: MaterialOverlay(intents={_ShowOpenDialog: lambda _: widget}),
    )
    overlay = app.window.overlay
    handle = show(overlay, widget)
    app.settle()
    entries, parent = overlay.open_entries, widget.parent
    timeouts = dict(overlay._entry_to_timeout_cb)

    for _ in range(3):
        with pytest.raises(RuntimeError, match="already attached"):
            show(overlay, widget)

    assert overlay.open_entries == entries
    assert set(overlay._entry_to_outcome) == set(entries)
    assert set(overlay._entry_to_record) <= set(entries)
    assert overlay._entry_to_timeout_cb == timeouts
    assert widget.parent is parent
    assert widget._mounted
    assert widget.overlay_handle is handle

    widget.overlay_handle.close("answer")
    assert handle.result().value == "answer"
    await app.wait_for(lambda: not app.open_overlays, timeout=10.0)
    assert not overlay._entry_to_outcome


async def test_a_refused_side_sheet_keeps_the_corners_of_the_open_one(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(600, 600))
    overlay = app.window.overlay
    boxed = Box(SideSheet(Container(), headline="Sheet"))
    overlay.side_sheet(boxed, side="right")
    corners = boxed.corner_radius

    with pytest.raises(RuntimeError, match="already attached"):
        overlay.side_sheet(boxed, side="left")

    assert boxed.corner_radius == corners


async def test_a_refused_show_does_not_cut_an_exit_motion_short(nuiitivet_app: Any) -> None:
    """The box fades out while its dialog is open in another overlay; showing the box again is refused."""
    app = nuiitivet_app(Container(), size=(600, 600))
    overlay = app.window.overlay
    dialog = _AwareDialog()
    boxed = Box(dialog)
    overlay.show(boxed, transition=MaterialTransitions.dialog())
    app.settle()
    dialog.overlay_handle.close(None)
    fading = overlay.open_entries
    assert len(fading) == 1
    Overlay().show(dialog)

    with pytest.raises(RuntimeError, match="already attached"):
        overlay.show(boxed)

    assert overlay.open_entries == fading


class _ShowsItselfAsItUnmounts(_AwareDialog):
    """Content that is open again by the time it has left the tree."""

    def on_unmount(self) -> None:
        super().on_unmount()
        if self.overlay_handle.done():
            Overlay().show(self)


async def test_a_show_refused_after_the_content_unmounted_leaves_nothing_behind(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(600, 600))
    overlay = app.window.overlay
    dialog = _ShowsItselfAsItUnmounts()
    overlay.show(dialog, transition=MaterialTransitions.dialog()).close(None)
    assert overlay.open_entries, "the exit motion still shows it"

    with pytest.raises(RuntimeError, match="already attached"):
        overlay.show(dialog)

    assert overlay.open_entries == ()
    assert not overlay._entry_to_outcome


def test_overlay_aware_redisplay_after_close_allowed() -> None:
    overlay = Overlay()
    dialog = _AwareDialog()

    first = overlay.show(dialog, backdrop=True)
    first.close(None)

    second = overlay.show(dialog, backdrop=True)

    assert dialog.overlay_handle is second


def test_non_overlay_aware_widget_unaffected() -> None:
    overlay = Overlay()
    widget = Container(width=10, height=10)

    # Should not raise and should return a usable handle.
    handle = overlay.show(widget, backdrop=True)

    assert isinstance(handle, OverlayHandle)
