"""Tests for the ``key_shortcut()`` modifier and its dispatch tiers.

Covers the node wiring (attach, compose, re-apply) and the scope rules:
FOREGROUND (the default) fires without focus but not when the subtree is hidden,
covered by a route, or behind a blocking overlay; FOCUS fires only inside the
focused subtree; MOUNT fires even when occluded. Ambiguous FOREGROUND/MOUNT
matches fire nothing.
"""

from __future__ import annotations

from typing import Callable

import pytest

import nuiitivet as nv
from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.input.codes import MOD_ACCEL, MOD_SHIFT, accel_mask
from nuiitivet.input.shortcut import Shortcut, ShortcutBinding, ShortcutScope
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.deck import Deck
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.tooltip_widgets import Tooltip
from nuiitivet.material.transition_spec import MaterialTransitions
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.modifiers.tooltip import TooltipBox, tooltip
from nuiitivet.observable import State, StateBase
from nuiitivet.observable.computed import ComputedState
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.runtime.app import App
from nuiitivet.runtime.shortcut_dispatch import is_foreground
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.widget_kernel import WidgetKernel
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, InteractionRegion, PointerInputNode, ShortcutNode


def _box() -> Box:
    return Box(width=Sizing.fixed(100), height=Sizing.fixed(50))


def _focusable_box(**kwargs) -> InteractionRegion:
    box = _box().modifier(nv.focusable(**kwargs))
    assert isinstance(box, InteractionRegion)
    return box


def _focus(app: Window, region: InteractionRegion) -> None:
    node = region.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    app.request_focus(node)


def _press_accel_s(app: Window) -> bool:
    return app._dispatch_key_press("s", accel_mask())


def test_exported_from_modifiers_and_root() -> None:
    from nuiitivet.modifiers import key_shortcut as from_modifiers

    assert nv.key_shortcut is from_modifiers
    assert nv.ShortcutScope is ShortcutScope


def test_attaches_shortcut_node_and_accepts_a_spec_string() -> None:
    wrapped = _box().modifier(key_shortcut("Accel+D", on_trigger=lambda: None))
    assert isinstance(wrapped, InteractionRegion)

    node = wrapped.get_node(ShortcutNode)
    assert isinstance(node, ShortcutNode)
    assert [b.shortcut for b in node.bindings] == [Shortcut("d", MOD_ACCEL)]
    assert node.bindings[0].scope is ShortcutScope.FOREGROUND


def test_composes_without_clobbering_neighbouring_modifiers() -> None:
    clicks: list[int] = []
    wrapped = (
        _focusable_box()
        .modifier(nv.clickable(on_click=lambda: clicks.append(1)))
        .modifier(key_shortcut("Accel+D", on_trigger=lambda: None))
        .modifier(key_shortcut("Accel+Shift+D", on_trigger=lambda: None))
    )
    assert isinstance(wrapped, InteractionRegion)

    node = wrapped.get_node(ShortcutNode)
    assert isinstance(node, ShortcutNode)

    # Both gestures live on the one node, and the click/focus wiring survived.
    assert {b.shortcut for b in node.bindings} == {
        Shortcut("d", MOD_ACCEL),
        Shortcut("d", MOD_ACCEL | MOD_SHIFT),
    }
    assert isinstance(wrapped.get_node(PointerInputNode), PointerInputNode)
    assert isinstance(wrapped.get_node(FocusNode), FocusNode)


def test_reapplying_the_same_gesture_replaces_rather_than_stacks() -> None:
    fired: list[str] = []
    box = _box()
    box.modifier(key_shortcut("Accel+D", on_trigger=lambda: fired.append("old")))
    wrapped = box.modifier(key_shortcut("Accel+D", on_trigger=lambda: fired.append("new")))
    assert isinstance(wrapped, InteractionRegion)

    node = wrapped.get_node(ShortcutNode)
    assert isinstance(node, ShortcutNode)
    assert len(node.bindings) == 1

    node.trigger(node.bindings[0])
    assert fired == ["new"]


