"""Declarative menu model shared by every menu surface.

:class:`MenuEntry` describes one entry of a menu as plain data — label,
action, shortcut, check state, submenu — without prescribing how it is
rendered. The application menu bar (``nuiitivet.menubar``) and the system
tray icon (``nuiitivet.platform.tray``) both consume this model; the bar
draws framework widgets (or bridges to ``NSMenu`` on macOS via the shared
:mod:`nuiitivet.menus.nsmenu` translation) while the tray menu is native on
every platform.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Optional, Sequence, Tuple, TypeVar, Union

from nuiitivet.common.target import is_macos, is_web
from nuiitivet.input.shortcut import Shortcut, ShortcutLike, to_shortcut
from nuiitivet.observable import MutableStateBase, ReadOnlyStateProtocol, StateBase
from nuiitivet.widgeting.callbacks import VoidCallback

#: A property that is either a plain value or a State of it.
StrOrState = Union[str, StateBase[str]]
BoolOrState = Union[bool, StateBase[bool]]

_T = TypeVar("_T")

# Typed Any so that ``option: _T`` takes it as a default; ``None`` is a valid option.
_NO_OPTION: Any = object()


#: Says what a surface shows for an entry now.
EntryReader = Callable[["MenuEntry"], "EntryState"]


def read_value(value):
    """Return ``value.value`` for a State property, ``value`` otherwise."""
    if isinstance(value, StateBase):
        return value.value
    return value


class MenuRole(Enum):
    """Built-in command a standard :class:`MenuEntry` invokes.

    A role entry needs no ``on_select``: activating it calls the mapped
    built-in method (see ``nuiitivet.menubar.controller``). On the macOS
    global menu bar a Quit entry moves into the application menu.
    """

    NONE = "none"
    QUIT = "quit"
    CLOSE_WINDOW = "close_window"
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"
    RESTORE = "restore"
    FULL_SCREEN = "full_screen"


@dataclass(frozen=True)
class EntryState:
    """What a menu surface shows for an entry now.

    ``checked`` is ``None`` for an entry that shows no check.
    """

    label: str
    enabled: bool
    checked: Optional[bool]


class MenuEntry:
    """One entry in a declarative menu model.

    A single type covers all roles:

    - **Action**: ``MenuEntry("Open...", on_select=..., shortcut="Accel+O")``
    - **Intent**: ``MenuEntry("Save", intent=Save(), shortcut="Accel+S")`` —
      an action a widget handles with :func:`~nuiitivet.modifiers.on_intent`.
    - **Submenu**: ``MenuEntry("File", submenu=[...])`` — top-level bar
      entries are simply entries with a ``submenu``; nesting is unlimited.
    - **Separator**: ``MenuEntry.separator()``
    - **Standard item**: ``MenuEntry.quit()``, ``close_window()``,
      ``minimize()``, ``maximize()``, ``restore()``, ``full_screen()`` —
      prebuilt entries whose activation calls a built-in App/Window method.

    An action entry is checkable in one of two forms:

    - **Check box**: ``MenuEntry("Word Wrap", checked=wrap, on_select=...)``
    - **Radio**: ``MenuEntry("Small", group=size, option="small")``; the
      entries given the same ``group`` State show exactly one check.

    ``label``, ``enabled`` and the check propagate live to whichever surface
    renders the model.
    """

    label: StrOrState
    on_select: Optional[VoidCallback]
    intent: Optional[object]
    shortcut: Optional[Shortcut]
    enabled: BoolOrState
    checked: Optional[MutableStateBase[bool]]
    group: Optional[ReadOnlyStateProtocol[Any]]
    option: object
    submenu: Optional[Tuple["MenuEntry", ...]]
    role: MenuRole
    is_separator: bool

    def __init__(
        self,
        label: StrOrState = "",
        *,
        on_select: Optional[VoidCallback] = None,
        intent: Optional[object] = None,
        shortcut: Optional[ShortcutLike] = None,
        enabled: BoolOrState = True,
        checked: Optional[MutableStateBase[bool]] = None,
        group: Optional[ReadOnlyStateProtocol[_T]] = None,
        option: _T = _NO_OPTION,
        submenu: Optional[Sequence["MenuEntry"]] = None,
        _role: MenuRole = MenuRole.NONE,
        _separator: bool = False,
    ) -> None:
        """Initialize MenuEntry.

        Args:
            label: Entry label; a plain string or a State.
            on_select: Called with no arguments when the entry is activated. May be
                sync or async. A non-separator entry needs one of
                ``on_select``, ``intent``, ``group``, ``submenu`` or a
                standard-item role.
            intent: Handed to the widget of the window that handles its class
                with ``on_intent()``. The entry is disabled while no widget
                does. Mutually exclusive with ``on_select`` / ``submenu`` /
                ``checked`` / ``group``. For an entry inside a menu bar's
                submenu only.
            shortcut: Accelerator gesture, as a spec string (``"Accel+S"``) or a
                :class:`~nuiitivet.input.shortcut.Shortcut`. The menu system both
                displays it and registers it; do not register the same gesture
                separately via ``key_shortcut()``.
            enabled: Whether the entry can be activated; a bool or a State.
            checked: Writable State holding the check state. Presence makes
                the entry a check box; activation toggles the value, then calls
                ``on_select``.
            group: The State holding the selected option, the same object for
                every radio entry of the group. The entry is checked while
                ``group.value`` equals ``option``. Activation writes
                ``option`` to a writable State, then calls ``on_select``. A
                read-only State is never written, and the entry then needs
                ``on_select``.
            option: The choice this radio entry stands for. Required with
                ``group``. Reads ``None`` on an entry that is not a radio entry.
            submenu: Child entries. Mutually exclusive with ``on_select`` /
                ``intent`` / ``shortcut`` / ``checked`` / ``group``.

        Raises:
            ValueError: If the combination of arguments is invalid.
            TypeError: If ``group`` is not a State, or ``intent`` is a class.
        """
        if isinstance(intent, type):
            raise TypeError(f"MenuEntry intent takes an instance: write {intent.__name__}(), not {intent.__name__}.")
        self.label = label
        self.on_select = on_select
        self.intent = intent
        self.shortcut = to_shortcut(shortcut) if shortcut is not None else None
        self.enabled = enabled
        self.checked = checked
        if group is not None and not isinstance(group, StateBase):
            raise TypeError(f"MenuEntry group must be a State, got {type(group).__name__}")
        self.group = group
        self.option = option
        self.submenu = tuple(submenu) if submenu is not None else None
        self.role = _role
        self.is_separator = bool(_separator)
        self._validate()
        if self.group is None:
            self.option = None

    def _validate(self) -> None:
        if (self.group is None) != (self.option is _NO_OPTION):
            raise ValueError("A radio MenuEntry takes both group and option.")
        if self.checked is not None and self.group is not None:
            raise ValueError("A MenuEntry is a check box or a radio entry, not both.")
        if self.group is not None and not isinstance(self.group, MutableStateBase) and self.on_select is None:
            raise ValueError("A radio MenuEntry with a read-only group needs on_select.")
        if self.intent is not None and (
            self.on_select is not None
            or self.submenu is not None
            or self.is_checkable
            or self.role is not MenuRole.NONE
        ):
            raise ValueError(
                "A MenuEntry with an intent takes no on_select, submenu, checked or group. "
                "The check is the handler's: on_intent(..., checked=...)."
            )
        if self.is_separator:
            if (
                self.on_select is not None
                or self.intent is not None
                or self.shortcut is not None
                or self.is_checkable
                or self.submenu is not None
                or self.role is not MenuRole.NONE
            ):
                raise ValueError("A separator MenuEntry carries no other properties.")
            return

        if self.submenu is not None:
            if self.on_select is not None or self.shortcut is not None or self.is_checkable:
                raise ValueError(
                    "A submenu MenuEntry cannot also have on_select, shortcut, checked, or group."
                )
            if self.role is not MenuRole.NONE:
                raise ValueError("A submenu MenuEntry cannot be a standard item.")
            for child in self.submenu:
                if not isinstance(child, MenuEntry):
                    raise TypeError("submenu entries must be MenuEntry instances.")
            return

        has_action = (
            self.on_select is not None
            or self.intent is not None
            or self.group is not None
            or self.role is not MenuRole.NONE
        )
        if not has_action:
            raise ValueError(
                "A MenuEntry needs one of on_select, intent, group, submenu, or a standard-item role."
            )
        if self.on_select is not None and self.role is not MenuRole.NONE:
            raise ValueError("A standard MenuEntry does not take on_select.")

    # ---- Resolved reads ------------------------------------------------

    def resolved_label(self) -> str:
        """The current label text (reads the State if there is one)."""
        return str(read_value(self.label))

    def resolved_enabled(self) -> bool:
        """The current enabled state (reads the State if there is one)."""
        return bool(read_value(self.enabled))

    @property
    def is_checkable(self) -> bool:
        """Whether the entry shows a check: a check box or a radio entry."""
        return self.checked is not None or self.group is not None

    def resolved_checked(self) -> bool:
        """Whether the check shows now; ``False`` for an entry that is not checkable."""
        if self.group is not None:
            return bool(self.group.value == self.option)
        if self.checked is not None:
            return bool(self.checked.value)
        return False

    def resolved_state(self) -> EntryState:
        """What the entry itself says to show now; an intent's handler is not asked."""
        return EntryState(
            self.resolved_label(),
            self.resolved_enabled(),
            self.resolved_checked() if self.is_checkable else None,
        )

    def live_states(self) -> Tuple[StateBase[Any], ...]:
        """The States whose change alters how the entry renders: label, enabled, check."""
        props = (self.label, self.enabled, self.checked, self.group)
        return tuple(prop for prop in props if isinstance(prop, StateBase))

    @staticmethod
    def tree_intents(entries: Sequence["MenuEntry"]) -> Tuple[object, ...]:
        """The intents of the entries under ``entries``, submenus included."""
        found: list[object] = []
        for entry in entries:
            if entry.intent is not None:
                found.append(entry.intent)
            if entry.submenu is not None:
                found.extend(MenuEntry.tree_intents(entry.submenu))
        return tuple(found)

    @staticmethod
    def tree_live_states(entries: Sequence["MenuEntry"]) -> Tuple[StateBase[Any], ...]:
        """Every entry's :meth:`live_states` under ``entries``, submenus included, each State once.

        The radio entries of a group share one State; a surface that redraws
        the whole menu on a change subscribes to it once.
        """
        found: dict[int, StateBase[Any]] = {}

        def walk(level: Sequence["MenuEntry"]) -> None:
            for entry in level:
                for state in entry.live_states():
                    found.setdefault(id(state), state)
                if entry.submenu is not None:
                    walk(entry.submenu)

        walk(entries)
        return tuple(found.values())

    def apply_check(self) -> None:
        """Update the check for an activation, before ``on_select`` runs.

        A check box toggles ``checked``. A radio entry writes ``option`` to a
        writable ``group``. Other entries are left alone.
        """
        if self.group is not None:
            if isinstance(self.group, MutableStateBase):
                self.group.value = self.option
        elif self.checked is not None:
            self.checked.value = not bool(self.checked.value)

    # ---- Separator ------------------------------------------------------

    @classmethod
    def separator(cls) -> "MenuEntry":
        """A horizontal separator line between entries."""
        return cls(_separator=True)

    # ---- Standard items --------------------------------------------------
    # Prebuilt commands the framework owns as built-in intents. They absorb
    # platform conventions (labels, accelerators, and on macOS placement),
    # so app code stays platform-free.

    @classmethod
    def quit(
        cls,
        *,
        label: Optional[StrOrState] = None,
        shortcut: Optional[ShortcutLike] = None,
        enabled: BoolOrState = True,
    ) -> "MenuEntry":
        """Exit the application (calls ``app.exit()``).

        Args:
            label: Entry label. Defaults to "Quit" on macOS, "Exit" elsewhere.
            shortcut: Accelerator gesture. Defaults to ``"Accel+Q"`` on the macOS
                desktop, none elsewhere: a browser keeps Cmd+Q for itself.
            enabled: Whether the entry can be activated; a bool or a State.
        """
        if label is None:
            label = "Quit" if is_macos() else "Exit"
        if shortcut is None and is_macos() and not is_web():
            shortcut = "Accel+Q"
        return cls(label, shortcut=shortcut, enabled=enabled, _role=MenuRole.QUIT)

    @classmethod
    def close_window(
        cls,
        *,
        label: StrOrState = "Close Window",
        shortcut: Optional[ShortcutLike] = "Accel+W",
        enabled: BoolOrState = True,
    ) -> "MenuEntry":
        """Close the window (calls ``window.close()``).

        Args:
            label: Entry label. Defaults to "Close Window".
            shortcut: Accelerator gesture. Defaults to ``"Accel+W"``; ``None`` for none.
            enabled: Whether the entry can be activated; a bool or a State.
        """
        return cls(label, shortcut=shortcut, enabled=enabled, _role=MenuRole.CLOSE_WINDOW)

    @classmethod
    def minimize(
        cls,
        *,
        label: StrOrState = "Minimize",
        shortcut: Optional[ShortcutLike] = None,
        enabled: BoolOrState = True,
    ) -> "MenuEntry":
        """Minimize the window (calls ``window.minimize()``).

        Args:
            label: Entry label. Defaults to "Minimize".
            shortcut: Accelerator gesture. Defaults to ``"Accel+M"`` on the macOS
                desktop, none elsewhere: a browser keeps Cmd+M for itself.
            enabled: Whether the entry can be activated; a bool or a State.
        """
        if shortcut is None and is_macos() and not is_web():
            shortcut = "Accel+M"
        return cls(label, shortcut=shortcut, enabled=enabled, _role=MenuRole.MINIMIZE)

    @classmethod
    def maximize(
        cls,
        *,
        label: Optional[StrOrState] = None,
        shortcut: Optional[ShortcutLike] = None,
        enabled: BoolOrState = True,
    ) -> "MenuEntry":
        """Maximize / zoom the window (calls ``window.maximize()``).

        Args:
            label: Entry label. Defaults to "Zoom" on macOS, "Maximize" elsewhere.
            shortcut: Accelerator gesture. None by default.
            enabled: Whether the entry can be activated; a bool or a State.
        """
        if label is None:
            label = "Zoom" if is_macos() else "Maximize"
        return cls(label, shortcut=shortcut, enabled=enabled, _role=MenuRole.MAXIMIZE)

    @classmethod
    def restore(
        cls,
        *,
        label: StrOrState = "Restore",
        shortcut: Optional[ShortcutLike] = None,
        enabled: BoolOrState = True,
    ) -> "MenuEntry":
        """Restore the window (calls ``window.restore()``).

        The way back from :meth:`full_screen`, :meth:`maximize`, and
        :meth:`minimize`: exits full screen, or restores the pre-maximize
        size, or brings a minimized window back.

        Args:
            label: Entry label. Defaults to "Restore".
            shortcut: Accelerator gesture. None by default.
            enabled: Whether the entry can be activated; a bool or a State.
        """
        return cls(label, shortcut=shortcut, enabled=enabled, _role=MenuRole.RESTORE)

    @classmethod
    def full_screen(
        cls,
        *,
        label: StrOrState = "Full Screen",
        shortcut: Optional[ShortcutLike] = None,
        enabled: BoolOrState = True,
    ) -> "MenuEntry":
        """Enter full screen (calls ``window.full_screen()``); pair it with :meth:`restore`.

        Args:
            label: Entry label. Defaults to "Full Screen".
            shortcut: Accelerator gesture. None by default.
            enabled: Whether the entry can be activated; a bool or a State.
        """
        return cls(label, shortcut=shortcut, enabled=enabled, _role=MenuRole.FULL_SCREEN)
