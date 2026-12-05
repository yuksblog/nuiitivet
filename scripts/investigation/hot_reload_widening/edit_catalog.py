"""Run a catalog of edit kinds through the real Reloader and classify each outcome.

Outcome per case:
  patched      - patched in place, the living object shows the edit
  reexec-ok    - re-executed, no stale instances, nothing asks for a restart
  restart      - re-executed, stale instances reported (restart asked); the living object misses the edit
  false-alarm  - restart asked, but the living object already shows the edit
  SILENT       - nothing asks for a restart, yet the living object misses the edit
"""

from __future__ import annotations

import importlib
import shutil
import sys
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from nuiitivet.dev.patcher import DeferredEdits, LivingObjects, count_instances
from nuiitivet.dev.reloader import Reloader
from nuiitivet.widgeting.widget import Widget

MODEL = textwrap.dedent('''\
    import enum
    import functools
    from abc import ABC, abstractmethod
    from dataclasses import dataclass
    from typing import NamedTuple, Protocol

    LIMIT = 5


    class Axis(enum.Enum):
        X = "x"


    @dataclass
    class Item:
        name: str
        count: int = 0


    class Point(NamedTuple):
        x: int


    class Slotted:
        __slots__ = ("a",)

        def __init__(self) -> None:
            self.a = 1


    class Runner(Protocol):
        def run(self) -> int: ...


    class Base(ABC):
        @abstractmethod
        def run(self) -> int: ...


    class AbcService(Base):
        def run(self) -> int:
            return 1


    class Plain:
        kind = "plain"
        registry: list = []

        def __init__(self) -> None:
            self.count = 0

        def value(self) -> int:
            return 1

        def limit(self) -> int:
            return LIMIT

        def scaled(self) -> int:
            a = 2
            b = 3

            def g(x: int) -> int:
                return x * a

            return g(1)

        def label(self, axis: Axis) -> str:
            return LABELS[axis]


    LABELS = {Axis.X: "x"}
    DEFAULT = Plain()
''')

SERVICE = textwrap.dedent('''\
    from PKG.model import LIMIT, Item, Plain


    class Repo:
        def __init__(self) -> None:
            self.items = [Item("a")]

        def limit(self) -> int:
            return LIMIT


    class Special(Plain):
        pass


    def poll():
        while True:
            yield 1
''')

APP = textwrap.dedent('''\
    from PKG.model import AbcService, Axis, Item, Plain, Point, Slotted
    from PKG.service import Repo, Special, poll


    def main(after) -> dict:
        live = {}
        live["plain"] = Plain()
        live["abc"] = AbcService()
        live["item"] = Item("a")
        live["point"] = Point(1)
        live["slotted"] = Slotted()
        live["axis"] = Axis.X
        live["repo"] = Repo()
        live["plain"].registry.append("kept")
        live["special"] = Special()
        live["cb"] = live["plain"].value
        live["loop"] = poll()
        next(live["loop"])
        after(live)
        return live
''')

VIEW = textwrap.dedent('''\
    from PKG.model import Plain


    class Panel:
        def label(self) -> str:
            return "panel"
''')


@dataclass
class Case:
    key: str
    what: str
    file: str
    old: str
    new: str
    # Given the living objects and the modules after the reload, True when the living object shows the edit.
    shows: Callable[[dict[str, Any], dict[str, Any]], bool]


def _try(fn: Callable[[], bool]) -> bool:
    try:
        return bool(fn())
    except Exception:
        return False


