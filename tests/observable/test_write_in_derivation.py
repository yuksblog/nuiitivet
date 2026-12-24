"""A derived State's function that writes a State is told to return the value instead."""

from __future__ import annotations

import logging
from typing import List

import pytest

from nuiitivet.common.logging_once import _clear_log_once_keys_for_tests
from nuiitivet.observable import State

_VALUE_LOGGER = "nuiitivet.observable.value"


@pytest.fixture(autouse=True)
def _fresh_log_keys():
    _clear_log_once_keys_for_tests()
    yield
    _clear_log_once_keys_for_tests()


def _warnings(caplog: pytest.LogCaptureFixture) -> List[str]:
    return [r.getMessage() for r in caplog.records if r.name == _VALUE_LOGGER and r.levelno == logging.WARNING]


def test_a_map_function_that_writes_a_state_is_told_to_return_the_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    count = State(0)
    label = State("")

    def update_label(c: int) -> None:
        label.value = f"Count: {c}"

    with caplog.at_level(logging.WARNING, logger=_VALUE_LOGGER):
        derived = count.map(update_label)
        count.value = 1
        count.value = 2

    messages = _warnings(caplog)
    assert len(messages) == 1  # once per function, not per run
    assert "update_label" in messages[0]
    assert "Return the value from the function" in messages[0]
    assert label.value == "Count: 2"  # the write itself still lands
    derived.dispose()


def test_a_compute_function_that_writes_a_state_is_told_too(caplog: pytest.LogCaptureFixture) -> None:
    price = State(100)
    shown = State(0)

    def total() -> int:
        shown.value = price.value
        return price.value

    with caplog.at_level(logging.WARNING, logger=_VALUE_LOGGER):
        derived = State.compute(total)

    assert any("total" in message for message in _warnings(caplog))
    derived.dispose()


def test_a_subscriber_of_a_derived_state_writes_without_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    count = State(0)
    doubled = count.map(lambda c: c * 2)
    mirror = State(0)

    with caplog.at_level(logging.WARNING, logger=_VALUE_LOGGER):
        sub = doubled.subscribe(lambda v: setattr(mirror, "value", v))
        count.value = 3

    assert mirror.value == 6
    assert _warnings(caplog) == []
    sub.dispose()
    doubled.dispose()