# --- FOREGROUND (the default) -------------------------------------------------


def test_foreground_fires_with_nothing_focused() -> None:
    # The paint-canvas case: no focus anywhere, the shortcut still fires.
    saved: list[str] = []
    canvas = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("save")))
    app = App(Window(content=Column([canvas])))._main_window
    app.app._build_windows()

    assert app._focused_node is None
    assert _press_accel_s(app) is True
    assert saved == ["save"]


def test_the_harness_fires_accel_s_from_an_int_mask() -> None:
    saved: list[str] = []
    canvas = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("save")))
    with AppHarness(Column([canvas]), size=(200, 100)) as app:
        assert app.key("s", MOD_ACCEL)["modifiers"] == accel_mask()
    assert saved == ["save"]


def test_foreground_fires_while_focus_is_elsewhere() -> None:
    saved: list[str] = []
    canvas = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("save")))
    toolbar_field = _focusable_box()
    app = App(Window(content=Column([canvas, toolbar_field])))._main_window
    app.app._build_windows()

    _focus(app, toolbar_field)
    assert _press_accel_s(app) is True
    assert saved == ["save"]


def test_focused_widget_gets_first_refusal() -> None:
    fired: list[str] = []

    # A focused text-field-like widget that consumes every unmodified key.
    def on_key(key: str, modifier_keys: int) -> bool:
        return modifier_keys == 0

    field = _focusable_box(on_key=on_key)
    canvas = _box().modifier(key_shortcut("s", on_trigger=lambda: fired.append("brush")))
    app = App(Window(content=Column([canvas, field])))._main_window
    app.app._build_windows()
    _focus(app, field)

    # A bare "s" is eaten by the field; the shortcut tier is never reached.
    assert app._dispatch_key_press("s", 0) is True
    assert fired == []

    # With nothing focused, the same bare "s" reaches the shortcut.
    app.request_focus(None)
    assert app._dispatch_key_press("s", 0) is True
    assert fired == ["brush"]


def test_foreground_does_not_fire_when_hidden() -> None:
    saved: list[str] = []
    shown = State(True)
    panel = _box().modifier(
        key_shortcut("Accel+S", on_trigger=lambda: saved.append("save")) | nv.visible(shown)
    )
    app = App(Window(content=Column([panel])))._main_window
    app.app._build_windows()
    app.root.mount(app)  # the visibility condition is observed on mount

    assert _press_accel_s(app) is True
    assert saved == ["save"]

    shown.value = False
    assert _press_accel_s(app) is False
    assert saved == ["save"]


def test_foreground_does_not_fire_when_hidden_by_a_visible_applied_before_it() -> None:
    saved: list[str] = []
    shown = State(True)
    save = Button("Save", on_click=lambda: None).modifier(
        nv.visible(shown) | key_shortcut("Accel+S", on_trigger=lambda: saved.append("save"))
    )
    with AppHarness(Column([save]), size=(200, 100)) as app:
        assert _press_accel_s(app.window) is True

        shown.value = False
        assert _press_accel_s(app.window) is False
        assert saved == ["save"]

        shown.value = True
        assert _press_accel_s(app.window) is True
    assert saved == ["save", "save"]


async def test_foreground_fires_until_a_fade_applied_before_it_has_ended() -> None:
    saved: list[str] = []
    shown = State(True)
    fade = TransitionDefinition(motion=LinearMotion(0.1), pattern=FadePattern(start_alpha=0.0))
    save = Button("Save", on_click=lambda: None).modifier(
        nv.visible(shown, transition=fade) | key_shortcut("Accel+S", on_trigger=lambda: saved.append("save"))
    )
    with AppHarness(Column([save]), size=(200, 100)) as app:
        await app.idle()
        shown.value = False
        await app.idle()
        assert _press_accel_s(app.window) is True
        await app.wait_for(lambda: not is_foreground(save))
        assert _press_accel_s(app.window) is False
    assert saved == ["save"]


