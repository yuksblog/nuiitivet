"""The MaterialOverlay shortcuts take show()'s placement and motion, defaulting to MD3."""

from __future__ import annotations

import inspect
import pickle
from dataclasses import dataclass
from typing import Any, Callable

import pytest

from nuiitivet.dev.overlay_snapshot import restore_overlay, snapshot_overlay
from nuiitivet.layout.container import Container
from nuiitivet.material.overlay import MaterialOverlay, MaterialOverlayProxy
from nuiitivet.material.protocols import MaterialOverlayProtocol
from nuiitivet.material.sheet import BottomSheet, SideSheet
from nuiitivet.material.text import Text
from nuiitivet.material.transition_spec import MaterialTransitions, MaterialTransitionSpec
from nuiitivet.material.transitions import FadeIn, FadeOut
from nuiitivet.material.window import MaterialWindow
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.overlay.protocols import OverlayProtocol
from nuiitivet.overlay.result import OverlayDismissReason
from nuiitivet.overlay.proxy import OverlayProxy
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness
from nuiitivet.transition.spec import EmptyTransitionSpec, Transitions
from nuiitivet.widgeting.widget import ComposableWidget, Widget

FADE = MaterialTransitions.dialog(enter=FadeIn(), exit_=FadeOut())
TOP = OverlayPosition.aligned("top-center", offset=(0.0, 24.0))


@dataclass(frozen=True)
class _EditorIntent:
    title: str


@dataclass(frozen=True)
class _SettingsIntent:
    title: str


@dataclass(frozen=True)
class _OptionsIntent:
    title: str


class _SpyOverlay(MaterialOverlay):
    """Records the keyword arguments of every show() call."""

    def __init__(self) -> None:
        super().__init__(
            intents={
                _EditorIntent: lambda i: Text(i.title),
                _SettingsIntent: lambda i: SideSheet(Text("body"), headline=i.title),
                _OptionsIntent: lambda i: BottomSheet(Text("body"), headline=i.title),
            }
        )
        self.shows: list[dict[str, Any]] = []

    def show(self, content: Widget, **kwargs: Any) -> Any:
        self.shows.append(kwargs)
        return super().show(content, **kwargs)


def _window() -> Window:
    app = App(MaterialWindow(content=Container, overlay=_SpyOverlay))
    app._build_windows()
    return app._main_window


def _spy(window: Window) -> _SpyOverlay:
    overlay = window.overlay
    assert isinstance(overlay, _SpyOverlay)
    return overlay


def _reload(window: Window) -> int:
    content = window._rebuild_content_root()
    records = snapshot_overlay(window)
    window._commit_content_root(content)
    return restore_overlay(window, records)


# --- Defaults: a call without the new arguments behaves as before ------------


def test_dialog_defaults_to_the_md3_scrim_place_and_transition() -> None:
    overlay = _SpyOverlay()

    overlay.dialog(Text("x"))

    shown = overlay.shows[-1]
    assert shown["backdrop"] is True
    assert shown["position"] is None
    assert isinstance(shown["transition"], MaterialTransitionSpec)
    assert shown["transition"].barrier_mode == "fade"


def test_snackbar_defaults_to_the_md3_place_above_the_obstacles() -> None:
    overlay = _SpyOverlay()

    overlay.snackbar("Saved")

    position = overlay.shows[-1]["position"]
    assert (position.alignment_key, position.offset, position.avoid_obstacles) == (
        "bottom-center",
        (0.0, -24.0),
        True,
    )
    assert isinstance(overlay.shows[-1]["transition"], MaterialTransitionSpec)


def test_loading_defaults_to_a_centred_passthrough_indicator_with_no_transition() -> None:
    overlay = _SpyOverlay()

    overlay.loading()

    shown = overlay.shows[-1]
    assert (shown["passthrough"], shown["backdrop"], shown["transition"]) == (True, False, None)
    assert shown["position"].alignment_key == "center"