M = "model.py"
CASES = [
    Case("body", "method body", M, "def value(self) -> int:\n        return 1", "def value(self) -> int:\n        return 2",
         lambda l, m: l["plain"].value() == 2),
    Case("blank-lines", "blank lines above a class (every line shifts)", M, "\n\nclass Plain:", "\n\n\n\n\nclass Plain:",
         lambda l, m: l["plain"].value() == 1),
    Case("add-method", "add a method", M, "    def limit(self)", "    def extra(self) -> int:\n        return 7\n\n    def limit(self)",
         lambda l, m: _try(lambda: l["plain"].extra() == 7)),
    Case("add-method-super", "add a method that calls super()", M, "    def limit(self)",
         "    def __repr__(self) -> str:\n        return 'P' + super().__repr__()[:0]\n\n    def limit(self)",
         lambda l, m: repr(l["plain"]) == "P"),
    Case("remove-method", "remove a method", M, "    def value(self) -> int:\n        return 1\n\n", "",
         lambda l, m: not hasattr(l["plain"], "value")),
    Case("signature", "add a parameter with a default", M, "def value(self) -> int:\n        return 1",
         "def value(self, k: int = 1) -> int:\n        return k", lambda l, m: _try(lambda: l["plain"].value(3) == 3)),
    Case("annotation", "change a return annotation only", M, "def value(self) -> int:", "def value(self) -> float:",
         lambda l, m: l["plain"].value.__annotations__.get("return") in (float, "float")),
    Case("class-attr", "change a class attribute literal", M, 'kind = "plain"', 'kind = "fancy"',
         lambda l, m: l["plain"].kind == "fancy"),
    Case("add-class-attr", "add a class attribute literal", M, 'kind = "plain"', 'kind = "plain"\n    size = 3',
         lambda l, m: _try(lambda: l["plain"].size == 3)),
    Case("add-property", "add a property", M, "    def limit(self)",
         "    @property\n    def double(self) -> int:\n        return 2\n\n    def limit(self)",
         lambda l, m: _try(lambda: l["plain"].double == 2)),
    Case("add-cache", "add a functools.cache method", M, "    def limit(self)",
         "    @functools.cache\n    def cached(self) -> int:\n        return 4\n\n    def limit(self)",
         lambda l, m: _try(lambda: l["plain"].cached() == 4)),
    Case("closure", "inner function closes over another variable", M, "return x * a", "return x * b",
         lambda l, m: l["plain"].scaled() == 3),
    Case("init-body", "__init__ body sets a new attribute", M, "self.count = 0", "self.count = 0\n        self.extra = 9",
         lambda l, m: _try(lambda: l["plain"].extra == 9)),
    Case("constant", "module constant read through the module's globals", M, "LIMIT = 5", "LIMIT = 10",
         lambda l, m: l["plain"].limit() == 10),
    Case("constant-imported", "module constant read by an importer (from m import NAME)", M, "LIMIT = 5", "LIMIT = 10",
         lambda l, m: l["repo"].limit() == 10),
    Case("add-import", "add an import line", M, "import enum\n", "import enum\nimport math\n",
         lambda l, m: l["plain"].value() == 1),
    Case("add-function", "add a top-level function", M, "LIMIT = 5\n", "LIMIT = 5\n\n\ndef helper() -> int:\n    return 1\n",
         lambda l, m: l["plain"].value() == 1),
    Case("enum-member", "add an Enum member", M, 'X = "x"', 'X = "x"\n    Y = "y"',
         lambda l, m: l["axis"] is m["model"].Axis.X and len(list(m["model"].Axis)) == 2),
    Case("enum-method", "add a method to an Enum", M, 'X = "x"', 'X = "x"\n\n    def up(self) -> str:\n        return "u"',
         lambda l, m: _try(lambda: l["axis"].up() == "u")),
    Case("dc-field", "add a dataclass field with a default", M, "count: int = 0", "count: int = 0\n    price: int = 0",
         lambda l, m: isinstance(l["item"], m["model"].Item) and _try(lambda: m["model"].Item("b", price=5).price == 5)),
    Case("dc-method", "add a method to a dataclass", M, "count: int = 0", "count: int = 0\n\n    def total(self) -> int:\n        return 1",
         lambda l, m: _try(lambda: l["item"].total() == 1)),
    Case("dc-default", "change a dataclass field default", M, "count: int = 0", "count: int = 1",
         lambda l, m: m["model"].Item("b").count == 1 and isinstance(l["item"], m["model"].Item)),
    Case("namedtuple", "add a NamedTuple field", M, "    x: int\n", "    x: int\n    y: int = 0\n",
         lambda l, m: _try(lambda: l["point"].y == 0)),
    Case("slots", "add a __slots__ entry", M, '__slots__ = ("a",)', '__slots__ = ("a", "b")',
         lambda l, m: _try(lambda: setattr(l["slotted"], "b", 1) is None)),
    Case("abc-body", "method body in an ABC subclass", M, "def run(self) -> int:\n        return 1", "def run(self) -> int:\n        return 2",
         lambda l, m: l["abc"].run() == 2),
    Case("abc-add", "add a method to an ABC subclass", M, "        return 1\n\n\nclass Plain",
         "        return 1\n\n    def stop(self) -> int:\n        return 0\n\n\nclass Plain",
         lambda l, m: _try(lambda: l["abc"].stop() == 0)),
    Case("protocol-add", "add a method to a Protocol", M, "class Runner(Protocol):\n    def run(self) -> int: ...",
         "class Runner(Protocol):\n    def run(self) -> int: ...\n\n    def stop(self) -> int: ...",
         lambda l, m: l["plain"].value() == 1),
    Case("cascade", "add a method to Item; Repo in service.py is untouched", M, "count: int = 0",
         "count: int = 0\n\n    def total(self) -> int:\n        return 1",
         lambda l, m: isinstance(l["repo"], m["service"].Repo) and _try(lambda: l["repo"].items[0].total() == 1)),
    Case("main-body", "main() body adds a living object", "app.py", 'live["repo"] = Repo()', 'live["repo"] = Repo()\n    live["extra"] = 1',
         lambda l, m: "extra" in l),
    Case("bound-callback", "add a method and edit value(); a stored bound method value is called", M,
         "def value(self) -> int:\n        return 1",
         "def value(self) -> int:\n        return 2\n\n    def extra(self) -> int:\n        return 7",
         lambda l, m: l["cb"]() == 2),
    Case("running-loop", "body of a generator loop that is already running", "service.py", "yield 1", "yield 2",
         lambda l, m: next(l["loop"]) == 2),
    Case("enum-container", "add a method to Plain; a module-level dict keyed by an Enum member", M, "    def limit(self)",
         "    def extra(self) -> int:\n        return 7\n\n    def limit(self)",
         lambda l, m: _try(lambda: l["plain"].label(l["axis"]) == "x" and m["model"].LABELS[m["model"].Axis.X] == "x")),
    Case("module-instance", "add a method to Plain; a module-level instance of Plain", M, "    def limit(self)",
         "    def extra(self) -> int:\n        return 7\n\n    def limit(self)",
         lambda l, m: isinstance(m["model"].DEFAULT, m["model"].Plain) and _try(lambda: l["plain"].extra() == 7)),
    Case("class-state", "add a method to Plain; a class-level list living instances appended to", M, "    def limit(self)",
         "    def extra(self) -> int:\n        return 7\n\n    def limit(self)",
         lambda l, m: m["model"].Plain.registry == ["kept"] and _try(lambda: l["plain"].extra() == 7)),
    Case("subclass", "add a method to Plain; a living instance of a subclass in an importer", M, "    def limit(self)",
         "    def extra(self) -> int:\n        return 7\n\n    def limit(self)",
         lambda l, m: _try(lambda: l["special"].extra() == 7) and isinstance(l["special"], m["model"].Plain)),
    Case("view-add-method", "add a method to a class nothing keeps alive", "view.py", '        return "panel"',
         '        return "panel"\n\n    def other(self) -> str:\n        return "o"',
         lambda l, m: _try(lambda: m["view"].Panel().other() == "o")),
]


