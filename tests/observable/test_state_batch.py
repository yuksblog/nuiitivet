from __future__ import annotations

import contextvars
import gc
import threading
import weakref
from typing import Callable

import pytest
from nuiitivet.common import contained
from nuiitivet.observable import BatchContext, State, batch
from nuiitivet.observable.contexts import _batch_context
from nuiitivet.observable.value import set_write_listener
from nuiitivet.runtime.threading import is_ui_thread
from nuiitivet.testing.clock import HarnessClock


class PlainModel:
    count = State(0)
    name = State("init")


def test_ownerless_state_immediate_notification():
    model = PlainModel()
    notifications = []

    obs_count = model.count
    obs_count.subscribe(lambda v: notifications.append(f"count:{v}"))

    model.count.value = 1
    assert notifications == ["count:1"]

    model.count.value = 2
    assert notifications == ["count:1", "count:2"]


def test_batch_defers_computed_recalculation():
    class Cart:
        price = State(100)
        quantity = State(2)

    cart = Cart()

    computations = 0

    def compute_total():
        nonlocal computations
        computations += 1
        return cart.price.value * cart.quantity.value

    total = State.compute(compute_total)

    assert total.value == 200
    assert computations == 1

    cart.price.value = 150
    assert total.value == 300
    assert computations == 2

    cart.quantity.value = 3
    assert total.value == 450
    assert computations == 3

    with batch():
        cart.price.value = 200
        assert total.value == 450
        assert computations == 3

        cart.quantity.value = 4
        assert total.value == 450
        assert computations == 3

    assert total.value == 800
    assert computations == 4


def test_nested_batch():
    class Model:
        val = State(0)

    m = Model()
    stats = {"computations": 0}

    def compute():
        stats["computations"] += 1
        return m.val.value

    computed = State.compute(compute)
    assert stats["computations"] == 1

    with batch():
        m.val.value = 1
        with batch():
            m.val.value = 2
            assert stats["computations"] == 1
        assert stats["computations"] == 1

        m.val.value = 3
        assert stats["computations"] == 1

    assert stats["computations"] == 2
    assert computed.value == 3


def test_batch_exception_safety():
    class Model:
        val = State(0)

    m = Model()

    try:
        with batch():
            m.val.value = 1
            raise ValueError("oops")
    except ValueError:
        pass

    with batch():
        m.val.value = 2

    assert m.val.value == 2


def test_multiple_computed_states():
    """Test multiple ComputedStates with dependencies."""

    class Model:
        a = State(1)
        b = State(2)

    m = Model()
    computations = {"c": 0, "d": 0, "e": 0}

    def compute_c():
        computations["c"] += 1
        return m.a.value + m.b.value

    def compute_d():
        computations["d"] += 1
        return m.a.value * 2

    def compute_e():
        computations["e"] += 1
        return m.a.value + m.b.value + 1

    c = State.compute(compute_c)
    d = State.compute(compute_d)
    e = State.compute(compute_e)

    assert computations == {"c": 1, "d": 1, "e": 1}

    m.a.value = 10
    assert computations == {"c": 2, "d": 2, "e": 2}

    m.b.value = 20
    assert computations == {"c": 3, "d": 2, "e": 3}

    with batch():
        m.a.value = 100
        m.b.value = 200
        assert computations == {"c": 3, "d": 2, "e": 3}

    assert computations == {"c": 4, "d": 3, "e": 4}
    assert c.value == 300
    assert d.value == 200
    assert e.value == 301


def test_computed_state_equality_check():
    """Test that ComputedState doesn't notify if value hasn't changed."""

    class Model:
        flag = State(True)

    m = Model()
    notifications = []

    def compute_constant():
        _ = m.flag.value
        return 42

    computed = State.compute(compute_constant)
    computed.subscribe(lambda v: notifications.append(v))

    assert computed.value == 42
    assert len(notifications) == 0

    m.flag.value = False
    assert len(notifications) == 0
    assert computed.value == 42


