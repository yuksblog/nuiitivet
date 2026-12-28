"""Tests for DatePicker widgets."""

import calendar
import locale
from contextlib import contextmanager
from datetime import date
from typing import Any, Callable

import pytest

from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.date_picker import (
    DatePicker,
    DockedDatePicker,
    ModalDateInput,
    ModalDatePicker,
    ModalDateRangePicker,
    _CalendarGrid,
    _DayCell,
    _MenuListItem,
    _MonthList,
    _MonthYearHeader,
    _fill_six_weeks,
    _prev_month,
    _next_month,
)
from nuiitivet.material.calendar_labels import CalendarLabels, DEFAULT_CALENDAR_LABELS
from nuiitivet.material.date_format import DateFormat, is_date
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.styles.date_picker_style import (
    CalendarStyle,
    DatePickerStyle,
    DockedDatePickerStyle,
    ModalDatePickerStyle,
    ModalDateRangePickerStyle,
    ModalDateInputStyle,
)
from nuiitivet.layout.column import Column
from nuiitivet.modifiers.popup import PopupBox
from nuiitivet.observable import State
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import mount
from nuiitivet.widgeting.shown import flush_shown_changes
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.text import TextBase

# ---------------------------------------------------------------------------
# DatePickerStyle
# ---------------------------------------------------------------------------


def test_date_picker_style_defaults():
    """DatePickerStyle has correct MD3 calendar token values."""
    style = DatePickerStyle()
    assert style.corner_radius == 16.0
    assert style.container_width == 360.0
    assert style.container_height == 460.0  # Measurement image value; token 456dp is a spec bug
    assert style.date_cell_size == 40  # Selection circle size; touch target is 40+4+4=48dp with gaps
    assert style.date_cell_radius == 20.0
    assert style.header_height == 64.0
    assert style.elevation == 3
    # Inline-only selection-view token.
    assert style.menu_list_item_height == 48.0


def test_calendar_style_is_the_shared_base():
    """The calendar-based picker styles all derive from CalendarStyle."""
    assert issubclass(DatePickerStyle, CalendarStyle)
    assert issubclass(ModalDatePickerStyle, CalendarStyle)
    assert issubclass(ModalDateRangePickerStyle, CalendarStyle)


def test_calendar_style_is_not_exported():
    """CalendarStyle stays out of the material namespace; only concrete styles are public."""
    import nuiitivet.material as material

    assert "CalendarStyle" not in material.__all__


def test_docked_date_picker_style_composes_a_calendar():
    """DockedDatePickerStyle composes a DatePickerStyle rather than inheriting one."""
    style = DockedDatePickerStyle()
    assert isinstance(style.calendar, DatePickerStyle)
    assert not isinstance(style, CalendarStyle)
    # Text-field / dropdown tokens live beside the calendar, not flattened onto it.
    assert style.field_width == 360.0
    assert style.dropdown_gap == 4.0
    assert not hasattr(style, "date_cell_size")


def test_docked_date_picker_style_copy_with_replaces_calendar():
    """The composed calendar can be swapped without touching the field tokens."""
    calendar = DatePickerStyle().copy_with(corner_radius=8.0)
    style = DockedDatePickerStyle().copy_with(calendar=calendar)
    assert style.calendar.corner_radius == 8.0
    assert style.field_width == 360.0


def test_modal_date_picker_style_defaults():
    """ModalDatePickerStyle has correct MD3 modal token values."""
    style = ModalDatePickerStyle()
    assert style.corner_radius == 28.0
    assert style.container_width == 360.0
    assert style.container_height == 524.0
    assert style.date_cell_size == 40
    assert style.date_cell_radius == 20.0
    assert style.header_height == 120.0
    # Modal-only year-chip token.
    assert style.year_chip_width == 72.0


def test_modal_date_range_picker_style_defaults():
    """ModalDateRangePickerStyle extends the modal style with range-header tokens."""
    style = ModalDateRangePickerStyle()
    # Inherited modal tokens.
    assert style.corner_radius == 28.0
    assert style.year_chip_width == 72.0
    # Range-only header tokens.
    assert style.range_header_height == 128.0
    assert style.range_headline_font_size == 22.0


def test_modal_date_input_style_defaults():
    """ModalDateInputStyle has correct MD3 modal input token values."""
    style = ModalDateInputStyle()
    assert style.corner_radius == 28.0
    assert style.container_width == 328.0
    assert style.container_height == 512.0
    # Independent of the calendar pickers: carries no calendar tokens.
    assert not hasattr(style, "date_cell_size")


def test_date_picker_style_copy_with():
    """copy_with() creates a modified copy of the same subclass type."""
    base = DatePickerStyle()
    modified = base.copy_with(corner_radius=8.0, date_font_size=12)
    assert isinstance(modified, DatePickerStyle)
    assert modified.corner_radius == 8.0
    assert modified.date_font_size == 12
    # Unmodified fields are preserved
    assert modified.container_width == base.container_width
    assert modified.elevation == base.elevation


# ---------------------------------------------------------------------------
# Month navigation helpers
# ---------------------------------------------------------------------------


def test_prev_month_normal():
    """_prev_month decrements month."""
    assert _prev_month(2026, 6) == (2026, 5)


def test_prev_month_year_boundary():
    """_prev_month wraps from January to December of prior year."""
    assert _prev_month(2026, 1) == (2025, 12)


def test_next_month_normal():
    """_next_month increments month."""
    assert _next_month(2026, 6) == (2026, 7)


def test_next_month_year_boundary():
    """_next_month wraps from December to January of next year."""
    assert _next_month(2026, 12) == (2027, 1)


# ---------------------------------------------------------------------------
# DatePicker (inline calendar)
# ---------------------------------------------------------------------------


def test_date_picker_init():
    """DatePicker can be constructed with a State."""
    obs: State[date | None] = State(None)
    picker = DatePicker(obs)
    assert picker is not None