def run_case(case: Case, index: int, reloader_cls: type = Reloader) -> dict[str, Any]:
    pkg = f"cat{index}_{case.key.replace('-', '_')}"
    root = Path(tempfile.mkdtemp(prefix="edit_catalog_"))
    (root / pkg).mkdir()
    files = {"__init__.py": "", "model.py": MODEL, "service.py": SERVICE, "app.py": APP, "view.py": VIEW}
    for name, source in files.items():
        (root / pkg / name).write_text(source.replace("PKG", pkg), encoding="utf-8")
    sys.path.insert(0, str(root))
    try:
        app = importlib.import_module(f"{pkg}.app")
        importlib.import_module(f"{pkg}.view")
        reloader = reloader_cls(root)
        reloader.track()
        out: dict[str, Any] = {}

        def after(live: dict[str, Any]) -> None:
            path = root / pkg / case.file
            source = path.read_text(encoding="utf-8")
            assert case.old in source, (case.key, case.old)
            path.write_text(source.replace(case.old, case.new, 1), encoding="utf-8")
            try:
                before: list[Any] = []
                result = reloader.reload(before_apply=lambda classes: before.append(LivingObjects(classes)))
            except Exception as exc:  # noqa: BLE001
                out.update(outcome=f"ERROR {type(exc).__name__}: {exc}", patched=[], reloaded=[], stale={}, notes=[])
                return
            classes = [
                ref
                for name in result.reloaded
                for ref in result.replaced.get(name, ())
                if (cls := ref()) is not None and not issubclass(cls, Widget)
            ]
            stale = {f"{c.__module__.split('.')[-1]}.{c.__qualname__}": n for c, n in count_instances(classes).items()}
            modules = {short: sys.modules[f"{pkg}.{short}"] for short in ("model", "service", "app", "view")}
            shows = case.shows(live, modules)
            deferred = DeferredEdits(result.rewritten, before=before[0] if before else None).report()
            notes = list(getattr(result, "notes", [])) or [f"{k}: {v}" for k, v in deferred.items()]
            if stale:
                outcome = "false-alarm" if shows else "restart"
            elif not shows:
                outcome = "silent+note" if notes else "SILENT"
            else:
                outcome = "patched" if not result.reloaded else "reexec-ok"
            short = lambda names: [n.split(".")[-1] for n in names]  # noqa: E731
            out.update(outcome=outcome, patched=short(result.patched), reloaded=short(result.reloaded),
                       stale=stale, notes=notes)

        app.main(after)
        out["case"] = case
        return out
    finally:
        sys.path.remove(str(root))
        for name in [n for n in sys.modules if n == pkg or n.startswith(pkg + ".")]:
            del sys.modules[name]
        shutil.rmtree(root, ignore_errors=True)


def run_all(reloader_cls: type = Reloader) -> list[dict[str, Any]]:
    return [run_case(case, i, reloader_cls) for i, case in enumerate(CASES)]


def main() -> None:
    rows = run_all()
    width = max(len(r["case"].key) for r in rows)
    for r in rows:
        stale = ", ".join(f"{k} x{v}" for k, v in sorted(r["stale"].items())) or "-"
        print(f"{r['case'].key:<{width}}  {r['outcome']:<11}  patched={','.join(r['patched']) or '-':<6} "
              f"reexec={','.join(r['reloaded']) or '-':<22} stale={stale}")


if __name__ == "__main__":
    main()
