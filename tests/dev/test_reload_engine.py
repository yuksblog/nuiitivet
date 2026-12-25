"""A save patches def bodies in place, and re-executes a module with its importers for any other edit.

The project under test is the shape that breaks under "reload everything": a
model module whose service is made once and lives on, a styles module of
constants, and a view module that imports both and is rebuilt after every save.
"""

from __future__ import annotations

import dataclasses
import importlib
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator
from unittest import mock

import pytest

from nuiitivet.dev.patcher import DeferredEdits, LivingObjects
from nuiitivet.dev import reloader as reloader_mod
from nuiitivet.dev.reloader import Reloader

MODEL = '''\
import enum


class Axis(enum.Enum):
    X = "x"


class AxisService:
    def __init__(self) -> None:
        self.positions = {Axis.X: 0}

    def position(self, axis: Axis) -> int:
        return self.positions[axis]
'''

STYLES = '''\
ACCENT = "red"
'''

VIEW = '''\
from hr_app.model import Axis, AxisService
from hr_app.styles import ACCENT


class AxisViewModel:
    def __init__(self, service: AxisService) -> None:
        self.text = f"{ACCENT} {service.position(Axis.X)}"


def make():
    service = AxisService()
    return service, (lambda: AxisViewModel(service))
'''

# An edit outside a body: it re-executes the model.
ADD_A_METHOD = ("    def position(self", "    def total(self) -> int:\n        return 0\n\n    def position(self")