def test_date_picker_view_follows_value():
    """DatePicker initialises view month from the State value."""
    initial = date(2025, 3, 15)
    obs: State[date | None] = State(initial)
    picker = DatePicker(obs)
    assert picker._view_year == 2025
    assert picker._view_month == 3


def test_date_picker_view_defaults_to_today_when_no_value():
    """DatePicker uses today's month when value is None."""
    today = date.today()
    obs: State[date | None] = State(None)
    picker = DatePicker(obs)
    assert picker._view_year == today.year
    assert picker._view_month == today.month


def test_date_picker_month_navigation():
    """_go_prev_month and _go_next_month update view state."""
    obs: State[date | None] = State(date(2026, 6, 1))
    picker = DatePicker(obs)

    picker._go_prev_month()
    assert picker._view_month == 5
    assert picker._view_year == 2026

    picker._go_next_month()
    picker._go_next_month()
    assert picker._view_month == 7
    assert picker._view_year == 2026


def test_date_picker_month_navigation_year_boundary():
    """Month navigation wraps correctly across year boundaries."""
    obs: State[date | None] = State(date(2026, 1, 1))
    picker = DatePicker(obs)
    picker._go_prev_month()
    assert picker._view_year == 2025
    assert picker._view_month == 12


def test_date_picker_on_day_tap_updates_state():
    """Tapping a day updates the State and calls on_change."""
    obs: State[date | None] = State(None)
    changed: list[date | None] = []
    picker = DatePicker(obs, on_change=changed.append)

    picker._on_day_tap(date(2026, 6, 10))
    assert obs.value == date(2026, 6, 10)
    assert changed == [date(2026, 6, 10)]


def test_date_picker_show_month_moves_view_without_changing_value():
    """show_month() retargets the calendar and leaves the selection alone."""
    obs: State[date | None] = State(date(2026, 6, 10))
    picker = DatePicker(obs)
    picker._view_mode = "year"

    picker.show_month(2030, 11)

    assert (picker._view_year, picker._view_month) == (2030, 11)
    assert picker._view_mode == "calendar"
    assert obs.value == date(2026, 6, 10)


def test_date_picker_ok_is_inert_without_on_confirm():
    """Standalone there is nothing to confirm to, so OK leaves the value alone."""
    obs: State[date | None] = State(date(2026, 6, 10))
    picker = DatePicker(obs)

    picker._on_ok()

    assert obs.value == date(2026, 6, 10)


def test_date_picker_ok_invokes_on_confirm_with_the_selected_date():
    """An embedder takes over OK via on_confirm."""
    obs: State[date | None] = State(date(2026, 6, 10))
    confirmed: list[date | None] = []
    picker = DatePicker(obs, on_confirm=confirmed.append)

    picker._on_ok()

    assert confirmed == [date(2026, 6, 10)]


def test_date_picker_cancel_clears_the_value_by_default():
    """Standalone, Cancel means "clear the selection"."""
    obs: State[date | None] = State(date(2026, 6, 10))
    changed: list[date | None] = []
    picker = DatePicker(obs, on_change=changed.append)

    picker._on_cancel()

    assert obs.value is None
    assert changed == [None]


def test_date_picker_on_cancel_replaces_the_clear_behavior():
    """An embedder takes over Cancel; the value is left for it to decide."""
    obs: State[date | None] = State(date(2026, 6, 10))
    cancelled: list[bool] = []
    picker = DatePicker(obs, on_cancel=lambda: cancelled.append(True))

    picker._on_cancel()

    assert cancelled == [True]
    assert obs.value == date(2026, 6, 10)


def test_date_picker_build_returns_box():
    """DatePicker.build() returns a Box."""
    obs: State[date | None] = State(None)
    picker = DatePicker(obs)
    result = picker.build()
    assert isinstance(result, Box)


def test_date_picker_custom_style():
    """DatePicker accepts a custom style."""
    custom = DatePickerStyle().copy_with(corner_radius=8.0)
    obs: State[date | None] = State(None)
    picker = DatePicker(obs, style=custom)
    assert picker.style.corner_radius == 8.0


# ---------------------------------------------------------------------------
# DockedDatePicker (text field + anchored calendar dropdown)
# ---------------------------------------------------------------------------


def test_docked_date_picker_value_is_keyword_only():
    """A positional value argument raises, so pre-rename call sites fail loudly."""
    obs: State[str] = State("")
    with pytest.raises(TypeError):
        DockedDatePicker(obs)  # type: ignore[misc]


def test_docked_date_picker_binds_the_text_state_itself():
    """The State passed in *is* the field's cell; the widget keeps no copy."""
    obs: State[str] = State("06/10/2026")
    picker = DockedDatePicker(value=obs)
    assert picker._text_field._editable._external_str_obs is obs
    assert picker._text_field._editable.value == "06/10/2026"


def test_docked_date_picker_starts_from_whatever_text_it_is_given():
    """Unparseable initial text is displayed as-is, not corrected or flagged."""
    obs: State[str] = State("later")
    picker = DockedDatePicker(value=obs)
    assert picker._text_field._editable.value == "later"
    assert picker._draft_obs.value is None


def test_docked_date_picker_dropdown_starts_closed():
    """The calendar dropdown is closed until the icon button is tapped."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs)
    assert picker._is_open.value is False


def test_docked_date_picker_icon_button_toggles_dropdown():
    """Tapping the trailing calendar icon opens and closes the dropdown."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs)

    picker._toggle_dropdown()
    assert picker._is_open.value is True

    picker._toggle_dropdown()
    assert picker._is_open.value is False


