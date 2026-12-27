"""Tests for OverlayHandle semantics."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from nuiitivet.material.dialogs import BasicDialog
from nuiitivet.overlay import Overlay
from nuiitivet.overlay.result import OverlayResult
from nuiitivet.overlay.result import OverlayDismissReason


def test_overlay_handle_done_and_result_when_closed_before_await() -> None:
    overlay = Overlay()

    handle = overlay.show(BasicDialog(title="Title"), backdrop=True)
    handle.close(True)

    assert handle.done() is True
    result = handle.result()
    assert result.value is True
    assert result.reason is OverlayDismissReason.CLOSED

    assert handle.done() is True
    assert handle.result() is result


def test_overlay_handle_result_before_the_entry_ends_raises() -> None:
    overlay = Overlay()
    handle = overlay.show(BasicDialog(title="Title"), backdrop=True)

    assert handle.done() is False
    with pytest.raises(asyncio.InvalidStateError, match="has not ended"):
        handle.result()


async def test_overlay_handle_result_available_after_await_and_close(
    nuiitivet_mount,
) -> None:
    overlay = Overlay()
    host = nuiitivet_mount(overlay)
    host.layout(400, 300)
    handle = overlay.show(BasicDialog(title="Title"), backdrop=True)

    async def _wait() -> OverlayResult[str]:
        return await handle

    waiter = asyncio.create_task(_wait())
    await host.idle()  # let the waiter park on the handle before it resolves
    handle.close("ok")

    awaited = await waiter
    assert awaited.value == "ok"
    assert awaited.reason is OverlayDismissReason.CLOSED
    assert handle.done() is True

    assert handle.result() is awaited
    assert handle.result() is awaited
    assert handle.done() is True


async def test_overlay_handle_awaited_after_its_entry_ended_returns_the_result(
    nuiitivet_mount,
) -> None:
    overlay = Overlay()
    nuiitivet_mount(overlay).layout(400, 300)
    handle = overlay.show(BasicDialog(title="Title"), backdrop=True)
    handle.close("late")

    first = handle.result()
    awaited = await asyncio.wait_for(asyncio.ensure_future(handle), timeout=5.0)

    assert awaited is first
    assert handle.result() is first


async def test_a_cancelled_waiter_leaves_the_other_waiters_and_the_handle_intact(
    nuiitivet_mount,
) -> None:
    overlay = Overlay()
    nuiitivet_mount(overlay).layout(400, 300)
    handle = overlay.show(BasicDialog(title="Title"), backdrop=True)

    async def _wait() -> OverlayResult[str]:
        return await handle

    cancelled = asyncio.ensure_future(_wait())
    kept = asyncio.ensure_future(_wait())
    await asyncio.sleep(0)
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled

    handle.close("after")

    assert handle.result().value == "after"
    assert (await asyncio.wait_for(kept, timeout=5.0)).value == "after"
    awaited = await asyncio.wait_for(asyncio.ensure_future(handle), timeout=5.0)
    assert awaited.value == "after"


def test_closing_an_entry_awaited_on_a_closed_loop_still_removes_it() -> None:
    overlay = Overlay()
    handle = overlay.show(BasicDialog(title="Title"), backdrop=True)
    loop = asyncio.new_event_loop()
    future: asyncio.Future[OverlayResult[Any]] = loop.create_future()
    future.add_done_callback(lambda _future: None)
    loop.close()
    handle._outcome._future = future

    handle.close("closed")

    assert overlay.open_entries == ()
    assert handle.result().value == "closed"


def test_the_listener_of_a_handle_runs_once_with_the_entry_off_the_overlay() -> None:
    overlay = Overlay()
    handle = overlay.show(BasicDialog(title="Title"))
    seen: list[tuple[bool, int]] = []
    handle._on_ended(lambda: seen.append((handle.done(), len(overlay.open_entries))))
    assert seen == []

    handle.close("first")
    handle.close("second")

    assert seen == [(True, 0)]


def test_a_listener_added_to_an_ended_entry_runs_at_once() -> None:
    handle = Overlay().show(BasicDialog(title="Title"))
    handle.close()
    seen: list[bool] = []

    handle._on_ended(lambda: seen.append(True))

    assert seen == [True]


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_listener_that_raises_does_not_stop_the_overlay_from_unmounting(nuiitivet_mount: Any) -> None:
    overlay = Overlay()
    host = nuiitivet_mount(overlay)
    host.layout(400, 300)
    seen: list[str] = []

    def raise_() -> None:
        seen.append("raised")
        raise ValueError("listener")

    overlay.show(BasicDialog(title="One"))._on_ended(raise_)
    overlay.show(BasicDialog(title="Two"))._on_ended(lambda: seen.append("told"))

    host.close()

    assert seen == ["raised", "told"]
    assert overlay.open_entries == ()
