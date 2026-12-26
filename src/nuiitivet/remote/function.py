"""``@server``: a function the app awaits, that runs away from the UI.

``RemoteFunction`` is the part a worker function shares: the declared types,
the run on a desktop thread, and the function's own side of a call.
"""

from __future__ import annotations

import asyncio
import builtins
import functools
import inspect
import json
import threading
import typing
from typing import Any, Callable, Coroutine, Generic, Optional, ParamSpec, TypeVar

from nuiitivet.common.target import is_web
from nuiitivet.observable.protocols import MutableStateBase
from nuiitivet.observable.switched import CancelToken

from .codec import Codec, Json, _at, codec_for
from .scope import is_server_only
from .writer import CallWriter, WriteOnlyState

P = ParamSpec("P")
R = TypeVar("R")

# Where the page posts a call, relative to its own URL.
CALL_ROUTE = "nv/call/"


class RemoteError(Exception):
    """An exception of a server or worker function, carried by its class name and message.

    A built-in exception reaches the caller as itself. Any other class
    reaches it as this one: the class may exist only where the function ran.
    """

    def __init__(self, type_name: str, message: str) -> None:
        """Initialize RemoteError.

        Args:
            type_name: The name of the class raised in the function.
            message: That exception's text.
        """
        super().__init__(f"{type_name}: {message}")
        self.type_name = type_name
        self.message = message