def test_docked_date_picker_day_tap_edits_the_draft_only():
    """A day tap is a selection, not a commit: the text stays put."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker._is_open.value = True

    # Drive the embedded calendar the way a day-cell tap does.
    picker._calendar._on_day_tap(date(2026, 7, 4))

    assert picker._draft_obs.value == date(2026, 7, 4)
    assert obs.value == "06/25/2026"
    assert picker._is_open.value is True


def test_docked_date_picker_ok_writes_the_draft_back_as_text():
    """OK formats the draft into the bound State and closes the dropdown."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 7, 1))
    picker._calendar._on_day_tap(date(2026, 7, 4))

    picker._calendar._on_ok()

    # Two day taps, one commit: intermediate selections never reach the text.
    assert obs.value == "07/04/2026"
    assert picker._is_open.value is False


def test_docked_date_picker_cancel_discards_the_draft():
    """Cancel abandons the selection; the text never saw it."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 7, 4))

    picker._calendar._on_cancel()

    assert obs.value == "06/25/2026"
    assert picker._is_open.value is False


def test_docked_date_picker_cancel_does_not_clear_the_text():
    """Cancel must not fall through to DatePicker's clear-the-value default."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker._is_open.value = True

    picker._calendar._on_cancel()

    assert obs.value == "06/25/2026"


def test_docked_date_picker_dismissing_by_outside_tap_discards_the_draft():
    """An outside tap closes the dropdown without committing the selection."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 7, 4))

    # The popup drives is_open back to False on an outside tap.
    picker._is_open.value = False

    assert obs.value == "06/25/2026"


def test_docked_date_picker_reopening_reseeds_the_draft_from_the_text():
    """A draft abandoned by cancel does not survive into the next open."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)

    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 8, 1))
    picker._calendar._on_cancel()

    picker._is_open.value = True

    assert picker._draft_obs.value == date(2026, 6, 25)


def test_docked_date_picker_opening_moves_the_calendar_to_the_typed_month():
    """The dropdown opens on the month the text reads as."""
    obs: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker._calendar.show_month(2020, 1)

    picker._is_open.value = True

    assert (picker._calendar._view_year, picker._calendar._view_month) == (2026, 6)


def test_docked_date_picker_typing_moves_the_calendar_without_writing_anything():
    """Text drives the calendar one way only; the widget writes to no cell of its own."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)

    obs.value = "03/15/2025"

    assert picker._draft_obs.value == date(2025, 3, 15)
    assert (picker._calendar._view_year, picker._calendar._view_month) == (2025, 3)
    assert obs.value == "03/15/2025"


def test_docked_date_picker_half_typed_text_leaves_the_month_alone():
    """An incomplete date clears the selection but does not move the grid.

    Reformatting or jumping the calendar under a date being typed is what the
    old date-bound binding needed its echo guard for.
    """
    obs: State[str] = State("03/15/2025")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)

    obs.value = "03/1"

    assert picker._draft_obs.value is None
    assert (picker._calendar._view_year, picker._calendar._view_month) == (2025, 3)
    assert obs.value == "03/1"


def test_docked_date_picker_reports_no_errors_of_its_own():
    """Unparseable text is a normal state of a typeable field: not the widget's call."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)

    obs.value = "not a date"

    assert picker._text_field.is_error is False
    assert obs.value == "not a date"


def test_docked_date_picker_takes_supporting_text_and_is_error_from_the_caller():
    """Both are parameters, so the application is their only writer."""
    obs: State[str] = State("")
    err: State[bool] = State(False)
    msg: State[str | None] = State("mm/dd/yyyy")
    picker = DockedDatePicker(value=obs, supporting_text=msg, is_error=err)
    picker.mount(None)

    assert picker._text_field._is_error_source is err
    assert picker._text_field._supporting_text_source is msg


def test_docked_date_picker_accepts_an_is_error_derived_from_the_same_text():
    """The idiom this binding exists for: one cell, error state derived from it."""
    obs: State[str] = State("")
    picker = DockedDatePicker(
        value=obs,
        is_error=obs.map(lambda t: bool(t) and not is_date(t)),
    )
    picker.mount(None)
    assert picker._text_field.is_error is False

    obs.value = "nope"

    assert picker._text_field.is_error is True


def test_docked_date_picker_min_max_scope_the_calendar_only():
    """Bounds constrain what can be picked; typed text is the application's to police."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs, min_date=date(2026, 1, 1), max_date=date(2026, 12, 31))
    picker.mount(None)

    assert picker._calendar._min_date == date(2026, 1, 1)
    assert picker._calendar._max_date == date(2026, 12, 31)

    obs.value = "12/31/2025"

    # Out of range, but typed: kept as text, and not flagged by the widget.
    assert obs.value == "12/31/2025"
    assert picker._text_field.is_error is False


def test_docked_date_picker_reads_the_text_with_the_given_format():
    """A custom format places the calendar, so it agrees with the caller's derivation."""
    obs: State[str] = State("15.03.2025")
    picker = DockedDatePicker(value=obs, date_format=DateFormat("dd.mm.yyyy"))
    picker.mount(None)

    assert picker._draft_obs.value == date(2025, 3, 15)


def test_docked_date_picker_writes_back_in_the_given_format():
    """The calendar emits the caller's pattern, not the default one."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs, date_format=DateFormat("dd.mm.yyyy"))
    picker.mount(None)
    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 7, 4))

    picker._calendar._on_ok()

    assert obs.value == "04.07.2026"


def test_docked_date_picker_round_trips_through_one_format():
    """The two directions cannot disagree, because they come from one object."""
    fmt = DateFormat("yyyy-mm-dd")
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs, date_format=fmt)
    picker.mount(None)
    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 7, 4))
    picker._calendar._on_ok()

    # What the calendar wrote is what the calendar reads back on reopening.
    picker._is_open.value = True
    assert picker._draft_obs.value == date(2026, 7, 4)


def test_docked_date_picker_says_nothing_below_the_field_by_default():
    """The slot belongs to the application's error message, so the widget leaves
    it empty rather than spending it on a format hint."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs, date_format=DateFormat("dd.mm.yyyy"))
    assert picker._text_field.supporting_text is None


