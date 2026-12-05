"""Living functions take the code of an edited source, and living instances of a class are counted.

Both walk the collector's heap, which the GC pacer freezes in a running app: a
frozen object is invisible to ``gc.get_objects()``.
"""

from __future__ import annotations

import enum
import gc
import importlib
import sys
import weakref
from pathlib import Path
from types import ModuleType
from typing import Callable, Iterator

import pytest

from nuiitivet.dev.patcher import (
    DeferredEdits,
    LivingObjects,
    Unpatchable,
    changed_constructors,
    count_instances,
    patch_bodies,
    runs_source,
)
from nuiitivet.runtime.gc_pacing import GcPacer, heap_frozen

SOURCE = '''\
def top():
    return 1


def below():
    return 1


def make_counter(step):
    def bump(value):
        return value + step

    return bump


def make_factory(name):
    return lambda: "hello " + name


class Thing:
    def size(self):
        return 1

    @property
    def area(self):
        return 1
'''

Loader = Callable[[str], ModuleType]


@pytest.fixture
def load(tmp_path: Path) -> Iterator[Loader]:
    """Write a module's source under ``tmp_path`` and import it."""
    sys.path.insert(0, str(tmp_path))
    loaded: list[str] = []

    def _load(source: str) -> ModuleType:
        name = f"patched_{len(loaded)}"
        (tmp_path / f"{name}.py").write_text(source, encoding="utf-8")
        importlib.invalidate_caches()
        loaded.append(name)
        return importlib.import_module(name)

    try:
        yield _load
    finally:
        sys.path.remove(str(tmp_path))
        for name in loaded:
            sys.modules.pop(name, None)


@pytest.fixture
def pacer() -> Iterator[GcPacer]:
    """A GC pacer that owns the collector for the test, as a running app's does."""
    pacer = GcPacer()
    pacer.install()
    try:
        yield pacer
    finally:
        pacer.uninstall()
        gc.collect()


def _freeze(pacer: GcPacer) -> None:
    """The first wait after the first frame freezes the heap."""
    pacer.after_frame(0.0)
    pacer.idle(0.0)
    assert heap_frozen()


def test_every_living_function_takes_the_new_code(load: Loader) -> None:
    module = load(SOURCE)
    thing = module.Thing()
    held = module.top

    edited = SOURCE.replace("def top():\n    return 1", "def top():\n    return 2").replace(
        "def size(self):\n        return 1", "def size(self):\n        return 2"
    ).replace("def area(self):\n        return 1", "def area(self):\n        return 2")
    patched = patch_bodies(module, SOURCE, edited)

    assert sorted(function.__name__ for function, _old in patched) == ["area", "size", "top"]
    assert (held(), thing.size(), thing.area) == (2, 2, 2)
    assert module.top is held


def test_a_closure_and_a_lambda_made_before_the_edit_take_the_new_code(load: Loader) -> None:
    module = load(SOURCE)
    bump = module.make_counter(2)
    factory = module.make_factory("root")

    edited = SOURCE.replace("return value + step", "return value + step * 10").replace('"hello "', '"HELLO "')
    patch_bodies(module, SOURCE, edited)

    assert bump(1) == 21
    assert factory() == "HELLO root"


def test_a_function_below_shifted_lines_reports_its_new_line(load: Loader) -> None:
    module = load(SOURCE)

    patch_bodies(module, SOURCE, "# one\n# two\n" + SOURCE)

    assert module.top.__code__.co_firstlineno == 3
    assert module.below.__code__.co_firstlineno == 7


def test_a_body_that_closes_over_other_variables_changes_nothing(load: Loader) -> None:
    source = (
        "def outer():\n    kept = 1\n    other = 2\n\n    def inner():\n        return kept\n\n    return inner\n"
        "\n\ndef plain():\n    return 1\n"
    )
    module = load(source)
    inner = module.outer()

    edited = source.replace("        return kept\n", "        return kept + other\n").replace(
        "def plain():\n    return 1", "def plain():\n    return 2"
    )
    with pytest.raises(Unpatchable):
        patch_bodies(module, source, edited)

    assert (inner(), module.plain()) == (1, 1)