class RemoteFunction(Generic[P, R]):
    """One function that runs away from the UI: its declared types and how a call runs.

    Every place that runs the function, a worker, the server or a thread the
    runtime owns, runs it through :meth:`run`.
    """

    # The decorator's name, for the errors a definition raises.
    mark = "remote"

    def __init__(self, fn: Callable[P, R], *, placed: bool = True) -> None:
        """Initialize RemoteFunction.

        Args:
            fn: The function as the app wrote it.
            placed: Whether *fn* must live in the kind of module its mark
                requires. The page's stand-in for a function does not.

        Raises:
            TypeError: If *fn* breaks a rule of its mark.
        """
        self.fn = fn
        self.name = f"{getattr(fn, '__module__', '?')}.{getattr(fn, '__qualname__', repr(fn))}"
        self._check_placement(placed)
        self._signature = inspect.signature(fn)
        self._values: dict[str, Codec] = {}
        self._writers: dict[str, Codec] = {}
        self._tokens: list[str] = []
        hints = self._hints()
        for parameter in self._signature.parameters.values():
            self._declare(parameter, hints)
        if "return" not in hints:
            raise self._error("the return type needs an annotation")
        self._result = self._codec("the return type", hints["return"])
        self._caller_signature = self._signature.replace(
            parameters=[p for p in self._signature.parameters.values() if p.name not in self._tokens],
            return_annotation=inspect.Signature.empty,
        )

    # -- definition ---------------------------------------------------------

    def _error(self, message: str) -> TypeError:
        return TypeError(f"@{self.mark} {self.name}: {message}")

    def _check_placement(self, placed: bool) -> None:
        fn = self.fn
        if not inspect.isfunction(fn) or fn.__name__ == "<lambda>" or fn.__qualname__ != fn.__name__:
            # A method or a closure carries state that exists on one side only.
            raise self._error(f"only a function defined with def at module level can be a {self.mark} function")
        if inspect.iscoroutinefunction(fn) or inspect.isgeneratorfunction(fn) or inspect.isasyncgenfunction(fn):
            raise self._error(f"a {self.mark} function is a plain def; it already runs away from the UI")
        if placed:
            self._check_module()

    def _check_module(self) -> None:
        """Raise the definition error when the function's module is not where its mark lives.

        A mark with no placement rule accepts any module.
        """

    def _hints(self) -> dict[str, Any]:
        try:
            return typing.get_type_hints(self.fn)
        except NameError as error:
            raise self._error(f"{error}; an annotation must name a type defined above the function") from None

    def _codec(self, where: str, hint: Any) -> Codec:
        for cls in _classes_in(hint):
            if is_server_only(cls.__module__):
                # The page rebuilds values of this class, so it needs the class.
                raise self._error(
                    f"{where}: {cls.__name__} is defined in the server-only module {cls.__module__}; "
                    "a type in the signature must come from a module the page gets"
                )
        try:
            return codec_for(hint)
        except TypeError as error:
            raise self._error(f"{where}: {error}") from None

    def _declare(self, parameter: inspect.Parameter, hints: dict[str, Any]) -> None:
        name = parameter.name
        if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            raise self._error(f"*{name} is not allowed; each argument is declared with its type")
        if name not in hints:
            raise self._error(f"parameter {name} needs an annotation")
        hint = hints[name]
        if hint is CancelToken:
            if parameter.default is parameter.empty:
                # The caller never passes the token, and a type checker only
                # accepts that for a parameter with a default.
                raise self._error(f"parameter {name} needs a default: {name}: CancelToken = CancelToken()")
            self._tokens.append(name)
        elif hint is WriteOnlyState:
            raise self._error(f"parameter {name} needs its value type: WriteOnlyState[T]")
        elif typing.get_origin(hint) is WriteOnlyState:
            self._writers[name] = self._codec(f"parameter {name}", typing.get_args(hint)[0])
        else:
            self._values[name] = self._codec(f"parameter {name}", hint)

    # -- the caller's side ---------------------------------------------------

    async def call(self, *args: P.args, **kwargs: P.kwargs) -> R:
        """Run the function away from the UI and return its result.

        Arguments, the result and every State write are copied the way
        a network connection carries them, so the function shares no object
        with its caller. Cancelling the awaiting task sets the function's
        ``CancelToken`` on a thread, and ends the Python running it anywhere
        else.

        Args:
            *args: The function's own arguments, without its ``CancelToken``.
            **kwargs: The same, by name.

        Raises:
            TypeError: If an argument or the result is not of its declared type.
            RemoteError: If the function raised an exception that is not a
                built-in one. A built-in exception is raised as itself.
        """
        bound = self._caller_signature.bind(*args, **kwargs)
        bound.apply_defaults()
        writers: dict[str, CallWriter] = {}
        values: dict[str, Json] = {}
        for name, value in bound.arguments.items():
            if name in self._writers:
                if not isinstance(value, MutableStateBase):
                    raise TypeError(f"{self.name}: {name} takes a State, got {type(value).__name__}")
                writers[name] = CallWriter(value, self._writers[name])
            else:
                values[name] = _at(f"{self.name}: {name}", self._values[name].encode, value)

        token = CancelToken()
        try:
            if is_web():
                encoded = await self._call_on_web(values, writers)
            else:
                encoded = await self._call_on_desktop(values, writers, token)
        except asyncio.CancelledError:
            token.supersede()
            for writer in writers.values():
                writer.close(deliver=False)
            raise
        except BaseException:
            for writer in writers.values():
                writer.close(deliver=True)
            raise
        for writer in writers.values():
            writer.close(deliver=True)
        return typing.cast(R, self._result.decode(encoded))

    async def _call_on_web(self, values: dict[str, Json], writers: dict[str, CallWriter]) -> Json:
        """Run the call where this mark runs in a browser, and return the encoded result."""
        raise NotImplementedError

    async def _call_on_desktop(
        self, values: dict[str, Json], writers: dict[str, CallWriter], token: CancelToken
    ) -> Json:
        """Run the call where this mark runs on the desktop, and return the encoded result.

        Here: on a daemon thread started for this call alone, with *token* set
        when the caller cancels. No call waits for another, and the app's exit
        cuts a running call off.
        """
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Json] = loop.create_future()
        receivers: dict[str, Callable[[Json], None]] = {n: w.receive for n, w in writers.items()}

        def run() -> None:
            result: Json = None
            error: Optional[BaseException] = None
            try:
                result = self.run(values, receivers, token)
            except BaseException as raised:
                error = raised
            try:
                loop.call_soon_threadsafe(_settle, future, result, error)
            except RuntimeError:
                # The loop is closed: the app is exiting.
                pass

        # Not the loop's executor: its threads are shared with asyncio.to_thread
        # and capped, and asyncio.run waits for them at exit.
        threading.Thread(target=run, name=f"nuiitivet-call:{self.name}", daemon=True).start()
        return await future

    # -- the function's side -------------------------------------------------

    @property
    def writer_names(self) -> tuple[str, ...]:
        """The names of the ``WriteOnlyState`` parameters, in signature order.

        ``run`` takes a writer for each of them.
        """
        return tuple(self._writers)

    def run(self, values: dict[str, Json], writers: dict[str, Callable[[Json], None]], token: CancelToken) -> Json:
        """Run the function here, on the calling thread, from the wire form of its arguments.

        Args:
            values: Each data argument by name, encoded.
            writers: For each ``WriteOnlyState`` parameter, where the
                function's writes go, encoded.
            token: The function's ``CancelToken``.

        Returns:
            The result, encoded.

        Raises:
            TypeError: If an argument or the result is not of its declared type.
            RemoteError: If the function raised an exception that is not a
                built-in one. A built-in exception is raised as itself.
        """
        arguments: dict[str, Any] = {}
        for name, codec in self._values.items():
            arguments[name] = _at(f"{self.name}: {name}", codec.decode, values[name])
        for name, codec in self._writers.items():
            arguments[name] = _Writer(codec, writers[name])
        for name in self._tokens:
            arguments[name] = token
        call = inspect.BoundArguments(self._signature, arguments)  # type: ignore[arg-type]
        try:
            result = self.fn(*call.args, **call.kwargs)
        except Exception as error:
            if type(error).__module__ == "builtins":
                raise
            raise RemoteError(type(error).__qualname__, str(error)) from error
        return _at(f"{self.name}: return value", self._result.encode, result)


