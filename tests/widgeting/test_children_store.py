import pytest

from nuiitivet.widgeting.widget import Widget


class Dummy(Widget):
    def build(self) -> "Widget":  # pragma: no cover - not used in tests
        return self


def test_add_and_snapshot_and_mount():
    owner = Dummy()
    # owner not mounted yet; adding child should set parent but not mount
    a = Dummy()
    owner.add_child(a)
    assert a._parent is owner
    assert a._app is None
    assert owner.children_snapshot() == [a]

    # mount owner; new children get mounted on add
    owner.mount("app")
    b = Dummy()
    owner.add_child(b)
    assert b._parent is owner
    assert b._app == "app"


def test_eviction_evict_oldest_policy():
    owner = Dummy(max_children=2, overflow_policy="evict_oldest")
    owner.mount("app")
    a = Dummy()
    b = Dummy()
    c = Dummy()
    owner.add_child(a)
    owner.add_child(b)
    # at capacity now
    owner.add_child(c)
    snaps = owner.children_snapshot()
    assert len(snaps) == 2
    # oldest (a) should be evicted
    assert snaps[0] is b and snaps[1] is c
    assert getattr(a, "_parent", None) is None


def test_remove_and_unmount():
    owner = Dummy()
    owner.mount("app")
    a = Dummy()
    owner.add_child(a)
    assert a._app == "app"
    owner.remove_child(a)
    assert a._parent is None
    assert a._app is None


class _SeesItsSiblings(Dummy):
    def on_mount(self) -> None:
        self.seen = list(getattr(self._parent, "children"))
        super().on_mount()


def test_a_child_added_to_a_mounted_owner_is_among_its_children_as_it_mounts():
    owner = Dummy()
    owner.mount("app")
    first = Dummy()
    owner.add_child(first)
    assert owner.children == (first,)  # the owner's view of its children is now up to date

    second = _SeesItsSiblings()
    owner.add_child(second)

    assert second.seen == [first, second]


def test_a_child_that_arrives_in_a_reconcile_is_at_its_place_as_it_mounts():
    owner = Dummy()
    owner.mount("app")
    survivor = Dummy()
    owner.add_child(survivor)
    arrival = _SeesItsSiblings()

    owner._children_store.reconcile([arrival, survivor])

    assert arrival.seen == [arrival, survivor]
    assert arrival._app == "app"
    assert owner.children == (arrival, survivor)


def test_a_child_the_store_refuses_raises_and_is_neither_linked_nor_mounted():
    owner = Dummy(max_children=1, overflow_policy="error")
    owner.mount("app")
    kept = Dummy()
    owner.add_child(kept)
    refused = Dummy()

    with pytest.raises(RuntimeError):
        owner.add_child(refused)

    assert refused._parent is None
    assert refused._app is None
    assert owner.children == (kept,)
