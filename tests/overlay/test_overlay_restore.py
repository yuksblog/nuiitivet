"""Intent-shown dialogs survive a hot reload; widget-shown ones close."""

from __future__ import annotations

import asyncio
import gc
import weakref
from dataclasses import dataclass
from typing import Any, Callable

import pytest

from nuiitivet.dev import overlay_snapshot
from nuiitivet.dev.overlay_snapshot import end_overlay_carry, restore_overlay, snapshot_overlay
from nuiitivet.layout.container import Container
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.window import MaterialWindow
from nuiitivet.overlay.intent_resolver import MappingIntentResolver
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.result import OverlayDismissReason
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget


class _Card(Widget):
    def __init__(self, version: int, text: str) -> None:
        super().__init__()
        self.version = version
        self.text = text

    def build(self) -> Widget:
        return self


def _intent_class(name: str) -> type[Any]:
    """A fresh class with a fixed qualified name, as a reload redefines one."""

    @dataclass(frozen=True)
    class _Intent:
        text: str

    _Intent.__qualname__ = name
    _Intent.__name__ = name
    return _Intent


def _overlay_factory(version: int, *intent_types: type[Any]) -> Callable[[], MaterialOverlay]:
    def build() -> MaterialOverlay:
        return MaterialOverlay(intents={tp: (lambda i: _Card(version, i.text)) for tp in intent_types})

    return build


def _window(overlay: Callable[[], MaterialOverlay]) -> Window:
    window = App(MaterialWindow(content=Container, overlay=overlay))._main_window
    window.app._build_windows()
    return window


def _reload(window: Window, overlay: Callable[[], MaterialOverlay]) -> int:
    """Replay the controller's order: rebuild, snapshot, commit, restore."""
    window._overlay_factory = overlay
    content = window._rebuild_content_root()
    records = snapshot_overlay(window)
    window._commit_content_root(content)
    return restore_overlay(window, records)


def _cards(window: Window) -> list[tuple[int, str]]:
    return [(e.content.version, e.content.text) for e in window.overlay.open_entries]  # type: ignore[union-attr]


def test_an_intent_dialog_stays_open_with_the_edited_content() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]

    assert _reload(window, _overlay_factory(2, _intent_class("Ask"))) == 1

    assert _cards(window) == [(2, "hello")]


async def test_an_await_started_before_the_reload_gets_the_value_chosen_after() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]

    async def wait() -> Any:
        return await handle

    task = asyncio.ensure_future(wait())
    await asyncio.sleep(0)
    _reload(window, _overlay_factory(2, _intent_class("Ask")))
    window.overlay.close("yes")

    result = await task
    assert result.value == "yes"
    assert result.reason is OverlayDismissReason.CLOSED


def test_the_handle_closes_the_re_shown_dialog() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]
    _reload(window, _overlay_factory(2, _intent_class("Ask")))

    handle.close("done")

    assert window.overlay._entry_to_layer == {}
    assert handle.done()
    result = handle.result()
    assert result is not None and result.value == "done"


def test_a_handle_kept_across_a_reload_completes_when_the_re_shown_dialog_closes() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]
    _reload(window, _overlay_factory(2, _intent_class("Ask")))

    window.overlay.close("yes")

    assert handle.done()
    result = handle.result()
    assert result.value == "yes" and result.reason is OverlayDismissReason.CLOSED
    assert handle.result() is result


def test_the_listener_of_a_handle_hears_the_re_shown_dialog_close_and_not_the_reload() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    seen: list[bool] = []
    window.overlay.dialog(ask("hello"))._on_ended(lambda: seen.append(True))  # type: ignore[attr-defined]

    _reload(window, _overlay_factory(2, _intent_class("Ask")))
    assert seen == []

    window.overlay.close("yes")
    assert seen == [True]


def test_the_listener_of_a_handle_hears_of_a_dialog_the_reload_drops() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    seen: list[bool] = []
    window.overlay.dialog(ask("hello"))._on_ended(lambda: seen.append(True))  # type: ignore[attr-defined]

    assert _reload(window, _overlay_factory(2)) == 0

    assert seen == [True]


def test_a_widget_dialog_closes_on_reload() -> None:
    window = _window(_overlay_factory(1))
    handle = window.overlay.dialog(_Card(1, "widget"))  # type: ignore[attr-defined]

    assert _reload(window, _overlay_factory(2)) == 0

    assert window.overlay.open_entries == ()
    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_an_instance_overlay_closes_widget_dialogs_and_re_shows_intent_ones() -> None:
    ask = _intent_class("Ask")
    overlay = _overlay_factory(1, ask)()
    window = App(MaterialWindow(content=Container, overlay=overlay))._main_window
    window.app._build_windows()
    shown = overlay.dialog(ask("kept"))
    closed = overlay.dialog(_Card(1, "widget"))

    content = window._rebuild_content_root()
    records = snapshot_overlay(window)
    window._commit_content_root(content)
    assert restore_overlay(window, records) == 1

    assert window.overlay is overlay
    assert _cards(window) == [(1, "kept")]
    assert not shown.done()
    result = closed.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_unmounting_the_overlay_completes_every_open_handle() -> None:
    window = _window(_overlay_factory(1))
    overlay = window.overlay
    handle = overlay.dialog(_Card(1, "widget"))  # type: ignore[attr-defined]

    overlay.unmount()

    assert overlay.open_entries == ()
    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_stacked_dialogs_restore_in_order_and_an_unresolvable_one_drops_alone() -> None:
    ask, gone, tell = _intent_class("Ask"), _intent_class("Gone"), _intent_class("Tell")
    window = _window(_overlay_factory(1, ask, gone, tell))
    window.overlay.dialog(ask("a"))  # type: ignore[attr-defined]
    dropped = window.overlay.dialog(gone("b"))  # type: ignore[attr-defined]
    window.overlay.dialog(tell("c"))  # type: ignore[attr-defined]

    restored = _reload(window, _overlay_factory(2, _intent_class("Ask"), _intent_class("Tell")))

    assert restored == 2
    assert _cards(window) == [(2, "a"), (2, "c")]
    result = dropped.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_snapshot_without_a_commit_leaves_the_old_dialog_closable() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]

    snapshot_overlay(window)
    handle.close("kept")

    result = handle.result()
    assert result is not None and result.value == "kept"