class ServerFunction(RemoteFunction[P, R]):
    """One ``@server`` function: on the web, its call is one request to the server."""

    mark = "server"

    async def _call_on_web(self, values: dict[str, Json], writers: dict[str, CallWriter]) -> Json:
        """One POST; progress arrives on the streamed response, the result ends it."""
        import js
        from pyodide.ffi import JsException, to_js

        controller = js.AbortController.new()
        options = to_js(
            {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(values),
                "signal": controller.signal,
            },
            dict_converter=js.Object.fromEntries,
        )
        try:
            response = await js.fetch(CALL_ROUTE + self.name, options)
            if response.status != 200:
                raise ConnectionError(f"{self.name}: the server answered {response.status} {response.statusText}")
            reader = response.body.getReader()
            buffer = b""
            while True:
                chunk = await reader.read()
                if chunk.done:
                    break
                buffer += chunk.value.to_bytes()
                lines = buffer.split(b"\n")
                buffer = lines.pop()
                for line in lines:
                    message = json.loads(line)
                    if "w" in message:
                        writers[message["w"]].receive(message["v"])
                    else:
                        return result_of(message)
        except asyncio.CancelledError:
            # The server sees the connection close and sets its token.
            controller.abort()
            raise
        except JsException as error:
            # fetch rejects when nothing answers, and the reader when the connection drops.
            raise ConnectionError(f"{self.name}: the server could not be reached: {error}") from None
        raise ConnectionError(f"{self.name}: the response ended without a result")


class _Writer:
    """What a running function holds for a ``WriteOnlyState`` parameter."""

    __slots__ = ("_codec", "_send")

    def __init__(self, codec: Codec, send: Callable[[Json], None]) -> None:
        self._codec = codec
        self._send = send

    @property
    def value(self) -> object:
        raise AttributeError("a WriteOnlyState cannot be read; the caller's State is not on this side")

    @value.setter
    def value(self, v: Any) -> None:
        self._send(self._codec.encode(v))


def _classes_in(hint: Any) -> list[type]:
    if isinstance(hint, type):
        return [hint]
    return [cls for arg in typing.get_args(hint) for cls in _classes_in(arg)]


def encode_error(error: BaseException) -> Json:
    """The wire form of an exception a function raised."""
    if isinstance(error, RemoteError):
        return {"type": error.type_name, "message": error.message, "builtin": False}
    return {"type": type(error).__qualname__, "message": str(error), "builtin": True}


def answer(
    call_id: int,
    name: str,
    values: dict[str, Json],
    send: Callable[[dict[str, Json]], None],
    token: Optional[CancelToken] = None,
) -> None:
    """Run one call where the function lives and hand what it produces to *send*, message by message.

    The worker's side of a call, the same on a Web Worker, in a child process
    and on a pooled thread. Each message carries the call's number: ``{"id",
    "w": name, "v": data}`` for a write to a ``WriteOnlyState``
    parameter, then ``{"id", "r": data}`` with the result or ``{"id", "e":
    {...}}`` with the exception.

    Args:
        call_id: The caller's number for the call.
        name: The function's module and name, dotted.
        values: The data arguments by name, encoded.
        send: Takes each message, JSON-ready.
        token: The function's ``CancelToken``; a fresh one, never set, when
            omitted.
    """

    def post(message: dict[str, Json]) -> None:
        send({"id": call_id, **message})

    def writer(parameter: str) -> Callable[[Json], None]:
        return lambda data: post({"w": parameter, "v": data})

    function = lookup(name)
    if function is None:
        post({"e": encode_error(LookupError(f"no worker function {name}"))})
        return
    writers = {parameter: writer(parameter) for parameter in function.writer_names}
    try:
        post({"r": function.run(values, writers, token or CancelToken())})
    except Exception as error:
        post({"e": encode_error(error)})