class Project:
    """A package on disk and on ``sys.path``, with the reloader watching it."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.reloader = Reloader(root)

    def write(self, name: str, source: str) -> None:
        path = self.root / "hr_app" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(source, encoding="utf-8")

    def edit(self, name: str, old: str, new: str) -> None:
        path = self.root / "hr_app" / name
        source = path.read_text(encoding="utf-8")
        assert old in source
        path.write_text(source.replace(old, new), encoding="utf-8")

    def load(self, name: str) -> Any:
        """Import a module of the package and put what is loaded on record, as the startup does."""
        module: ModuleType = importlib.import_module(f"hr_app.{name}")
        self.reloader.track()
        return module


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    made = Project(tmp_path)
    made.write("__init__.py", "")
    made.write("model.py", MODEL)
    made.write("styles.py", STYLES)
    made.write("view.py", VIEW)
    sys.path.insert(0, str(tmp_path))
    try:
        yield made
    finally:
        sys.path.remove(str(tmp_path))
        for name in [name for name in sys.modules if name == "hr_app" or name.startswith("hr_app.")]:
            del sys.modules[name]


def test_a_body_edit_in_the_view_leaves_the_service_alive(project: Project) -> None:
    view = project.load("view")
    model = project.load("model")
    service, factory = view.make()
    axis_x = model.Axis.X

    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    result = project.reloader.reload()

    assert result.changed == ["hr_app.view"]
    assert result.patched == ["hr_app.view"]
    assert result.reloaded == []
    assert factory().text == "red at 0"
    assert isinstance(service, model.AxisService)
    assert model.Axis.X is axis_x


def test_a_body_edit_in_the_model_reaches_the_living_service(project: Project) -> None:
    view = project.load("view")
    model = project.load("model")
    service, factory = view.make()

    project.edit("model.py", "return self.positions[axis]", "return self.positions[axis] + 100")
    result = project.reloader.reload()

    assert result.patched == ["hr_app.model"]
    assert service.position(model.Axis.X) == 100
    assert factory().text == "red 100"


def test_an_edit_outside_a_body_reexecutes_the_module_and_the_importers_binding_the_change(project: Project) -> None:
    view = project.load("view")
    model = project.load("model")
    service, factory = view.make()
    service_class = model.AxisService

    project.edit("styles.py", '"red"', '"blue"')
    result = project.reloader.reload()

    assert result.patched == []
    assert result.reloaded == ["hr_app.styles", "hr_app.view"]
    assert result.edited == ["hr_app.styles"]
    assert factory().text == "blue 0"
    assert model.AxisService is service_class


def test_an_added_enum_member_replaces_the_enum_and_keeps_the_service_class(project: Project) -> None:
    view = project.load("view")
    model = project.load("model")
    service, _factory = view.make()
    old_axis = model.Axis
    old_service_class = model.AxisService

    project.edit("model.py", '    X = "x"\n', '    X = "x"\n    Y = "y"\n')
    result = project.reloader.reload()

    assert result.reloaded == ["hr_app.model", "hr_app.view"]
    assert result.edited == ["hr_app.model"]
    assert [member.name for member in model.Axis] == ["X", "Y"]
    assert [ref() for ref in result.replaced["hr_app.model"]] == [old_axis]
    assert model.AxisService is old_service_class
    assert type(service) is model.AxisService


def test_a_changed_signature_reaches_a_stored_bound_method(project: Project) -> None:
    view = project.load("view")
    model = project.load("model")
    service, _factory = view.make()
    position = service.position  # a callback taken before the save

    project.edit("model.py", "(self, axis: Axis) -> int:", "(self, axis: Axis, offset: int = 100) -> int:")
    project.edit("model.py", "return self.positions[axis]", "return self.positions[axis] + offset")
    result = project.reloader.reload()

    assert result.reloaded == ["hr_app.model"]
    assert result.replaced["hr_app.model"] == []
    assert position(model.Axis.X) == 100


def test_a_save_that_does_not_compile_applies_nothing(project: Project) -> None:
    view = project.load("view")
    project.load("model")
    service, factory = view.make()

    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    project.edit("styles.py", '"red"', '"blue')
    with pytest.raises(SyntaxError):
        project.reloader.reload()

    assert project.reloader.last.changed == ["hr_app.styles", "hr_app.view"]
    assert factory().text == "red 0"

    project.edit("styles.py", '"blue', '"blue"')
    project.reloader.reload()
    assert factory().text == "blue at 0"


def test_a_module_that_raised_is_reexecuted_on_the_next_save_even_when_reverted(project: Project) -> None:
    project.load("view")
    styles = project.load("styles")

    project.edit("styles.py", '"red"', "undefined_name")
    with pytest.raises(NameError):
        project.reloader.reload()

    project.edit("styles.py", "undefined_name", '"red"')
    result = project.reloader.reload()

    assert result.reloaded == ["hr_app.styles", "hr_app.view"]
    assert styles.ACCENT == "red"


def test_a_save_that_changes_no_text_does_nothing(project: Project) -> None:
    project.load("view")

    project.write("view.py", VIEW)
    result = project.reloader.reload()

    assert (result.changed, result.patched, result.reloaded) == ([], [], [])


def test_a_module_imported_after_startup_is_on_record_from_the_next_poll(project: Project) -> None:
    project.load("styles")
    view = importlib.import_module("hr_app.view")
    model = sys.modules["hr_app.model"]
    service, factory = view.make()
    project.reloader.track()  # the watcher's poll

    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    result = project.reloader.reload()

    assert result.patched == ["hr_app.view"]
    assert result.reloaded == []
    assert isinstance(service, model.AxisService)
    assert factory().text == "red at 0"


def test_a_save_between_the_import_and_the_next_poll_is_applied(project: Project) -> None:
    """The poll after the save must not take the saved text as the source the module ran with."""
    project.load("styles")
    view = importlib.import_module("hr_app.view")
    _service, factory = view.make()

    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    project.reloader.track()  # the watcher's poll, after the save
    result = project.reloader.reload()

    assert result.changed == ["hr_app.view"]
    assert sys.modules["hr_app.view"].make()[1]().text == "red at 0"


def test_a_constant_saved_between_the_import_and_the_next_poll_is_applied(project: Project) -> None:
    """A module with no function has no code the poll could compare the file with."""
    project.load("view")
    project.write("consts.py", "LIMIT = 1\n")
    consts = importlib.import_module("hr_app.consts")

    project.edit("consts.py", "LIMIT = 1", "LIMIT = 2")
    project.reloader.track()  # the watcher's poll, after the save
    project.reloader.reload()

    assert sys.modules["hr_app.consts"].LIMIT == 2
    del consts


def test_a_module_off_the_record_is_not_reported_as_a_changed_constructor(project: Project) -> None:
    project.load("styles")
    importlib.import_module("hr_app.view")
    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    project.reloader.track()
    seen: list[type] = []

    project.reloader.reload(before_apply=seen.extend)

    assert seen == []


def test_a_file_the_poll_cannot_compare_leaves_the_poll_running(project: Project) -> None:
    project.load("view")
    fresh = Reloader(project.root)

    with mock.patch.object(reloader_mod, "runs_source", side_effect=ValueError("source has a null byte")):
        fresh.track()

    assert fresh._ran["hr_app.view"] is None


def test_a_save_between_the_import_and_the_first_poll_is_left_off_the_record(project: Project) -> None:
    importlib.import_module("hr_app.view")
    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    fresh = Reloader(project.root)

    fresh.track()  # at startup: no earlier poll to compare the file's time with

    assert fresh._ran["hr_app.view"] is None
    assert fresh._ran["hr_app.styles"] is not None


def test_a_module_saved_before_it_was_put_on_record_is_reexecuted(project: Project) -> None:
    project.load("styles")
    view = importlib.import_module("hr_app.view")
    _service, factory = view.make()

    project.edit("view.py", 'f"{ACCENT} {service', 'f"{ACCENT} at {service')
    result = project.reloader.reload()

    assert result.patched == []
    assert result.reloaded == ["hr_app.view"]
    assert factory().text == "red at 0"


def test_a_module_imported_after_startup_and_not_saved_is_left_alone(project: Project) -> None:
    project.load("styles")
    importlib.import_module("hr_app.view")

    result = project.reloader.reload()

    assert (result.changed, result.patched, result.reloaded) == ([], [], [])


def test_an_edit_that_changes_what_a_body_closes_over_reexecutes_the_module(project: Project) -> None:
    project.write(
        "closure.py",
        "def outer():\n    kept = 1\n    other = 2\n\n    def inner():\n        return kept\n\n    return inner\n",
    )
    closure = project.load("closure")
    inner = closure.outer()

    project.edit("closure.py", "        return kept\n", "        return kept + other\n")
    result = project.reloader.reload()

    assert result.patched == []
    assert result.reloaded == ["hr_app.closure"]
    assert inner() == 1
    assert closure.outer()() == 3


def test_a_patched_module_that_imports_a_kept_function_stays_patched(project: Project) -> None:
    project.write(
        "closure.py",
        "def outer():\n    kept = 1\n    other = 2\n\n    def inner():\n        return kept\n\n    return inner\n",
    )
    project.write("user.py", "from hr_app.closure import outer\n\n\ndef use():\n    return outer()() + 0\n")
    closure = project.load("closure")
    user = project.load("user")
    inner = closure.outer()  # a living closure the edited body does not fit

    project.edit("closure.py", "        return kept\n", "        return kept + other\n")
    project.edit("user.py", "return outer()() + 0", "return outer()() + 10")
    result = project.reloader.reload()

    assert inner() == 1
    assert result.patched == ["hr_app.user"]
    assert result.reloaded == ["hr_app.closure"]
    assert user.use() == 13


def test_a_patched_module_that_imports_a_replaced_class_is_reexecuted_and_not_listed_as_patched(
    project: Project,
) -> None:
    project.write("user.py", "from hr_app.model import Axis\n\n\ndef use():\n    return len(list(Axis)) + 0\n")
    project.load("view")
    user = project.load("user")

    project.edit("model.py", '    X = "x"\n', '    X = "x"\n    Y = "y"\n')
    project.edit("user.py", "+ 0", "+ 10")
    result = project.reloader.reload()

    assert result.patched == []
    assert result.reloaded == ["hr_app.model", "hr_app.user", "hr_app.view"]
    assert user.use() == 12


def test_a_named_factory_is_refetched_and_a_lambda_is_kept(project: Project) -> None:
    view = project.load("view")
    _service, factory = view.make()

    project.edit("styles.py", '"red"', '"blue"')

    assert project.reloader.reload(old_factory=view.make).new_factory is sys.modules["hr_app.view"].make
    project.edit("styles.py", '"blue"', '"green"')
    assert project.reloader.reload(old_factory=factory).new_factory is None


def test_an_added_method_reaches_the_living_service_and_leaves_the_importers_alone(project: Project) -> None:
    view = project.load("view")
    model = project.load("model")
    service, factory = view.make()
    service_class = model.AxisService

    project.edit(
        "model.py",
        "    def position(self",
        "    def total(self) -> int:\n        return sum(self.positions.values()) + 1\n\n    def position(self",
    )
    result = project.reloader.reload()

    assert result.reloaded == ["hr_app.model"]
    assert result.replaced["hr_app.model"] == []
    assert model.AxisService is service_class
    assert service.total() == 1
    assert factory().text == "red 0"


def test_a_new_method_calling_super_reaches_the_kept_class(project: Project) -> None:
    project.write(
        "shapes.py",
        "class Base:\n    def name(self) -> str:\n        return 'base'\n\n\nclass Leaf(Base):\n    pass\n",
    )
    shapes = project.load("shapes")
    leaf = shapes.Leaf()

    project.edit("shapes.py", "    pass\n", "    def name(self) -> str:\n        return 'leaf of ' + super().name()\n")
    project.reloader.reload()

    assert leaf.name() == "leaf of base"


def test_a_module_level_dict_keyed_by_an_enum_member_holds_the_living_member(project: Project) -> None:
    project.edit("model.py", "class AxisService:", "LABELS = {Axis.X: 'x'}\n\n\nclass AxisService:")
    model = project.load("model")
    axis_x = model.Axis.X

    project.edit("model.py", "LABELS = {Axis.X: 'x'}", "LABELS = {Axis.X: 'x-axis'}")
    project.reloader.reload()

    assert model.Axis.X is axis_x
    assert model.LABELS[axis_x] == "x-axis"


def test_a_module_level_instance_is_an_instance_of_the_kept_class(project: Project) -> None:
    project.edit("model.py", "[axis]\n", "[axis]\n\n\nDEFAULT = AxisService()\n")
    model = project.load("model")

    project.edit("model.py", *ADD_A_METHOD)
    project.reloader.reload()

    assert isinstance(model.DEFAULT, model.AxisService)


def test_a_class_attribute_whose_statement_is_unchanged_keeps_its_object(project: Project) -> None:
    project.edit("model.py", "class AxisService:\n", "class AxisService:\n    seen: list = []\n\n")
    model = project.load("model")
    model.AxisService.seen.append("kept")

    project.edit("model.py", *ADD_A_METHOD)
    project.reloader.reload()

    assert model.AxisService.seen == ["kept"]


def test_a_class_attribute_that_reads_a_changed_name_takes_the_new_value(project: Project) -> None:
    project.edit(
        "model.py", "class AxisService:\n", "LIMITS = [5]\n\n\nclass AxisService:\n    limits = list(LIMITS)\n\n"
    )
    model = project.load("model")

    project.edit("model.py", "LIMITS = [5]", "LIMITS = [10]")
    project.reloader.reload()

    assert model.AxisService.limits == [10]


def test_a_class_level_state_keeps_each_instance_value_when_its_statement_changes(project: Project) -> None:
    project.write(
        "counter.py",
        "from nuiitivet.observable.value import State\n\n\nclass Counter:\n    count = State(0)\n",
    )
    counter = project.load("counter")
    living = counter.Counter()
    living.count.value = 3

    project.edit("counter.py", "State(0)", "State(1)")
    project.reloader.reload()

    assert living.count.value == 3
    assert counter.Counter().count.value == 1


def test_an_added_top_level_function_reexecutes_no_importer(project: Project) -> None:
    project.load("view")

    project.edit("model.py", "class Axis(", "def helper() -> int:\n    return 1\n\n\nclass Axis(")
    result = project.reloader.reload()

    assert result.reloaded == ["hr_app.model"]


def test_a_star_import_is_reexecuted_when_a_public_name_changed(project: Project) -> None:
    project.write("star.py", "from hr_app.styles import *  # noqa: F401,F403\n")
    project.load("view")
    star = project.load("star")

    project.edit("styles.py", '"red"', '"blue"')
    result = project.reloader.reload()

    assert "hr_app.star" in result.reloaded
    assert star.ACCENT == "blue"


ITEMS = "from dataclasses import dataclass, field\n\n\n@dataclass\nclass Item:\n    name: str\n    count: int = 0\n"


def test_a_dataclass_gaining_a_method_is_kept(project: Project) -> None:
    project.write("items.py", ITEMS)
    items = project.load("items")
    item = items.Item("a")

    add_label = "count: int = 0\n\n    def label(self) -> str:\n        return self.name.title()\n"
    project.edit("items.py", "count: int = 0\n", add_label)
    result = project.reloader.reload()

    assert result.replaced["hr_app.items"] == []
    assert item.label() == "A"


def test_a_changed_default_reaches_new_objects_and_leaves_old_ones(project: Project) -> None:
    project.write("items.py", ITEMS)
    items = project.load("items")
    item_class = items.Item
    item = items.Item("a")

    project.edit("items.py", "count: int = 0", "count: int = 1")
    result = project.reloader.reload()

    assert result.replaced["hr_app.items"] == []
    assert items.Item is item_class
    assert (item.count, items.Item("b").count) == (0, 1)


def test_an_added_field_with_a_plain_default_is_read_from_the_class_by_old_objects(project: Project) -> None:
    project.write("items.py", ITEMS)
    items = project.load("items")
    item = items.Item("a")

    project.edit("items.py", "count: int = 0\n", "count: int = 0\n    price: int = 5\n")
    result = project.reloader.reload()

    assert result.replaced["hr_app.items"] == []
    assert item.price == 5
    assert item == items.Item("a")
    assert repr(item) == "Item(name='a', count=0, price=5)"
    assert dataclasses.asdict(item) == {"name": "a", "count": 0, "price": 5}
    assert dataclasses.replace(item, price=7).price == 7
    assert items.Item("b", 1, 9).price == 9


def test_an_added_field_on_a_frozen_dataclass_keeps_old_objects_hashable_and_frozen(project: Project) -> None:
    project.write("items.py", ITEMS.replace("@dataclass\n", "@dataclass(frozen=True)\n"))
    items = project.load("items")
    item = items.Item("a")

    project.edit("items.py", "count: int = 0\n", "count: int = 0\n    price: int = 5\n")
    result = project.reloader.reload()

    assert result.replaced["hr_app.items"] == []
    assert item in {items.Item("a")}
    with pytest.raises(dataclasses.FrozenInstanceError):
        item.price = 1
    with pytest.raises(dataclasses.FrozenInstanceError):
        item.other = 1  # not a field: the generated ``__setattr__`` checks the class it closes over
    with pytest.raises(dataclasses.FrozenInstanceError):
        del item.other


def test_a_dataclass_subclass_in_an_importer_takes_the_base_s_new_field(project: Project) -> None:
    project.write("items.py", ITEMS)
    project.write(
        "special.py",
        "from dataclasses import dataclass\n\nfrom hr_app.items import Item\n\n\n"
        "@dataclass\nclass Special(Item):\n    tag: str = ''\n",
    )
    project.load("items")
    special = project.load("special")
    living = special.Special("a")

    project.edit("items.py", "count: int = 0\n", "count: int = 0\n    price: int = 5\n")
    result = project.reloader.reload()

    assert result.reloaded == ["hr_app.items", "hr_app.special"]
    assert special.Special("b", price=3).price == 3
    assert isinstance(living, special.Special)
    assert living.price == 5


def test_an_eq_the_dataclass_body_wrote_survives_the_fold(project: Project) -> None:
    project.write(
        "items.py",
        ITEMS + "\n    def __eq__(self, other: object) -> bool:\n        return True\n",
    )
    items = project.load("items")
    item = items.Item("a")

    project.edit("items.py", "count: int = 0", "count: int = 1")
    project.reloader.reload()

    assert item == items.Item("other")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("count: int = 0\n", "count: int = 0\n    tags: list = field(default_factory=list)\n"),
        ("    name: str\n", "    name: str\n    price: int\n"),
        ("    count: int = 0\n", ""),
        ("    name: str\n    count: int = 0\n", "    count: int = 0\n    name: str = ''\n"),
        ("count: int = 0", "count: float = 0"),
        ("@dataclass\n", "@dataclass(order=True)\n"),
        ("@dataclass\n", ""),
    ],
    ids=[
        "field with a factory",
        "field with no default",
        "removed field",
        "reordered",
        "changed type",
        "parameters",
        "decorator removed",
    ],
)
def test_a_dataclass_change_old_objects_cannot_take_is_replaced(project: Project, old: str, new: str) -> None:
    project.write("items.py", ITEMS)
    items = project.load("items")
    item_class = items.Item

    project.edit("items.py", old, new)
    result = project.reloader.reload()

    assert [ref() for ref in result.replaced["hr_app.items"]] == [item_class]


def test_a_field_added_to_a_slots_dataclass_is_replaced(project: Project) -> None:
    project.write("items.py", ITEMS.replace("@dataclass\n", "@dataclass(slots=True)\n"))
    items = project.load("items")
    item_class = items.Item

    project.edit("items.py", "count: int = 0\n", "count: int = 0\n    price: int = 5\n")
    result = project.reloader.reload()

    assert [ref() for ref in result.replaced["hr_app.items"]] == [item_class]


def test_a_changed_default_factory_reaches_new_objects(project: Project) -> None:
    with_tags = "count: int = 0\n    tags: list = field(default_factory=list)\n"
    project.write("items.py", ITEMS.replace("count: int = 0\n", with_tags))
    items = project.load("items")

    project.edit("items.py", "default_factory=list", "default_factory=lambda: ['new']")
    result = project.reloader.reload()

    assert result.replaced["hr_app.items"] == []
    assert items.Item("b").tags == ["new"]


@pytest.mark.parametrize(
    "header",
    [
        "class Meta(type):\n    pass\n\n\nclass Thing(metaclass=Meta):\n",
        "import functools\n\n\n@functools.total_ordering\nclass Thing:\n"
        "    def __lt__(self, other: object) -> bool:\n        return False\n\n",
    ],
    ids=["third-party metaclass", "class decorator"],
)
def test_a_class_the_fold_cannot_vouch_for_is_replaced(project: Project, header: str) -> None:
    project.write("thing.py", header + "    def a(self) -> int:\n        return 1\n")
    thing = project.load("thing")
    old_class = thing.Thing

    project.edit("thing.py", "    def a(self)", "    def b(self) -> int:\n        return 2\n\n    def a(self)")
    result = project.reloader.reload()

    assert [ref() for ref in result.replaced["hr_app.thing"]] == [old_class]
    assert thing.Thing is not old_class
    assert thing.Thing().b() == 2


def test_a_module_that_imports_the_module_whole_is_reexecuted_when_a_name_changed(project: Project) -> None:
    project.write("card.py", "import hr_app.styles\n\nCOLOR = hr_app.styles.ACCENT\n")
    card = project.load("card")

    project.edit("styles.py", '"red"', '"blue"')
    result = project.reloader.reload()

    assert "hr_app.card" in result.reloaded
    assert card.COLOR == "blue"


def test_a_def_that_takes_over_an_alias_leaves_the_aliased_function_alone(project: Project) -> None:
    project.write("alias.py", "def a():\n    return 1\n\n\nb = a\n")
    alias = project.load("alias")

    project.edit("alias.py", "b = a\n", "def b():\n    return 2\n")
    project.reloader.reload()

    assert (alias.a(), alias.b()) == (1, 2)


def test_a_class_attribute_left_without_a_value_is_removed(project: Project) -> None:
    project.write("cfg.py", "class Cfg:\n    retries: int = 3\n")
    cfg = project.load("cfg")

    project.edit("cfg.py", "retries: int = 3", "retries: int")
    project.reloader.reload()

    assert not hasattr(cfg.Cfg, "retries")


def test_a_class_attribute_that_calls_an_edited_function_takes_the_new_value(project: Project) -> None:
    project.write(
        "made.py", "def make_items() -> list:\n    return [1, 2]\n\n\nclass Model:\n    items = make_items()\n"
    )
    made = project.load("made")

    project.edit("made.py", "return [1, 2]", "return [1, 2, 3]")
    project.edit("made.py", "    items = make_items()\n", "    items = make_items()\n    size = 3\n")
    project.reloader.reload()

    assert made.Model.items == [1, 2, 3]


def test_a_decorated_function_is_the_object_its_decorator_registered(project: Project) -> None:
    project.write("registry.py", "HANDLERS = {}\n\n\ndef register(f):\n    HANDLERS[f.__name__] = f\n    return f\n")
    project.write(
        "handlers.py",
        "from hr_app.registry import register\n\n\n@register\ndef handler() -> int:\n    return 1\n",
    )
    registry = project.load("registry")
    handlers = project.load("handlers")

    project.edit("handlers.py", "    return 1\n", "    return 2\n\n\nLIMIT = 3\n")
    project.reloader.reload()

    assert handlers.handler is registry.HANDLERS["handler"]
    assert handlers.handler() == 2


def test_a_class_a_base_registers_on_creation_is_replaced(project: Project) -> None:
    project.write(
        "plugins.py",
        "class Base:\n    registry: dict = {}\n\n    def __init_subclass__(cls) -> None:\n"
        "        Base.registry[cls.__name__] = cls\n\n\n"
        "class Impl(Base):\n    def __init__(self) -> None:\n        super().__init__()\n",
    )
    plugins = project.load("plugins")
    old_impl = plugins.Impl

    add_run = "super().__init__()\n\n    def run(self) -> int:\n        return 1\n"
    project.edit("plugins.py", "super().__init__()\n", add_run)
    result = project.reloader.reload()

    assert [ref() for ref in result.replaced["hr_app.plugins"]] == [old_impl]
    assert plugins.Base.registry["Impl"] is plugins.Impl
    assert plugins.Base.registry["Impl"]().run() == 1


def test_an_added_eq_makes_the_kept_class_unhashable(project: Project) -> None:
    project.write("plain.py", "class Plain:\n    pass\n")
    plain = project.load("plain")

    project.edit("plain.py", "    pass\n", "    def __eq__(self, other: object) -> bool:\n        return True\n")
    project.reloader.reload()

    assert plain.Plain.__hash__ is None


def test_a_tuple_whose_elements_changed_type_is_not_put_back(project: Project) -> None:
    project.write("size.py", "SIZE = (1, 2)\n")
    size = project.load("size")

    project.edit("size.py", "(1, 2)", "(1.0, 2.0)")
    project.reloader.reload()

    assert [type(n) for n in size.SIZE] == [float, float]


def test_a_name_a_class_body_binds_in_a_loop_takes_the_new_value(project: Project) -> None:
    project.write("loop.py", "class K:\n    for _n in ('a',):\n        pass\n")
    loop = project.load("loop")

    project.edit("loop.py", "('a',)", "('b',)")
    project.reloader.reload()

    assert loop.K._n == "b"


def _reload_reporting(project: Project) -> tuple[Any, dict[str, Any]]:
    """Reload, taking the living objects as the controller does, and report the edits that do not run yet."""
    before: list[LivingObjects] = []
    result = project.reloader.reload(before_apply=lambda classes: before.append(LivingObjects(classes)))
    return result, DeferredEdits(result.rewritten, before=before[0] if before else None).report()


def test_a_kept_init_whose_objects_are_alive_is_reported(project: Project) -> None:
    view = project.load("view")
    project.load("model")
    service, _factory = view.make()

    project.edit("model.py", *ADD_A_METHOD)
    project.edit("model.py", "{Axis.X: 0}", "{Axis.X: 1}")
    result, report = _reload_reporting(project)

    assert result.reloaded == ["hr_app.model"]
    assert report == {"hr_app.model.AxisService.__init__": 1}
    del service


def test_an_object_the_reexecution_made_again_does_not_count_for_its_init(project: Project) -> None:
    project.edit("model.py", "[axis]\n", "[axis]\n\n\nDEFAULT = AxisService()\n")
    project.load("model")

    project.edit("model.py", *ADD_A_METHOD)
    project.edit("model.py", "{Axis.X: 0}", "{Axis.X: 1}")
    _result, report = _reload_reporting(project)

    assert report == {}


def test_a_factory_defined_in_a_class_is_refetched_as_itself(project: Project) -> None:
    project.write("screens.py", "class Screens:\n    @staticmethod\n    def home() -> int:\n        return 1\n")
    screens = project.load("screens")

    project.edit("screens.py", "        return 1\n", "        return 2\n\n    LIMIT = 3\n")
    result = project.reloader.reload(old_factory=screens.Screens.home)

    assert result.new_factory is not None
    assert result.new_factory() == 2


# An edit outside a body that moves every line below it: it re-executes the view.
SHIFT_THE_VIEW = ("\n\nclass AxisViewModel", "\nLABEL = 1\n\n\nclass AxisViewModel")
EDIT_THE_LAMBDA = ("(lambda: AxisViewModel(service))", "(lambda: (AxisViewModel(service), 'edited'))")


def test_a_lambda_made_before_a_save_that_moved_its_lines_takes_the_next_edit(project: Project) -> None:
    view = project.load("view")
    _service, factory = view.make()

    project.edit("view.py", *SHIFT_THE_VIEW)
    assert project.reloader.reload(old_factory=factory).reloaded == ["hr_app.view"]
    project.edit("view.py", *EDIT_THE_LAMBDA)
    project.reloader.reload(old_factory=factory)

    assert factory()[1] == "edited"


def test_a_lambda_edited_in_a_save_that_reexecutes_its_module_takes_the_edit(project: Project) -> None:
    view = project.load("view")
    _service, factory = view.make()

    project.edit("view.py", *SHIFT_THE_VIEW)
    project.edit("view.py", *EDIT_THE_LAMBDA)
    assert project.reloader.reload(old_factory=factory).reloaded == ["hr_app.view"]

    assert factory()[1] == "edited"


def test_a_lambda_whose_edit_closes_over_another_variable_keeps_its_code(project: Project) -> None:
    view = project.load("view")
    _service, factory = view.make()

    project.edit("view.py", *SHIFT_THE_VIEW)
    project.edit("view.py", "    service = AxisService()\n", "    service = AxisService()\n    label = 'x'\n")
    project.edit("view.py", "(lambda: AxisViewModel(service))", "(lambda: (AxisViewModel(service), label))")
    project.reloader.reload(old_factory=factory)

    assert isinstance(factory(), sys.modules["hr_app.view"].AxisViewModel)


def test_a_method_of_a_replaced_class_keeps_its_code_for_the_old_objects(project: Project) -> None:
    header = "class Meta(type):\n    pass\n\n\nclass Thing(metaclass=Meta):\n"
    project.write("thing.py", header + "    def a(self) -> int:\n        return 1\n")
    thing = project.load("thing")
    old = thing.Thing()

    project.edit("thing.py", "        return 1\n", "        return 2\n\n    LIMIT = 3\n")
    project.reloader.reload()

    assert old.a() == 1
    assert thing.Thing().a() == 2


# A lambda added before the factory: by order alone, the factory would take its code.
ADD_A_LAMBDA_FIRST = (
    "    service = AxisService()\n",
    "    service = AxisService()\n    peek = (lambda: service)\n    peek()\n",
)


@pytest.mark.parametrize("shift", [False, True], ids=["body edit", "re-execution"])
def test_a_lambda_added_beside_a_living_one_does_not_hand_it_its_code(project: Project, shift: bool) -> None:
    view = project.load("view")
    _service, factory = view.make()

    if shift:
        project.edit("view.py", *SHIFT_THE_VIEW)
    project.edit("view.py", *ADD_A_LAMBDA_FIRST)
    project.reloader.reload(old_factory=factory)

    assert isinstance(factory(), sys.modules["hr_app.view"].AxisViewModel)


def test_a_method_of_a_class_made_in_a_function_keeps_its_code_for_the_old_objects(project: Project) -> None:
    project.write(
        "local.py",
        "def make():\n    class Thing:\n        def a(self) -> int:\n            return 1\n\n    return Thing()\n",
    )
    local = project.load("local")
    old = local.make()

    project.edit("local.py", "            return 1\n", "            return 2\n")
    project.edit("local.py", "def make():", "LIMIT = 3\n\n\ndef make():")
    project.reloader.reload()

    assert old.a() == 1
    assert local.make().a() == 2


def test_a_lambda_of_a_replaced_class_body_keeps_its_code_for_the_old_objects(project: Project) -> None:
    header = "class Meta(type):\n    pass\n\n\nclass Thing(metaclass=Meta):\n"
    project.write("thing.py", header + "    key = lambda self: 1\n")
    thing = project.load("thing")
    old = thing.Thing()

    project.edit("thing.py", "    key = lambda self: 1\n", "    key = lambda self: 2\n    LIMIT = 3\n")
    project.reloader.reload()

    assert old.key() == 1
    assert thing.Thing().key() == 2


def test_a_closure_a_decorator_renamed_takes_the_edit_after_a_reexecution(project: Project) -> None:
    project.write(
        "deco.py",
        "import functools\n\n\ndef deco(fn):\n    @functools.wraps(fn)\n    def wrapper():\n"
        "        return (fn(), 'a')\n\n    return wrapper\n\n\n@deco\ndef handler():\n    return 1\n",
    )
    deco = project.load("deco")
    held = deco.handler

    project.edit("deco.py", "(fn(), 'a')", "(fn(), 'b')")
    project.edit("deco.py", "import functools\n", "import functools\n\nLIMIT = 3\n")
    project.reloader.reload()

    assert held()[1] == "b"


def test_an_edited_lambda_beside_an_added_one_takes_the_edit(project: Project) -> None:
    project.write(
        "pair.py",
        "def make():\n    on_a = lambda: 1\n    on_b = lambda: 2\n    return on_a, on_b\n",
    )
    pair = project.load("pair")
    on_a, on_b = pair.make()

    project.edit("pair.py", "on_a = lambda: 1", "on_a = lambda: 10")
    project.edit("pair.py", "    return on_a, on_b\n", "    on_c = lambda: 3\n    return on_a, on_b, on_c\n")
    project.reloader.reload()

    assert (on_a(), on_b()) == (10, 2)