def test_docked_date_picker_supporting_text_is_passed_through():
    """Including the format hint, for a caller that wants one there."""
    obs: State[str] = State("")
    fmt = DateFormat("dd.mm.yyyy")
    assert DockedDatePicker(value=obs, supporting_text=str(fmt))._text_field.supporting_text == "dd.mm.yyyy"
    assert DockedDatePicker(value=obs, supporting_text="Arrival")._text_field.supporting_text == "Arrival"


def test_docked_date_picker_read_only_value_is_display_only():
    """With nowhere to write, OK is a no-op -- the same rule TextField applies."""
    source: State[str] = State("06/25/2026")
    picker = DockedDatePicker(value=source.map(lambda t: t))
    picker.mount(None)
    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 7, 4))

    picker._calendar._on_ok()

    assert source.value == "06/25/2026"
    assert picker._is_open.value is False


def test_docked_date_picker_mount_does_not_write_to_the_bound_text():
    """Mounting replays the current value; that is not an edit."""
    obs: State[str] = State("06/10/2026")
    picker = DockedDatePicker(value=obs)

    picker.mount(None)

    assert obs.value == "06/10/2026"


def test_docked_date_picker_follows_text_and_opening_after_a_remount():
    """Mounted, unmounted and mounted again, the calendar still follows the text and reseeds on open."""
    obs: State[str] = State("06/10/2026")
    picker = DockedDatePicker(value=obs)
    picker.mount(None)
    picker.unmount()
    picker.mount(None)

    obs.value = "08/03/2026"
    assert picker._draft_obs.value == date(2026, 8, 3)
    assert (picker._calendar._view_year, picker._calendar._view_month) == (2026, 8)

    picker._is_open.value = True
    picker._calendar._on_day_tap(date(2026, 8, 20))
    picker._calendar._on_cancel()
    picker._is_open.value = True
    assert picker._draft_obs.value == date(2026, 8, 3)


@pytest.fixture
def picker_in_app():
    """Build a ``DockedDatePicker`` inside a real App and return it laid out.

    The popup resolves its overlay by walking to the App, so the picker
    has to be genuinely attached — building it standalone leaves it with nothing
    to resolve against.

    Returns a callable taking the value State and yielding
    ``(picker, overlay)``, with the field's layout rect already stood in for.
    """

    def _make(obs: "State[str]", **kwargs):
        picker = DockedDatePicker(value=obs, **kwargs)
        app = App(Window(content=picker, width=800, height=600))._main_window
        app.app._build_windows()
        app.root.mount(app)
        app.root.layout(800, 600)
        popup = picker.built_child
        assert isinstance(popup, PopupBox)
        # Stand in for the rect a real layout pass would assign to the field.
        popup.set_layout_rect(10, 20, 360, 56)
        # No frame runs here to tell the popup that its field is shown.
        flush_shown_changes()
        return picker, app.overlay

    return _make


def test_docked_date_picker_build_anchors_the_calendar_to_the_field():
    """build() wraps the text field in a popup carrying the calendar as content."""
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs)

    popup = picker.build()

    assert isinstance(popup, PopupBox)
    assert popup._content is picker._calendar
    assert popup._is_open is picker._is_open
    assert popup._passthrough is False
    assert popup._dismiss_on_outside_tap is True
    # Dropdown hangs below the field's bottom-left corner.
    assert popup._target_anchor == "bottom-left"
    assert popup._content_anchor == "top-left"
    assert popup._offset == (0.0, picker.style.dropdown_gap)


def test_docked_date_picker_opens_an_overlay_entry(picker_in_app):
    """Tapping the icon button pushes the calendar into the overlay."""
    obs: State[str] = State("")
    picker, overlay = picker_in_app(obs)

    assert overlay.has_entries() is False

    picker._toggle_dropdown()

    assert overlay.has_entries() is True
    assert picker.built_child._handle is not None


def test_docked_date_picker_confirming_dismisses_the_overlay(picker_in_app):
    """Picking a day keeps the overlay up; OK writes through and tears it down."""
    obs: State[str] = State("")
    picker, overlay = picker_in_app(obs)
    picker._toggle_dropdown()
    assert overlay.has_entries() is True

    picker._calendar._on_day_tap(date(2026, 7, 4))
    assert overlay.has_entries() is True
    assert obs.value == ""

    picker._calendar._on_ok()

    assert obs.value == "07/04/2026"
    assert picker._is_open.value is False
    assert overlay.has_entries() is False


def test_docked_date_picker_commit_reaches_the_field_and_on_change(picker_in_app):
    """A calendar commit is announced exactly like typing: one cell, one signal."""
    obs: State[str] = State("")
    changed: list[str] = []
    picker, _ = picker_in_app(obs, on_change=changed.append)

    picker._toggle_dropdown()
    picker._calendar._on_day_tap(date(2026, 7, 4))
    picker._calendar._on_ok()

    assert picker._text_field._editable.value == "07/04/2026"
    assert changed == ["07/04/2026"]


def test_docked_date_picker_cancelling_dismisses_the_overlay(picker_in_app):
    """Cancel tears the overlay down without touching the text."""
    obs: State[str] = State("06/25/2026")
    picker, overlay = picker_in_app(obs)
    picker._toggle_dropdown()
    picker._calendar._on_day_tap(date(2026, 7, 4))

    picker._calendar._on_cancel()

    assert obs.value == "06/25/2026"
    assert overlay.has_entries() is False


