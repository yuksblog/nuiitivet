"""Per-window menu bar state: the registered model and the rendering slots.

The :class:`MenuBarController` is created by ``Window`` and is the single place
that knows which model is registered and which slot widget currently renders
it. Slot widgets (the default one the Window inserts below the chrome, and any
user-placed :class:`~nuiitivet.menubar.MenuBarArea`) register themselves on
mount; a mounted user area suppresses the default slot, so the model's pixels
move without the model itself going anywhere.
"""

from __future__ import annotations

import logging
import weakref
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Sequence, Tuple

from nuiitivet.common.logging_once import exception_once, warning_once

from nuiitivet.menus import MenuEntry, MenuRole
from nuiitivet.menus.model import EntryReader, EntryState
from nuiitivet.observable import StateBase

from .model import MenuBar

if TYPE_CHECKING:
    from nuiitivet.runtime.intent_dispatch import IntentTarget
    from nuiitivet.runtime.window import Window
    from nuiitivet.widgeting.widget import Widget

    from .focus import MenuBarFocusCoordinator
    from .slots import MenuBarSlotBase

logger = logging.getLogger(__name__)

#: Window method per standard-item role. Activation goes through the owning
#: window (the app-scoped ``QUIT`` role through its App) even where the OS
#: could act directly (NSMenu), so window management stays on the one code
#: path. The macOS global bar outlives its windows and hands Quit to the App
#: itself.
_ROLE_ACTIONS: dict[MenuRole, "Callable[[Window], None]"] = {
    MenuRole.QUIT: lambda window: window.app.exit(),
    MenuRole.CLOSE_WINDOW: lambda window: window.close(),
    MenuRole.MINIMIZE: lambda window: window.minimize(),
    MenuRole.MAXIMIZE: lambda window: window.maximize(),
    MenuRole.RESTORE: lambda window: window.restore(),
    MenuRole.FULL_SCREEN: lambda window: window.full_screen(),
}


