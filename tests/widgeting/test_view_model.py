"""``ViewModel``: active while the widget that created it is mounted."""

from __future__ import annotations

import abc
import asyncio
import gc
import logging
import weakref
from dataclasses import dataclass
from typing import Callable, Iterator, List, Optional

import pytest

import nuiitivet.material as nv
from nuiitivet._interaction.action import settle
from nuiitivet.common.logging_once import _clear_log_once_keys_for_tests
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.material.text import Text
from nuiitivet.observable.protocols import Disposable, OwnedSubscription
from nuiitivet.observable.topic import Topic
from nuiitivet.observable.value import State
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness, mount
from nuiitivet.testing._leaks import _classify, track_subscriptions
from nuiitivet.widgeting import view_model
from nuiitivet.widgeting.view_model import ViewModel, flush_view_model_stops, stops_at_exit, view_models_of
from nuiitivet.widgeting.widget import ComposableWidget, Widget

_LOGGER = "nuiitivet.widgeting.view_model"


class _Service:
    """Outlives every widget, and notifies through its own callback list."""

    def __init__(self) -> None:
        self.listeners: List[Callable[[str], None]] = []

    def subscribe(self, callback: Callable[[str], None]) -> Callable[[], None]:
        self.listeners.append(callback)
        return lambda: self.listeners.remove(callback)


class _Recording(ViewModel):
    """Records each start and each stop."""

    def __init__(self, log: Optional[List[str]] = None) -> None:
        self.log: List[str] = [] if log is None else log
        self.while_active(self._start)

    def _start(self) -> Callable[[], None]:
        self.log.append("start")
        return lambda: self.log.append("stop")


class _Screen(ComposableWidget):
    """Creates its ViewModel in ``__init__``, as a screen does."""

    def __init__(self, log: Optional[List[str]] = None) -> None:
        super().__init__()
        self.vm = _Recording(log)

    def build(self) -> Widget:
        self.vm.log.append("build")
        return Text("screen")


def test_view_model_is_on_the_public_root() -> None:
    assert nv.ViewModel is ViewModel


# -- the owner --------------------------------------------------------------


def test_one_created_outside_a_widget_is_active_at_once() -> None:
    vm = _Recording()

    assert vm.log == ["start"]


def test_one_created_in_a_widget_init_waits_for_the_mount() -> None:
    screen = _Screen()

    assert screen.vm.log == []


def test_it_starts_at_the_mount_before_the_build() -> None:
    screen = _Screen()

    with mount(screen) as host:
        host.layout(100, 100)

        assert screen.vm.log == ["start", "build"]


def test_one_created_above_super_init_belongs_to_the_widget() -> None:
    class Early(Widget):
        def __init__(self) -> None:
            self.vm = _Recording()
            super().__init__()

    screen = Early()
    assert screen.vm.log == []

    with mount(screen) as host:
        host.layout(100, 100)
        assert screen.vm.log == ["start"]


