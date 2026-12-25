"""``mount()`` and its host: the contract a single-widget test runs against."""

from __future__ import annotations

import json
import warnings

import pytest

from nuiitivet.common.contained import report_contained
from nuiitivet.layout.column import Column
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.row import Row
from nuiitivet.material.buttons import Button
from nuiitivet.material.text import Text
from nuiitivet.widgeting.view_model import ViewModel
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.observable import State
from nuiitivet.runtime.app import App
from nuiitivet.runtime.protocols import AppProtocol
from nuiitivet.testing import ContainedCallbackWarning, StaleNodeError, TargetNotFoundError, mount
from nuiitivet.theme.plain_theme import PlainTheme, PlainThemeData
from nuiitivet.theme.theme import Theme


def _text(value: object, key: str) -> Widget:
    """A keyed Text."""
    return Text(value, key=key)  # type: ignore[arg-type]


def test_layout_then_query() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        assert host.get(key="greeting").text == "hello"


def test_settle_before_layout_names_layout() -> None:
    with mount(_text("hello", "greeting")) as host:
        with pytest.raises(RuntimeError, match=r"host\.layout\(width, height\)"):
            host.settle()


def test_state_change_becomes_observable_after_settle() -> None:
    label = State("before")
    with mount(_text(label, "greeting")) as host:
        host.layout(200, 50)
        label.value = "after"
        host.settle()
        assert host.get(key="greeting").text == "after"


def test_unmounts_on_exit() -> None:
    widget = _text("hello", "greeting")
    with mount(widget) as host:
        host.layout(200, 50)
    assert widget._unmounted is True


def test_closed_host_refuses_queries() -> None:
    host = mount(_text("hello", "greeting"))
    host.layout(200, 50)
    host.close()
    with pytest.raises(RuntimeError, match="is closed"):
        host.settle()


def test_close_is_idempotent() -> None:
    host = mount(_text("hello", "greeting"))
    host.layout(200, 50)
    host.close()
    host.close()


# -- the theme half --------------------------------------------------------


class _ThemeProbe(Text):
    """Reports the theme it resolved, which is what the scope has to serve."""

    def __init__(self) -> None:
        super().__init__("probe")
        self.seen_modes: list[str] = []

    def on_mount(self) -> None:  # type: ignore[override]
        super().on_mount()
        self.seen_modes.append(Theme.of(self).mode)


def test_default_mount_serves_a_theme() -> None:
    probe = _ThemeProbe()
    with mount(probe) as host:
        host.layout(200, 50)
        assert probe.seen_modes == ["light"]
        assert host.theme_manager.current.mode == "light"


def test_default_mount_resolves_the_material_colors_nv_app_installs() -> None:
    # Under a theme with no Material extension every Material role resolves
    # transparent, and a Material widget is painted unlike the app it ships in.
    from nuiitivet.material.theme.color_role import ColorRole
    from nuiitivet.material.theme.material_theme import MaterialThemeFactory
    from nuiitivet.theme.resolver import resolve_color_to_rgba

    probe = _ThemeProbe()
    with mount(probe) as host:
        host.layout(200, 50)
        served = resolve_color_to_rgba(ColorRole.PRIMARY, theme=Theme.of(probe))
    app_default = resolve_color_to_rgba(ColorRole.PRIMARY, theme=MaterialThemeFactory.light("#6750A4"))
    assert served == app_default
    assert served != (0, 0, 0, 0)


def test_a_plain_theme_is_served_when_passed() -> None:
    probe = _ThemeProbe()
    with mount(probe, theme=PlainTheme.light()) as host:
        host.layout(200, 50)
        assert Theme.of(probe).extension(PlainThemeData) is not None


def test_explicit_theme_is_the_one_resolved() -> None:
    probe = _ThemeProbe()
    with mount(probe, theme=PlainTheme.dark()) as host:
        host.layout(200, 50)
        assert probe.seen_modes == ["dark"]


def test_push_theme_is_followed_after_mount() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        assert host.theme_manager.current.mode == "light"
        host.push_theme(PlainTheme.dark())
        assert host.theme_manager.current.mode == "dark"


def test_scope_false_mounts_bare() -> None:
    probe = _ThemeProbe()
    with mount(probe, scope=False) as host:
        host.layout(200, 50)
        # No AppScope: Theme.of falls back, deliberately, and this is the only
        # way a test asks for that rather than getting it by accident.
        assert host.root is probe


def test_theme_with_scope_false_is_a_contradiction() -> None:
    with pytest.raises(ValueError, match="contradict"):
        mount(_text("x", "x"), theme=PlainTheme.dark(), scope=False)


