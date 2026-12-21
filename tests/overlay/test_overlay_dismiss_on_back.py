"""What a back action, such as Esc, does to an entry shown with each ``dismiss_on_back``."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Any, Callable

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.material.menu import Menu, MenuItem, SubMenuItem
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.sheet import BottomSheet, SideSheet
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.tooltip_widgets import Tooltip
from nuiitivet.modifiers.context_menu import context_menu
from nuiitivet.modifiers.popup import popup
from nuiitivet.modifiers.tooltip import tooltip
from nuiitivet.modifiers.will_pop import will_pop
from nuiitivet.observable.value import State
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.overlay_entry import OverlayEntry
from nuiitivet.overlay.result import OverlayDismissReason
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness
from nuiitivet.transition.spec import Transitions
from nuiitivet.widgeting.widget import Widget


def _box() -> Container:
    return Container(width=100, height=60)


def _routes(app: AppHarness) -> int:
    return len(app.route_stack)


async def _escape(app: AppHarness) -> None:
    """Press Esc, checking that the window foretells whether it handles it."""
    foretold = app.window.can_handle_back_event()
    handled = await app.window.handle_back_event()
    assert foretold is handled
    await app.idle()
    await app.wait_for(lambda: not app.in_transition)


# --- An entry that ignores the back action ------------------------------------


async def test_a_blocking_entry_that_ignores_back_stops_it(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    app.window.navigator.push(Container())
    await app.wait_for(lambda: not app.in_transition)
    overlay = app.window.overlay
    dialog = overlay.show(_box(), backdrop=True)
    blocker = overlay.show(_box(), dismiss_on_back=False)

    await _escape(app)

    assert not blocker.done()
    assert not dialog.done()
    assert _routes(app) == 2


async def test_a_back_action_goes_past_a_passthrough_entry_to_the_dialog_below(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    dialog = overlay.show(_box(), backdrop=True)
    notices = [overlay.show(_box(), passthrough=True, dismiss_on_back=False) for _ in range(2)]

    await _escape(app)

    assert dialog.done() and dialog.result().reason is OverlayDismissReason.CLOSED
    assert not any(notice.done() for notice in notices)


async def test_a_back_action_goes_past_a_passthrough_entry_to_the_navigator(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    app.window.navigator.push(Container())
    await app.wait_for(lambda: not app.in_transition)
    notice = app.window.overlay.show(_box(), passthrough=True, dismiss_on_back=False)

    await _escape(app)

    assert _routes(app) == 1
    assert not notice.done()


async def test_a_lone_passthrough_entry_leaves_the_back_action_unhandled(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    notice = app.window.overlay.show(_box(), passthrough=True, dismiss_on_back=False)

    assert app.window.can_handle_back_event() is False
    assert await app.window.handle_back_event() is False
    assert not notice.done()


async def test_a_dialog_above_an_entry_that_ignores_back_closes(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    blocker = overlay.show(_box(), dismiss_on_back=False)
    dialog = overlay.show(_box())

    await _escape(app)
    assert dialog.done()

    await _escape(app)
    assert not blocker.done()


@pytest.mark.parametrize("passthrough", [False, True])
async def test_will_pop_is_not_asked_by_an_entry_that_ignores_back(nuiitivet_app: Any, passthrough: bool) -> None:
    asked: list[str] = []

    def refuse(name: str) -> Callable[[], bool]:
        def on_will_pop() -> bool:
            asked.append(name)
            return False

        return on_will_pop

    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    overlay.show(_box().modifier(will_pop(on_will_pop=refuse("dialog"))))
    overlay.show(
        _box().modifier(will_pop(on_will_pop=refuse("top"))),
        passthrough=passthrough,
        dismiss_on_back=False,
    )

    await _escape(app)

    assert asked == (["dialog"] if passthrough else [])
    assert len(overlay.open_entries) == 2


def test_an_outside_tap_still_closes_an_entry_that_ignores_back(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    handle = app.window.overlay.show(_box(), dismiss_on_outside_tap=True, dismiss_on_back=False)
    app.settle()

    app.click(x=5, y=5)
    app.settle()

    assert handle.done() and handle.result().reason is OverlayDismissReason.OUTSIDE_TAP


@pytest.mark.asyncio
async def test_the_close_topmost_methods_close_what_a_back_action_closes() -> None:
    for close_async in (False, True):
        overlay = Overlay()
        dialog = overlay.show(_box())
        notice = overlay.show(_box(), passthrough=True, dismiss_on_back=False)

        if close_async:
            assert await overlay.async_request_close_topmost() is True
            assert await overlay.async_request_close_topmost() is False
        else:
            overlay.close_topmost()
            overlay.close_topmost()

        assert dialog.done()
        assert not notice.done()


async def test_an_inserted_entry_closes_on_back(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    app.window.overlay.insert_entry(OverlayEntry(builder=_box))

    await _escape(app)

    assert app.window.overlay.open_entries == ()


# --- An entry animating out ----------------------------------------------------


async def test_an_exiting_snackbar_does_not_hold_back_the_dialog(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    dialog = overlay.dialog(_box())
    snackbar = overlay.snackbar("Saved", duration=60.0)
    await app.wait_for(lambda: not app.in_transition)
    snackbar.close()
    assert len(overlay.open_entries) == 2, "the snackbar is animating out"

    assert app.window.can_handle_back_event() is True
    assert await app.window.handle_back_event() is True

    assert dialog.done()


async def test_a_dialog_animating_out_stops_the_back_action(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    app.window.navigator.push(Container())
    overlay = app.window.overlay
    dialog = overlay.dialog(_box())
    await app.wait_for(lambda: not app.in_transition)
    dialog.close(None)
    assert len(overlay.open_entries) == 1, "the dialog is animating out"

    assert app.window.can_handle_back_event() is True
    assert await app.window.handle_back_event() is True

    assert _routes(app) == 2


# --- The window foretells what it does, over every stack of entries -------------


@dataclass(frozen=True)
class _Shape:
    passthrough: bool
    dismiss_on_back: bool
    exiting: bool

    def __str__(self) -> str:
        return "-".join(
            (
                "pass" if self.passthrough else "block",
                "closes" if self.dismiss_on_back else "ignores",
                "exiting" if self.exiting else "open",
            )
        )


_SHAPES = [_Shape(*flags) for flags in product((False, True), repeat=3)]
_STACKS: list[tuple[_Shape, ...]] = [(), *((s,) for s in _SHAPES), *product(_SHAPES, repeat=2)]


@pytest.mark.parametrize("pushed", [False, True], ids=["root", "pushed"])
@pytest.mark.parametrize("stack", _STACKS, ids=lambda stack: "+".join(map(str, stack)) or "none")
async def test_can_handle_agrees_with_handle(stack: tuple[_Shape, ...], pushed: bool) -> None:
    window = App(Window(content=Container())).main_window
    window.app._build_windows()
    if pushed:
        window.navigator.push(Container())
    overlay = window.overlay
    # An exit motion that no clock drives, so an exiting entry stays on screen.
    overlay._layer_stack._should_animate = lambda layer: layer.entry in exiting  # type: ignore[method-assign]
    exiting: set[OverlayEntry] = set()
    handles = []
    for shape in stack:
        handle = overlay.show(_box(), passthrough=shape.passthrough, dismiss_on_back=shape.dismiss_on_back)
        handles.append(handle)
        if shape.exiting:
            exiting.add(handle._entry)
            handle.close()
    was_open = [not handle.done() for handle in handles]
    assert len(overlay.open_entries) == len(stack)

    foretold = window.can_handle_back_event()
    handled = await window.handle_back_event()

    assert foretold is handled
    popped = pushed and not window.navigator.can_pop()
    closed = [i for i, handle in enumerate(handles) if was_open[i] and handle.done()]
    assert len(closed) + popped <= 1
    assert handled is bool(closed or popped or any(not shape.passthrough for shape in stack))
    if closed:
        assert stack[closed[0]].dismiss_on_back
        above = stack[closed[0] + 1 :]
        assert all(shape.passthrough and not shape.dismiss_on_back for shape in above)


# --- A focused field that undoes its edit ----------------------------------------


def _draft_field() -> TextField:
    return TextField.deferred("100", on_commit=lambda text: None, key="field")


async def test_a_field_undoes_its_edit_under_a_snackbar(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(_draft_field(), size=(400, 300))
    app.type("5", key="field")
    snackbar = app.window.overlay.snackbar("Saved", duration=60.0)

    await _escape(app)

    assert app.get(key="field").widget.value == "100"
    assert not snackbar.done()


async def test_an_entry_that_ignores_back_keeps_it_from_the_field_behind(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(_draft_field(), size=(400, 300))
    app.type("5", key="field")
    # The rect leaves the focus on the field, as the anchor of a popup.
    app.window.overlay.show(
        _box(), dismiss_on_back=False, passthrough_rect=lambda: (0.0, 0.0, 400.0, 300.0)
    )

    await _escape(app)

    assert app.get(key="field").widget.value == "1005"


async def test_a_field_inside_a_dialog_that_ignores_back_undoes_its_edit(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    dialog = app.window.overlay.dialog(
        Container(_draft_field(), width=200, height=100), dismiss_on_back=False, transition=Transitions.empty()
    )
    await app.idle()
    app.type("5", key="field")
    app.window.overlay.snackbar("Saved", duration=60.0)

    await _escape(app)

    assert app.get(key="field").widget.value == "100"
    assert not dialog.done()


# --- The Material shortcuts -------------------------------------------------------


async def test_escape_closes_the_dialog_under_a_snackbar(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    dialog = overlay.dialog(_box())
    snackbar = overlay.snackbar("Saved", duration=60.0)

    app.key("escape")
    await app.idle()

    assert dialog.done()
    assert not snackbar.done()


@pytest.mark.parametrize("passthrough", [False, True])
async def test_escape_closes_no_loading_indicator(nuiitivet_app: Any, passthrough: bool) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay: MaterialOverlay = app.window.overlay
    dialog = overlay.dialog(_box())

    async with overlay.while_loading(passthrough=passthrough):
        await _escape(app)
        assert dialog.done() is passthrough
        assert len(overlay._entry_to_layer) == (1 if passthrough else 2)

    assert len(overlay._entry_to_layer) == (0 if passthrough else 1), "leaving the block closes the indicator"


@pytest.mark.parametrize("passthrough", [False, True])
async def test_escape_cancels_a_loading_that_lets_it(nuiitivet_app: Any, passthrough: bool) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay: MaterialOverlay = app.window.overlay
    dialog = overlay.dialog(_box())
    loading = overlay.loading(passthrough=passthrough, dismiss_on_back=True)

    await _escape(app)

    assert (await loading).reason is OverlayDismissReason.CLOSED
    assert not dialog.done()


@pytest.mark.parametrize(
    "show",
    [
        lambda o, back: o.dialog(_box(), **back),
        lambda o, back: o.side_sheet(SideSheet(_box(), headline="Sheet"), **back),
        lambda o, back: o.bottom_sheet(BottomSheet(_box(), headline="Sheet"), **back),
    ],
    ids=["dialog", "side_sheet", "bottom_sheet"],
)
async def test_escape_closes_a_modal_unless_it_ignores_back(
    nuiitivet_app: Any, show: Callable[[MaterialOverlay, dict[str, bool]], Any]
) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    kept = show(app.window.overlay, {"dismiss_on_back": False})
    closed = show(app.window.overlay, {})
    await app.wait_for(lambda: not app.in_transition)

    await _escape(app)
    assert closed.done()

    await app.wait_for(lambda: len(app.window.overlay.open_entries) == 1)
    await _escape(app)
    assert not kept.done()


# --- The popup modifiers ------------------------------------------------------------


async def _opened(app: AppHarness, count: int) -> None:
    await app.wait_for(lambda: len(app.window.overlay.open_entries) == count)


@pytest.mark.parametrize("passthrough", [False, True])
@pytest.mark.parametrize("dismiss_on_back", [True, False])
async def test_escape_and_a_popup(nuiitivet_app: Any, passthrough: bool, dismiss_on_back: bool) -> None:
    is_open = State(False)
    anchor = _box().modifier(
        popup(_box(), is_open=is_open, passthrough=passthrough, dismiss_on_back=dismiss_on_back)
    )
    app = nuiitivet_app(Column([anchor]), size=(400, 300))
    is_open.value = True
    await _opened(app, 1)

    await _escape(app)

    assert len(app.window.overlay.open_entries) == (0 if dismiss_on_back else 1)


async def test_escape_closes_a_popup_and_a_context_menu_by_default(nuiitivet_app: Any) -> None:
    for modifier in (popup, context_menu):
        is_open = State(False)
        app = nuiitivet_app(Column([_box().modifier(modifier(_box(), is_open=is_open))]), size=(400, 300))
        is_open.value = True
        await _opened(app, 1)

        await _escape(app)

        await app.wait_for(lambda: is_open.value is False)


async def test_escape_hides_a_tooltip_before_it_closes_the_dialog(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    anchor: Widget = Container(width=60, height=30, key="anchor").modifier(
        tooltip(Tooltip("Hint"), show_delay=0.0)
    )
    dialog = overlay.dialog(Container(anchor, width=200, height=100), transition=Transitions.empty())
    await app.idle()
    app.hover(key="anchor")
    await _opened(app, 2)

    await _escape(app)
    assert not dialog.done()

    await _opened(app, 1)
    await _escape(app)
    assert dialog.done()


async def test_escape_closes_a_submenu_before_its_menu(nuiitivet_app: Any) -> None:
    is_open = State(False)
    menu = Menu(items=[SubMenuItem("More", items=[MenuItem("Deep")], key="more")])
    app = nuiitivet_app(Column([_box().modifier(popup(menu, is_open=is_open))]), size=(400, 300))
    is_open.value = True
    await _opened(app, 1)
    app.click(key="more")
    await _opened(app, 2)

    await _escape(app)
    assert len(app.window.overlay.open_entries) == 1

    await _escape(app)
    assert app.window.overlay.open_entries == ()
