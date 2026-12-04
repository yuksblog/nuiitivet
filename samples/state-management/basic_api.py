"""Basic API

Demonstrates:
- Creating States with various value types
- Getting and setting values
- Subscribing and unsubscribing
- Custom comparison functions
- Comparing arrays by identity
"""

import numpy as np

import nuiitivet.material as nv


class UserRecord:
    def __init__(self, uid: int, name: str) -> None:
        self.uid = uid
        self.name = name


def compare_users(a: UserRecord | None, b: UserRecord | None) -> bool:
    """Compare users by uid only; name changes alone do not trigger notifications."""
    if a is None or b is None:
        return a is b
    return a.uid == b.uid


def make_frame(index: int) -> np.ndarray:
    return np.full((480, 640), index % 256, np.uint8)


class BasicApiApp(nv.ComposableWidget):
    """Showcases creating, reading, updating, subscribing, and custom compare."""

    def __init__(self) -> None:
        super().__init__()

        # --- Creating States ---
        self.name = nv.State("Alice")
        self.age = nv.State(20)
        self.items: nv.State[list[str]] = nv.State([])

        # Custom comparison: user identity determined by uid only
        self.user: nv.State[UserRecord] = nv.State(UserRecord(1, "Alice"), compare=compare_users)
        self._rename_write_count = nv.State(0)
        self._user_notify_count = self.user.scan(lambda n, _: n + 1, initial=0)

        # --- Derived display labels ---
        self.age_label = self.age.map(lambda a: f"Age: {a}")
        self.items_label = self.items.map(lambda lst: f"Items: {lst}")
        # user_label changes only on a notification; compare it with rename_write_label.
        self.user_label = self.user.map(lambda u: f"User (last notified): uid={u.uid}  name={u.name}")
        self.rename_write_label = self._rename_write_count.map(lambda n: f"Name writes: {n}x")
        self.user_notify_label = self._user_notify_count.map(lambda n: f"User notifications: {n}x")

        # Arrays: == answers element-wise, so compare by identity
        self.frame = nv.State(make_frame(0), compare=nv.same_object)
        self.frame_label = self.frame.map(lambda f: f"Frame fill: {int(f[0, 0])}")

        # --- Subscribing ---
        # A method of the widget is called while the widget is mounted.
        # Dispose the returned Disposable to stop the subscription.
        self._age_sub = self.age.subscribe(self._log_age)
        # A subscriber is called at the next change only: read the value now too.
        self.items.subscribe(self._show_item_count)
        self._show_item_count(self.items.value)

    def _log_age(self, age: int) -> None:
        print(f"[subscribe] age changed -> {age}")

    def _show_item_count(self, items: list[str]) -> None:
        print(f"[subscribe] {len(items)} item(s)")

    # --- Getting and setting values via methods (value = ...) ---

    def _birthday(self) -> None:
        self.age.value += 1

    def _add_item(self) -> None:
        self.items.value = self.items.value + [f"item{len(self.items.value) + 1}"]

    def _rename_user(self) -> None:
        # uid stays the same → compare_users returns True → no notification, the held user unchanged.
        u = self.user.value
        self.user.value = UserRecord(u.uid, "Bob" if u.name == "Alice" else "Alice")
        self._rename_write_count.value += 1

    def _change_user_id(self) -> None:
        # uid changes → compare_users returns False → notification fires
        u = self.user.value
        self.user.value = UserRecord(u.uid + 1, u.name)
        print(f"[change_user_id] user id changed to {self.user.value.uid} (name={self.user.value.name})")

    def _next_frame(self) -> None:
        self.frame.value = make_frame(int(self.frame.value[0, 0]) + 1)

    # --- Unsubscribing ---

    def _unsubscribe_age(self) -> None:
        self._age_sub.dispose()

    def build(self) -> nv.Widget:
        return nv.Box(
            padding=24,
            child=nv.Column(
                gap=16,
                children=[
                    nv.Text("Basic API"),
                    # Getting / setting
                    nv.Text(self.age_label),
                    nv.Text(self.items_label),
                    nv.Row(
                        gap=8,
                        children=[
                            nv.Button("Birthday (+1)", on_click=self._birthday, style=nv.ButtonStyle.filled()),
                            nv.Button("Add item", on_click=self._add_item, style=nv.ButtonStyle.outlined()),
                        ],
                    ),
                    # subscribe / unsubscribe (check console for output)
                    nv.Button(
                        "Unsubscribe age log (check console)",
                        on_click=self._unsubscribe_age,
                        style=nv.ButtonStyle.text(),
                    ),
                    # Custom comparison: compare by uid
                    # The same uid notifies nobody, so the label keeps the old name
                    nv.Text(self.user_label),
                    nv.Text(self.rename_write_label),
                    nv.Text(self.user_notify_label),
                    nv.Row(
                        gap=8,
                        children=[
                            nv.Button(
                                "Rename (writes++ / notifications unchanged)",
                                on_click=self._rename_user,
                                style=nv.ButtonStyle.outlined(),
                            ),
                            nv.Button(
                                "Change uid (writes++ / notifications++)",
                                on_click=self._change_user_id,
                                style=nv.ButtonStyle.filled(),
                            ),
                        ],
                    ),
                    # Arrays compared by identity: no warning, no element-wise ==
                    nv.Text(self.frame_label),
                    nv.Button("Next frame", on_click=self._next_frame, style=nv.ButtonStyle.outlined()),
                ],
            ),
        )


def main() -> None:
    app = nv.App(nv.Window(content=BasicApiApp))
    app.run()


if __name__ == "__main__":
    main()