def test_of_two_widgets_that_take_turns_the_one_shown_fires() -> None:
    fired: list[str] = []
    first = State(True)
    second = ComputedState(lambda: not first.value)

    def pane(name: str, shown: StateBase[bool]) -> Widget:
        return _box().modifier(nv.visible(shown) | key_shortcut("Accel+S", on_trigger=lambda: fired.append(name)))

    with AppHarness(Column([pane("first", first), pane("second", second)]), size=(200, 200)) as app:
        assert _press_accel_s(app.window) is True
        first.value = False
        assert _press_accel_s(app.window) is True
    assert fired == ["first", "second"]


def test_mount_fires_when_hidden_by_a_visible_applied_before_it() -> None:
    fired: list[str] = []
    panel = _box().modifier(
        nv.visible(False) | key_shortcut("Accel+S", on_trigger=lambda: fired.append("app"), scope=ShortcutScope.MOUNT)
    )
    with AppHarness(Column([panel]), size=(200, 100)) as app:
        assert _press_accel_s(app.window) is True
    assert fired == ["app"]


@pytest.mark.parametrize(
    "make",
    [
        lambda: Button("Save", on_click=lambda: None, disabled=True),
        lambda: TextField(State(""), disabled=True),
        lambda: Button("Save", on_click=lambda: None, disabled=True).modifier(nv.visible(True)),
        lambda: Button("Save", on_click=lambda: None).modifier(nv.block_focus_traversal()),
        lambda: Collapsible(_box(), opened=False),
    ],
    ids=["disabled_button", "disabled_field", "disabled_button_visible", "block_focus_traversal", "closed_collapsible"],
)
def test_foreground_fires_on_a_shown_widget_that_tab_does_not_enter(make: Callable[[], Widget]) -> None:
    fired: list[str] = []
    panel = make().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("save")))
    with AppHarness(Column([panel]), size=(200, 100)) as app:
        assert _press_accel_s(app.window) is True
    assert fired == ["save"]


@pytest.mark.parametrize(
    ("modifier", "reached"),
    [
        (nv.passthrough_pointer(), True),
        (nv.absorb_pointer(), True),
        (nv.block_focus_traversal(), False),
        (nv.passthrough_pointer() | nv.block_focus_traversal(), False),
        (nv.visible(False), False),
    ],
    ids=["passthrough", "absorb", "block_focus_traversal", "both", "hidden"],
)
def test_foreground_fires_where_tab_reaches(nuiitivet_app, modifier, reached: bool) -> None:
    saved: list[str] = []
    stop = Clickable(on_click=lambda: None, width=20, height=20)
    panel = Column([stop]).modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("save")))
    window = nuiitivet_app(Column([panel.modifier(modifier)]), size=(200, 100)).window

    assert [node.owner for node in window._collect_focus_nodes()] == ([stop] if reached else [])
    assert _press_accel_s(window) is reached
    assert saved == (["save"] if reached else [])


def test_foreground_does_not_fire_on_an_owner_that_blocks_tab_itself() -> None:
    saved: list[str] = []
    owner = Clickable(on_click=lambda: None, disabled=True, width=20, height=20)
    node = ShortcutNode()
    node.bind(ShortcutBinding(Shortcut("s", MOD_ACCEL), lambda: saved.append("save"), ShortcutScope.FOREGROUND))
    owner.add_node(node)
    with AppHarness(Column([owner]), size=(200, 100)) as app:
        assert _press_accel_s(app.window) is False

        owner.disabled = False
        assert _press_accel_s(app.window) is True
    assert saved == ["save"]


