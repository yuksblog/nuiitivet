"""Subscription-leak detection: what it catches, and what it must not."""

from __future__ import annotations

import gc

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.observable.topic import Topic
from nuiitivet.observable.value import _StateValue
from nuiitivet.testing import SubscriptionLeakError, SubscriptionLeakWarning, mount
from nuiitivet.testing._leaks import attribute, track_subscriptions
from nuiitivet.widgeting.widget import Widget


class _Leaky(Widget):
    """Subscribes on mount and never disposes -- the bug this check exists for."""

    def __init__(self, source) -> None:
        super().__init__()
        self._source = source
        self.seen: list = []

    def on_mount(self) -> None:
        super().on_mount()
        self._source.subscribe(lambda value: self._record(value))

    def _record(self, value) -> None:
        self.seen.append(value)


class _LeakyLambda(Widget):
    """The same leak with a lambda, so attribution goes through a closure."""

    def __init__(self, source) -> None:
        super().__init__()
        self._source = source
        self.seen: list = []

    def on_mount(self) -> None:
        super().on_mount()
        self._source.subscribe(lambda value: self.seen.append(value))


class _MethodOnMount(Widget):
    """Subscribes its own method on mount and never disposes it."""

    def __init__(self, source) -> None:
        super().__init__()
        self._source = source
        self.seen: list = []

    def on_mount(self) -> None:
        super().on_mount()
        self._source.subscribe(self._record)

    def _record(self, value) -> None:
        self.seen.append(value)


class _Bound(Widget):
    """The same subscription, done correctly."""

    def __init__(self, source) -> None:
        super().__init__()
        self._source = source
        self.seen: list = []

    def on_mount(self) -> None:
        super().on_mount()
        self.bind(self._source.subscribe(self.seen.append))


class _LeakyInConstructor(Widget):
    """Subscribes a lambda before ``mount()`` can see it."""

    def __init__(self, source) -> None:
        super().__init__()
        self.seen: list = []
        source.subscribe(lambda value: self._record(value))

    def _record(self, value) -> None:
        self.seen.append(value)


class _Model:
    """Subscribes a lambda to a Topic and drops the ``Disposable``."""

    def __init__(self) -> None:
        self.calls = 0
        self.topic: Topic[int] = Topic()
        self.topic.subscribe(lambda _: self._hit())

    def _hit(self) -> None:
        self.calls += 1


class _CycleHolder:
    """Keeps its Topic lambda's ``Disposable``, which closes a reference cycle."""

    def __init__(self, topic: Topic[int]) -> None:
        self.subscription = topic.subscribe(lambda _: self._hit())

    def _hit(self) -> None:
        pass


class _Slotted:
    """A callable that takes no weak reference, so a Topic holds it strongly."""

    __slots__ = ("calls",)

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, value: int) -> None:
        self.calls += 1


# -- what it catches --------------------------------------------------------


def test_a_widget_that_forgets_to_dispose_fails_its_own_test():
    source = _StateValue(0)
    with pytest.raises(SubscriptionLeakError) as excinfo:
        with mount(_Leaky(source)) as host:
            host.layout(100, 100)
    assert "_Leaky" in str(excinfo.value)


def test_the_message_names_the_creation_site():
    source = _StateValue(0)
    with pytest.raises(SubscriptionLeakError) as excinfo:
        with mount(_Leaky(source)) as host:
            host.layout(100, 100)
    # The line inside _Leaky.on_mount, not the State's own subscribe(): a
    # report that points into value.py names the plumbing and not the bug.
    assert "test_leaks.py:" in str(excinfo.value)
    assert "observable/value.py" not in str(excinfo.value)


def test_the_message_says_where_a_lambda_is_subscribed_and_bound():
    # bind() in __init__ ends the subscription at the first unmount and nothing
    # makes it again, so "wrap it in bind()" alone sends the reader to a new bug.
    source = _StateValue(0)
    with pytest.raises(SubscriptionLeakError) as excinfo:
        with mount(_LeakyLambda(source)) as host:
            host.layout(100, 100)
    assert "subscribed in on_mount" in str(excinfo.value)
    assert "self.bind(...)" in str(excinfo.value)


def test_a_lambda_subscription_is_attributed_to_its_widget():
    source = _StateValue(0)
    with pytest.raises(SubscriptionLeakError) as excinfo:
        with mount(_LeakyLambda(source)) as host:
            host.layout(100, 100)
    assert "_LeakyLambda" in str(excinfo.value)


def test_a_subscription_taken_in_the_constructor_is_caught():
    """The flag is armed by the plugin, so it is already on at construction.

    A harness-armed flag would miss this entirely, and this is the shape the
    framework's own widgets had.
    """
    source = _StateValue(0)
    widget = _LeakyInConstructor(source)
    with pytest.raises(SubscriptionLeakError):
        with mount(widget) as host:
            host.layout(100, 100)


# -- what it must not catch -------------------------------------------------


def test_a_bound_subscription_passes():
    source = _StateValue(0)
    with mount(_Bound(source)) as host:
        host.layout(100, 100)
        source.value = 1
    assert source._subs == []


