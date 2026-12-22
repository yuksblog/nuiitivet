"""Build-time helpers for widgets."""

from __future__ import annotations

from nuiitivet.widgeting.paint_replay import replay_safe
import functools
import inspect
import itertools
import logging
import weakref
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Set, Tuple, TYPE_CHECKING, runtime_checkable

from nuiitivet.common.back_reference import weak_method_call
from nuiitivet.common.call_probe import call_probe
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.widgeting.children_store import tell_if_moved

_logger = logging.getLogger(__name__)


_SCOPED_FRAGMENT_CLASS = None


def _make_queue_finalizer(queue: Dict[int, Any], key: int) -> Callable[[Any], None]:
    def _cleanup(_ref: Any) -> None:
        queue.pop(key, None)

    return _cleanup


def _get_scoped_fragment_class():
    global _SCOPED_FRAGMENT_CLASS
    if _SCOPED_FRAGMENT_CLASS is not None:
        return _SCOPED_FRAGMENT_CLASS
    from .widget import ComposableWidget, Widget

    class ScopedFragment(ComposableWidget):
        """The widget that holds one scope's subtree and rebuilds it from the scope's factory."""

        def __init__(self, *, scope_id: str, factory: Callable[[], "Widget"]) -> None:
            super().__init__()
            self._scope_id = scope_id
            self._factory = factory

        @property
        def scope_id(self) -> str:
            return self._scope_id

        def build(self) -> "Widget":
            widget = self._factory()
            return _require_widget_instance(widget)

        def _build_function(self) -> Callable[[], "Widget"]:
            return self._factory

        def update_factory(self, factory: Callable[[], "Widget"]) -> None:
            self._factory = factory

        def _current_child(self) -> Optional["Widget"]:
            child = getattr(self, "built_child", None)
            from .widget import Widget

            if isinstance(child, Widget):
                return child
            return None

        # Layout metadata (sizing / alignment) needs no syncing here: the
        # fragment derives undeclared metadata from its built child, like any
        # ComposableWidget, and it never declares its own.

        def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
            child = self._current_child()
            if child is None:
                return (0, 0)
            return measure_preferred_size(child, max_width=max_width, max_height=max_height)

        @replay_safe
        def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
            hints = self._take_paint_hints()
            child = self._current_child()
            if child is None:
                return
            if hints:
                child._give_paint_hints(hints)
            child.paint(canvas, x, y, width, height)

        def hit_test(self, x: int, y: int):
            child = self._current_child()
            if child is not None:
                hit = child.hit_test(x, y)
                if hit is not None:
                    return hit
            return super().hit_test(x, y)

    _SCOPED_FRAGMENT_CLASS = ScopedFragment
    return ScopedFragment


def _normalize_scope_factory(factory: Callable[[], "Widget"], host: "BuilderHostMixin") -> Callable[[], "Widget"]:
    # The fragment keeps this wrapper, so it holds the host weakly.
    host_ref = weakref.ref(host)

    @functools.wraps(factory)
    def _wrapped() -> "Widget":
        owner = host_ref()
        if owner is None:
            return _require_widget_instance(factory())
        owner._running_scope_factories += 1
        try:
            widget = factory()
        finally:
            owner._running_scope_factories -= 1
        return _require_widget_instance(widget)

    return _wrapped


def _require_widget_instance(widget):
    from .widget import Widget

    if not isinstance(widget, Widget):
        raise TypeError("render_scope() factory must return a Widget instance.")
    return widget


def _contain_failure(exc: Exception, widget: object, site: str) -> None:
    """Log and report what ``widget``'s ``site`` raised, from inside the ``except`` block."""
    owner = type(widget).__name__
    key = f"widget_builder_contained_exc:{site}:{owner}"
    exception_once_per_exc(_logger, key, "%s raised (widget=%s)", site, owner)
    report_contained(exc, owner=owner, site=site)


@dataclass
class ScopeMetadata:
    """Metadata captured for each registered scope."""

    scope_id: str
    factory: Callable[[], "Widget"]
    _child_ref: Optional[weakref.ReferenceType["Widget"]] = field(default=None, repr=False)
    layout_dependencies: Tuple[str, ...] = ()
    paint_dependencies: Tuple[str, ...] = ()

    @property
    def child(self) -> Optional["Widget"]:
        if self._child_ref is None:
            return None
        try:
            return self._child_ref()
        except Exception:
            exception_once(
                _logger,
                "scope_metadata_child_weakref_exc",
                "Failed to dereference child weakref in scope metadata",
            )
            return None


