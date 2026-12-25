"""Give living functions the code of an edited source, count living instances of classes, and find edits
that do not run yet."""

from __future__ import annotations

import ast
import difflib
import gc
import linecache
import sys
import weakref
from contextlib import contextmanager
from types import AsyncGeneratorType, CodeType, CoroutineType, FrameType, FunctionType, GeneratorType, ModuleType
from typing import Any, Callable, Collection, Iterable, Iterator, Optional, Union

from nuiitivet.runtime.gc_pacing import heap_frozen


class Unpatchable(Exception):
    """The edited source cannot replace the code of the living functions."""


def patch_bodies(module: ModuleType, old_source: str, new_source: str) -> list[tuple[FunctionType, CodeType]]:
    """Give every living function defined in ``module``'s file the code ``new_source`` compiles to.

    A function is matched to its new code by its place in ``old_source``: the
    same name, in the same order, under the same enclosing definitions. Closures
    and lambdas made before the call are functions like any other. A function
    whose definition has no counterpart keeps its code, and so does each one
    whose name the edit added to or removed from its enclosing definition,
    such as a lambda beside a new lambda.

    Args:
        module: The module whose file was edited.
        old_source: The source the module last ran with.
        new_source: The edited source. It differs from ``old_source`` only
            inside def bodies.

    Returns:
        Each function object that took new code, with the code it ran before.

    Raises:
        Unpatchable: ``old_source`` is not what the module's functions run, or
            an edited body closes over different variables. Nothing was changed.
    """
    filename = str(module.__file__)
    pairs = _paired_codes(filename, old_source, new_source)
    for function in _own_functions(module):
        if function.__code__.co_filename == filename and function.__code__ not in pairs:
            raise Unpatchable(f"{function.__qualname__} does not run the source on record")
    return _rewrite_living(filename, pairs, strict=True)


def patch_closures(module: ModuleType, old_source: str, new_source: str) -> list[tuple[FunctionType, CodeType]]:
    """After a re-execution, give each living closure and lambda still on ``old_source`` its code in ``new_source``.

    The re-execution gives the functions the module binds their new code, but
    not a function made by running code, such as a ``lambda`` made in
    ``main()``. Such a function is matched as :func:`patch_bodies` matches it.
    One whose new code closes over other variables keeps its code, and so
    does every function a ``def`` binds at module or class level.

    Args:
        module: The module just re-executed.
        old_source: The source the module ran with before the re-execution.
        new_source: The source the re-execution ran.

    Returns:
        Each function object that took new code, with the code it ran before.
    """
    filename = str(module.__file__)
    return _rewrite_living(filename, _paired_codes(filename, old_source, new_source), strict=False, only=_made_by_code)


def _made_by_code(function: FunctionType) -> bool:
    """Whether running a function made ``function``: a lambda or a def in its body, not one in a class body.

    Read from the code, which a decorator's ``functools.wraps`` leaves alone.
    """
    parts = function.__code__.co_qualname.split(".")
    return len(parts) > 1 and parts[-2] == "<locals>"


def _paired_codes(filename: str, old_source: str, new_source: str) -> dict[CodeType, CodeType]:
    pairs: dict[CodeType, CodeType] = {}
    # dont_inherit: this module's own __future__ flags would change the compiled code.
    _pair_codes(
        compile(old_source, filename, "exec", dont_inherit=True),
        compile(new_source, filename, "exec", dont_inherit=True),
        pairs,
    )
    return pairs


def _rewrite_living(
    filename: str,
    pairs: dict[CodeType, CodeType],
    *,
    strict: bool,
    only: Optional[Callable[[FunctionType], bool]] = None,
) -> list[tuple[FunctionType, CodeType]]:
    """Give each living function of ``filename`` whose code ``pairs`` maps its new code.

    With ``strict``, a function whose new code closes over other variables
    raises :class:`Unpatchable` before any is changed; without it, that
    function keeps its code. A function ``only`` refuses keeps its code.
    """
    targets: list[tuple[FunctionType, CodeType]] = []
    with _thawed():
        objects = gc.get_objects()
    for obj in objects:
        if type(obj) is not FunctionType or obj.__code__.co_filename != filename:
            continue
        if only is not None and not only(obj):
            continue
        code = obj.__code__
        new = pairs.get(code)
        if new is None or new == code:
            continue
        if new.co_freevars != code.co_freevars:
            if strict:
                raise Unpatchable(f"{code.co_qualname} closes over {new.co_freevars}, not {code.co_freevars}")
            continue
        targets.append((obj, new))
    rewritten = [(function, function.__code__) for function, _new in targets]
    for function, new in targets:
        function.__code__ = new
    linecache.checkcache(filename)
    return rewritten


