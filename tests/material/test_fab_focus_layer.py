"""A FAB layers and raises its container for focus only while its focus ring shows."""

from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Fab
from nuiitivet.material.styles.fab_style import FabStyle
from nuiitivet.material.theme.elevation import elevation_shadows
from nuiitivet.testing import AppHarness
from nuiitivet.widgets.interaction import FocusNode, FocusSource

# Resting at level 0 and focused at level 3, as a FAB menu row is.
_STYLE = FabStyle.primary().copy_with(elevation=0, focused_elevation=3)


def _focus(fab: Fab, source: FocusSource) -> None:
    node = fab.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus(source)


def test_a_fab_clicked_with_the_mouse_shows_no_focus_layer() -> None:
    fab = Fab(icon="add", style=_STYLE, on_click=lambda: None, key="fab")

    with AppHarness(Column(children=[fab], padding=100), size=(400, 400)) as app:
        app.click(key="fab")
        app.hover(x=1, y=1)

        assert fab.state.focused
        assert not fab.state.hovered
        assert fab._get_state_layer_target_opacity() == 0.0
        fab._sync_state_tokens()
        assert fab.shadows == elevation_shadows(0)


def test_a_fab_focused_by_the_keyboard_shows_the_focus_layer_and_elevation() -> None:
    fab = Fab(icon="add", style=_STYLE)

    _focus(fab, FocusSource.KEYBOARD)
    fab._sync_state_tokens()

    assert abs(fab._get_state_layer_target_opacity() - 0.1) < 1e-6
    assert fab.shadows == elevation_shadows(3)


def test_a_fab_focused_by_the_pointer_keeps_its_resting_elevation() -> None:
    fab = Fab(icon="add", style=_STYLE)

    _focus(fab, FocusSource.POINTER)
    fab._sync_state_tokens()

    assert fab._get_state_layer_target_opacity() == 0.0
    assert fab.shadows == elevation_shadows(0)