def test_a_source_the_module_does_not_run_is_refused(load: Loader) -> None:
    module = load(SOURCE)
    not_what_ran = SOURCE.replace("def top():\n    return 1", "def top():\n    return 5")

    assert runs_source(module, SOURCE)
    assert not runs_source(module, not_what_ran)
    with pytest.raises(Unpatchable):
        patch_bodies(module, not_what_ran, SOURCE)


def test_a_frozen_function_takes_the_new_code(load: Loader, pacer: GcPacer) -> None:
    module = load(SOURCE)
    node = _Node()
    ref = weakref.ref(node)
    _freeze(pacer)

    patch_bodies(module, SOURCE, SOURCE.replace("def top():\n    return 1", "def top():\n    return 2"))

    assert module.top() == 2
    del node
    gc.collect()
    assert ref() is not None, "the patcher froze the heap again: a collection does not look at it"


class _Service:
    pass


class _Node:
    """Holds itself, so only the cycle collector frees it."""

    def __init__(self) -> None:
        self.me = self


def test_living_instances_are_counted_per_class() -> None:
    services = [_Service(), _Service()]

    assert count_instances([weakref.ref(_Service), weakref.ref(_Node)]) == {_Service: 2}
    del services


def test_an_instance_only_a_cycle_holds_is_not_counted() -> None:
    _Node()

    assert count_instances([weakref.ref(_Node)]) == {}


def test_a_frozen_instance_is_counted(pacer: GcPacer) -> None:
    service = _Service()
    _freeze(pacer)

    assert count_instances([weakref.ref(_Service)]) == {_Service: 1}
    del service


def test_what_the_interpreter_froze_does_not_make_the_patcher_freeze_the_heap() -> None:
    """Some interpreters start with frozen objects of their own."""
    service = _Service()
    gc.freeze()  # stands in for those objects
    try:
        node = _Node()
        ref = weakref.ref(node)

        assert count_instances([weakref.ref(_Service)]) == {_Service: 1}, (
            "an object frozen by anything is still counted"
        )
        del service

        del node
        gc.collect()
        assert ref() is None, "the patcher left what came after the freeze to the collector"
    finally:
        gc.unfreeze()


def test_an_enum_member_only_its_class_holds_is_not_counted() -> None:
    class Axis(enum.Enum):
        X = "x"
        Y = "y"

    assert count_instances([weakref.ref(Axis)]) == {}


def test_an_enum_member_something_else_holds_counts_the_members() -> None:
    class Axis(enum.Enum):
        X = "x"
        Y = "y"

    positions = {Axis.X: 0}

    assert count_instances([weakref.ref(Axis)]) == {Axis: 2}
    del positions


def test_a_class_nothing_holds_is_not_counted() -> None:
    def make() -> "weakref.ref[type]":
        class Gone(enum.Enum):
            X = "x"

        return weakref.ref(Gone)

    assert count_instances([make()]) == {}


DEFERRED = '''\
import asyncio


class Service:
    def __init__(self):
        self.ready = False


def poll():
    while True:
        yield 1


async def watch():
    while True:
        await asyncio.sleep(0)


def run(callback):
    return callback()


def make():
    return lambda: 1
'''

EDIT_INIT = ("self.ready = False", "self.ready = True")


def test_an_init_edit_is_reported_with_the_objects_it_already_made(load: Loader) -> None:
    module = load(DEFERRED)
    made = module.Service()
    before = LivingObjects([module.Service])

    rewritten = patch_bodies(module, DEFERRED, DEFERRED.replace(*EDIT_INIT))
    deferred = DeferredEdits(rewritten, before=before)
    module.Service()  # made after the save, with the new code

    assert deferred.report() == {f"{module.__name__}.Service.__init__": 1}
    del made


def test_an_init_edit_whose_objects_are_gone_by_the_report_is_not_reported(load: Loader) -> None:
    """Like the old tree's ViewModels, which the commit releases."""
    module = load(DEFERRED)
    made = module.Service()
    before = LivingObjects([module.Service])

    deferred = DeferredEdits(patch_bodies(module, DEFERRED, DEFERRED.replace(*EDIT_INIT)), before=before)
    del made

    assert deferred.report() == {}


