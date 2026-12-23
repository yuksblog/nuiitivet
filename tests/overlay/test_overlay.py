"""Tests for Overlay widget."""

import pytest
from nuiitivet.overlay import Overlay, OverlayEntry
from nuiitivet.overlay.overlay import _OverlayLayer
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget
from nuiitivet.layout.container import Container


class DummyWidget(Widget):
    """Simple widget for testing."""

    def __init__(self, name: str = "dummy"):
        super().__init__()
        self.name = name

    def build(self):
        return self


def test_overlay_creation():
    """Test creating an Overlay widget."""
    overlay = Overlay()

    assert not overlay.has_entries()


def test_overlay_insert_entry():
    """Test inserting an entry into the overlay."""
    overlay = Overlay()
    entry = OverlayEntry(builder=lambda: DummyWidget("test"))

    overlay.insert_entry(entry)

    assert len(overlay._entry_to_layer) == 1
    assert overlay.has_entries()
    assert isinstance(next(iter(overlay._entry_to_layer.values())), _OverlayLayer)


def test_overlay_remove_entry():
    """Test removing an entry from the overlay."""
    overlay = Overlay()
    entry = OverlayEntry(builder=lambda: DummyWidget("test"))

    overlay.insert_entry(entry)
    assert overlay.has_entries()

    overlay.remove_entry(entry)

    assert len(overlay._entry_to_layer) == 0
    assert not overlay.has_entries()


def test_overlay_multiple_entries():
    """Test managing multiple entries."""
    overlay = Overlay()
    entry1 = OverlayEntry(builder=lambda: DummyWidget("entry1"))
    entry2 = OverlayEntry(builder=lambda: DummyWidget("entry2"))
    entry3 = OverlayEntry(builder=lambda: DummyWidget("entry3"))

    overlay.insert_entry(entry1)
    overlay.insert_entry(entry2)
    overlay.insert_entry(entry3)

    assert len(overlay._entry_to_layer) == 3
    assert overlay.has_entries()


def test_overlay_insertion_order():
    """Test that entries are inserted in order (newer on top)."""
    overlay = Overlay()
    entry1 = OverlayEntry(builder=lambda: DummyWidget("first"))
    entry2 = OverlayEntry(builder=lambda: DummyWidget("second"))

    overlay.insert_entry(entry1)
    overlay.insert_entry(entry2)

    # Newer entry should be closed first.
    overlay.close_topmost()
    assert overlay.has_entries() is True
    overlay.close_topmost()
    assert overlay.has_entries() is False


def test_overlay_clear():
    """Test clearing all entries."""
    overlay = Overlay()
    entry1 = OverlayEntry(builder=lambda: DummyWidget("entry1"))
    entry2 = OverlayEntry(builder=lambda: DummyWidget("entry2"))

    overlay.insert_entry(entry1)
    overlay.insert_entry(entry2)

    overlay.clear()

    assert len(overlay._entry_to_layer) == 0
    assert not overlay.has_entries()


def test_overlay_build_with_entries():
    """Test building the overlay widget tree with entries."""
    overlay = Overlay()
    widget1 = DummyWidget("widget1")
    widget2 = DummyWidget("widget2")

    entry1 = OverlayEntry(builder=lambda: widget1)
    entry2 = OverlayEntry(builder=lambda: widget2)

    overlay.insert_entry(entry1)
    overlay.insert_entry(entry2)

    # Build the overlay
    built = overlay.build()

    assert isinstance(built, Widget)


def test_overlay_build_without_entries():
    """Test building the overlay when it's empty."""
    overlay = Overlay()

    # Build the overlay
    built = overlay.build()

    assert isinstance(built, Widget)


def test_overlay_of_falls_back_to_the_app_overlay():
    """The App's Overlay is a sibling of the Navigator, so no ancestor walk
    reaches it -- the fallback is what makes ``Overlay.of(self)`` work from a
    screen at all."""
    content = Container()
    app = App(Window(content=content))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert Overlay.of(content) is app.overlay


def test_overlay_of_prefers_a_nested_overlay_over_the_app_one():
    """The fallback must not shadow an intentionally nested Overlay."""
    nested = Overlay()
    widget = DummyWidget()
    nested.add_child(widget)
    app = App(Window(content=nested))._main_window
    app.app._build_windows()
    app.root.mount(app)

    assert Overlay.of(widget) is nested
    assert Overlay.of(widget, root=True) is app.overlay