def test_batch_size_limit():
    """Test that batch detects potential infinite loops via size limit."""

    class Model:
        val = State(0)

    m = Model()

    computeds = []
    for i in range(1005):

        def make_compute(index):
            return lambda: m.val.value + index

        computeds.append(State.compute(make_compute(i)))

    with pytest.raises(RuntimeError, match="Batch computed queue size limit exceeded"):
        with batch():
            m.val.value = 1


def test_nested_batch_deep():
    """Test deeply nested batch contexts."""

    class Model:
        val = State(0)

    m = Model()
    computations = 0

    def compute():
        nonlocal computations
        computations += 1
        return m.val.value

    computed = State.compute(compute)
    assert computations == 1

    with batch():
        m.val.value = 1
        with batch():
            m.val.value = 2
            with batch():
                m.val.value = 3
                assert computations == 1
            assert computations == 1
        assert computations == 1

    assert computations == 2
    assert computed.value == 3


def test_a_batch_exited_by_an_exception_still_flushes_its_derivations():
    m = State(0)
    runs = 0

    def compute() -> int:
        nonlocal runs
        runs += 1
        return m.value

    computed = State.compute(compute)

    with pytest.raises(ValueError):
        with batch():
            m.value = 1
            assert runs == 1
            raise ValueError("error")

    assert runs == 2
    assert computed.value == 1


def test_an_exception_in_a_nested_batch_flushes_at_the_outermost_exit():
    m = State(0)
    computed = m.map(lambda v: v * 10)

    with batch():
        m.value = 1
        with pytest.raises(ValueError):
            with batch():
                raise ValueError("error")
        assert computed.value == 0

    assert computed.value == 10


def _run_on_worker(fn: Callable[[], None]) -> None:
    worker = threading.Thread(target=fn)
    worker.start()
    worker.join()


def test_a_batch_on_a_worker_delivers_one_value_of_two_dispatching_states_on_the_ui_thread(
    nuiitivet_clock: HarnessClock,
) -> None:
    a = State(1)
    b = State(3)
    pair = State.compute(lambda: (a.value, b.value))
    delivered: list[tuple[tuple[int, int], bool]] = []
    subscription = pair.subscribe(lambda v: delivered.append((v, is_ui_thread())))

    def write() -> None:
        with batch():
            a.value = 2
            b.value = 23

    _run_on_worker(write)
    nuiitivet_clock.pump()

    assert delivered == [((2, 23), True)]
    subscription.dispose()


def test_a_write_after_a_worker_batch_lands_with_it(nuiitivet_clock: HarnessClock) -> None:
    a = State(1)
    b = State(3)
    pair = State.compute(lambda: (a.value, b.value))

    def write() -> None:
        with batch():
            a.value = 2
            b.value = 23
        a.value = 5

    _run_on_worker(write)
    nuiitivet_clock.pump()

    assert pair.value == (5, 23)


def test_a_write_queued_before_a_worker_batch_lands_before_it(nuiitivet_clock: HarnessClock) -> None:
    a = State(1)
    b = State(3)
    pair = State.compute(lambda: (a.value, b.value))
    delivered: list[tuple[int, int]] = []
    subscription = pair.subscribe(delivered.append)

    def write() -> None:
        a.value = 4
        with batch():
            a.value = 2
            b.value = 23

    _run_on_worker(write)
    nuiitivet_clock.pump()

    assert delivered == [(4, 3), (2, 23)]
    subscription.dispose()


def test_two_worker_batches_in_a_row_land_each_whole(nuiitivet_clock: HarnessClock) -> None:
    a = State(1)
    b = State(3)
    pair = State.compute(lambda: (a.value, b.value))
    delivered: list[tuple[int, int]] = []
    subscription = pair.subscribe(delivered.append)

    def write() -> None:
        with batch():
            a.value = 2
        with batch():
            a.value = 3
            b.value = 30

    _run_on_worker(write)
    nuiitivet_clock.pump()

    assert delivered == [(2, 3), (3, 30)]
    subscription.dispose()


def test_a_write_queued_after_a_worker_batch_and_coalesced_wins_over_the_batch(nuiitivet_clock: HarnessClock) -> None:
    a = State(1)

    def write() -> None:
        a.value = 4
        with batch():
            a.value = 2
        a.value = 5

    _run_on_worker(write)
    nuiitivet_clock.pump()

    assert a.value == 5