def test_one_created_by_a_helper_of_init_belongs_to_the_widget() -> None:
    class Helped(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = self._make()

        def _make(self) -> _Recording:
            return _Recording()

    assert Helped().vm.log == []


def test_one_created_in_a_child_init_belongs_to_the_child() -> None:
    class Child(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = _Recording()

    class Parent(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.child = Child()
            self.vm = _Recording()

    parent = Parent()

    with mount(parent.child) as host:
        host.layout(100, 100)

        assert parent.child.vm.log == ["start"]
        assert parent.vm.log == []


def test_one_created_in_build_belongs_to_no_widget() -> None:
    class Building(ComposableWidget):
        made: Optional[_Recording] = None

        def build(self) -> Widget:
            self.made = _Recording()
            return Text("built")

    class Outer(Widget):
        """Mounts a child inside its own ``__init__``."""

        def __init__(self) -> None:
            super().__init__()
            self.inner = Building()
            self.inner.mount(None)

    outer = Outer()

    assert outer.inner.made is not None
    assert outer.inner.made.log == ["start"]
    outer.inner.unmount()


# -- the active span --------------------------------------------------------


def test_it_stops_when_the_test_mount_exits() -> None:
    screen = _Screen()

    with mount(screen) as host:
        host.layout(100, 100)

    assert screen.vm.log == ["start", "build", "stop"]


def test_it_stops_at_once_on_a_widget_with_no_app() -> None:
    screen = _Screen()

    screen.mount(None)
    screen.unmount()

    assert screen.vm.log == ["start", "build", "stop"]


def test_the_stop_waits_for_the_end_of_the_frame_update() -> None:
    parent = Column(children=[])
    screen = _Screen()

    with mount(parent) as host:
        host.layout(100, 100)
        parent.add_child(screen)
        parent.remove_child(screen)
        assert screen.vm.log == ["start", "build"]

        host.settle()
        assert screen.vm.log == ["start", "build", "stop"]


def test_it_starts_again_at_a_remount() -> None:
    screen = _Screen()

    for _ in range(2):
        with mount(screen) as host:
            host.layout(100, 100)

    assert screen.vm.log == ["start", "build", "stop", "start", "build", "stop"]


class _Host(ComposableWidget):
    """Keeps a child in a field and returns it from every build."""

    def __init__(self) -> None:
        super().__init__()
        self.child = _Screen()

    def build(self) -> Widget:
        return Column(children=[self.child])


def test_a_rebuild_of_the_parent_does_not_restart_a_child_kept_in_a_field() -> None:
    parent = _Host()

    with mount(parent) as host:
        host.layout(100, 100)
        parent.rebuild()
        host.settle()

        assert parent.child.vm.log.count("start") == 1
        assert "stop" not in parent.child.vm.log


def test_closing_the_harness_stops_it() -> None:
    log: List[str] = []

    with AppHarness(lambda: _Screen(log), size=(200, 100)):
        assert log == ["start", "build"]

    assert log == ["start", "build", "stop"]


def test_closing_the_window_stops_it() -> None:
    log: List[str] = []
    _ = App(Window(content=Container()))
    _._build_windows()
    window = Window(content=lambda: _Screen(log)).open()
    assert log == ["start", "build"]

    window.close()

    assert log == ["start", "build", "stop"]


def _open_with_a_removed_screen(log: List[str]) -> Window:
    """A window whose screen was added and removed: its stop is pending."""
    parent = Column(children=[])
    window = Window(content=lambda: parent).open()
    screen = _Screen(log)
    parent.add_child(screen)
    parent.remove_child(screen)
    assert log == ["start", "build"]
    return window


def test_the_start_of_a_frame_runs_a_pending_stop() -> None:
    log: List[str] = []
    _ = App(Window(content=Container()))
    _._build_windows()
    window = _open_with_a_removed_screen(log)
    try:
        window._flush_frame_queues()

        assert log == ["start", "build", "stop"]
    finally:
        window.close()


def test_a_settle_after_an_action_runs_a_pending_stop() -> None:
    log: List[str] = []
    _ = App(Window(content=Container()))
    _._build_windows()
    window = _open_with_a_removed_screen(log)
    try:
        settle(window)

        assert log == ["start", "build", "stop"]
    finally:
        window.close()


def test_a_one_shot_render_stops_what_it_started() -> None:
    log: List[str] = []
    window = Window(content=lambda: _Screen(log), width=200, height=100)
    _ = App(window)
    _._build_windows()
    window.root.unmount()
    flush_view_model_stops()
    del log[:]

    window._render_to_png_bytes()

    assert log == ["start", "build", "stop"]


def test_a_screenshot_of_a_live_window_stops_what_its_build_took_out() -> None:
    log: List[str] = []
    items = State([1])
    window = App(
        Window(content=lambda: Column.builder(items, lambda _item, _index: _Screen(log)), width=200, height=100)
    )._main_window
    window.app._build_windows()
    window.root.mount(window)
    try:
        window._render_to_png_bytes()
        assert log == ["start", "build"]

        items.value = []
        window._render_to_png_bytes()

        assert log == ["start", "build", "stop"]
    finally:
        window.root.unmount()
        flush_view_model_stops()


class _Loop:
    """Stands in for the event loop: counts the frames asked of it."""

    def __init__(self) -> None:
        self.requests = 0

    def request_draw(self, immediate: bool = False) -> None:
        self.requests += 1


def test_an_owner_unmounted_on_an_idle_app_stops_at_the_frame_it_asks_for() -> None:
    log: List[str] = []
    screen = _Screen(log)
    _ = App(Window(content=Container()))
    _._build_windows()
    window = Window(content=lambda: Column(children=[screen])).open()
    loop = _Loop()
    window._event_loop = loop
    try:
        settle(window)
        loop.requests = 0

        screen.unmount()
        # The loop runs one frame for the requests made since the last one.
        while loop.requests:
            loop.requests = 0
            window._flush_frame_queues()

        assert log == ["start", "build", "stop"]
    finally:
        window.close()


class _Dropping(ComposableWidget):
    """Shows a screen in a scope that :meth:`drop` rebuilds without it at the next frame start."""

    def __init__(self, log: List[str]) -> None:
        super().__init__()
        self.log = log
        self.shown = True
        self.scope_id: Optional[str] = None

    def build(self) -> Widget:
        with self.scope("body") as handle:
            self.scope_id = handle.id
            return self.render_scope_with_handle(handle, lambda: _Screen(self.log) if self.shown else Text("none"))

    def drop(self) -> None:
        self.shown = False
        assert self.scope_id is not None
        self.invalidate_scope_id(self.scope_id)


def test_a_stop_queued_by_a_settle_asks_for_no_frame() -> None:
    log: List[str] = []
    dropping = _Dropping(log)

    with mount(dropping) as host:
        host.layout(200, 100)
        dropping.drop()
        host.settle()

        assert log == ["start", "build", "stop"]
        assert [i for i in host.invalidations if not i.content] == []


def test_a_rebuild_on_a_host_with_no_app_leaves_a_pending_stop_to_the_frame() -> None:
    log: List[str] = []
    parent = Column(children=[])
    screen = _Screen(log)
    loose = _Dropping([])
    loose.rebuild()

    with mount(parent) as host:
        host.layout(100, 100)
        parent.add_child(screen)
        parent.remove_child(screen)

        loose.drop()

        assert log == ["start", "build"]
        host.settle()
        assert log == ["start", "build", "stop"]


def test_a_rebuild_on_a_host_with_no_app_inside_a_frame_start_leaves_the_stops_to_its_end() -> None:
    log: List[str] = []
    parent = Column(children=[])
    screen = _Screen(log)
    loose = _Dropping([])
    loose.rebuild()

    with mount(parent) as host:
        host.layout(100, 100)
        parent.add_child(screen)
        with stops_at_exit():
            parent.remove_child(screen)
            loose.drop()
            assert "stop" not in log
            parent.add_child(screen)

        assert "stop" not in log


def test_a_pass_that_raises_still_runs_the_pending_stops() -> None:
    log: List[str] = []
    parent = Column(children=[])
    screen = _Screen(log)

    def boom() -> None:
        raise RuntimeError("hook failed")

    with mount(parent) as host:
        host.layout(100, 100)
        parent.add_child(screen)
        parent.remove_child(screen)

        with pytest.raises(RuntimeError, match="hook failed"):
            settle(host, strict=True, before_pass=boom)

        assert log == ["start", "build", "stop"]


def test_a_reload_stops_the_old_tree_before_the_new_one_starts() -> None:
    log: List[str] = []
    window = App(Window(content=lambda: _Screen(log)))._main_window
    window.app._build_windows()
    window.root.mount(window)
    try:
        del log[:]

        window._commit_content_root(window._rebuild_content_root())

        assert log == ["stop", "start", "build"]
    finally:
        window.root.unmount()
        flush_view_model_stops()


# -- while_active -----------------------------------------------------------


class _CounterViewModel(ViewModel):
    def __init__(self, service: _Service) -> None:
        self.text = State("")
        self.while_active(lambda: service.subscribe(self.text.set))


class _CounterView(ComposableWidget):
    def __init__(self, service: _Service) -> None:
        super().__init__()
        self.vm = _CounterViewModel(service)

    def build(self) -> Widget:
        return Text(self.vm.text)


def test_a_rebuilt_widget_leaves_no_subscriber_on_the_service() -> None:
    service = _Service()

    for _ in range(3):
        with mount(_CounterView(service)) as host:
            host.layout(100, 100)
            assert len(service.listeners) == 1

    assert service.listeners == []


def test_what_start_returns_is_called_in_reverse_order() -> None:
    log: List[str] = []

    class Ordered(ViewModel):
        def __init__(self) -> None:
            self.while_active(lambda: lambda: log.append("first"))
            self.while_active(lambda: None)
            self.while_active(lambda: State(0).subscribe(lambda value: None))
            self.while_active(lambda: lambda: log.append("last"))

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Ordered()

    owner = Owner()
    owner.mount(None)
    owner.unmount()

    assert log == ["last", "first"]


def test_a_disposable_start_returns_is_disposed() -> None:
    state: State[int] = State(0)
    seen: List[int] = []

    class Subscribing(ViewModel):
        def __init__(self) -> None:
            self.while_active(self._start)

        def _start(self) -> Disposable:
            return state.subscribe(lambda value: seen.append(value))

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Subscribing()

    owner = Owner()
    owner.mount(None)
    state.value = 1
    owner.unmount()
    state.value = 2

    assert seen == [1]


def test_a_start_registered_on_an_active_one_runs_at_once() -> None:
    vm = _Recording()
    ran: List[str] = []

    vm.while_active(lambda: ran.append("late"))

    assert ran == ["late"]


async def test_a_coroutine_start_runs_as_a_task_cancelled_at_the_stop() -> None:
    log: List[str] = []

    class Polling(ViewModel):
        def __init__(self) -> None:
            self.while_active(self._poll)

        async def _poll(self) -> None:
            log.append("started")
            try:
                await asyncio.Event().wait()
            finally:
                log.append("cancelled")

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Polling()

    owner = Owner()
    owner.mount(None)
    await asyncio.sleep(0)
    assert log == ["started"]

    owner.unmount()
    await asyncio.sleep(0)

    assert log == ["started", "cancelled"]


@pytest.fixture
def fresh_log() -> Iterator[None]:
    _clear_log_once_keys_for_tests()
    yield
    _clear_log_once_keys_for_tests()


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_start_that_raises_does_not_stop_the_others(fresh_log: None, caplog: pytest.LogCaptureFixture) -> None:
    ran: List[str] = []

    def broken() -> None:
        raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        vm = ViewModel()
        vm.while_active(broken)
        vm.while_active(lambda: ran.append("next"))

    assert ran == ["next"]
    assert any("start function raised" in record.getMessage() for record in caplog.records)


def test_a_start_that_raises_at_the_mount_reports_its_own_error_alone() -> None:
    class Broken(ViewModel):
        def __init__(self) -> None:
            self.while_active(self._start)

        def _start(self) -> None:
            raise RuntimeError("boom")

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Broken()

    host = mount(Owner())
    with pytest.raises(RuntimeError, match="boom") as raised:
        host.layout(100, 100)
    host.close()

    assert raised.value.__context__ is None


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_stop_that_raises_does_not_stop_the_others(fresh_log: None, caplog: pytest.LogCaptureFixture) -> None:
    ran: List[str] = []

    def broken() -> None:
        raise RuntimeError("boom")

    class Stopping(ViewModel):
        def __init__(self) -> None:
            self.while_active(lambda: lambda: ran.append("first"))
            self.while_active(lambda: broken)

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Stopping()

    owner = Owner()
    owner.mount(None)
    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        owner.unmount()

    assert ran == ["first"]
    assert any("undoes" in record.getMessage() for record in caplog.records)


def test_a_start_that_returns_something_else_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    vm = ViewModel()

    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        vm.while_active(lambda: 3)  # type: ignore[arg-type, return-value]

    assert any("returned int" in record.getMessage() for record in caplog.records)


# -- a Topic ----------------------------------------------------------------


class _Listening(ViewModel):
    def __init__(self, topic: Topic[int]) -> None:
        self.seen: List[int] = []
        topic.subscribe(self.record)

    def record(self, value: int) -> None:
        self.seen.append(value)


class _ListeningOwner(Widget):
    def __init__(self, topic: Topic[int]) -> None:
        super().__init__()
        self.vm = _Listening(topic)


def test_a_topic_calls_its_method_only_while_it_is_active() -> None:
    topic: Topic[int] = Topic()
    owner = _ListeningOwner(topic)

    topic.publish(1)
    owner.mount(None)
    topic.publish(2)
    owner.unmount()
    topic.publish(3)

    assert owner.vm.seen == [2]


def test_a_topic_calls_the_method_of_one_with_no_owner() -> None:
    topic: Topic[int] = Topic()
    vm = _Listening(topic)

    topic.publish(1)

    assert vm.seen == [1]


# -- a State ----------------------------------------------------------------


class _Following(ViewModel):
    """Subscribes a method and a lambda in ``__init__``."""

    def __init__(self, model: State[int]) -> None:
        self.by_method: List[int] = []
        self.by_lambda: List[int] = []
        model.subscribe(self.record)
        model.subscribe(lambda value: self.by_lambda.append(value))

    def record(self, value: int) -> None:
        self.by_method.append(value)


class _FollowingOwner(Widget):
    def __init__(self, model: State[int]) -> None:
        super().__init__()
        self.vm = _Following(model)


def test_a_state_holds_no_subscriber_before_the_mount() -> None:
    model: State[int] = State(0)

    _FollowingOwner(model)

    assert model._subs == []


def test_a_state_calls_the_subscribers_while_it_is_active() -> None:
    model: State[int] = State(0)
    owner = _FollowingOwner(model)

    owner.mount(None)
    model.value = 1
    owner.unmount()
    model.value = 2

    assert owner.vm.by_method == [1]
    assert owner.vm.by_lambda == [1]
    assert model._subs == []


def test_a_value_that_changed_meanwhile_is_delivered_at_the_start() -> None:
    model: State[int] = State(0)
    owner = _FollowingOwner(model)

    model.value = 1
    owner.mount(None)
    assert owner.vm.by_method == [1]

    owner.unmount()
    model.value = 2
    model.value = 3
    owner.mount(None)

    assert owner.vm.by_method == [1, 3]
    owner.unmount()


def test_a_value_that_did_not_change_is_not_delivered_at_the_start() -> None:
    model: State[int] = State(0)
    owner = _FollowingOwner(model)

    owner.mount(None)
    owner.unmount()
    model.value = 1
    model.value = 0
    owner.mount(None)

    assert owner.vm.by_method == []
    owner.unmount()


def test_a_method_subscribed_after_init_is_held_too() -> None:
    model: State[int] = State(0)

    class Late(ViewModel):
        def __init__(self) -> None:
            self.seen: List[int] = []

        def follow(self) -> None:
            model.subscribe(self.record)

        def record(self, value: int) -> None:
            self.seen.append(value)

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Late()

    owner = Owner()
    owner.mount(None)
    owner.vm.follow()
    model.value = 1
    owner.unmount()
    model.value = 2

    assert owner.vm.seen == [1]
    assert model._subs == []


def test_a_lambda_subscribed_after_init_is_not_held() -> None:
    model: State[int] = State(0)
    seen: List[int] = []

    class Late(ViewModel):
        def follow(self) -> Disposable:
            return model.subscribe(lambda value: seen.append(value))

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Late()

    owner = Owner()
    owner.mount(None)
    subscription = owner.vm.follow()
    owner.unmount()
    model.value = 1
    subscription.dispose()

    assert seen == [1]


def test_one_with_no_owner_subscribes_at_once() -> None:
    model: State[int] = State(0)
    vm = _Following(model)

    model.value = 1

    assert vm.by_method == [1]


def test_dispose_ends_a_held_subscription_for_good() -> None:
    model: State[int] = State(0)
    seen: List[int] = []

    class Disposing(ViewModel):
        def __init__(self) -> None:
            self.subscription = model.subscribe(self.record)

        def record(self, value: int) -> None:
            seen.append(value)

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Disposing()

    owner = Owner()
    owner.mount(None)
    owner.vm.subscription.dispose()
    model.value = 1
    owner.unmount()
    owner.mount(None)
    model.value = 2
    owner.unmount()

    assert seen == []


def test_a_derived_state_made_in_init_keeps_following_while_inactive() -> None:
    class Deriving(ViewModel):
        def __init__(self) -> None:
            self.count = State(1)
            self.doubled = self.count.map(lambda value: value * 2)

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Deriving()

    owner = Owner()

    owner.vm.count.value = 5

    assert owner.vm.doubled.value == 10


def test_a_subscription_after_the_constructor_belongs_to_nobody() -> None:
    model: State[int] = State(0)
    seen: List[int] = []

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = _Recording()
            self.subscription = model.subscribe(lambda value: seen.append(value))

    owner = Owner()
    model.value = 1
    owner.subscription.dispose()

    assert seen == [1]


def test_a_constructor_that_raises_leaves_no_mark() -> None:
    model: State[int] = State(0)
    seen: List[int] = []

    class Broken(ViewModel):
        def __init__(self) -> None:
            raise RuntimeError("boom")

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            with pytest.raises(RuntimeError):
                Broken()
            self.subscription = model.subscribe(lambda value: seen.append(value))

    owner = Owner()
    model.value = 1
    owner.subscription.dispose()

    assert seen == [1]


def test_a_nested_construction_hands_the_mark_back() -> None:
    model: State[int] = State(0)
    seen: List[str] = []

    class Inner(ViewModel):
        pass

    class Outer(ViewModel):
        def __init__(self) -> None:
            Inner()
            model.subscribe(lambda value: seen.append("outer"))

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Outer()

    owner = Owner()
    model.value = 1
    assert seen == []

    owner.mount(None)
    model.value = 2
    owner.unmount()

    assert seen == ["outer", "outer"]


# -- the class --------------------------------------------------------------


def test_a_dataclass_and_an_abstract_base_can_be_view_models() -> None:
    @dataclass
    class Data(ViewModel):
        title: str

    class Base(ViewModel, abc.ABC):
        @abc.abstractmethod
        def load(self) -> None: ...

    assert Data("a").title == "a"
    with pytest.raises(TypeError):
        Base()  # type: ignore[abstract]


def test_an_attribute_named_like_the_internals_does_not_collide() -> None:
    class Named(ViewModel):
        def __init__(self) -> None:
            self._active = False
            self._owner = None
            self.ran: List[str] = []
            self.while_active(lambda: self.ran.append("start"))

    assert Named().ran == ["start"]


# -- memory -----------------------------------------------------------------


@pytest.fixture
def collector_off() -> Iterator[None]:
    gc.collect()
    gc.disable()
    yield
    gc.enable()
    gc.collect()


def test_a_dropped_owner_and_its_view_model_are_freed_at_once(collector_off: None) -> None:
    model: State[int] = State(0)

    class Method(ViewModel):
        def __init__(self) -> None:
            model.subscribe(self.record)

        def record(self, value: int) -> None:
            pass

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Method()

    owner = Owner()
    owner.mount(None)
    owner.unmount()
    owner_ref = weakref.ref(owner)
    vm_ref = weakref.ref(owner.vm)

    del owner

    assert owner_ref() is None
    assert vm_ref() is None
    assert model._subs == []


# -- the leak check ---------------------------------------------------------


def test_the_leak_check_passes_a_subscription_a_view_model_holds() -> None:
    model: State[int] = State(0)

    with mount(_FollowingOwner(model), leak_check="error") as host:
        host.layout(100, 100)

    assert model._subs == []


def test_the_leak_check_knows_the_handle_of_a_held_subscription() -> None:
    model: State[int] = State(0)

    with track_subscriptions() as registry:
        owner = _FollowingOwner(model)

        kinds = [_classify(record)[0] for record in registry.records]

    assert kinds == ["owned", "owned"]
    assert owner.vm is not None


# -- found in review --------------------------------------------------------


def test_a_subscription_disposed_while_the_start_runs_is_not_attached() -> None:
    first: State[int] = State(0)
    second: State[int] = State(0)
    seen: List[int] = []

    class Disposing(ViewModel):
        def __init__(self) -> None:
            first.subscribe(self.on_first)
            self.subscription = second.subscribe(self.on_second)

        def on_first(self, value: int) -> None:
            self.subscription.dispose()

        def on_second(self, value: int) -> None:
            seen.append(value)

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Disposing()

    owner = Owner()
    first.value = 1
    owner.mount(None)
    second.value = 1
    owner.unmount()

    assert seen == []
    assert second._subs == []


async def test_a_task_started_in_init_does_not_carry_the_mark() -> None:
    other: State[int] = State(0)
    made: List[Disposable] = []

    class Polling(ViewModel):
        def __init__(self) -> None:
            self.while_active(self._run)

        async def _run(self) -> None:
            await asyncio.sleep(0)
            made.append(other.subscribe(lambda value: None))

    vm = Polling()
    for _ in range(3):
        await asyncio.sleep(0)

    (subscription,) = made
    assert not isinstance(subscription, OwnedSubscription)
    subscription.dispose()
    assert vm is not None


def test_a_stop_that_fails_does_not_drop_the_stops_queued_after_it(
    fresh_log: None, caplog: pytest.LogCaptureFixture
) -> None:
    ran: List[str] = []

    def broken() -> None:
        raise RuntimeError("boom")

    view_model._pending_stops.extend([broken, lambda: ran.append("next")])

    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        flush_view_model_stops()

    assert ran == ["next"]
    assert any("Stopping a ViewModel raised" in record.getMessage() for record in caplog.records)


def test_an_undo_that_writes_a_state_does_not_call_the_stopping_view_model() -> None:
    model: State[int] = State(0)
    seen: List[int] = []

    class Resetting(ViewModel):
        def __init__(self) -> None:
            model.subscribe(self.record)
            self.while_active(lambda: lambda: model.set(-1))

        def record(self, value: int) -> None:
            seen.append(value)

    class Owner(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.vm = Resetting()

    owner = Owner()
    owner.mount(None)
    model.value = 1
    owner.unmount()

    assert seen == [1]
    assert model.value == -1


# -- the ViewModels of a widget --------------------------------------------------


class _Plain(ViewModel):
    pass


class _OwnsTwo(Widget):
    def __init__(self, handed: _Plain) -> None:
        super().__init__()
        self.first = _Plain()
        self.second = _Plain()
        self.handed = handed

    def build(self) -> Widget:
        return self


def test_a_widgets_view_models_are_the_ones_its_init_created_in_that_order() -> None:
    handed = _Plain()
    owner = _OwnsTwo(handed)

    assert view_models_of(owner) == (owner.first, owner.second)
    assert view_models_of(Text("no view model")) == ()


class _KeepsItsOwnList(Widget):
    """Uses for itself the name an owner's list could have taken."""

    def __init__(self) -> None:
        super().__init__()
        self._view_models = {"mine": 1}
        self.vm = _Plain()

    def build(self) -> Widget:
        return self


def test_a_widgets_own_attribute_does_not_stand_in_for_the_list_of_its_view_models() -> None:
    owner = _KeepsItsOwnList()

    assert view_models_of(owner) == (owner.vm,)
    assert owner._view_models == {"mine": 1}