def runs_source(module: ModuleType, source: str) -> bool:
    """Whether the functions ``module`` binds run the code ``source`` compiles to.

    Args:
        module: A loaded module.
        source: A candidate for the source the module ran with.
    """
    filename = str(module.__file__)
    try:
        codes = _nested_codes(compile(source, filename, "exec", dont_inherit=True))
    except SyntaxError:
        return False
    return all(
        function.__code__ in codes
        for function in _own_functions(module)
        if function.__code__.co_filename == filename
    )


def count_instances(classes: Iterable["weakref.ref[type]"]) -> dict[type, int]:
    """Count the living objects whose type is exactly one of ``classes``.

    Unreachable cycles are collected first, so an object nothing holds is not
    counted, and neither is a class nothing holds. An instance held only by its
    own class, such as an Enum member nobody uses, is not counted either.

    Args:
        classes: References to the classes to look for. A subclass's instances
            are not counted.

    Returns:
        The count per class, for the classes with at least one instance.
    """
    with _thawed():
        gc.collect()
        wanted = {cls for ref in classes if (cls := ref()) is not None}
        if not wanted:
            return {}
        found: dict[type, list[object]] = {}
        for obj in gc.get_objects():
            if type(obj) in wanted:
                found.setdefault(type(obj), []).append(obj)
        counts = {cls: _held_from_outside(cls, instances) for cls, instances in found.items()}
        return {cls: count for cls, count in counts.items() if count}


def _held_from_outside(cls: type, instances: list[object]) -> int:
    """How many of ``instances`` something other than ``cls`` holds.

    When one of the instances the class holds is also held from outside, they all count.
    """
    containers: list[Any] = [referent for referent in gc.get_referents(cls) if isinstance(referent, dict)]
    containers += [
        value for owner in list(containers) for value in owner.values() if isinstance(value, (dict, list, tuple, set))
    ]
    own = [obj for container in containers for obj in gc.get_referents(container) if type(obj) is cls]
    if not own:
        return len(instances)
    ours = {id(container) for container in containers} | {id(instances), id(own)}
    outside = [
        referrer
        for referrer in gc.get_referrers(*own)
        if id(referrer) not in ours and not isinstance(referrer, FrameType)
    ]
    return len(instances) if outside else len(instances) - len({id(obj) for obj in own})


def _pair_codes(old: CodeType, new: CodeType, pairs: dict[CodeType, CodeType]) -> None:
    """Map each code object nested in ``old`` to the one in ``new`` with the same name and order.

    Where the edit added or removed one of a name, such as a ``<lambda>``,
    the two lists are aligned on the codes the edit left alone: by order
    alone, a lambda would take the code of its neighbour. An edited code
    between two that were left alone pairs with the one edited code in the
    same place; where the counts there differ, those codes stay unpaired.
    """
    old_codes = _codes_by_name(old)
    for name, new_codes in _codes_by_name(new).items():
        before = old_codes.get(name, [])
        for old_code, new_code in _aligned(before, new_codes):
            pairs[old_code] = new_code
            _pair_codes(old_code, new_code, pairs)