def test_a_snapshot_never_restored_keeps_no_closed_entry() -> None:
    overlay = Overlay()
    handle = overlay.show(_Card(1, "shown"))
    overlay._record_for_restore(handle, "shown", lambda target, text: target.show(_Card(2, text)))
    assert len(overlay.snapshot_stack()) == 1
    entry = weakref.ref(overlay.open_entries[-1])

    handle.close("done")
    del handle
    gc.collect()

    assert entry() is None


def test_the_resolver_matches_a_redefined_intent_by_qualified_name() -> None:
    old, new = _intent_class("Ask"), _intent_class("Ask")
    resolver = MappingIntentResolver({new: lambda i: _Card(2, i.text)})

    card = resolver.resolve(old("hello"))

    assert isinstance(card, _Card) and card.version == 2


def test_the_resolver_still_rejects_an_unknown_intent() -> None:
    resolver = MappingIntentResolver({})

    with pytest.raises(RuntimeError, match="No overlay intent"):
        resolver.resolve(_intent_class("Ask")("hello"))


class _OverlaylessApp:
    _overlay = None


def test_snapshot_and_restore_without_an_overlay_are_no_ops() -> None:
    assert snapshot_overlay(_OverlaylessApp()) == []  # type: ignore[arg-type]
    assert restore_overlay(_OverlaylessApp(), [object()]) == 0  # type: ignore[arg-type, list-item]


def _reload_ending_the_carry(window: Window, overlay: Callable[[], MaterialOverlay]) -> int:
    """Replay the controller's order with its ``finally``: the carry ends however the restore went."""
    window._overlay_factory = overlay
    content = window._rebuild_content_root()
    records = snapshot_overlay(window)
    try:
        window._commit_content_root(content)
        return restore_overlay(window, records)
    finally:
        end_overlay_carry(window, records)


def test_a_restore_raising_part_way_completes_the_handles_it_did_not_reach(monkeypatch: pytest.MonkeyPatch) -> None:
    ask, tell = _intent_class("Ask"), _intent_class("Tell")
    window = _window(_overlay_factory(1, ask, tell))
    reached = window.overlay.dialog(ask("a"))  # type: ignore[attr-defined]
    missed = window.overlay.dialog(tell("b"))  # type: ignore[attr-defined]
    restore_stack = Overlay.restore_stack

    def raise_after_the_first(self: Overlay, records: Any) -> int:
        restore_stack(self, records[:1])
        raise RuntimeError("restore")

    monkeypatch.setattr(Overlay, "restore_stack", raise_after_the_first)
    _reload_ending_the_carry(window, _overlay_factory(2, _intent_class("Ask"), _intent_class("Tell")))

    assert _cards(window) == [(2, "a")]
    assert not reached.done()
    result = missed.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_committed_root_without_an_overlay_completes_every_carried_handle() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]
    content = window._rebuild_content_root()
    records = snapshot_overlay(window)
    window._commit_content_root(content)
    window._overlay = None

    assert restore_overlay(window, records) == 0
    end_overlay_carry(window, records)

    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_record_skipped_by_the_restore_completes_its_handle() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]
    records = snapshot_overlay(window)
    handle._overlay = object()  # type: ignore[assignment]

    assert Overlay().restore_stack(records) == 0

    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_an_overlay_left_without_a_restore_completes_the_carried_handle() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    overlay = window.overlay
    handle = overlay.dialog(ask("hello"))  # type: ignore[attr-defined]
    records = overlay.snapshot_stack()

    overlay.unmount()
    end_overlay_carry(window, records)

    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_carry_ended_before_the_commit_leaves_the_old_dialog_to_its_disposal() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    overlay = window.overlay
    handle = overlay.dialog(ask("hello"))  # type: ignore[attr-defined]
    records = snapshot_overlay(window)

    end_overlay_carry(window, records)

    assert overlay.open_entries and not handle.done()
    overlay.unmount()
    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_ending_the_carry_leaves_a_taken_over_handle_pending() -> None:
    ask = _intent_class("Ask")
    window = _window(_overlay_factory(1, ask))
    handle = window.overlay.dialog(ask("hello"))  # type: ignore[attr-defined]

    assert _reload_ending_the_carry(window, _overlay_factory(2, _intent_class("Ask"))) == 1

    assert not handle.done()
    window.overlay.close("yes")
    result = handle.result()
    assert result is not None and result.value == "yes"


def test_a_failing_carry_end_does_not_escape_the_reload(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("end")

    monkeypatch.setattr(overlay_snapshot, "end_carry", raise_)

    end_overlay_carry(_OverlaylessApp(), [])  # type: ignore[arg-type]