def test_foreground_does_not_fire_on_a_covered_route() -> None:
    # A covered route stays mounted, so without the displayed check the previous
    # screen's shortcuts would keep firing on the current one.
    saved: list[str] = []
    home = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("home")))
    app = App(Window(content=home))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert _press_accel_s(app) is True
    assert saved == ["home"]

    app.navigator.push(_box())
    assert _press_accel_s(app) is False
    assert saved == ["home"]


def test_a_route_pushing_in_covers_the_one_below_from_the_start() -> None:
    # The push transition paints both screens, but the keys belong to the
    # incoming one from the first frame of it.
    saved: list[str] = []
    home = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("home")))
    detail = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("detail")))
    app = App(Window(content=home))._main_window
    app.app._build_windows()
    app.root.mount(app)

    app.navigator.push(detail, transition=MaterialTransitions.page())
    assert app.navigator._transition is not None
    assert _press_accel_s(app) is True
    assert saved == ["detail"]


def test_foreground_does_not_fire_behind_a_blocking_overlay() -> None:
    saved: list[str] = []
    home = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("home")))
    app = App(Window(content=home))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert _press_accel_s(app) is True

    app.overlay.show(_box(), backdrop=True)
    assert _press_accel_s(app) is False
    assert saved == ["home"]


def test_a_shortcut_inside_the_modal_still_fires() -> None:
    fired: list[str] = []
    home = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("home")))
    app = App(Window(content=home))._main_window
    app.app._build_windows()
    app.root.mount(app)

    dialog = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("dialog")))
    app.overlay.show(dialog, backdrop=True)

    assert _press_accel_s(app) is True
    assert fired == ["dialog"]


def test_an_entry_that_lets_its_anchor_through_blocks_none_of_the_shortcuts_behind() -> None:
    # The focus may stay on the anchor, so its shortcuts agree with the Tab sequence.
    saved: list[str] = []
    home = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: saved.append("home")))
    app = App(Window(content=home))._main_window
    app.app._build_windows()
    app.root.mount(app)

    app.overlay.show(_box(), passthrough_rect=lambda: (0.0, 0.0, 100.0, 50.0))
    assert _press_accel_s(app) is True
    assert saved == ["home"]


def test_a_nested_entry_that_lets_its_anchor_through_blocks_none_of_a_dialog_shortcuts() -> None:
    fired: list[str] = []
    nested = Overlay()
    app = App(Window(content=nested))._main_window
    app.app._build_windows()
    app.root.mount(app)

    lower = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("lower")))
    nested.show(lower, backdrop=True)
    nested.show(_box(), passthrough_rect=lambda: (0.0, 0.0, 100.0, 50.0))

    assert _press_accel_s(app) is True
    assert fired == ["lower"]


def test_a_passthrough_entry_above_a_dialog_blocks_none_of_its_shortcuts() -> None:
    fired: list[str] = []
    app = App(Window(content=_box()))._main_window
    app.app._build_windows()
    app.root.mount(app)

    dialog = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("dialog")))
    app.overlay.show(dialog, backdrop=True)
    app.overlay.show(_box(), passthrough=True)

    assert _press_accel_s(app) is True
    assert fired == ["dialog"]


def test_a_blocking_dialog_above_a_dialog_blocks_its_shortcuts() -> None:
    fired: list[str] = []
    app = App(Window(content=_box()))._main_window
    app.app._build_windows()
    app.root.mount(app)

    lower = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("lower")))
    app.overlay.show(lower, backdrop=True)
    app.overlay.show(_box(), passthrough=True)
    app.overlay.show(_box(), backdrop=True)

    assert _press_accel_s(app) is False
    assert fired == []


def test_a_nested_overlay_hides_a_dialog_only_under_a_blocking_entry() -> None:
    # The window's overlay is empty, so only the nested overlay's own layers decide.
    fired: list[str] = []
    nested = Overlay()
    app = App(Window(content=nested))._main_window
    app.app._build_windows()
    app.root.mount(app)

    lower = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("lower")))
    nested.show(lower, backdrop=True)
    nested.show(_box(), passthrough=True)
    assert _press_accel_s(app) is True

    nested.show(_box(), backdrop=True)
    assert _press_accel_s(app) is False
    assert fired == ["lower"]


