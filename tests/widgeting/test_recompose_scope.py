from __future__ import annotations

from typing import Callable, List

import pytest

from nuiitivet.widgeting.widget import ComposableWidget, Widget, layout_depends_on, paint_depends_on
from nuiitivet.widgeting.widget_builder import ScopeHandle, flush_scope_recompositions
from nuiitivet.layout.column import Column
from nuiitivet.layout.for_each import ForEach
from nuiitivet.widgets.text import TextBase as Text


class ScopeHostWidget(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.header_value = "H0"
        self.body_value = "B0"
        self.header_builds = 0
        self.body_builds = 0
        self._header_scope: str | None = None
        self._body_scope: str | None = None
        self._header_handle: ScopeHandle | None = None
        self._body_handle: ScopeHandle | None = None

    def build(self) -> Widget:
        with self.scope("header") as header_handle:
            self._header_scope = header_handle.id
            self._header_handle = header_handle
            header = self.render_scope_with_handle(header_handle, self._build_header)
        with self.scope("body") as body_handle:
            self._body_scope = body_handle.id
            self._body_handle = body_handle
            body = self.render_scope_with_handle(body_handle, self._build_body)
        return Column([header, body], gap=0)

    def _build_header(self) -> Widget:
        self.header_builds += 1
        return Text(f"header:{self.header_value}")

    def _build_body(self) -> Widget:
        self.body_builds += 1
        return Text(f"body:{self.body_value}")

    def invalidate_header(self) -> None:
        if self._header_scope:
            self.invalidate_scope_id(self._header_scope)

    def invalidate_body(self) -> None:
        if self._body_scope:
            self.invalidate_scope_id(self._body_scope)

    def invalidate_header_handle(self) -> None:
        if self._header_handle is not None:
            self._header_handle.invalidate()


@layout_depends_on("alpha")
@paint_depends_on("beta")
class DependencyLeaf(Widget):
    def __init__(self) -> None:
        super().__init__()

    def build(self) -> Widget:
        return Text("dep")


class DependencyScopeWidget(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.scope_id: str | None = None
        self.body_builds = 0

    def build(self) -> Widget:
        with self.scope("dep") as handle:
            self.scope_id = handle.id
            return self.render_scope_with_handle(handle, self._build_dep)

    def _build_dep(self) -> Widget:
        self.body_builds += 1
        return DependencyLeaf()


class _AppStub:
    def __init__(self) -> None:
        self.invalidate_calls = 0

    def invalidate(self, immediate: bool = False) -> None:
        self.invalidate_calls += 1


def test_scope_rebuild_targets_single_fragment() -> None:
    widget = ScopeHostWidget()
    widget.rebuild()
    assert widget.header_builds == 1
    assert widget.body_builds == 1

    widget.header_value = "H1"
    widget.invalidate_header()
    assert widget.header_builds == 2
    assert widget.body_builds == 1

    widget.body_value = "B1"
    widget.invalidate_body()
    assert widget.header_builds == 2
    assert widget.body_builds == 2


def test_scope_handle_fallback_invalid_id_is_safe() -> None:
    widget = ScopeHostWidget()
    widget.rebuild()
    assert widget._handle_scope_invalidation("scope:missing") is False


def test_scope_metadata_tracks_child_and_factory() -> None:
    widget = ScopeHostWidget()
    widget.rebuild()
    assert widget._header_scope is not None
    meta = widget.get_scope_metadata(widget._header_scope)
    assert meta is not None
    meta_func = getattr(meta.factory, "__func__", meta.factory)
    widget_func = getattr(widget._build_header, "__func__", widget._build_header)
    assert meta_func is widget_func
    child = meta.child
    assert isinstance(child, Text)
    assert child.label == "header:H0"

    widget.header_value = "H1"
    widget.invalidate_header()
    meta_after = widget.get_scope_metadata(widget._header_scope)
    assert meta_after is not None
    updated_child = meta_after.child
    assert isinstance(updated_child, Text)
    assert updated_child.label == "header:H1"


def test_scope_metadata_indexes_dependencies() -> None:
    widget = DependencyScopeWidget()
    widget.rebuild()
    assert widget.scope_id is not None
    assert widget.body_builds == 1
    meta = widget.get_scope_metadata(widget.scope_id)
    assert meta is not None
    assert meta.layout_dependencies == ("alpha",)
    assert meta.paint_dependencies == ("beta",)
    scopes = widget._lookup_scope_ids_for_dependency("alpha")
    assert widget.scope_id in scopes
    scopes_beta = widget._lookup_scope_ids_for_dependency("beta")
    assert widget.scope_id in scopes_beta


def test_scope_invalidation_defers_until_flush_when_mounted() -> None:
    widget = ScopeHostWidget()
    widget.rebuild()
    app = _AppStub()
    widget._app = app
    assert widget._header_scope is not None

    widget.header_value = "H1"
    widget.invalidate_header()

    assert widget.header_builds == 1
    assert app.invalidate_calls == 1

    flush_scope_recompositions()

    assert widget.header_builds == 2


def test_dependency_name_routes_scope_rebuild() -> None:
    widget = DependencyScopeWidget()
    widget.rebuild()
    assert widget.body_builds == 1

    widget._handle_dependency_invalidation("alpha")

    assert widget.body_builds == 2


class HandleScopeWidget(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.builds = 0
        self.scope_handle: ScopeHandle | None = None

    def build(self) -> Widget:
        with self.scope("content") as handle:
            self.scope_handle = handle
            return self.render_scope_with_handle(handle, self._build_content)

    def _build_content(self) -> Widget:
        self.builds += 1
        return Text(f"content:{self.builds}")


def test_scope_handle_invalidate_triggers_targeted_rebuild() -> None:
    widget = HandleScopeWidget()
    widget.rebuild()
    assert widget.builds == 1
    assert widget.scope_handle is not None

    widget.scope_handle.invalidate()

    assert widget.builds == 2


def test_scope_after_build_returns_raises() -> None:
    widget = HandleScopeWidget()
    widget.rebuild()

    with pytest.raises(RuntimeError):
        widget.scope("late")


def test_render_scope_after_build_returns_adds_no_scope() -> None:
    widget = HandleScopeWidget()
    widget.rebuild()
    scopes_before = set(widget._scope_nodes)
    leaf = Text("late")

    result = widget.render_scope("late", lambda: leaf)

    assert result is leaf
    assert set(widget._scope_nodes) == scopes_before


class ReentrantBuildWidget(ComposableWidget):
    """A build that builds its own host once more before entering a scope."""

    def __init__(self) -> None:
        super().__init__()
        self._nested = False

    def build(self) -> Widget:
        if not self._nested:
            self._nested = True
            self.evaluate_build()
        with self.scope("content") as handle:
            return self.render_scope_with_handle(handle, lambda: Text("content"))


def test_a_nested_build_leaves_the_outer_build_its_scopes() -> None:
    widget = ReentrantBuildWidget()

    widget.rebuild()

    assert widget._scope_nodes


class MidBuildReentryWidget(ComposableWidget):
    """A build that renders one scope, builds its own host again, then renders another."""

    def __init__(self) -> None:
        super().__init__()
        self._nested = False
        self.first_builds = 0
        self.first_id: str | None = None

    def build(self) -> Widget:
        with self.scope("first") as handle:
            self.first_id = handle.id
            first = self.render_scope_with_handle(handle, self._build_first)
        if not self._nested:
            self._nested = True
            self.evaluate_build()
        second = self.render_scope("second", lambda: Text("second"))
        return Column([first, second], gap=0)

    def _build_first(self) -> Widget:
        self.first_builds += 1
        return Text("first")


def test_a_nested_build_keeps_the_scopes_rendered_before_it() -> None:
    widget = MidBuildReentryWidget()

    widget.rebuild()

    assert widget.first_id is not None
    assert widget.first_id in widget._scope_nodes
    assert len(widget._scope_nodes) == 2
    widget.invalidate_scope_id(widget.first_id)
    assert widget.first_builds == 2


class NestedOnlyScopeWidget(ComposableWidget):
    """A nested build renders a scope that the outer build never renders."""

    def __init__(self) -> None:
        super().__init__()
        self._nested = False

    def build(self) -> Widget:
        if not self._nested:
            self._nested = True
            self.evaluate_build()
            return self.render_scope("kept", lambda: Text("kept"))
        return self.render_scope("dropped", lambda: Text("dropped"))


def test_a_scope_only_a_nested_build_rendered_is_pruned() -> None:
    widget = NestedOnlyScopeWidget()

    widget.rebuild()

    assert [scope_id.rsplit("/", 1)[-1] for scope_id in widget._scope_nodes] == ["kept"]


class OuterScopeWidget(ComposableWidget):
    """A host whose one scope builds its content through ``inner``."""

    def __init__(self, inner: Callable[["OuterScopeWidget"], Widget]) -> None:
        super().__init__()
        self.inner = inner
        self.errors: List[RuntimeError] = []
        self.scope_id: str | None = None

    def build(self) -> Widget:
        with self.scope("outer") as handle:
            self.scope_id = handle.id
            return self.render_scope_with_handle(handle, self._build_outer)

    def _build_outer(self) -> Widget:
        try:
            return self.inner(self)
        except RuntimeError as exc:
            self.errors.append(exc)
            return Text("outer")


def _nested_render_scope(host: OuterScopeWidget) -> Widget:
    return host.render_scope("inner", lambda: Text("inner"))


def _nested_scope_with_handle(host: OuterScopeWidget) -> Widget:
    with host.scope("inner") as handle:
        return host.render_scope_with_handle(handle, lambda: Text("inner"))


@pytest.mark.parametrize("inner", [_nested_render_scope, _nested_scope_with_handle])
def test_a_scope_rendered_inside_its_own_hosts_factory_raises(inner: Callable[[OuterScopeWidget], Widget]) -> None:
    widget = OuterScopeWidget(inner)

    widget.rebuild()
    assert widget.scope_id is not None
    widget.invalidate_scope_id(widget.scope_id)

    assert len(widget.errors) == 2
    assert all("its own widget" in str(exc) for exc in widget.errors)
    assert list(widget._scope_nodes) == [widget.scope_id]


def test_another_hosts_scope_inside_a_factory_renders() -> None:
    inner_hosts: List[HandleScopeWidget] = []

    def build_inner(host: OuterScopeWidget) -> Widget:
        inner_host = HandleScopeWidget()
        inner_host.rebuild()
        inner_hosts.append(inner_host)
        return inner_host

    widget = OuterScopeWidget(build_inner)

    widget.rebuild()

    assert widget.errors == []
    assert inner_hosts[0].builds == 1


def test_a_for_each_inside_a_factory_renders_its_items() -> None:
    lists: List[ForEach] = []

    def build_list(host: OuterScopeWidget) -> Widget:
        items = ForEach(["a", "b"], lambda value, index: Text(value))
        items.rebuild()
        lists.append(items)
        return items

    widget = OuterScopeWidget(build_list)

    widget.rebuild()

    assert widget.errors == []
    assert len(lists[0].provide_layout_children()) == 2


class FailingOnceScopeWidget(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def build(self) -> Widget:
        return self.render_scope("content", self._build_content)

    def _build_content(self) -> Widget:
        self.calls += 1
        if self.calls == 1:
            raise ValueError("first build fails")
        return Text("content")


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_scope_renders_after_a_factory_that_raised() -> None:
    widget = FailingOnceScopeWidget()
    widget.rebuild()
    [fragment] = widget._scope_nodes.values()
    assert fragment.built_child is None

    widget.evaluate_build()

    assert widget.calls == 2
    assert list(widget._scope_nodes.values()) == [fragment]
    assert isinstance(fragment.built_child, Text)