class _OpenDockedPicker:
    """A DockedDatePicker below a button, opened by a click or from the keyboard."""

    def __init__(self, nuiitivet_app: Any, text: str = "06/25/2026", min_date: date | None = None) -> None:
        self.text: State[str] = State(text)
        self.picker = DockedDatePicker(value=self.text, min_date=min_date, key="picker")
        self.app = nuiitivet_app(
            Column([Button("other", on_click=lambda: None, key="other"), self.picker], padding=10, gap=8),
            size=(480, 700),
        )
        self.field = self.picker._text_field

    async def show(self, opened_by: str) -> None:
        """Open the calendar from the icon: Tab and Enter, or a click."""
        self.app.click(key="picker")
        if opened_by == "keyboard":
            self.app.key("tab")
            await self.app.idle()
            assert self.focused_owner() is self.field.trailing_icon
            self.app.key("enter")
        else:
            icon = self.field.trailing_icon
            assert isinstance(icon, IconButton)
            rect = icon.global_visual_rect
            assert rect is not None
            x, y, w, h = rect
            self.app.click(x=x + w / 2, y=y + h / 2)
        await self.app.idle()
        assert self.picker._is_open.value

    async def open(self, opened_by: str) -> None:
        """Open the calendar and pick a day."""
        await self.show(opened_by)
        self.picker._calendar._on_day_tap(date(2026, 7, 4))
        await self.app.idle()

    def focused_owner(self) -> object:
        return _focused_owner(self.app)


def _focused_owner(app: Any) -> object:
    node = app.window._focused_node
    return None if node is None else node.owner


def _mounted_widgets(widget: Widget) -> list[Widget]:
    """``widget`` and every widget mounted under it, a ComposableWidget's built subtree included."""
    found = [widget]
    built = widget.built_child if isinstance(widget, ComposableWidget) else None
    for child in [built] if built is not None else widget.children_snapshot():
        found.extend(_mounted_widgets(child))
    return found


def _day_cell(root: Widget, day: date) -> _DayCell:
    """The cell of ``day`` in the mounted grid under ``root``, of the month the grid shows."""
    (grid,) = [w for w in _mounted_widgets(root) if isinstance(w, _CalendarGrid)]
    assert (grid._year, grid._month) == (day.year, day.month)
    (cell,) = [w for w in _mounted_widgets(grid) if isinstance(w, _DayCell) and w._day == day.day]
    return cell


@pytest.mark.parametrize("opened_by", ["click", "keyboard"])
@pytest.mark.parametrize("closed_by", ["escape", "cancel"])
async def test_docked_date_picker_escape_closes_the_calendar_as_cancel_does(
    nuiitivet_app: Any, opened_by: str, closed_by: str
) -> None:
    """Escape drops the picked day and hands the focus back where Cancel does, in the same dispatch."""
    case = _OpenDockedPicker(nuiitivet_app)
    await case.open(opened_by)

    if closed_by == "escape":
        case.app.key("escape")
    else:
        case.app.click(label="Cancel")
    await case.app.idle()

    assert case.picker._is_open.value is False
    assert case.app.window._overlay.has_entries() is False
    assert case.text.value == "06/25/2026"
    expected = case.field._editable if opened_by == "click" else case.field.trailing_icon
    assert case.focused_owner() is expected


async def test_docked_date_picker_escape_leaves_the_next_open_on_the_text(nuiitivet_app: Any) -> None:
    """The day picked before Escape is gone when the calendar opens again."""
    case = _OpenDockedPicker(nuiitivet_app)
    await case.open("click")
    case.app.key("escape")
    await case.app.idle()

    case.picker._toggle_dropdown()
    await case.app.idle()

    assert case.picker._draft_obs.value == date(2026, 6, 25)


async def test_docked_date_picker_outside_tap_closes_the_calendar_at_once(nuiitivet_app: Any) -> None:
    """A tap outside cancels too, and ``is_open`` reads False without waiting for a frame."""
    case = _OpenDockedPicker(nuiitivet_app)
    await case.open("click")

    case.app.click(x=470, y=10)
    await case.app.idle()

    assert case.picker._is_open.value is False
    assert case.app.window._overlay.has_entries() is False
    assert case.text.value == "06/25/2026"


@pytest.mark.parametrize(
    ("text", "min_date", "focused_day"),
    [
        ("06/25/2026", None, date(2026, 6, 25)),
        ("", None, None),
        # The text's day is disabled and today is not in June 2026: the first enabled day.
        ("06/25/2026", date(2026, 6, 26), date(2026, 6, 26)),
    ],
    ids=["selected", "today", "first-enabled"],
)
async def test_docked_date_picker_keyboard_open_focuses_a_day(
    nuiitivet_app: Any, text: str, min_date: date | None, focused_day: date | None
) -> None:
    """Tab and Enter put the focus, with its ring, on the text's day, else today, else the first enabled day."""
    # Read here: a run that crosses midnight collects the tests the day before.
    focused_day = focused_day or date.today()
    case = _OpenDockedPicker(nuiitivet_app, text=text, min_date=min_date)
    await case.show("keyboard")

    cell = _day_cell(case.picker._calendar, focused_day)
    assert case.focused_owner() is cell
    assert cell.should_show_focus_ring is True


async def test_docked_date_picker_click_open_keeps_the_first_tab_stop(nuiitivet_app: Any) -> None:
    """Opened by a click, the calendar's first Tab stop holds the focus, with no ring."""
    case = _OpenDockedPicker(nuiitivet_app)
    await case.show("click")

    first = case.app.window._collect_focus_nodes()[0].owner
    assert isinstance(first, IconButton)
    assert case.focused_owner() is first
    assert first.should_show_focus_ring is False


async def test_docked_date_picker_keyboard_reopen_focuses_the_text_day(nuiitivet_app: Any) -> None:
    """A month left on display by Escape does not take the focus from the text's day at the next open."""
    case = _OpenDockedPicker(nuiitivet_app)
    await case.show("keyboard")
    case.picker._calendar._go_next_month()
    case.app.key("escape")
    await case.app.idle()
    assert case.focused_owner() is case.field.trailing_icon

    case.app.key("enter")
    await case.app.idle()

    assert case.focused_owner() is _day_cell(case.picker._calendar, date(2026, 6, 25))