def test_an_init_of_an_ignored_class_is_not_reported(load: Loader) -> None:
    module = load(DEFERRED)
    made = module.Service()
    before = LivingObjects([module.Service], ignore=lambda cls: cls is module.Service)

    rewritten = patch_bodies(module, DEFERRED, DEFERRED.replace(*EDIT_INIT))

    assert DeferredEdits(rewritten, before=before).report() == {}
    del made


def test_a_dead_weak_proxy_on_the_heap_does_not_stop_the_count(load: Loader) -> None:
    module = load(DEFERRED)
    made = module.Service()
    gone = module.Service()
    proxy = weakref.proxy(gone)
    del gone

    assert LivingObjects([module.Service]).alive(module.Service) == 1
    del made, proxy


def test_a_suspended_generator_of_the_old_code_is_reported_running(load: Loader, pacer: GcPacer) -> None:
    module = load(DEFERRED)
    loop = module.poll()
    next(loop)
    _freeze(pacer)

    rewritten = patch_bodies(module, DEFERRED, DEFERRED.replace("yield 1", "yield 2"))

    assert DeferredEdits(rewritten).report() == {f"{module.__name__}.poll": "running"}
    assert next(loop) == 1
    loop.close()


def test_a_suspended_coroutine_of_the_old_code_is_reported_running(load: Loader) -> None:
    module = load(DEFERRED)
    watching = module.watch()
    watching.send(None)

    rewritten = patch_bodies(module, DEFERRED, DEFERRED.replace("sleep(0)", "sleep(0.0)"))

    assert DeferredEdits(rewritten).report() == {f"{module.__name__}.watch": "running"}
    watching.close()


def test_a_function_on_the_stack_is_reported_running(load: Loader) -> None:
    module = load(DEFERRED)
    edited = DEFERRED.replace("return callback()", "return callback() or None")

    report = module.run(lambda: DeferredEdits(patch_bodies(module, DEFERRED, edited)).report())

    assert report == {f"{module.__name__}.run": "running"}


def test_a_function_the_app_ran_once_at_its_start_is_reported(load: Loader) -> None:
    module = load(DEFERRED)

    rewritten = patch_bodies(module, DEFERRED, DEFERRED.replace("return callback()", "return callback() or None"))

    assert DeferredEdits(rewritten, started=[module.run]).report() == {f"{module.__name__}.run": "ran at start"}


def test_an_edit_inside_a_function_defined_within_lists_only_that_function(load: Loader) -> None:
    """The root factory ``lambda`` inside ``main()`` takes its new code by itself."""
    module = load(DEFERRED)
    factory = module.make()

    rewritten = patch_bodies(module, DEFERRED, DEFERRED.replace("lambda: 1", "lambda: 2"))

    assert DeferredEdits(rewritten, started=[module.make]).report() == {}
    assert factory() == 2


def test_an_edit_that_only_shifts_lines_is_not_reported(load: Loader) -> None:
    module = load(DEFERRED)
    made = module.Service()
    before = LivingObjects([module.Service])
    loop = module.poll()
    next(loop)

    rewritten = patch_bodies(module, DEFERRED, "# one\n# two\n" + DEFERRED)

    assert rewritten
    assert DeferredEdits(rewritten, before=before).report() == {}
    del made
    loop.close()


def test_only_a_class_whose_own_init_changed_is_named(load: Loader) -> None:
    other = "\n\nclass Other:\n    def __init__(self):\n        self.n = 0\n\n    def size(self):\n        return 1\n"
    source = DEFERRED + other
    module = load(source)

    edited = source.replace("self.ready = False", "self.ready = True").replace("return 1\n", "return 2\n")

    assert changed_constructors(module, source, edited) == [module.Service]
    assert changed_constructors(module, source, "# one\n# two\n" + source) == []


def test_an_object_of_a_subclass_counts_for_its_base(load: Loader) -> None:
    module = load(DEFERRED + "\n\nclass Special(Service):\n    pass\n")
    made = module.Special()

    assert LivingObjects([module.Service]).alive(module.Service) == 1
    del made