def _aligned(old: list[CodeType], new: list[CodeType]) -> list[tuple[CodeType, CodeType]]:
    if len(old) == len(new):
        return list(zip(old, new))
    matcher = difflib.SequenceMatcher(None, [_own_part(c) for c in old], [_own_part(c) for c in new], autojunk=False)
    found: list[tuple[CodeType, CodeType]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            found += zip(old[i1:i2], new[j1:j2])
    return found


def _codes_by_name(code: CodeType) -> dict[str, list[CodeType]]:
    found: dict[str, list[CodeType]] = {}
    for const in code.co_consts:
        if isinstance(const, CodeType):
            found.setdefault(const.co_name, []).append(const)
    return found


def _nested_codes(code: CodeType) -> set[CodeType]:
    found: set[CodeType] = set()
    for const in code.co_consts:
        if isinstance(const, CodeType):
            found.add(const)
            found |= _nested_codes(const)
    return found


def _own_functions(module: ModuleType) -> list[FunctionType]:
    """The plain functions the module binds, at its top level and in its classes."""
    found: list[FunctionType] = []
    for value in list(vars(module).values()):
        if isinstance(value, FunctionType) and value.__module__ == module.__name__:
            found.append(value)
        elif isinstance(value, type) and value.__module__ == module.__name__:
            found.extend(member for member in vars(value).values() if isinstance(member, FunctionType))
    return found


@contextmanager
def _thawed() -> Iterator[None]:
    """Run with nothing frozen: a frozen object is neither listed nor collected.

    The heap is frozen again only when the GC pacer had frozen it. An
    interpreter can start with frozen objects of its own, and freezing for
    those would freeze the whole heap of an app whose pacer has not.
    """
    refreeze = heap_frozen()
    if gc.get_freeze_count() > 0:
        gc.unfreeze()
    try:
        yield
    finally:
        if refreeze:
            gc.freeze()


def changed_constructors(module: ModuleType, old_source: str, new_source: str) -> list[type]:
    """The classes of ``module`` whose own ``__init__`` differs between the two sources, line numbers aside.

    Args:
        module: The module both sources are of, as it runs before the save.
        old_source: The source the module last ran with.
        new_source: The saved source.
    """
    old, new = _constructor_dumps(old_source), _constructor_dumps(new_source)
    found: list[type] = []
    for qualname, dump in new.items():
        if old.get(qualname) == dump:
            continue
        owner: Any = module
        for part in qualname.split("."):
            owner = getattr(owner, part, None)
        if isinstance(owner, type):
            found.append(owner)
    return found


def _constructor_dumps(source: str) -> dict[str, str]:
    """Per class outside a function, by qualified name, the dump of the ``__init__`` its body defines."""
    found: dict[str, str] = {}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return found
    pending: list[tuple[str, ast.AST]] = [("", tree)]
    while pending:
        prefix, node = pending.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                pending.append((f"{prefix}{child.name}.", child))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if child.name == "__init__" and prefix:
                    found[prefix[:-1]] = ast.dump(child)
            elif not isinstance(child, ast.Lambda):
                pending.append((prefix, child))
    return found


class LivingObjects:
    """The objects of some classes alive before a save.

    Each one ran its class's ``__init__`` with the code from before the save.
    An object of a subclass counts for its base too. An object is held weakly:
    one released afterwards, such as a ViewModel of the old tree, no longer
    counts. An object that cannot be weakly referenced is not counted.
    """

    def __init__(self, classes: Iterable[type], *, ignore: Callable[[type], bool] = lambda cls: False) -> None:
        """Take the objects alive now.

        Args:
            classes: The classes to look at, such as the ones whose ``__init__`` the save changes.
            ignore: Classes whose objects the rebuild makes again, such as
                widgets; none of their objects is taken.
        """
        wanted = {cls for cls in classes if not ignore(cls)}
        self._refs: dict[type, list["weakref.ref[object]"]] = {cls: [] for cls in wanted}
        if not wanted:
            return
        searched = set(wanted)
        pending = list(wanted)
        while pending:
            for sub in pending.pop().__subclasses__():
                if sub not in searched:
                    searched.add(sub)
                    pending.append(sub)
        with _thawed():
            holders = gc.get_referrers(*searched)
        for obj in holders:
            # ``type(obj)``, not ``isinstance``: a dead weak proxy raises on any attribute read.
            for base in type(obj).__mro__:
                if base in wanted:
                    self._take(base, obj)

    def alive(self, cls: type) -> int:
        """How many of the objects taken for ``cls`` are still alive."""
        return sum(1 for ref in self._refs.get(cls, ()) if ref() is not None)

    def _take(self, cls: type, obj: object) -> None:
        try:
            self._refs[cls].append(weakref.ref(obj))
        except TypeError:
            pass


class DeferredEdits:
    """The functions a save gave new code that will not run it yet.

    A function is listed when its old code is still running: on a thread's
    stack, or in a suspended generator, coroutine or async generator. A
    function the app ran once at its start, such as ``main()``, is listed. An
    ``__init__`` is listed when objects made before the save are still alive;
    it ran for them with the old code. A change of line numbers alone, or of
    a function defined inside it, lists nothing.
    """

    def __init__(
        self,
        rewritten: Iterable[tuple[FunctionType, CodeType]],
        *,
        before: Optional[LivingObjects] = None,
        started: Iterable[object] = (),
    ) -> None:
        """Take the functions whose behaviour changed.

        Args:
            rewritten: Each function that took new code, with the code it ran before.
            before: The objects alive before the save. Without it no ``__init__`` is listed.
            started: The functions the app ran once at its start and does
                not call again, such as the runner's entry.
        """
        self._before = before
        self._changed: list[tuple[str, CodeType, Optional[type]]] = []
        self._started: set[str] = set()
        once = {id(function) for function in started}
        for function, old in rewritten:
            if _same_behaviour(old, function.__code__):
                continue
            name = f"{function.__module__}.{function.__qualname__}"
            owner = _owner(function) if function.__name__ == "__init__" else None
            self._changed.append((name, old, owner))
            if id(function) in once:
                self._started.add(name)

    def report(self, ran_at_start: Collection[str] = ()) -> dict[str, Union[str, int]]:
        """Per function, by qualified name: ``"running"``, ``"ran at start"``, or the objects its ``__init__`` made.

        Read it after a collection: until then an unreachable generator of the
        old code still counts as running, and an unreachable object as alive.

        Args:
            ran_at_start: Functions, by qualified name, that ran at the app's
                start and not since; each one whose behaviour changed is
                listed as ``"ran at start"``.

        Returns:
            Only the functions whose new code does not run yet.
        """
        if not self._changed:
            return {}
        running = _running({old for _name, old, _owner in self._changed})
        found: dict[str, Union[str, int]] = {}
        for name, old, owner in self._changed:
            alive = self._before.alive(owner) if owner is not None and self._before is not None else 0
            if old in running:
                found[name] = "running"
            elif name in self._started:
                found[name] = "ran at start"
            elif alive:
                found[name] = alive
            elif name in ran_at_start:
                found[name] = "ran at start"
        return found


def _same_behaviour(old: CodeType, new: CodeType) -> bool:
    """Whether two code objects differ at most in line numbers and in the functions defined inside them.

    A function defined inside takes its new code by itself.
    """
    return old is new or _own_part(old) == _own_part(new)


def _own_part(code: CodeType) -> CodeType:
    consts = tuple(("<code>", c.co_name) if isinstance(c, CodeType) else c for c in code.co_consts)
    return code.replace(co_firstlineno=1, co_linetable=b"", co_consts=consts)


def _owner(function: FunctionType) -> Optional[type]:
    """The class a method is defined in, found by its qualified name; None for a local one."""
    path = function.__qualname__.split(".")[:-1]
    if not path or "<locals>" in path:
        return None
    owner: Any = sys.modules.get(function.__module__)
    for part in path:
        owner = getattr(owner, part, None)
    return owner if isinstance(owner, type) else None


def _running(codes: set[CodeType]) -> set[CodeType]:
    """Those of ``codes`` a frame runs: on a thread's stack, or in a suspended generator or coroutine."""
    found: set[CodeType] = set()
    for top in sys._current_frames().values():
        frame: Optional[FrameType] = top
        while frame is not None:
            if frame.f_code in codes:
                found.add(frame.f_code)
            frame = frame.f_back
    with _thawed():
        holders = gc.get_referrers(*codes)
    for obj in holders:
        if isinstance(obj, GeneratorType) and obj.gi_frame is not None:
            found.add(obj.gi_code)
        elif isinstance(obj, CoroutineType) and obj.cr_frame is not None:
            found.add(obj.cr_code)
        elif isinstance(obj, AsyncGeneratorType) and obj.ag_frame is not None:
            found.add(obj.ag_code)
    return found & codes