class _ModalOpener(ComposableWidget):
    """A button that shows ``picker`` as a dialog."""

    def __init__(self, picker: Widget) -> None:
        super().__init__()
        self.picker = picker

    def _open(self) -> None:
        MaterialOverlay.of(self).dialog(self.picker)

    def build(self) -> Widget:
        self.button = Button("Open", on_click=self._open, key="open")
        return Column([self.button], padding=16)


@pytest.mark.parametrize(
    ("picker", "focused_day"),
    [
        (lambda: ModalDatePicker(init_value=date(2026, 6, 25)), date(2026, 6, 25)),
        (lambda: ModalDatePicker(), None),
        (lambda: ModalDateRangePicker(init_value=(date(2026, 6, 10), date(2026, 6, 14))), date(2026, 6, 10)),
    ],
    ids=["selected", "today", "range-start"],
)
async def test_modal_date_pickers_shown_from_the_keyboard_focus_a_day(
    nuiitivet_app: Any, picker: Callable[[], Widget], focused_day: date | None
) -> None:
    """Enter on the opener focuses the picker's day; Escape gives the focus back to the opener."""
    focused_day = focused_day or date.today()
    screen = _ModalOpener(picker())
    app = nuiitivet_app(screen, size=(500, 800))
    app.key("tab")
    app.key("enter")
    await app.idle()

    cell = _day_cell(screen.picker, focused_day)
    assert _focused_owner(app) is cell
    assert cell.should_show_focus_ring is True

    app.key("escape")
    await app.wait_for(lambda: not app.window._overlay.has_entries())
    await app.idle()
    assert _focused_owner(app) is screen.button


async def test_an_inline_date_picker_in_a_dialog_leaves_the_first_tab_stop_focused(nuiitivet_app: Any) -> None:
    """A dialog shown from the keyboard with a DatePicker below a button focuses the button, not a day."""
    first = Button("First", on_click=lambda: None)
    screen = _ModalOpener(Column([first, DatePicker(State(date(2026, 6, 25)))]))
    app = nuiitivet_app(screen, size=(500, 800))
    app.key("tab")
    app.key("enter")
    await app.idle()

    assert _focused_owner(app) is first


async def test_modal_date_picker_shown_by_a_click_keeps_the_first_tab_stop(nuiitivet_app: Any) -> None:
    """Shown by a click, the picker's first Tab stop holds the focus, with no ring."""
    screen = _ModalOpener(ModalDatePicker(init_value=date(2026, 6, 25)))
    app = nuiitivet_app(screen, size=(500, 800))
    app.click(key="open")
    await app.idle()

    first = app.window._collect_focus_nodes()[0].owner
    assert isinstance(first, IconButton)
    assert _focused_owner(app) is first
    assert first.should_show_focus_ring is False


def test_docked_date_picker_custom_style():
    """DockedDatePicker accepts a custom style and passes the calendar down."""
    custom = DockedDatePickerStyle().copy_with(
        field_width=280.0,
        calendar=DatePickerStyle().copy_with(corner_radius=8.0),
    )
    obs: State[str] = State("")
    picker = DockedDatePicker(value=obs, style=custom)
    assert picker.style.field_width == 280.0
    assert picker._calendar.style.corner_radius == 8.0


# ---------------------------------------------------------------------------
# ModalDatePicker
# ---------------------------------------------------------------------------


def test_modal_date_picker_init():
    """ModalDatePicker initialises with no selection."""
    picker = ModalDatePicker()
    assert picker._selected_date is None


def test_modal_date_picker_init_value():
    """ModalDatePicker uses init_value for pre-selection."""
    init = date(2026, 5, 20)
    picker = ModalDatePicker(init_value=init)
    assert picker._selected_date == init
    assert picker._view_year == 2026
    assert picker._view_month == 5


def test_modal_date_picker_day_selection():
    """Tapping a day updates _selected_date."""
    picker = ModalDatePicker()
    picker._on_day_tap(date(2026, 6, 15))
    assert picker._selected_date == date(2026, 6, 15)


def test_modal_date_picker_confirm():
    """_on_confirm closes overlay with selected date (no overlay guard)."""
    picker = ModalDatePicker()
    picker._on_day_tap(date(2026, 6, 10))
    picker._on_confirm()  # Must not raise


def test_modal_date_picker_cancel():
    """_on_cancel does not raise when not displayed via overlay."""
    picker = ModalDatePicker()
    picker._on_cancel()  # Must not raise


def test_modal_date_picker_build_returns_box():
    """ModalDatePicker.build() returns a Box."""
    picker = ModalDatePicker()
    result = picker.build()
    assert isinstance(result, Box)


def test_modal_date_picker_month_navigation():
    """Month navigation updates view state."""
    picker = ModalDatePicker(init_value=date(2026, 6, 1))
    picker._go_prev_month()
    assert picker._view_month == 5
    picker._go_next_month()
    picker._go_next_month()
    assert picker._view_month == 7


# ---------------------------------------------------------------------------
# ModalDateRangePicker
# ---------------------------------------------------------------------------


def test_modal_date_range_picker_init():
    """ModalDateRangePicker initialises with no selection."""
    picker = ModalDateRangePicker()
    assert picker._range_start is None
    assert picker._range_end is None
    assert picker._range_state == "first"


def test_modal_date_range_picker_init_value():
    """ModalDateRangePicker parses tuple init_value."""
    start = date(2026, 5, 1)
    end = date(2026, 5, 15)
    picker = ModalDateRangePicker(init_value=(start, end))
    assert picker._range_start == start
    assert picker._range_end == end
    assert picker._view_year == 2026
    assert picker._view_month == 5