def test_a_write_after_the_flush_took_the_batch_writes_is_queued_on_its_own(nuiitivet_clock: HarnessClock) -> None:
    a = State(1)
    flushing = BatchContext()
    with flushing:
        pass
    flushing._flushing = True

    def write_while_it_flushes() -> None:
        _batch_context.set(flushing)
        a.value = 2

    _run_on_worker(write_while_it_flushes)
    nuiitivet_clock.pump()

    assert a.value == 2


def test_a_failed_flush_does_not_replace_the_exception_that_left_the_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reported: list[BaseException] = []
    monkeypatch.setattr(contained, "_error_sinks", {lambda error: reported.append(error.exc)})
    source = State(0)
    echo = source.map(lambda v: v)
    subscription = echo.subscribe(lambda v: source.set(v + 1))

    with pytest.raises(ValueError, match="left the batch"):
        with batch():
            source.value = 1
            raise ValueError("left the batch")

    assert [type(exc) for exc in reported] == [RuntimeError]
    subscription.dispose()


def test_a_deferred_write_that_raises_as_its_batch_lands_leaves_the_others_to_land(
    nuiitivet_clock: HarnessClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    reported: list[BaseException] = []
    monkeypatch.setattr(contained, "_error_sinks", {lambda error: reported.append(error.exc)})
    a = State(1)
    b = State(3)

    def refuse_a(state: object) -> None:
        if state is a:
            raise RuntimeError("refused")

    def write() -> None:
        with batch():
            a.value = 2
            b.value = 4

    _run_on_worker(write)
    previous = set_write_listener(refuse_a)
    try:
        nuiitivet_clock.pump()
    finally:
        set_write_listener(previous)

    assert (a.value, a._latest_value(), b.value) == (1, 1, 4)
    assert [str(exc) for exc in reported] == ["refused"]


def test_a_worker_batch_keeps_the_latest_value_of_a_state_written_twice(nuiitivet_clock: HarnessClock) -> None:
    a = State(1)
    seen: list[int] = []
    subscription = a.subscribe(seen.append)

    def write() -> None:
        with batch():
            a.value = 2
            assert a._latest_value() == 2
            a.value = 3

    _run_on_worker(write)
    assert a.value == 1
    nuiitivet_clock.pump()

    assert seen == [3]
    subscription.dispose()


def test_a_derivation_runs_on_the_ui_thread_when_a_worker_batch_writes_its_undispatched_input(
    nuiitivet_clock: HarnessClock,
) -> None:
    source = State(0, dispatch=False)
    ran_on_ui: list[bool] = []

    def compute() -> int:
        ran_on_ui.append(is_ui_thread())
        return source.value

    derived = State.compute(compute)
    ran_on_ui.clear()

    def write() -> None:
        with batch():
            source.value = 1

    _run_on_worker(write)
    assert ran_on_ui == []
    nuiitivet_clock.pump()

    assert ran_on_ui == [True]
    assert derived.value == 1


def test_a_worker_batch_recomputes_an_undispatched_derivation_on_the_worker(
    nuiitivet_clock: HarnessClock,
) -> None:
    source = State(0, dispatch=False)
    ran_on_ui: list[bool] = []

    def compute() -> int:
        ran_on_ui.append(is_ui_thread())
        return source.value * 10

    low = State.compute(compute, dispatch=False)
    high = State.compute(lambda: low.value + 1)
    ran_on_ui.clear()
    high_on_ui: list[bool] = []
    subscription = high.subscribe(lambda _v: high_on_ui.append(is_ui_thread()))

    def write() -> None:
        with batch():
            source.value = 1

    _run_on_worker(write)
    assert (ran_on_ui, low.value, high.value) == ([False], 10, 1)
    nuiitivet_clock.pump()

    assert high.value == 11
    assert high_on_ui == [True]
    subscription.dispose()


def test_an_undispatched_derivation_over_what_a_worker_batch_defers_runs_once_on_the_ui_thread(
    nuiitivet_clock: HarnessClock,
) -> None:
    plain = State(0, dispatch=False)
    shown = State(0)
    doubled = State.compute(lambda: shown.value * 2)
    runs: list[tuple[tuple[int, int, int], bool]] = []

    def both_fn() -> tuple[int, int, int]:
        triple = (plain.value, shown.value, doubled.value)
        runs.append((triple, is_ui_thread()))
        return triple

    both = State.compute(both_fn, dispatch=False)
    runs.clear()

    def write() -> None:
        with batch():
            plain.value = 1
            shown.value = 5

    _run_on_worker(write)
    assert runs == []
    nuiitivet_clock.pump()

    assert runs == [((1, 5, 10), True)]
    assert both.value == (1, 5, 10)


def test_an_undispatched_derivation_over_an_operator_of_a_held_derivation_waits_for_the_ui_thread(
    nuiitivet_clock: HarnessClock,
) -> None:
    plain = State(0, dispatch=False)
    shown = State(0)
    passed = State.compute(lambda: shown.value * 2).filter(lambda _v: True, initial=0)
    runs: list[tuple[tuple[int, int], bool]] = []

    def both_fn() -> tuple[int, int]:
        pair = (plain.value, passed.value)
        runs.append((pair, is_ui_thread()))
        return pair

    both = State.compute(both_fn, dispatch=False)
    runs.clear()

    def write() -> None:
        with batch():
            plain.value = 1
            shown.value = 5

    _run_on_worker(write)
    assert runs == []
    nuiitivet_clock.pump()

    assert runs == [((1, 10), True)]
    assert both.value == (1, 10)


def test_the_derivations_a_worker_batch_leaves_to_the_ui_thread_run_in_depth_order(
    nuiitivet_clock: HarnessClock,
) -> None:
    for _ in range(_GRAPHS):
        source = State(0, dispatch=False)
        runs: list[tuple[tuple[int, int], bool]] = []
        mid = State.compute(lambda: source.value * 10)
        deep = mid.map(_plus_one)

        def both_fn() -> tuple[int, int]:
            pair = (source.value, deep.value)
            runs.append((pair, is_ui_thread()))
            return pair

        both = State.compute(both_fn)
        runs.clear()

        def write() -> None:
            with batch():
                source.value = 1

        _run_on_worker(write)
        nuiitivet_clock.pump()

        assert runs == [((1, 11), True)]
        assert both.value == (1, 11)


def test_a_context_copied_inside_a_batch_recomputes_at_once_after_the_exit():
    count = State(0)
    label = count.map(lambda n: f"count={n}")

    with batch():
        copied = contextvars.copy_context()

    copied.run(count.set, 1)

    assert label.value == "count=1"


def test_a_context_copied_inside_a_batch_keeps_no_state_it_writes_after_the_exit():
    with batch():
        copied = contextvars.copy_context()

    state = State(0)
    copied.run(state.set, 1)
    ref = weakref.ref(state)
    del state
    gc.collect()

    assert ref() is None


def test_a_batch_opened_in_a_copied_context_defers_nothing_for_another_copy():
    count = State(0)
    label = count.map(lambda n: f"count={n}")

    with batch():
        first = contextvars.copy_context()
        second = contextvars.copy_context()

    seen: list[str] = []

    def write_from_second_inside_a_batch_of_first() -> None:
        with batch():
            second.run(count.set, 1)
            seen.append(label.value)

    first.run(write_from_second_inside_a_batch_of_first)

    assert seen == ["count=1"]


def test_a_write_made_during_the_flush_is_deferred_to_the_same_flush():
    a = State(0)
    b = State(0)
    d = a.map(lambda v: v * 10)
    seen: list[tuple[int, int]] = []

    def compute_e() -> int:
        seen.append((b.value, d.value))
        return b.value + d.value

    e = State.compute(compute_e)
    d.subscribe(lambda v: b.set(v + 1))
    seen.clear()

    with batch():
        a.value = 1

    assert seen == [(11, 10)]
    assert e.value == 21


# The queue's order follows object ids, so one graph can flush in the right
# order by chance. Each test below builds its graph many times.
_GRAPHS = 50


def _plus_one(v: int) -> int:
    return v + 1


def test_batch_diamond_reads_current_values() -> None:
    for _ in range(_GRAPHS):
        source = State(0)
        derived = source.map(lambda v: v * 10)
        both = source.combine(derived).compute(lambda s, d: (s, d))

        with batch():
            source.value = 1

        assert both.value == (1, 10)


def test_batch_diamond_with_a_two_derivation_path_reads_current_values() -> None:
    for _ in range(_GRAPHS):
        source = State(0)
        second = source.map(lambda v: v * 10).map(_plus_one)
        both = source.combine(second).compute(lambda s, d: (s, d))

        with batch():
            source.value = 1

        assert both.value == (1, 11)


def test_batch_diamond_through_a_wrapper_runs_once_on_current_values() -> None:
    for _ in range(_GRAPHS):
        runs: list[tuple[int, int]] = []

        def both_fn(s: int, d: int) -> tuple[int, int]:
            runs.append((s, d))
            return (s, d)

        source = State(0)
        passed = source.map(lambda v: v * 10).filter(lambda v: True, initial=0)
        both = source.combine(passed).compute(both_fn)
        runs.clear()

        with batch():
            source.value = 1

        assert runs == [(1, 10)]
        assert both.value == (1, 10)


def test_batch_diamond_runs_each_function_once() -> None:
    for _ in range(_GRAPHS):
        runs = {"first": 0, "second": 0, "both": 0}

        def first_fn(v: int) -> int:
            runs["first"] += 1
            return v * 10

        def second_fn(v: int) -> int:
            runs["second"] += 1
            return v + 1

        def both_fn(s: int, d: int) -> tuple[int, int]:
            runs["both"] += 1
            return (s, d)

        source = State(0)
        second = source.map(first_fn).map(second_fn)
        both = source.combine(second).compute(both_fn)
        runs.update(dict.fromkeys(runs, 0))

        with batch():
            source.value = 1

        assert runs == {"first": 1, "second": 1, "both": 1}
        assert both.value == (1, 11)


def test_batch_derivation_that_starts_reading_a_deeper_state_ends_current() -> None:
    for _ in range(_GRAPHS):
        flag = State(False)
        source = State(0)
        deep = source.map(_plus_one).map(_plus_one).map(_plus_one)
        pick = State.compute(lambda: deep.value if flag.value else -1)

        with batch():
            flag.value = True
            source.value = 10

        assert pick.value == 13


def test_batch_reader_of_a_switched_derivation_whose_value_stayed_ends_current() -> None:
    flag = State(False)
    source = State(0)
    other = State(0)
    deep = source.map(_plus_one).map(_plus_one).map(_plus_one)
    switch = State.compute(lambda: deep.value >= 0 if flag.value else True)
    passthrough = switch.map(lambda v: v)
    both = State.compute(lambda: (other.value, passthrough.value))
    # ``switch`` now reads ``deep``. Its value stays True, so ``passthrough``
    # does not rerun.
    flag.value = True

    with batch():
        source.value = -100
        other.value = 1

    assert both.value == (1, False)


def test_batch_reader_of_a_derivation_that_switches_to_a_shallower_state_ends_current() -> None:
    flag = State(False)
    plain = State(3)
    source = State(0)
    other = State(0)
    deep = source.map(_plus_one).map(_plus_one).map(_plus_one)
    switch = State.compute(lambda: deep.value if flag.value else plain.value)
    both = State.compute(lambda: (other.value, switch.value))
    # ``switch`` now reads ``deep``. Its value stays 3, so ``both`` does not
    # rerun.
    flag.value = True

    with batch():
        other.value = 1
        flag.value = False
        plain.value = 7

    assert both.value == (1, 7)


def test_batch_subscriber_writing_a_state_its_derivation_read_ends_current() -> None:
    source = State(0)
    clamped = source.map(lambda v: v)
    clamped.subscribe(lambda v: source.set(min(v, 5)))
    doubled = clamped.map(lambda v: v * 2)

    with batch():
        source.value = 9

    assert (source.value, clamped.value, doubled.value) == (5, 5, 10)


def test_batch_feedback_loop_raises() -> None:
    source = State(0)
    echo = source.map(lambda v: v)
    echo.subscribe(lambda v: source.set(v + 1))

    with pytest.raises(RuntimeError, match="feedback loop"):
        with batch():
            source.value = 1