def test_a_back_action_dismisses_dialogs_and_sheets_but_no_snackbar_or_indicator_by_default() -> None:
    overlay = _SpyOverlay()

    overlay.dialog(Text("x"))
    overlay.side_sheet(SideSheet(Text("x"), headline="Sheet"))
    overlay.bottom_sheet(BottomSheet(Text("x"), headline="Sheet"))
    overlay.snackbar("Saved")
    overlay.loading()
    overlay.loading(passthrough=False)
    with overlay.while_loading():
        pass

    assert [shown["dismiss_on_back"] for shown in overlay.shows] == [True, True, True, False, False, False, False]


def test_sheets_default_to_a_scrim_and_their_md3_transition() -> None:
    overlay = _SpyOverlay()

    overlay.side_sheet(SideSheet(Text("x"), headline="Sheet"))
    overlay.bottom_sheet(BottomSheet(Text("x"), headline="Sheet"))

    for shown in overlay.shows:
        assert shown["backdrop"] is True
        assert isinstance(shown["transition"], MaterialTransitionSpec)


# --- Each shortcut forwards what it is given ----------------------------------


def _calls() -> list[tuple[str, Callable[[MaterialOverlay], Any], dict[str, Any]]]:
    return [
        (
            "dialog",
            lambda o: o.dialog(Text("x"), dismiss_on_back=False, backdrop=False, position=TOP, transition=FADE),
            {"dismiss_on_back": False, "backdrop": False, "position": TOP, "transition": FADE},
        ),
        (
            "snackbar",
            lambda o: o.snackbar("Saved", position=TOP, transition=FADE),
            {"position": TOP, "transition": FADE},
        ),
        (
            "loading",
            lambda o: o.loading(
                passthrough=False, dismiss_on_back=True, backdrop=True, position=TOP, transition=FADE
            ),
            {"passthrough": False, "dismiss_on_back": True, "backdrop": True, "position": TOP, "transition": FADE},
        ),
        (
            "side_sheet",
            lambda o: o.side_sheet(
                SideSheet(Text("x"), headline="Sheet"), dismiss_on_back=False, backdrop=False, transition=FADE
            ),
            {"dismiss_on_back": False, "backdrop": False, "transition": FADE},
        ),
        (
            "bottom_sheet",
            lambda o: o.bottom_sheet(
                BottomSheet(Text("x"), headline="Sheet"), dismiss_on_back=False, backdrop=False, transition=FADE
            ),
            {"dismiss_on_back": False, "backdrop": False, "transition": FADE},
        ),
    ]


@pytest.mark.parametrize("name,call,expected", _calls(), ids=[n for n, _, _ in _calls()])
def test_a_shortcut_shows_with_the_arguments_given(
    name: str, call: Callable[[MaterialOverlay], Any], expected: dict[str, Any]
) -> None:
    overlay = _SpyOverlay()

    call(overlay)

    shown = overlay.shows[-1]
    assert {key: shown[key] for key in expected} == expected


def test_while_loading_shows_the_indicator_with_the_arguments_given() -> None:
    overlay = _SpyOverlay()

    with overlay.while_loading(passthrough=False, backdrop=True, position=TOP, transition=FADE):
        shown = overlay.shows[-1]
        assert overlay.has_entries()

    assert (shown["passthrough"], shown["backdrop"], shown["position"], shown["transition"]) == (
        False,
        True,
        TOP,
        FADE,
    )


def test_an_empty_transition_switches_the_md3_one_off() -> None:
    overlay = _SpyOverlay()

    overlay.dialog(Text("x"), transition=Transitions.empty())

    layer = next(iter(overlay._entry_to_layer.values()))
    assert isinstance(layer.transition_spec, EmptyTransitionSpec)


# --- A hot reload shows an intent entry again with the same arguments ----------


def test_an_intent_dialog_keeps_its_transition_scrim_and_place_across_a_reload() -> None:
    window = _window()
    handle = _spy(window).dialog(_EditorIntent("Edit"), backdrop=False, position=TOP, transition=FADE)

    assert _reload(window) == 1

    shown = _spy(window).shows[-1]
    assert (shown["backdrop"], shown["position"], shown["transition"]) == (False, TOP, FADE)
    assert not handle.done()


def test_an_intent_dialog_shown_with_defaults_keeps_the_md3_ones_across_a_reload() -> None:
    window = _window()
    _spy(window).dialog(_EditorIntent("Edit"))

    assert _reload(window) == 1

    shown = _spy(window).shows[-1]
    assert shown["backdrop"] is True
    assert isinstance(shown["transition"], MaterialTransitionSpec)