# -- the host contract -----------------------------------------------------


def test_invalidate_takes_the_full_signature() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        before = host.invalidate_count
        host.invalidate()
        host.invalidate(immediate=True)
        host.invalidate(immediate=False, content=False)
        assert host.invalidate_count == before + 3
        assert host.invalidations[-1].content is False
        assert host.invalidations[-2].immediate is True


class _Inbox(ComposableWidget):
    """Writes the app's badge as it mounts."""

    def on_mount(self) -> None:
        super().on_mount()
        App.of(self).badge.value = 3

    def build(self) -> Widget:
        return Text("Inbox")


def test_badge_written_on_mount_is_read_from_the_host() -> None:
    with mount(_Inbox()) as host:
        host.layout(200, 100)
        assert host.badge.value == 3


class _ZoomViewModel(ViewModel):
    """Writes the app's UI scale while its screen is mounted."""

    def __init__(self, app: AppProtocol) -> None:
        self._app = app
        self.while_active(self._zoom)

    def _zoom(self) -> None:
        self._app.ui_scale.value = 2.0


class _ZoomScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _ZoomViewModel(App.proxy(self))

    def build(self) -> Widget:
        return Text("Zoomed")


def test_ui_scale_written_through_the_proxy_is_read_from_the_host() -> None:
    with mount(_ZoomScreen()) as host:
        host.layout(200, 100)
        assert host.ui_scale.value == 2.0


def test_settle_does_not_request_a_repaint() -> None:
    """A caller counting repaints must not be counting settle's own."""
    label = State("before")
    with mount(_text(label, "greeting")) as host:
        host.layout(200, 50)
        before = host.invalidate_count
        host.settle()
        assert host.invalidate_count == before


# -- queries ---------------------------------------------------------------


def test_get_reports_what_was_available() -> None:
    with mount(Column(children=[_text("hello", "greeting")])) as host:
        host.layout(200, 50)
        with pytest.raises(TargetNotFoundError) as excinfo:
            host.get(key="nope")
        message = str(excinfo.value)
        assert "key='greeting'" in message
        assert "label='hello'" in message


def test_get_refuses_more_than_one() -> None:
    with mount(Column(children=[_text("dup", "a"), _text("dup", "b")])) as host:
        host.layout(200, 100)
        with pytest.raises(TargetNotFoundError, match="matched 2 widgets"):
            host.get(label="dup")


def test_query_returns_none_but_still_refuses_ambiguity() -> None:
    with mount(Column(children=[_text("dup", "a"), _text("dup", "b")])) as host:
        host.layout(200, 100)
        assert host.query(key="absent") is None
        with pytest.raises(TargetNotFoundError):
            host.query(label="dup")


def test_get_all_counts() -> None:
    with mount(Column(children=[_text("dup", "a"), _text("dup", "b")])) as host:
        host.layout(200, 100)
        assert len(host.get_all(label="dup")) == 2
        assert host.get_all(key="absent") == []


def test_key_and_label_together_is_refused() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        with pytest.raises(TypeError, match="not both"):
            host.get(key="greeting", label="hello")


def test_no_identifier_is_refused() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        with pytest.raises(TypeError, match="key= or label="):
            host.get()


def test_tree_is_a_dict_dump() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        dump = host.tree()
        assert isinstance(dump, dict)
        assert "type" in dump


def test_tree_lists_a_page_that_is_not_shown() -> None:
    with mount(Deck(children=[_text("one", "shown"), _text("two", "hidden")], index=0)) as host:
        host.layout(200, 50)

        assert '"hidden"' in json.dumps(host.tree())


# -- Node ------------------------------------------------------------------


def test_node_is_a_snapshot_and_goes_stale() -> None:
    widget = _text("hello", "greeting")
    with mount(widget) as host:
        host.layout(200, 50)
        node = host.get(key="greeting")
        assert node.key == "greeting"
        widget.unmount()
        with pytest.raises(StaleNodeError, match="re-query"):
            _ = node.text


def test_node_rect_is_captured_at_query_time() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        node = host.get(key="greeting")
        rect = node.rect
        host.layout(400, 100)
        assert node.rect == rect


def test_node_repr_is_readable() -> None:
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)
        assert "key='greeting'" in repr(host.get(key="greeting"))


def test_node_text_of_a_button_is_the_text_it_shows() -> None:
    with mount(Button("Send", key="send")) as host:
        host.layout(200, 60)
        assert host.get(key="send").text == "Send"