async def test_a_shortcut_in_a_dialog_fires_while_a_tooltip_is_open() -> None:
    pressed: list[str] = []
    root = Container(width="wt", height="wt")
    with AppHarness(root, size=(800, 600)) as app:
        content = Column(
            [IconButton("close", on_click=lambda: None, key="x").modifier(tooltip(Tooltip("Close")))],
            width="wt",
            height="wt",
        ).modifier(key_shortcut("D", on_trigger=lambda: pressed.append("D")))
        MaterialOverlay.of(root, root=True).dialog(content)
        await app.idle()
        assert app.key("d", require_handled=False)["handled"]

        box: WidgetKernel | None = app.get(key="x").widget
        while not isinstance(box, TooltipBox):
            assert box is not None
            box = box.parent
        box.is_open.value = True
        await app.idle()

        assert app.key("d", require_handled=False)["handled"]
        assert pressed == ["D", "D"]


def test_foreground_does_not_fire_on_a_hidden_deck_page() -> None:
    # A Deck keeps every page mounted; only the selected one is on screen, so only
    # its shortcuts are live. Same boundary Tab stops at.
    fired: list[str] = []
    page0 = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("page0")))
    page1 = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("page1")))
    index = State(0)
    app = App(Window(content=Column([Deck(children=[page0, page1], index=index)])))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert _press_accel_s(app) is True
    assert fired == ["page0"]

    index.value = 1
    assert _press_accel_s(app) is True
    assert fired == ["page0", "page1"]


def test_foreground_does_not_fire_inside_a_closed_collapsible() -> None:
    fired: list[str] = []
    opened = State(True)
    panel = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("panel")))
    app = App(Window(content=Column([Collapsible(panel, opened=opened)])))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert _press_accel_s(app) is True
    assert fired == ["panel"]

    opened.value = False
    assert _press_accel_s(app) is False
    assert fired == ["panel"]


def test_foreground_does_not_fire_inside_a_disabled_clickable() -> None:
    fired: list[str] = []
    disabled = State(False)
    label = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("button")))
    app = App(Window(content=Column([Clickable(label, disabled=disabled)])))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert _press_accel_s(app) is True
    assert fired == ["button"]

    disabled.value = True
    assert _press_accel_s(app) is False
    assert fired == ["button"]


class _RaisingNarrowColumn(Column):
    """A container whose ``focus_traversal_children()`` raises."""

    def focus_traversal_children(self) -> list:
        raise RuntimeError("narrowing failed")


def test_foreground_does_not_fire_under_a_container_whose_narrowing_raises() -> None:
    # Tab descends into no child of a container whose focus_traversal_children()
    # raises, so a shortcut below it is out of the foreground too.
    fired: list[str] = []
    panel = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("panel")))
    app = App(Window(content=Column([_RaisingNarrowColumn([panel])])))._main_window
    app.app._build_windows()
    app.root.mount(app)

    walked = [widget for root in app._focus_traversal_roots() for widget in app._iter_focus_traversal(root)]
    assert all(widget is not panel for widget in walked)
    assert not is_foreground(panel)
    assert _press_accel_s(app) is False
    assert fired == []


def test_ambiguous_foreground_match_fires_nothing() -> None:
    fired: list[str] = []
    a = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("a")))
    b = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("b")))
    app = App(Window(content=Column([a, b])))._main_window
    app.app._build_windows()

    assert _press_accel_s(app) is False
    assert fired == []


# --- FOCUS (opt-in) -----------------------------------------------------------


def _pane(child: InteractionRegion, on_trigger) -> InteractionRegion:
    pane = Column([child]).modifier(
        key_shortcut("Accel+S", on_trigger=on_trigger, scope=ShortcutScope.FOCUS)
    )
    assert isinstance(pane, InteractionRegion)
    return pane