class RecomposeScope:
    """Internal tree node used to track fine-grained build scopes."""

    _ids = itertools.count()

    def __init__(
        self,
        name: str,
        *,
        parent: Optional["RecomposeScope"] = None,
        invalidate_cb: Optional[Callable[["RecomposeScope"], None]] = None,
    ) -> None:
        self.name = name or "root"
        self.parent = parent
        self._invalidate_cb = invalidate_cb
        self._id = next(self._ids)
        self.children: Dict[str, RecomposeScope] = {}

    @property
    def identifier(self) -> str:
        if self.parent is None:
            return f"scope:{self._id}"
        return f"{self.parent.identifier}/{self.name}"

    def handle(self) -> "ScopeHandle":
        return ScopeHandle(self, self._invalidate_cb)

    def child(self, name: str) -> "RecomposeScope":
        key = name or "child"
        scope = self.children.get(key)
        if scope is None:
            scope = RecomposeScope(key, parent=self, invalidate_cb=self._invalidate_cb)
            self.children[key] = scope
        return scope


class ScopeHandle:
    """Handle returned to widgets so they can invalidate a specific scope."""

    def __init__(
        self,
        scope: RecomposeScope,
        invalidate_cb: Optional[Callable[[RecomposeScope], None]] = None,
    ) -> None:
        self._scope = scope
        self._invalidate_cb = invalidate_cb

    @property
    def id(self) -> str:
        return self._scope.identifier

    @property
    def name(self) -> str:
        return self._scope.name

    @property
    def scope(self) -> RecomposeScope:
        return self._scope

    def invalidate(self) -> None:
        """Rebuild this scope at the start of the next frame.

        On a host with no app, the scope rebuilds at once.
        """
        if self._invalidate_cb is not None:
            try:
                self._invalidate_cb(self._scope)
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_scope_handle_invalidate_exc",
                    "Exception in scope invalidation callback: scope_id=%s",
                    self._scope.identifier,
                )


class BuildScopeContext:
    """Context helper used during build() to enter/exit named scopes."""

    def __init__(
        self,
        root_scope: RecomposeScope,
        *,
        invalidate_cb: Optional[Callable[[RecomposeScope], None]] = None,
        register_cb: Optional[Callable[[RecomposeScope], None]] = None,
    ) -> None:
        self._root = root_scope
        self._stack: List[RecomposeScope] = [root_scope]
        self._invalidate_cb = invalidate_cb
        self._register_cb = register_cb

    @property
    def current(self) -> RecomposeScope:
        return self._stack[-1]

    def scope(self, name: str) -> "_ScopeContextManager":
        return _ScopeContextManager(self, name)

    def _enter(self, name: str) -> ScopeHandle:
        parent = self.current
        scope = parent.child(name)
        if self._register_cb is not None:
            try:
                self._register_cb(scope)
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_register_scope_exc",
                    "Exception in scope register callback: scope_id=%s",
                    scope.identifier,
                )
        self._stack.append(scope)
        return ScopeHandle(scope, self._invalidate_cb or scope._invalidate_cb)

    def _exit(self) -> None:
        if len(self._stack) > 1:
            self._stack.pop()


class _ScopeContextManager:
    def __init__(self, ctx: BuildScopeContext, name: str) -> None:
        self._ctx = ctx
        self._name = name
        self._handle: Optional[ScopeHandle] = None

    def __enter__(self) -> ScopeHandle:
        self._handle = self._ctx._enter(self._name)
        return self._handle

    def __exit__(self, exc_type, exc, tb) -> None:
        self._ctx._exit()
        self._handle = None


if TYPE_CHECKING:  # pragma: no cover - typing helpers only
    from .widget import Widget


@runtime_checkable
class BuildContext(Protocol):  # pragma: no cover - extension hook marker
    """The return type ``create_build_context`` declares.

    The context it returns is a ``BuildScopeContext``, which has no
    ``invalidate``.
    """

    def invalidate(self) -> None: ...


_PendingScopeEntry = Tuple[weakref.ReferenceType["BuilderHostMixin"], Set[str]]
_pending_scope_recompositions: Dict[int, _PendingScopeEntry] = {}


def _queue_scope_recomposition(widget: "BuilderHostMixin", scope_id: str) -> bool:
    key = id(widget)
    entry = _pending_scope_recompositions.get(key)
    if entry is None:
        ref = weakref.ref(widget, _make_queue_finalizer(_pending_scope_recompositions, key))
        scopes: Set[str] = set()
        _pending_scope_recompositions[key] = (ref, scopes)
        first_insert = True
    else:
        scopes = entry[1]
        first_insert = False
    scopes.add(scope_id)
    return first_insert


# Dev-only observation point: receives (host, scope_count) for every host
# flushed below. ``None`` outside a profiling session.
_recomposition_probe: Optional[Callable[[Any, int], None]] = None


def set_recomposition_probe(probe: Optional[Callable[[Any, int], None]]) -> None:
    """Install or clear the recomposition probe (dev profiling only)."""
    global _recomposition_probe
    _recomposition_probe = probe