def test_overlay_of_finds_ancestor():
    """Test that Overlay.of() finds an ancestor overlay."""
    overlay = Overlay()
    container = Container()
    widget = DummyWidget()

    # Create hierarchy: overlay -> container -> widget
    overlay.add_child(container)
    container.add_child(widget)

    # Find the overlay from the widget
    found = Overlay.of(widget)

    assert found is overlay


def test_overlay_of_root_flag():
    """Test that Overlay.of() with root=True returns the App's overlay."""
    content = Container()
    app = App(Window(content=content))._main_window
    app.app._build_windows()
    app.root.mount(app)

    found = Overlay.of(content, root=True)

    assert found is app.overlay


def test_overlay_of_not_found():
    """Test that Overlay.of() raises an error when no overlay is found."""
    widget = DummyWidget()
    # Attached, so the lookup fails for the reason under test (no Overlay above)
    # rather than for the pre-mount reason, which has its own message.
    parent = Container()  # held: a child's link does not keep its parent alive
    parent.add_child(widget)

    with pytest.raises(RuntimeError, match="not attached to a Window"):
        Overlay.of(widget)


def test_overlay_of_before_mount_reports_premature():
    """A pre-mount call names the timing, not a missing provider."""
    with pytest.raises(RuntimeError, match="before it was mounted"):
        Overlay.of(DummyWidget())


class _CatchAllWidget(Widget):
    """Stands in for the blocking layer: catches every hit."""

    def hit_test(self, x, y):
        return self


class TestPassthroughRectBox:
    """The rect-scoped exemption `show(passthrough_rect=...)` wraps around
    the blocking layer."""

    def _box(self, provider):
        from nuiitivet.overlay.overlay import _PassthroughRectBox

        box = _PassthroughRectBox(_CatchAllWidget(), rect_provider=provider)
        box.set_layout_rect(0, 0, 200, 200)
        return box

    def test_a_hit_inside_the_rect_is_declined(self):
        box = self._box(lambda: (10.0, 10.0, 50.0, 50.0))
        assert box.hit_test(30, 30) is None

    def test_a_hit_outside_the_rect_still_blocks(self):
        box = self._box(lambda: (10.0, 10.0, 50.0, 50.0))
        assert box.hit_test(100, 100) is not None

    def test_the_rect_edges_are_half_open(self):
        box = self._box(lambda: (10.0, 10.0, 50.0, 50.0))
        assert box.hit_test(10, 10) is None
        assert box.hit_test(60, 60) is not None

    def test_a_none_rect_blocks_everywhere(self):
        """An anchor not laid out yet must not open a hole at the origin."""
        box = self._box(lambda: None)
        assert box.hit_test(30, 30) is not None

    def test_a_raising_provider_degrades_to_blocking(self):
        def bad_provider():
            raise RuntimeError("boom")

        box = self._box(bad_provider)
        assert box.hit_test(30, 30) is not None


def test_overlay_entry_dispose_is_idempotent() -> None:
    dispose_calls = 0

    def on_dispose() -> None:
        nonlocal dispose_calls
        dispose_calls += 1

    entry = OverlayEntry(builder=lambda: DummyWidget("idempotent"), on_dispose=on_dispose)
    entry.build_widget()

    entry.dispose()
    entry.dispose()

    assert dispose_calls == 1


def test_a_widget_in_no_layer_counts_as_below_every_layer() -> None:
    overlay = Overlay()
    overlay.show(DummyWidget("tooltip"), passthrough=True)
    assert overlay._layer_stack.is_blocked_above(DummyWidget("stray")) is False

    overlay.show(DummyWidget("dialog"))
    assert overlay._layer_stack.is_blocked_above(DummyWidget("stray")) is True


def test_an_inserted_entry_blocks_no_entry_below_it() -> None:
    overlay = Overlay()
    dialog = DummyWidget("dialog")
    overlay.show(dialog)
    overlay.insert_entry(OverlayEntry(builder=lambda: DummyWidget("raw")))

    assert overlay._layer_stack.is_blocked_above(dialog) is False