@pytest.mark.parametrize(
    "show",
    [
        lambda o: o.side_sheet(_SettingsIntent("Settings"), side="left", backdrop=False, transition=FADE),
        lambda o: o.bottom_sheet(_OptionsIntent("Options"), backdrop=False, transition=FADE),
    ],
    ids=["side_sheet", "bottom_sheet"],
)
def test_an_intent_sheet_keeps_its_transition_and_scrim_across_a_reload(
    show: Callable[[MaterialOverlay], Any],
) -> None:
    window = _window()
    show(_spy(window))

    assert _reload(window) == 1

    shown = _spy(window).shows[-1]
    assert (shown["backdrop"], shown["transition"]) == (False, FADE)


@pytest.mark.parametrize(
    "show",
    [
        lambda o: o.dialog(_EditorIntent("Edit"), dismiss_on_back=False),
        lambda o: o.side_sheet(_SettingsIntent("Settings"), dismiss_on_back=False),
        lambda o: o.bottom_sheet(_OptionsIntent("Options"), dismiss_on_back=False),
    ],
    ids=["dialog", "side_sheet", "bottom_sheet"],
)
def test_an_intent_entry_keeps_ignoring_a_back_action_across_a_reload(
    show: Callable[[MaterialOverlay], Any],
) -> None:
    window = _window()
    show(_spy(window))

    assert _reload(window) == 1

    assert _spy(window).shows[-1]["dismiss_on_back"] is False


def test_an_intent_dialog_anchored_to_a_widget_closes_on_a_reload() -> None:
    window = _window()
    handle = _spy(window).dialog(
        _EditorIntent("Edit"),
        position=OverlayPosition.anchored(lambda: (10.0, 10.0, 40.0, 20.0)),
    )

    assert _reload(window) == 0

    assert _spy(window).open_entries == ()
    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_the_recorded_replay_pickles_with_its_arguments() -> None:
    """A restart writes the replay into its snapshot."""
    overlay = _SpyOverlay()
    overlay.dialog(_EditorIntent("Edit"), backdrop=False, position=TOP, transition=FADE)
    (record,) = overlay._intent_records()

    replay = pickle.loads(pickle.dumps(record.replay))
    other = _SpyOverlay()
    replay(other, record.intent)

    shown = other.shows[-1]
    assert shown["backdrop"] is False
    assert shown["position"].alignment_key == "top-center"
    assert isinstance(shown["transition"], MaterialTransitionSpec)


# --- The proxy and the protocol take the same parameters -----------------------

_SHORTCUTS = ["dialog", "snackbar", "loading", "while_loading", "side_sheet", "bottom_sheet"]


def _parameters(owner: type, name: str) -> list[tuple[str, Any, Any, Any]]:
    signature = inspect.signature(getattr(owner, name))
    return [(p.name, p.kind, p.default, p.annotation) for p in signature.parameters.values()]


@pytest.mark.parametrize("name", _SHORTCUTS)
def test_the_material_proxy_and_protocol_match_each_shortcut(name: str) -> None:
    expected = _parameters(MaterialOverlay, name)

    assert _parameters(MaterialOverlayProxy, name) == expected
    assert _parameters(MaterialOverlayProtocol, name) == expected


def test_the_core_proxy_and_protocol_match_show() -> None:
    expected = _parameters(Overlay, "show")

    assert _parameters(OverlayProxy, "show") == expected
    assert _parameters(OverlayProtocol, "show") == expected


class _Screen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.overlay = MaterialOverlay.proxy(self)

    def build(self) -> Widget:
        return Container(width="wt", height="wt")


def test_the_proxy_forwards_the_arguments_to_the_overlay() -> None:
    screen = _Screen()
    with AppHarness(screen, size=(400, 300)) as app:
        handle = screen.overlay.dialog(Text("x"), backdrop=False, transition=FADE)
        app.settle()

        layer = next(iter(MaterialOverlay.of(screen)._entry_to_layer.values()))
        assert layer.transition_spec is FADE
        handle.close(None)