def flush_scope_recompositions(only: Optional[object] = None) -> None:
    """Rebuild the scopes queued on each host. A host gone since its queueing is skipped.

    In the framework it runs only inside ``run_frame_queues()``.

    Args:
        only: Rebuild the scopes queued on this host, and no other.
    """
    if only is None:
        pending = list(_pending_scope_recompositions.values())
        _pending_scope_recompositions.clear()
    else:
        own = _pending_scope_recompositions.pop(id(only), None)
        pending = [] if own is None else [own]
    if not pending:
        return
    probe = _recomposition_probe
    for ref, scopes in pending:
        host = ref()
        if host is None or not scopes:
            continue
        handler = getattr(host, "_process_scope_recompositions", None)
        if not callable(handler):
            continue
        if probe is not None:
            try:
                probe(host, len(scopes))
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_recomposition_probe_exc",
                    "Recomposition probe raised",
                )
        try:
            handler(set(scopes))
        except Exception as exc:
            exception_once_per_exc(
                _logger,
                "widget_builder_flush_scope_recompositions_exc",
                "Scope recomposition handler raised",
            )
            report_contained(
                exc,
                owner=type(host).__name__,
                site="_process_scope_recompositions",
            )


_pending_rebuilds: Dict[int, weakref.ReferenceType["BuilderHostMixin"]] = {}


def queue_rebuild(host: "BuilderHostMixin") -> None:
    """Call ``host.rebuild()`` at the start of the next frame, once however often it is queued.

    A host with no app rebuilds at once. A host unmounted before the frame
    start is not rebuilt.

    Args:
        host: The host to rebuild.
    """
    key = id(host)
    if key not in _pending_rebuilds:
        _pending_rebuilds[key] = weakref.ref(host, _make_queue_finalizer(_pending_rebuilds, key))
        invalidate = getattr(host, "invalidate", None)
        if callable(invalidate):
            try:
                invalidate()
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_queue_rebuild_invalidate_exc",
                    "invalidate() raised while queueing a rebuild",
                )
    if getattr(host, "_app", None) is None:
        from .frame_start import run_frame_queues  # frame_start imports this module

        run_frame_queues(widget=host)


def flush_queued_rebuilds(only: Optional[object] = None) -> None:
    """Rebuild each queued host.

    A host gone since its queueing is skipped. So is a host unmounted since,
    such as a reader that its parent's rebuild earlier in the flush discarded.
    In the framework it runs only inside ``run_frame_queues()``.

    Args:
        only: Rebuild this host, when it is queued, and no other. It may have
            no app.
    """
    if only is None:
        pending = list(_pending_rebuilds.values())
        _pending_rebuilds.clear()
    else:
        own = _pending_rebuilds.pop(id(only), None)
        pending = [] if own is None else [own]
    for ref in pending:
        host = ref()
        if host is None:
            continue
        if only is None and getattr(host, "_app", None) is None:
            continue
        try:
            host.rebuild()
        except Exception as exc:
            exception_once(
                _logger,
                f"widget_builder_queued_rebuild_exc:{type(host).__name__}",
                "rebuild() raised at the start of a frame (host=%s)",
                type(host).__name__,
            )
            report_contained(exc, owner=type(host).__name__, site="rebuild() queued for the frame start")


