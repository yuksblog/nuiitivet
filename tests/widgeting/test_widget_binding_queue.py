from __future__ import annotations

from typing import List

from nuiitivet.observable.value import State
from nuiitivet.widgeting.widget import ComposableWidget, Widget, layout_depends_on, paint_depends_on
from nuiitivet.widgeting.widget_binding import flush_binding_invalidations
from nuiitivet.widgeting.widget_builder import flush_scope_recompositions


class _Emitter:
    def __init__(self) -> None:
        self._subs: List = []

    def subscribe(self, cb):
        self._subs.append(cb)

        class _Disposable:
            def dispose(self_inner) -> None:  # pragma: no cover - nothing to release
                return None

        return _Disposable()

    def emit(self, value) -> None:
        for cb in list(self._subs):
            cb(value)


class _AppStub:
    def __init__(self) -> None:
        self.invalidate_calls = 0

    def invalidate(self, immediate: bool = False) -> None:
        self.invalidate_calls += 1


@layout_depends_on("size")
@paint_depends_on("color")
class _TestWidget(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.layout_hits = 0
        self.paint_hits = 0

    def build(self) -> Widget:
        return self

    def _invalidate_layout_cache(self) -> None:
        self.layout_hits += 1

    def _invalidate_paint_cache(self) -> None:
        self.paint_hits += 1


class _ScopeAwareWidget(_TestWidget):
    def __init__(self) -> None:
        super().__init__()
        self.scope_hits = 0
        self.scope_id: str | None = None
        self.scope_recomposes = 0

    def build(self) -> Widget:
        with self.scope("body") as handle:
            self.scope_id = handle.id
            return self.render_scope_with_handle(handle, self._build_body)

    def _build_body(self) -> Widget:
        self.scope_recomposes += 1
        return _LeafWidget()

    def _handle_scope_invalidation(self, scope_id: str) -> bool:
        handled = super()._handle_scope_invalidation(scope_id)
        if handled:
            self.scope_hits += 1
        return handled


@layout_depends_on("alpha")
@paint_depends_on("beta")
class _LeafWidget(Widget):
    def build(self) -> Widget:  # pragma: no cover - trivial leaf
        return self


def test_binding_queue_batches_per_frame() -> None:
    widget = _TestWidget()
    widget._app = _AppStub()
    emitter = _Emitter()
    values: List[int] = []
    widget._observe(emitter, lambda v: values.append(v), dependency="size")  # type: ignore[arg-type]

    emitter.emit(1)
    emitter.emit(2)

    assert values == [1, 2]
    assert widget._app.invalidate_calls == 1
    assert widget.layout_hits == 0

    flush_binding_invalidations()

    assert widget.layout_hits == 1
    assert widget.paint_hits == 0


def test_binding_queue_full_invalidation_without_app() -> None:
    widget = _TestWidget()

    widget._invalidate_binding_dependency(None, None)

    # No app attached, so flush happens immediately.
    assert widget.layout_hits == 1
    assert widget.paint_hits == 1


def _mounted_host() -> _ScopeAwareWidget:
    host = _ScopeAwareWidget()
    host._app = _AppStub()
    host.rebuild()
    assert host.scope_recomposes == 1
    return host


def test_a_state_change_on_an_unmounted_widget_leaves_a_mounted_host_to_the_frame() -> None:
    mounted = _mounted_host()
    emitter = _Emitter()
    mounted._observe(emitter, lambda v: None, dependency="alpha")  # type: ignore[arg-type]
    emitter.emit("update")
    unmounted = _TestWidget()
    state = State(0)
    unmounted._observe(state, lambda v: None, dependency="size")

    state.value = 1

    assert unmounted.layout_hits == 1
    assert mounted.scope_recomposes == 1

    flush_binding_invalidations()

    assert mounted.scope_recomposes == 2


def test_a_scope_invalidated_on_an_unmounted_host_leaves_a_mounted_host_to_the_frame() -> None:
    mounted = _mounted_host()
    assert mounted.scope_id is not None
    mounted.invalidate_scope_id(mounted.scope_id)
    unmounted = _ScopeAwareWidget()
    unmounted.rebuild()
    assert unmounted.scope_id is not None

    unmounted.invalidate_scope_id(unmounted.scope_id)

    assert unmounted.scope_recomposes == 2
    assert mounted.scope_recomposes == 1

    flush_scope_recompositions()

    assert mounted.scope_recomposes == 2


def test_binding_queue_targets_scope_before_cache_clear() -> None:
    widget = _ScopeAwareWidget()
    widget._app = _AppStub()
    widget.rebuild()
    # The fragment built while its scope was rendered is the one that mounts.
    assert widget.scope_recomposes == 1
    emitter = _Emitter()
    widget._observe(emitter, lambda v: None, dependency="alpha")  # type: ignore[arg-type]

    emitter.emit("update")

    assert widget._app.invalidate_calls == 1

    flush_binding_invalidations()

    assert widget.scope_recomposes == 2
    assert widget.layout_hits == 0
    assert widget.paint_hits == 0