def test_focus_scope_routes_to_the_focused_pane_only() -> None:
    # Two panes displayed at once, both binding the same gesture: only focus can
    # decide, and FOREGROUND would (rightly) call it ambiguous.
    saved: list[str] = []
    editor_a = _focusable_box()
    editor_b = _focusable_box()
    app = App(
        Window(content=Column([_pane(editor_a, lambda: saved.append("a")), _pane(editor_b, lambda: saved.append("b"))]))
    )._main_window
    app.app._build_windows()

    _focus(app, editor_a)
    assert _press_accel_s(app) is True
    assert saved == ["a"]

    _focus(app, editor_b)
    assert _press_accel_s(app) is True
    assert saved == ["a", "b"]


def test_focus_scope_does_not_fire_when_focus_is_outside_or_absent() -> None:
    saved: list[str] = []
    inside = _focusable_box()
    outside = _focusable_box()
    app = App(Window(content=Column([_pane(inside, lambda: saved.append("pane")), outside])))._main_window
    app.app._build_windows()

    assert _press_accel_s(app) is False

    _focus(app, outside)
    assert _press_accel_s(app) is False

    _focus(app, inside)
    assert _press_accel_s(app) is True
    assert saved == ["pane"]


def test_focus_scope_innermost_wins() -> None:
    fired: list[str] = []
    leaf = _focusable_box()
    inner = _pane(leaf, lambda: fired.append("inner"))
    outer = Column([inner]).modifier(
        key_shortcut("Accel+S", on_trigger=lambda: fired.append("outer"), scope=ShortcutScope.FOCUS)
    )
    app = App(Window(content=outer))._main_window
    app.app._build_windows()

    _focus(app, leaf)
    assert _press_accel_s(app) is True
    assert fired == ["inner"]


def test_focus_scope_wins_over_foreground() -> None:
    # Narrowest scope first: whatever is closest to the user's attention.
    fired: list[str] = []
    leaf = _focusable_box()
    pane = _pane(leaf, lambda: fired.append("focus"))
    background = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("foreground")))
    app = App(Window(content=Column([pane, background])))._main_window
    app.app._build_windows()

    _focus(app, leaf)
    assert _press_accel_s(app) is True
    assert fired == ["focus"]


# --- MOUNT --------------------------------------------------------------------


def test_mount_scope_survives_navigation() -> None:
    # How an app-wide command is expressed: bound on the content root, which
    # stays mounted when a route covers it.
    quit_calls: list[str] = []
    home = _box().modifier(
        key_shortcut("Accel+Q", on_trigger=lambda: quit_calls.append("quit"), scope=ShortcutScope.MOUNT)
    )
    app = App(Window(content=home))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert app._dispatch_key_press("q", accel_mask()) is True

    app.navigator.push(_box())
    assert app._dispatch_key_press("q", accel_mask()) is True
    assert quit_calls == ["quit", "quit"]


def test_foreground_wins_over_mount() -> None:
    fired: list[str] = []
    app_wide = _box().modifier(
        key_shortcut("Accel+S", on_trigger=lambda: fired.append("mount"), scope=ShortcutScope.MOUNT)
    )
    panel = _box().modifier(key_shortcut("Accel+S", on_trigger=lambda: fired.append("foreground")))
    app = App(Window(content=Column([app_wide, panel])))._main_window
    app.app._build_windows()

    assert _press_accel_s(app) is True
    assert fired == ["foreground"]


@pytest.mark.nuiitivet(callback_errors="off")
def test_handler_exception_is_contained() -> None:
    def boom() -> None:
        raise RuntimeError("shortcut handler blew up")

    app = App(Window(content=Column([_box().modifier(key_shortcut("Accel+S", on_trigger=boom))])))._main_window
    app.app._build_windows()

    # Consumed (a binding matched) and the exception does not escape dispatch.
    assert _press_accel_s(app) is True