def test_modal_date_range_picker_two_click_selection():
    """Two taps select start and end."""
    picker = ModalDateRangePicker()
    assert picker._range_state == "first"

    picker._on_day_tap(date(2026, 6, 5))
    assert picker._range_start == date(2026, 6, 5)
    assert picker._range_end is None
    assert picker._range_state == "second"

    picker._on_day_tap(date(2026, 6, 15))
    assert picker._range_start == date(2026, 6, 5)
    assert picker._range_end == date(2026, 6, 15)
    assert picker._range_state == "first"


def test_modal_date_range_picker_restart_when_end_before_start():
    """Tapping before start resets range from new start."""
    picker = ModalDateRangePicker()
    picker._on_day_tap(date(2026, 6, 15))  # start
    picker._on_day_tap(date(2026, 6, 5))  # before start → restarts
    assert picker._range_start == date(2026, 6, 5)
    assert picker._range_end is None
    assert picker._range_state == "second"


def test_modal_date_range_picker_confirm():
    """_on_confirm closes overlay with (start, end) tuple (no overlay guard)."""
    picker = ModalDateRangePicker()
    picker._on_day_tap(date(2026, 6, 1))
    picker._on_day_tap(date(2026, 6, 30))
    picker._on_confirm()  # Must not raise


def test_modal_date_range_picker_cancel():
    """_on_cancel does not raise when not displayed via overlay."""
    picker = ModalDateRangePicker()
    picker._on_cancel()  # Must not raise


def test_modal_date_range_picker_build_returns_box():
    """ModalDateRangePicker.build() returns a Box."""
    picker = ModalDateRangePicker()
    result = picker.build()
    assert isinstance(result, Box)


# ---------------------------------------------------------------------------
# ModalDateInput
# ---------------------------------------------------------------------------


def test_modal_date_input_init():
    """ModalDateInput constructs successfully."""
    picker = ModalDateInput()
    assert picker is not None


def test_modal_date_input_init_value_populates_text():
    """ModalDateInput pre-populates the text field from init_value."""
    picker = ModalDateInput(init_value=date(2026, 6, 10))
    assert picker._text_obs.value == "06/10/2026"


def test_modal_date_input_confirm_valid_date():
    """_on_confirm does not raise for a valid date (no overlay guard)."""
    picker = ModalDateInput()
    picker._text_obs.value = "06/10/2026"
    picker._on_confirm()  # Must not raise


def test_modal_date_input_confirm_invalid_date_sets_error():
    """_on_confirm sets error supporting text for invalid input."""
    picker = ModalDateInput()
    picker._text_obs.value = "not-a-date"
    picker._on_confirm()
    assert picker._supporting_text_obs.value == "Invalid date"


def test_modal_date_input_confirm_before_min_date_sets_error():
    """_on_confirm rejects dates before min_date."""
    picker = ModalDateInput(min_date=date(2026, 6, 1))
    picker._text_obs.value = "05/31/2026"
    picker._on_confirm()
    assert "on or after" in (picker._supporting_text_obs.value or "")


def test_modal_date_input_confirm_after_max_date_sets_error():
    """_on_confirm rejects dates after max_date."""
    picker = ModalDateInput(max_date=date(2026, 6, 30))
    picker._text_obs.value = "07/01/2026"
    picker._on_confirm()
    assert "on or before" in (picker._supporting_text_obs.value or "")


def test_modal_date_input_cancel():
    """_on_cancel does not raise when not displayed via overlay."""
    picker = ModalDateInput()
    picker._on_cancel()  # Must not raise


def test_modal_date_input_build_returns_box():
    """ModalDateInput.build() returns a Box."""
    picker = ModalDateInput()
    result = picker.build()
    assert isinstance(result, Box)


# ---------------------------------------------------------------------------
# Calendar labels (locale independence)
# ---------------------------------------------------------------------------


@contextmanager
def _lc_time(name: str):
    """Run the block under an LC_TIME that actually translates month names.

    Skips when the locale is missing from the host C library, or when it is
    installed but leaves month names in English — in that case the test could
    not tell a locale-sensitive implementation from a fixed one.
    """
    previous = locale.setlocale(locale.LC_TIME)
    try:
        locale.setlocale(locale.LC_TIME, name)
    except locale.Error:
        pytest.skip(f"LC_TIME={name} is not available on this machine")
    try:
        if calendar.month_name[8] == "August":
            pytest.skip(f"LC_TIME={name} does not translate month names here")
        yield
    finally:
        locale.setlocale(locale.LC_TIME, previous)


def _text_labels(widget) -> list[str]:
    """Collect the labels of every Text in a built widget tree, in tree order."""
    found: list[str] = []
    for child in widget.children_snapshot():
        if isinstance(child, TextBase) and isinstance(child.label, str):
            found.append(child.label)
        found.extend(_text_labels(child))
    return found


def _menu_item_labels(widget) -> list[str]:
    """Collect the labels of every _MenuListItem in a built widget tree."""
    found: list[str] = []
    for child in widget.children_snapshot():
        if isinstance(child, _MenuListItem):
            found.append(child._label)
        found.extend(_menu_item_labels(child))
    return found


# Japanese: Sunday-first is the local convention, so only the names change.
_JA_LABELS = CalendarLabels(
    month_names=tuple(f"{m}月" for m in range(1, 13)),
    weekday_labels=("月", "火", "水", "木", "金", "土", "日"),
)