class MenuBarController:
    """Owns the registered :class:`MenuBar` model and the slot registry.

    Framework-internal: apps interact through ``Window(menu=...)`` and
    ``window.menu``; slot widgets register here on mount.
    """

    def __init__(self, window: "Window", model: Optional[MenuBar] = None) -> None:
        if model is not None and not isinstance(model, MenuBar):
            raise TypeError(f"Window menu must be a MenuBar or None, got {type(model).__name__}.")
        self._window = weakref.ref(window)
        self._model = model
        self._areas: List["MenuBarSlotBase"] = []
        self._defaults: List["MenuBarSlotBase"] = []
        # The App-wide focus coordinator on macOS (owns the NSMenu bridge and
        # keeps the global bar on the focused window's model); None everywhere
        # else.
        self._coordinator: Optional["MenuBarFocusCoordinator"] = None

    # ---- Model -----------------------------------------------------------

    @property
    def model(self) -> Optional[MenuBar]:
        """The registered menu model, or ``None``."""
        return self._model

    # ---- Platform bridge -----------------------------------------------------

    def install_platform_bridge(self) -> None:
        """Hand the menu to the platform's native surface where one exists.

        Called by the Window once the backend window is up. On macOS every
        window — with or without its own menu — attaches to the App-wide
        :class:`~nuiitivet.menubar.focus.MenuBarFocusCoordinator`, which keeps
        the global menu bar on the focused window's model (the main window's
        standing in for ``menu=None``), and the in-app slots collapse.
        Elsewhere it is a no-op and the in-app bar keeps rendering.
        """
        if self._coordinator is not None:
            return
        from .nsmenu import NSMenuBridge

        if not NSMenuBridge.is_supported():
            return
        window = self._window()
        if window is None:
            return
        from .focus import MenuBarFocusCoordinator

        try:
            coordinator = MenuBarFocusCoordinator.attach(window.app)
        except Exception:
            exception_once(logger, "menubar_bridge_install_exc", "Menu bar coordinator attach raised")
            return
        self._coordinator = coordinator
        coordinator.window_created(window)
        # The native bar took over: every in-app slot collapses.
        self._notify()

    def os_focus_changed(self, active: bool) -> None:
        """Backend hook: this window gained or lost the OS focus."""
        if self._coordinator is None:
            return
        window = self._window()
        if window is not None:
            self._coordinator.focus_changed(window, active)

    def window_closed(self) -> None:
        """The owning window closed; release the global bar if it holds it."""
        if self._coordinator is None:
            return
        window = self._window()
        if window is not None:
            self._coordinator.window_closed(window)

    @property
    def native(self) -> bool:
        """True while the platform's native surface renders the menu (no
        in-app bar) — on macOS, for every window once attached: an unfocused
        window's menu waits for focus rather than rendering in-app."""
        return self._coordinator is not None

    # ---- Slot registry -----------------------------------------------------

    def register_slot(self, slot: "MenuBarSlotBase") -> None:
        """A slot widget mounted. User areas take over from the default slot."""
        registry = self._areas if slot.is_user_area else self._defaults
        if slot in registry:
            return
        if slot.is_user_area and self._areas:
            # Two mounted MenuBarAreas is an authoring error. Raising here
            # would break the mount of an otherwise valid tree (and hot
            # reload with it), so the extra area is inert instead.
            warning_once(
                logger,
                "menubar_duplicate_area",
                "Multiple MenuBarArea widgets are mounted; only the first renders the menu bar.",
            )
        registry.append(slot)
        self._notify()

    def unregister_slot(self, slot: "MenuBarSlotBase") -> None:
        """A slot widget unmounted."""
        for registry in (self._areas, self._defaults):
            if slot in registry:
                registry.remove(slot)
        self._notify()

    def active_slot(self) -> Optional["MenuBarSlotBase"]:
        """The slot that should render the bar: the first mounted user area,
        else the most recently mounted default slot (hot reload mounts the new
        tree's slot while the old one is torn down). ``None`` while a platform
        bridge renders the menu natively."""
        if self._coordinator is not None:
            return None
        if self._areas:
            return self._areas[0]
        if self._defaults:
            return self._defaults[-1]
        return None

    def _notify(self) -> None:
        active = self.active_slot()
        for registry in (self._areas, self._defaults):
            for slot in registry:
                slot.menubar_changed(active=slot is active, model=self._model)

    def contains(self, widget: "Widget") -> bool:
        """True if ``widget`` is in the in-app bar or in a menu it has open."""
        slot = self.active_slot()
        bar = slot.bar if slot is not None else None
        return bar is not None and bar.contains(widget)

    # ---- Reading entries ----------------------------------------------------

    def entry_reader(self) -> EntryReader:
        """A function that says what to show for an entry of this window's menu.

        It asks an entry's intent handler, found in the tree as it is now. Use
        one reader for the entries of one menu, and take a new one next time.
        """
        find = self._intent_finder()

        def read(entry: MenuEntry) -> EntryState:
            own = entry.resolved_state()
            if entry.intent is None:
                return own
            target = find(entry.intent)
            if target is None:
                return replace(own, enabled=False)
            label = target.binding.current_label()
            return EntryState(
                own.label if label is None else label,
                own.enabled and target.binding.is_enabled(),
                target.binding.current_checked(),
            )

        return read

    def live_states(self, entries: Sequence[MenuEntry]) -> Tuple[StateBase[Any], ...]:
        """The States that change how ``entries`` show, those of their intent handlers included."""
        found = {id(state): state for state in MenuEntry.tree_live_states(entries)}
        find = self._intent_finder()
        for intent in MenuEntry.tree_intents(entries):
            target = find(intent)
            if target is not None:
                found.update((id(state), state) for state in target.binding.live_states())
        return tuple(found.values())

    def _acting_window(self) -> Optional["Window"]:
        """The window this menu's entries act on; see ``MenuBarFocusCoordinator.acting_window``."""
        window = self._window()
        if window is None or self._coordinator is None:
            return window
        return self._coordinator.acting_window(window)

    def _intent_finder(self) -> Callable[[object], Optional["IntentTarget"]]:
        """A function that finds an intent's handler in the tree as it is now.

        The acting window is asked first, then the window that declares the menu.
        """
        windows = [self._acting_window(), self._window()]
        if windows[0] is windows[1]:
            windows.pop()
        looks = [window._intent_targets() for window in windows if window is not None]

        def find(intent: object) -> Optional["IntentTarget"]:
            for targets in looks:
                target = targets.find(intent)
                if target is not None:
                    return target
            return None

        return find

    # ---- Activation ---------------------------------------------------------

    def activate(self, item: "MenuEntry") -> None:
        """Activate an action entry: write its check, then run its role, ``on_select`` or intent handler.

        All of it runs in one batch, as an input event's handler does, also
        when the entry comes from the global bar. The caller checks that the
        entry is enabled. An intent's handler is looked for again here, and
        does not run once it is gone or disabled. An exception from
        ``on_select``, a handler or the role's method is logged, not raised.

        Args:
            item: The action entry the user chose.
        """
        from nuiitivet.widgeting.callbacks import handler_batch, invoke_event_handler

        with handler_batch(error_key="menubar_on_select", owner_name="MenuBar"):
            if item.intent is not None:
                target = self._intent_finder()(item.intent)
                if target is not None and target.binding.is_enabled():
                    target.run(item.intent)
                return
            item.apply_check()
            if item.role is not MenuRole.NONE:
                self.dispatch_role(item.role)
            elif item.on_select is not None:
                invoke_event_handler(
                    item.on_select,
                    error_key="menubar_on_select",
                    error_msg="MenuEntry on_select raised",
                    owner_name="MenuEntry",
                )

    def dispatch_role(self, role: MenuRole) -> None:
        """Run the window method mapped to a standard-item role.

        Window-scoped roles call the window the user is in, which on macOS may
        borrow this menu; the app-scoped ``QUIT`` role calls that window's App.
        """
        action = _ROLE_ACTIONS.get(role)
        if action is None:
            return
        window = self._acting_window()
        if window is None:
            return
        try:
            action(window)
        except Exception:
            exception_once(logger, "menubar_role_action_exc", f"Standard-item role {role.name} raised")
