"""The tests the guide's "Testing a widget" page shows, on the widget of its sample.

Written as an app's test suite: through ``nv`` and ``nuiitivet.testing``, the
test functions not annotated.
"""

from __future__ import annotations

import pytest

import nuiitivet.material as nv
from nuiitivet.testing import SubscriptionLeakError, mount
from samples.testing.widgets import ActiveDownloads

# --- The page's round ----------------------------------------------------------


def test_the_status_follows_the_running_downloads(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(ActiveDownloads(active))
    host.layout(300, 100)
    assert host.get(key="downloads").text == "3 downloading"

    active.value = 0
    host.settle()
    assert host.get(key="downloads").text == "No downloads"


def test_the_badge_follows_the_running_downloads(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(ActiveDownloads(active))
    host.layout(300, 100)
    assert host.badge.value == 3

    active.value = 0
    host.settle()
    assert host.badge.value is None


class StatusOnly(nv.ComposableWidget):
    """The widget as the page opens with it: the count, no badge yet."""

    def __init__(self, active: nv.State[int]) -> None:
        super().__init__()
        self.active = active

    def build(self) -> nv.Widget:
        return nv.Text(
            self.active.map(lambda count: f"{count} downloading" if count else "No downloads"),
            key="downloads",
        )


def test_steps_1_and_2_hold_for_the_widget_the_page_opens_with(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(StatusOnly(active))
    host.layout(300, 100)
    assert host.get(key="downloads").text == "3 downloading"

    active.value = 0
    host.settle()
    assert host.get(key="downloads").text == "No downloads"


def test_a_with_block_mounts_the_same_way():
    with mount(ActiveDownloads(nv.State(2))) as host:
        host.layout(300, 100)
        assert host.get(key="downloads").text == "2 downloading"


def test_the_status_under_the_apps_theme(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(ActiveDownloads(active), theme=nv.ThemeFactory.light("#00639B"))
    host.layout(300, 100)
    assert host.get(key="downloads").text == "3 downloading"


# --- What the page's sentences claim -------------------------------------------


class BadgeOnly(nv.ComposableWidget):
    """The page's lambda form: subscribed in on_mount, its Disposable passed to bind()."""

    def __init__(self, active: nv.State[int]) -> None:
        super().__init__()
        self.active = active

    def on_mount(self) -> None:
        super().on_mount()
        badge = nv.App.of(self).badge
        badge.value = self.active.value or None  # the count it starts with
        self.bind(self.active.subscribe(lambda count: badge.set(count or None)))  # ends at the unmount

    def build(self) -> nv.Widget:
        return nv.Text("Downloads")


def test_a_lambda_subscribed_in_on_mount_and_bound_passes(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(BadgeOnly(active))
    host.layout(300, 100)
    assert host.badge.value == 3

    active.value = 5
    host.settle()
    assert host.badge.value == 5


class _LeakyBadge(nv.ComposableWidget):
    """The mistake the page's If heading answers: a lambda nothing disposes."""

    def __init__(self, active: nv.State[int]) -> None:
        super().__init__()
        active.subscribe(lambda count: nv.App.of(self).badge.set(count or None))

    def build(self) -> nv.Widget:
        return nv.Text("Downloads")


def test_a_lambda_nothing_disposes_fails_with_the_page_s_error():
    with pytest.raises(SubscriptionLeakError, match="subscribed in on_mount"):
        with mount(_LeakyBadge(nv.State(3))) as host:
            host.layout(300, 100)