def test_a_method_the_widget_subscribed_is_not_a_leak():
    """The widget holds it and detaches it at the unmount."""
    source = _StateValue(0)
    with mount(_MethodOnMount(source)) as host:
        host.layout(100, 100)
    assert source._subs == []


def test_a_widget_that_was_never_mounted_is_not_a_leak():
    """It never entered a tree, so nothing outlived anything."""
    source = _StateValue(0)
    _LeakyInConstructor(source)  # constructed, never mounted
    with mount(_Bound(_StateValue(0))) as host:
        host.layout(100, 100)


def test_a_still_mounted_widget_is_not_reported_by_another_harness():
    """Two harnesses: closing the second must not blame the first's live tree."""
    source = _StateValue(0)
    first = mount(_Bound(source))
    first.layout(100, 100)
    try:
        with mount(_Bound(_StateValue(0))) as second:
            second.layout(100, 100)
    finally:
        first.close()


def test_a_leak_survives_an_earlier_harness_passing_it_by():
    """The other half of that rule: the first harness must not silence it.

    A subscription belonging to a still-mounted widget is left unclaimed, so the
    harness that eventually unmounts it still reports it.
    """
    source = _StateValue(0)
    leaky = _Leaky(source)
    outer = mount(leaky)
    outer.layout(100, 100)
    with mount(_Bound(_StateValue(0))) as inner:  # closes first, sees nothing
        inner.layout(100, 100)
    with pytest.raises(SubscriptionLeakError):
        outer.close()


def test_the_tracker_keeps_no_dropped_topic_lambda_alive():
    """The lambda goes with its ``Disposable`` under pytest, as in the app."""
    model = _Model()
    model.topic.publish(1)
    assert model.calls == 0


def test_a_collected_topic_subscription_is_not_judged():
    topic: Topic[int] = Topic()
    with track_subscriptions() as registry:
        topic.subscribe(lambda _: None)
    assert registry.records
    assert registry.unclaimed_undisposed() == []


def test_a_topic_subscription_in_a_garbage_cycle_is_not_judged():
    """The verdict does not depend on whether the collector has run yet."""
    topic: Topic[int] = Topic()
    gc.disable()
    try:
        with track_subscriptions() as registry:
            _CycleHolder(topic)
            assert registry.unclaimed_undisposed() == []
    finally:
        gc.enable()


def test_a_subscriber_the_topic_holds_strongly_stays_recorded():
    """A dropped ``Disposable`` does not end it, so the check still sees it."""
    topic: Topic[int] = Topic()
    with track_subscriptions() as registry:
        topic.subscribe(_Slotted())
    assert len(registry.unclaimed_undisposed()) == 1


def test_an_state_graph_edge_is_not_a_widget_leak():
    """``Computed``'s subscription to its dependencies is not anyone's bug."""
    source = _StateValue(1)
    doubled = source.map(lambda v: v * 2)
    with mount(_Bound(doubled)) as host:
        host.layout(100, 100)
        source.value = 2


# -- levels -----------------------------------------------------------------


def test_warn_reports_without_failing():
    source = _StateValue(0)
    with pytest.warns(SubscriptionLeakWarning, match="_Leaky"):
        with mount(_Leaky(source), leak_check="warn") as host:
            host.layout(100, 100)


def test_off_reports_nothing():
    source = _StateValue(0)
    with mount(_Leaky(source), leak_check="off") as host:
        host.layout(100, 100)


@pytest.mark.nuiitivet(leak_check="off")
def test_the_marker_sets_the_default_for_the_test():
    source = _StateValue(0)
    with mount(_Leaky(source)) as host:
        host.layout(100, 100)


@pytest.mark.nuiitivet(leak_check="off")
def test_the_kwarg_overrides_the_marker():
    source = _StateValue(0)
    with pytest.raises(SubscriptionLeakError):
        with mount(_Leaky(source), leak_check="error") as host:
            host.layout(100, 100)


def test_an_invalid_level_is_refused():
    with pytest.raises(ValueError, match="leak_check"):
        mount(Column(children=[]), leak_check="loud")


# -- attribution ------------------------------------------------------------


def test_attribute_recovers_state_callback_and_owner():
    source = _StateValue(0)
    widget = _LeakyInConstructor(source)

    def record(value: int) -> None:
        widget.seen.append(value)

    with track_subscriptions() as registry:
        disposable = source.subscribe(record)
    state, callback, owner = attribute(disposable)
    assert state is source
    assert callback is record
    assert owner is widget
    assert registry.records


def test_a_callback_owned_by_something_that_is_not_a_widget_is_not_blamed():
    """The limit of attribution, pinned rather than left to be discovered.

    ``obs.subscribe(self._items.append)`` is a bound method of a list, so there
    is no widget behind it to hold the subscription against. It is counted in the
    report's tail, never as a failure of its own -- app code may legitimately own
    a subscription whose lifetime the harness knows nothing about.
    """
    source = _StateValue(0)
    widget = _Bound(source)
    with mount(widget) as host:
        host.layout(100, 100)
        source.subscribe(widget.seen.append)  # never disposed, never blamed