def test_node_text_joins_the_texts_a_widget_shows_in_order() -> None:
    with mount(Row([Text("Ada Lovelace"), Text("Mathematician")], key="row")) as host:
        host.layout(400, 50)
        assert host.get(key="row").text == "Ada Lovelace Mathematician"


def test_node_text_leaves_out_a_page_that_is_not_shown() -> None:
    with mount(Deck(children=[Text("one"), Text("two")], index=0, key="deck")) as host:
        host.layout(200, 50)
        assert host.get(key="deck").text == "one"


def test_node_text_of_a_widget_that_shows_no_text_is_none() -> None:
    with mount(Column([Widget()], key="empty")) as host:
        host.layout(200, 50)
        assert host.get(key="empty").text is None


def test_a_held_button_node_goes_stale_once_its_text_changes() -> None:
    label = State("Send")
    with mount(Button(label, key="send")) as host:
        host.layout(200, 60)
        node = host.get(key="send")
        label.value = "Sent"
        host.settle()
        with pytest.raises(StaleNodeError, match="now shows 'Sent', not 'Send'"):
            _ = node.text
        assert host.get(key="send").text == "Sent"


# -- an unmount that raises ------------------------------------------------


class _SkipsSuperOnUnmount(Widget):
    """Its unmount raises when it is the root: ``scope=False`` leaves nothing to contain it."""

    def on_unmount(self) -> None:
        pass


class _LeaksAndSkipsSuperOnUnmount(_SkipsSuperOnUnmount):
    """The same, with a subscription left open for the leak check to find."""

    def __init__(self, source: State[int]) -> None:
        super().__init__()
        self._source = source
        self.seen: list[int] = []

    def on_mount(self) -> None:
        super().on_mount()
        self._source.subscribe(lambda value: self.seen.append(value))


_SKIPPED_SUPER = r"did not call super\(\)\.on_unmount\(\)"


def _hook_that_raises() -> None:
    raise LookupError("the hook failed")


def test_an_unmount_that_raises_still_runs_the_teardown_hooks() -> None:
    ran: list[str] = []
    with pytest.raises(RuntimeError, match=_SKIPPED_SUPER):
        with mount(_SkipsSuperOnUnmount(), scope=False) as host:
            host.layout(100, 100)
            host.add_teardown_hook(lambda: ran.append("ran"))
    assert ran == ["ran"]


def test_an_unmount_error_wins_over_a_raising_teardown_hook() -> None:
    """The unmount failed first, so it is raised; the hook's error rides on it as a note."""
    ran: list[str] = []
    with pytest.raises(RuntimeError, match=_SKIPPED_SUPER) as excinfo:
        with mount(_SkipsSuperOnUnmount(), scope=False) as host:
            host.layout(100, 100)
            host.add_teardown_hook(_hook_that_raises)
            host.add_teardown_hook(lambda: ran.append("ran"))
    assert ran == ["ran"]
    # Not dropped: a hook is a check, and a check that fails silently is not one.
    assert "LookupError: the hook failed" in "\n".join(excinfo.value.__notes__)


def test_an_unmount_that_raises_still_runs_the_leak_check() -> None:
    """Run, so the leak is claimed; not reported, since the unmount error is the likely cause."""
    with pytest.raises(RuntimeError, match=_SKIPPED_SUPER):
        with mount(_LeaksAndSkipsSuperOnUnmount(State(0)), scope=False) as host:
            host.layout(100, 100)
    # Claimed by the first harness's check, so the next one has nothing to report.
    with mount(_text("hello", "greeting")) as host:
        host.layout(200, 50)


def test_an_unmount_that_raises_still_reports_the_contained_errors() -> None:
    """As a warning: the unmount error is the one the test is handed."""
    host = mount(_SkipsSuperOnUnmount(), scope=False)
    host.layout(100, 100)
    report_contained(ValueError("late failure"), owner="X", site="late")
    with pytest.warns(ContainedCallbackWarning, match="late failure"):
        with pytest.raises(RuntimeError, match=_SKIPPED_SUPER):
            host.close()


def test_an_unmount_error_survives_a_contained_warning_turned_into_an_error() -> None:
    """Under ``-W error`` the warning raises; the unmount error must still be the one raised."""
    host = mount(_SkipsSuperOnUnmount(), scope=False)
    host.layout(100, 100)
    report_contained(ValueError("late failure"), owner="X", site="late")
    with warnings.catch_warnings():
        warnings.simplefilter("error", ContainedCallbackWarning)
        with pytest.raises(RuntimeError, match=_SKIPPED_SUPER) as excinfo:
            host.close()
    assert isinstance(excinfo.value.__context__, ContainedCallbackWarning)