class BuilderHostMixin:
    """Provides build()/rebuild() lifecycle for Widget subclasses."""

    # :meth:`on_mount` below runs ``build()``, so a skipped ``super()`` costs the subtree.
    _requires_on_mount_chain: bool = True

    _built: Optional["Widget"]

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[override]
        super().__init__(*args, **kwargs)
        self._built = None
        self._scope_root: Optional[RecomposeScope] = None
        self._build_ctx: Optional[BuildScopeContext] = None
        self._scope_registry: Dict[str, RecomposeScope] = {}
        self._scope_nodes: Dict[str, Any] = {}
        self._active_scope_ids: Set[str] = set()
        self._scope_metadata: Dict[str, ScopeMetadata] = {}
        self._dependency_scope_index: Dict[str, Set[str]] = {}
        # Scopes whose inputs were invalidated and must be rebuilt on the next
        # render. A scope rebuilds only when it is new, unbuilt, or dirty — not
        # whenever the host's build() re-runs (idempotent recomposition).
        self._dirty_scopes: Set[str] = set()
        # How many of this host's scope factories are running now.
        self._running_scope_factories = 0

    @property
    def built_child(self) -> Optional["Widget"]:
        """The subtree this host holds: what ``build()`` returned, or ``None``."""
        return self._built

    # --- Extension hooks ---------------------------------------------------
    def create_build_context(self) -> Optional[BuildContext]:
        """Open a new scope tree for one build and return its context."""

        self._scope_registry = {}
        self._active_scope_ids.clear()
        # The scopes and the context live in this host's attributes, so their
        # callbacks hold the host weakly; a host that left the tree is then
        # freed by reference counting.
        invalidate_cb = weak_method_call(self._invalidate_scope)
        root = self._scope_root
        if root is None:
            root = RecomposeScope("root", invalidate_cb=invalidate_cb)
            self._scope_root = root
        self._register_scope(root)
        ctx = BuildScopeContext(
            root,
            invalidate_cb=invalidate_cb,
            register_cb=weak_method_call(self._register_scope),
        )
        self._build_ctx = ctx
        return ctx  # type: ignore[return-value]

    # --- Build entrypoints -------------------------------------------------
    def build(self) -> "Widget":  # pragma: no cover - override in builder-style widgets
        """Return the subtree this widget is made of. A subclass overrides it.

        It is called through :meth:`evaluate_build` alone. That call opens the
        build's scopes and makes this host the reader of a theme value read
        here. Called on its own, it renders no scope: ``scope()`` raises.
        """
        raise NotImplementedError("ComposableWidget.build() must be implemented and must return a Widget")

    def _build_function(self) -> Callable[[], "Widget"]:
        """The function that builds this host: the one a slow build is reported under."""
        return self.build

    def evaluate_build(self) -> Optional["Widget"]:
        """Run ``build()`` once and return its subtree.

        The host neither holds nor links the result: the caller adopts it at
        once.

        Returns:
            The subtree, or ``None`` when ``build()`` raised or returned no
            ``Widget``. That failure is logged and reported to a test harness
            as the exception ``build()`` raised, or as a ``TypeError``.

        Raises:
            NotImplementedError: When the host defines no ``build()``.
        """
        from nuiitivet.theme.dependency import pop_theme_reader, push_theme_reader  # theme imports this module

        from .widget import Widget

        outer_ctx = self._build_ctx
        outer_active = set(self._active_scope_ids)
        self.create_build_context()
        # An ambient value read while building belongs to this host, not to
        # whichever widget was passed as the context: a change to it has to
        # rebuild what the build produced. See nuiitivet/theme/dependency.py.
        build = self._build_function()
        probe = call_probe()
        push_theme_reader(self)
        built: Optional[Widget] = None
        try:
            result = build() if probe is None else probe.call("build", build)
            if not isinstance(result, Widget):
                raise TypeError(f"{type(self).__name__}.build() must return a Widget, got {type(result).__name__}.")
            built = result
        except NotImplementedError:
            raise
        except Exception as exc:
            exception_once_per_exc(
                _logger,
                f"widget_builder_evaluate_build_exc:{type(self).__name__}",
                "Widget.build raised or returned no Widget (widget=%s)",
                type(self).__name__,
            )
            report_contained(exc, owner=type(self).__name__, site="build()")
        finally:
            pop_theme_reader()
            # None after a top-level build: a context left behind would let
            # a handler add scopes that the next build prunes.
            self._build_ctx = outer_ctx
            if outer_ctx is not None:
                # A build nested in another leaves the pruning to the outer
                # one, which keeps what it rendered before and after the call.
                self._active_scope_ids.clear()
                self._active_scope_ids.update(outer_active)
            else:
                try:
                    self._prune_unused_scopes()
                finally:
                    self._active_scope_ids.clear()
        return built

    def _adopt_built(self, built: "Widget") -> None:
        """Make ``built`` point back at this host as its parent.

        A build result is only reachable from the tree through this link, and
        ``X.of(context)`` resolves by walking it upward. Parenting therefore
        happens as soon as the subtree exists -- not at mount -- so that a
        composable measured before it is mounted still resolves its ancestors
        instead of looking like a detached widget.

        A host whose ``build()`` returns ``self`` -- ``Card`` decorates itself
        and returns itself -- is skipped. Parenting it to itself would make
        ``find_ancestor`` walk a one-node cycle forever, and it needs no link
        anyway: it is already in the tree in its own right.

        Args:
            built: The widget returned by :meth:`build`.
        """
        if built is self:
            return
        tell_if_moved(built, self)
        try:
            built._parent = self  # type: ignore[assignment]
        except Exception:
            exception_once(
                _logger,
                "widget_builder_adopt_built_set_parent_exc",
                "Failed to set built._parent",
            )

    def _release_built(self, built: Optional["Widget"]) -> None:
        """Drop the parent link taken by :meth:`_adopt_built`.

        Only clears the link when it still points here: by the time a discarded
        subtree is released it may already have been re-parented elsewhere, and
        stealing that newer link would detach a live widget.

        Args:
            built: The widget being discarded, or ``None``.
        """
        if built is None or built is self:
            return
        try:
            if getattr(built, "_parent", None) is self:
                built._parent = None  # type: ignore[assignment]
        except Exception:
            exception_once(
                _logger,
                "widget_builder_release_built_clear_parent_exc",
                "Failed to clear built._parent",
            )

    def _mount_built(self, built: Optional["Widget"]) -> None:
        if built is None:
            self._built = None
            return
        from .widget import Widget

        if isinstance(built, Widget):
            self._adopt_built(built)
            # Ahead of the mount: the subtree, as it mounts, is the one its host holds.
            self._built = built
            try:
                built.mount(getattr(self, "_app", None))
            except Exception as exc:
                _contain_failure(exc, built, "mount")

    def _unmount_built(self) -> None:
        built = getattr(self, "_built", None)
        if built is None:
            return
        try:
            built.unmount()
        except Exception as exc:
            _contain_failure(exc, built, "unmount")
        self._release_built(built)
        self._built = None
        self._build_ctx = None
        self._scope_registry = {}
        self._scope_nodes.clear()
        self._active_scope_ids.clear()
        self._scope_metadata.clear()
        self._dependency_scope_index.clear()
        self._dirty_scopes.clear()

    # --- Lifecycle & Rendering (Mixin overrides) --------------------------
    def on_mount(self) -> None:
        super().on_mount()  # type: ignore
        # A subtree built before the mount (``rebuild`` on an unmounted host, a
        # scoped fragment built as its scope is rendered) is the subtree that
        # mounts. Building again here would discard it unseen.
        built = self._built
        if built is None:
            built = self.evaluate_build()
        if built is not None and built is not self:
            self._mount_built(built)

    def on_unmount(self) -> None:
        self._unmount_built()
        super().on_unmount()  # type: ignore

    def layout(self, width: int, height: int) -> None:
        # Delegate to super (WidgetKernel) to store layout_rect and layout children
        super().layout(width, height)  # type: ignore
        # The built subtree fills the content rect: this widget's padding is the
        # band around it.
        if self._built:
            cx, cy, cw, ch = self.content_rect(0, 0, width, height)  # type: ignore[attr-defined]
            self._built.layout(cw, ch)
            self._built.set_layout_rect(cx, cy, cw, ch)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        if self._built:
            self._pass_paint_hints(self._built)  # type: ignore[attr-defined]
            self._built.paint(canvas, *self.content_rect(x, y, width, height))  # type: ignore[attr-defined]
        else:
            super().paint(canvas, x, y, width, height)  # type: ignore

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        # The built subtree paints in this widget's place, so its overflow is
        # this widget's overflow.
        if self._built:
            return self._built.paint_outsets()
        return super().paint_outsets()  # type: ignore

    def _hit_test_built(self, x: int, y: int):
        """Descend into the built subtree, in its own (content rect) coordinates."""
        built = self._built
        if not built:
            return None
        if self._layout_pending and self._laid_out_size is None:  # type: ignore[attr-defined]
            return None
        rect = built.layout_rect
        if rect and rect[2] > 0 and rect[3] > 0:
            rx, ry, rw, rh = rect
            if not (rx <= x < rx + rw and ry <= y < ry + rh):
                return None
            return built.hit_test(x - rx, y - ry)
        return built.hit_test(x, y)

    def hit_test(self, x: int, y: int):
        hit = self._hit_test_built(x, y)
        if hit:
            return hit
        return super().hit_test(x, y)  # type: ignore

    def _hit_test_children(self, x: int, y: int):
        # The built subtree *is* this widget's C axis. Without this, a wrapper
        # that governs the S axis itself and descends only into ``children``
        # (``HitParticipationBox``) would never see the content of a widget
        # with a ``build()``.
        hit = self._hit_test_built(x, y)
        if hit:
            return hit
        return super()._hit_test_children(x, y)  # type: ignore

    async def handle_back_event(self) -> bool:
        if self._built is not None:
            handler = getattr(self._built, "handle_back_event", None)
            if callable(handler):
                built = self._built
                try:
                    result = handler()
                    if inspect.isawaitable(result):
                        return bool(await result)
                    return bool(result)
                except Exception as exc:
                    # Fail open to avoid trapping navigation.
                    _contain_failure(exc, built, "handle_back_event")
                    return True
        return True

    def _measure_built(self, built: "Widget", max_width: Optional[int], max_height: Optional[int]) -> Tuple[int, int]:
        l, t, r, b = self.padding  # type: ignore[attr-defined]
        inner_w = None if max_width is None else max(0, int(max_width) - l - r)
        inner_h = None if max_height is None else max(0, int(max_height) - t - b)
        w, h = measure_preferred_size(built, max_width=inner_w, max_height=inner_h)
        return (int(w) + l + r, int(h) + t + b)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """The size the host wants: its built subtree's, plus its padding.

        A host that holds a subtree measures it. A host mounted with an app
        never calls ``build()`` here. An unmounted host that holds none calls
        ``build()`` at each call and does not keep the result. The host keeps
        only that build's scopes.

        Args:
            max_width: The widest the parent allocates, or ``None`` for no bound.
            max_height: The tallest the parent allocates, or ``None`` for no bound.

        Returns:
            The preferred ``(width, height)``.
        """
        if self._built:
            return self._measure_built(self._built, max_width, max_height)

        # Measuring must be side-effect-free. When mounted, the live
        # subtree already exists — either as ``_built`` (handled above) or, for
        # widgets whose ``build()`` returns ``self`` (e.g. Card), as mounted
        # children. Measure those directly; never call ``build()`` here, since
        # rebuilding a scoped fragment would unmount the subtree and cancel an
        # in-progress pointer gesture.
        if getattr(self, "_app", None) is not None:
            return super().preferred_size(max_width=max_width, max_height=max_height)  # type: ignore

        # Unmounted composables still need intrinsic sizing (e.g. App auto window
        # sizing before mount). There is no live subtree to harm, so evaluate
        # build once and measure the returned subtree directly.
        try:
            built = self.evaluate_build()
        except NotImplementedError:
            return super().preferred_size(max_width=max_width, max_height=max_height)  # type: ignore
        except Exception:
            exception_once_per_exc(
                _logger,
                f"widget_builder_preferred_size_build_exc:{type(self).__name__}",
                "Building an unmounted host to measure it raised (widget=%s)",
                type(self).__name__,
            )
            return super().preferred_size(max_width=max_width, max_height=max_height)  # type: ignore

        if built is not None and built is not self:
            self._adopt_built(built)
            return self._measure_built(built, max_width, max_height)

        return super().preferred_size(max_width=max_width, max_height=max_height)  # type: ignore

    def rebuild(self) -> None:
        """Call ``build()`` again and hold the result in place of the old subtree.

        The old subtree is unmounted and discarded with its scopes. On a
        mounted host the new subtree mounts at once. An unmounted host holds
        it, and it is the subtree that mounts with the host. A host whose
        ``build()`` returns the host holds none.
        """
        app = getattr(self, "_app", None)
        try:
            self._unmount_built()
        except Exception:
            exception_once(
                _logger,
                "widget_builder_rebuild_unmount_exc",
                "_unmount_built raised in rebuild",
            )
        built = self.evaluate_build()
        if built is None:
            # build() failed, and evaluate_build reported it: the host holds no subtree.
            pass
        elif built is self:
            # A host that decorates itself and returns itself (Card) has no
            # separate subtree to hold. Storing it as ``_built`` would make
            # layout, paint and hit-testing recurse into this same widget
            # forever -- the same reason :meth:`on_mount` skips it.
            pass
        elif app is None:
            # Not mounted, so there is nothing to mount the subtree against --
            # but it still needs its upward link, or measuring it would resolve
            # ancestors from a detached widget. See :meth:`_adopt_built`.
            self._adopt_built(built)
            self._built = built
        else:
            self._mount_built(built)

        # Request layout update since content changed
        marker = getattr(self, "mark_needs_layout", None)
        if callable(marker):
            marker()

    # --- Scope helpers ----------------------------------------------------
    def render_scope(self, name: str, factory: Callable[[], "Widget"]) -> "Widget":
        """Render ``factory`` inside a named scope that rebuilds on its own.

        A re-entry of the host's ``build()`` keeps the subtree of a scope that
        nothing invalidated. The scope rebuilds when ``invalidate_scope_id``
        names it. A State the host follows rebuilds it too, given the scope's id
        or a dependency that the widget from ``factory`` declares through
        ``layout_depends_on`` or ``paint_depends_on``. The scope's id is not
        ``name``: enter ``scope(name)`` and render with
        ``render_scope_with_handle`` to hold the id as ``handle.id``.

        A theme read inside ``factory`` rebuilds the scope when the theme
        changes. A State read inside ``factory`` is not tracked: the scope keeps
        the value it read until one of the above rebuilds it.

        Args:
            name: The scope's name, unique within its enclosing scope. A later
                ``build()`` that passes the same name reuses the scope.
            factory: Builds the scope's subtree. Must return a Widget.

        Returns:
            The widget that holds the scope's subtree. Outside ``build()``, the
            result of ``factory()``, with no scope.

        Raises:
            RuntimeError: Called while one of this host's own scope factories
                runs.
        """
        self._reject_nested_scope()
        ctx = self._build_ctx
        if ctx is None:
            return _require_widget_instance(factory())
        manager = ctx.scope(name)
        handle = manager.__enter__()
        try:
            return self.render_scope_with_handle(handle, factory)
        finally:
            manager.__exit__(None, None, None)

    def render_scope_with_handle(self, handle: ScopeHandle, factory: Callable[[], "Widget"]) -> "Widget":
        """Render ``factory`` inside the scope ``handle`` names, as :meth:`render_scope` does.

        Args:
            handle: The handle :meth:`scope` yields.
            factory: Builds the scope's subtree. Must return a Widget.

        Returns:
            The widget that holds the scope's subtree.

        Raises:
            RuntimeError: Called while one of this host's own scope factories
                runs.
        """
        self._reject_nested_scope()
        scope = handle.scope
        scope_id = handle.id
        return self._render_scope_entry(scope_id, scope, factory)

    def _reject_nested_scope(self) -> None:
        # A nested scope is not rendered when a re-entry of build() reuses the
        # outer one, so the prune that follows would unmount it while it is live.
        if self._running_scope_factories:
            raise RuntimeError(
                f"A scope of {type(self).__name__} was rendered inside one of its own scope factories. "
                "Build the inner part as its own widget, or render it as a separate scope from build()."
            )

    def _render_scope_entry(
        self,
        scope_id: str,
        scope: RecomposeScope,
        factory: Callable[[], "Widget"],
    ) -> "Widget":
        normalized_factory = _normalize_scope_factory(factory, self)
        self._register_scope(scope)
        self._active_scope_ids.add(scope_id)
        fragment = self._scope_nodes.get(scope_id)
        ScopedFragment = _get_scoped_fragment_class()
        if fragment is None:
            fragment = ScopedFragment(scope_id=scope_id, factory=normalized_factory)
            self._scope_nodes[scope_id] = fragment
            needs_build = True
        else:
            # Always refresh the stored factory so a later invalidation rebuilds
            # against current host state, even when we skip rebuilding now.
            fragment.update_factory(normalized_factory)
            # Idempotent recomposition: rebuild only when the scope
            # was explicitly invalidated or has no built subtree yet. Re-entering
            # build() (e.g. on every measure) must not tear down the live subtree.
            needs_build = scope_id in self._dirty_scopes or fragment.built_child is None

        if needs_build:
            try:
                fragment.rebuild()
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_scope_fragment_rebuild_exc",
                    "Scoped fragment rebuild raised",
                )
            self._dirty_scopes.discard(scope_id)
        self._capture_scope_metadata(scope_id, factory, fragment)
        return fragment

    def scope(self, name: str) -> _ScopeContextManager:
        """Enter the scope ``name`` for a ``with`` block inside ``build()``.

        The block yields a handle whose ``id`` is the scope's id.

        Args:
            name: The scope's name, unique within its enclosing scope.

        Returns:
            A context manager that yields the scope's handle.

        Raises:
            RuntimeError: Called outside ``build()``, or while one of this
                host's own scope factories runs.
        """
        self._reject_nested_scope()
        if self._build_ctx is None:
            raise RuntimeError("scope() is only available during build().")
        return self._build_ctx.scope(name)

    def _register_scope(self, scope: RecomposeScope) -> None:
        self._scope_registry[scope.identifier] = scope

    def _prune_unused_scopes(self) -> None:
        if not self._scope_nodes:
            return
        active: Set[str] = getattr(self, "_active_scope_ids", set())
        stale = [scope_id for scope_id in self._scope_nodes.keys() if scope_id not in active]
        for scope_id in stale:
            fragment = self._scope_nodes.pop(scope_id)
            self._dirty_scopes.discard(scope_id)
            try:
                fragment.unmount()
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_prune_scope_fragment_unmount_exc",
                    "Scoped fragment unmount raised during pruning",
                )
            self._remove_scope_metadata(scope_id)

    def _invalidate_scope(self, scope: RecomposeScope) -> None:
        self._register_scope(scope)
        if self._schedule_scope_recomposition(scope.identifier):
            return
        self._invalidate_contained()

    def _invalidate_contained(self) -> None:
        invalidate = getattr(self, "invalidate", None)
        if callable(invalidate):
            try:
                invalidate()
            except Exception as exc:
                _contain_failure(exc, self, "invalidate() for a scope")

    def invalidate_scope_id(self, scope_id: str) -> None:
        """Rebuild the scope ``scope_id`` names at the start of the next frame.

        On a host with no app, the scope rebuilds at once. An id that names no
        scope of this host invalidates the host alone.

        Args:
            scope_id: The scope's id, as ``handle.id`` gives it.
        """
        if self._schedule_scope_recomposition(scope_id):
            return
        self._invalidate_contained()

    def _handle_scope_invalidation(self, scope_id: str) -> bool:
        return self._schedule_scope_recomposition(scope_id)

    def _schedule_scope_recomposition(self, scope_id: str) -> bool:
        if scope_id not in self._scope_nodes:
            return False
        # Single funnel for every scope invalidation: mark the scope dirty so the
        # next render (in-line or via _perform_scope_rebuild) rebuilds it.
        self._dirty_scopes.add(scope_id)
        first_insert = _queue_scope_recomposition(self, scope_id)
        if first_insert:
            self._invalidate_contained()
        if getattr(self, "_app", None) is None:
            from .frame_start import run_frame_queues  # frame_start imports this module

            run_frame_queues(widget=self)
        return True

    def _process_scope_recompositions(self, scope_ids: Set[str]) -> None:
        if not scope_ids:
            return
        for scope_id in list(scope_ids):
            try:
                self._perform_scope_rebuild(scope_id)
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_process_scope_rebuild_exc",
                    "_perform_scope_rebuild raised",
                )

    def _perform_scope_rebuild(self, scope_id: str) -> bool:
        fragment = self._scope_nodes.get(scope_id)
        if fragment is None:
            return False
        try:
            fragment.rebuild()
        except Exception:
            exception_once(
                _logger,
                "widget_builder_perform_scope_rebuild_exc",
                "Scoped fragment rebuild raised in _perform_scope_rebuild",
            )
            return False
        self._dirty_scopes.discard(scope_id)
        factory: Optional[Callable[[], "Widget"]]
        metadata = self._scope_metadata.get(scope_id)
        if metadata is not None:
            factory = metadata.factory
        else:
            factory = getattr(fragment, "_factory", None)
        if callable(factory):
            self._capture_scope_metadata(scope_id, factory, fragment)
        return True

    def get_scope_metadata(self, scope_id: str) -> Optional[ScopeMetadata]:
        return self._scope_metadata.get(scope_id)

    def _lookup_scope_ids_for_dependency(self, dependency: str) -> Tuple[str, ...]:
        scopes = self._dependency_scope_index.get(dependency)
        if not scopes:
            return tuple()
        return tuple(scopes)

    def _handle_scope_dependency(self, dependency: str) -> bool:
        scope_ids = self._lookup_scope_ids_for_dependency(dependency)
        if not scope_ids:
            return False
        handled = False
        for scope_id in scope_ids:
            try:
                scheduled = self._schedule_scope_recomposition(scope_id)
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_handle_scope_dependency_exc",
                    "Scheduling scope recomposition raised (dependency=%s)",
                    dependency,
                )
                scheduled = False
            if scheduled:
                handled = True
        return handled

    def _capture_scope_metadata(
        self,
        scope_id: str,
        factory: Callable[[], "Widget"],
        fragment: "Widget",
    ) -> None:
        child = None
        getter = getattr(fragment, "_current_child", None)
        if callable(getter):
            try:
                child = getter()
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_capture_child_exc",
                    "Failed to read _current_child from fragment (fragment=%s)",
                    type(fragment).__name__,
                )
                child = None
        layout_deps: Tuple[str, ...] = ()
        paint_deps: Tuple[str, ...] = ()
        if child is not None:
            child_type = type(child)
            try:
                layout_deps = tuple(getattr(child_type, "_layout_dependencies", tuple()))
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_layout_deps_exc",
                    "Failed to read _layout_dependencies (child_type=%s)",
                    child_type.__name__,
                )
                layout_deps = ()
            try:
                paint_deps = tuple(getattr(child_type, "_paint_dependencies", tuple()))
            except Exception:
                exception_once(
                    _logger,
                    "widget_builder_paint_deps_exc",
                    "Failed to read _paint_dependencies (child_type=%s)",
                    child_type.__name__,
                )
                paint_deps = ()
        self._clear_dependency_index(scope_id)
        metadata = ScopeMetadata(
            scope_id=scope_id,
            factory=factory,
            _child_ref=weakref.ref(child) if child is not None else None,
            layout_dependencies=layout_deps,
            paint_dependencies=paint_deps,
        )
        self._scope_metadata[scope_id] = metadata
        self._index_scope_dependencies(scope_id, layout_deps, paint_deps)

    def _remove_scope_metadata(self, scope_id: str) -> None:
        metadata = self._scope_metadata.pop(scope_id, None)
        if metadata is None:
            return
        self._clear_dependency_index(scope_id, metadata)

    def _index_scope_dependencies(
        self,
        scope_id: str,
        layout_deps: Tuple[str, ...],
        paint_deps: Tuple[str, ...],
    ) -> None:
        for name in itertools.chain(layout_deps, paint_deps):
            key = str(name).strip()
            if not key:
                continue
            scopes = self._dependency_scope_index.setdefault(key, set())
            scopes.add(scope_id)

    def _clear_dependency_index(
        self,
        scope_id: str,
        metadata: Optional[ScopeMetadata] = None,
    ) -> None:
        data = metadata or self._scope_metadata.get(scope_id)
        if data is None:
            return
        dep_names = set(data.layout_dependencies) | set(data.paint_dependencies)
        for name in dep_names:
            scopes = self._dependency_scope_index.get(name)
            if scopes is None:
                continue
            scopes.discard(scope_id)
            if not scopes:
                self._dependency_scope_index.pop(name, None)