# German: Monday-first, so the grid rotates too.
_DE_LABELS = CalendarLabels(
    month_names=(
        "Januar",
        "Februar",
        "März",
        "April",
        "Mai",
        "Juni",
        "Juli",
        "August",
        "September",
        "Oktober",
        "November",
        "Dezember",
    ),
    weekday_labels=("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
    first_day_of_week=calendar.MONDAY,
)


def test_default_calendar_labels_are_english_sunday_first():
    """The defaults are 0-indexed English names in a Sunday-first grid."""
    labels = DEFAULT_CALENDAR_LABELS
    assert labels.month_names[0] == "January"
    assert labels.month_names[7] == "August"
    assert labels.month_names[11] == "December"
    assert labels.first_day_of_week == calendar.SUNDAY
    assert labels.weekday_columns() == ("S", "M", "T", "W", "T", "F", "S")


def test_calendar_labels_validate_their_shapes():
    """Wrong tuple lengths and out-of-range first days are refused."""
    with pytest.raises(ValueError):
        CalendarLabels(month_names=("January",))
    with pytest.raises(ValueError):
        CalendarLabels(weekday_labels=("M", "T"))
    with pytest.raises(ValueError):
        CalendarLabels(first_day_of_week=7)


def test_weekday_columns_rotate_to_the_first_day():
    """weekday_labels stay Monday-indexed; the columns start at first_day_of_week."""
    assert _JA_LABELS.weekday_columns() == ("日", "月", "火", "水", "木", "金", "土")
    assert _DE_LABELS.weekday_columns() == ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def test_fill_six_weeks_starts_on_the_first_day_of_week():
    """The grid backs up to the chosen weekday on or before the 1st."""
    # August 1, 2026 is a Saturday.
    sunday_first = _fill_six_weeks(2026, 8, calendar.SUNDAY)
    assert sunday_first[0][0] == date(2026, 7, 26)  # Sunday
    monday_first = _fill_six_weeks(2026, 8, calendar.MONDAY)
    assert monday_first[0][0] == date(2026, 7, 27)  # Monday
    assert all(len(week) == 7 for week in monday_first)
    assert len(monday_first) == 6


def test_month_year_header_stays_english_under_a_translating_locale():
    """The inline header reads "August 2026" whatever LC_TIME says."""
    with _lc_time("ja_JP.UTF-8"):
        header = _MonthYearHeader(
            2026,
            8,
            on_prev=lambda: None,
            on_next=lambda: None,
            style=CalendarStyle(),
        )
        assert _text_labels(header.build()) == ["August", "2026"]


def test_month_list_stays_english_under_a_translating_locale():
    """The month dropdown lists English month names whatever LC_TIME says."""
    with _lc_time("ja_JP.UTF-8"):
        month_list = _MonthList(
            8,
            on_select=lambda _m: None,
            list_height=200,
            item_width=100.0,
            style=DatePickerStyle(),
        )
        assert _menu_item_labels(month_list.build()) == list(DEFAULT_CALENDAR_LABELS.month_names)


def test_month_year_header_renders_the_given_month_names():
    """The inline header takes its month name from the labels."""
    header = _MonthYearHeader(
        2026,
        8,
        on_prev=lambda: None,
        on_next=lambda: None,
        labels=_JA_LABELS,
        style=CalendarStyle(),
    )
    assert _text_labels(header.build()) == ["8月", "2026"]


def test_month_list_renders_the_given_month_names():
    """The month dropdown lists the labels' month names."""
    month_list = _MonthList(
        8,
        on_select=lambda _m: None,
        list_height=200,
        item_width=100.0,
        labels=_DE_LABELS,
        style=DatePickerStyle(),
    )
    assert _menu_item_labels(month_list.build())[:3] == ["Januar", "Februar", "März"]


def test_selected_menu_item_check_icon_is_a_mounted_child_in_its_leading_slot():
    """The selected row's check icon is its child, laid out where it is painted."""
    style = DatePickerStyle()
    selected = _MenuListItem("August", is_selected=True, on_tap=lambda: None, item_width=200.0, style=style)
    plain = _MenuListItem("July", is_selected=False, on_tap=lambda: None, item_width=200.0, style=style)

    with mount(Column([plain, selected])) as host:
        host.layout(200, 200)
        icon = selected._check_icon
        assert icon is not None
        assert selected.children == (icon,)
        assert icon._parent is selected and icon._app is not None
        height = int(style.menu_list_item_height)
        assert icon.layout_rect == (16, (height - 24) // 2, 24, 24)
        assert plain.children == ()


def test_calendar_grid_renders_the_weekday_columns():
    """The grid's header row shows the labels' weekday columns, rotated."""
    grid = _CalendarGrid(2026, 8, labels=_JA_LABELS, style=CalendarStyle())
    assert _text_labels(grid.build())[:7] == ["日", "月", "火", "水", "木", "金", "土"]

    grid = _CalendarGrid(2026, 8, labels=_DE_LABELS, style=CalendarStyle())
    assert _text_labels(grid.build())[:7] == ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _find_widgets(widget, cls) -> list:
    """Collect every ``cls`` instance in a built widget tree."""
    found: list = []
    for child in widget.children_snapshot():
        if isinstance(child, cls):
            found.append(child)
        found.extend(_find_widgets(child, cls))
    return found


def test_date_picker_renders_with_the_given_labels():
    """DatePicker threads its labels into the header and the grid."""
    picker = DatePicker(State(date(2026, 8, 17)), labels=_JA_LABELS)
    built = picker.build()
    (header,) = _find_widgets(built, _MonthYearHeader)
    assert _text_labels(header.build()) == ["8月", "2026"]
    (grid,) = _find_widgets(built, _CalendarGrid)
    assert _text_labels(grid.build())[:7] == ["日", "月", "火", "水", "木", "金", "土"]


def test_docked_date_picker_passes_labels_to_the_calendar():
    """The docked picker's dropdown calendar renders with the same labels."""
    picker = DockedDatePicker(value=State("08/17/2026"), labels=_DE_LABELS)
    built = picker._calendar.build()
    (header,) = _find_widgets(built, _MonthYearHeader)
    assert _text_labels(header.build()) == ["August", "2026"]
    (grid,) = _find_widgets(built, _CalendarGrid)
    assert _text_labels(grid.build())[:7] == ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