def result_of(message: Json) -> Json:
    """The encoded result in a call's last message, or the exception it carries, raised.

    Args:
        message: ``{"r": result}`` or ``{"e": error}``, as :func:`encode_error` wrote it.
    """
    if "r" in message:
        return message["r"]
    error = message["e"]
    cls = getattr(builtins, error["type"], None) if error["builtin"] else None
    if isinstance(cls, type) and issubclass(cls, Exception):
        raise cls(error["message"])
    raise RemoteError(error["type"], error["message"])


def _settle(future: asyncio.Future[Json], result: Json, error: Optional[BaseException]) -> None:
    """Hand a desktop thread's outcome to the awaiting caller, unless the caller has given up."""
    if future.done():
        return
    if isinstance(error, StopIteration):
        # Python 3.11's set_exception raises TypeError for it and leaves the
        # caller waiting; 3.13 stores this RuntimeError instead.
        wrapped = RuntimeError("StopIteration interacts badly with generators and cannot be raised into a Future")
        wrapped.__cause__ = error
        error = wrapped
    if error is not None:
        future.set_exception(error)
    else:
        future.set_result(result)


_functions: dict[str, RemoteFunction[Any, Any]] = {}


def lookup(name: str) -> RemoteFunction[Any, Any] | None:
    """The ``@server`` or ``@worker`` function registered under *name*, or ``None``.

    Args:
        name: The function's module and name, dotted.
    """
    return _functions.get(name)


def registered() -> list[RemoteFunction[Any, Any]]:
    """Every ``@server`` and ``@worker`` function defined so far."""
    return list(_functions.values())


def alias_module(module: str, as_module: str) -> None:
    """Make every function defined in *module* answer to its name under *as_module* too.

    Args:
        module: The dotted name the functions were registered under.
        as_module: The name the caller knows the module by.
    """
    prefix = module + "."
    for name, function in list(_functions.items()):
        if name.startswith(prefix):
            _functions[as_module + name[len(module):]] = function


def register(function: RemoteFunction[P, R]) -> Callable[P, Coroutine[Any, Any, R]]:
    """Register *function* under its name and return what the app calls: a coroutine function of its signature."""
    _functions[function.name] = function

    @functools.wraps(function.fn)
    async def call(*args: P.args, **kwargs: P.kwargs) -> R:
        return await function.call(*args, **kwargs)

    call.__signature__ = function._caller_signature  # type: ignore[attr-defined]
    return call


def server(fn: Callable[P, R]) -> Callable[P, Coroutine[Any, Any, R]]:
    """Mark a function as one that runs on the server when the app is on the web.

    The app awaits it the same way on both targets::

        @nv.server
        def load_orders(user_id: int) -> list[Order]: ...

        orders = await load_orders(42)

    On the desktop each call runs on a thread of its own, with no limit on
    how many run at once; the app's exit cuts a running call off. Either way
    it shares nothing with its caller: arguments and the result are copied,
    and may only be of the types that survive a connection -- ``None``,
    ``bool``, ``int``, ``float``, ``str``, ``bytes``, ``datetime``, ``date``,
    an ``Enum``, a dataclass of these, ``list[T]``, ``tuple[T, ...]``,
    ``tuple[A, B]``, ``dict[str, T]`` and ``T | None``. An ``int`` passed for
    a ``float`` arrives as a ``float``. An ``Enum`` or dataclass in the
    signature is defined in a module the page gets, not in a server-only one.

    Two parameter types are not data. ``WriteOnlyState[T]`` receives a
    ``State`` of the caller for the function to report progress into.
    ``CancelToken``, declared with a default and never passed by the caller,
    is set when the awaiting task is cancelled.

    An exception reaches the caller: a built-in one as itself, any other as
    :class:`RemoteError`. In a browser, ``ConnectionError`` says the server
    could not be reached, or stopped before it answered.

    The function's module reaches the browser like any other, and the
    function's body never runs there. A module that must stay on the server
    calls :func:`~nuiitivet.remote.scope.server_only`.

    Args:
        fn: A plain ``def`` at the top level of a module in the app's
            directory, with every parameter and the return type annotated.

    Raises:
        TypeError: If *fn* breaks one of these rules.
    """
    return register(ServerFunction(fn))


def stub(fn: Callable[P, R]) -> Callable[P, Coroutine[Any, Any, R]]:
    """The page's stand-in for a ``@server`` function: the signature, with the call sent to the server.

    The web build writes one for each server function, in place of the
    module that holds it.

    Args:
        fn: A function with the server function's signature and no body.
    """
    return register(ServerFunction(fn, placed=False))


__all__ = [
    "CALL_ROUTE",
    "RemoteError",
    "RemoteFunction",
    "ServerFunction",
    "alias_module",
    "answer",
    "encode_error",
    "lookup",
    "register",
    "registered",
    "result_of",
    "server",
    "stub",
]
